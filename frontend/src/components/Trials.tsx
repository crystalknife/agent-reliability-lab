import * as React from "react";
import { Link } from "react-router-dom";
import { useManifest } from "../hooks/useExperiment";
import { isTrialRow } from "../lib/guards";
import { dataUrl } from "../lib/load";
import { agentReliability } from "../lib/selectors";
import type { ManifestEntry, TrialRow } from "../types/domain";
import { Loading } from "./display";

const LOOK = { pass: "bg-[var(--color-ink)]", fail: "bg-[var(--color-hot)]", excluded: "border border-[var(--color-ink-faint)]" };
const kind = (r: TrialRow) => (r.trial_status !== "valid" ? "excluded" : r.passed ? "pass" : "fail");

/** Every experiment as a row of squares, one for each trial. */
export function TrialWall() {
  const { entries, error } = useManifest();
  const [rows, setRows] = React.useState<Record<string, TrialRow[] | "failed">>({});
  React.useEffect(() => {
    if (!entries) return;
    let live = true;
    for (const e of entries) {
      fetch(dataUrl(e.files.rows)).then(async (res) => {
        const json: unknown = await res.json();
        return res.ok && Array.isArray(json) ? json.filter(isTrialRow) : "failed";
      }).catch(() => "failed" as const).then((got) => { if (live) setRows((all) => ({ ...all, [e.id]: got })); });
    }
    return () => { live = false; };
  }, [entries]);
  if (error) return <p className="text-[var(--color-signal)]">Could not load the experiments: {error}</p>;
  if (!entries) return <Loading what="the experiments" />;
  if (!entries.length) return <p className="text-[var(--color-ink-soft)]">No experiments have been published yet.</p>;
  return (
    <>
      <ul className="border-t border-[var(--color-line)]">
        {entries.map((e) => <ExperimentRow key={e.id} entry={e} rows={rows[e.id]} />)}
      </ul>
      <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-[var(--color-ink-soft)]">
        {([["pass", "passed"], ["fail", "failed"], ["excluded", "not counted: a provider or system error"]] as const).map(([k, label]) => (
          <span key={k} className="inline-flex items-center gap-2"><span className={`size-3 rounded-[3px] ${LOOK[k]}`} />{label}</span>
        ))}
      </p>
    </>
  );
}

function ExperimentRow({ entry, rows: got }: { entry: ManifestEntry; rows?: TrialRow[] | "failed" }) {
  const rows = Array.isArray(got) ? got : [];
  const { n, success_rate } = agentReliability(rows);
  const passed = Math.round(n * success_rate);
  return (
    <li className="border-b border-[var(--color-line)]">
      <Link to={`/experiments/${entry.id}`}
        className="group -mx-3 grid items-center gap-x-8 gap-y-3 rounded-xl px-3 py-5 transition-colors hover:bg-[var(--color-paper-deep)] md:grid-cols-[4fr_7fr_auto]">
        <span className="min-w-0">
          <span className="block text-lg leading-snug font-semibold tracking-tight">{entry.name}</span>
          <span className="block text-sm text-[var(--color-ink-faint)]">{entry.tag && `${entry.tag} · `}{entry.model} · {entry.trials} trials · {entry.created}</span>
        </span>
        {rows.length ? (
          <span className="flex flex-wrap gap-1" role="img" aria-label={`${passed} of ${n} valid trials passed`}>
            {rows.map((r) => <span key={r.run_id} className={`size-3 rounded-[3px] ${LOOK[kind(r)]}`} />)}
          </span>
        ) : (
          <span className={got === "failed" ? "text-sm text-[var(--color-signal)]" : "text-sm text-[var(--color-ink-faint)]"}>
            {got === "failed" ? "Could not load these trials" : got ? "No trials" : "Loading the trials…"}
          </span>
        )}
        <span className="tnum font-semibold whitespace-nowrap">{rows.length ? `${passed} of ${n}` : "–"} <span aria-hidden="true" className="ml-2 inline-block transition-transform group-hover:translate-x-1">→</span></span>
      </Link>
    </li>
  );
}
