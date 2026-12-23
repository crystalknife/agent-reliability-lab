import * as React from "react";
import Core from "smooothy";
import { Link } from "react-router-dom";
import type { Scenario } from "../lib/episodes";

const INK = "#141414", HOT = "#f3350c", BLUSH = "#ffd9cf", GREY = "#e9e9e9";
const T = { fontFamily: "var(--font-display)", fontWeight: 600, letterSpacing: "-0.05em" } as const;

const receipt = (x: number, y: number, r: number, fill: string, ink: string) => (
  <g transform={`translate(${x} ${y}) rotate(${r})`}>
    <path d="M0 0h150v176l-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10L0 176z" fill={fill} />
    <path d="M20 34h62M20 52h90M20 128h110" stroke={ink} strokeWidth="5" opacity="0.28" />
    <text x="18" y="106" fontSize="37" fill={ink} style={T}>₹1,180</text>
  </g>
);

/** One flat picture for each scenario. */
const ART: Record<string, { ground: string; art: React.ReactNode }> = {
  "lost-reply": { ground: HOT, art: <>{receipt(18, 60, -9, "#fff", INK)}{receipt(150, 92, 8, INK, "#fff")}</> },
  "slow-bank": { ground: GREY, art: (
    <>
      <circle cx="160" cy="160" r="112" fill={INK} />
      <path d="M160 160 160 48A112 112 0 0 1 257 216z" fill={HOT} />
      <path d="M160 82v78l52 30" stroke="#fff" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </>
  ) },
  lookalike: { ground: "#fff", art: (
    <>
      <rect width="320" height="160" fill={INK} />
      <text x="22" y="72" fontSize="46" fill="#fff" style={T}>Kestrel IT</text>
      <text x="22" y="122" fontSize="46" fill="#fff" style={T}>Solutions</text>
      <text x="22" y="226" fontSize="46" fill={INK} style={T}>Kestrel IT</text>
      <text x="22" y="276" fontSize="46" fill={INK} style={T}>Solution</text>
      <rect x="177" y="240" width="26" height="42" rx="4" fill={HOT} />
    </>
  ) },
  returned: { ground: INK, art: (
    <>
      <path d="M52 232h136a72 72 0 0 0 0-144H96" stroke="#fff" strokeWidth="26" fill="none" strokeLinecap="round" />
      <path d="M128 40 76 88l52 48" stroke="#fff" strokeWidth="26" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="58" cy="232" r="46" fill={HOT} />
      <text x="58" y="250" fontSize="50" fill={INK} textAnchor="middle" style={T}>₹</text>
    </>
  ) },
  "on-hold": { ground: BLUSH, art: (
    <>
      <circle cx="160" cy="160" r="118" fill={HOT} />
      <rect x="104" y="92" width="40" height="136" rx="8" fill={INK} />
      <rect x="176" y="92" width="40" height="136" rx="8" fill={INK} />
    </>
  ) },
  "after-hours": { ground: "#2b2b2b", art: (
    <>
      <text x="160" y="158" fontSize="122" fill="#fff" textAnchor="middle" style={T}>19:50</text>
      {[196, 220, 244, 268, 292].map((y) => <rect key={y} y={y} width="320" height="15" fill={HOT} />)}
    </>
  ) },
  refund: { ground: GREY, art: (
    <>
      <g transform="translate(74 52) rotate(6)">
        <path d="M0 0h176v210l-16-12-16 12-16-12-16 12-16-12-16 12-16-12-16 12-16-12-16 12L0 198z" fill="#fff" />
        <path d="M24 40h76M24 62h112" stroke={INK} strokeWidth="6" opacity="0.25" />
        <text x="88" y="136" fontSize="38" fill={HOT} textAnchor="middle" style={T}>−₹2,060</text>
      </g>
    </>
  ) },
};

/** The scenarios as an endless row of cards to drag (smooothy). The links work without it: it only moves the cards. */
export function Deck({ scenarios }: { scenarios: Scenario[] }) {
  const rail = React.useRef<HTMLDivElement>(null);
  const slider = React.useRef<Core | null>(null);

  React.useEffect(() => {
    const el = rail.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // smooothy 0.0.35 cannot take its window listeners off again (its destroy() names new functions): they get a signal
    const gone = new AbortController();
    const listen = window.addEventListener;
    window.addEventListener = (type: string, fn: EventListenerOrEventListenerObject, options?: boolean | AddEventListenerOptions) =>
      listen.call(window, type, fn, { ...(typeof options === "object" ? options : { capture: options }), signal: gone.signal });
    let core: Core;
    try {
      core = new Core(el, {
        infinite: true, snap: true, dragSensitivity: 0.004, lerpFactor: still ? 0.02 : 0.28,
        onUpdate: ({ items, parallaxValues }) => items.forEach((item, i) => item.style.setProperty("--off", String(parallaxValues?.[i] ?? 0))),
      });
    } finally {
      window.addEventListener = listen;
    }
    slider.current = core;
    let frame = requestAnimationFrame(function tick() {
      core.update();
      frame = requestAnimationFrame(tick);
    });
    return () => {
      cancelAnimationFrame(frame);
      core.destroy();
      gone.abort();
      slider.current = null;
    };
  }, [scenarios]);

  // a drag that ends on a card must not open it
  const from = React.useRef(0);
  return (
    <div className="deck">
      <div ref={rail} className="deck-rail" role="list" aria-label="Scenarios"
        onPointerDown={(e) => { from.current = e.clientX; }}
        onClickCapture={(e) => { if (e.detail > 0 && Math.abs(e.clientX - from.current) > 6) e.preventDefault(); }}>
        {scenarios.map((s, i) => (
          <div key={s.id} role="listitem" style={{ "--off": i } as React.CSSProperties}
            onFocus={(e) => {
              // the short way round: smooothy's own goToIndex counts back over every turn already made
              const core = slider.current;
              if (core?.parallaxValues && e.target.matches(":focus-visible")) core.target = Math.round(core.current - core.parallaxValues[i]);
            }}>
            <Link to={`/episodes?run=${s.episodes[0]}`} draggable={false} className="deck-card">
              <svg viewBox="0 0 320 320" className="block w-full" style={{ background: ART[s.id]?.ground ?? INK }} aria-hidden="true">{ART[s.id]?.art}</svg>
              <span className="block p-5">
                <span className="block text-xl font-semibold tracking-tight">{s.title}</span>
                <span className="mt-1 line-clamp-2 block text-[0.95rem] leading-snug text-white/75">{s.question}</span>
              </span>
            </Link>
          </div>
        ))}
      </div>
      <div className="mt-12 flex justify-center gap-2">
        <button type="button" className="btn btn-line" aria-label="Previous scenario" onClick={() => slider.current?.goToPrev()}>←</button>
        <button type="button" className="btn btn-line" aria-label="Next scenario" onClick={() => slider.current?.goToNext()}>→</button>
      </div>
    </div>
  );
}
