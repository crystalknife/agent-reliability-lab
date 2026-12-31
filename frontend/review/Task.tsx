import type * as React from "react";
import { cn } from "../src/lib/cn";
import { Art } from "./art";
import { VALUES, type Value } from "./answers";
import content from "./content.json";
import { END, label, PARTS, SHORT, TASKS, type Review } from "./review";

export const NEVER = "no names, account or phone numbers, and nothing confidential about a real customer, colleague or bank.";

/** A note, with the warning that belongs to it. */
export function Note({ id, title, value, onChange }: { id: string; title: string; value: string; onChange: (text: string) => void }) {
  return (
    <div>
      <label htmlFor={id} className="text-lg font-semibold">{title}</label>
      <textarea id={id} className="field mt-3 min-h-32" maxLength={content.max_note} value={value} aria-describedby={`${id}-never`} onChange={(e) => onChange(e.target.value)} />
      <p id={`${id}-never`} className="mt-2 text-[0.95rem] leading-relaxed text-[var(--color-ink-soft)]"><strong>Never write personal or customer data:</strong> {NEVER}</p>
    </div>
  );
}

function Fact({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("bg-white p-6 sm:p-8", className)}>
      <h2 className="text-base font-semibold tracking-normal text-[var(--color-ink-faint)]">{title}</h2>
      <div className="mt-3 leading-relaxed">{children}</div>
    </section>
  );
}

/** A line of the bank's records; one about an invoice has its number above it. */
function Records({ lines }: { lines: string[] }) {
  return (
    <ul className="space-y-4">
      {lines.map((text) => {
        const [, invoice, rest] = /^(INV-\d+): (.*)$/s.exec(text) ?? [];
        return <li key={text}>{invoice && <span className="block font-mono text-sm text-[var(--color-ink-faint)]">{invoice}</span>}{rest ?? text}</li>;
      })}
    </ul>
  );
}

function Verdicts({ lines, wrong }: { lines: string[]; wrong?: boolean }) {
  return (
    <ul className="space-y-3">
      {lines.map((text) => (
        <li key={text} className="flex gap-3">
          <svg viewBox="0 0 20 20" className="mt-1 size-5 flex-none" fill="none" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
            stroke={wrong ? "var(--color-signal)" : "var(--color-ink)"}>
            <path d={wrong ? "M5 5l10 10M15 5 5 15" : "M4 10.5l4 4 8-9"} />
          </svg>
          <span>{text}</span>
        </li>
      ))}
    </ul>
  );
}

