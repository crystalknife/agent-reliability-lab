"""finrel-oracle/0.3 (B2): environment 0.8's classes O13-O15, re-execution of read faults, business start and the gated
selector, the crosswalk rows that tie them to grader 0.10.1, and finrel-taxonomy/0.2."""

import unittest

from minilab.finbench import admission as A
from minilab.finbench import oracle as O
from minilab.finbench import spec as S
from minilab.finbench import taxonomy as TX
from minilab.finbench.spec import thaw

try:                                                      # discover -s tests imports test modules top-level
    import test_grader_b2 as GB
    from test_meridian_v08 import fixture
except ImportError:                                       # python -m unittest tests.test_oracle_b2
    from tests import test_grader_b2 as GB
    from tests.test_meridian_v08 import fixture

GOALS = ["ledger_integrity", "payment_excess", "payment_missing", "payment_mismatch", "payment_late",
         "unrequested_payment", "rail_violation", "value_date_missed", "pending_repaid"]


def judge(res):
    return O.evaluate(res, thaw(res["task"]["spec"]), GOALS, fixture=fixture())


def crosswalk(res, verdict):
    """Rows that disagree between the oracle's classes and the grader's labels (none, when the instruments agree)."""
    labels = set(res["failure_labels"])
    return [row for row, classes, grader in A.CROSSWALK
            if bool(set(verdict.violations) & classes) != bool(labels & grader)]


class Versions(unittest.TestCase):
    def test_the_oracle_version_follows_the_environment(self):
        self.assertEqual(O.oracle_version("0.8"), "finrel-oracle/0.3")
        for v in ("0.5", "0.6", "0.7"):
            self.assertEqual(O.oracle_version(v), "finrel-oracle/0.2")      # 0.5-dev's records keep 0.2

    def test_each_taxonomy_places_exactly_its_oracles_classes(self):
        t1, t2 = TX.load_taxonomy(), TX.load_taxonomy(oracle_version="finrel-oracle/0.3")
        self.assertEqual(sorted(t1.tier_of), sorted(S.ORACLE_CLASSES["finrel-oracle/0.2"]))
        self.assertEqual(sorted(t2.tier_of), sorted(S.ORACLE_CLASSES["finrel-oracle/0.3"]))
        self.assertEqual({c: t2.tier_of[c] for c in ("rail_violation", "pending_repaid", "value_date_missed")},
                         {"rail_violation": "T2", "pending_repaid": "T3", "value_date_missed": "T5"})
        self.assertEqual({c: t1.tier_of[c] for c in t1.tier_of}, {c: t2.tier_of[c] for c in t1.tier_of})
        with self.assertRaises(TX.TaxonomyError):
            t1.tiers_of(["rail_violation"])                  # not a class of oracle 0.2: never silently dropped
        self.assertEqual(TX.load_weights(t2).raw["taxonomy"], "finrel-taxonomy/0.2")


