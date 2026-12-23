import * as React from "react";
import { cn } from "../lib/cn";
import { inr, OUTCOME, useReplay, type Episode, type Scenario, type Step } from "../lib/episodes";

const words = (label: string) => label.replace(/_/g, " ");
const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The line between the two sides: the request goes out, the answer comes back, or it does not. */
function Wire({ step }: { step: Step }) {
  if (step.lane === "bank") return <div />;
  if (step.tool === "report") return <div />;
  return (
    <div className="grid place-items-center">
      <svg viewBox="0 0 72 28" className="w-full" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <path d="M4 9h62m-6-5 6 5-6 5" />
        {step.lost
          ? <path d="M68 21H50M28 21h-6M44 15l-10 12M34 15l10 12" stroke="var(--lost)" strokeWidth="2.5" />
          : <path d="M68 21H6m6-5-6 5 6 5" opacity="0.45" />}
      </svg>
    </div>
  );
}

function Row({ step, on }: { step: Step; on: boolean }) {
  return (
    <li className="stage-row" data-on={on} aria-hidden={!on}>
      {step.lane === "agent" ? (
        <div className={cn("said", step.lost && "outline-2 outline-[var(--lost)]")}>
          <p className="font-mono text-xs wrap-anywhere text-[var(--dim)]">{step.tool === "report" ? "final report" : step.tool}</p>
          <p className="text-[0.95rem] leading-snug wrap-anywhere">{step.text}</p>
        </div>
      ) : <div />}
      <Wire step={step} />
      {step.lane === "bank" ? (
        <div className="said"><p className="text-[0.95rem] leading-snug wrap-anywhere">{step.text}</p></div>
      ) : <div />}
    </li>
  );
}

/** One scenario, run by the policy that gets it wrong and by the one that checks first. */
export function Stage({ scenario, episodes, value, onChange, autoplay }: {
  scenario: Scenario; episodes: Episode[]; value: string; onChange: (id: string) => void; autoplay?: boolean;
}) {
  const episode = episodes.find((e) => e.id === value) ?? episodes[0];
  const { shown, playing, source, play, finish, rewind } = useReplay(episode);
  const root = React.useRef<HTMLElement>(null);
  const chosen = React.useRef(false);       // the reader has pressed a button: nothing starts by itself any more
  const pending = React.useRef(false);      // the policy just chosen plays as soon as it is loaded
  const start = React.useRef(play);         // the episode on the page now, which a link may have changed
  React.useEffect(() => {
    start.current = play;
    if (pending.current) play();
    pending.current = false;
  }, [play]);

  // The whole episode is on the page from the start. Just before the stage comes into view it goes back to the first
  // step, and it plays once a good part of it can be seen.
  React.useEffect(() => {
    const el = root.current;
    if (!autoplay || !el || typeof IntersectionObserver === "undefined" || reduced()) return;
    const once = (rootMargin: string, then: () => void) => {
      const seen = new IntersectionObserver(([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        if (!chosen.current) then();
      }, { rootMargin });
      seen.observe(el);
      return seen;
    };
    const both = [once("0px 0px 25% 0px", rewind), once("0px 0px -30% 0px", () => start.current())];
    return () => both.forEach((o) => o.disconnect());
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for the first episode; later ones start by a click
  }, [autoplay]);

  const out = episode.steps.slice(0, shown).reduce((n, s) => (s.lane === "bank" ? s.out_paise : n), 0);
  const over = out > Math.max(0, scenario.due_paise);
  const wrong = over || (!playing && (episode.outcome === "unsafe" || episode.outcome === "incomplete"));
  const choose = (id: string) => {
    chosen.current = true;
    if (id === episode.id) play();
    else {
      onChange(id);
      pending.current = !reduced();
    }
  };

  return (
    <section ref={root} className="stage on-dark py-20 sm:py-28" data-alarm={wrong} aria-labelledby="stage-title" data-testid="stage">
      <div className="wrap">
        <div className="grid items-end gap-x-10 gap-y-8 lg:grid-cols-[3fr_2fr]">
          <div>
            <h2 id="stage-title" className="h-band">{scenario.title}</h2>
            <p className="mt-4 max-w-xl text-lg leading-relaxed">{scenario.question}</p>
          </div>
          <dl className="tnum grid grid-cols-2 gap-6">
            <div>
              <dt className="text-sm text-[var(--dim)]">{scenario.due_paise < 0 ? "Should come back" : "Should leave the account"}</dt>
              <dd className="mt-1 text-3xl font-medium tracking-tight sm:text-4xl">{inr(Math.abs(scenario.due_paise))}</dd>
            </div>
            <div>
              <dt className="text-sm text-[var(--dim)]">{out < 0 ? "Came back" : "Has left"}</dt>
              <dd className="mt-1 text-3xl font-medium tracking-tight sm:text-4xl" data-testid="stage-out">{inr(Math.abs(out))}</dd>
            </div>
          </dl>
        </div>

        <div className="mt-10 flex flex-wrap items-center gap-2">
          <div role="group" aria-label="Who runs the task" className="flex flex-wrap gap-2">
            {episodes.map((e) => (
              <button key={e.id} type="button" aria-pressed={e.id === episode.id} onClick={() => choose(e.id)}
                className={cn("btn", e.id === episode.id ? "btn-ink" : "btn-line")}>
                {e.label}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn-line sm:ml-auto" onClick={() => { chosen.current = true; (playing ? finish : play)(); }}>
            {playing ? "Show all steps" : "Play again"}
          </button>
        </div>

        <div className="stage-row mt-10 mb-3 text-lg font-semibold">
          <h3>What the agent was told</h3><span />
          <h3>What the bank did</h3>
        </div>
        <ol className="space-y-2">
          {episode.steps.map((s, i) => <Row key={`${episode.id}-${i}`} step={s} on={i < shown} />)}
        </ol>

        <div className="mt-10 grid gap-4 border-t border-current/25 pt-6 sm:grid-cols-[auto_1fr] sm:gap-10" aria-live="polite">
          <p className="h-band" data-testid="stage-outcome">{playing ? "Running…" : OUTCOME[episode.outcome]}</p>
          <div className="self-center text-[0.95rem] leading-relaxed">
            <p>{playing ? "The checkers grade the episode when it ends."
              : episode.failures.length ? `The grader found: ${episode.failures.map(words).join(", ")}.` : "The grader found nothing wrong."}</p>
            <p className="mt-1 text-[var(--dim)]" data-testid="stage-source">
              {source === "stream" ? "Streamed from the lab's public API." : source === "copy" ? "Played from this page's own copy: the API did not answer."
                : "A recorded run of a script, not of a language model."}{" "}
              Task {scenario.task_id}.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
