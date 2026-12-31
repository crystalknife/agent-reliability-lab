import * as React from "react";
import { Link } from "react-router-dom";
import { PageTitle } from "../components/display";
import { LabShell } from "../layouts/LabShell";
import { REPO } from "../lib/finrel";

/** The same list as in public/_worker.js (a test compares them), with an address to try. */
export const API: { path: string; what: string; example?: string }[] = [
  { path: "/api/v1/health", what: "Is the API up, and which commit is it", example: "/api/v1/health" },
  { path: "/api/v1/suites", what: "The public task suites, with their digests", example: "/api/v1/suites" },
  { path: "/api/v1/leaderboard", what: "Published entries with their headline numbers. Filters: suite, evidence, agent",
    example: "/api/v1/leaderboard?suite=finrel-0.2-dev&agent=model" },
  { path: "/api/v1/entries/{id}", what: "One published entry, with every metric", example: "/api/v1/entries/ref-careful-finrel-0.2-dev" },
  { path: "/api/v1/experiments", what: "The MiniBank experiments", example: "/api/v1/experiments" },
  { path: "/api/v1/experiments/{id}", what: "One experiment, with a row for each trial", example: "/api/v1/experiments/exp-001" },
  { path: "/api/v1/episodes", what: "Recorded episodes, by scenario", example: "/api/v1/episodes" },
  { path: "/api/v1/episodes/{id}", what: "One episode: what the agent was told, and what the bank did", example: "/api/v1/episodes/lost-reply.careful" },
  { path: "/api/v1/episodes/{id}/stream", what: "The same episode as server-sent events. Option: pace, in milliseconds",
    example: "/api/v1/episodes/lookalike.careful/stream?pace=200" },
  { path: "/api/v1/live", what: "The newest runs the maintainers have published, also while they execute", example: "/api/v1/live" },
  // no example: no run is there for ever
  { path: "/api/v1/live/{id}", what: "One of them, by an id from that list: progress, totals, and its latest trials" },
];

export const GUIDES: { title: string; docs: [string, string, string][] }[] = [
  { title: "Understand the benchmark", docs: [
    ["FinRel methodology", "What is measured, how, and what the numbers do not say", "docs/methodology/FINREL.md"],
    ["Dataset card", "The suites, their splits, licence and limits", "docs/methodology/FINREL_DATASET_CARD.md"],
    ["The core suite", "71 situations that stay fixed for 12 months, from version 1.4.0", "docs/roadmap/CORE_1.md"],
    ["The core suite's first result", "Gemma 4 31B, the first of four models. A pilot, not a ranking", "docs/experiments/FINREL-CORE-1-RESULTS.md"],
    ["The checkers, tested", "Four sets of cases by authors who had not seen them", "docs/roadmap/FRESH_SETS.md"],
    ["The full index", "Every document of the project, by what you want to do", "docs/README.md"],
  ] },
  { title: "Work with it", docs: [
    ["Read me first", "Install, run, and test in a few minutes", "README.md"],
    ["Test your own agent", "Connect a finished agent, by MCP or plain HTTP", "docs/operations/OWN_AGENT.md"],
    ["A result to decide on", "Pass, fail or not enough evidence, by limits you set first", "docs/operations/DECISION.md"],
    ["Bank work beyond payments", "50 tasks after the Bank-World paper, judged by a model", "docs/operations/CASEWORK.md"],
    ["FinRel in Harbor", "The same episodes in a tool you may already use", "docs/operations/HARBOR.md"],
    ["Use a free GPU", "A notebook that runs an open model on a whole suite", "docs/operations/FREE_GPU.md"],
    ["Send in your run", "What to send, and how it is checked", "docs/operations/SUBMISSIONS.md"],
    ["Contributing", "How changes are made and reviewed", "CONTRIBUTING.md"],
    ["Live runs", "Watch your own runs while they happen, on your machine", "docs/live-dashboard.md"],
  ] },
  { title: "See how it is run", docs: [
    ["The public API", "How it works, its limits, and what it costs: nothing", "docs/deployment/PUBLIC_API.md"],
    ["Hosting at no cost", "Cloudflare Pages and the free limits", "docs/deployment/ZERO_COST_TARGET_ARCHITECTURE.md"],
    ["Security", "What is checked before every release", "docs/deployment/SECURITY_CHECKLIST.md"],
    ["Changelog", "Every release and what changed", "CHANGELOG.md"],
    ["What comes next", "The planned releases, and what each one waits for", "docs/roadmap/RELEASE_PLAN.md"],
  ] },
];

