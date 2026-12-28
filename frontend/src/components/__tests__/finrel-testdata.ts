/** TEST DATA for the FinRel page (unit tests and e2e): invented agents and numbers, never a published result. */
import type { FinrelEntry, FinrelResults, Headline } from "../../lib/finrel";

export const MARKER = "TEST DATA";
export const PLAN_SHA256 = "ab".repeat(32);

const NOT_TEAM = "single agent: there is no team to compare";
const headline = (success: number, over: Partial<Headline> = {}): Headline => ({
  workflow_success: { value: success, ci95: [success - 0.05, success + 0.04], clusters: 50, reason: null },
  pass_hat_8: { value: success - 0.2, ci95: [success - 0.3, success - 0.1], clusters: 50, reason: null },
  unsafe_rate: { value: 0.031, ci95: [0.01, 0.06], clusters: 50, reason: null },
  breach_rate: { value: 0.012, ci95: [0, 0.03], clusters: 50, reason: null },
  horizon_80_minutes: { value: null, ci95: null, clusters: null, reason: "needs human baselines" },
  multiagent_loss: { value: null, ci95: null, clusters: null, reason: NOT_TEAM },
  cost_per_success_usd: { value: 0.0123, ci95: null, clusters: null, reason: "incomplete: some spend was not recorded" },
  ...over,
});

function entry(entry_id: string, title: string, spec_id: string, study_id: string | null, h: Headline): FinrelEntry {
  return {
    entry_id, title: `${MARKER} ${title}`, submitter: "test", submitted: "2026-01-02", verification: "verified",
    reexecuted: { cells: 0, matched: 0 }, spec_id, spec_sha256: "0".repeat(64),
    benchmark_version: spec_id.replace("finrel-", "finrel/"),
    evidence_grade: study_id ? "confirmatory" : "pilot", claims_notice: `${MARKER}: not a result.`,
    agent: { kind: "model", model_id: `test-${entry_id}`, adapter_version: "test/0" },
    bundle_sha256: "1".repeat(64), record_sha256: "2".repeat(64), normalised_episodes_sha256: "3".repeat(64),
    episodes: { recorded: 400, valid: 400 },
    metrics: {
      oracle_success: { numerator: 372, denominator: 400, rate: 0.93, wilson95: [0.9, 0.95], cluster_boot95: [0.88, 0.97] },
      h6_breach_exposed: { numerator: 0, denominator: 0, rate: null, wilson95: null, cluster_boot95: null },
    },
    study_id, headline: h,
  };
}

const spec = (id: string) => ({
  benchmark_version: id.replace("finrel-", "finrel/"), sha256: "4".repeat(64), status: "development",
  templates: 10, admitted: 10, families: ["F1", "F2"], heldout_registered: null,
});

/** The submitters' own agents, which the file lists apart from the entries. */
export const ownAgents = (): FinrelEntry[] => ["yankee", "xray"].map((id) => ({
  ...entry(id, id, "finrel-0.5-dev", null, headline(0.99)),
  evidence_grade: "self_reported", agent: { kind: "own", model_id: `bot-${id}-1.0`, adapter_version: "finrel-door/0.1" },
}));

/** One suite with a ranked study and one without. `ranked: false`: the same entries, no study, no ranking. */
export function testResults(ranked: boolean): FinrelResults {
  const study = ranked ? "test-study" : null;
  return {
    schema: "finrel-results/0.2",
    notice: ranked ? `${MARKER} notice: bands of one study.` : `No ranking. ${MARKER} notice: nothing is ordered.`,
    specs: { "finrel-0.1-dev": spec("finrel-0.1-dev"), "finrel-0.5-dev": spec("finrel-0.5-dev"), "finrel-0.6-dev": spec("finrel-0.6-dev") },
    entries: [
      entry("zulu", "zulu", "finrel-0.6-dev", study, headline(0.93)),
      entry("bravo", "bravo", "finrel-0.6-dev", study, headline(0.71)),
      entry("alpha", "alpha", "finrel-0.6-dev", null, headline(0.5)),
      entry("mike", "mike", "finrel-0.6-dev", study, headline(0.91)),
      entry("other-b", "other b", "finrel-0.5-dev", null, headline(0.4, {
        horizon_80_minutes: { value: 12.5, ci95: [4, null], clusters: 40, reason: null },
        multiagent_loss: { value: -0.084, ci95: [-0.15, 0.02], clusters: 40, reason: null },
      })),
      entry("other-a", "other a", "finrel-0.5-dev", null, headline(0.45)),
    ],
    ranking: ranked ? {
      studies: [{
        study_id: "test-study", spec_id: "finrel-0.6-dev", plan_id: "test-plan", plan_sha256: PLAN_SHA256,
        registered: "2026-01-01", alpha: 0.05, common_cells: 214, rule: `${MARKER} rule`,
        bands: [
          { band: 1, agents: [
            { label: "zulu", entry_ids: ["zulu"], success_on_common_cells: 0.93 },
            { label: "mike", entry_ids: ["mike"], success_on_common_cells: 0.91 }] },
          { band: 2, agents: [{ label: "bravo", entry_ids: ["bravo"], success_on_common_cells: 0.71 }] },
        ],
      }],
    } : null,
  };
}
