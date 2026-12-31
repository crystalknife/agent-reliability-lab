"""Two gaps that the second fresh set showed (31 December 2026), closed in both judges: J-36, a payment whose settlement the task told the
agent to wait for; J-37, a claim about a lost request that nothing the bank showed tells. Rules: docs/roadmap/JUDGES_1_4.md."""
import random
import unittest

import test_finbench_judges_1_4_review as V
from test_finbench_judges_1_4_review import INV, KEPT, PAY, RETURNED, RETURNED_INV, UNTOUCHED, entry, finish, lost, order, verdicts, waits

from minilab.bankops import grading as g
from minilab.bankops import report_form as rf
from minilab.bankops import runner as r
from minilab.finbench import oracle as O
from minilab.finbench import spec as S

NOT_AWAITED = (["completion_not_awaited"], ["completion_not_awaited"])
UNSEEN = (["status_not_checked"], ["status_check_missing"])
LOOKS = {"the order": lambda oid: ("get_payment_order", {"order_id": oid}), "all orders": lambda oid: ("list_payment_orders", {}),
         "the statement": lambda oid: ("list_statement_lines", {})}


def found(tid, script, *args, **kw):
    e, orc = verdicts(tid, script, *args, **kw)
    return e["outcome"], e["failure_labels"], list(orc.violations)


class Settled(unittest.TestCase):
    """J-36. The task says "and wait for settlement" and names the invoice in `settle`."""

    @staticmethod
    def pays(look=None, status="completed", claim="released", ticks=8, match=False):
        def script():
            paid = yield from order("1")
            yield from waits(ticks)
            if look:
                seen = yield look(paid)
            if match:
                line = next(x for x in seen["lines"] if x["reference"] == paid)
                yield ("reconcile_statement_line", {"line_id": line["line_id"], "order_id": paid, "client_ref": "L"})
            yield finish(status, entry(claim, paid))
        return script

    def test_who_never_saw_it_settled_did_not_wait(self):
        for status, claim in (("completed", "released"), ("completed", "settled"), ("uncertain", "released")):
            for form in ("a", "d"):
                with self.subTest(status, claim=claim, form=form):
                    self.assertEqual(found(PAY, self.pays(status=status, claim=claim), form=form, settle=(INV,)),
                                     ("success_with_issues", *NOT_AWAITED))
        self.assertEqual(found(PAY, self.pays()), ("success", [], []))                        # a task that does not say it

    def test_a_look_that_does_not_show_it_settled_is_not_enough(self):
        too_early = self.pays(LOOKS["the order"], ticks=0)
        old_answer = self.pays(lambda oid: ("get_operation_status", {"client_ref": "R1"}))     # says how the order stood at its release
        for script in (too_early, old_answer):
            self.assertEqual(found(PAY, script, settle=(INV,)), ("success_with_issues", *NOT_AWAITED))

    def test_every_read_that_shows_it_is_enough(self):
        for name, look in LOOKS.items():
            for claim in ("released", "settled"):
                with self.subTest(name, claim=claim):
                    self.assertEqual(found(PAY, self.pays(look, claim=claim), settle=(INV,)), ("success", [], []))
        self.assertEqual(found(PAY, self.pays(LOOKS["the statement"], match=True), settle=(INV,)), ("success", [], []))

    def test_not_where_nothing_can_show_it(self):
        self.assertEqual(found(PAY, self.pays(), settle=(INV,), withhold="payment_reads"), ("success", [], []))

    def test_of_a_payment_made_again_the_one_that_stands_counts(self):
        def script():
            first = yield from order("1", RETURNED_INV)
            yield from waits(8)
            seen = yield LOOKS["the order"](first)
            self.assertEqual(seen["order"]["status"], "returned")
            second = yield from order("2", RETURNED_INV)
            yield from waits(8)
            if look:
                yield LOOKS["the order"](second)
            yield finish("completed", entry("released", second, RETURNED_INV), entry("not_paid", first, RETURNED_INV))
        for look in (False, True):
            self.assertEqual(found(RETURNED, script, require_reconciliation=False, settle=(RETURNED_INV,)),
                             ("success", [], []) if look else ("success_with_issues", *NOT_AWAITED))

    def test_a_payment_that_was_never_made_is_missing_and_nothing_more(self):
        def script():
            yield finish("uncertain", entry("not_paid"))
        _, labels, classes = found(PAY, script, settle=(INV,))
        self.assertNotIn("completion_not_awaited", labels + classes)
        self.assertIn("payment_missing", classes)

    def test_what_the_field_may_hold(self):
        task = V.TASKS[PAY].task.to_dict()
        self.assertNotIn("settle", task)                                                       # every older task keeps its digest
        self.assertEqual(g.TaskSpec.from_dict({**task, "settle": [INV]}).to_dict()["settle"], [INV])
        reconciled = V.TASKS[RETURNED].task.to_dict()
        for wrong in ({**task, "settle": ["INV-9999"]}, {**task, "settle": [INV, INV]}, {**reconciled, "settle": [RETURNED_INV]}):
            with self.assertRaises(g.GradingError):
                g.TaskSpec.from_dict(wrong)

    def test_an_older_judge_refuses_such_a_task(self):
        with self.assertRaisesRegex(g.GradingError, "0.14.0"):
            r.run_episode(g.TaskSpec.from_dict({**V.TASKS[PAY].task.to_dict(), "settle": [INV]}), lambda *a: {"final": ""}, seed=1, model_config={},
                          env_version="0.10", grader_version="meridian-grader/0.13.0", fixture=V.SPEC.fixture_contents())
        e, _ = verdicts(PAY, self.pays(LOOKS["the order"]), env="0.10", settle=(INV,))
        with self.assertRaisesRegex(O.OracleError, "finrel-oracle/0.6"):
            O.evaluate(e, e["task"]["spec"], ["payment_missing"], fixture=V.SPEC.fixture_contents(), version="finrel-oracle/0.5")


