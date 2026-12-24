/** The questions, what the person typed, and what happens to it: one hook for the whole site. */
import * as React from "react";
import { collect, line, restore, Stop, type Saved, type Typed } from "./answers";
import content from "./content.json";
import { deliver, receiver, submission, type Outcome } from "./deliver";

export type Task = (typeof content.tasks)[number];
export const { tasks: TASKS, tiers: TIERS, short: SHORT, minutes: MINUTES } = content;
export const PARTS = { 1: TASKS.slice(0, SHORT), 3: TASKS.slice(SHORT) } as const;
export const RECEIVER = receiver(import.meta.env.VITE_REVIEW_RECEIVER_URL, import.meta.env.DEV);
/** The main site: this one when the review is a part of it (/review/), and its address on GitHub Pages. */
export const SITE = import.meta.env.BASE_URL === "/review/" ? "" : "https://agent-reliability-lab.pages.dev";
/** What the last step does: without a receiver the site never speaks of sending. */
export const END = RECEIVER ? "send" : "save";
export const NAME_MAX = 80;
export const FILE = "finrel-review-answers.json";
/** The number and the title of a task, as the page shows them and as the receiver writes them. */
export const label = (n: number) => `${n}. ${TASKS[n - 1].title}`;

const KEY = `finrel-review ${content.spec_sha256}`;
const parse = (kept: string | null) => restore(kept, TASKS.map((t) => t.id), TIERS.map((t) => t.id));
const EMPTY = JSON.stringify(parse(null));
const file = (saved: Saved) => collect(saved.typed, content, new Date().toISOString());

/** The text that Send sends for these answers. `Stop` when something is missing. */
function text(saved: Saved, website: string) {
  const answers = file(saved), name = line(saved.name);
  if (!name) throw new Stop("name", "Please give your name, or your bank's name, before you send.");
  const labels = Object.fromEntries(TASKS.flatMap((t, i) => (answers.tasks[t.id] ? [[t.id, label(i + 1)]] : [])));
  return submission({ name, role: line(saved.role), website }, labels, answers, saved.sent?.body, crypto.randomUUID());
}

/** Nothing was changed since the newest set was sent, or was about to be. */
export function unchanged(saved: Saved) {
  try { return !!saved.sent && text(saved, "") === saved.sent.body; } catch { return false; }
}

export type Problem = { message: string; at: string };
export type Phase = "sending" | "checking" | null;

export function useReview() {
  const [first] = React.useState(() => {
    try { return { saved: parse(localStorage.getItem(KEY)), kept: true }; } catch { return { saved: parse(null), kept: false }; }
  });
  const [saved, setSaved] = React.useState<Saved>(first.saved);
  const [kept, setKept] = React.useState(first.kept);          // false: no storage (some private windows)
  const [phase, setPhase] = React.useState<Phase>(null);
  const [problem, setProblem] = React.useState<Problem | null>(null);
  const [outcome, setOutcome] = React.useState<Outcome | null>(null);
  const now = React.useRef(saved), busy = React.useRef(false);

  const change = (next: Partial<Saved>) => {
    now.current = { ...now.current, ...next };
    setSaved(now.current);
    setProblem(null);
    setOutcome(null);
    try { localStorage.setItem(KEY, JSON.stringify(now.current)); setKept(true); } catch { setKept(false); }
  };
  const type = (next: Partial<Typed>) => change({ typed: { ...now.current.typed, ...next } });
  const started = JSON.stringify(saved) !== EMPTY;

  React.useEffect(() => {
    // a second tab must not write its older answers over newer ones
    const other = (e: StorageEvent) => { if (e.key === KEY) setSaved(now.current = parse(e.newValue)); };
    window.addEventListener("storage", other);
    return () => window.removeEventListener("storage", other);
  }, []);
  React.useEffect(() => {
    if (kept || !started) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [kept, started]);

  /** What `make` makes of the answers, or null with the reason on the page. */
  const checked = <T,>(make: (saved: Saved) => T) => {
    try {
      setProblem(null);
      return make(now.current);
    } catch (e) {
      if (!(e instanceof Stop)) throw e;
      setProblem({ message: e.message, at: e.at });
      return null;
    }
  };

  const saveCopy = () => {
    const answers = checked(file);
    if (!answers) return false;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(answers, null, 1)], { type: "application/json" }));
    a.download = FILE;
    a.click();
    return true;
  };

  /** true: these answers are saved, now or earlier. */
  const send = async (website: string) => {
    if (busy.current) return false;
    const body = checked((saved) => text(saved, website));
    if (!body) return false;
    const before = now.current.sent?.body === body ? now.current.sent : null;
    if (before?.saved_at) return true;
    busy.current = true;
    // kept before it is sent: a page that is closed now must still know that these answers may have arrived
    change({ sent: { body, tried: true, saved_at: "" } });
    const out = await deliver(RECEIVER, body, before?.tried ?? false, setPhase);
    busy.current = false;
    setPhase(null);
    if (now.current.sent?.body === body) {        // not deleted meanwhile
      change({ sent: { body, tried: out.state !== "refused", saved_at: out.state === "saved" ? out.saved_at || new Date().toISOString() : "" } });
    }
    setOutcome(out);
    return out.state === "saved";
  };

  const forget = () => {
    if (!window.confirm("Delete your name and everything you answered from this browser? What you already sent, and a copy that you saved, stay.")) return;
    try { localStorage.removeItem(KEY); } catch { /* nothing was kept */ }
    setSaved(now.current = parse(null));
    setProblem(null);
    setOutcome(null);
    window.location.hash = "";
  };

  const answered = (tasks: Task[]) => tasks.filter((t) => saved.typed.tasks[t.id].value).length;
  return { saved, started, change, type, kept, phase, problem, outcome, send, saveCopy, forget, answered };
}
export type Review = ReturnType<typeof useReview>;
