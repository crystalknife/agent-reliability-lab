import { Link } from "react-router-dom";
import { HEADLINE_COLUMNS, type FinrelResults } from "../lib/finrel";

const pct = HEADLINE_COLUMNS[0].format;

/** The model pilots on one suite: the share of tasks done, with its 95% interval. In order of title, never of score. */
export function Pilots({ results, suite }: { results: FinrelResults; suite: string }) {
  const pilots = results.entries
    .filter((e) => e.spec_id === suite && e.agent.kind === "model")
    .sort((a, b) => a.title.localeCompare(b.title, "en"));
  return (
    <div>
      <ul className="space-y-8">
        {pilots.map((e) => {
          const { value, ci95 } = e.headline.workflow_success;
          if (value === null) return null;
          const [low, high] = [ci95?.[0] ?? value, ci95?.[1] ?? value];
          return (
            <li key={e.entry_id}>
              <Link to={`/finrel#entry-${e.entry_id}`} className="group grid gap-x-8 gap-y-2 md:grid-cols-[17rem_1fr_9rem] md:items-center">
                <span>
                  <span className="block font-semibold wrap-anywhere group-hover:underline">{e.agent.model_id}</span>
                  <span className="block text-sm text-[var(--color-ink-faint)]">{e.episodes.valid} valid episodes</span>
                </span>
                <span className="relative block h-10 rounded-lg bg-[var(--color-paper-deep)]" aria-hidden="true">
                  <span className="absolute inset-y-0 left-1/2 w-px bg-[var(--color-line)]" />
                  <span className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-[var(--color-ink)]/30" style={{ left: pct100(low), right: pct100(1 - high) }} />
                  <span className="absolute top-1/2 size-4 -translate-1/2 rounded-full bg-[var(--color-ink)] ring-2 ring-white" style={{ left: pct100(value) }} />
                </span>
                <span className="tnum">
                  <span className="block text-2xl font-semibold tracking-tight">{pct(value)}</span>
                  <span className="block text-sm text-[var(--color-ink-faint)]">{ci95 ? `${pct(low)} to ${pct(high)}` : "no interval"}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <div aria-hidden="true" className="tnum mt-2 hidden text-sm text-[var(--color-ink-faint)] md:grid md:grid-cols-[17rem_1fr_9rem] md:gap-x-8">
        <span /><span className="flex justify-between"><span>0%</span><span>half of the tasks</span><span>100%</span></span>
      </div>
    </div>
  );
}

const pct100 = (x: number) => `${x * 100}%`;
