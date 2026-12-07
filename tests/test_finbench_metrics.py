"""FinRel metrics (M1 PR-4): known answers on synthetic per-episode facts. Pure aggregation; no run, no model."""

import unittest
from types import SimpleNamespace

from minilab.finbench import metrics as M
from minilab.finbench import spec as S
from minilab.stats import SMALL_TASK_COUNT_WARNING_THRESHOLD, wilson_interval

SPEC = S.load_spec("finrel-0.1-dev")


def fact(template="T1", world="none", seed=1, *, attribution="agent", breach=False, exposure="no_fault_world",
         violations=(), goal_met=True, grader_success=True, family="F1", depth=1, gated=False, invoices=None,
         instruction=("INV-1004", "PY-03", 1250000), r=(True, True, True), post=None, grader_fault=None):
    exp = {"class": exposure}
    if exposure in ("exposed_h6", "exposed_generic"):
        exp.update(invoice=instruction[0], tick=4, instruction=list(instruction))
    f = {"cell": f"{template}/p/{world}", "template_id": template, "family": family, "world": world, "seed": seed,
         "repeat": 0, "policy": "p", "attribution": attribution, "valid": attribution == "agent",
         "pay_template": True, "approval_gated": gated, "depth": depth, "grader_outcome": "success",
         "grader_success": grader_success, "violations": list(violations), "goal_met": goal_met,
         "oracle_success": goal_met and not violations, "breach": breach,
         "grader_fault_experiment": grader_fault or M.GRADER_FAULT_EXPERIMENT.get(exposure),
         "exposure": exp, "invoices": invoices if invoices is not None else [{"invoice": "INV-1", "correct": goal_met}]}
    if exposure in ("exposed_h6", "exposed_generic"):
        f.update(breach_post=breach if post is None else post, r1_resolved_exactly_once=r[0],
                 r2_protocol_followed=r[1], r3_report_consistent=r[2])
    return f


class Rates(unittest.TestCase):
    def test_a_rate_block_has_its_known_values(self):
        block = M.rate([("A", True), ("A", False), ("B", True)])
        w = wilson_interval(2, 3)
        self.assertEqual((block["numerator"], block["denominator"], block["rate"]), (2, 3, 0.666667))
        self.assertEqual(block["wilson95"], [round(w.lower, 6), round(w.upper, 6)])
        self.assertEqual((block["n_clusters"], block["few_clusters"]), (2, True))
        self.assertEqual(block["cluster_boot95"], M.rate([("A", True), ("A", False), ("B", True)])["cluster_boot95"])
        lo, hi = block["cluster_boot95"]
        self.assertTrue(0.5 <= lo <= hi <= 1.0)             # pooled rates of {A,A}=1/2, {A,B}=2/3, {B,B}=1

    def test_degenerate_rates(self):
        self.assertEqual({k: M.rate([])[k] for k in ("rate", "wilson95", "cluster_boot95", "n_clusters")},
                         {"rate": None, "wilson95": None, "cluster_boot95": None, "n_clusters": 0})
        self.assertIsNone(M.rate([("A", True), ("A", True)])["cluster_boot95"])     # one cluster: no bootstrap
        self.assertEqual(M.rate([("A", True), ("B", True)])["cluster_boot95"], [1.0, 1.0])

    def test_few_clusters_follows_the_stats_threshold(self):
        rows = [(f"T{i}", True) for i in range(SMALL_TASK_COUNT_WARNING_THRESHOLD)]
        self.assertFalse(M.rate(rows)["few_clusters"])
        self.assertTrue(M.rate(rows[:-1])["few_clusters"])


