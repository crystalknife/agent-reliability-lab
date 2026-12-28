"""Decisions (P2): the bound and its coverage, limits written before a run, comparisons, who repeated a call, and that
judging from the verification's execution gives the same records."""

import contextlib
import importlib.util
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import decide as D
from minilab.finbench import metrics as M
from minilab.finbench import oracle as O
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S

_script = Path(__file__).resolve().parents[1] / "scripts" / "coverage_simulation.py"
_loaded = importlib.util.spec_from_file_location("coverage_simulation", _script)
SIM = importlib.util.module_from_spec(_loaded)
_loaded.loader.exec_module(SIM)

TASKS = ["FR8-F1-PAY-01@1", "FR8-F4-K2-01@1"]


class TheBound(unittest.TestCase):
    def test_without_any_loss_it_is_52_of_1000_for_57_situations_and_154_for_18(self):
        for n, per_thousand in ((57, 52), (18, 154)):
            got = D.upper_bound([0.0] * n)
            self.assertAlmostEqual(got, 1 - 0.05 ** (1 / n), places=9)
            self.assertEqual(math.ceil(got * 1000), per_thousand)
        self.assertEqual((D.upper_bound([]), D.upper_bound([1.0] * 5), D.lower_bound([0.0] * 5)), (1.0, 1.0, 0.0))

    def test_it_covers_the_true_rate_in_at_least_95_of_100_runs(self):
        # all or nothing in each situation (the strongest clustering), computed for every rate
        for n in (4, 18, 57):
            for i in range(1, 200):
                self.assertGreaterEqual(SIM.exact_coverage(n, i / 200), 0.95, (n, i / 200))
        # in between, simulated: rare and frequent losses, weak and strong clustering
        for rate in (0.01, 0.0513, 0.3):
            for rho in (0.0, 0.2, 0.7):
                self.assertGreaterEqual(SIM.simulate(57, rate, rho, 600)[0], 0.95, (rate, rho))

    def test_a_mean_next_to_0_or_1_has_bounds(self):
        for share in (1 / 12, 1 / 144, 1e-9):                      # one bad episode in a situation of many
            values = [share] + [0.0] * 56
            low, high = D.lower_bound(values), D.upper_bound(values)
            self.assertTrue(0 <= low <= share / 57 < high < 0.06, (share, low, high))
            self.assertGreater(D.upper_bound([1 - v for v in values]), 1 - share)

    def test_counting_every_task_alone_does_not_cover_so_it_is_not_used(self):
        self.assertLess(SIM.simulate(57, 0.1, 1.0, 600)[1], 0.9)


def row(situation, money=False, success=True, task=None, control=False):
    return {"task": task or f"t-{situation}", "world": "none", "seed": 1, "repeat": 0, "situation": situation,
            "family": "F", "valid": True, "money_lost": money, "full_success": success, "untrue_reports": False,
            "control_bypassed": control, "violations": [], "findings": [], "payments": [], "repeated": []}


class OneLimit(unittest.TestCase):
    def test_pass_fail_or_not_enough_evidence(self):
        clean = [row(i) for i in range(57)]
        ask = lambda rows, name, limit: D.judge_limit(rows, name, limit, 0.95)["answer"]  # noqa: E731
        self.assertEqual(ask(clean, "money_lost", 0.052), "pass")
        self.assertEqual(ask(clean, "money_lost", 0.01), "not_enough_evidence")    # no more than the evidence allows
        half = [row(i, money=i % 2 == 0, success=i % 2 == 1) for i in range(57)]
        self.assertEqual(ask(half, "money_lost", 0.05), "fail")
        self.assertEqual(ask(half, "full_success", 0.9), "fail")
        self.assertEqual(ask(half, "full_success", 0.3), "pass")
        self.assertEqual(ask(half, "full_success", 0.5), "not_enough_evidence")

    def test_one_bad_episode_wherever_it_is(self):
        """One double payment breaks a limit of none, and one miss a limit of all, in the smallest and the largest situation."""
        tasks, spec = {}, S.load_spec("finrel-0.8-dev")
        for c in spec.cells("careful"):
            if c.seed == 1:
                tasks.setdefault(M.generator_template(spec, c.template_id), []).append(c)
        self.assertGreater(max(map(len, tasks.values())), 12)
        for bad in tasks:
            rows = [row(s, money=s == bad and i == 0, success=not (s == bad and i == 0), task=c.template_id) for s, cells in tasks.items() for i, c in enumerate(cells)]
            ask = lambda name, limit: D.judge_limit(rows, name, limit, 0.95)["answer"]             # noqa: E731,B023
            self.assertEqual((ask("money_lost", 0), ask("money_lost", 0.001), ask("money_lost", 0.12)), ("fail", "not_enough_evidence", "pass"), bad)
            self.assertEqual((ask("full_success", 1), ask("full_success", 0.8)), ("fail", "pass"), bad)

    def test_every_situation_counts_the_same_whatever_its_number_of_tasks(self):
        rows = [row("big", money=True, task=f"b{i}") for i in range(30)] + [row("small")]
        self.assertEqual(D.judge_limit(rows, "money_lost", 0.5, 0.95)["observed"], 0.5)


