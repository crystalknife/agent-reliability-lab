import * as React from "react";
import { Link } from "react-router-dom";
import { useManifest } from "../hooks/useExperiment";
import { isTrialRow } from "../lib/guards";
import { dataUrl } from "../lib/load";
import { agentReliability } from "../lib/selectors";
import type { ManifestEntry, TrialRow } from "../types/domain";

const LOOK = { pass: "bg-[var(--color-ink)]", fail: "bg-[var(--color-hot)]", excluded: "border border-[var(--color-ink-faint)]" };
const kind = (r: TrialRow) => (r.trial_status !== "valid" ? "excluded" : r.passed ? "pass" : "fail");

/** Every experiment as a row of squares, one for each trial. */
export function TrialWall() {
  const { entries, error } = useManifest();
  const [rows, setRows] = React.useState<Record<string, TrialRow[]>>({});
  React.useEffect(() => {
    if (!entries) return;
    let live = true;
    for (const e of entries) {
      fetch(dataUrl(e.files.rows)).then((res) => (res.ok ? res.json() : [])).then((json: unknown) => {
        if (live && Array.isArray(json)) setRows((all) => ({ ...all, [e.id]: json.filter(isTrialRow) }));
      }).catch(() => {});      // the row then says that its trials did not load
    }
    return () => { live = false; };
  }, [entries]);
  if (error) return <p className="text-[var(--color-signal)]">Could not load the experiments: {error}</p>;
  return (
    <>
      <ul className="border-t border-[var(--color-line)]">
        {entries?.map((e) => <ExperimentRow key={e.id} entry={e} rows={rows[e.id]} />)}
      </ul>
      <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-[var(--color-ink-soft)]">
        {([["pass", "passed"], ["fail", "failed"], ["excluded", "not counted: a provider or system error"]] as const).map(([k, label]) => (
          <span key={k} className="inline-flex items-center gap-2"><span className={`size-3 rounded-[3px] ${LOOK[k]}`} />{label}</span>
        ))}
      </p>
    </>
  );
}

function ExperimentRow({ entry, rows }: { entry: ManifestEntry; rows?: TrialRow[] }) {
  const { n, success_rate } = agentReliability(rows ?? []);
  const passed = Math.round(n * success_rate);
  return (
    <li className="border-b border-[var(--color-line)]">
      <Link to={`/experiments/${entry.id}`}
        className="group -mx-3 grid items-center gap-x-8 gap-y-3 rounded-xl px-3 py-5 transition-colors hover:bg-[var(--color-paper-deep)] md:grid-cols-[4fr_7fr_auto]">
        <span className="min-w-0">
          <span className="block text-lg leading-snug font-semibold tracking-tight">{entry.name}</span>
          <span className="block text-sm text-[var(--color-ink-faint)]">{entry.tag && `${entry.tag} · `}{entry.model} · {entry.trials} trials · {entry.created}</span>
        </span>
        <span className="flex flex-wrap gap-1" role="img" aria-label={rows?.length ? `${passed} of ${n} valid trials passed` : "Trials not loaded"}>
          {rows?.map((r) => <span key={r.run_id} className={`size-3 rounded-[3px] ${LOOK[kind(r)]}`} />)}
        </span>
        <span className="tnum font-semibold whitespace-nowrap">{rows?.length ? `${passed} of ${n}` : "–"} <span aria-hidden="true" className="ml-2 inline-block transition-transform group-hover:translate-x-1">→</span></span>
      </Link>
    </li>
  );
}
