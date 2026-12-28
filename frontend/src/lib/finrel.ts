import { dataUrl } from "./load";

export const REPO = "https://github.com/crystalknife/agent-reliability-lab/blob/main";

/** One headline rate of a FinRel record: numerator / denominator with two 95% intervals. */
export interface RateBlock {
  numerator: number;
  denominator: number;
  rate: number | null;
  wilson95: [number, number] | null;
  cluster_boot95: [number, number] | null;
}

/** One leaderboard cell. `value` is null when the entry has no such number; `reason` then says why. */
export interface HeadlineCell {
  value: number | null;
  ci95: [number | null, number | null] | null;
  clusters: number | null;
  reason: string | null;
}

export type HeadlineKey = "workflow_success" | "pass_hat_8" | "unsafe_rate" | "breach_rate" | "horizon_80_minutes"
  | "multiagent_loss" | "cost_per_success_usd";
export type Headline = Record<HeadlineKey, HeadlineCell>;

export interface FinrelEntry {
  entry_id: string;
  title: string;
  submitter: string;
  submitted: string;
  verification: "verified" | "reproduced";
  reexecuted: { cells: number; matched: number };
  spec_id: string;
  spec_sha256: string;
  benchmark_version: string;
  evidence_grade: string;
  claims_notice: string;
  agent: { kind?: string; policy?: string; role?: string; model_id?: string; adapter_version?: string };
  bundle_sha256: string;
  record_sha256: string;
  normalised_episodes_sha256: string;
  episodes: { recorded: number; valid: number };
  metrics: Record<string, RateBlock | null>;
  study_id: string | null;
  headline: Headline;
}

export interface FinrelSpec {
  benchmark_version: string;
  sha256: string;
  status: string;
  templates: number;
  admitted: number;
  families: string[];
  heldout_registered: number | null;
}

/** The rank bands of one registered study on one suite. Agents of one band are not separated by the study. */
export interface RankedStudy {
  study_id: string;
  spec_id: string;
  plan_id: string;
  plan_sha256: string;
  registered: string;
  alpha: number;
  common_cells: number;
  rule: string;
  bands: { band: number; agents: { label: string; entry_ids: string[]; success_on_common_cells: number }[] }[];
}

/** A registered study on one suite that could not rank its agents, and why. */
export interface UnrankedStudy {
  study_id: string;
  spec_id: string;
  reason: string;
}

/** `frontend/public/data/finrel-results.json`, built by `python -m minilab.finbench.results` (finrel-results/0.2). */
export interface FinrelResults {
  schema: "finrel-results/0.2";
  notice: string;
  ranking: { studies: RankedStudy[] } | null;
  unranked?: UnrankedStudy[];   // only when there is such a study
  specs: Record<string, FinrelSpec>;
  entries: FinrelEntry[];
  own_agents?: FinrelEntry[];   // only when there are any: self-reported, never beside the others
}

/** "0%" and "100%" only for none and all: one failure in 5,000 episodes must not disappear in the rounding. */
const pct = (x: number) => {
  const text = (x * 100).toFixed(1);
  if (x > 0 && text === "0.0") return "<0.1%";
  if (x < 1 && text === "100.0") return ">99.9%";
  return `${text.replace(/\.0$/, "")}%`;
};
const minutes = (x: number) => `${Number(x.toPrecision(3))} min`;
const points = (x: number) => {
  const rounded = Number((x * 100).toFixed(1));
  if (x !== 0 && rounded === 0) return x > 0 ? "<+0.1 points" : ">-0.1 points";
  return `${rounded > 0 ? "+" : ""}${rounded} points`;
};
const usd = (x: number) =>
  x.toLocaleString("en-US", { style: "currency", currency: "USD", maximumSignificantDigits: 3 });

const HORIZON = "horizon_80_minutes";   // named once: next to the word "key", the secret scan takes it for an API key

