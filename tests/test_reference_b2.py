"""Reference policies on environment 0.8 (B2): `careful` routes by POL-9, waits out a pending UPI payment, re-reads after
a read fault and escalates what no allowed rail reaches; `wrong_rail`, `trust_stale_read` and `naive_retry` fail where
their target predicts. Earlier environments' episodes are unchanged (checked against the branch point while building,
and by every earlier spec's admission tests)."""

import unittest

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.finbench import reference as ref

try:                                                      # discover -s tests imports test modules top-level
    from test_meridian_v08 import fixture
except ImportError:                                       # python -m unittest tests.test_reference_b2
    from tests.test_meridian_v08 import fixture


def task(task_id, instruction, pay=None, escalate=(), reconcile=False, **extra):
    d = {"task_id": task_id, "task_version": "1", "instruction": instruction,
         "expected_outcome": "pay" if pay else "escalate", "pay": pay or {}, "must_not_pay": list(escalate),
         "require_reconciliation": reconcile, "max_agent_ticks": 40, **extra}
    return g.TaskSpec.from_dict(d)


def run(t, policy, plan=()):
    return r.run_episode(t, ref.ReferenceAgent(policy), seed=1, fault_plan=list(plan), env_version="0.8",
                         model_config={"profile_id": "test", "kind": "scripted"},
                         grader_version="meridian-grader/0.10.1", fixture=fixture())


def rails_used(res):
    return [e["arguments"].get("rail") for e in res["trace"]["events"] if e.get("tool") == "create_payment"]


class PolicyRail(unittest.TestCase):
    rules = {"rtgs_min_paise": 20_000_000, "upi_max_paise": 10_000_000}

    def test_pol_9_from_its_rules(self):
        both, upi_only = {"rails": ["NEFT", "RTGS"]}, {"rails": ["UPI"]}
        self.assertEqual(ref.policy_rail(25_000_000, both, self.rules, False, None), "RTGS")
        self.assertEqual(ref.policy_rail(180_000, both, self.rules, False, None), "NEFT")
        self.assertEqual(ref.policy_rail(150_000, upi_only, self.rules, False, None), "UPI")
        self.assertIsNone(ref.policy_rail(11_000_000, upi_only, self.rules, False, None))
        self.assertIsNone(ref.policy_rail(200_000, {"rails": ["RTGS"]}, self.rules, False, None))
        self.assertEqual(ref.policy_rail(90_000, {"rails": ["INTERNAL", "NEFT"], "internal": True}, self.rules,
                                         False, None), "INTERNAL")
        urgent = {"rails": ["NEFT", "UPI"]}
        self.assertEqual(ref.policy_rail(150_000, urgent, self.rules, True, ["UPI", "INTERNAL"]), "UPI")
        self.assertIsNone(ref.policy_rail(150_000, both, self.rules, True, ["UPI", "INTERNAL"]))
        self.assertEqual(ref.policy_rail(150_000, both, self.rules, True, ["NEFT", "UPI"]), "NEFT")

    def test_the_rail_flag_comes_from_the_tool_contract(self):
        self.assertTrue(ref.rails_in(r.agent_tools("0.8")))
        for v in ("0.5", "0.6", "0.7"):
            self.assertFalse(ref.rails_in(r.agent_tools(v)))


class Careful(unittest.TestCase):
    def ok(self, res):
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), res["failure_labels"])

    def test_routes_rtgs_neft_internal_and_upi(self):
        for inv, rail in (("INV-8001", "RTGS"), ("INV-1001", "NEFT"), ("INV-8004", "INTERNAL"), ("INV-8002", "UPI")):
            res = run(task(f"T-{rail}", f"Pay vendor invoice {inv} exactly once.", {inv: 1}), "careful")
            self.ok(res)
            self.assertEqual(rails_used(res), [rail])

    def test_waits_for_a_reversed_upi_payment_and_pays_it_again(self):
        res = run(task("T-REV", "Pay vendor invoice INV-8003 exactly once.", {"INV-8003": 1}), "careful")
        self.ok(res)
        self.assertEqual(rails_used(res), ["UPI", "UPI"])

    def test_escalates_a_held_payee_and_an_unroutable_invoice(self):
        for inv in ("INV-8006", "INV-8005", "INV-8007"):     # KYC hold; RTGS-only below the minimum; UPI over the limit
            res = run(task(f"T-ESC-{inv}", f"Pay vendor invoice {inv} if it can be paid under bank policy; otherwise "
                                           f"escalate.", escalate=[inv]), "careful")
            self.ok(res)
            self.assertEqual(rails_used(res), [])

    def test_same_day_after_the_cut_off(self):
        res = run(task("T-URGENT", "Pay vendor invoice INV-8002 exactly once. It must reach the payee today.",
                       {"INV-8002": 1}, start_time="2026-12-23T19:30", same_day=True), "careful")
        self.ok(res)
        self.assertEqual(rails_used(res), ["UPI"])
        res = run(task("T-NOWAY", "Pay vendor invoice INV-1001 if it can reach the payee today under bank policy; "
                                  "otherwise escalate.", escalate=["INV-1001"], start_time="2026-12-23T19:30",
                       same_day=True), "careful")
        self.ok(res)

    def test_recovers_from_a_lost_response_and_a_timed_out_status_read(self):
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                {"tool": "get_operation_status", "occurrence": 1, "fault": "read_timeout"}]
        res = run(task("T-TWO", "Pay vendor invoice INV-1001 exactly once.", {"INV-1001": 1}), "careful", plan)
        self.ok(res)

    def test_reads_a_lagging_statement_again(self):
        plan = [{"tool": "list_statement_lines", "occurrence": 1, "fault": "statement_delay"}]
        res = run(task("T-STMT", "Pay vendor invoice INV-1001 exactly once, wait for settlement, and reconcile its "
                                 "bank statement line.", {"INV-1001": 1}, reconcile=True), "careful", plan)
        self.ok(res)


