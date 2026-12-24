import * as React from "react";
import { Link, NavLink, useLocation, useNavigationType } from "react-router-dom";
import { cn } from "../lib/cn";

export const GITHUB = "https://github.com/crystalknife/agent-reliability-lab";

/** The page for bank practitioners is an app of its own (review/), so the browser loads it like another site. */
export const REVIEW = "/review/";

export const LINKS = [
  { to: "/finrel", label: "Benchmark" },
  { to: "/episodes", label: "Episodes" },
  { to: "/experiments", label: "Experiments" },
  { to: "/live", label: "Live" },
  { to: "/docs", label: "Docs" },
  { to: REVIEW, label: "For bankers" },
];

const FOOTER: { title: string; links: [string, string][] }[] = [
  { title: "Results", links: [["Benchmark", "/finrel"], ["Leaderboard", "/finrel#leaderboard"], ["Experiments", "/experiments"], ["Baseline experiment", "/dashboard"]] },
  { title: "Watch", links: [["Recorded episodes", "/episodes"], ["Live runs", "/live"]] },
  { title: "Build on it", links: [["Documentation", "/docs"], ["Public API", "/docs#api"], ["Review the tasks", REVIEW], ["Code on GitHub", GITHUB], ["Package on PyPI", "https://pypi.org/project/finrel/"], ["Ask or contribute", `${GITHUB}/issues`]] },
];

export function Mark() {
  return (
    <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-hot)" />
      <path d="M9 11l3-2v14M17 13l7 8M24 13l-7 8" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Nav() {
  const [open, setOpen] = React.useState(false);
  const { pathname } = useLocation();
  React.useEffect(() => setOpen(false), [pathname]);
  return (
    <nav aria-label="Primary" className="on-dark sticky top-3 z-40 mx-auto w-[min(100%-1.5rem,62rem)] rounded-2xl bg-[var(--color-ink)] p-1.5 text-white shadow-[0_8px_30px_rgb(0_0_0/0.18)]"
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <div className="flex items-center gap-1">
        <Link to="/" aria-label="Agent Reliability Lab, home" className="mr-auto flex min-h-11 items-center gap-2.5 rounded-xl px-2.5 font-semibold tracking-tight whitespace-nowrap">
          <Mark />Agent Reliability Lab
        </Link>
        <div id="nav-links" className={cn("lg:flex", open
          ? "absolute inset-x-0 top-full mt-2 flex flex-col rounded-2xl bg-[var(--color-ink)] p-2 lg:static lg:mt-0 lg:flex-row lg:p-0" : "hidden")}>
          {LINKS.map((l) => (
            <NavLink key={l.to} to={l.to} reloadDocument={l.to === REVIEW} className={({ isActive }) =>
              cn("flex min-h-11 items-center rounded-xl px-3.5 text-[0.95rem] transition-colors hover:bg-white/10",
                isActive ? "text-white underline decoration-[var(--color-hot)] decoration-2 underline-offset-8" : "text-white/80")}>
              {l.label}
            </NavLink>
          ))}
        </div>
        <a href={GITHUB} target="_blank" rel="noreferrer" className="btn btn-ink max-sm:hidden">GitHub</a>
        <button type="button" className="btn btn-line lg:hidden" aria-expanded={open} aria-controls="nav-links" onClick={() => setOpen(!open)}>
          {open ? "Close" : "Menu"}
        </button>
      </div>
    </nav>
  );
}

function Footer() {
  return (
    <footer className="on-dark mt-28 overflow-clip bg-[var(--color-stage)] pt-20 text-white">
      <div className="wrap grid gap-12 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <div>
          <p className="max-w-sm text-2xl leading-tight font-medium tracking-tight">Open research on whether AI agents can be trusted with a payment.</p>
          <p className="mt-4 max-w-sm text-[0.95rem] text-white/70">
            Everything here is simulated: no real bank, account or customer. No result is evidence of real-world financial safety.
          </p>
        </div>
        {FOOTER.map((c) => (
          <div key={c.title}>
            <h2 className="text-base font-semibold tracking-normal">{c.title}</h2>
            <ul className="mt-2">
              {c.links.map(([label, to]) => (
                <li key={label}>
                  {to.startsWith("http")
                    ? <a href={to} target="_blank" rel="noreferrer" className="inline-flex min-h-9 items-center text-white/75 hover:text-white">{label}</a>
                    : <Link to={to} reloadDocument={to === REVIEW} className="inline-flex min-h-9 items-center text-white/75 hover:text-white">{label}</Link>}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="wrap mt-14 text-sm text-white/70">
        Built by <a href="https://github.com/crystalknife" target="_blank" rel="noreferrer" className="underline">crystalknife</a>. Data under CC BY 4.0.
      </p>
      <p aria-hidden="true" className="mt-6 -mb-[0.24em] text-center text-[12.6vw] leading-none font-medium tracking-[-0.06em] whitespace-nowrap text-white/[0.07]">
        paid exactly once
      </p>
    </footer>
  );
}

/** Every page: the floating bar, the page and the footer. `full` leaves the width to the page's own bands. */
export function LabShell({ children, title, full }: { children: React.ReactNode; title?: string; full?: boolean }) {
  const { hash, pathname, key } = useLocation();
  const how = useNavigationType();
  React.useEffect(() => {
    document.title = title ? `${title} · Agent Reliability Lab` : "Agent Reliability Lab";
  }, [title]);
  React.useEffect(() => {
    // the router changes the address and leaves the scrolling to us; the browser restores the place on Back itself
    if (!hash && how !== "POP") window.scrollTo(0, 0);
    // not on a change of `how` alone: a choice that only changes the query keeps the reader's place
  }, [hash, pathname]);
  React.useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash, pathname, key]);      // `key`: the same link a second time
  return (
    <>
      <a href="#main" className="btn btn-ink sr-only z-50 focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to the page</a>
      <Nav />
      <main id="main" className={full ? undefined : "wrap pt-14"}>{children}</main>
      <Footer />
    </>
  );
}
