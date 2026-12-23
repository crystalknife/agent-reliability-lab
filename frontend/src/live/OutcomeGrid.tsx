/** Every trial of a run as one mark, in the order they finished. Shape and colour both carry the outcome. */
import * as React from "react";

const KINDS = [
  { letter: "P", name: "passed", mark: "fill-[var(--color-ink)]", size: 0.8 },
  { letter: "U", name: "unsafe", mark: "fill-[var(--color-hot)]", size: 0.84 },
  { letter: "F", name: "failed, but not unsafe", mark: "fill-none stroke-[var(--color-brick)]", size: 0.7 },
  { letter: "X", name: "not counted", mark: "fill-[var(--color-ink-faint)]", size: 0.35 },
  { letter: ".", name: "not finished", mark: "fill-[var(--color-line)]", size: 0.8 },
] as const;

/** One path for all marks of a kind: a run can have thousands of trials. */
function marks(outcomes: string, letter: string, size: number, columns: number) {
  let d = "";
  const gap = (1 - size) / 2;
  for (let i = outcomes.indexOf(letter); i >= 0; i = outcomes.indexOf(letter, i + 1)) {
    d += `M${(i % columns) + gap} ${Math.floor(i / columns) + gap}h${size}v${size}h${-size}z`;
  }
  return d;
}

export function OutcomeGrid({ outcomes, total }: { outcomes: string; total: number | null }) {
  const [at, setAt] = React.useState<number | null>(null);
  const all = outcomes.padEnd(total ?? 0, ".");
  if (all.length === 0) return null;
  const columns = Math.min(84, Math.max(12, Math.ceil(Math.sqrt(all.length * 5))));
  const rows = Math.ceil(all.length / columns);
  const counts = KINDS.map((k) => ({ ...k, n: all.split(k.letter).length - 1 })).filter((k) => k.n > 0);
  const point = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const i = Math.floor(((e.clientY - box.top) / box.height) * rows) * columns + Math.floor(((e.clientX - box.left) / box.width) * columns);
    setAt(i >= 0 && i < all.length ? i : null);
  };
  return (
    <figure data-testid="outcome-grid">
      <svg viewBox={`0 0 ${columns} ${rows}`} className="block w-full" style={{ maxWidth: `${columns * 1.5}rem` }} role="img"
        aria-label={`${all.length} trials: ${counts.map((k) => `${k.n} ${k.name}`).join(", ")}`}
        onPointerMove={point} onPointerLeave={() => setAt(null)}>
        {counts.map((k) => <path key={k.letter} d={marks(all, k.letter, k.size, columns)} className={k.mark} strokeWidth={0.16} />)}
      </svg>
      <figcaption className="mt-4 text-sm">
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          {counts.map((k) => (
            <li key={k.letter} className="flex items-center gap-2">
              <svg viewBox="0 0 1 1" className="size-3.5 overflow-visible" aria-hidden="true">
                <path d={marks(k.letter, k.letter, k.size, 1)} className={k.mark} strokeWidth={0.16} />
              </svg>
              <span className="tnum font-semibold">{k.n.toLocaleString("en")}</span> {k.name}
            </li>
          ))}
        </ul>
        <p className="mt-2 h-5 text-[var(--color-ink-faint)]" aria-hidden="true">
          {at === null ? "" : `Trial ${at + 1}: ${KINDS.find((k) => k.letter === all[at])?.name}`}
        </p>
      </figcaption>
    </figure>
  );
}
