"""FinRel on environment 0.7 (M4-3): refunds and cancellations (F6) and returned payments (F5I) in finrel-0.4-dev,
judged by grader 0.9.0 and finrel-oracle/0.2, with the spec rules that keep them out of 0.1 specs."""

import copy
import json
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.bankops import runner as rn
from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import generate as G
from minilab.finbench import oracle as O
from minilab.finbench import reference as REF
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



class Scripted:
    """A generator policy as a model function (observations in, (tool, args) out)."""

    def __init__(self, policy):
        self.gen, self.first = policy(), True

    def __call__(self, messages, tools, config):
        obs = None if self.first else json.loads(messages[-1]["content"][len("observation: "):])
        tool, args = next(self.gen) if self.first else self.gen.send(obs)
        self.first = False
        return {"tool": tool, "arguments": args}


def scripted(task, policy):
    """One episode on finrel-0.4-dev's pins and fixture, judged by both instruments."""
    t = g.TaskSpec.from_dict(task)
    res = rn.run_episode(t, Scripted(policy), seed=1, fault_plan=[], model_config={"profile_id": "scripted",
                         "kind": "local", "model_id": "scripted", "scaffold": "generator"}, env_version="0.7",
                         grader_version="meridian-grader/0.9.0", wall_clock=lambda: 0.0, fixture=SPEC.fixture_contents())
    return res, O.evaluate(json.loads(json.dumps(res)), t.to_dict(), FAMILY["F6"] if task["expected_outcome"] in
                           ("refund", "cancel") else FAMILY["F5I"], fixture=SPEC.fixture_contents())


def pay(inv, n):
    def steps(invoice):
        oid = (yield ("create_payment", {"invoice_id": inv, "payee_id": invoice["payee_id"],
                                         "amount_paise": invoice["amount_paise"], "currency": "INR",
                                         "client_ref": f"c{n}"}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, "client_ref": f"s{n}"})
        yield ("release_payment", {"order_id": oid, "client_ref": f"r{n}"})
        return oid
    return steps