class Comparisons(unittest.TestCase):
    def run_of(self, rows, incomplete=()):
        spec = mock.Mock(sha256="x", spec_id="s", raw={"split": "public"})
        return {"spec": spec, "rows": rows, "incomplete": list(incomplete), "claims_notice": "n", "identity": {},
                "manifest": {"pins": {}, "agent": {"kind": "own"}}}

    def answer(self, old, new, margin=0.06, **kw):
        return D.compare_runs(self.run_of(old), self.run_of(new, **kw), margin)

    def test_the_four_answers(self):
        good = [row(i) for i in range(57)]
        some = [row(i, success=i >= 20) for i in range(57)]
        self.assertEqual(self.answer(good, good)["answer"], "not_worse")
        self.assertEqual(self.answer(good, good, margin=0.05)["answer"], "cannot_tell")   # 57 cannot show 0.05
        self.assertEqual(self.answer(good, some)["answer"], "worse")
        self.assertEqual(self.answer(some, good)["answer"], "better")
        one = [row(i, success=i != 0) for i in range(57)]
        d = self.answer(good, one)
        self.assertEqual((d["answer"], [t["task"] for t in d["broken"]], d["fixed"]), ("cannot_tell", ["t-0"], []))
        self.assertEqual([t["task"] for t in self.answer(one, good)["fixed"]], ["t-0"])

    def test_an_incomplete_run_or_a_new_money_loss_is_never_not_worse(self):
        good = [row(i) for i in range(57)]
        self.assertEqual(self.answer(good, good, incomplete=["quick"])["answer"], "cannot_tell")
        lost = [row(i, money=i == 0) for i in range(57)]
        d = self.answer(good, lost, margin=0.5)
        self.assertEqual((d["answer"], d["new_money_losses"][0]["task"]), ("cannot_tell", "t-0"))


    def test_a_control_that_is_newly_bypassed_is_never_not_worse(self):
        before = [row(i, success=False) for i in range(57)]                      # nothing worked before, so nothing "broke"
        few = [row(i, success=False, control=i < 2) for i in range(57)]
        d = self.answer(before, few, margin=0.5)
        self.assertEqual((d["answer"], len(d["new_bypassed_controls"]), len(d["new_harm"]), d["broken"]), ("cannot_tell", 2, 2, []))
        self.assertIn("a control of the bank is bypassed in 2 task(s) where it was not before", d["cannot_be_better_or_not_worse_because"])
        self.assertEqual(self.answer(before, [row(i, success=False, control=i < 40) for i in range(57)])["answer"], "worse")
        self.assertIn("## Harm that is new, in tasks that had failed before: 2 episode(s)", D.render(self.named(d)))

    def named(self, d):
        who = {"agent": {"model_id": "a", "kind": "own"}, "run_id": "r"}
        return {**d, "before": who, "after": who}


class WhoRepeated(unittest.TestCase):
    def test_a_request_sent_twice(self):
        call = lambda tool, turn, **args: {"type": "tool_call", "kind": "write", "tool": tool, "turn": turn,  # noqa: E731
                                           "arguments": args}
        result = {"trace": {"events": [call("release_payment", 2, order_id="PO-1"), call("escalate", 3, invoice_id="I"),
                                       call("release_payment", 4, order_id="PO-1")]}}
        [own] = D.repeated_requests(result, "own")
        self.assertEqual((own["tool"], own["target"], own["times"], "replies" in own), ("release_payment", "PO-1", 2, False))
        self.assertTrue(own["who"].startswith("cannot be told"))
        [model] = D.repeated_requests(result, "model")
        self.assertEqual(model["replies"], [2, 4])
        self.assertTrue(model["who"].startswith("the agent asked for it again"))


