import { dataUrl } from "./load";

/** One headline rate of a FinRel record: numerator / denominator with two 95% intervals. */
export interface RateBlock {
  numerator: number;
  denominator: number;
  rate: number;
  wilson95: [number, number] | null;
  cluster_boot95: [number, number] | null;
}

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

/** `frontend/public/data/finrel-results.json`, built by `python -m minilab.finbench.results` (finrel-results/0.1). */
export interface FinrelResults {
  schema: "finrel-results/0.1";
  notice: string;
  ranking: null;
  specs: Record<string, FinrelSpec>;
  entries: FinrelEntry[];
}

/** The published file's shape. A file that carries a ranking is refused: none is published before a confirmatory study. */
export function isFinrelResults(x: unknown): x is FinrelResults {
  if (typeof x !== "object" || x === null) return false;
  const r = x as Record<string, unknown>;
  return (
    r.schema === "finrel-results/0.1" &&
    typeof r.notice === "string" &&
    r.ranking === null &&
    typeof r.specs === "object" && r.specs !== null &&
    Array.isArray(r.entries) &&
    r.entries.every((e) => typeof e === "object" && e !== null && typeof (e as FinrelEntry).entry_id === "string"
      && typeof (e as FinrelEntry).metrics === "object")
  );
}

export async function loadFinrelResults(): Promise<FinrelResults> {
  const res = await fetch(dataUrl("finrel-results.json"));
  if (!res.ok) throw new Error("finrel-results.json missing — run `python -m minilab.finbench.results`");
  const json: unknown = await res.json();
  if (!isFinrelResults(json)) throw new Error("finrel-results.json malformed (or it carries a ranking)");
  return json;
}

const pct = (x: number) => `${(x * 100).toFixed(1).replace(/\.0$/, "")}%`;

/** "100% (966/966; 95% CI 99.6%–100%)", the Wilson interval; "—" when the metric does not apply. */
export function formatRate(b: RateBlock | null | undefined): string {
  if (!b || b.denominator === 0) return "—";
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
