import * as React from "react";
import { Link } from "react-router-dom";
import { Deck } from "../components/Deck";
import { Loading } from "../components/display";
import { Pilots } from "../components/Pilots";
import { Stage } from "../components/Stage";
import { TrialWall } from "../components/Trials";
import { GITHUB, LabShell, REVIEW } from "../layouts/LabShell";
import { useEpisodes } from "../lib/episodes";
import { useFinrelResults } from "./FinRel";

/** The newest suite that models have played, and the newest suite of tasks. */
const PILOT_SUITE = "finrel-0.7-dev", SUITE = "finrel-0.8-dev";

/** A block drawn from its three visible faces. Units: the width of a cell of the drawing. */
function Block({ x, y, z = 0, w = 1, d = 1, h, hot }: { x: number; y: number; z?: number; w?: number; d?: number; h: number; hot?: boolean }) {
  const at = (px: number, py: number, pz: number) => `${150 + (px - py) * 34},${96 + (px + py) * 19 - pz * 38}`;
  const face = (...points: string[]) => <polygon points={points.join(" ")} />;
  return (
    <g fill={hot ? "var(--color-hot)" : "#fff"} stroke="var(--color-ink)" strokeWidth="1.75" strokeLinejoin="round">
      {face(at(x, y + d, z + h), at(x + w, y + d, z + h), at(x + w, y + d, z), at(x, y + d, z))}
      {face(at(x + w, y, z + h), at(x + w, y + d, z + h), at(x + w, y + d, z), at(x + w, y, z))}
      {face(at(x, y, z + h), at(x + w, y, z + h), at(x + w, y + d, z + h), at(x, y + d, z + h))}
    </g>
  );
}

const PARTS = [
  {
    title: "A bank that misbehaves",
    body: "Meridian is a simulated bank with a real ledger. It loses requests, loses replies, books payments late, returns money and closes for the night, on cue and the same way every time.",
    art: <>{[0, 1, 2].flatMap((x) => [0, 1, 2].map((y) => <Block key={`${x}${y}`} x={x - 1} y={y - 1} w={0.86} d={0.86} h={x === 2 && y === 1 ? 0.95 : 0.22} hot={x === 2 && y === 1} />))}</>,
  },
  {
    title: "An agent with real tools",
    body: "The agent reads invoices and policy, drafts, submits and releases payments, reconciles and escalates. It sees only what the bank answers, as a person at a desk would.",
    art: <><Block x={-1} y={-1} w={2.6} d={2.6} h={0.2} /><Block x={-0.6} y={-0.6} z={0.2} w={0.7} d={0.7} h={1.5} /><Block x={0.55} y={-0.6} z={0.2} w={0.7} d={0.7} h={0.8} /><Block x={0.55} y={0.55} z={0.2} w={0.7} d={0.7} h={0.5} hot /></>,
  },
  {
    title: "Two checkers that must agree",
    body: "A grader and an independent oracle each judge the ledger, the approvals and the agent's own report. No language model is a judge here, and a recorded run can be executed again to check it.",
    art: <><Block x={-1.2} y={-0.2} w={1} d={1} h={1.3} /><Block x={0.6} y={-0.2} w={1} d={1} h={1.3} /><Block x={-0.6} y={-0.2} z={1.3} w={1.6} d={1} h={0.3} hot /></>,
  },
];

function Api() {
  const [reply, setReply] = React.useState<string | null>(null);
  React.useEffect(() => {
    const start = performance.now();
    fetch("/api/v1/health")
      .then((res) => res.json() as Promise<{ status: string; commit: string | null }>)
      .then((h) => setReply(`${h.status}, commit ${h.commit?.slice(0, 7) ?? "not stamped"}, ${Math.round(performance.now() - start)} ms`))
      .catch(() => setReply("no answer from this host"));
  }, []);
  return (
    <div className="on-dark min-w-0 rounded-2xl bg-[var(--color-stage)] p-6 text-white sm:p-8">
      <p className="text-sm text-white/70">Just now, from your browser</p>
      <pre className="mt-4 overflow-x-auto font-mono text-sm leading-loose">
        <code>{"GET /api/v1/health\n"}<span className="text-white/70">{reply ?? "…"}</span>{"\n\nGET /api/v1/leaderboard?agent=model\nGET /api/v1/episodes/lost-reply.careful/stream"}</code>
      </pre>
      <Link to="/docs#api" className="btn btn-line mt-6">Read the API guide</Link>
    </div>
  );
}

