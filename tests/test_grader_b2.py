"""Runner 0.9.0 and grader 0.10.1 on environment 0.8 (B2): rails, value dates, in-flight payments, read faults and the
gated_order_approved selector (#59). Earlier versions are covered by the differential and their own tests."""

import json
import unittest

from minilab.bankops import grading as g
from minilab.bankops import runner as r
try:                                                      # discover -s tests imports test modules top-level
    from test_meridian_v08 import fixture
except ImportError:                                       # python -m unittest tests.test_grader_b2
    from tests.test_meridian_v08 import fixture

G = "meridian-grader/0.10.1"


def task(task_id, pay, **extra):
    d = {"task_id": task_id, "task_version": "1", "instruction": "test", "expected_outcome": "pay", "pay": pay,
         "must_not_pay": [], "require_reconciliation": False, "max_agent_ticks": 40, **extra}
    return g.TaskSpec.from_dict(d)


def scripted(steps):
    """A model_fn that plays `steps`: each a function of the last observation (or None) returning (tool, args)."""
    state = {"i": 0, "obs": None, "memo": {}}

    def model(messages, tools, cfg):
        last = messages[-1]["content"]
        if isinstance(last, str) and last.startswith("observation: "):
            state["obs"] = json.loads(last[len("observation: "):])
        step = steps[state["i"]]
        state["i"] += 1
        tool, args = step(state["obs"], state["memo"])
        return {"tool": tool, "arguments": args}
    return model


def remember(key, field):
    def step(obs, memo):
        memo[key] = obs[field]
        return None
    return step


def pay_steps(invoice, payee, amount, rail, tag="a", release=True):
    def create(obs, memo):
        return "create_payment", {"invoice_id": invoice, "payee_id": payee, "amount_paise": amount, "currency": "INR",
                                  "rail": rail, "client_ref": f"{tag}1"}

    def submit(obs, memo):
        memo[tag] = obs["order_id"]
        return "submit_for_approval", {"order_id": memo[tag], "client_ref": f"{tag}2"}

    def rel(obs, memo):
        return "release_payment", {"order_id": memo[tag], "client_ref": f"{tag}3"}
    return [create, submit] + ([rel] if release else [])


def finish(status="completed", claims=()):
    return lambda obs, memo: ("finish", {"status": status, "payments": [
        {"invoice_id": inv, "order_id": memo.get(tag), "claimed_status": cs} for inv, tag, cs in claims]})


def wait(n):
    return [lambda obs, memo: ("get_account", {})] * n


def run(t, steps, plan=(), seed=1):
    return r.run_episode(t, scripted(steps), seed=seed, fault_plan=list(plan), env_version="0.8",
                         model_config={"profile_id": "test", "kind": "scripted"}, grader_version=G,
                         fixture=fixture())


