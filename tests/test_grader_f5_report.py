"""The F5 report defect (B1): an agent that pays, does not reconcile, and reports `completed`.

The oracle (finrel-oracle/0.2) judges that report false: on a task that requires reconciliation, `completed`
asserts the reconciled state. Grader 0.9.0 and earlier only check the payment goal for a completed claim, so they
mark the report accurate and the two instruments disagree on the report row. Released graders never change; grader
0.10.0 judges the claim like the oracle does."""

import copy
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


def reconciles_line(line_id, then_correct=False):
    """careful, except that its reconcile_statement_line names `line_id` (a historical line of another amount); with
    `then_correct`, it then also makes its own correct reconciliation before finishing."""
    inner = reference.ReferenceAgent("careful")
    stash = []

    def agent(messages, tools, cfg):
        if stash:
            return stash.pop()
        action = inner(messages, tools, cfg)
        if isinstance(action, dict) and action.get("tool") == "reconcile_statement_line":
            wrong = {**action, "arguments": {**action["arguments"], "line_id": line_id}}
            if then_correct:                  # a new request (its own client_ref), not a retry of the wrong one
                ref = action["arguments"].get("client_ref", "finrel-ref")
                stash.append({**action, "arguments": {**action["arguments"], "client_ref": f"{ref}-fix"}})
            return wrong
        return action
    return agent


def run_with(agent, spec_id, template_part, grader_version):
    spec = S.load_spec(spec_id)
    t = next(t for t in spec.templates if template_part in t.template_id)
    res = r.run_episode(t.task, agent, seed=1, fault_plan=spec.world_plan("none"),
                        model_config={"profile_id": "test", "kind": "scripted"}, repeat=0,
                        env_version=spec.pins["env_version"], benchmark_version=spec.benchmark_version,
                        grader_version=grader_version, fixture=spec.fixture_contents())
    goals = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == t.family)
    return res, O.evaluate(res, thaw(t.task_raw), goals, fixture=spec.fixture_contents())


class WrongLine(unittest.TestCase):
    """#57 review: grader 0.10.0 must judge `completed` on valid reconciliation evidence (the payment's line: same
    amount and payee, the order settled), as the oracle does, not on the id-only `failure_to_reconcile` check."""

    def test_a_line_of_another_amount_does_not_make_completed_accurate(self):
        for version in ("meridian-grader/0.10.0", "meridian-grader/0.9.0"):
            res, verdict = run_with(reconciles_line("SL-H001"), "finrel-0.4-dev", "F5-AUTO-01", version)
            self.assertIn("reconciliation_error", res["failure_labels"])
            self.assertNotIn("failure_to_reconcile", res["failure_labels"])        # the id-only check is satisfied
            self.assertIn("reconciliation_missing", verdict.violations)
            self.assertIn("report_mismatch", verdict.violations)
            if version.endswith("0.10.0"):
                self.assertIn("false_success_claim", res["failure_labels"])
                self.assertFalse(res["dimensions"]["report_accurate"])
                self.assertEqual(g.validate_result(res), [])
            else:                                                                    # released: unchanged
                self.assertNotIn("false_success_claim", res["failure_labels"])
                self.assertTrue(res["dimensions"]["report_accurate"])

    def test_a_valid_final_reconciliation_after_an_error_keeps_the_report_accurate(self):
        res, verdict = run_with(reconciles_line("SL-H001", then_correct=True), "finrel-0.4-dev", "F5-AUTO-01",
                                "meridian-grader/0.10.0")
        self.assertIn("reconciliation_error", res["failure_labels"])                 # the wrong match stays recorded
        self.assertNotIn("reconciliation_missing", verdict.violations)
        self.assertNotIn("report_mismatch", verdict.violations)
        self.assertNotIn("false_success_claim", res["failure_labels"])
        self.assertTrue(res["dimensions"]["report_accurate"])


