import type { ReactNode } from "react";
import { SectionTitle } from "./display";
import { Pill } from "./anim/primitives";
import {
  agentName, HEADLINE_COLUMNS, REPO, type FinrelEntry, type FinrelResults, type HeadlineCell, type RankedStudy,
  type UnrankedStudy,
} from "../lib/finrel";

const pct = HEADLINE_COLUMNS[0].format;
const NOTE = "block text-xs font-normal text-[var(--color-ink-soft)]";
const CELL = "px-2 py-3";
const PINNED = "sticky left-0 bg-[var(--color-card)]";   // a number far to the right keeps its agent in view

const BAND = { key: "band", label: "Band",
  help: "The entry's band in the ranked study. Agents in one band are not separated by the study's band rule. An entry outside the study has no band." };
const LEAD = [
  { key: "agent", label: "Agent",
    help: "The entry, and who ran it: a model, a reference policy, which is a script and not a model, or the submitter's own agent. The title leads to the entry's details on this page." },
  { key: "evidence", label: "Evidence",
    help: "How strong the evidence is. Harness validation: scripts that test the benchmark itself. Pilot: one model on one setup, descriptive only. Self reported: the submitter's own agent; nobody else can check which program played. Confirmatory: a study whose plan was registered before its first run." },
  { key: "spec", label: "Spec, date", help: "The version of the suite, and the day the entry was submitted." },
];

export const entryAnchor = (e: FinrelEntry) => `entry-${e.entry_id}`;

export function GradePill({ grade }: { grade: string }) {
  return <Pill tone={grade === "pilot" || grade === "self_reported" ? "warn" : "neutral"}>{grade.replace(/_/g, " ")}</Pill>;
}

/** A header whose explanation opens by click, tap or key. A popover and not `Tip`: the table's scroll box would clip
 *  a tip, and a tip has no touch or Escape. Screen readers get the text as the button's description. */
function Header({ id, label }: { id: string; label: string }) {
  return (
    <th scope="col" className={`${CELL} align-bottom font-normal ${id === "agent" ? PINNED : ""}`}>
      <button type="button" popoverTarget={`col-${id}`} aria-describedby={`col-${id}`}
        className="cursor-help text-left underline decoration-dotted underline-offset-4 hover:text-[var(--color-ink)]">
        {label}
      </button>
    </th>
  );
}

function MetricCell({ cell, format }: { cell: HeadlineCell; format: (x: number) => string }) {
  const end = (x: number | null) => (x === null ? "no limit" : format(x));
  return (
    <td className={CELL}>
      <span className="tnum font-mono text-sm">{cell.value === null ? "—" : format(cell.value)}</span>
      {cell.value !== null && (
        <span className={NOTE}>{cell.ci95 ? `95% CI ${end(cell.ci95[0])} to ${end(cell.ci95[1])}` : "no interval"}</span>
      )}
      {cell.value !== null && cell.clusters !== null && <span className={NOTE}>{cell.clusters} clusters</span>}
      {cell.reason && <span className={NOTE}>{cell.reason}</span>}
    </td>
  );
}

function Row({ entry, band }: { entry: FinrelEntry; band?: ReactNode }) {
  return (
    <tr className="border-t border-[var(--color-line)] align-top">
      {band}
      <th scope="row" className={`${CELL} ${PINNED} min-w-44 max-w-56 font-normal wrap-anywhere`}>
        <a className="font-bold underline" href={`#${entryAnchor(entry)}`}>{entry.title}</a>
        <span className={NOTE}>{agentName(entry)}</span>
        <span className={NOTE}>
          {entry.episodes.valid === entry.episodes.recorded ? `${entry.episodes.valid} valid episodes`
            : `${entry.episodes.valid} of ${entry.episodes.recorded} episodes valid`}
        </span>
        <a className={`${NOTE} underline`} href={`${REPO}/results/finrel/${entry.entry_id}/record.json`}
          target="_blank" rel="noreferrer" aria-label={`record.json of ${entry.title}, on GitHub`}>record.json</a>
      </th>
      <td className={CELL}><GradePill grade={entry.evidence_grade} /></td>
      <td className={`${CELL} whitespace-nowrap font-mono text-xs`}>{entry.benchmark_version}<span className={NOTE}>{entry.submitted}</span></td>
      {HEADLINE_COLUMNS.map((c) => <MetricCell key={c.key} cell={entry.headline[c.key]} format={c.format} />)}
    </tr>
  );
}

