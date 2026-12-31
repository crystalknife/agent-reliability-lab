import * as React from "react";
import { Art } from "./art";
import { GITHUB } from "../src/layouts/LabShell";
import { END, MINUTES, NAME_MAX, PARTS, RECEIVER, TASKS, type Review } from "./review";

/** Seven of the families, for the opening. */
const FAN = ["L2", "V1", "D1", "F1", "F5I", "R1", "F3"];
const ABOUT = MINUTES[0] + MINUTES[1];

/** What happens to a name and to answers. Said before the name is typed and again beside the Send button. */
export function WhatHappens() {
  return (
    <>
      <p>
        When you press "Send my answers", your name and your answers go to Google and are saved as a document in the <strong>private Google
        Drive of the person who runs this review</strong>.
      </p>
      <p>
        Your name is not published and is not put in the project's public repository. Your employer and your notes are not published either.
        You can have everything deleted: ask the person who sent you the link, or <a href={`${GITHUB}/issues`} target="_blank" rel="noreferrer" className="underline">write to us on GitHub</a>.
        That page is public, so give only the number on your receipt, not your name.
      </p>
    </>
  );
}

export function StartPage({ review }: { review: Review }) {
  const next = TASKS.findIndex((t) => !review.saved.typed.tasks[t.id].value) + 1;
  const back = review.answered(TASKS) > 0;
  const first = RECEIVER ? "#name" : "#rules";
  const go = (
    <div className="flex flex-wrap justify-center gap-3">
      <a href={first} className={back ? "btn btn-line" : "btn btn-ink"}>{back ? "From the beginning" : "Start"}</a>
      {back && <a href={next ? `#task-${next}` : "#send"} className="btn btn-ink order-first">{next ? `Go on with task ${next}` : `Review and ${END}`}</a>}
    </div>
  );
  return (
    <>
      <section aria-label="Introduction" className="overflow-clip pt-16 text-center sm:pt-20">
        <h1 tabIndex={-1} className="wrap text-[clamp(2.75rem,7.3vw,6.9rem)] leading-[0.95] font-medium tracking-[-0.06em]">
          Would a bank <br className="max-md:hidden" />do it this way?
        </h1>
        <p className="wrap mt-7 max-w-2xl text-lg leading-relaxed text-[var(--color-ink-soft)] sm:text-xl">
          FinRel is an open test for AI agents that do payment work in a simulated bank. We wrote its tasks without a banker.
          You know real payments, so please tell us where we are wrong.
        </p>
        <div className="mt-8">{go}</div>
        <p className="mt-4 text-[0.95rem] text-[var(--color-ink-faint)]">
          {back ? "Your answers are still in this browser." : `About ${ABOUT} minutes. Stop at any time.`}
        </p>
        <div className="deck mt-6">
          <ul className="deck-rail fan" aria-label="Some of the tasks">
            {FAN.map((family, i) => (
              <li key={family} style={{ "--off": i - 3 } as React.CSSProperties}>
                <div className="deck-card text-left">
                  <Art family={family} className="block aspect-square w-full" />
                  <p className="p-5 text-xl leading-snug font-semibold tracking-tight">{PARTS[1].find((t) => t.family === family)?.title}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="on-dark bg-[var(--color-stage)] py-24 text-white sm:py-32" aria-labelledby="no-test">
        <div className="wrap grid items-end gap-x-16 gap-y-8 lg:grid-cols-[3fr_2fr]">
          <h2 id="no-test" className="h-page">You are not being tested. <br />Our tasks are.</h2>
          <p className="max-w-md text-lg leading-relaxed text-white/80">
            There are no expected answers. "No" helps us as much as "yes". Skip what is outside your field.
          </p>
        </div>
      </section>

      <section className="wrap pt-24" aria-labelledby="asked">
        <h2 id="asked" className="h-band max-w-3xl">What we ask</h2>
        <ol className="mt-12 grid overflow-hidden rounded-2xl border border-[var(--color-line)] md:grid-cols-3">
          {([[PARTS[1].length, "tasks", "One of each main kind. For each one: is this what a real operator would do?", `About ${MINUTES[0]} minutes, with the bank's rules`],
            [5, "numbers", "How serious is each kind of mistake for a bank?", `About ${MINUTES[1]} minutes`],
            [PARTS[3].length, "more tasks", "Only if you have time. More cases of the same kinds, some with a new twist.", `Optional, about ${MINUTES[2]} minutes`]] as const).map(([n, what, text, time], i) => (
            <li key={what} className="flex flex-col border-[var(--color-line)] p-7 max-md:border-b max-md:last:border-b-0 md:border-r md:last:border-r-0">
              <h3 className="font-medium tracking-tight">
                <span className="block text-base font-semibold tracking-normal text-[var(--color-ink-faint)]">Part {i + 1}</span>
                <span className="tnum mt-6 block text-7xl tracking-[-0.05em]">{n}</span> <span className="text-xl font-semibold">{what}</span>
              </h3>
              <p className="mt-2 leading-relaxed text-[var(--color-ink-soft)]">{text}</p>
              <p className="mt-auto pt-6 text-[0.95rem] font-semibold">{time}</p>
            </li>
          ))}
        </ol>
        <div className="mt-24 grid gap-x-16 gap-y-6 lg:grid-cols-2">
          <h2 className="h-band">What happens with your answers</h2>
          <div className="max-w-xl space-y-4 text-lg leading-relaxed text-[var(--color-ink-soft)]">
            {RECEIVER ? (
              <>
                <p>They stay in this browser until you press "Send my answers". You can close the page and go on later in the same browser.</p>
                <WhatHappens />
              </>
            ) : <p>They stay in this browser. Sending is not set up on this site, so at the end you save a file and send it to the person who sent you the link.</p>}
          </div>
        </div>
        <div className="mt-16">{go}</div>
      </section>
    </>
  );
}

export function NamePage({ review }: { review: Review }) {
  const { saved, change } = review;
  const [missing, setMissing] = React.useState(false);
  const field = React.useRef<HTMLInputElement>(null);
  return (
    <div className="wrap grid gap-x-16 gap-y-10 pt-14 lg:grid-cols-[1fr_1fr]">
      <div>
        <h1 tabIndex={-1} className="h-page">Who is answering?</h1>
        <div className="mt-8 max-w-xl space-y-4 text-lg leading-relaxed text-[var(--color-ink-soft)]"><WhatHappens /></div>
      </div>
      <form noValidate className="card-flat deal h-fit p-6 sm:p-10" onSubmit={(e) => {
        e.preventDefault();
        if (saved.name.trim()) window.location.hash = "rules";
        else {
          setMissing(true);
          field.current?.focus();
        }
      }}>
        <label htmlFor="name" className="text-xl font-semibold">Your name, or your bank's name</label>
        <input ref={field} id="name" className="field mt-3 text-xl" value={saved.name} maxLength={NAME_MAX} autoComplete="off" required
          aria-invalid={missing && !saved.name.trim()} aria-describedby="name-help" onChange={(e) => change({ name: e.target.value })} />
        <p id="name-help" className="mt-2 text-[0.95rem] text-[var(--color-ink-faint)]">
          {missing && !saved.name.trim() ? <strong className="text-[var(--color-signal)]">Please type a name. The bank's name is enough.</strong> : "One of the two is enough."}
        </p>
        <label htmlFor="role" className="mt-8 block text-xl font-semibold">Your work in payments <span className="font-normal text-[var(--color-ink-faint)]">(optional)</span></label>
        <input id="role" className="field mt-3" value={saved.role} maxLength={NAME_MAX} autoComplete="off" aria-describedby="role-help" onChange={(e) => change({ role: e.target.value })} />
        <p id="role-help" className="mt-2 text-[0.95rem] text-[var(--color-ink-faint)]">For example: payments operations, 3 years.</p>
        <button type="submit" className="btn btn-ink mt-10 w-full sm:w-auto">Next: the bank's rules</button>
      </form>
    </div>
  );
}