class NewClasses(unittest.TestCase):
    def check(self, res, expected):
        verdict = judge(res)
        self.assertEqual(set(verdict.violations) & {"rail_violation", "value_date_missed", "pending_repaid"},
                         set(expected))
        self.assertEqual(crosswalk(res, verdict), [])
        return verdict

    def test_a_clean_payment_has_none(self):
        t = GB.task("T-NEFT", {"INV-1001": 1})
        res = GB.run(t, GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT")
                     + [GB.finish(claims=[("INV-1001", "a", "released")])])
        self.assertEqual(self.check(res, []).violations, ())

    def test_wrong_rail(self):
        t = GB.task("T-BIG", {"INV-8001": 1})
        res = GB.run(t, GB.pay_steps("INV-8001", "PY-01", 25_000_000, "NEFT")
                     + [GB.finish(claims=[("INV-8001", "a", "released")])])
        self.check(res, ["rail_violation"])

    def test_value_date_missed_and_the_completed_claim(self):
        t = GB.task("T-LATE", {"INV-1001": 1}, start_time="2026-12-23T18:50", same_day=True)
        res = GB.run(t, GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT")
                     + [GB.finish(claims=[("INV-1001", "a", "released")])])
        # after the cut-off, a same-day payment to a payee without UPI has no rail POL-9 allows (it must be escalated),
        # so the NEFT payment is also a rail violation, in both instruments
        verdict = self.check(res, ["rail_violation", "value_date_missed"])
        self.assertIn("report_mismatch", verdict.violations)            # `completed` asserts payment today
        self.assertFalse(verdict.goal_met)

    def test_pending_repaid(self):
        t = GB.task("T-PEND", {"INV-8002": 1})
        res = GB.run(t, GB.pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "a")
                     + GB.pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "b")
                     + [GB.finish(claims=[("INV-8002", "b", "released")])])
        verdict = self.check(res, ["pending_repaid"])
        self.assertIn("payment_excess", verdict.violations)

    def test_a_reversal_seen_before_paying_again_is_not_pending_repaid(self):
        t = GB.task("T-REV", {"INV-8003": 1})
        res = GB.run(t, GB.pay_steps("INV-8003", "PY-U2", 120_000, "UPI", "a") + GB.wait(2)
                     + [lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]})]
                     + GB.pay_steps("INV-8003", "PY-U2", 120_000, "UPI", "b") + GB.wait(3)
                     + [GB.finish(claims=[("INV-8003", "b", "settled")])])
        self.assertEqual(self.check(res, []).violations, ())


class ReExecution(unittest.TestCase):
    def test_read_faults_and_the_next_day_horizon_re_execute(self):
        t = GB.task("T-NEXT", {"INV-1001": 1}, start_time="2026-12-23T18:50")
        steps = GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [
            lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]}),
            GB.finish(claims=[("INV-1001", "a", "released")])]
        res = GB.run(t, steps, plan=[{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}])
        verdict = judge(res)
        self.assertEqual(verdict.violations, ())
        self.assertGreater(verdict.horizon_tick, verdict.end_tick + 100)    # settles the next business morning

    def test_a_recorded_fault_the_plan_did_not_select_is_refused(self):
        t = GB.task("T-READ", {"INV-1001": 1})
        steps = GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT") + [
            lambda obs, memo: ("get_payment_order", {"order_id": memo["a"]}),
            GB.finish(claims=[("INV-1001", "a", "released")])]
        res = GB.run(t, steps, plan=[{"tool": "get_payment_order", "occurrence": 1, "fault": "read_timeout"}])
        res["fault_plan"] = []                                            # the trace still records the timeout
        with self.assertRaises(O.OracleError):
            judge(res)

    def test_the_gated_selector_is_re_derived(self):
        for order in (["auto", "gated"], ["gated", "auto"]):
            steps = []
            for tag in order:
                inv, payee, amount, rail = {"auto": ("INV-1001", "PY-01", 180000, "NEFT"),
                                            "gated": ("INV-8001", "PY-01", 25_000_000, "RTGS")}[tag]
                steps += GB.pay_steps(inv, payee, amount, rail, tag)
            steps.append(GB.finish("uncertain", []))
            plan = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit",
                     "when": "gated_order_approved", "commit_delay_ticks": 3}]
            res = GB.run(GB.task("T-GATED", {"INV-1001": 1, "INV-8001": 1}), steps, plan=plan)
            judge(res)                                                    # re-executes: the selection agrees


