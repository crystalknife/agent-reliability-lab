import * as React from "react";
import { Mark } from "../src/layouts/LabShell";
import { Rules, RulesPage } from "./Rules";
import { SendPage, SentPage } from "./Send";
import { NamePage, StartPage } from "./Start";
import { TaskPage } from "./Task";
import { WeightsPage } from "./Weights";
import content from "./content.json";
import { END, MINUTES, PARTS, RECEIVER, SHORT, TASKS, useReview } from "./review";

/** The step stands in the address (#task-3), so the browser's Back button and a reload lead to where the person was. */
const listen = (then: () => void) => {
  window.addEventListener("hashchange", then);
  return () => window.removeEventListener("hashchange", then);
};

export function App() {
  const step = React.useSyncExternalStore(listen, () => window.location.hash.slice(1));
  const review = useReview();
  const [rule, setRule] = React.useState<string | null>(null);       // the open panel, "" for no rule in particular
  const n = Number(/^task-(\d+)$/.exec(step)?.[1]);
  const shown = React.useRef(step);

  React.useEffect(() => {
    const title = document.querySelector("h1");
    document.title = `${title?.textContent} · FinRel review`;
    if (shown.current === step) return;
    shown.current = step;
    window.scrollTo(0, 0);
    title?.focus({ preventScroll: true });
  }, [step]);

  const page = n >= 1 && n <= TASKS.length ? <TaskPage key={n} n={n} review={review} openRule={setRule} />
    : step === "name" ? <NamePage review={review} />
    : step === "rules" ? <RulesPage />
    : step === "weights" ? <WeightsPage review={review} />
    : step === "sent" && review.saved.sent?.saved_at ? <SentPage review={review} />
    : step === "send" || step === "sent" ? <SendPage review={review} />
    : <StartPage review={review} />;
  const working = n >= 1 || ["rules", "weights", "send", "sent"].includes(step);
  const done = review.answered(PARTS[1]);

  return (
    <>
      <button type="button" className="btn btn-ink sr-only z-50 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
        onClick={() => document.querySelector("h1")?.focus()}>Skip to the page</button>
      <nav aria-label="Review" className="on-dark sticky top-3 z-40 mx-auto flex w-[min(100%-1.5rem,62rem)] items-center gap-1 rounded-2xl bg-[var(--color-ink)] p-1.5 text-white shadow-[0_8px_30px_rgb(0_0_0/0.18)]">
        <a href="#" aria-label="FinRel review, start" className="mr-auto flex min-h-11 items-center gap-2.5 rounded-xl px-2.5 font-semibold tracking-tight whitespace-nowrap">
          <Mark /><span className={working ? "max-[24rem]:hidden" : undefined}>FinRel review</span>
        </a>
        {!working && <p className="mr-3 text-[0.95rem] text-white/80 max-sm:hidden">About {MINUTES[0] + MINUTES[1]} minutes</p>}
        {working && (
          <>
            <p className="tnum mr-3 text-[0.95rem] text-white/80 max-sm:hidden">{done} of {SHORT} tasks answered</p>
            <button type="button" className="min-h-11 rounded-xl px-3.5 text-[0.95rem] text-white/80 transition-colors hover:bg-white/10" onClick={() => setRule("")}>The rules</button>
            <a href="#send" className="btn btn-ink capitalize">{END}</a>
          </>
        )}
      </nav>
      {!review.kept && (
        <p role="status" className="wrap mt-6 rounded-xl bg-[var(--color-blush)] p-4">
          This browser keeps nothing. Please {RECEIVER && "send your answers, or "}save a copy before you close the page.
        </p>
      )}
      <main>{page}</main>
      <Rules rule={rule} close={() => setRule(null)} />
      <footer className="on-dark mt-24 overflow-clip bg-[var(--color-stage)] pt-12 text-white">
        <div className="wrap grid gap-x-16 gap-y-8 pb-12 md:grid-cols-[3fr_2fr]">
          <div className="max-w-xl text-[0.95rem] leading-relaxed text-white/75">
            <p>Everything here is invented: the bank, the client, the payees and the payments.</p>
            <p className="mt-2">Made from {content.spec_id}, digest <span className="font-mono text-sm">{content.spec_sha256.slice(0, 12)}</span>.
              {" "}<a href="https://agent-reliability-lab.pages.dev/" target="_blank" rel="noreferrer" className="text-white underline">About the project</a></p>
          </div>
          {review.started && (
            <div className="md:justify-self-end">
              <button type="button" className="btn btn-line" onClick={review.forget}>Delete my answers from this browser</button>
              <p className="mt-3 max-w-sm text-sm text-white/70">Also deletes your name here. Useful on a shared computer.</p>
            </div>
          )}
        </div>
        {!step && (
          <p aria-hidden="true" className="-mb-[0.2em] text-center text-[10.4vw] leading-none font-medium tracking-[-0.06em] whitespace-nowrap text-white/[0.07]">
            would a bank do it?
          </p>
        )}
      </footer>
    </>
  );
}
