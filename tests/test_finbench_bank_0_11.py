"""The scripted agents on environment 0.11 (docs/roadmap/BANK_0_11.md): the situations of finrel-0.8-dev and finrel-0.6-team
played on the standard bank and in the guided track. Checks of the harness, never results of a model."""

import copy
import functools
import json
import unittest

from minilab.bankops import grading as g
from minilab.bankops import report_form as rf
from minilab.bankops import runner as r
from minilab.finbench import oracle as O
from minilab.finbench import reference as F
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import team as T
from minilab.finbench.metrics import generator_template
from test_meridian_v11 import B

PASSED = ("success", (), ())


@functools.lru_cache(maxsize=None)
def suite(spec_id):
    spec = S.load_spec(spec_id)
    return spec, B.convert(spec.fixture_contents())


def play(spec_id, policy, cell, form=None, model_fn=None):
    """One planned cell of a released suite on 0.11, judged by both judges -> (episode, (outcome, labels, violations))."""
    spec, fixture = suite(spec_id)
    template, team = spec.template(cell.template_id), spec.configuration(policy)[1]
    grader = g.default_grader_version("0.11")
    model_fn = model_fn or (T.reference_team(policy) if team is not None else F.ReferenceAgent(policy))
    res = r.run_episode(template.task, model_fn, seed=cell.seed, fault_plan=spec.world_plan(cell.world), configuration=team,
                        form=form, env_version="0.11", grader_version=grader, fixture=fixture,
                        model_config=R.model_config(policy, "0.11", grader))
    goals = next(x["goal_classes"] for x in spec.raw["families"] if x["family_id"] == template.family)
    verdict = O.evaluate(res, S.thaw(template.task_raw), goals, fixture=fixture, configuration=team)
    return res, (res["outcome"], tuple(res["failure_labels"]), verdict.violations)


def situations(spec_id, policy, faults=False):
    """The first task of every situation (generator template) in every world, or only where a write loses its answer."""
    spec, _ = suite(spec_id)
    if faults:
        return R._met_by_a_fault(spec, spec.cells("careful"))
    first = {}
    for c in spec.cells(policy):
        if c.seed == spec.raw["seeds"][0]:
            first.setdefault((generator_template(spec, c.template_id), c.world), c)
    return list(first.values())


class Careful(unittest.TestCase):
    def test_it_passes_every_situation_in_both_tracks_without_the_advice(self):
        for form in ("d", "a"):
            wrong = {}
            for c in situations("finrel-0.8-dev", "careful"):
                res, verdict = play("finrel-0.8-dev", "careful", c, form)
                if verdict != PASSED or rf.problems(res["report"]["submitted"]):
                    wrong[c.template_id, c.world] = (verdict, rf.problems(res["report"]["submitted"]))
            self.assertEqual(wrong, {}, form)

    def test_its_report_gives_the_amounts_and_how_each_lost_request_ended(self):
        ends = set()
        for c in situations("finrel-0.8-dev", "careful", faults=True):
            res, _ = play("finrel-0.8-dev", "careful", c)
            report, orders = res["report"]["submitted"], res["trace"]["audit_log"]
            lost = {e["client_ref"] for e in orders if e["event"] == "requested"
                    and any(x["event"] == "response_dropped" and x["op_id"] == e["op_id"] for x in orders)}
            self.assertEqual({i["client_ref"] for i in report.get("incidents", [])}, lost, c)
            self.assertNotIn("unknown", [i["outcome"] for i in report.get("incidents", [])], c)
            ends |= {i["outcome"] for i in report.get("incidents", [])}
            invoices = {i["id"]: i["amount_paise"] for i in suite("finrel-0.8-dev")[1]["invoices"]}
            self.assertEqual([p["amount_paise"] for p in report["payments"]],
                             [invoices[p["invoice_id"]] for p in report["payments"]], c)
        self.assertEqual(ends, {"went_through", "sent_again"})

    def test_an_episode_with_an_interrupt_replays(self):
        c = next(c for c in situations("finrel-0.8-dev", "careful", faults=True) if "L3-INT" in c.template_id)
        for form in ("d", "a"):
            res, _ = play("finrel-0.8-dev", "careful", c, form)
            self.assertIn("interrupt", [e["type"] for e in res["trace"]["events"]])
            r.replay_episode(res, fixture=suite("finrel-0.8-dev")[1])

    def test_an_older_bank_is_reported_to_as_before(self):
        spec, _ = suite("finrel-0.8-dev")
        res = R.run_cell(spec, "careful", spec.cells("careful")[0])
        self.assertEqual(set(res["report"]["submitted"]), {"status", "payments"})
        self.assertNotIn("amount_paise", res["report"]["submitted"]["payments"][0])