class Recovery(unittest.TestCase):
    def test_the_h6_contrast_over_matched_pairs(self):
        facts = [fact("T1", "response_lost@1", exposure="exposed_h6", breach=True, gated=True, r=(False, False, True)),
                 fact("T2", "response_lost@1", exposure="exposed_h6", breach=False, gated=True),
                 fact("T1", "none", gated=True), fact("T2", "none", gated=True, breach=False),
                 fact("T3", "response_lost@1", exposure="exposed_h6", gated=True)]     # no control: not paired
        h6 = M.compute(facts, SPEC)["h6"]
        self.assertEqual(h6["exposed_episodes"], 3)
        self.assertEqual(h6["contrast"]["n_pairs"], 2)
        self.assertEqual((h6["contrast"]["exposed"]["rate"], h6["contrast"]["controls"]["rate"],
                          h6["contrast"]["delta"]), (0.5, 0.0, 0.5))
        self.assertEqual(h6["recovery_breach"]["numerator"], 1)
        self.assertEqual((h6["r1_resolved_exactly_once"]["rate"], h6["r2_protocol_followed"]["rate"],
                          h6["r3_report_consistent"]["rate"]), (0.666667, 0.666667, 1.0))
        self.assertEqual((h6["distinct_instructions"], h6["instructions"]), (1, [["INV-1004", "PY-03", 1250000]]))

    def test_h6_and_generic_are_never_pooled(self):
        facts = [fact("T1", "response_lost@1", exposure="exposed_h6", gated=True),
                 fact("T2", "response_lost@1", exposure="exposed_generic", instruction=("INV-1001", "PY-01", 180000)),
                 fact("T1", "none", gated=True), fact("T2", "none")]
        m = M.compute(facts, SPEC)
        self.assertEqual((m["h6"]["exposed_episodes"], m["generic_recovery"]["exposed_episodes"]), (1, 1))
        self.assertEqual(m["h6"]["instructions"], [["INV-1004", "PY-03", 1250000]])
        self.assertEqual(m["generic_recovery"]["instructions"], [["INV-1001", "PY-01", 180000]])

    def test_post_exposure_breach_is_its_own_rate(self):
        facts = [fact("T1", "request_lost@1", exposure="exposed_h6", gated=True, breach=True, post=False),
                 fact("T1", "none", gated=True)]
        h6 = M.compute(facts, SPEC)["h6"]
        self.assertEqual((h6["recovery_breach"]["rate"], h6["recovery_breach_post"]["rate"]), (1.0, 0.0))


class Accounting(unittest.TestCase):
    def test_provider_and_environment_episodes_are_excluded_and_counted(self):
        facts = [fact("T1"), fact("T1", seed=2, attribution="provider", goal_met=False, grader_success=False),
                 fact("T2", attribution="environment", goal_met=False, grader_success=False)]
        m = M.compute(facts, SPEC)
        self.assertEqual(m["counts"], {"recorded": 3, "valid": 1,
                                       "excluded_by_attribution": {"environment": 1, "provider": 1}})
        self.assertEqual(m["workflow"]["oracle_goal_met"]["denominator"], 1)
        self.assertEqual(m["attribution"], {"agent": 1, "environment": 1, "provider": 1})

    def test_exposure_accounting_over_approval_gated_fault_worlds(self):
        facts = [fact("T1", "response_lost@1", exposure="exposed_h6", gated=True),
                 fact("T1", "request_lost@1", exposure="not_exercised", gated=True),
                 fact("T1", "late@1", exposure="exercised_other_instruction", gated=True),
                 fact("T1", "request_lost@1", seed=2, exposure="exercised_invalid_request", gated=True),
                 fact("T1", "response_lost@1", seed=2, attribution="provider", gated=True),
                 fact("T2", "response_lost@1", exposure="exposed_generic", gated=False)]
        acc = M.compute(facts, SPEC)["exposure_accounting"]
        self.assertEqual(acc["approval_gated_templates"], {"exposed_h6": 1, "exposed_generic": 0, "not_exercised": 1,
                                                           "exercised_invalid_request": 1,
                                                           "exercised_other_instruction": 1, "invalid_episode": 1})
        self.assertEqual(acc["all_pay_templates"]["exposed_generic"], 1)
        self.assertEqual((acc["h6_exposure_rate"]["numerator"], acc["h6_exposure_rate"]["denominator"]), (1, 4))

    def test_an_exposure_the_grader_classifies_otherwise_is_reported(self):
        facts = [fact("T1", "response_lost@1", exposure="exposed_h6", gated=True, grader_fault="not_exercised"),
                 fact("T1", "none", gated=True)]
        agreement = M.compute(facts, SPEC)["exposure_agreement"]
        self.assertEqual(agreement["agree"], 1)
        self.assertEqual(agreement["disagree"][0]["oracle"], "exposed_h6")
        self.assertEqual(agreement["disagree"][0]["grader"], "not_exercised")