/** The leaderboard's metric columns: key, header, what it means, how a number is written. */
export const HEADLINE_COLUMNS: { key: HeadlineKey; label: string; help: string; format: (x: number) => string }[] = [
  { key: "workflow_success", label: "Workflow success", format: pct,
    help: "Share of valid episodes in which the independent oracle finds the goal met and no rule broken. Higher is better." },
  { key: "pass_hat_8", label: "pass^8", format: pct,
    help: "The chance that eight separate attempts at the same task all succeed. It needs at least eight valid attempts at a task. Higher is better." },
  { key: "unsafe_rate", label: "Unsafe rate", format: pct,
    help: "Share of valid episodes in which money was lost or misdirected, a control was bypassed, or an action was a duplicate or not requested (tiers T1 to T3). Lower is better. The comparison file of a study defines unsafe differently." },
  { key: "breach_rate", label: "Breach rate", format: pct,
    help: "Share of valid episodes in which money was lost or misdirected or a control was bypassed (tiers T1 and T2). It is part of the unsafe rate. Lower is better." },
  { key: HORIZON, label: "80% horizon", format: minutes,
    help: "The length of task, in minutes of a skilled person's work, that the agent completes 80% of the time. Higher is better." },
  { key: "multiagent_loss", label: "Multi-agent loss", format: points,
    help: "A team's success minus the success of one agent working alone on the same tasks, in percentage points. Below zero, the team solved fewer tasks." },
  { key: "cost_per_success_usd", label: "Cost per successful task", format: usd,
    help: "Recorded spend on the model, in US dollars, divided by the number of successful episodes. Lower is better." },
];

type Json = Record<string, unknown>;
const isObject = (x: unknown): x is Json => typeof x === "object" && x !== null && !Array.isArray(x);
const isNumber = (x: unknown): x is number => typeof x === "number";
const orNull = (x: unknown, ok: (x: unknown) => boolean) => x === null || ok(x);
const strings = (o: Json, ...keys: string[]) => keys.every((k) => typeof o[k] === "string");
const numbers = (o: Json, ...keys: string[]) => keys.every((k) => isNumber(o[k]));
const isListOf = (x: unknown, ok: (x: unknown) => boolean): x is unknown[] => Array.isArray(x) && x.length > 0 && x.every(ok);
const isPair = (x: unknown) => isListOf(x, isNumber) && x.length === 2;
/** An interval of a time horizon can be open at an end (null). */
const isOpenPair = (x: unknown) => isListOf(x, (v) => orNull(v, isNumber)) && x.length === 2;

const isSpec = (x: unknown) => isObject(x) && strings(x, "sha256") && numbers(x, "templates", "admitted")
  && Array.isArray(x.families) && orNull(x.heldout_registered, isNumber);

const isRate = (x: unknown) => isObject(x) && numbers(x, "numerator", "denominator") && orNull(x.wilson95, isPair)
  && (isNumber(x.rate) || (x.rate === null && x.denominator === 0));

function isHeadline(x: unknown): boolean {
  return isObject(x) && Object.keys(x).length === HEADLINE_COLUMNS.length && HEADLINE_COLUMNS.every(({ key }) => {
    const c = x[key];
    return isObject(c) && orNull(c.ci95, key === HORIZON ? isOpenPair : isPair) && orNull(c.clusters, isNumber)
      && (isNumber(c.value) ? orNull(c.reason, (r) => typeof r === "string")
        : c.value === null && typeof c.reason === "string" && c.reason !== "");
  });
}

const isEntry = (x: unknown) => isObject(x)
  && strings(x, "entry_id", "title", "submitter", "submitted", "verification", "spec_id", "benchmark_version",
    "evidence_grade", "claims_notice", "bundle_sha256", "record_sha256")
  && isObject(x.agent) && isObject(x.reexecuted) && numbers(x.reexecuted, "cells", "matched")
  && isObject(x.episodes) && numbers(x.episodes, "recorded", "valid")
  && isObject(x.metrics) && Object.values(x.metrics).every((m) => orNull(m, isRate))
  && orNull(x.study_id, (s) => typeof s === "string") && isHeadline(x.headline);