function Try() {
  const [at, setAt] = React.useState(API[2].example!);
  const [reply, setReply] = React.useState("Press Send to call the API from your browser.");
  const [busy, setBusy] = React.useState(false);
  const send = async () => {
    setBusy(true);
    setReply("");
    try {
      const res = await fetch(at, { headers: { Accept: "application/json" } });
      if (!res.body || res.headers.get("Content-Type")?.includes("html")) throw new Error("this host serves the site without the API");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      for (let text = `HTTP ${res.status}\n\n`; ;) {
        const { done, value } = await reader.read();
        if (done) break;
        text += value;
        setReply(text.length > 6000 ? `${text.slice(0, 6000)}\n… (open the address to see all of it)` : text);
      }
    } catch (e) {
      setReply(`No answer: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="on-dark min-w-0 rounded-2xl bg-[var(--color-stage)] p-6 text-white sm:p-8 lg:sticky lg:top-24">
      <label htmlFor="try" className="font-semibold">Try it</label>
      <div className="mt-3 flex flex-wrap gap-2">
        <select id="try" value={at} onChange={(e) => setAt(e.target.value)}
          className="min-h-11 min-w-0 flex-1 rounded-[10px] border border-white/60 bg-[var(--color-ink)] px-3 font-mono text-sm">
          {API.flatMap((e) => e.example ?? []).map((at) => <option key={at} value={at}>{at.replace("/api/v1", "")}</option>)}
        </select>
        <button type="button" className="btn btn-ink" onClick={send} disabled={busy}>{busy ? "Waiting…" : "Send"}</button>
      </div>
      <pre tabIndex={0} aria-label="Answer of the API" data-lenis-prevent className="mt-5 h-96 overflow-auto rounded-xl bg-black/40 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere">{reply}</pre>
    </div>
  );
}

function Fact({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-t border-[var(--color-ink)] pt-5">
      <h3 className="text-xl font-semibold">{title}</h3>
      <p className="mt-2 leading-relaxed text-[var(--color-ink-soft)]">{children}</p>
    </div>
  );
}

export function DocsPage() {
  return (
    <LabShell title="Docs">
      <PageTitle title="How the lab works">
        <p>What we measure and why, how to run it yourself, and an open API for every number on this site.</p>
      </PageTitle>

      <section aria-labelledby="about">
        <h2 id="about" className="sr-only">About the lab</h2>
        <div className="grid gap-x-12 gap-y-10 md:grid-cols-2">
          <Fact title="Why it exists">
            A plausible final answer does not mean the job was done. An agent may have skipped a lookup, cited a number it never saw, or
            paid twice and reported once. We look at the whole run: the evidence, the tools, the money and the report.
          </Fact>
          <Fact title="FinRel, the banking benchmark">
            An agent works as a payments clerk at Meridian, a simulated bank with a double-entry ledger, approval rules, payment rails and
            business hours. Faults are planned in advance, so every agent meets the same lost reply at the same step.{" "}
            <Link to="/finrel" className="underline">See the suites and results.</Link>
          </Fact>
          <Fact title="MiniBank, the first experiments">
            Ten small read-only tasks over a tiny bank: balances, sums, waiver rules. They measure whether an agent gathers the evidence its
            answer needs, and compare our own harness with LangChain. <Link to="/experiments" className="underline">Open the experiments.</Link>
          </Fact>
          <Fact title="How a run is judged">
            FinRel is judged by rules, never by another language model: a grader and an independent oracle must agree. Faults of a provider
            or of our own system are recorded and left out of the rate; they are never charged to the agent. One suite is different:
            casework, bank work beyond payments, needs a model as a judge, so its results are kept apart.
          </Fact>
          <Fact title="What the numbers can say">
            Each entry carries its grade of evidence. Harness validation: scripts that test the benchmark. Pilot: one model on one setup,
            descriptive only. Confirmatory: a study whose plan was registered before its first run. Only the last kind can rank agents, and
            none has been published yet.
          </Fact>
          <Fact title="What stays private">
            Held-out tasks are published only as digests, so nobody can train on them. The raw model text of FinRel runs is not published. Nothing here holds
            real accounts or customer data.
          </Fact>
        </div>
      </section>

      <section id="run" aria-labelledby="run-title" className="pt-24">
        <h2 id="run-title" className="h-band">Run it on your own machine</h2>
        <div className="mt-8 grid gap-10 lg:grid-cols-2">
          <pre className="rounded-2xl bg-[var(--color-stage)] p-6 font-mono text-sm leading-loose whitespace-pre-wrap wrap-anywhere text-white sm:p-8"><code>{`pip install finrel

python -m minilab.finbench run --spec finrel-0.2-dev --agent reference:careful`}</code></pre>
          <div className="space-y-4 self-center leading-relaxed text-[var(--color-ink-soft)]">
            <p>The core needs only Python 3.10 or newer: no account, no key and no graphics card. This runs a scripted agent through 96 episodes, so you can check the setup before you connect a model.</p>
            <p>To test a model, serve it on your own machine and point the runner at it. The read-me has each step.</p>
            <p>You have a finished agent? <a className="underline" href={`${REPO}/docs/operations/OWN_AGENT.md`} target="_blank" rel="noreferrer">Connect it by MCP or plain HTTP</a>, whatever language it is written in.</p>
          </div>
        </div>
      </section>

      <section id="api" aria-labelledby="api-title" className="pt-24">
        <h2 id="api-title" className="h-band">The public API</h2>
        <p className="mt-5 max-w-2xl text-lg leading-relaxed text-[var(--color-ink-soft)]">
          Free, no key, open to any website. Answers are JSON; an episode can also be streamed one step at a time. It runs on a
          free plan with a daily limit, so keep a copy of what you fetch.
        </p>
        <div className="mt-10 grid items-start gap-10 lg:grid-cols-2">
          <ul className="border-t border-[var(--color-line)]">
            {API.map((e) => (
              <li key={e.path} className="border-b border-[var(--color-line)] py-4">
                {e.example ? (
                  <a href={e.example} target="_blank" rel="noreferrer" className="font-mono text-[0.95rem] font-medium wrap-anywhere underline decoration-[var(--color-line)] underline-offset-4 hover:decoration-current">{e.path}</a>
                ) : <span className="font-mono text-[0.95rem] font-medium wrap-anywhere">{e.path}</span>}
                <p className="mt-1 text-[0.95rem] text-[var(--color-ink-soft)]">{e.what}</p>
              </li>
            ))}
          </ul>
          <Try />
        </div>
      </section>

      <section aria-labelledby="guides" className="pt-24">
        <h2 id="guides" className="h-band">All the documents</h2>
        <div className="mt-10 grid gap-x-10 gap-y-12 md:grid-cols-3">
          {GUIDES.map((g) => (
            <div key={g.title}>
              <h3 className="text-xl font-semibold">{g.title}</h3>
              <ul className="mt-4 space-y-5">
                {g.docs.map(([name, what, path]) => (
                  <li key={path}>
                    <a href={`${REPO}/${path}`} target="_blank" rel="noreferrer" className="font-medium underline underline-offset-4">{name}</a>
                    <p className="text-[0.95rem] text-[var(--color-ink-soft)]">{what}</p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </LabShell>
  );
}