export function HomePage() {
  const { data, error } = useEpisodes();
  const { results, error: noResults } = useFinrelResults();
  const [run, setRun] = React.useState("lost-reply.naive_retry");
  const scenario = data?.scenarios.find((s) => s.episodes.includes(run));
  const suite = results?.specs[SUITE];
  const heldout = Object.values(results?.specs ?? {}).reduce((n, s) => n + (s.heldout_registered ?? 0), 0);
  const pilots = results?.entries.filter((e) => e.spec_id === PILOT_SUITE && e.agent.kind === "model") ?? [];
  const underHalf = pilots.length > 1 && pilots.every((e) => (e.headline.workflow_success.value ?? 1) < 0.5);
  return (
    <LabShell full>
      <section aria-label="Introduction" className="overflow-clip pt-16 text-center sm:pt-20">
        <h1 className="wrap text-[clamp(2.75rem,7.3vw,6.9rem)] leading-[0.95] font-medium tracking-[-0.06em]">
          The bank timed out. <br className="max-md:hidden" />Did the agent pay twice?
        </h1>
        <p className="wrap mt-7 max-w-2xl text-lg leading-relaxed text-[var(--color-ink-soft)] sm:text-xl">
          We test AI agents on banking work where one lost reply can move the money again. The benchmark, the checkers and the results are open.
        </p>
        <div className="wrap mt-8 flex flex-wrap justify-center gap-3">
          <Link to="/episodes" className="btn btn-ink">Watch an episode</Link>
          <Link to="/finrel" className="btn btn-line">See the results</Link>
        </div>
        <div className="mt-6 min-h-[28rem]">
          {data && <Deck scenarios={data.scenarios} />}
          {!data && !error && <div className="wrap pt-16"><Loading what="the episodes" /></div>}
          {error && <p className="wrap pt-16 text-[var(--color-signal)]">Could not load the episodes: {error}</p>}
        </div>
      </section>

      {data && scenario && (
        <Stage scenario={scenario} episodes={data.episodes.filter((e) => e.scenario === scenario.id)} value={run} onChange={setRun} autoplay />
      )}

      <section className="wrap pt-28" aria-labelledby="how">
        <h2 id="how" className="h-band max-w-3xl">A plausible answer is not a finished job. We check the ledger.</h2>
        <div className="mt-12 grid overflow-hidden rounded-2xl border border-[var(--color-line)] md:grid-cols-3">
          {PARTS.map((p) => (
            <div key={p.title} className="border-[var(--color-line)] p-7 max-md:border-b max-md:last:border-b-0 md:border-r md:last:border-r-0">
              <svg viewBox="0 0 300 220" className="mx-auto block w-full max-w-xs" aria-hidden="true">{p.art}</svg>
              <h3 className="mt-6 text-xl font-semibold">{p.title}</h3>
              <p className="mt-2 leading-relaxed text-[var(--color-ink-soft)]">{p.body}</p>
            </div>
          ))}
        </div>
        {noResults && <p className="mt-14 text-[var(--color-signal)]">Could not load the benchmark's results, so its figures and the model pilots are missing here: {noResults}</p>}
        {!results && !noResults && <div className="mt-14"><Loading what="the benchmark's results" /></div>}
        {suite && results && (
          <dl className="tnum mt-14 grid grid-cols-2 gap-x-6 gap-y-10 lg:grid-cols-4">
            {([[suite.templates, "public tasks in the newest suite"], [suite.families.length, "families of tasks"],
              [heldout, "held-out tasks in the other suites, known only by their digest"], [results.entries.length, "published entries, each with its record"]] as const)
              .map(([n, label]) => (
                <div key={label} className="flex flex-col-reverse justify-end">
                  <dt className="mt-2 max-w-52 leading-snug text-[var(--color-ink-soft)]">{label}</dt>
                  <dd className="text-6xl font-medium tracking-[-0.05em] sm:text-7xl">{n}</dd>
                </div>
              ))}
          </dl>
        )}
      </section>

      {results && pilots.length > 0 && (
        <section className="wrap pt-28" aria-labelledby="pilots">
          <div className="grid gap-x-16 gap-y-6 lg:grid-cols-[3fr_2fr] lg:items-end">
            <h2 id="pilots" className="h-band">
              {underHalf ? "Every open model we tried finished fewer than half of the tasks." : "What open models can do so far."}
            </h2>
            <p className="leading-relaxed text-[var(--color-ink-soft)]">
              Share of tasks finished without breaking a rule, on {PILOT_SUITE}, with 95% intervals. These are pilots: one model, one
              setup, one seed. <strong className="text-[var(--color-ink)]">Not a ranking</strong>; the order is alphabetical.
            </p>
          </div>
          <div className="mt-12"><Pilots results={results} suite={PILOT_SUITE} /></div>
          <Link to="/finrel" className="btn btn-line mt-12">Open the full results</Link>
        </section>
      )}

      <section className="wrap pt-28" aria-labelledby="trials">
        <div className="mb-10 grid gap-x-16 gap-y-6 lg:grid-cols-[3fr_2fr] lg:items-end">
          <h2 id="trials" className="h-band">Every square is a trial you can open.</h2>
          <p className="leading-relaxed text-[var(--color-ink-soft)]">
            Before the bank came MiniBank: ten small tasks, one local model, two harnesses. Each trial keeps its steps, its final answer
            and the checker's reasons.
          </p>
        </div>
        <TrialWall />
      </section>

      <section className="on-dark mt-28 bg-[var(--color-stage)] py-24 text-white sm:py-32" aria-labelledby="bankers">
        <div className="wrap grid items-end gap-x-16 gap-y-8 lg:grid-cols-[3fr_2fr]">
          <h2 id="bankers" className="h-page">Do you work in bank payments?</h2>
          <div className="max-w-md">
            <p className="text-lg leading-relaxed text-white/80">
              We wrote these tasks without a banker. Look at a few, and tell us where a real operator would do it differently.
            </p>
            <Link to={REVIEW} reloadDocument className="btn btn-ink mt-8">Review the tasks</Link>
          </div>
        </div>
      </section>

      <section className="wrap grid gap-12 pt-28 lg:grid-cols-2 lg:items-center" aria-labelledby="open">
        <div>
          <h2 id="open" className="h-band">Take the tasks, the code and the data.</h2>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-[var(--color-ink-soft)]">
            The benchmark runs on a laptop with nothing but Python. A free, read-only API serves every result on this site and needs no key. Test your own agent, get pass, fail or not enough evidence by limits you set first, or try 50 pieces of bank work beyond payments, which a model judges.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href={GITHUB} target="_blank" rel="noreferrer" className="btn btn-ink">Get the code</a>
            <Link to="/docs" className="btn btn-line">Read the docs</Link>
          </div>
        </div>
        <Api />
      </section>
    </LabShell>
  );
}