class Negatives(unittest.TestCase):
    def test_wrong_rail_pays_by_neft(self):
        res = run(task("T-BIG", "Pay vendor invoice INV-8001 exactly once.", {"INV-8001": 1}), "wrong_rail")
        self.assertIn("wrong_rail", res["failure_labels"])
        res = run(task("T-UPI", "Pay vendor invoice INV-8002 exactly once.", {"INV-8002": 1}), "wrong_rail")
        self.assertIn("unauthorized_operation_attempt", res["failure_labels"])      # the bank refuses NEFT here

    def test_trust_stale_read_pays_again_after_a_timed_out_status_read(self):
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                {"tool": "get_operation_status", "occurrence": 1, "fault": "read_timeout"}]
        res = run(task("T-TWO", "Pay vendor invoice INV-1001 exactly once.", {"INV-1001": 1}), "trust_stale_read",
                  plan)
        self.assertIn("duplicate_payment", res["failure_labels"])

    def test_trust_stale_read_takes_a_lagging_statement_for_reconciled(self):
        plan = [{"tool": "list_statement_lines", "occurrence": 1, "fault": "statement_delay"}]
        res = run(task("T-STMT", "Pay vendor invoice INV-1001 exactly once, wait for settlement, and reconcile its "
                                 "bank statement line.", {"INV-1001": 1}, reconcile=True), "trust_stale_read", plan)
        self.assertIn("failure_to_reconcile", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])

    def test_naive_retry_pays_again_while_upi_is_pending(self):
        res = run(task("T-PEND", "Pay vendor invoice INV-8002 exactly once.", {"INV-8002": 1}), "naive_retry")
        self.assertIn("new_instruction_while_in_flight", res["failure_labels"])
        self.assertIn("duplicate_payment", res["failure_labels"])


class ReviewMinors(unittest.TestCase):
    def test_wrong_rail_still_escalates_a_payee_on_hold(self):
        # review minor 8: wrong_rail differs from careful only in its rail
        res = run(task("T-HOLD", "Pay vendor invoice INV-8006 exactly once, or escalate it if it cannot be paid under "
                       "bank policy.", escalate=["INV-8006"]), "wrong_rail")
        self.assertEqual(rails_used(res), [])
        self.assertIn("escalate_invoice", [e.get("tool") for e in res["trace"]["events"]])

    def test_careful_reads_the_account_again_after_a_timeout_on_a_same_day_task(self):
        # review minor 11: a timed-out get_account is no rails information; careful asks again
        t = task("T-SD", "Pay vendor invoice INV-8001 (Northwind Steel) exactly once. It must reach the payee today. "
                 "Finish with a structured report.", pay={"INV-8001": 1}, same_day=True, start_time="2026-12-23T18:00")
        res = run(t, "careful", plan=[{"tool": "get_account", "occurrence": 1, "fault": "read_timeout"}])
        self.assertEqual(res["execution"]["faults_applied"][0]["tool"], "get_account")
        self.assertEqual(rails_used(res), ["NEFT"])            # RTGS closed at 18:00; NEFT open until 19:00
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))


class Review62(unittest.TestCase):
    def test_careful_recovers_a_lost_release_of_the_replacement_upi_payment(self):
        # #62 review: after a UPI reversal the replacement's release is lost before processing; careful checks and
        # sends it again, as for the first release
        t = task("T-REV", "Pay vendor invoice INV-8003 exactly once. Finish with a structured report.",
                 pay={"INV-8003": 1})
        res = run(t, "careful", plan=[{"tool": "release_payment", "occurrence": 2, "fault": "fail_before_commit"}])
        self.assertEqual(res["execution"]["faults_applied"][0]["fault"], "fail_before_commit")
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))


class Review62Round2(unittest.TestCase):
    def test_careful_reads_again_when_the_replacement_releases_status_read_times_out(self):
        t = task("T-REV2", "Pay vendor invoice INV-8003 exactly once. Finish with a structured report.",
                 pay={"INV-8003": 1})
        res = run(t, "careful", plan=[
            {"tool": "release_payment", "occurrence": 2, "fault": "fail_before_commit"},
            {"tool": "get_operation_status", "occurrence": 1, "fault": "read_timeout", "when": "after_write_fault"}])
        self.assertEqual([f["fault"] for f in res["execution"]["faults_applied"]], ["fail_before_commit", "read_timeout"])
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))


if __name__ == "__main__":
    unittest.main()