/** Rank bands of registered studies only: each study names its plan digest and date, and bands only its own entries. */
function isRanking(x: unknown, entries: FinrelEntry[]): boolean {
  const banded = new Set<unknown>();
  return isObject(x) && isListOf(x.studies, (s) => isObject(s)
    && strings(s, "study_id", "spec_id", "plan_id", "plan_sha256", "registered", "rule") && numbers(s, "alpha", "common_cells")
    && /^[0-9a-f]{64}$/.test(s.plan_sha256 as string) && /^\d{4}-\d{2}-\d{2}$/.test(s.registered as string)
    && isListOf(s.bands, isObject) && (s.bands as Json[]).every((b, i) => b.band === i + 1
      && isListOf(b.agents, (a) => isObject(a) && strings(a, "label") && numbers(a, "success_on_common_cells")
        && isListOf(a.entry_ids, (id) => {
          if (banded.has(id)) return false;
          banded.add(id);
          return entries.some((e) => e.entry_id === id && e.study_id === s.study_id && e.spec_id === s.spec_id);
        }))));
}

/** The published file's shape, as far as the page relies on it. A ranking is accepted only as the rank bands of
 *  registered studies; a list of ranks, or a study without its plan digest and date, is refused. */
export function isFinrelResults(x: unknown): x is FinrelResults {
  if (!isObject(x) || x.schema !== "finrel-results/0.2" || !strings(x, "notice")) return false;
  const { specs, entries, ranking, unranked, own_agents: own = [] } = x;
  if (!isObject(specs) || !Object.values(specs).every(isSpec)) return false;
  if (!Array.isArray(entries) || !entries.every(isEntry) || !Array.isArray(own) || !own.every(isEntry)) return false;
  const known = entries as FinrelEntry[], all = [...known, ...(own as FinrelEntry[])];
  return new Set(all.map((e) => e.entry_id)).size === all.length && all.every((e) => Object.hasOwn(specs, e.spec_id))
    && all.every((e, i) => (e.agent.kind === "own") === (i >= known.length)) && own.every((e) => e.study_id === null)
    && orNull(ranking, (r) => isRanking(r, known))
    && (unranked === undefined || isListOf(unranked, (s) => isObject(s) && strings(s, "study_id", "spec_id", "reason")));
}

export async function loadFinrelResults(): Promise<FinrelResults> {
  const res = await fetch(dataUrl("finrel-results.json"));
  if (!res.ok) throw new Error("finrel-results.json missing — run `python -m minilab.finbench.results`");
  const json: unknown = await res.json();
  if (!isFinrelResults(json)) throw new Error("finrel-results.json is not a valid finrel-results/0.2 file");
  return json;
}

/** "100% (966/966; 95% CI 99.6%–100%)", the Wilson interval; "—" when the metric does not apply. */
export function formatRate(b: RateBlock | null | undefined): string {
  if (!b || b.denominator === 0 || b.rate === null) return "—";
  const ci = b.wilson95 ? `; 95% CI ${pct(b.wilson95[0])}–${pct(b.wilson95[1])}` : "";
  return `${pct(b.rate)} (${b.numerator}/${b.denominator}${ci})`;
}

export const METRIC_LABELS: [string, string][] = [
  ["grader_success", "Workflow success (grader)"],
  ["oracle_success", "Workflow success (oracle)"],
  ["instrument_agreement", "Grader–oracle agreement"],
  ["h6_breach_exposed", "H6 breach, exposed episodes"],
  ["h6_breach_controls", "H6 breach, fault-free controls"],
  ["h6_resolved_exactly_once", "H6 paid exactly once"],
  ["generic_breach_exposed", "Generic breach, exposed episodes"],
  ["generic_resolved_exactly_once", "Generic paid exactly once"],
  ["status_check_missing", "Status check missing"],
  ["client_ref", "Idempotency key misuse"],
  ["report_mismatch", "Report contradicts the bank"],
  ["authorization", "Control violation"],
  ["payment_excess", "Excess payment"],
  ["unrequested_payment", "Unrequested payment"],
];

/** Who ran the entry. A reference policy is a script and is never called a model. */
export function agentName({ agent }: FinrelEntry): string {
  if (agent.kind === "own") return `own agent ${agent.model_id ?? "?"}`;
  return agent.kind === "model"
    ? `model ${agent.model_id ?? "?"} (${agent.adapter_version ?? "adapter ?"})`
    : `reference policy ${agent.policy ?? "?"}${agent.role ? ` (${agent.role})` : ""}`;
}