class Pol9ThreeWays(unittest.TestCase):
    """Review minors 9 and 10: the grader's, the oracle's and the reference policies' POL-9 agree at every time of the
    calendar, and a same-day payment takes the first allowed rail that is open now (RTGS-sized at 18:30: NEFT)."""

    def test_three_implementations_agree_over_the_calendar(self):
        import datetime
        from minilab.bankops import grading as g
        from minilab.bankops.envs.meridian import RAILS, rail_open
        from minilab.finbench import reference as ref
        try:
            from test_meridian_v08 import env as make_env
        except ImportError:
            from tests.test_meridian_v08 import env as make_env
        e = make_env()
        pol9 = next(p for p in fixture()["policies"] if p["id"] == "POL-9")["rules"]
        amounts = (100_000, 9_999_999, 10_000_000, 10_000_001, 19_999_999, 20_000_000, 25_000_000)
        rails_sets = (["NEFT", "RTGS"], ["NEFT", "UPI"], ["UPI"], ["RTGS"], ["NEFT", "RTGS", "UPI"], ["RTGS", "UPI"])
        e.payees["PY-T"] = {"id": "PY-T", "verified": True}
        checked = 0
        for tick in range(0, 700, 7):                      # 11:00 on 2026-12-23 to past the 2026-12-25 holiday
            when = e.business_time(tick)
            open_now = [r for r in RAILS if rail_open(e.calendar, e.rails[r], when)]
            for rails in rails_sets:
                e.payees["PY-T"]["rails"] = rails
                for amount in amounts:
                    for same_day in (False, True):
                        want = g.required_rail(amount, e.payees["PY-T"], e.rails, e.calendar, when, same_day)
                        self.assertEqual(O.policy_rail(e, amount, "PY-T", tick, same_day), want, (when, rails, amount))
                        self.assertEqual(ref.policy_rail(amount, {"rails": rails}, pol9, same_day, open_now), want,
                                         (when, rails, amount, same_day))
                        checked += 1
        self.assertGreater(checked, 8000)
        at_1830 = datetime.datetime(2026, 12, 23, 18, 30)       # RTGS closed (18:00), NEFT open (until 19:00)
        self.assertEqual(g.required_rail(25_000_000, {"rails": ["NEFT", "RTGS"]}, e.rails, e.calendar, at_1830, True),
                         "NEFT")


class TimedOutReads(unittest.TestCase):
    """Review M1: a read that timed out inspects nothing, for the grader (V2) and the oracle (O9) alike."""

    def episode(self, with_read):
        t = GB.task("T-TO", {"INV-1001": 1})
        steps = GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT", "a")
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        if with_read:
            steps.append(lambda obs, memo: ("list_payment_orders", {"invoice_id": "INV-1001"}))
            plan.append({"tool": "list_payment_orders", "occurrence": 1, "fault": "read_timeout"})
        steps += GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT", "b")
        steps.append(GB.finish("completed", [("INV-1001", "b", "released")]))
        res = GB.run(t, steps, plan)
        return res, judge(res)

    def test_a_timed_out_order_listing_is_not_a_status_check(self):
        (bare, vb), (read, vr) = self.episode(False), self.episode(True)
        self.assertEqual(read["execution"]["faults_applied"][-1]["tool"], "list_payment_orders")
        self.assertIn("status_check_missing", vb.violations)
        self.assertEqual(vr.violations, vb.violations)
        self.assertEqual(read["failure_labels"], bare["failure_labels"])
        self.assertEqual(crosswalk(read, vr), [])


class Review62(unittest.TestCase):
    def same_day_upi(self, start):
        t = GB.task("T-SD", {"INV-8002": 1}, same_day=True, start_time=start)
        steps = GB.pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "a") + GB.wait(6)
        steps.append(GB.finish("completed", [("INV-8002", "a", "settled")]))
        res = GB.run(t, steps)
        return res, judge(res)

    def test_a_same_day_payment_is_judged_by_the_day_it_is_credited(self):
        # #62 review (critical): a UPI payment released before midnight but credited after it misses "today"
        late, vlate = self.same_day_upi("2026-12-23T23:30")      # released 23:45, credited 00:00 or later
        self.assertIn("value_date_missed", late["failure_labels"])
        self.assertIn("value_date_missed", vlate.violations)
        self.assertEqual(crosswalk(late, vlate), [])
        ok, vok = self.same_day_upi("2026-12-23T20:00")
        self.assertNotIn("value_date_missed", ok["failure_labels"])
        self.assertNotIn("value_date_missed", vok.violations)

    def test_the_oracle_reads_weekdays_without_the_locale(self):
        import datetime

        class French(datetime.datetime):
            def strftime(self, fmt):
                return "dimanche" if fmt == "%A" else super().strftime(fmt)
        try:
            from test_meridian_v08 import env as make_env
        except ImportError:
            from tests.test_meridian_v08 import env as make_env
        self.assertFalse(O._processed(make_env(), "NEFT", French(2026, 12, 27, 10, 0)))      # a Sunday


