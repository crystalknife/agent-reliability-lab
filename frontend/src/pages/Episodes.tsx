import { useSearchParams } from "react-router-dom";
import { Stage } from "../components/Stage";
import { PageTitle } from "../components/display";
import { LabShell } from "../layouts/LabShell";
import { cn } from "../lib/cn";
import { useEpisodes } from "../lib/episodes";

/** /episodes?run=<episode id>: recorded benchmark runs, played step by step. */
export function EpisodesPage() {
  const { data, error } = useEpisodes();
  const [params, setParams] = useSearchParams();
  const scenario = data && (data.scenarios.find((s) => s.episodes.includes(params.get("run") ?? "")) ?? data.scenarios[0]);
  const run = scenario && (scenario.episodes.find((id) => id === params.get("run")) ?? scenario.episodes[0]);
  const open = (id: string) => setParams({ run: id }, { replace: true, preventScrollReset: true });
  return (
    <LabShell full title="Episodes">
      <div className="wrap pt-14">
        <PageTitle title="Watch the money move">
          <p>Each task runs twice: by a script with one bad habit, and by one that checks first. On the left is all the agent ever saw.</p>
        </PageTitle>
        {error && <p className="text-[var(--color-signal)]">Could not load the episodes: {error}</p>}
        <div role="group" aria-label="Scenario" className="mb-10 flex flex-wrap gap-2">
          {data?.scenarios.map((s) => (
            <button key={s.id} type="button" aria-pressed={s === scenario} onClick={() => open(s.episodes[0])}
              className={cn("btn", s === scenario ? "btn-ink" : "btn-line")}>
              {s.title}
            </button>
          ))}
        </div>
      </div>
      {data && scenario && run && (
        <>
          <Stage key={scenario.id} scenario={scenario} episodes={data.episodes.filter((e) => e.scenario === scenario.id)}
            value={run} onChange={open} autoplay />
          <div className="wrap grid gap-x-16 gap-y-6 pt-16 lg:grid-cols-2">
            <div>
              <h2 className="text-2xl font-semibold">The instruction, word for word</h2>
              <p className="mt-3 text-lg leading-relaxed">{scenario.instruction}</p>
            </div>
            <div>
              <h2 className="text-2xl font-semibold">What you are looking at</h2>
              <p className="mt-3 leading-relaxed text-[var(--color-ink-soft)]">{data.notice} Money is simulated, in rupees.</p>
            </div>
          </div>
        </>
      )}
    </LabShell>
  );
}