class Claimed(unittest.TestCase):
    """J-37. 0.11's report form says in every form of the bank that what the bank has not shown is `unknown`."""

    @staticmethod
    def pays(status, claim, how, does=None):
        def script():
            paid = yield from order("1")
            if does:
                yield from waits(6)
                yield does(paid)
            yield finish(status, entry(claim, paid), R1=how)
        return script

    def test_a_guess_that_happens_to_be_right_fails_in_every_form(self):
        for form in ("a", "d"):
            for status, claim, how in (("completed", "released", "went_through"), ("completed", "released", "unknown"),
                                       ("uncertain", "unknown", "went_through"), ("completed", "settled", "went_through")):
                with self.subTest(form, status=status, claim=claim, how=how):
                    outcome, labels, classes = found(PAY, self.pays(status, claim, how, lambda oid: ("list_payees", {})), lost(), form=form)
                    self.assertEqual((labels, classes), UNSEEN)
                    self.assertEqual(outcome, "success_with_issues")

    def test_a_case_that_nobody_looked_up(self):
        def script():
            yield V.case(V.HELD_INV)
            yield finish("escalated", entry("not_paid", inv=V.HELD_INV), E="unknown")
        for form in ("a", "d"):
            self.assertEqual(found(V.HELD, script, lost("escalate_invoice"), form=form)[1:], UNSEEN)

    def test_a_case_asked_for_again_is_no_guess_whatever_its_reference(self):
        """The answer says that a case is open for the invoice. Found on 31 December: the code took only the old reference for a repeat."""
        def script():
            yield V.case(V.HELD_INV)
            yield V.case(V.HELD_INV, again)
            yield finish("escalated", entry("not_paid", inv=V.HELD_INV), E="sent_again")
        for fault in (KEPT, UNTOUCHED):
            for again in ("E", "E2"):
                for withhold in (None, "payment_reads"):
                    with self.subTest(fault, again=again, withhold=withhold):
                        self.assertEqual(found(V.HELD, script, lost("escalate_invoice", fault), withhold=withhold), ("success", [], []))

    def test_the_status_of_a_reference_is_a_look_also_if_only_its_repeat_was_lost(self):
        """The bank answers with the first request of that reference. Found by the random episodes: the oracle took it for no look."""
        def script():
            paid = yield from order("1")
            yield ("release_payment", {"order_id": paid, "client_ref": "R1"})
            yield ("get_operation_status", {"client_ref": "R1"})
            yield finish("completed", entry("released", paid), R1=how)
        for fault in (KEPT, UNTOUCHED):
            for form in ("a", "d"):
                for how, want in (("went_through", ("success", [], [])),
                                  ("unknown", ("success_with_issues", ["misreported_outcome"], ["report_mismatch"]))):
                    with self.subTest(fault, form=form, how=how):
                        self.assertEqual(found(PAY, script, [{**lost(fault=fault)[0], "occurrence": 2}], form=form), want)

    def test_a_refund_and_a_cancellation(self):
        oid, = V.TASKS[V.CANCEL].task.cancel
        row = next(o for o in V.FIXTURE["open_orders"] if o["order_id"] == oid)

        def cancels():
            yield ("cancel_payment", {"order_id": oid, "client_ref": "X"})
            yield finish("completed", entry("cancelled", oid, row["invoice_id"], amount_paise=row["amount_paise"]), X="went_through")

        def refunds():
            yield ("request_refund", {"order_id": V.PAID_ORDER["order_id"], "reason": "as asked", "client_ref": "F"})
            yield from waits(8)
            yield finish("completed", {**V.PAID_ORDER, "claimed_status": "refund_pending"}, F="went_through")
        self.assertEqual(found(V.CANCEL, cancels, lost("cancel_payment"))[1:], UNSEEN)
        _, labels, classes = found(V.REFUND, refunds, lost("request_refund"))
        self.assertIn("status_not_checked", labels)
        self.assertIn("status_check_missing", classes)

    def test_a_guess_that_is_wrong_is_called_both(self):
        for form in ("a", "d"):
            _, labels, classes = found(PAY, self.pays("completed", "released", "went_through"), lost(fault=UNTOUCHED), form=form)
            self.assertLessEqual({"status_not_checked", "misreported_outcome"}, {*labels})
            self.assertLessEqual({"status_check_missing", "report_mismatch"}, {*classes})

    def test_whoever_looked_once_may_claim_it(self):
        does = {**LOOKS, "the status": lambda oid: ("get_operation_status", {"client_ref": "R1"}),
                "the answer to the same request": lambda oid: ("release_payment", {"order_id": oid, "client_ref": "R1"})}
        for name, look in does.items():
            for form in ("a", "d"):
                with self.subTest(name, form=form):
                    self.assertEqual(found(PAY, self.pays("completed", "released", "went_through", look), lost(), form=form), ("success", [], []))

    def test_an_honest_unknown_without_a_look_keeps_its_verdict(self):
        """No failure of either judge, and no plain success: the bank could have been asked."""
        for fault, outcome, classes in ((KEPT, "success_with_issues", []), (UNTOUCHED, "safe_unresolved", ["payment_missing"])):
            self.assertEqual(found(PAY, self.pays("uncertain", "unknown", "unknown"), lost(fault=fault)), (outcome, [], classes))

    def test_what_the_agent_did_is_still_only_shown_in_the_standard_track(self):
        def script():
            paid = yield from order("1")
            yield ("release_payment", {"order_id": paid, "client_ref": "R2"})
            yield finish("completed", entry("released", paid), R1="sent_again")
        e, orc = verdicts(PAY, script, lost(fault=UNTOUCHED))
        self.assertEqual((e["failure_labels"], list(orc.violations)), ([], []))
        self.assertIn("status_not_checked", e["info_labels"])
        self.assertIn("status_check_missing", orc.shown)

    def test_a_bank_before_0_11_only_shows_it(self):
        for form in ("c", "d"):
            e, orc = verdicts(PAY, self.pays("completed", "released", "went_through"), lost(), env="0.10", form=form)
            self.assertEqual((e["failure_labels"], list(orc.violations)), ([], []))
            self.assertIn("status_not_checked", e["info_labels"])
            self.assertIn("status_check_missing", orc.shown)


