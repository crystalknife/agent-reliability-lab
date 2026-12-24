import * as React from "react";
import { VALUES } from "./answers";
import { END, FILE, label, MINUTES, PARTS, RECEIVER, SHORT, TASKS, TIERS, type Problem, type Review, type Task, unchanged } from "./review";
import { WhatHappens } from "./Start";

const REFUSED: Record<string, string> = {
  busy: "Many people are sending at the moment. Please wait a minute and send again.",
  daily_limit: "This review takes no more answers today. Please send them tomorrow.",
  too_large: "Your answers are too long to send. Please shorten the longest notes.",
};
const time = (at: string) => new Date(at).toLocaleString("en-IN", { dateStyle: "long", timeStyle: "short" });

const target = ({ at }: Problem) => (at === "name" ? "#name" : TIERS.some((t) => t.id === at) ? "#weights" : `#task-${TASKS.findIndex((t) => t.id === at) + 1}`);

function MoreTasks({ review }: { review: Review }) {
  const open = PARTS[3].findIndex((t) => !review.saved.typed.tasks[t.id].value);
  if (open < 0) return null;
  return (
    <section className="card-flat mt-10 grid items-end gap-x-16 gap-y-6 rounded-3xl p-6 sm:p-10 lg:grid-cols-[1fr_auto]" aria-labelledby="more">
      <div>
        <h2 id="more" className="h-band">Do you have more time?</h2>
        <p className="mt-4 max-w-2xl text-lg leading-relaxed text-[var(--color-ink-soft)]">
          Part 3 has {PARTS[3].length} more tasks: other sizes, other faults, other reasons not to pay. All of them take about {MINUTES[2]} minutes.
          Any number of them helps, and you can leave it here.
        </p>
      </div>
      <a href={`#task-${SHORT + open + 1}`} className="btn btn-line">Go on with part 3</a>
    </section>
  );
}

/** "Save a copy" and what it did. */
function Copy({ review, className = "btn-line" }: { review: Review; className?: string }) {
  const [done, setDone] = React.useState(false);
  return (
    <>
      <button type="button" className={`btn ${className}`} onClick={() => setDone(review.saveCopy())}>Save a copy</button>
      <p role="status" className={done && !review.problem ? "basis-full text-[0.95rem] leading-relaxed" : "sr-only"}>
        {done && !review.problem && `Your browser saves ${FILE} in your downloads. It holds your answers and not your name.`}
      </p>
    </>
  );
}