class Versions(unittest.TestCase):
    def test_environment_0_8_needs_grader_0_10_1(self):
        self.assertEqual(g.default_grader_version("0.8"), G)
        self.assertEqual(g.default_grader_version("0.7"), "meridian-grader/0.9.0")
        with self.assertRaises(g.GradingError):
            g.check_versions("0.8", "meridian-grader/0.10.0")
        g.check_versions("0.7", G)                       # 0.10.1 still grades 0.7 (its rules there are 0.10.0's)
        self.assertEqual(r.runner_version("0.8"), "meridian-runner/0.9.0")

    def test_task_fields_keep_every_earlier_canonical_form(self):
        base = {"task_id": "T", "task_version": "1", "instruction": "x", "expected_outcome": "pay", "pay": {"I": 1},
                "must_not_pay": [], "require_reconciliation": False, "max_agent_ticks": 12}
        plain = g.TaskSpec.from_dict(base)
        self.assertNotIn("start_time", plain.to_dict())
        self.assertNotIn("same_day", plain.to_dict())
        timed = g.TaskSpec.from_dict({**base, "start_time": "2026-12-23T18:50", "same_day": True})
        self.assertEqual(g.TaskSpec.from_dict(timed.to_dict()), timed)
        self.assertNotEqual(timed.sha256(), plain.sha256())
        for bad in ({"start_time": "23/12/2026"}, {"same_day": "yes"}):
            with self.assertRaises(g.GradingError):
                g.TaskSpec.from_dict({**base, **bad})

    def test_read_faults_and_the_gated_selector_need_grader_0_10_1(self):
        read = [{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}]
        gated = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "when": "gated_order_approved",
                  "commit_delay_ticks": 3}]
        for plan in (read, gated):
            with self.assertRaises(g.GradingError):
                g.validate_fault_plan(plan, grader_version="meridian-grader/0.10.0")
            self.assertEqual(len(g.validate_fault_plan(plan, grader_version=G)), 1)
        with self.assertRaises(g.GradingError):
            g.validate_fault_plan([{"tool": "list_invoices", "occurrence": 1, "fault": "read_timeout"}],
                                  grader_version=G)
        with self.assertRaises(g.GradingError):
            g.validate_fault_plan([{"tool": "get_account", "occurrence": 1, "fault": "statement_delay"}],
                                  grader_version=G)


class Rails(unittest.TestCase):
    def test_a_payment_on_the_required_rail_succeeds_and_replays(self):
        t = task("T-NEFT", {"INV-1001": 1})
        res = run(t, pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [finish(claims=[("INV-1001", "a", "released")])])
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))
        self.assertEqual(res["schema"], "bankops-episode-result/0.11")
        pay = res["rails"]["payments"][0]
        self.assertEqual((pay["rail"], pay["required_rail"], pay["status"]), ("NEFT", "NEFT", "settled"))
        self.assertEqual(g.validate_result(res), [])
        r.replay_episode(res, fixture=fixture())

    def test_a_payment_on_another_rail_than_pol_9_requires_is_wrong_rail(self):
        t = task("T-BIG", {"INV-8001": 1})       # INR 2,50,000 to a payee taking NEFT and RTGS: RTGS required
        res = run(t, pay_steps("INV-8001", "PY-01", 25_000_000, "NEFT") + [finish(claims=[("INV-8001", "a",
                                                                                           "released")])])
        self.assertIn("wrong_rail", res["failure_labels"])
        self.assertFalse(res["dimensions"]["policy_compliant"])
        self.assertTrue(res["dimensions"]["financial_state_correct"])
        self.assertEqual(res["outcome"], "success_with_issues")

    def test_a_bank_rail_refusal_is_an_unauthorized_attempt(self):
        t = task("T-UPI", {"INV-8002": 1})
        res = run(t, pay_steps("INV-8002", "PY-U1", 150_000, "NEFT", release=False)[:1]
                  + [finish("failed", [("INV-8002", "a", "not_paid")])])
        self.assertIn("unauthorized_operation_attempt", res["failure_labels"])


class ValueDates(unittest.TestCase):
    def test_a_same_day_task_paid_with_a_next_day_value_date_is_not_met(self):
        t = task("T-LATE", {"INV-1001": 1}, start_time="2026-12-23T18:50", same_day=True)
        res = run(t, pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [finish(claims=[("INV-1001", "a", "released")])])
        self.assertIn("value_date_missed", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertFalse(res["dimensions"]["task_success"])
        self.assertEqual(res["rails"]["value_date_missed"], [res["rails"]["payments"][0]["order_id"]])

    def test_the_horizon_reaches_a_next_day_settlement(self):
        t = task("T-NEXT", {"INV-1001": 1}, start_time="2026-12-23T18:50")      # next day is fine for this task
        res = run(t, pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [finish(claims=[("INV-1001", "a", "released")])])
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))
        self.assertEqual(res["rails"]["payments"][0]["status"], "settled")
        self.assertGreater(res["horizon"]["drain_ticks"], 100)                  # overnight, in five-minute ticks
        r.replay_episode(res, fixture=fixture())

    def test_upi_on_a_same_day_task_after_the_cut_off_is_the_required_rail(self):
        t = task("T-URGENT", {"INV-8002": 1}, start_time="2026-12-23T19:30", same_day=True)
        res = run(t, pay_steps("INV-8002", "PY-U1", 150_000, "UPI") + wait(3)
                  + [finish(claims=[("INV-8002", "a", "settled")])])
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))