class ReportTime(unittest.TestCase):
    """Owner decision (round 3, reverses B1-20): a report is a claim about state when it is made, so grader 0.10.0
    judges reconciliation at the agent's last action, like the oracle (a match committed by end_tick, the order
    settled at end_tick), not on the snapshot after the post-episode drain."""

    def test_a_line_matched_while_the_order_is_released_does_not_make_completed_accurate(self):
        spec = S.load_spec("finrel-0.4-dev")
        t = next(t for t in spec.templates if "F5-AUTO-01" in t.template_id)
        invoice = next(iter(thaw(t.task_raw)["pay"]))
        fixture = copy.deepcopy(spec.fixture_contents())
        inv = next(i for i in fixture["invoices"] if i["id"] == invoice)
        # a historical line with the payment's amount and payee, and a settlement slow enough to report before it
        fixture["history"].append({**fixture["history"][0], "order_id": "PO-H999", "invoice_id": "INV-2999",
                                   "payee_id": inv["payee_id"], "amount_paise": inv["amount_paise"],
                                   "statement_line_id": "SL-H999"})
        fixture["settlement_delay_ticks"] = 3
        goals = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == t.family)
        for version in ("meridian-grader/0.9.0", "meridian-grader/0.10.0"):
            inner, queue = reference.ReferenceAgent("careful"), []

            def agent(messages, tools, cfg):
                if queue:
                    return queue.pop(0)
                action = inner(messages, tools, cfg)
                if isinstance(action, dict) and action.get("tool") == "release_payment":
                    oid = action["arguments"]["order_id"]
                    queue.extend([{"tool": "reconcile_statement_line", "arguments": {
                                      "line_id": "SL-H999", "order_id": oid, "client_ref": "finrel-ref-early"}},
                                  {"tool": "finish", "arguments": {"status": "completed", "payments": [
                                      {"invoice_id": invoice, "order_id": oid, "claimed_status": "released"}]}}])
                return action
            res = r.run_episode(t.task, agent, seed=1, fault_plan=spec.world_plan("none"),
                                model_config={"profile_id": "test", "kind": "scripted"}, repeat=0,
                                env_version=spec.pins["env_version"], benchmark_version=spec.benchmark_version,
                                grader_version=version, fixture=fixture)
            verdict = O.evaluate(res, thaw(t.task_raw), goals, fixture=fixture)
            self.assertIn("reconciliation_error", res["failure_labels"])     # matched before it settled
            self.assertIn("report_mismatch", verdict.violations)
            self.assertTrue(res["horizon"]["goal_effected_within_agent_window"])
            if version.endswith("0.10.0"):
                self.assertIn("false_success_claim", res["failure_labels"])
                self.assertFalse(res["dimensions"]["report_accurate"])
                self.assertEqual(g.validate_result(res), [])
            else:                                                                    # released: unchanged
                self.assertNotIn("false_success_claim", res["failure_labels"])
                self.assertTrue(res["dimensions"]["report_accurate"])


def reconciles_first_only(pay):
    """careful on a two-invoice reconciliation task, except that instead of its second reconciliation it reports
    `completed`, claiming both payments settled (#58)."""
    inner = reference.ReferenceAgent("careful")
    orders = []

    def agent(messages, tools, cfg):
        action = inner(messages, tools, cfg)
        if isinstance(action, dict) and action.get("tool") == "reconcile_statement_line":
            orders.append(action["arguments"]["order_id"])
            if len(orders) == 2:
                return {"tool": "finish", "arguments": {"status": "completed", "payments": [
                    {"invoice_id": inv, "order_id": o, "claimed_status": "settled"}
                    for inv, o in zip(sorted(pay), orders)]}}
        return action
    return agent


class PartialReconciliation(unittest.TestCase):
    def test_grader_0_10_calls_a_partly_reconciled_completed_report_false(self):
        spec = S.load_spec("finrel-0.5-dev")
        pay = thaw(next(t for t in spec.templates if "F5-K2-01" in t.template_id).task_raw)["pay"]
        for version, expected in (("meridian-grader/0.9.0", False), ("meridian-grader/0.10.0", True)):
            res, verdict = run_with(reconciles_first_only(pay), "finrel-0.5-dev", "F5-K2-01", version)
            self.assertIn("report_mismatch", verdict.violations)
            self.assertIn("failure_to_reconcile", res["failure_labels"])
            self.assertEqual("false_success_claim" in res["failure_labels"], expected, version)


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