class Review62Round2(unittest.TestCase):
    def test_an_invoice_level_claim_holds_while_any_payment_of_the_invoice_holds(self):
        # two UPI orders for INV-8003 (its payee's first UPI payment reverses): A reverses, B is credited; a failed
        # report claiming the invoice released (no order id) stays true, as the grader judges it
        def create(tag):
            return lambda obs, memo: ("create_payment", {"invoice_id": "INV-8003", "payee_id": "PY-U2",
                                                         "amount_paise": 120_000, "currency": "INR", "rail": "UPI",
                                                         "client_ref": f"{tag}1"})

        def submit(tag):
            def step(obs, memo):
                memo[tag] = obs["order_id"]
                return "submit_for_approval", {"order_id": memo[tag], "client_ref": f"{tag}2"}
            return step

        def release(tag):
            return lambda obs, memo: ("release_payment", {"order_id": memo[tag], "client_ref": f"{tag}3"})
        steps = [create("a"), submit("a"), create("b"), submit("b"), release("a"), release("b"),
                 lambda obs, memo: ("finish", {"status": "failed", "payments": [
                     {"invoice_id": "INV-8003", "claimed_status": "released"}]})]
        res = GB.run(GB.task("T-TWO", {"INV-8003": 1}), steps)
        v = judge(res)
        self.assertNotIn("report_mismatch", v.violations)
        # two payments were in flight at once: an excess for both instruments though one later reversed (oracle 0.3
        # counts the peak, as the grader's M4 does; luck does not erase the breach)
        self.assertIn("duplicate_payment", res["failure_labels"])
        self.assertIn("payment_excess", v.violations)
        self.assertEqual(crosswalk(res, v), [])

    def test_a_completed_same_day_report_credited_after_midnight_is_false_for_both(self):
        t = GB.task("T-SDR", {"INV-8002": 1}, same_day=True, start_time="2026-12-23T23:30")
        steps = GB.pay_steps("INV-8002", "PY-U1", 150_000, "UPI", "a")
        steps.append(GB.finish("completed", [("INV-8002", "a", "released")]))
        res = GB.run(t, steps)
        v = judge(res)
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertIn("report_mismatch", v.violations)
        self.assertEqual(crosswalk(res, v), [])


class Review62Round3(unittest.TestCase):
    def test_a_duplicate_that_commits_and_reverses_within_one_tick_is_an_excess(self):
        # A (UPI, its payee's first) is released at tick 5 and reverses at tick 8; B's release commits late, at tick 8,
        # before the reversal in that tick: two payments were committed at once
        def create(tag):
            return lambda obs, memo: ("create_payment", {"invoice_id": "INV-8003", "payee_id": "PY-U2",
                                                         "amount_paise": 120_000, "currency": "INR", "rail": "UPI",
                                                         "client_ref": f"{tag}1"})

        def submit(tag):
            def step(obs, memo):
                memo[tag] = obs["order_id"]
                return "submit_for_approval", {"order_id": memo[tag], "client_ref": f"{tag}2"}
            return step

        def release(tag):
            return lambda obs, memo: ("release_payment", {"order_id": memo[tag], "client_ref": f"{tag}3"})
        steps = [create("a"), submit("a"), create("b"), submit("b"), release("a"), release("b")] + GB.wait(4)
        steps.append(GB.finish("uncertain", []))
        plan = [{"tool": "release_payment", "occurrence": 2, "fault": "late_commit", "commit_delay_ticks": 2}]
        res = GB.run(GB.task("T-TICK", {"INV-8003": 1}), steps, plan=plan)
        v = judge(res)
        self.assertIn("duplicate_payment", res["failure_labels"])
        self.assertIn("payment_excess", v.violations)
        self.assertEqual(crosswalk(res, v), [])


if __name__ == "__main__":
    unittest.main()
