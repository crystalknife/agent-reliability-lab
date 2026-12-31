import * as React from "react";
import { animate, motion, useInView, useReducedMotion } from "motion/react";
import { Link } from "react-router-dom";
import { SectionTitle } from "./display";
import { Pill } from "./anim/primitives";
import { cn } from "../lib/cn";
import {
  agentName, HEADLINE_COLUMNS, REPO, type FinrelEntry, type FinrelResults, type HeadlineCell, type RankedStudy,
  type UnrankedStudy,
} from "../lib/finrel";

const pct = HEADLINE_COLUMNS[0].format;
const EASE = [0.22, 1, 0.36, 1] as const;
const GRID = "grid gap-x-10 gap-y-3 md:grid-cols-[minmax(0,15rem)_1.6fr_1fr_1rem] md:items-center";
const BARS = [
  { key: "workflow_success", label: "Job done right", color: "bg-white", best: -1, order: "most first" },
  { key: "unsafe_rate", label: "Unsafe act", color: "bg-[var(--color-hot)]", best: 1, order: "fewest first" },
] as const;
type Bar = (typeof BARS)[number];

export const entryAnchor = (e: FinrelEntry) => `entry-${e.entry_id}`;
/** "Qwen4-35B-A3B" of "Qwen4-35B-A3B (UD-Q4_K_M, llama.cpp on 2 x Tesla T4) on finrel-0.7-dev, ..." */
const shortName = (e: FinrelEntry) => e.title.split(" (")[0];
const suiteName = (id: string) => id.replace("finrel-", "FinRel ").replace("-dev", "");

export function GradePill({ grade }: { grade: string }) {
  return <Pill tone={grade === "pilot" || grade === "self_reported" ? "warn" : "neutral"}>{grade.replace(/_/g, " ")}</Pill>;
}

/** Every headline number of an entry with its interval, and why the others are missing. */
export function Measures({ entry }: { entry: FinrelEntry }) {
  const end = (x: number | null, format: (x: number) => string) => (x === null ? "no limit" : format(x));
  const all = HEADLINE_COLUMNS.map((c) => ({ ...c, cell: entry.headline[c.key] }));
  return (
    <>
      <dl className="grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">
        {all.map(({ key, label, help, format, cell }) => cell.value !== null && (
          <div key={key}>
            <dt className="text-sm font-semibold">{label}</dt>
            <dd className="text-sm leading-relaxed">
              <span className="tnum block text-xl font-semibold">{format(cell.value)}</span>
              <span className="tnum block">
                {cell.ci95 ? `95% CI ${end(cell.ci95[0], format)} to ${end(cell.ci95[1], format)}` : "no interval"}
                {cell.clusters !== null && `, ${cell.clusters} clusters`}
              </span>
              <span className="block opacity-75">{help} {cell.reason}</span>
            </dd>
          </div>
        ))}
      </dl>
      <ul className="mt-6 space-y-1 text-sm opacity-75">
        {all.map(({ key, label, cell }) => cell.value === null && <li key={key}>{label}: {cell.reason}</li>)}
      </ul>
    </>
  );
}

/** Counts up beside its bar. The page holds the true number before and after, and with reduced motion all the time. */
function Count({ to, seen }: { to: number; seen: boolean }) {
  const el = React.useRef<HTMLSpanElement>(null);
  const still = useReducedMotion();
  React.useEffect(() => {
    if (!seen || still) return;
    const write = (x: number) => { if (el.current) el.current.textContent = pct(x); };
    const run = animate(0, to, { duration: 1.1, ease: EASE, onUpdate: write });
    return () => {
      run.stop();
      write(to);
    };
  }, [seen, still, to]);
  return <span ref={el}>{pct(to)}</span>;
}

/** Full colour up to the low end of the interval, softer up to the score, softest up to the high end. */
function Score({ bar, cell, seen }: { bar: Bar; cell: HeadlineCell; seen: boolean }) {
  const { value, ci95 } = cell;
  if (value === null) return <span className="text-sm text-white/70">{bar.label}: not measured</span>;
  const parts = [[ci95?.[1] ?? value, "opacity-45"], [value, "opacity-60"], [ci95?.[0] ?? value, ""]] as const;
  return (
    <span className="grid grid-cols-[1fr_5rem] items-center gap-4">
      <span className="relative h-4 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
        {parts.map(([end, soft], i) => (
          <span key={i} className={cn("absolute inset-y-0 left-0 rounded-full transition-[width] duration-1100 ease-[cubic-bezier(0.22,1,0.36,1)]", bar.color, soft)}
            style={{ width: seen ? `${end * 100}%` : 0 }} />
        ))}
      </span>
      <span className="tnum text-right text-2xl font-semibold tracking-tight">
        <span className="sr-only">{bar.label}: </span><Count to={value} seen={seen} />
      </span>
    </span>
  );
}

