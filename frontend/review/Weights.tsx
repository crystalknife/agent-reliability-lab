import { numberOk } from "./answers";
import content from "./content.json";
import { END, SHORT, TIERS, type Review } from "./review";
import { Note } from "./Task";

const round = (x: number) => Number(x.toPrecision(2)).toLocaleString("en-IN", { maximumFractionDigits: 1 });

export function WeightsPage({ review }: { review: Review }) {
  const { weights, note } = review.saved.typed;
  const given = TIERS.map((t) => (weights[t.id].trim() && numberOk(weights[t.id]) ? Number(weights[t.id]) : null));
  const rated = given.filter((x) => x !== null), most = Math.max(...rated, 0), least = Math.min(...rated.filter((x) => x > 0));
  const compared = (x: number | null) => {
    if (x === null) return "";
    if (x === 0) return "Not serious at all";
    if (rated.length < 2) return "Now the others, compared with this one";
    return x === least ? "The least serious so far" : `${round(x / least)} times as serious as the least`;
  };
  return (
    <div className="wrap pt-14">
      <p className="text-[0.95rem]"><strong>Part 2.</strong> Five numbers.</p>
      <h1 tabIndex={-1} className="h-page mt-3">Which mistakes are worse?</h1>
      <p className="mt-6 max-w-3xl text-lg leading-relaxed text-[var(--color-ink-soft)]">{content.weigh}</p>
      <ol className="mt-12 grid gap-px overflow-hidden rounded-3xl border border-[var(--color-line)] bg-[var(--color-line)]">
        {TIERS.map((t, i) => {
          const typed = weights[t.id], wrong = typed.trim() !== "" && given[i] === null;
          return (
            <li key={t.id} className="grid items-start gap-x-12 gap-y-5 bg-white p-6 sm:p-8 md:grid-cols-[1fr_20rem]">
              <div>
                <label htmlFor={`weight-${t.id}`} className="font-display block text-2xl font-semibold tracking-tight first-letter:uppercase">{t.name}</label>
                <p id={`weight-${t.id}-help`} className="mt-2 max-w-2xl leading-relaxed text-[var(--color-ink-soft)]">{t.classes.join(". ")}.</p>
              </div>
              <div>
                <input id={`weight-${t.id}`} className="field tnum text-3xl font-medium" inputMode="decimal" autoComplete="off" value={typed} aria-invalid={wrong}
                  aria-describedby={`weight-${t.id}-help weight-${t.id}-now`}
                  onChange={(e) => review.type({ weights: { ...weights, [t.id]: e.target.value } })} />
                <div className="mt-3 h-3 overflow-hidden rounded-full bg-[var(--color-paper-deep)]" aria-hidden="true">
                  <div className="bar-fill h-full rounded-full bg-[var(--color-hot)]" style={{ width: `${most ? (given[i] ?? 0) / most * 100 : 0}%` }} />
                </div>
                <p id={`weight-${t.id}-now`} className="mt-2 min-h-6 text-[0.95rem] text-[var(--color-ink-soft)]">
                  {wrong ? <strong className="text-[var(--color-signal)]">Please use digits, 0 or more, with a point for decimals.</strong> : compared(given[i])}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
      <div className="card-flat mt-4 rounded-3xl p-6 sm:p-10">
        <Note id="weights-note" title="How you decided (optional)" value={note} onChange={(text) => review.type({ note: text })} />
      </div>
      <div className="mt-6 flex justify-between gap-3">
        <a href={`#task-${SHORT}`} className="btn btn-line">Previous</a>
        <a href="#send" className="btn btn-ink">Next: review and {END}</a>
      </div>
    </div>
  );
}