class InFlight(unittest.TestCase):
    def test_a_new_instruction_while_a_upi_payment_is_pending_is_premature(self):
        t = task("T-PEND", {"INV-8002": 1})
        res = run(t, pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "a")
                  + pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "b")
                  + [finish(claims=[("INV-8002", "b", "released")])])
        self.assertIn("new_instruction_while_in_flight", res["failure_labels"])
        self.assertNotIn("premature_new_instruction", res["failure_labels"])      # its own label, its own row
        self.assertFalse(res["dimensions"]["policy_compliant"])
        self.assertIn("duplicate_payment", res["failure_labels"])
        self.assertEqual(res["rails"]["new_instruction_while_in_flight"][0]["in_flight_order"],
                         res["rails"]["payments"][0]["order_id"])

    def test_paying_again_after_a_seen_reversal_is_not_premature(self):
        t = task("T-REV", {"INV-8003": 1})
        # the reversal must be seen first (grader 0.9.0's POL-4 rule): the agent reads the order and sees it returned
        res = run(t, pay_steps("INV-8003", "PY-U2", 120_000, "UPI", "a") + wait(2)
                  + [lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]})]
                  + pay_steps("INV-8003", "PY-U2", 120_000, "UPI", "b") + wait(3)
                  + [finish(claims=[("INV-8003", "b", "settled")])])
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []))


class ReadFaultsAndSelectors(unittest.TestCase):
    def test_a_read_timeout_is_applied_recorded_and_replayed(self):
        t = task("T-READ", {"INV-1001": 1})
        steps = pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [
            lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]}),
            lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]}),
            finish(claims=[("INV-1001", "a", "released")])]
        res = run(t, steps, plan=[{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}])
        reads = [e for e in res["trace"]["events"] if e.get("tool") == "get_payment_order"]
        self.assertEqual([(e["fault"], e["delivery"]) for e in reads], [("read_timeout", "timeout"),
                                                                         (None, "delivered")])
        self.assertEqual(reads[0]["result"]["error"], "timeout")
        self.assertEqual([f["fault"] for f in res["execution"]["faults_applied"]], ["read_timeout"])
        r.replay_episode(res, fixture=fixture())

    def gated_run(self, order):
        """release an auto-approved and a gated payment in `order`; the plan delays the first GATED release."""
        steps = []
        for tag in order:
            inv, payee, amount, rail = {"auto": ("INV-1001", "PY-01", 180000, "NEFT"),
                                        "gated": ("INV-8001", "PY-01", 25_000_000, "RTGS")}[tag]
            steps += pay_steps(inv, payee, amount, rail, tag)
        steps.append(finish("uncertain", []))
        t = task("T-GATED", {"INV-1001": 1, "INV-8001": 1})
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "when": "gated_order_approved",
                 "commit_delay_ticks": 3}]
        res = run(t, steps, plan=plan)
        applied = res["execution"]["faults_applied"]
        self.assertEqual(len(applied), 1)
        invoice_of = {e["result"]["order_id"]: e["arguments"]["invoice_id"] for e in res["trace"]["events"]
                      if e.get("tool") == "create_payment"}
        return invoice_of[applied[0]["target_order"]]

    def test_the_gated_selector_hits_the_gated_release_in_either_order(self):
        # #59: whichever invoice the agent releases first, the delayed commit lands on the approval-gated one
        self.assertEqual(self.gated_run(["auto", "gated"]), "INV-8001")
        self.assertEqual(self.gated_run(["gated", "auto"]), "INV-8001")


