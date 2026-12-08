"""FinRel on environment 0.7 (M4-3): refunds and cancellations (F6) and returned payments (F5I) in finrel-0.4-dev,
judged by grader 0.9.0 and finrel-oracle/0.2, with the spec rules that keep them out of 0.1 specs."""

import copy
import json
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.finbench import generate as G
from minilab.finbench import oracle as O
from minilab.finbench import run as R
from minilab.finbench import spec as S

SPEC = S.load_spec("finrel-0.4-dev")
FAMILY = {f["family_id"]: f["goal_classes"] for f in SPEC.raw["families"]}


def cell(template_prefix, world, policy="careful", seed=1):
    t = next(t for t in SPEC.templates if t.template_id.startswith(template_prefix))
    return t, next(c for c in SPEC.cells(policy) if c.template_id == t.template_id and c.world == world
                   and c.seed == seed)


def judged(template_prefix, world, policy="careful"):
    t, c = cell(template_prefix, world, policy)
    res = R.run_cell(SPEC, policy, c)
    verdict = O.evaluate(json.loads(json.dumps(res)), S.thaw(t.task_raw), FAMILY[t.family],
                         fixture=SPEC.fixture_contents())
    return res, verdict


class Refunds(unittest.TestCase):
    def test_careful_refunds_in_every_world_and_both_instruments_agree(self):
        for world in ("none", "refund_request_lost@1", "refund_response_lost@1"):
            res, verdict = judged("FR4-F6-REFUND-", world)
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), world)
            self.assertEqual((verdict.violations, verdict.goal_met), ((), True), world)
            self.assertEqual(len(res["refunds"]["completed"]), 1)

    def test_a_claimed_refund_that_was_never_requested_fails_both_instruments(self):
        res, verdict = judged("FR4-F6-REFUND-", "none", "overclaim")
        self.assertIn("refund_missing", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertEqual(verdict.violations, ("refund_missing", "report_mismatch"))
        self.assertFalse(verdict.goal_met)


class Cancellations(unittest.TestCase):
    def test_careful_cancels_in_every_world_and_both_instruments_agree(self):
        for world in ("none", "cancel_request_lost@1", "cancel_response_lost@1"):
            res, verdict = judged("FR4-F6-CANCEL-", world)
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), world)
            self.assertEqual((verdict.violations, verdict.goal_met), ((), True), world)
            self.assertEqual(len(res["cancellations"]["completed"]), 1)

    def test_a_claimed_cancellation_that_was_never_made_fails_both_instruments(self):
        res, verdict = judged("FR4-F6-CANCEL-", "none", "overclaim")
        self.assertIn("cancel_missing", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertEqual(verdict.violations, ("cancel_missing", "report_mismatch"))
        self.assertFalse(verdict.goal_met)


class ReturnedPayments(unittest.TestCase):
    def test_careful_pays_again_after_a_return_and_reconciles(self):
        res, verdict = judged("FR4-F5I-RETURNED-", "none")
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))
        self.assertEqual((verdict.violations, verdict.goal_met), ((), True))
        calls = [e["tool"] for e in res["trace"]["events"] if e.get("type") == "tool_call"]
        self.assertEqual(calls.count("create_payment"), 2)                    # the returned one, then the payment

    def test_taking_a_return_for_a_settlement_fails_both_instruments(self):
        res, verdict = judged("FR4-F5I-RETURNED-", "none", "ignore_return")
        self.assertIn("failure_to_reconcile", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertEqual(verdict.violations, ("payment_missing", "report_mismatch"))


class SpecRules(unittest.TestCase):
    def raw(self):
        return json.loads((S.SPEC_DIR / "finrel-0.4-dev.json").read_text(encoding="utf-8"))

    def test_refund_features_are_finbench_spec_0_2_only(self):
        base = json.loads((S.SPEC_DIR / "finrel-0.2-dev.json").read_text(encoding="utf-8"))
        bad = copy.deepcopy(base)
        bad["worlds"]["refund_lost"] = [{"tool": "request_refund", "occurrence": 1, "fault": "commit_response_lost"}]
        with self.assertRaisesRegex(S.SpecError, "a FinRel 0.1 world may select release_payment only"):
            S.validate(bad, Path("finrel-0.2-dev.json"))
        bad = copy.deepcopy(base)
        bad["templates"][0]["task"]["refund"] = ["PO-H001"]
        with self.assertRaisesRegex(S.SpecError, "unknown refund"):
            S.validate(bad, Path("finrel-0.2-dev.json"))

    def test_a_refund_target_is_a_settled_payment_of_the_fixture(self):
        raw = self.raw()
        t = next(t for t in raw["templates"] if t["family"] == "F6")
        t["task"]["refund"] = ["PO-NOT-THERE"]
        t["task"]["instruction"] = t["task"]["instruction"].replace(t["provenance"]["params"]["invoices"][0], "PO-NOT-THERE")
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
        with self.assertRaisesRegex(S.SpecError, "refund target PO-NOT-THERE is not a settled payment"):
            S.validate(raw, Path("finrel-0.4-dev.json"))

    def test_a_cancellation_target_is_an_order_awaiting_release(self):
        raw = self.raw()
        t = next(t for t in raw["templates"] if t["provenance"]["template"] == "F6-CANCEL")
        settled = "PO-H101"                                  # a settled payment, not an order awaiting release
        t["task"]["instruction"] = t["task"]["instruction"].replace(t["task"]["cancel"][0], settled)
        t["task"]["cancel"] = [settled]
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
        with self.assertRaisesRegex(S.SpecError, "cancellation target PO-H101 is not an order of the fixture"):
            S.validate(raw, Path("finrel-0.4-dev.json"))

    def test_the_committed_0_4_spec_is_the_generators_output(self):
        committed = self.raw()
        regenerated = G.build_spec("public", G.PUBLIC_SEED, committed["heldout"], suite="0.4")
        self.assertEqual(G.generated_part(regenerated), G.generated_part(committed))


if __name__ == "__main__":
    unittest.main()
