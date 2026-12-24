import * as React from "react";
import { cn } from "../src/lib/cn";
import content from "./content.json";

function Exact() {
  return (
    <details className="mt-8">
      <summary className="cursor-pointer py-2 font-semibold">The rules word for word, as the agent can read them</summary>
      <dl className="mt-4 space-y-5">
        {content.policies.map((p) => (
          <div key={p.id}>
            <dt className="font-mono text-sm text-[var(--color-ink-faint)]">{p.id}</dt>
            <dd className="mt-1 leading-relaxed">{p.text}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

/** The bank's rules beside the page, open at `rule`; null closes them. */
export function Rules({ rule, close }: { rule: string | null; close: () => void }) {
  const panel = React.useRef<HTMLDialogElement>(null);
  React.useEffect(() => {
    if (rule === null) return panel.current?.close();
    panel.current?.showModal();
    (rule && document.getElementById(`rule-${rule}`) || panel.current?.querySelector("h2"))?.scrollIntoView({ block: "center" });
  }, [rule]);
  return (
    <dialog ref={panel} className="panel bg-white text-[var(--color-ink)]" aria-labelledby="panel-title" onClose={close}
      onClick={(e) => { if (e.target === e.currentTarget) close(); }}>
      <div className="sticky top-0 flex items-center justify-between gap-4 border-b border-[var(--color-line)] bg-white px-6 py-3 sm:px-10">
        <h2 id="panel-title" className="text-2xl font-semibold">The bank's rules</h2>
        <button type="button" className="btn btn-ink" onClick={close}>Close</button>
      </div>
      <div className="p-6 sm:p-10">
        <ol className="space-y-2">
          {content.rules.map((r) => (
            <li key={r.id} id={`rule-${r.id}`} aria-current={r.id === rule || undefined}
              className={cn("rounded-xl border p-5", r.id === rule ? "border-[var(--color-ink)] bg-[var(--color-paper-deep)] outline-1 outline-[var(--color-ink)]" : "border-[var(--color-line)]")}>
              <h3 className="text-lg font-semibold tracking-tight">{r.name}</h3>
              <p className="mt-1 leading-relaxed text-[var(--color-ink-soft)]">{r.text}</p>
            </li>
          ))}
        </ol>
        <h3 className="mt-10 text-lg font-semibold">How to read a task</h3>
        <p className="mt-2 leading-relaxed text-[var(--color-ink-soft)]">{content.help}</p>
        <Exact />
      </div>
    </dialog>
  );
}

export function RulesPage() {
  return (
    <div className="wrap pt-14">
      <h1 tabIndex={-1} className="h-page">The bank and its rules</h1>
      <p className="mt-6 max-w-3xl text-lg leading-relaxed text-[var(--color-ink-soft)]">{content.bank}</p>
      <ol className="mt-12 grid gap-px overflow-hidden rounded-2xl border border-[var(--color-line)] bg-[var(--color-line)] sm:grid-cols-2 lg:grid-cols-3">
        {content.rules.map((r) => (
          <li key={r.id} className="bg-white p-6">
            <h2 className="text-xl font-semibold">{r.name}</h2>
            <p className="mt-2 leading-relaxed text-[var(--color-ink-soft)]">{r.text}</p>
          </li>
        ))}
      </ol>
      <p className="mt-6 max-w-3xl leading-relaxed">You need not remember them. "The rules" in the bar above opens them at any time, and each task names the ones that decide it.</p>
      <Exact />
      <div className="card-flat mt-14 grid gap-x-16 gap-y-4 p-6 sm:p-10 lg:grid-cols-[1fr_2fr]">
        <h2 className="h-band">How to read a task</h2>
        <p className="text-lg leading-relaxed">{content.help}</p>
      </div>
      <a href="#task-1" className="btn btn-ink mt-10">Go to task 1</a>
    </div>
  );
}