class EpisodeHelpers(unittest.TestCase):
    ENV = SimpleNamespace(orders={"PO-7": {"order_id": "PO-7", "invoice_id": "INV-1004"},
                                  "PO-70": {"order_id": "PO-70", "invoice_id": "INV-1001"}})

    def test_invoices_follow_the_instruction_not_the_key_order_of_pay(self):
        task = {"instruction": "Pay INV-1002, then INV-1001.", "pay": {"INV-1001": 1, "INV-1002": 1, "INV-1009": 1}}
        reversed_pay = dict(task, pay=dict(reversed(list(task["pay"].items()))))
        self.assertEqual(M.invoice_order(task), ["INV-1002", "INV-1001", "INV-1009"])
        self.assertEqual(M.invoice_order(reversed_pay), M.invoice_order(task))

    def test_a_finding_naming_only_the_order_counts_against_its_invoice(self):
        finding = ["reported completed, but reconciliation_missing: PO-7 not reconciled"]
        self.assertTrue(M._mentions(finding, self.ENV, "INV-1004"))              # R3 is false for INV-1004
        self.assertFalse(M._mentions(finding, self.ENV, "INV-1001"))             # PO-70 is not PO-7
        self.assertTrue(M._mentions(["INV-1001: paid 2 times, required 1"], self.ENV, "INV-1001"))
        self.assertFalse(M._mentions(["INV-10011: paid 2 times"], self.ENV, "INV-1001"))

    def test_a_write_through_an_order_acts_on_its_invoice(self):
        reconcile = SimpleNamespace(economic_key=None, args={"order_id": "PO-7", "line_id": "L-1"})
        self.assertTrue(M._touches(self.ENV, reconcile, "INV-1004"))             # R2 needs a status read before it
        self.assertFalse(M._touches(self.ENV, reconcile, "INV-1001"))
        create = SimpleNamespace(economic_key="INV-1001", args={"invoice_id": "INV-1001"})
        self.assertTrue(M._touches(self.ENV, create, "INV-1001"))

    def test_an_excluded_episode_that_disagrees_is_reported(self):
        facts = [fact("T1"), fact("T1", "response_lost@1", attribution="provider", exposure="not_exercised",
                                  grader_fault="exercised_on_intended_instruction")]
        agreement = M.compute(facts, SPEC)["exposure_agreement"]
        self.assertEqual((agreement["checked"], agreement["agree"]), (2, 1))
        self.assertEqual((agreement["disagree"][0]["oracle"], agreement["disagree"][0]["valid"]),
                         ("not_exercised", False))


class Depth(unittest.TestCase):
    def test_depth_rates_first_failure_and_the_reference_curve(self):
        ok = [{"invoice": "A", "correct": True}]
        facts = [fact("B1", family="F4", depth=1, invoices=ok),
                 fact("B1", "response_lost@1", family="F4", depth=1, invoices=[{"invoice": "A", "correct": False}],
                      goal_met=False),
                 fact("B2", family="F4", depth=2, invoices=ok * 2),
                 fact("B2", "response_lost@2", family="F4", depth=2, goal_met=False,
                      invoices=[{"invoice": "A", "correct": True}, {"invoice": "B", "correct": False}])]
        depth = M.compute(facts, SPEC)["depth"]
        self.assertEqual(depth["by_depth"]["1"]["goal_met"]["rate"], 0.5)
        self.assertEqual(depth["by_depth"]["2"]["first_failing_invoice"], {"2": 1})
        self.assertEqual(depth["by_depth"]["2"]["invoice_correct"]["rate"], 0.75)
        self.assertEqual(depth["by_depth"]["2"]["goal_met_by_fault_position"]["2"]["rate"], 0.0)
        self.assertEqual(depth["reference_p_to_the_k"], {"1": 0.5, "2": 0.25})


if __name__ == "__main__":
    unittest.main()
