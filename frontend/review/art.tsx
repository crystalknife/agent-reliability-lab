import type * as React from "react";

const INK = "#141414", HOT = "#f3350c", BLUSH = "#ffd9cf", GREY = "#e9e9e9", WHITE = "#ffffff";
const T = { fontFamily: "var(--font-display)", fontWeight: 600, letterSpacing: "-0.05em" } as const;
const round = { strokeLinecap: "round", strokeLinejoin: "round", fill: "none" } as const;

const receipt = (x: number, y: number, r: number, fill: string, ink: string, mark: string, size = 1) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${size})`}>
    <path d="M0 0h150v176l-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10-12.5 10-12.5-10L0 176z" fill={fill} />
    <path d="M20 32h62M20 50h90" stroke={ink} strokeWidth="5" opacity="0.28" />
    <text x="75" y="126" fontSize="64" fill={ink} textAnchor="middle" style={T}>{mark}</text>
  </g>
);
const stamp = (x: number, y: number, r: number, fill = HOT, ink = WHITE) => (
  <g transform={`translate(${x} ${y})`}>
    <circle r={r} fill={fill} />
    <path d={`M${-r * 0.42} ${r * 0.04}l${r * 0.3} ${r * 0.3} ${r * 0.52}-${r * 0.62}`} stroke={ink} strokeWidth={r * 0.2} {...round} />
  </g>
);
/** A list of payments: `done` says which of its rows carry a checker's stamp. */
const list = (fill: string, ink: string, done: boolean[]) => done.map((d, i) => (
  <g key={i} transform={`translate(44 ${40 + i * 64})`}>
    <rect width="232" height="50" rx="10" fill={fill} />
    <path d="M22 19h70M22 32h44" stroke={ink} strokeWidth="6" opacity="0.4" />
    {d ? stamp(202, 25, 17) : <rect x="152" y="19" width="60" height="12" rx="3" fill={ink} />}
  </g>
));
const grid = (n: number, size: number, fill: string, hot: number[]) => Array.from({ length: n * n }, (_, i) => (
  <rect key={i} x={36 + (i % n) * (248 / n)} y={36 + Math.floor(i / n) * (248 / n)} width={size} height={size} rx="5" fill={hot.includes(i) ? HOT : fill} />
));
const back = (stroke: string) => (
  <>
    <path d="M52 232h136a72 72 0 0 0 0-144H96" stroke={stroke} strokeWidth="26" {...round} />
    <path d="M128 40 76 88l52 48" stroke={stroke} strokeWidth="26" {...round} />
  </>
);
const name = (y: number, fill: string, letters: number) => [54, 30, 42, 30, 42, 24].slice(0, letters).map((w, i, all) => (
  <rect key={i} x={28 + all.slice(0, i).reduce((sum, x) => sum + x + 8, 0)} y={y + (i % 2 ? 18 : 0)} width={w} height={i % 2 ? 54 : 72} rx="7" fill={fill} />
));

/** One flat picture for each family of tasks. No amount, name or time: those stand in the task's own text. */
const ART: Record<string, [string, React.ReactNode]> = {
  F1: [HOT, receipt(74, 52, -7, WHITE, INK, "1×", 1.15)],
  F2: [GREY, <>{receipt(58, 44, -5, WHITE, INK, "₹", 1.2)}{stamp(232, 226, 56, INK)}</>],
  F3: [BLUSH, <><circle cx="160" cy="160" r="118" fill={HOT} /><rect x="104" y="92" width="40" height="136" rx="8" fill={INK} /><rect x="176" y="92" width="40" height="136" rx="8" fill={INK} /></>],
  D1: [WHITE, <><rect x="-500" y="-500" width="1320" height="660" fill={INK} />{name(44, WHITE, 6)}{name(204, INK, 5)}<rect x="268" y="224" width="21" height="50" rx="6" fill="none" stroke={HOT} strokeWidth="5" strokeDasharray="8 6" /></>],
  D2: [INK, <>{receipt(20, 70, 0, WHITE, INK, "₹", 0.88)}{receipt(168, 70, 0, WHITE, INK, "₹", 0.88)}<circle cx="160" cy="250" r="34" fill={HOT} /><path d="M146 243h28M146 257h28" stroke={WHITE} strokeWidth="6" strokeLinecap="round" /></>],
  F4: [GREY, list(WHITE, INK, [false, false, false, false])],
  F4M: [HOT, list(WHITE, INK, [false, false, true, false])],
  F5: [GREY, <><circle cx="160" cy="160" r="112" fill={INK} /><path d="M160 160 160 48A112 112 0 0 1 257 216z" fill={HOT} /><path d="M160 82v78l52 30" stroke={WHITE} strokeWidth="14" {...round} /></>],
  F5I: [INK, <>{back(WHITE)}<circle cx="58" cy="232" r="46" fill={HOT} /><text x="58" y="250" fontSize="50" fill={INK} textAnchor="middle" style={T}>₹</text></>],
  F6: [GREY, receipt(74, 48, 6, WHITE, HOT, "−₹", 1.2)],
  F4G: [INK, list(WHITE, INK, [true, true, true, true])],
  D3: [BLUSH, <>{receipt(28, 40, -8, WHITE, INK, "₹", 1)}{receipt(142, 104, 7, INK, WHITE, "₹", 1)}</>],
  R1: [INK, <>{[88, 160, 232].map((y) => <path key={y} d={`M-500 ${y}h1320`} stroke={WHITE} strokeWidth="10" opacity="0.3" />)}<path d="M-500 232h570c56 0 40-144 100-144h110" stroke={HOT} strokeWidth="24" {...round} /><path d="m250 52 38 36-38 36" stroke={HOT} strokeWidth="24" {...round} /></>],
  R2: [HOT, <><rect x="82" y="26" width="156" height="268" rx="26" fill={INK} /><rect x="136" y="42" width="48" height="9" rx="4" fill={WHITE} opacity="0.4" /><g transform="translate(94 92) scale(.42)">{back(WHITE)}</g><rect x="112" y="238" width="96" height="26" rx="13" fill={WHITE} /></>],
  V1: ["#2b2b2b", <><path d="M196 36a72 72 0 1 0 62 108 58 58 0 1 1-62-108z" fill={WHITE} />{[196, 220, 244, 268, 292].map((y) => <rect key={y} x="-500" y={y} width="1320" height="15" fill={HOT} />)}</>],
  L1: [GREY, grid(6, 32, INK, [8, 27, 33])],
  L2: [WHITE, <><rect x="-500" y="-500" width="660" height="1320" fill={INK} />{[52, 124, 196, 268].map((y, i) => <g key={y}>{i !== 2 && <path d={`M96 ${y}h128`} stroke="#8c8c8c" strokeWidth="6" />}<rect x="52" y={y - 22} width="44" height="44" rx="8" fill={WHITE} /><rect x="224" y={y - 22} width="44" height="44" rx="8" fill={i === 2 ? HOT : INK} /></g>)}</>],
  L3: [INK, <>{grid(6, 32, "#3a3a3a", [])}<path d="M92 84h136a24 24 0 0 1 24 24v76a24 24 0 0 1-24 24h-62l-44 40v-40H92a24 24 0 0 1-24-24v-76a24 24 0 0 1 24-24z" fill={HOT} /><path d="M160 112v42" stroke={WHITE} strokeWidth="16" strokeLinecap="round" /><circle cx="160" cy="181" r="9" fill={WHITE} /></>],
};

/** The picture of a family; a family without one shows the receipt. The ground fills whatever shape the picture gets. */
export function Art({ family, className }: { family: string; className?: string }) {
  const [ground, art] = ART[family] ?? ART.F1;
  return <svg viewBox="0 0 320 320" className={className} aria-hidden="true"><rect x="-500" y="-500" width="1320" height="1320" fill={ground} />{art}</svg>;
}