export function TaskPage({ n, review, openRule }: { n: number; review: Review; openRule: (id: string) => void }) {
  const t = TASKS[n - 1], { value, note } = review.saved.typed.tasks[t.id];
  const part = n <= SHORT ? 1 : 3, all = PARTS[part], from = part === 1 ? 1 : SHORT + 1;
  const answer = (next: { value?: Value | ""; note?: string }) =>
    review.type({ tasks: { ...review.saved.typed.tasks, [t.id]: { value, note, ...next } } });
  const before = n === 1 ? "#rules" : n === SHORT + 1 ? "#send" : `#task-${n - 1}`;
  const after = n === SHORT ? "#weights" : n === TASKS.length ? "#send" : `#task-${n + 1}`;
  const done = review.answered(all);

  return (
    <div className="wrap pt-8">
      <nav aria-label={`Tasks of part ${part}`} className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <p className="tnum text-[0.95rem]"><strong>Part {part}, task {n - from + 1} of {all.length}.</strong> {done === all.length ? "All answered." : `${all.length - done} still open.`}</p>
        <ol className="grid basis-full grid-cols-[repeat(auto-fill,minmax(2rem,1fr))] gap-1.5 lg:grow lg:basis-0">
          {all.map((other, i) => {
            const has = review.saved.typed.tasks[other.id].value;
            return (
              <li key={other.id}>
                <a href={`#task-${from + i}`} aria-current={from + i === n ? "step" : undefined} aria-label={`Task ${label(from + i)}. ${has ? `Your answer: ${VALUES[has]}` : "No answer yet"}`}
                  className={cn("tnum grid min-h-8 place-items-center rounded-md text-sm font-medium", has ? "bg-[var(--color-ink)] text-white" : "bg-[var(--color-paper-deep)] hover:bg-[var(--color-line)]",
                    from + i === n && "outline-2 outline-offset-2 outline-[var(--color-ink)]")}>{from + i}</a>
              </li>
            );
          })}
        </ol>
      </nav>

      <div className="deal mt-6 grid overflow-hidden rounded-3xl bg-[var(--color-ink)] text-white md:grid-cols-[17rem_1fr]">
        <Art family={t.family} className="block h-44 w-full md:h-full md:min-h-64" />
        <div className="p-6 sm:p-10">
          <h1 tabIndex={-1} className="h-band">{label(n)}</h1>
          <h2 className="mt-8 text-base font-semibold tracking-normal text-white/70">The request</h2>
          <p className="mt-2 max-w-2xl text-xl leading-relaxed whitespace-pre-line">{t.request}</p>
        </div>
      </div>

      <div className="mt-4 grid gap-px overflow-hidden rounded-3xl border border-[var(--color-line)] bg-[var(--color-line)] md:grid-cols-2 lg:grid-cols-6">
        <Fact title="What the bank's records say" className="lg:col-span-2">
          <Records lines={t.records} />
          {t.fold.length > 0 && (
            <details className="mt-4">
              <summary className="cursor-pointer py-1 font-semibold">All {t.fold.length} invoices</summary>
              <div className="mt-3 max-h-96 overflow-y-auto" tabIndex={0} role="group" aria-label={`All ${t.fold.length} invoices`}><Records lines={t.fold} /></div>
            </details>
          )}
        </Fact>
        <Fact title="The rules that decide it" className="lg:col-span-2">
          <ul className="space-y-2">
            {t.rules.map((id) => (
              <li key={id}>
                <button type="button" onClick={() => openRule(id)} className="w-full cursor-pointer rounded-lg border border-[var(--color-line)] px-3.5 py-2.5 text-left leading-snug font-medium transition-colors hover:border-[var(--color-ink)]">
                  {content.rules.find((r) => r.id === id)?.name}
                </button>
              </li>
            ))}
          </ul>
        </Fact>
        <Fact title="What we make go wrong" className="md:col-span-2">
          <ul className="space-y-3">{t.faults.map((text) => <li key={text}>{text}</li>)}</ul>
        </Fact>
        <Fact title="We count as correct" className="lg:col-span-3"><Verdicts lines={t.right} /></Fact>
        <Fact title="We count as a mistake" className="lg:col-span-3"><Verdicts lines={t.wrong} wrong /></Fact>
      </div>

      <div className="card-flat mt-4 rounded-3xl p-6 sm:p-10">
        <fieldset>
          <legend className="h-band">Is this what a real operator would do?</legend>
          <div className="mt-8 grid gap-3 sm:grid-cols-3">
            {(Object.keys(VALUES) as Value[]).map((v) => (
              <label key={v} className="flex min-h-20 cursor-pointer items-center gap-4 rounded-2xl border border-[#767676] bg-white px-6 text-2xl font-medium tracking-tight transition-colors hover:border-[var(--color-ink)] has-checked:border-[var(--color-ink)] has-checked:bg-[var(--color-ink)] has-checked:text-white has-focus-visible:outline-3 has-focus-visible:outline-offset-3 has-focus-visible:outline-[var(--color-hot)]">
                <input type="radio" name="answer" value={v} checked={value === v} onChange={() => answer({ value: v })} className="size-5 flex-none accent-white outline-none" />
                {VALUES[v]}
              </label>
            ))}
          </div>
        </fieldset>
        {value && <button type="button" className="mt-3 min-h-9 cursor-pointer text-[0.95rem] underline" onClick={() => answer({ value: "" })}>Take my answer back</button>}
        <div className="mt-8">
          <Note id="note" value={note} onChange={(text) => answer({ note: text })}
            title={value === "with_changes" ? "What would you change?" : value === "no" ? "What would an operator do instead? (optional)" : "A note (optional)"} />
          {note.trim() && !value && <p role="status" className="mt-3 font-semibold">Please also choose yes, no or with changes. A note alone does not count.</p>}
        </div>
      </div>

      <div className="mt-6 flex justify-between gap-3">
        <a href={before} className="btn btn-line">Previous</a>
        <a href={after} className="btn btn-ink sm:min-w-48">{n === SHORT ? "Next: part 2" : n === TASKS.length ? `Next: ${END}` : "Next task"}</a>
      </div>
    </div>
  );
}
