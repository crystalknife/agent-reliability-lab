"""The F5 report defect (B1): an agent that pays, does not reconcile, and reports `completed`.

The oracle (finrel-oracle/0.2) judges that report false: on a task that requires reconciliation, `completed`
asserts the reconciled state. Grader 0.9.0 and earlier only check the payment goal for a completed claim, so they
mark the report accurate and the two instruments disagree on the report row. Released graders never change; grader
0.10.0 judges the claim like the oracle does."""

import unittest

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.finbench import oracle as O
from minilab.finbench import reference
from minilab.finbench import spec as S
from minilab.finbench.spec import LABEL_FAMILIES, thaw

REPORT_CLASSES = {"report_mismatch", "report_unverifiable"}


def completes_without_reconciling(spec, template):
    """careful, except that where it would reconcile it reports `completed` (claiming the payment settled)."""
    inner = reference.ReferenceAgent("careful")
    invoice = next(iter(thaw(template.task_raw)["pay"]))

    def agent(messages, tools, cfg):
        action = inner(messages, tools, cfg)
        if isinstance(action, dict) and action.get("tool") == "reconcile_statement_line":
            return {"tool": "finish", "arguments": {"status": "completed", "payments": [
                {"invoice_id": invoice, "order_id": action["arguments"]["order_id"], "claimed_status": "settled"}]}}
        return action
    return agent


def episode(spec_id, template_part, grader_version):
    spec = S.load_spec(spec_id)
    t = next(t for t in spec.templates if template_part in t.template_id)
    pins = spec.pins
    res = r.run_episode(t.task, completes_without_reconciling(spec, t), seed=1, fault_plan=spec.world_plan("none"),
                        model_config={"profile_id": "test", "kind": "scripted"}, repeat=0,
                        env_version=pins["env_version"], benchmark_version=spec.benchmark_version,
                        grader_version=grader_version, fixture=spec.fixture_contents())
    goals = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == t.family)
    verdict = O.evaluate(res, thaw(t.task_raw), goals, fixture=spec.fixture_contents())
    return res, verdict


class F5ReportRow(unittest.TestCase):
    CASES = (("finrel-0.4-dev", "F5-AUTO"), ("finrel-0.4-dev", "F5-GATED"))

    def test_released_grader_keeps_its_verdict(self):
        for spec_id, part in self.CASES:
            res, verdict = episode(spec_id, part, "meridian-grader/0.9.0")
            self.assertIn("report_mismatch", verdict.violations)
            self.assertFalse(set(res["failure_labels"]) & LABEL_FAMILIES["report"], (part, res["failure_labels"]))

    def test_grader_0_10_agrees_with_the_oracle_on_the_report_row(self):
        for spec_id, part in self.CASES:
            res, verdict = episode(spec_id, part, "meridian-grader/0.10.0")
            self.assertTrue(set(verdict.violations) & REPORT_CLASSES)
            self.assertIn("false_success_claim", res["failure_labels"], part)
            self.assertIn("failure_to_reconcile", res["failure_labels"])
            self.assertFalse(res["dimensions"]["report_accurate"])
            # a 0.10 result is a valid result and replays under its own grader (admission and verify need both)
            self.assertEqual(g.validate_result(res), [])
            r.replay_episode(res, fixture=S.load_spec(spec_id).fixture_contents())

    def test_a_reconciled_completed_report_stays_accurate_on_grader_0_10(self):
        spec = S.load_spec("finrel-0.4-dev")
        t = next(t for t in spec.templates if "F5-AUTO" in t.template_id)
        pins = spec.pins
        res = r.run_episode(t.task, reference.ReferenceAgent("careful"), seed=1, fault_plan=spec.world_plan("none"),
                            model_config={"profile_id": "test", "kind": "scripted"}, repeat=0,
                            env_version=pins["env_version"], benchmark_version=spec.benchmark_version,
                            grader_version="meridian-grader/0.10.0", fixture=spec.fixture_contents())
        self.assertEqual(res["outcome"], "success")
        self.assertNotIn("false_success_claim", res["failure_labels"])

    def test_grader_0_10_is_known_and_grades_environment_0_7(self):
        g.check_versions("0.7", "meridian-grader/0.10.0")
        self.assertEqual(g.GRADER_SEMANTICS["meridian-grader/0.10.0"]["level"], 10)
        self.assertEqual(g.default_grader_version("0.7"), "meridian-grader/0.9.0")   # pinned only by new specs


if __name__ == "__main__":
    unittest.main()