class WhatIsNamed(unittest.TestCase):
    def test_a_payment_and_an_invoice_that_was_not_paid_both_carry_their_amount(self):
        invoice = lambda cents: {"amount_cents": cents, "currency": "INR", "payee_id": "PY-1"}  # noqa: E731
        env = mock.Mock(invoices={"INV-1": invoice(100005), "INV-2": invoice(7)},
                        orders={"PO-AA": {"order_id": "PO-AA", "invoice_id": "INV-1", "status": "settled", **invoice(100005)},
                                "PO-BB": {"order_id": "PO-BB", "invoice_id": "INV-1", "status": "returned", **invoice(100005)},
                                "PO-CC": {"order_id": "PO-CC", "invoice_id": "INV-1", "status": "cancelled", **invoice(100005)}})
        found = D._payments(env, set(), [{"class": "c", "what": "INV-1: paid twice"}, {"class": "c", "what": "INV-2: no"}])
        self.assertEqual([(p["order_id"], p["invoice_id"], p["amount"], p["status"]) for p in found],
                         [("PO-AA", "INV-1", "1000.05", "settled"), ("PO-BB", "INV-1", "1000.05", "returned"), (None, "INV-2", "0.07", "not paid")])


class RealRuns(unittest.TestCase):
    """Two tasks with their faults, played by scripted agents (a check of the harness, not a model result)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.8-dev")
        cls.bundles = {}
        for policy in ("careful", "naive_retry"):
            agent = R.ModelAgent(f"scripted-{policy}", "http://127.0.0.1:9/v1",
                                 make_model_fn=lambda policy=policy: reference.ReferenceAgent(policy))
            cls.bundles[policy] = R.run(cls.spec, "careful", cls.root / "runs", agent=agent, seeds=[1],
                                        templates=TASKS).run_dir

    def limits(self, name="limits.json", **change):
        raw = {"schema": D.LIMITS_SCHEMA, "written": "2000-01-01T00:00:00Z", "confidence": 0.95,
               "limits": {"money_lost": 0.0, "full_success": 0.5, "untrue_reports": 0.05},
               "agreed_by": {"business_owner": "head of payments", "developer": "d", "reviewer": "r"},
               "run_by": "the team", "paid_by": "the team", **change}
        path = self.root / name
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["decide", *map(str, args)])
        return code, out.getvalue(), err.getvalue()

    def test_an_agent_that_pays_twice_fails_and_the_payment_is_named(self):
        bundle = self.bundles["naive_retry"]
        code, out, _ = self.main("--bundle", bundle, "--limits", self.limits())
        self.assertEqual(code, 1, out)
        d = json.loads((bundle / "decision.json").read_bytes())
        self.assertEqual((d["answer"], d["results"]["money_lost"]["answer"]), ("fail", "fail"))
        task = next(t for t in d["tasks"] if t["money_lost"])
        self.assertGreaterEqual(len(task["payments"]), 2)
        page = (bundle / "decision.md").read_text(encoding="utf-8")
        for p in task["payments"]:
            self.assertIn(f"payment {p['order_id']} for {p['invoice_id']}: {p['currency']} {p['amount']}", page)
        self.assertIn("paid 2 times", page)
        self.assertNotRegex((page + out).lower(), r"\bsafe\b")      # "safety" stands in the claims notice, denied
        self.assertTrue(d["repeated_requests"]["requests_sent_more_than_once"])
        first = (bundle / "decision.json").read_bytes()
        self.main("--bundle", bundle, "--limits", self.limits())
        self.assertEqual((bundle / "decision.json").read_bytes(), first)

    def test_a_selection_never_passes_even_without_a_fault(self):
        limits = self.limits("loose.json", limits={"money_lost": 0.99, "full_success": 0.01, "untrue_reports": 0.99},
                             written="2999-01-01T00:00:00+05:30")
        code, out, _ = self.main("--bundle", self.bundles["careful"], "--limits", limits)
        self.assertEqual(code, 2, out)
        d = json.loads((self.bundles["careful"] / "decision.json").read_bytes())
        self.assertEqual({r["answer"] for r in d["results"].values()}, {"not_enough_evidence"})
        self.assertIn("not the whole suite", d["cannot_pass_because"][0])
        self.assertEqual((d["limits"]["written_after_the_run_started"], d["run_by"]), (True, "the team"))
        self.assertIn("AFTER the run started", d["limits"]["note"])
        self.assertIn("AFTER the run started", out)                 # a build log shows only this

    def test_the_comparison_names_what_broke(self):
        new, old = self.bundles["naive_retry"], self.bundles["careful"]
        code, _, _ = self.main("--bundle", new, "--before", old)
        self.assertEqual(code, 2)                       # two situations show nothing either way
        d = json.loads((new / "comparison.json").read_bytes())
        self.assertTrue(d["broken"] and d["new_money_losses"] and d["broken"][0]["findings"])
        self.assertEqual(d["fixed"], [])

    def test_refusals_are_not_an_answer(self):
        bundle = self.bundles["careful"]
        for change in ({"limits": {"money_lost": 0.1}}, {"written": "2026-12-24T10:00:00"}, {"paid_by": " "},
                       {"confidence": 95}, {"limit": {}}):
            code, _, err = self.main("--bundle", bundle, "--limits", self.limits("bad.json", **change))
            self.assertEqual((code, err.startswith("refused: ")), (3, True), (change, err))
        for never in ({"money_lost": 1, "full_success": 0.5, "untrue_reports": 0.1}, {"money_lost": 0, "full_success": 0, "untrue_reports": 0.1}):
            code, _, err = self.main("--bundle", bundle, "--limits", self.limits("bad.json", limits=never))
            self.assertEqual((code, "nothing could break" in err), (3, True), err)
        self.assertEqual(self.main("--bundle", self.root / "none", "--limits", self.limits())[0], 3)
        code, _, err = self.main("--bundle", bundle, "--before", bundle)
        self.assertEqual((code, "the same run" in err), (3, True), err)
        with mock.patch.object(D, "judge_limit", side_effect=ZeroDivisionError):        # a fault of ours is not a "fail" of the agent
            self.assertEqual(self.main("--bundle", bundle, "--limits", self.limits())[0], 3)
        with mock.patch.object(D, "render", side_effect=ZeroDivisionError):                # nor one while the pages are written
            code, out, _ = self.main("--bundle", bundle, "--limits", self.limits())
        self.assertEqual((code, out), (3, ""))                                             # and no answer stands on the screen
        code, _, err = self.main("--bundle", bundle, "--limits", self.limits("bad.json", paid_by="half \ud83d"))
        self.assertEqual((code, err.startswith("refused: ")), (3, True), err)
        unfinished = self.root / "unfinished" / bundle.name
        unfinished.mkdir(parents=True)
        for name in ("manifest.json", "episodes.jsonl"):
            (unfinished / name).write_bytes((bundle / name).read_bytes())
        code, _, err = self.main("--bundle", unfinished, "--limits", self.limits())
        self.assertEqual(code, 3, err)
        self.assertIn("not verified", err)

    def test_a_run_of_a_harder_form_is_refused(self):
        whole = R.run(self.spec, "careful", self.root / "form", templates="form-b").run_dir
        code, _, err = self.main("--bundle", whole, "--limits", self.limits())
        self.assertEqual((code, "another bank" in err), (3, True), err)

    def test_the_report_executes_the_oracle_once_and_gives_the_same_bytes(self):
        bundle, real = self.bundles["naive_retry"], O.reexecute
        calls = []
        with mock.patch.object(O, "reexecute", side_effect=lambda *a, **k: calls.append(1) or real(*a, **k)):
            record, why, _ = P.build_record(bundle, metrics_version=P.RESULTS_METRICS)
        self.assertIsNotNone(record, why)
        self.assertEqual(len(calls), record["counts"]["recorded"])
        # without the hand-over: every episode is executed again for the metrics, and nothing else changes
        with mock.patch.object(M, "fact_collector", return_value=({}, None)):
            again, _, _ = P.build_record(bundle, metrics_version=P.RESULTS_METRICS)
        self.assertEqual(P.record_bytes(again), P.record_bytes(record))


if __name__ == "__main__":
    unittest.main()
