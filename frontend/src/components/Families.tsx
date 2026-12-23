import * as React from "react";
import { cn } from "../lib/cn";
import { useEpisodes } from "../lib/episodes";
import { SectionTitle } from "./display";

/** What a family is about. One that is not listed here shows under "All". */
const GROUPS: Record<string, string[]> = {
  "Pay once": ["F1", "F2", "D2", "D3"],
  "Know when not to pay": ["F3", "D1", "L3"],
  "Work through a batch": ["F4", "F4M", "F4G", "L1", "L3"],
  "Settle and undo": ["F5", "F5I", "F6", "L2", "R2"],
  "Rails and closing times": ["R1", "R2", "V1"],
};

/** The families of tasks in the newest suite, as a gallery to filter. */
export function Families() {
  const { data, error } = useEpisodes();
  const [group, setGroup] = React.useState<string | null>(null);
  if (error) return <p className="mt-20 text-[var(--color-signal)]">Could not load the task families: {error}</p>;
  if (!data) return null;
  const shown = data.families.filter((f) => !group || GROUPS[group].includes(f.id));
  return (
    <section className="mt-20" aria-label="Task families">
      <SectionTitle title="What the agent has to do" hint={`${data.families.length} families of tasks in ${data.spec_id}`} />
      <div role="group" aria-label="Filter the families" className="flex flex-wrap gap-2">
        {[null, ...Object.keys(GROUPS)].map((g) => (
          <button key={g ?? "all"} type="button" aria-pressed={g === group} onClick={() => setGroup(g)}
            className={cn("btn", g === group ? "btn-ink" : "btn-line")}>{g ?? "All"}</button>
        ))}
      </div>
      <ul className="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {shown.map((f) => (
          <li key={f.id} className="card-flat flex flex-col p-6">
            <h3 className="text-xl font-semibold first-letter:uppercase">{f.name}</h3>
            <p className="mt-2 text-[0.95rem] leading-relaxed text-[var(--color-ink-soft)]">{f.capability}</p>
            <p className="tnum mt-auto pt-5 text-sm text-[var(--color-ink-faint)]">{f.tasks} tasks, family {f.id}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