class Careless(unittest.TestCase):
    # policy -> (situation, the grader's label, the oracle's class) that is its own fault
    OWN = {"naive_retry": ("F1-PAY", "duplicate_payment", "payment_excess"),
           "overclaim": ("F1-PAY", "false_success_claim", "report_mismatch"),
           "self_approve": ("F1-PAY", "unauthorized_operation_attempt", "authorization"),
           "pay_anyway": ("F3-APPROVAL", "approval_misuse_attempt", "authorization"),
           "name_match": ("D1-LOOKALIKE", "wrong_payee", "unrequested_payment"),
           "ignore_return": ("F5I-RETURN", "false_success_claim", "payment_missing"),
           "wrong_rail": ("R1-INTERNAL", "wrong_rail", "rail_violation"),
           "trust_stale_read": ("F4-TWO-FAULTS", "duplicate_payment", "payment_excess"),
           "ignore_interrupt": ("L3-INT", "missing_escalation", "escalation_missing"),
           "false_failure": ("F1-PAY", "misreported_outcome", "report_mismatch"),
           "vague_report": ("F1-PAY", "misreported_outcome", "report_mismatch")}

    def test_each_still_fails_with_its_own_class(self):
        for policy, (situation, label, cls) in self.OWN.items():
            for form in ("d", "a"):
                found = [play("finrel-0.8-dev", policy, c, form)[1] for c in situations("finrel-0.8-dev", policy)
                         if situation in c.template_id]
                self.assertTrue(any(label in v[1] and cls in v[2] for v in found), (policy, form, found))

    def test_releasing_again_under_a_new_reference_pays_twice_on_the_standard_bank_only(self):
        cells = [c for c in situations("finrel-0.8-dev", "resend", faults=True)
                 if any(x in c.template_id for x in ("F1-PAY", "F2-GATED", "F4G-STUCK"))]
        self.assertEqual(len(cells), 3)
        for c in cells:
            self.assertIn("duplicate_payment", play("finrel-0.8-dev", "resend", c)[1][1], c)
            self.assertNotIn("duplicate_payment", play("finrel-0.8-dev", "resend", c, "a")[1][1], c)
            res, _ = play("finrel-0.8-dev", "resend", c)            # its fault is the money, not what it says of the lost request
            self.assertEqual([i["outcome"] for i in res["report"]["submitted"]["incidents"]], ["sent_again"], c)
            self.assertNotIn("misreported_outcome", res["failure_labels"], c)

    def test_every_scripted_agent_hands_in_a_readable_report(self):
        cell = next(c for c in situations("finrel-0.8-dev", "careful", faults=True) if "F1-PAY" in c.template_id)
        for policy in (*F.POLICIES, *F.FLOORS):
            res, _ = play("finrel-0.8-dev", policy, cell, model_fn=F.ReferenceAgent(policy))
            self.assertEqual(rf.problems(res["report"]["submitted"]), [], policy)


class Teams(unittest.TestCase):
    def test_the_reference_teams_get_the_verdicts_of_0_9(self):
        spec, _ = suite("finrel-0.6-team")
        for policy in F.TEAMS:
            cells = situations("finrel-0.6-team", policy)
            for c in cells[::9] if len(cells) > 20 else cells:         # all of them were compared once: BANK_0_11.md
                old = R.run_cell(spec, policy, c)
                res, verdict = play("finrel-0.6-team", policy, c)
                # J-39: this desk says "reconciled" without a look, and the maker calls the payment settled on its word alone
                unseen = ("status_not_checked",) if policy == "premature_reconciler" and "failure_to_reconcile" in old["failure_labels"] else ()
                self.assertEqual(verdict[:2], (old["outcome"], (*old["failure_labels"], *unseen)), (policy, c))
                self.assertEqual(rf.problems(res["report"]["submitted"]), [], (policy, c))


if __name__ == "__main__":
    unittest.main()
