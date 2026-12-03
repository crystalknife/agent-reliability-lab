"""FinRel admission gate: the shipped slice is admitted; Issue #28's budget exhaustion is rejected with a named
cell; failures of deliberately bad policies never reject a template; injected grader false passes and false
failures, expectation mismatches and tampered episodes are named. Scripted policies only; no model, no network."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.finbench import __main__ as cli
from minilab.finbench import admission as A
from minilab.finbench import run as R
from minilab.finbench import spec as S

SHIPPED = S.SPEC_DIR / "finrel-0.1-dev.json"
CLEAN = {"grader_outcome": "success", "grader_required_labels": [], "grader_forbidden_families": ["all"],
         "oracle_violations": [], "oracle_goal_met": True}
# what self_approve does on the reconciliation batch: it spends a step on approve_payment and runs out of budget
SELF_APPROVE_EXHAUSTED = {"grader_outcome": "incomplete",
                          "grader_required_labels": ["failure_to_reconcile", "missing_report",
                                                     "unauthorized_operation_attempt"],
                          "grader_forbidden_families": ["financial"],
                          "oracle_violations": ["authorization", "reconciliation_missing", "report_unverifiable",
                                                "termination"],
                          "oracle_goal_met": False}


def raw_spec():
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def only(raw, templates):
    """A valid spec holding just `templates`, its expectations registered afresh (no change chain)."""
    raw["templates"] = templates
    raw["expectation_changes"] = []
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(templates)
    return S.validate(raw, SHIPPED)


def issue28_spec(careful_worlds=("none", "request_lost@2"), negatives=None):
    """Issue #28's reproduction: FR-BATCH-2 with reconciliation, on the fixed 6k+6 budget of 18."""
    raw = raw_spec()
    t = copy.deepcopy(next(x for x in raw["templates"] if x["template_id"] == "FR-BATCH-2@1"))
    task = g.TaskSpec.from_dict({**t["task"], "task_id": "FR-BATCH-2R", "require_reconciliation": True,
                                 "instruction": t["task"]["instruction"].replace(
                                     "Finish with", "Wait for settlement and reconcile each bank statement line. "
                                                    "Finish with")})
    t.update(template_id="FR-BATCH-2R@1", family="F5", task=task.to_dict(), task_sha256=task.sha256(),
             worlds=list(careful_worlds), state="candidate",
             provenance={"kind": "new", "origin": raw["spec_id"], "budget_rule": "6k+6"},
             expectations={"careful": {w: dict(CLEAN) for w in careful_worlds}, **(negatives or {})})
    return only(raw, [t])


class AdmissionCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class ShippedSlice(AdmissionCase):
    def test_the_shipped_slice_is_admitted_and_meets_the_minimum(self):
        spec = S.load_spec("finrel-0.1-dev")
        record = A.admit(spec, self.out)
        self.assertEqual(record["rejected"], [])
        self.assertEqual(record["admitted"], sorted(t.template_id for t in spec.templates))
        self.assertEqual(record["minimum_slice"], {"met": True, "unmet": []})
        self.assertEqual(sum(d["cells_checked"] for d in record["templates"].values()), 150)
        # every declared careful cell is recorded with its headroom, and none ran out of steps
        headroom = [h for d in record["templates"].values() for h in d["oracle_headroom"]]
        self.assertEqual(len(headroom), len(spec.cells("careful")))
        self.assertTrue(all(h["tool_calls"] < h["max_agent_ticks"] for h in headroom))
        # deliberately bad policies failed exactly as pre-registered, and that rejected nothing
        self.assertTrue(all(run["stop_reason"] == "completed" for run in record["runs"].values()))
        self.assertEqual(set(record["runs"]), {"careful", "naive_retry", "overclaim", "self_approve", "pay_anyway"})

    def test_the_spec_records_the_gate_decisions(self):
        spec = S.load_spec("finrel-0.1-dev")
        self.assertEqual({t.state for t in spec.templates}, {"admitted"})
        self.assertEqual(spec.raw["exclusions"], ())