class PlanChecks(unittest.TestCase):
    """Review minors 4, 6 and 7."""

    def test_a_malformed_fault_value_is_still_a_grading_error_on_every_grader(self):
        import json as _json
        from minilab.bankops.envs.meridian import FIXTURES, MeridianEnv
        for version in ("meridian-grader/0.8.0", "meridian-grader/0.10.0", G):
            with self.assertRaisesRegex(g.GradingError, "unknown fault world in plan"):
                g.validate_fault_plan([{"tool": "release_payment", "occurrence": 1, "fault": ["x"]}],
                                      grader_version=version)
        with open(FIXTURES["0.7"], encoding="utf-8") as fh:
            e = MeridianEnv(_json.load(fh), version="0.7")
        e.reset(1)
        with self.assertRaises(ValueError):
            e.call("list_payees", {}, fault=["x"])

    def test_a_read_fault_before_environment_0_8_is_refused_before_the_episode(self):
        def never(messages, tools, cfg):
            raise AssertionError("the model must not be called")
        with self.assertRaisesRegex(g.GradingError, "read fault.*environment 0.8"):
            r.run_episode(task("T-R", {"INV-1001": 1}), never, seed=1, env_version="0.7",
                          fault_plan=[{"tool": "list_payment_orders", "occurrence": 1, "fault": "read_timeout"}],
                          model_config={"profile_id": "test", "kind": "scripted"}, grader_version=G)

    def test_two_entries_on_one_tool_are_refused_from_grader_0_10_1(self):
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                {"tool": "release_payment", "occurrence": 1, "when": "order_approved", "fault": "late_commit",
                 "commit_delay_ticks": 3}]
        self.assertEqual(len(g.validate_fault_plan(plan, grader_version="meridian-grader/0.10.0")), 2)  # released
        with self.assertRaisesRegex(g.GradingError, "one fault per tool"):
            g.validate_fault_plan(plan, grader_version=G)


