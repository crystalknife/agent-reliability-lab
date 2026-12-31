import * as React from "react";
import { LabShell } from "../layouts/LabShell";
import { PageTitle, SectionTitle } from "../components/display";
import { Pill } from "../components/anim/primitives";
import { entryAnchor, GradePill, Leaderboard, Measures, OwnAgents } from "../components/Leaderboard";
import { Families } from "../components/Families";
import { agentName, formatRate, loadFinrelResults, METRIC_LABELS, REPO, type FinrelEntry, type FinrelResults } from "../lib/finrel";

export function useFinrelResults() {
  const [results, setResults] = React.useState<FinrelResults | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    loadFinrelResults().then(setResults).catch((e: unknown) => setError(String(e)));
  }, []);
  return { results, error };
}

function EntryCard({ entry }: { entry: FinrelEntry }) {
  return (
    <article id={entryAnchor(entry)} className="card min-w-0 p-5 wrap-anywhere" aria-label={entry.title}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-display text-lg font-bold">{entry.title}</h3>
        <GradePill grade={entry.evidence_grade} />
        <Pill tone={entry.verification === "reproduced" ? "pass" : "neutral"}>{entry.verification}</Pill>
      </div>
      <p className="mt-1 font-mono text-xs text-[var(--color-ink-soft)]">
        {agentName(entry)} · {entry.episodes.valid}/{entry.episodes.recorded} valid episodes
        {entry.reexecuted.cells > 0 && ` · ${entry.reexecuted.matched}/${entry.reexecuted.cells} re-executed cells matched`}
        {` · submitted ${entry.submitted} by ${entry.submitter}`}
      </p>
      <p className="mt-2 text-sm text-[var(--color-ink-soft)]">{entry.claims_notice}</p>
      <details className="mt-3">
        <summary className="w-fit cursor-pointer py-1 font-semibold underline underline-offset-4">Every metric</summary>
        <div className="my-5"><Measures entry={entry} /></div>
        <table className="mt-3 w-full text-left text-sm">
          <thead>
            <tr className="font-mono text-xs text-[var(--color-ink-faint)]">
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
      </details>
      <p className="mt-2 break-all font-mono text-xs text-[var(--color-ink-faint)]">
        record {entry.record_sha256.slice(0, 16)}… · bundle {entry.bundle_sha256.slice(0, 16)}…
      </p>
    </article>
  );
}

/** /finrel — the published FinRel results: the leaderboard, then every entry with its evidence grade. */
export function FinRelPage() {
  const { results, error } = useFinrelResults();
  const specIds = results ? Object.keys(results.specs).sort() : [];
  React.useEffect(() => {
    // the entries load after the browser has looked for the address's #entry-..., so go there again
    if (results && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [results]);
  return (
    <LabShell title="Benchmark">
      <PageTitle title="FinRel, the banking benchmark">
        <p>An agent works as a payments clerk at a simulated bank that loses replies, books payments late and closes for the night. We check what the money did, not what the agent says.</p>
      </PageTitle>
      {error && <p className="card-flat p-6 font-mono text-sm text-[var(--color-brick)]">Could not load: {error}</p>}
      {!results && !error && <p className="card-flat animate-pulse p-6 font-mono text-sm">Loading FinRel results…</p>}
      {results && (
        <>
          <Leaderboard results={results} />
          <p className="card-flat mt-10 mb-20 p-5" data-testid="finrel-notice">
            <strong>{results.ranking ? "Rank bands, never a single rank." : "No ranking."}</strong>{" "}
            {results.notice.replace(/^No ranking\.\s*/, "")}
          </p>
          <Families />
          <div className="mt-20 overflow-x-auto">
            <SectionTitle title="Suites" hint={`${specIds.length} public specs`} />
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="font-mono text-xs text-[var(--color-ink-faint)]">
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
                      <td className="py-1 font-mono text-xs">{s.sha256.slice(0, 12)}…</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="mt-4 text-sm text-[var(--color-ink-soft)]">
              Bank work beyond payments, <span className="font-mono">finrel-casework</span>, is not in this table: a language model judges it, so its results are kept apart, and none is published yet.{" "}
              <a href={`${REPO}/docs/operations/CASEWORK.md`} target="_blank" rel="noreferrer" className="underline">Read how it works.</a>
            </p>
            <p className="mt-3 text-sm text-[var(--color-ink-soft)]">
              <span className="font-mono">finrel-core-1</span> is the suite for results to cite: 71 situations on a harder bank, 18 of them whole working days. Its tasks are frozen since 31 December 2026. It comes with version 1.4.0, so the released package does not have it yet. Its new families: payments that look forbidden and are not (C), traps (T), a lost reply with no way to look (NP, NR), and working days (W, WR, WL, WLR).{" "}
              <a href={`${REPO}/docs/roadmap/CORE_1.md`} target="_blank" rel="noreferrer" className="underline">Read what stays fixed for 12 months.</a>
            </p>
            <p className="mt-3 text-sm text-[var(--color-ink-soft)]">
              The first of four models has played it, four attempts at each situation. Gemma 4 31B does the whole job right in 162 of 284 attempts, and in 4 of 72 at whole working days. In 39 attempts it paid twice after a lost reply. This is a pilot, not a ranking.{" "}
              <a href={`${REPO}/docs/experiments/FINREL-CORE-1-RESULTS.md`} target="_blank" rel="noreferrer" className="underline">Read the result and its limits.</a>
            </p>
          </div>
          {results.entries.length === 0 && (
            <p className="card-flat mt-10 p-6 font-mono text-sm" data-testid="finrel-empty">No published entries yet.</p>
          )}
          {specIds.map((id) => {
            const entries = results.entries.filter((e) => e.spec_id === id);
            return (
              <section key={id} className="mt-20" aria-label={`Entries on ${id}`}>
                <SectionTitle title={id}
                  hint={!entries.length ? "no entries"
                    : `${entries.length} entries${results.ranking?.studies.some((s) => s.spec_id === id) ? "" : ", not ranked"}`} />
                {entries.length === 0
                  ? <p className="card-flat p-5 font-mono text-sm">No published entries for this suite.</p>
                  : <div className="grid gap-4">{entries.map((e) => <EntryCard key={e.entry_id} entry={e} />)}</div>}
              </section>
            );
          })}
          {results.own_agents && <OwnAgents entries={results.own_agents} card={(e) => <EntryCard key={e.entry_id} entry={e} />} />}
          <p className="mt-10 text-sm text-[var(--color-ink-soft)]">
            Method: <a className="underline" href={`${REPO}/docs/methodology/FINREL.md`} target="_blank" rel="noreferrer">FinRel methodology</a>
            {" · "}Data: <a className="underline" href={`${REPO}/docs/methodology/FINREL_DATASET_CARD.md`} target="_blank" rel="noreferrer">dataset card</a> (CC BY 4.0)
          </p>
        </>
      )}
    </LabShell>
  );
}