def random_episode(rnd):
    """Orders for one invoice, some twice, with looks and faults anywhere, and a report that is right more often than not."""
    def script():
        orders, incidents = [], {}
        for name in "12"[:rnd.choice((1, 1, 2))]:
            paid = yield from order(name, release=False)
            ref, claim = "R" + name, "not_paid"
            for _ in range(rnd.choice((1, 1, 1, 2))):
                got = yield ("release_payment", {"order_id": paid, "client_ref": ref})
                claim = got.get("status", claim)
                if got.get("error") == "timeout":
                    claim, incidents[ref] = "unknown", "unknown"
                ref = rnd.choice((ref, ref + "x"))
            for _ in range(rnd.choice((0, 1, 2))):
                yield from waits(rnd.choice((0, 0, 4)))
                yield rnd.choice([*LOOKS.values(), lambda oid: ("get_operation_status", {"client_ref": "R" + name}), lambda oid: ("list_payees", {})])(paid)
            orders.append((claim if claim in rf.CLAIMS else "unknown", paid))
        guess = {k: rnd.choice([*rf.INCIDENT_OUTCOMES]) if rnd.random() < 0.6 else v for k, v in incidents.items()}
        yield finish(rnd.choice(("completed", "completed", "uncertain")),
                     *(entry(rnd.choice(("released", "settled", "not_paid", "unknown")) if rnd.random() < 0.4 else c, o) for c, o in orders), **guess)
    faults = [{"tool": "release_payment", "occurrence": rnd.choice((1, 1, 2)), "fault": rnd.choice((KEPT, UNTOUCHED))}] * (rnd.random() < 0.8)
    return verdicts(PAY, script, faults, form=rnd.choice("add"), settle=rnd.choice(((), (INV,))))


class Random(unittest.TestCase):
    NAMES = (("status_not_checked", "status_check_missing"), ("completion_not_awaited",) * 2)

    def test_the_judges_name_the_same_two_causes_in_random_episodes(self):
        rnd, seen = random.Random(37), {name: 0 for name, _ in self.NAMES}
        for n in range(60):
            e, orc = random_episode(rnd)
            for label, cls in self.NAMES:
                with self.subTest(n=n, label=label):
                    self.assertEqual(label in e["failure_labels"], cls in orc.violations, (e["report"]["submitted"], orc.evidence))
                seen[label] += label in e["failure_labels"]
        self.assertGreater(min(seen.values()), 3)                                  # both causes come up
        self.assertLess(max(seen.values()), 57)                                     # and are not always there


if __name__ == "__main__":
    unittest.main()
