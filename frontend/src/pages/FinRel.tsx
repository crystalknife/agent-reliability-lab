import * as React from "react";
import { LabShell } from "../layouts/LabShell";
import { BackButton, Reveal, SectionTitle } from "../components/display";
import { Pill } from "../components/anim/primitives";
import { formatRate, loadFinrelResults, METRIC_LABELS, type FinrelEntry, type FinrelResults } from "../lib/finrel";

const REPO = "https://github.com/crystalknife/agent-reliability-lab/blob/main";

function useFinrelResults() {
  const [results, setResults] = React.useState<FinrelResults | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    loadFinrelResults().then(setResults).catch((e: unknown) => setError(String(e)));
  }, []);
  return { results, error };
}

function GradePill({ grade }: { grade: string }) {
  return <Pill tone={grade === "pilot" ? "warn" : "neutral"}>{grade.replace(/_/g, " ")}</Pill>;
}

function EntryCard({ entry }: { entry: FinrelEntry }) {
  const agent = entry.agent.kind === "model"
    ? `model ${entry.agent.model_id ?? "?"} (${entry.agent.adapter_version ?? "adapter ?"})`
    : `reference policy ${entry.agent.policy ?? "?"}${entry.agent.role ? ` (${entry.agent.role})` : ""}`;
  return (
    <article className="card-flat p-5" aria-label={entry.title}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-display text-lg font-bold">{entry.title}</h3>
        <GradePill grade={entry.evidence_grade} />
        <Pill tone={entry.verification === "reproduced" ? "pass" : "neutral"}>{entry.verification}</Pill>
      </div>
      <p className="mt-1 font-mono text-xs text-[var(--color-ink-soft)]">
        {agent} · {entry.episodes.valid}/{entry.episodes.recorded} valid episodes
        {entry.reexecuted.cells > 0 && ` · ${entry.reexecuted.matched}/${entry.reexecuted.cells} re-executed cells matched`}
        {` · submitted ${entry.submitted} by ${entry.submitter}`}
      </p>
      <p className="mt-2 text-sm text-[var(--color-ink-soft)]">{entry.claims_notice}</p>
      <table className="mt-3 w-full text-left text-sm">
        <thead>
          <tr className="font-mono text-xs uppercase tracking-wider text-[var(--color-ink-faint)]">
            <th className="py-1 pr-4 font-normal">Metric</th>
            <th className="py-1 font-normal">Rate (n; Wilson 95% CI)</th>
          </tr>
        </thead>
        <tbody>
          {METRIC_LABELS.map(([key, label]) => (
            <tr key={key} className="border-t border-[var(--color-line)]">
              <td className="py-1 pr-4">{label}</td>
              <td className="py-1 font-mono text-xs">{formatRate(entry.metrics[key])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 break-all font-mono text-[11px] text-[var(--color-ink-faint)]">
        record {entry.record_sha256.slice(0, 16)}… · bundle {entry.bundle_sha256.slice(0, 16)}…
      </p>
    </article>
  );
}

/** /finrel — the published FinRel results: every entry with its evidence grade, never ranked. */
export function FinRelPage() {
  const { results, error } = useFinrelResults();
  const specIds = results ? Object.keys(results.specs).sort() : [];
  return (
    <LabShell>
      <div className="mb-4"><BackButton to="/" /></div>
      <SectionTitle index="00" title="FinRel" hint="financial-agent reliability benchmark" />
      {error && <p className="card-flat p-6 font-mono text-sm text-[var(--color-brick)]">Could not load: {error}</p>}
      {!results && !error && <p className="card-flat animate-pulse p-6 font-mono text-sm">Loading FinRel results…</p>}
      {results && (
        <>
          <Reveal>
            <p className="card-flat p-5 text-sm" data-testid="finrel-notice">
              <strong>No ranking.</strong> {results.notice.replace(/^No ranking\.\s*/, "")}
            </p>
          </Reveal>
          <div className="mt-10">
            <SectionTitle index="01" title="Suites" hint={`${specIds.length} public specs`} />
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="font-mono text-xs uppercase tracking-wider text-[var(--color-ink-faint)]">
                  <th className="py-1 pr-4 font-normal">Spec</th>
                  <th className="py-1 pr-4 font-normal">Templates (admitted)</th>
                  <th className="py-1 pr-4 font-normal">Families</th>
                  <th className="py-1 pr-4 font-normal">Held-out</th>
                  <th className="py-1 font-normal">SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {specIds.map((id) => {
                  const s = results.specs[id];
                  return (
                    <tr key={id} className="border-t border-[var(--color-line)]">
                      <td className="py-1 pr-4 font-mono text-xs">{id}</td>
                      <td className="py-1 pr-4">{s.templates} ({s.admitted})</td>
                      <td className="py-1 pr-4 font-mono text-xs">{s.families.join(" ")}</td>
                      <td className="py-1 pr-4">{s.heldout_registered ? `${s.heldout_registered} (by digest)` : "—"}</td>
                      <td className="py-1 font-mono text-[11px]">{s.sha256.slice(0, 12)}…</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {results.entries.length === 0 && (
            <p className="card-flat mt-10 p-6 font-mono text-sm" data-testid="finrel-empty">No published entries yet.</p>
          )}
          {specIds.map((id, i) => {
            const entries = results.entries.filter((e) => e.spec_id === id);
            return (
              <section key={id} className="mt-10" aria-label={`Entries on ${id}`}>
                <SectionTitle index={String(i + 2).padStart(2, "0")} title={id}
                  hint={entries.length ? `${entries.length} entries, not ranked` : "no entries"} />
                {entries.length === 0
                  ? <p className="card-flat p-5 font-mono text-sm">No published entries for this suite.</p>
                  : <div className="grid gap-4">{entries.map((e) => <EntryCard key={e.entry_id} entry={e} />)}</div>}
              </section>
            );
          })}
          <p className="mt-10 text-sm text-[var(--color-ink-soft)]">
            Method: <a className="underline" href={`${REPO}/docs/methodology/FINREL.md`} target="_blank" rel="noreferrer">FinRel methodology</a>
            {" · "}Data: <a className="underline" href={`${REPO}/docs/methodology/FINREL_DATASET_CARD.md`} target="_blank" rel="noreferrer">dataset card</a> (CC BY 4.0)
          </p>
        </>
      )}
    </LabShell>
  );
}