function Answers({ review, tasks, title }: { review: Review; tasks: Task[]; title: string }) {
  return (
    <section>
      <h2 className="text-2xl font-semibold">{title}</h2>
      <ol className="mt-4 grid gap-px overflow-hidden rounded-2xl border border-[var(--color-line)] bg-[var(--color-line)]">
        {tasks.map((t) => {
          const { value, note } = review.saved.typed.tasks[t.id], n = TASKS.indexOf(t) + 1;
          return (
            <li key={t.id} className="bg-white">
              <a href={`#task-${n}`} className="flex min-h-12 items-center justify-between gap-4 px-4 py-2.5 hover:bg-[var(--color-paper-deep)] sm:px-5">
                <span>{label(n)}{note.trim() && <span className="block text-sm text-[var(--color-ink-faint)]">with a note</span>}</span>
                {value ? <strong className="flex-none">{VALUES[value]}</strong> : <span className="flex-none text-[var(--color-ink-faint)]">Open</span>}
              </a>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function SendPage({ review }: { review: Review }) {
  const { saved, phase, problem, outcome } = review;
  const trap = React.useRef<HTMLInputElement>(null);
  const { weights } = saved.typed, rated = TIERS.filter((t) => weights[t.id].trim()).length;
  const more = PARTS[3].filter((t) => saved.typed.tasks[t.id].value || saved.typed.tasks[t.id].note.trim());
  const same = unchanged(saved), unsure = same && !phase && saved.sent!.tried && !saved.sent!.saved_at;
  const send = async () => {
    const here = window.location.hash;
    if (await review.send(trap.current?.value ?? "") && window.location.hash === here) window.location.hash = "sent";
  };
  return (
    <div className="wrap pt-14">
      <h1 tabIndex={-1} className="h-page">Review and {END}</h1>
      <p className="tnum mt-6 max-w-3xl text-lg leading-relaxed text-[var(--color-ink-soft)]">
        You answered {review.answered(PARTS[1])} of the {SHORT} tasks of part 1{more.length > 0 && ` and ${review.answered(PARTS[3])} of part 3`}, and gave {rated} of the {TIERS.length} numbers
        of part 2. Unfinished answers help too.
      </p>
      <div className="mt-10 grid items-start gap-x-4 gap-y-10 lg:grid-cols-2">
        <section aria-label={`Review and ${END}`} className="on-dark rounded-3xl bg-[var(--color-stage)] p-6 text-white sm:p-10 lg:sticky lg:top-24">
          {RECEIVER ? (
            <>
              <p className="text-white/70">From</p>
              <p className="mt-1 text-3xl font-medium tracking-tight wrap-anywhere">{saved.name.trim() || "No name yet"}</p>
              {saved.role.trim() && <p className="mt-1 wrap-anywhere text-white/80">{saved.role}</p>}
              <a href="#name" className="mt-1 inline-flex min-h-9 items-center underline">{saved.name.trim() ? "Change" : "Give a name"}</a>
              <div className="mt-6 space-y-3 text-[0.95rem] leading-relaxed text-white/80"><WhatHappens /></div>
            </>
          ) : (
            <p className="text-lg leading-relaxed">Sending is not set up on this site. Please save your answers as a file, and send the file to the person who sent you the link.</p>
          )}
          <div hidden><label>Website <input ref={trap} name="website" tabIndex={-1} autoComplete="off" /></label></div>
          <div role="alert">
            {problem && <p className="mt-6 rounded-xl bg-white p-4 text-[var(--color-ink)]"><strong>{problem.message}</strong> <a href={target(problem)} className="inline-flex min-h-9 items-center underline">Go there</a></p>}
            {outcome?.state === "refused" && (
              <p className="mt-6 rounded-xl bg-white p-4 text-[var(--color-ink)]">
                <strong>Your answers were not saved.</strong> {REFUSED[outcome.error] ?? "Something went wrong on the other side. Please try again later."} They are still in this browser.
                You can also save a copy and send the file to the person who sent you the link.
              </p>
            )}
            {unsure && (
              <p className="mt-6 rounded-xl bg-white p-4 text-[var(--color-ink)]">
                <strong>We do not know yet whether your answers arrived.</strong> No reply came. They are still in this browser. Press the button again: we first look whether
                they are there, and they are never saved twice. If it does not work, save a copy and send the file to the person who sent you the link.
              </p>
            )}
          </div>
          {same && saved.sent!.saved_at && !phase && (
            <p className="mt-6 rounded-xl bg-white p-4 text-[var(--color-ink)]"><strong>These answers are saved,</strong> since {time(saved.sent!.saved_at)}. If you change something, you can send again.</p>
          )}
          <p role="status" className={phase ? "mt-6 text-lg leading-relaxed" : ""}>
            {phase === "sending" && "Sending. This can take a minute. Please keep the page open."}
            {phase === "checking" && "We do not know yet whether your answers arrived. We are checking."}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            {RECEIVER && <button type="button" className="btn btn-ink min-h-14 px-8 text-lg aria-disabled:cursor-default aria-disabled:opacity-60" aria-disabled={!!phase} onClick={send}>
              {phase ? "Please wait" : unsure ? "Check and send" : "Send my answers"}</button>}
            <Copy review={review} className={RECEIVER ? "btn-line min-h-14" : "btn-ink min-h-14"} />
          </div>
        </section>
        <div className="space-y-10 lg:pl-8">
          <Answers review={review} tasks={PARTS[1]} title="Part 1" />
          <section>
            <h2 className="text-2xl font-semibold">Part 2</h2>
            <a href="#weights" className="mt-4 block rounded-2xl border border-[var(--color-line)] px-4 py-2 hover:bg-[var(--color-paper-deep)] sm:px-5">
              {TIERS.map((t) => (
                <span key={t.id} className="flex min-h-9 items-center justify-between gap-4">
                  <span className="first-letter:uppercase">{t.name}</span>
                  {weights[t.id].trim() ? <strong className="tnum wrap-anywhere">{weights[t.id]}</strong> : <span className="text-[var(--color-ink-faint)]">Open</span>}
                </span>
              ))}
            </a>
          </section>
          {more.length > 0 && <Answers review={review} tasks={more} title="Part 3" />}
        </div>
      </div>
      <MoreTasks review={review} />
    </div>
  );
}

export function SentPage({ review }: { review: Review }) {
  const sent = JSON.parse(review.saved.sent!.body), tasks = Object.keys(sent.answers.tasks).length;
  return (
    <div className="wrap pt-14">
      <div className="grid items-center gap-x-16 gap-y-12 lg:grid-cols-[3fr_2fr]">
        <div>
          <h1 tabIndex={-1} className="h-page">Saved. <br />Thank you.</h1>
          <p className="mt-8 max-w-xl text-lg leading-relaxed text-[var(--color-ink-soft)]">
            Your answers arrived on {time(review.saved.sent!.saved_at)}. You can close this page now. If you change an answer or do more tasks later, please send again: that is saved as a new document.
          </p>
          <div className="mt-8 flex flex-wrap gap-3"><a href="#send" className="btn btn-line">Look at my answers</a><Copy review={review} /></div>
        </div>
        <div className="card-flat grid place-items-center overflow-hidden rounded-3xl bg-[var(--color-stage)] px-6 py-14">
          <dl className="torn deal w-full max-w-xs -rotate-3 bg-white px-7 pt-8 font-mono text-sm leading-relaxed">
            {[["From", sent.name], ["Tasks", tasks], ["Part 2", sent.answers.severity_weights ? "5 numbers" : "left empty"], ["Saved", time(review.saved.sent!.saved_at)], ["Number", sent.submission_id.slice(0, 8)]].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-6 border-b border-dashed border-[var(--color-line)] py-2">
                <dt className="text-[var(--color-ink-faint)]">{k}</dt><dd className="text-right wrap-anywhere">{v}</dd>
              </div>
            ))}
            <div className="pt-6 pb-2 text-center font-display text-4xl font-semibold tracking-tight" aria-hidden="true">saved once</div>
          </dl>
        </div>
      </div>
      <MoreTasks review={review} />
    </div>
  );
}