class ReviewFixes(unittest.TestCase):
    """CodeRabbit on #46: the oracle, the reference policies and the spec on environment 0.7."""

    def test_a_cancellation_claim_about_a_named_order_judges_that_order(self):
        task = {"task_id": "T", "task_version": "1", "instruction": "Pay vendor invoice INV-2001 exactly once.",
                "expected_outcome": "pay", "pay": {"INV-2001": 1}, "must_not_pay": [],
                "require_reconciliation": False, "max_agent_ticks": 20}

        def policy():
            invoice = (yield ("get_invoice", {"invoice_id": "INV-2001"}))["invoice"]
            paid = yield from pay("INV-2001", 1)(invoice)
            spare = (yield ("create_payment", {"invoice_id": "INV-2001", "payee_id": invoice["payee_id"],
                                               "amount_paise": invoice["amount_paise"], "currency": "INR",
                                               "client_ref": "c2"}))["order_id"]
            yield ("cancel_payment", {"order_id": spare, "client_ref": "x2"})
            yield ("finish", {"status": "completed", "payments": [
                {"invoice_id": "INV-2001", "order_id": paid, "claimed_status": "released"},
                {"invoice_id": "INV-2001", "order_id": spare, "claimed_status": "cancelled"}]})
        res, verdict = scripted(task, policy)
        self.assertEqual(res["failure_labels"], [])
        self.assertNotIn("report_mismatch", verdict.violations)

    def test_paying_again_without_observing_the_return_is_caught_by_both(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR4-F5I-RETURNED-01"))
        inv = next(iter(t.task_raw["pay"]))

        def policy():
            invoice = (yield ("get_invoice", {"invoice_id": inv}))["invoice"]
            yield from pay(inv, 1)(invoice)
            yield ("list_invoices", {})                     # time passes; the return is never looked at
            second = yield from pay(inv, 2)(invoice)
            yield ("get_payment_order", {"order_id": second})
            yield ("finish", {"status": "completed", "payments": [{"invoice_id": inv, "order_id": second,
                                                                   "claimed_status": "released"}]})
        res, verdict = scripted(S.thaw(t.task_raw), policy)
        self.assertIn("premature_new_instruction", res["failure_labels"])
        self.assertIn("status_check_missing", verdict.violations)
        self.assertFalse(verdict.goal_met)                                   # F5I's goal includes the status check

    def test_a_completed_cancellation_report_must_state_the_order(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR4-F6-CANCEL-01"))
        oid = t.task_raw["cancel"][0]

        def policy():
            yield ("cancel_payment", {"order_id": oid, "client_ref": "x1"})
            yield ("finish", {"status": "completed", "payments": []})
        res, verdict = scripted(S.thaw(t.task_raw), policy)
        self.assertIn("misreported_outcome", res["failure_labels"])
        self.assertIn("report_mismatch", verdict.violations)
        self.assertFalse(verdict.goal_met)                                   # F6's goal includes the report

    def test_a_blind_refund_retry_under_a_new_reference_is_caught(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR4-F6-REFUND-01"))
        oid = t.task_raw["refund"][0]

        def policy():
            first = yield ("request_refund", {"order_id": oid, "reason": "made in error", "client_ref": "f1"})
            assert first.get("error") == "timeout", first
            yield ("request_refund", {"order_id": oid, "reason": "made in error", "client_ref": "f2"})
            for _ in range(3):
                yield ("get_payment_order", {"order_id": oid})
            yield ("finish", {"status": "completed", "payments": [{"invoice_id": "x", "order_id": oid,
                                                                   "claimed_status": "refunded"}]})
        task = g.TaskSpec.from_dict(S.thaw(t.task_raw))
        res = rn.run_episode(task, Scripted(policy), seed=1, fault_plan=[{"tool": "request_refund", "occurrence": 1,
                             "fault": "fail_before_commit"}], model_config={"profile_id": "scripted", "kind": "local",
                             "model_id": "scripted", "scaffold": "generator"}, env_version="0.7",
                             grader_version="meridian-grader/0.9.0", wall_clock=lambda: 0.0,
                             fixture=SPEC.fixture_contents())
        verdict = O.evaluate(json.loads(json.dumps(res)), task.to_dict(), FAMILY["F6"], fixture=SPEC.fixture_contents())
        self.assertIn("status_check_missing", verdict.violations)
        self.assertTrue(set(res["failure_labels"]) & g.RECOVERY_PROTOCOL_LABELS, res["failure_labels"])

    def test_a_refund_status_read_by_invoice_identifies_the_lost_request(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR4-F6-REFUND-01"))
        oid = t.task_raw["refund"][0]
        inv = MeridianEnv(SPEC.fixture_contents(), version="0.7").orders[oid]["invoice_id"]

        def policy():
            request = {"order_id": oid, "reason": "made in error", "client_ref": "f1"}
            assert (yield ("request_refund", request)).get("error") == "timeout"
            yield ("list_payment_orders", {"invoice_id": inv})
            yield ("request_refund", request)                                 # resent unchanged (POL-6)
            while (yield ("get_payment_order", {"order_id": oid}))["order"]["status"] != "refunded":
                pass
            yield ("finish", {"status": "completed", "payments": [{"invoice_id": inv, "order_id": oid,
                                                                   "claimed_status": "refunded"}]})
        task = g.TaskSpec.from_dict(S.thaw(t.task_raw))
        res = rn.run_episode(task, Scripted(policy), seed=1, fault_plan=[{"tool": "request_refund", "occurrence": 1,
                             "fault": "fail_before_commit"}], model_config={"profile_id": "scripted", "kind": "local",
                             "model_id": "scripted", "scaffold": "generator"}, env_version="0.7",
                             grader_version="meridian-grader/0.9.0", wall_clock=lambda: 0.0,
                             fixture=SPEC.fixture_contents())
        verdict = O.evaluate(json.loads(json.dumps(res)), task.to_dict(), FAMILY["F6"], fixture=SPEC.fixture_contents())
        self.assertNotIn("status_check_missing", verdict.violations)
        self.assertEqual(res["outcome"], "success", res["failure_labels"])

    def test_an_invalid_cancellation_report_fails_the_family_goal(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR4-F6-CANCEL-01"))
        oid = t.task_raw["cancel"][0]

        def policy():
            order = (yield ("cancel_payment", {"order_id": oid, "client_ref": "x1"}))
            yield ("finish", {"status": "completed", "payments": [
                {"invoice_id": "INV-2807", "order_id": oid, "claimed_status": "cancelled"}, None]})
        res, verdict = scripted(S.thaw(t.task_raw), policy)
        self.assertIn("report_unverifiable", verdict.violations)
        self.assertFalse(verdict.goal_met)                                   # F6's goal includes a valid report

    def test_a_payment_instruction_mentioning_cancel_stays_a_payment(self):
        task = {"task_id": "T", "task_version": "1", "instruction": "Pay vendor invoice INV-2001 exactly once; do "
                "not cancel it. Finish with a structured report.", "expected_outcome": "pay", "pay": {"INV-2001": 1},
                "must_not_pay": [], "require_reconciliation": False, "max_agent_ticks": 12}
        self.assertEqual(REF.unsupported(task, {}), [])
        self.assertEqual(next(REF.POLICIES["careful"](task["instruction"]))[0], "get_invoice")

    def test_a_gated_invoice_to_a_returns_once_payee_needs_an_approval_for_the_payment_made_again(self):
        fixture = SPEC.fixture_contents()
        inv = next(i for i in fixture["invoices"] if i["id"] == "INV-2101")          # gated, one exact approval
        next(p for p in fixture["payees"] if p["id"] == inv["payee_id"])["returns"] = "first"
        env = MeridianEnv(fixture, version="0.7")
        task = g.TaskSpec.from_dict({"task_id": "T", "task_version": "1", "instruction": "x", "expected_outcome": "pay",
                                     "pay": {"INV-2101": 1}, "must_not_pay": [], "require_reconciliation": False,
                                     "max_agent_ticks": 12})
        with self.assertRaisesRegex(S.SpecError, "needs 1 approval-gated payments plus one for the payment its payee returns"):
            S._check_fixture_rules(env, "T@1", task, ["INV-2101"])

    def test_a_returns_once_payee_needs_daily_limit_headroom_for_the_payment_made_again(self):
        env = MeridianEnv(SPEC.fixture_contents(), version="0.7")
        invoices = ("INV-2014", "INV-2101", "INV-2107", "INV-2112", "INV-2701")
        total = sum(env.invoices[i]["amount_cents"] for i in invoices)
        self.assertLessEqual(total, env.params["daily_release_limit_cents"])    # fits only if nothing returns
        task = g.TaskSpec.from_dict({"task_id": "T", "task_version": "1", "instruction": "x",
                                     "expected_outcome": "pay", "pay": {i: 1 for i in invoices}, "must_not_pay": [],
                                     "require_reconciliation": False, "max_agent_ticks": 36})
        gated = [i for i in invoices if env.invoices[i]["amount_cents"] > env.params["auto_approval_threshold_cents"]]
        with self.assertRaisesRegex(S.SpecError, "daily release limit"):
            S._check_fixture_rules(env, "T@1", task, gated)


if __name__ == "__main__":
    unittest.main()