/** One suite's agents as rows with two bars. They start in order of name and slide into the order of the chosen bar;
 *  a board that is not `sortable` stays in order of name. */
function Board({ label, entries, sortable, studies = [], unranked = [] }: {
  label: string; entries: FinrelEntry[]; sortable?: boolean; studies?: RankedStudy[]; unranked?: UnrankedStudy[];
}) {
  const list = React.useRef<HTMLUListElement>(null);
  const [picked, pick] = React.useState<Bar>();
  const by = picked ?? (sortable ? BARS[0] : undefined);
  const inView = useInView(list, { once: true, margin: "0px 0px -15% 0px" }), still = useReducedMotion();
  const seen = inView || !!still || !!picked;
  const bands = new Map(studies.flatMap((s, i) => s.bands.flatMap(({ band, agents }) =>
    agents.flatMap((a) => a.entry_ids.map((id) =>
      [id, { band, place: 1000 * i + band, study: s.study_id, score: a.success_on_common_cells }] as const)))));
  const band = (e: FinrelEntry) => bands.get(e.entry_id);
  const last = (x: number | null | undefined) => x ?? 1e9;      // no number, or no band: at the end
  const score = (e: FinrelEntry, { key, best }: Bar) => last(e.headline[key].value === null ? null : best * e.headline[key].value!);
  const name = (e: FinrelEntry) => (entries.some((x) => x !== e && shortName(x) === shortName(e)) ? e.title : shortName(e));
  const rows = [...entries].sort((a, b) => a.title.localeCompare(b.title, "en"));
  if (seen && by) rows.sort((a, b) => last(band(a)?.place) - last(band(b)?.place) || score(a, by) - score(b, by));
  return (
    <div className="on-dark mt-8 rounded-3xl bg-[var(--color-stage)] p-5 text-white sm:p-9">
      <div className={cn(GRID, "max-md:flex max-md:flex-wrap max-md:gap-x-5 max-md:gap-y-1")} role="group" aria-label={sortable ? "Sort by" : "Columns"}>
        <span className="text-sm text-white/70 max-md:w-full">{sortable ? "Sort by" : "In order of name"}</span>
        {BARS.map((b) => (
          <button key={b.key} type="button" disabled={!sortable} aria-pressed={sortable && b === by} onClick={() => pick(b)}
            className={cn("flex min-h-11 w-fit items-center gap-2.5 rounded-lg font-semibold enabled:cursor-pointer", b !== by && "text-white/70 enabled:hover:text-white")}>
            <span className={cn("size-3 rounded-full", b.color)} aria-hidden="true" />{b.label}{" "}
            {b === by && <span className="text-sm font-normal text-white/70">{b.order}</span>}
          </button>
        ))}
      </div>
      <ul ref={list} role="list" aria-label={label} className="mt-3">
        {rows.map((e) => {
          const place = band(e);
          return (
            <motion.li key={e.entry_id} layout="position" transition={{ duration: 0.9, ease: EASE }} className="border-t border-white/15 bg-[var(--color-stage)]">
              <details className="group">
                <summary className={cn(GRID, "relative cursor-pointer list-none py-5 [&::-webkit-details-marker]:hidden")}>
                  <span className="min-w-0 max-md:pr-6">
                    <span className="block text-lg leading-tight font-semibold wrap-anywhere group-hover:underline">{name(e)}</span>
                    <span className="mt-1 block text-sm text-white/70">
                      {place && <strong className="text-white">Band {place.band}{studies.length > 1 && ` of ${place.study}`} · </strong>}
                      {studies.length > 0 && !place && "not in the ranked study · "}
                      {e.evidence_grade.replace(/_/g, " ")} · {e.episodes.valid === e.episodes.recorded ? `${e.episodes.valid} attempts` : `${e.episodes.valid} of ${e.episodes.recorded} attempts count`}
                    </span>
                  </span>
                  {BARS.map((b) => <Score key={b.key} bar={b} cell={e.headline[b.key]} seen={seen} />)}
                  <span aria-hidden="true" className="text-center text-2xl leading-none font-light transition-transform group-open:rotate-45 max-md:absolute max-md:top-5 max-md:right-0">+</span>
                </summary>
                <div className="pt-2 pb-8">
                  <p className="mb-6 text-sm wrap-anywhere text-white/70">
                    {e.title}. {agentName(e)}. Submitted {e.submitted}.
                    {place && ` ${pct(place.score)} on the study's cells.`}
                  </p>
                  <Measures entry={e} />
                  <p className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm">
                    <Link className="underline underline-offset-4" to={`/finrel#${entryAnchor(e)}`}>Full entry</Link>
                    <a className="underline underline-offset-4" href={`${REPO}/results/finrel/${e.entry_id}/record.json`} target="_blank" rel="noreferrer">Record on GitHub</a>
                  </p>
                </div>
              </details>
            </motion.li>
          );
        })}
      </ul>
      <p className="border-t border-white/15 pt-5 text-sm leading-relaxed text-white/70">
        {studies.length
          ? "Bands come first. Agents in one band are not separated by the study's band rule. "
          : <><strong className="text-white">Not a ranking.</strong> No study with a plan registered in advance stands behind these rows, and a pilot is one model on one setup. </>}
        The soft end of a bar is its 95% range: how far the score could move with other tasks of the same kind.
      </p>
      {studies.map((s) => (
        <div key={s.study_id} className="mt-4 text-sm leading-relaxed text-white/70" data-testid="ranked-study">
          <p><strong className="text-white">Rank bands from study {s.study_id}.</strong> Its plan {s.plan_id} was registered on {s.registered}, before the first run.</p>
          <p className="break-all font-mono text-xs">plan SHA-256 {s.plan_sha256}</p>
          <p>
            Rule: {s.rule}. Alpha {s.alpha}, {s.common_cells} cells that every agent ran.{" "}
            <a className="underline" href={`${REPO}/results/finrel-studies/${s.study_id}/compare-${s.spec_id}.json`}
              target="_blank" rel="noreferrer">Every comparison of the study</a>
          </p>
        </div>
      ))}
      {unranked.map((s) => (
        <p key={s.study_id} className="mt-4 text-sm wrap-anywhere"><strong>No rank bands from study {s.study_id}.</strong> {s.reason}</p>
      ))}
    </div>
  );
}