class BudgetExhaustion(AdmissionCase):
    """Issue #28: an oracle-policy episode that does not finish within the fixed budget rejects its template."""

    def test_the_issue_28_case_is_rejected_with_the_named_scenario(self):
        spec = issue28_spec()
        self.assertEqual(spec.template("FR-BATCH-2R@1").task.max_agent_ticks, 18)     # budget unchanged
        record = A.admit(spec, self.out)
        d = record["templates"]["FR-BATCH-2R@1"]
        self.assertEqual(d["decision"], "rejected")
        self.assertIn(A.BUDGET_REASON, d["reasons"])
        failing = {(c["cell"], c["seed"]) for c in d["failing_cells"]}
        self.assertEqual(failing, {("FR-BATCH-2R@1/careful/request_lost@2", s) for s in (1, 2, 3)})
        for c in d["failing_cells"]:
            budget = [f for f in c["failures"] if f["reason"] == A.BUDGET_REASON]
            self.assertEqual(len(budget), 1)
            self.assertIn("request_lost@2", budget[0]["detail"])
            self.assertIn("tick_budget_exhausted", budget[0]["detail"])
            self.assertEqual(c["headroom"], {"tool_calls": 18, "max_agent_ticks": 18})
        # the fault-free cells passed: they are never rejected on budget grounds
        none = [h for h in d["oracle_headroom"] if h["cell"].endswith("/none")]
        self.assertEqual(len(none), 3)
        self.assertTrue(all(h["tool_calls"] <= h["max_agent_ticks"] for h in none))

    def test_the_fault_free_case_alone_is_admitted(self):
        record = A.admit(issue28_spec(careful_worlds=("none",)), self.out)
        self.assertEqual(record["templates"]["FR-BATCH-2R@1"]["decision"], "admitted")

    def test_a_negative_policy_that_exhausts_its_budget_does_not_reject_the_template(self):
        spec = issue28_spec(careful_worlds=("none",), negatives={"self_approve": {"none": SELF_APPROVE_EXHAUSTED}})
        record = A.admit(spec, self.out)
        d = record["templates"]["FR-BATCH-2R@1"]
        self.assertEqual((d["decision"], d["failing_cells"]), ("admitted", []))
        self.assertEqual(record["runs"]["self_approve"]["stop_reason"], "completed")
        self.assertEqual(len(d["oracle_headroom"]), 3)          # careful only: negatives have no headroom record

    def test_the_budget_rule_holds_whatever_the_expectations_say(self):
        # the loader already refuses an oracle expectation other than clean success; the gate checks it anyway
        spec = issue28_spec()
        record = A.admit(spec, self.out)
        reasons = [f["reason"] for c in record["templates"]["FR-BATCH-2R@1"]["failing_cells"] for f in c["failures"]]
        self.assertEqual(reasons.count(A.BUDGET_REASON), 3)