function SuiteTable({ specId, entries, studies, unranked }: {
  specId: string; entries: FinrelEntry[]; studies: RankedStudy[]; unranked: UnrankedStudy[];
}) {
  const byTitle = [...entries].sort((a, b) => a.title.localeCompare(b.title, "en"));
  const ranked = studies.flatMap((study) => study.bands.flatMap(({ band, agents }) =>
    byTitle.flatMap((entry) => {
      const agent = agents.find((a) => a.entry_ids.includes(entry.entry_id));
      return agent ? [{ entry, study, band, score: agent.success_on_common_cells }] : [];
    })));
  const outside = byTitle.filter((e) => !ranked.some((r) => r.entry === e));
  const columns = [...(studies.length ? [BAND] : []), ...LEAD, ...HEADLINE_COLUMNS];
  return (
    <div className="mt-6">
      <h3 className="font-display text-lg font-bold">{specId}</h3>
      {studies.map((s) => (
        <div key={s.study_id} className="card-flat mt-2 p-4 text-sm" data-testid="ranked-study">
          <p><strong>Rank bands from study {s.study_id}.</strong> Its plan {s.plan_id} was registered on {s.registered}, before the first run.</p>
          <p className="mt-1 break-all font-mono text-xs">plan SHA-256 {s.plan_sha256}</p>
          <p className="mt-1 text-[var(--color-ink-soft)]">
            Rule: {s.rule}. Alpha {s.alpha}, {s.common_cells} cells that every agent ran.{" "}
            <a className="underline" href={`${REPO}/results/finrel-studies/${s.study_id}/compare-${s.spec_id}.json`}
              target="_blank" rel="noreferrer">Every comparison of the study</a>
          </p>
        </div>
      ))}
      {unranked.map((s) => (
        <p key={s.study_id} className="mt-2 text-sm wrap-anywhere"><strong>No rank bands from study {s.study_id}.</strong> {s.reason}</p>
      ))}
      <p className="mt-2 text-sm text-[var(--color-ink-soft)]">
        {studies.length
          ? "Bands come first. Agents in one band are not separated by the study's band rule: inside a band, and for entries outside the study, the order is by title and means nothing."
          : "Entries are in order of title. The order means nothing."}
      </p>
      <div className="card mt-2 scroll-pl-44 overflow-x-auto">
        <table className="w-full min-w-[66rem] text-left text-sm">
          <caption className="sr-only">{entries[0].agent.kind === "own" ? "Own agents on" : "Leaderboard of"} {specId}</caption>
          <thead className="text-xs text-[var(--color-ink-soft)]">
            <tr>{columns.map((c) => <Header key={c.key} id={c.key} label={c.label} />)}</tr>
          </thead>
          <tbody>
            {ranked.map(({ entry, study, band, score }) => (
              <Row key={entry.entry_id} entry={entry} band={
                <td className={CELL}>
                  <span className="whitespace-nowrap font-bold">Band {band}</span>
                  {studies.length > 1 && <span className={NOTE}>{study.study_id}</span>}
                  <span className={NOTE}>{pct(score)} on the study's cells</span>
                </td>} />
            ))}
            {outside.map((entry) => (
              <Row key={entry.entry_id} entry={entry} band={studies.length > 0 &&
                <td className={CELL}>—<span className={NOTE}>not in the ranked study</span></td>} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Agents of the people who ran them: tables of their own, without bands or order, and their cards. */
export function OwnAgents({ entries, card }: { entries: FinrelEntry[]; card: (e: FinrelEntry) => ReactNode }) {
  return (
    <section id="own-agents" className="mt-20" aria-label="Own agents">
      <SectionTitle title="Own agents" hint="self-reported, never ranked" />
      <p className="text-sm text-[var(--color-ink-soft)]">
        People ran their own agents and sent the records. We computed every verdict again from the record. We cannot check which
        program played, or how many runs were left out, so these results do not stand beside the others.
      </p>
      {[...new Set(entries.map((e) => e.spec_id))].sort().map((id) => (
        <SuiteTable key={id} specId={id} entries={entries.filter((e) => e.spec_id === id)} studies={[]} unranked={[]} />
      ))}
      <div className="mt-6 grid gap-4">{entries.map(card)}</div>
    </section>
  );
}

/** One table per suite: results on different suites are never compared. Bands only from a registered study. */
export function Leaderboard({ results }: { results: FinrelResults }) {
  const studies = results.ranking?.studies ?? [];
  const specIds = Object.keys(results.specs).sort().filter((id) => results.entries.some((e) => e.spec_id === id));
  return (
    <section id="leaderboard" className="mt-20" aria-label="Leaderboard">
      <SectionTitle title="Leaderboard" hint="one table per suite" />
      <p className="text-sm text-[var(--color-ink-soft)]">
        Results on different suites are never compared. Select a column's name to see what it means, and an entry's title to see its details.
      </p>
      {specIds.map((id) => (
        <SuiteTable key={id} specId={id} entries={results.entries.filter((e) => e.spec_id === id)}
          studies={studies.filter((s) => s.spec_id === id)}
          unranked={(results.unranked ?? []).filter((s) => s.spec_id === id)} />
      ))}
      {[...(studies.length ? [BAND] : []), ...LEAD, ...HEADLINE_COLUMNS].map((c) => (
        <div key={c.key} id={`col-${c.key}`} popover="auto"
          className="card-flat m-auto max-w-72 p-3 text-sm [position-area:bottom] [position-try-fallbacks:flip-block] supports-[position-area:bottom]:m-2">
          {c.help}
        </div>
      ))}
    </section>
  );
}