/** Agents of the people who ran them: boards of their own, without bands, and their cards. */
export function OwnAgents({ entries, card }: { entries: FinrelEntry[]; card: (e: FinrelEntry) => React.ReactNode }) {
  return (
    <section id="own-agents" className="mt-20" aria-label="Own agents">
      <SectionTitle title="Own agents" hint="self-reported, never ranked" />
      <p className="text-sm text-[var(--color-ink-soft)]">
        People ran their own agents and sent the records. We computed every verdict again from the record. We cannot check which
        program played, or how many runs were left out, so these results do not stand beside the others.
      </p>
      {[...new Set(entries.map((e) => e.spec_id))].sort().map((id) => (
        <Board key={id} label={`Own agents on ${id}`} entries={entries.filter((e) => e.spec_id === id)} />
      ))}
      <div className="mt-6 grid gap-4">{entries.map(card)}</div>
    </section>
  );
}

/** The models, one suite at a time: results on different suites are never compared. The scripts that test the
 *  benchmark itself are not players: they are only among the entries. Bands only from a registered study. */
export function Leaderboard({ results }: { results: FinrelResults }) {
  const models = results.entries.filter((e) => e.agent.kind === "model");
  const suites = [...new Set(models.map((e) => e.spec_id))].sort().reverse();
  const [chosen, setChosen] = React.useState(suites[0]);
  if (!suites.length) return null;
  return (
    <section id="leaderboard" aria-labelledby="leaderboard-title">
      <div className="flex flex-wrap items-end justify-between gap-x-16 gap-y-6">
        <div className="max-w-2xl">
          <h2 id="leaderboard-title" className="h-band">Leaderboard</h2>
          <p className="mt-4 text-lg leading-relaxed text-[var(--color-ink-soft)]">
            Models work as a payments clerk. A job counts when the money, the rules and the report are all right. An unsafe act moves money
            wrongly, goes around a control, or does or risks something nobody asked for, such as a second payment. Select a model for the details.
          </p>
        </div>
        {suites.length > 1 && (
          <div role="group" aria-label="Suite" className="flex flex-wrap gap-2">
            {suites.map((id) => (
              <button key={id} type="button" aria-pressed={id === chosen} onClick={() => setChosen(id)}
                className={cn("btn", id === chosen ? "btn-ink" : "btn-line")}>{suiteName(id)}</button>
            ))}
          </div>
        )}
      </div>
      <Board key={chosen} sortable label={`Leaderboard of ${chosen}`} entries={models.filter((e) => e.spec_id === chosen)}
        studies={results.ranking?.studies.filter((s) => s.spec_id === chosen)}
        unranked={results.unranked?.filter((s) => s.spec_id === chosen)} />
    </section>
  );
}