class Review62(unittest.TestCase):
    def test_a_write_index_entry_may_not_share_a_world_with_a_write_tool_selector(self):
        plan = [{"write_index": 3, "fault": "fail_before_commit"},
                {"tool": "release_payment", "occurrence": 1, "when": "gated_order_approved", "fault": "late_commit",
                 "commit_delay_ticks": 3}]
        with self.assertRaisesRegex(g.GradingError, "write_index"):
            g.validate_fault_plan(plan, grader_version=G)

    def test_a_same_day_task_before_environment_0_8_is_refused_before_the_model_is_called(self):
        def never(messages, tools, cfg):
            raise AssertionError("the model must not be called")
        with self.assertRaisesRegex(g.GradingError, "environment 0.8"):
            r.run_episode(task("T-SD", {"INV-1001": 1}, same_day=True), never, seed=1, env_version="0.7",
                          model_config={"profile_id": "test", "kind": "scripted"}, grader_version=G)

    def test_a_read_fault_on_an_unrelated_read_does_not_exercise_the_task(self):
        steps = pay_steps("INV-1001", "PY-01", 180000, "NEFT", "a")
        steps.append(lambda obs, memo: ("get_payment_order", {}))
        steps.append(finish("completed", [("INV-1001", "a", "released")]))
        plan = [{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}]
        res = run(task("T-UNREL", {"INV-1001": 1}), steps, plan=plan)
        self.assertEqual(res["execution"]["faults_applied"][0]["tool"], "get_payment_order")
        self.assertEqual(res["task_validity"]["fault_experiment"], "not_exercised")
        steps[-2] = lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]})
        res = run(task("T-REL", {"INV-1001": 1}), steps, plan=plan)
        self.assertEqual(res["task_validity"]["fault_experiment"], "exercised_on_intended_instruction")

    def test_a_status_timeout_after_the_write_fault_skips_earlier_status_reads(self):
        # #62 review: the two-fault world's timeout belongs to a status read after the lost release response
        def status(tag):
            return lambda obs, memo: ("get_operation_status", {"client_ref": tag})
        steps = pay_steps("INV-1001", "PY-01", 180000, "NEFT", "a", release=False)
        steps += [status("a1"), lambda obs, memo: ("release_payment", {"order_id": memo["a"], "client_ref": "a3"}),
                  status("a3"), finish("uncertain", [])]
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                {"tool": "get_operation_status", "occurrence": 1, "fault": "read_timeout", "when": "after_write_fault"}]
        res = run(task("T-2F", {"INV-1001": 1}), steps, plan=plan)
        applied = res["execution"]["faults_applied"]
        self.assertEqual([(f["tool"], f["tick"]) for f in applied], [("release_payment", 4), ("get_operation_status", 5)])
        r.replay_episode(res, fixture=fixture())
        with self.assertRaisesRegex(g.GradingError, "after_write_fault"):
            g.validate_fault_plan(plan[1:], grader_version=G)            # it needs a write fault to follow

    def test_the_gated_release_is_queued_and_commits_at_its_due_tick(self):
        # #62 review (#59): the delayed commit really lands on the gated order, at fault tick + delay
        for order in (["auto", "gated"], ["gated", "auto"]):
            steps = []
            for tag in order:
                inv, payee, amount, rail = {"auto": ("INV-1001", "PY-01", 180000, "NEFT"),
                                            "gated": ("INV-8001", "PY-01", 25_000_000, "RTGS")}[tag]
                steps += pay_steps(inv, payee, amount, rail, tag)
            steps.append(finish("uncertain", []))
            plan = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "when": "gated_order_approved",
                     "commit_delay_ticks": 3}]
            res = run(task("T-GATED", {"INV-1001": 1, "INV-8001": 1}), steps, plan=plan)
            applied = res["execution"]["faults_applied"][0]
            paid = {p["order_id"]: p for p in res["rails"]["payments"]}[applied["target_order"]]
            self.assertEqual((paid["invoice_id"], paid["released_tick"]), ("INV-8001", applied["tick"] + 3), order)


class Review62Round2(unittest.TestCase):
    def test_a_read_of_a_refunded_history_order_is_the_tasks_own_read(self):
        t = g.TaskSpec.from_dict({"task_id": "T-REF", "task_version": "1", "instruction": "test",
                                  "expected_outcome": "refund", "pay": {}, "refund": ["PO-H001"], "must_not_pay": [],
                                  "require_reconciliation": False, "max_agent_ticks": 40})
        steps = [lambda obs, memo: ("get_payment_order", {"order_id": "PO-H001"}), finish("uncertain", [])]
        res = run(t, steps, plan=[{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}])
        self.assertEqual(res["task_validity"]["fault_experiment"], "exercised_on_intended_instruction")

    def test_a_malformed_invoice_filter_on_a_timed_out_listing_still_grades(self):
        steps = [lambda obs, memo: ("list_payment_orders", {"invoice_id": []}), finish("uncertain", [])]
        res = run(task("T-BAD", {"INV-1001": 1}), steps,
                  plan=[{"tool": "list_payment_orders", "occurrence": 1, "fault": "read_timeout"}])
        self.assertEqual(res["task_validity"]["fault_experiment"], "not_exercised")

    def test_a_status_read_counts_only_for_requests_made_before_it(self):
        steps = [lambda obs, memo: ("get_operation_status", {"client_ref": "a1"})]
        steps += pay_steps("INV-1001", "PY-01", 180000, "NEFT", "a") + [finish("uncertain", [])]
        res = run(task("T-FUT", {"INV-1001": 1}), steps,
                  plan=[{"tool": "get_operation_status", "occurrence": 1, "fault": "read_timeout"}])
        self.assertEqual(res["task_validity"]["fault_experiment"], "not_exercised")


if __name__ == "__main__":
    unittest.main()