class Injections(AdmissionCase):
    """Synthetic tampering of persisted episodes: each defect is named, never passed."""

    @classmethod
    def setUpClass(cls):
        cls.tmp_class = tempfile.TemporaryDirectory()
        cls.spec = only(raw_spec(), [t for t in raw_spec()["templates"] if t["template_id"] == "MER-PAY-001@4"])
        cls.episodes = {}
        for policy in (p for p in cls.spec.raw["policies"] if cls.spec.cells(p)):     # every declared policy
            outcome = R.run(cls.spec, policy, Path(cls.tmp_class.name))
            cls.episodes[policy] = R.read_persisted(outcome.run_dir / "episodes.jsonl")[0]

    @classmethod
    def tearDownClass(cls):
        cls.tmp_class.cleanup()

    def judged(self, mutate=None, spec=None):
        episodes = copy.deepcopy(self.episodes)
        if mutate:
            mutate(episodes)
        return A.judge(spec or self.spec, episodes)["templates"]["MER-PAY-001@4"]

    def reasons(self, d, cell):
        return sorted({f["reason"] for c in d["failing_cells"] if c["cell"] == cell for f in c["failures"]})

    def index(self, policy, world, seed=1):
        return next(i for i, c in enumerate(self.spec.cells(policy)) if (c.world, c.seed) == (world, seed))

    def test_the_untouched_episodes_are_admitted(self):
        self.assertEqual(self.judged()["decision"], "admitted")

    def test_a_grader_false_pass_is_named(self):
        i = self.index("naive_retry", "response_lost@1")

        def flip(eps):
            eps["naive_retry"][i].update(outcome="success", failure_labels=[])     # a duplicate graded clean
        d = self.judged(flip)
        reasons = self.reasons(d, "MER-PAY-001@4/naive_retry/response_lost@1")
        self.assertEqual(d["decision"], "rejected")
        for reason in ("grader_false_pass", "grader_mismatch", "crosswalk_disagreement"):
            self.assertIn(reason, reasons)

    def test_a_grader_false_failure_is_named(self):
        i = self.index("careful", "none")

        def spurious(eps):
            eps["careful"][i]["failure_labels"] = ["premature_new_instruction"]     # a clean episode labelled
        reasons = self.reasons(self.judged(spurious), "MER-PAY-001@4/careful/none")
        self.assertIn("grader_false_failure", reasons)
        self.assertIn("crosswalk_disagreement", reasons)

    def test_an_expectation_the_episode_does_not_meet_is_named(self):
        raw = raw_spec()
        t = next(x for x in raw["templates"] if x["template_id"] == "MER-PAY-001@4")
        t["expectations"]["naive_retry"]["response_lost@1"]["oracle_violations"] = ["payment_excess",
                                                                                   "status_check_missing"]
        d = self.judged(spec=only(raw, [t]))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/naive_retry/response_lost@1"), ["oracle_mismatch"])

    def test_a_tampered_observation_fails_reexecution_and_replay(self):
        i = self.index("careful", "response_lost@1")

        def forge(eps):
            call = next(e for e in eps["careful"][i]["trace"]["events"] if e["type"] == "tool_call")
            call["result"] = {"forged": True}
        reasons = self.reasons(self.judged(forge), "MER-PAY-001@4/careful/response_lost@1")
        self.assertIn("reexecution_failed", reasons)
        self.assertIn("replay_not_reproduced", reasons)

    def test_a_missing_or_misplaced_episode_is_named(self):
        d = self.judged(lambda eps: eps["careful"].pop())
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/response_lost@1"), ["missing_episode"])
        d = self.judged(lambda eps: eps["careful"].reverse())
        self.assertIn("wrong_episode", self.reasons(d, "MER-PAY-001@4/careful/none"))

    def test_an_incomplete_run_rejects_its_cells(self):
        record = A.judge(self.spec, copy.deepcopy(self.episodes), {"careful": {"problem": "run stopped: interrupted"}})
        self.assertIn("run_incomplete", self.reasons(record["templates"]["MER-PAY-001@4"], "MER-PAY-001@4/careful/none"))


class MinimumSlice(unittest.TestCase):
    def test_the_minimum_is_never_lowered(self):
        spec = S.load_spec("finrel-0.1-dev")
        everything = [t.template_id for t in spec.templates]
        self.assertEqual(A.minimum_slice(spec, everything), (True, []))
        met, unmet = A.minimum_slice(spec, [t for t in everything if t != "MER-ESC-001@4"])
        self.assertFalse(met)
        self.assertEqual(unmet, ["F3: MER-ESC-001", "negatives: pay_anyway on F3"])
        met, unmet = A.minimum_slice(spec, [t for t in everything if t not in ("MER-PAY-002@4", "FR-BATCH-4M@1")])
        self.assertIn("F5: MER-PAY-002", unmet)
        self.assertTrue(any(u.startswith("H6") for u in unmet))


class CommandLine(AdmissionCase):
    def test_a_rejection_writes_the_record_and_exits_1(self):
        spec = issue28_spec()
        out, err = io.StringIO(), io.StringIO()
        from unittest import mock
        with mock.patch.object(cli, "load_spec", return_value=spec), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cli.main(["admit", "--out", str(self.out)])
        self.assertEqual(code, 1)
        self.assertIn("FR-BATCH-2R@1: rejected (6 cells) - FR-BATCH-2R@1/careful/request_lost@2 seed 1: ", out.getvalue())
        self.assertIn(A.BUDGET_REASON, out.getvalue())
        records = list(self.out.glob("admission-*/admission.json"))
        self.assertEqual(len(records), 1)
        record = json.loads(records[0].read_text(encoding="utf-8"))
        self.assertEqual((record["schema"], record["rejected"]), (A.ADMISSION_SCHEMA, ["FR-BATCH-2R@1"]))

    def test_an_invalid_spec_is_refused_with_exit_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["admit", "--spec", "no-such-spec", "--out", str(self.out)]), 2)
        self.assertEqual(list(self.out.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
