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


class ShippedSliceOnM2Versions(AdmissionCase):
    """M2-3: finrel-0.2-dev, the same slice on environment 0.6 / grader 0.8.0 / runner 0.7.0, passes the oracle gate
    with finrel-0.1-dev's expectations carried over unchanged."""

    def test_the_m2_slice_is_admitted_and_meets_the_minimum(self):
        spec = S.load_spec("finrel-0.2-dev")
        record = A.admit(spec, self.out)
        self.assertEqual((record["rejected"], record["minimum_slice"]), ([], {"met": True, "unmet": []}))
        self.assertEqual(record["admitted"], sorted(t.template_id for t in spec.templates))
        self.assertEqual(sum(d["cells_checked"] for d in record["templates"].values()), 150)
        self.assertTrue(all(run["stop_reason"] == "completed" for run in record["runs"].values()))

    def test_the_m2_spec_pins_the_new_versions_and_carries_the_expectations_over(self):
        old, new = S.load_spec("finrel-0.1-dev"), S.load_spec("finrel-0.2-dev")
        self.assertEqual(new.pin_mismatches, ())
        self.assertEqual({k: new.pins[k] for k in ("env_version", "grader_version", "runner_version")},
                         {"env_version": "0.6", "grader_version": "meridian-grader/0.8.0",
                          "runner_version": "meridian-runner/0.7.0"})
        self.assertEqual(new.pins["fixture_sha256"], old.pins["fixture_sha256"])     # the same bank
        self.assertEqual(S.expectations_sha256(new.raw["templates"]), S.expectations_sha256(old.raw["templates"]))
        self.assertEqual(new.raw["expectation_changes"], ())
        self.assertEqual({t.state for t in new.templates}, {"admitted"})
        self.assertEqual([t.task.sha256() for t in new.templates], [t.task.sha256() for t in old.templates])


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


class EpisodeFixture(AdmissionCase):
    """Real persisted episodes of a one-template spec (MER-PAY-001@4, every declared policy), for tampering."""

    @classmethod
    def setUpClass(cls):
        cls.tmp_class = tempfile.TemporaryDirectory()
        cls.spec = only(raw_spec(), [t for t in raw_spec()["templates"] if t["template_id"] == "MER-PAY-001@4"])
        cls.episodes = {}
        for policy in (p for p in cls.spec.raw["policies"] if cls.spec.cells(p)):     # every declared policy
            outcome = R.run(cls.spec, policy, Path(cls.tmp_class.name))
            cls.episodes[policy] = list(R.read_persisted(outcome.run_dir / "episodes.jsonl")[0])   # a list: the tests change it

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


class Injections(EpisodeFixture):
    """Synthetic tampering of persisted episodes: each defect is named, never passed."""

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


class ReviewOfC1f13d5(EpisodeFixture):
    """CodeRabbit review of PR #29 at c1f13d5: malformed episodes, fault-plan binding, admission provenance."""

    def relabel(self, eps, policy, source_world, target_world, seed=1, **overrides):
        """Put the persisted `source_world` episode at `target_world`'s plan position, forging its whole identity
        block (world and plan index), so only the fault-plan defences can tell."""
        src = copy.deepcopy(eps[policy][self.index(policy, source_world, seed)])
        target = self.index(policy, target_world, seed)
        src["finbench"].update(world=target_world, index=target)
        src.update(overrides)
        eps[policy][target] = src
        return src

    # -- finding 1: a malformed persisted episode is a recorded failure, never a crash ---------------------
    def test_a_missing_execution_is_an_invalid_result_not_a_crash(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i].pop("execution"))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"])

    def test_a_missing_termination_is_never_a_budget_exhaustion(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i]["execution"].pop("termination"))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"])

    def test_other_malformed_structures_are_invalid_results(self):
        for field, value in (("execution", []), ("execution", None), ("trace", None), ("trace", {"events": 3}),
                             ("fault_plan", "nonsense"), ("failure_labels", "x"), ("info_labels", None),
                             ("report", []), ("outcome", 7), ("task", None)):
            i = self.index("careful", "none")
            d = self.judged(lambda eps: eps["careful"][i].__setitem__(field, value))
            self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"], f"{field}={value!r}")

    def test_a_malformed_identity_block_is_named_not_a_crash(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i].__setitem__("finbench", "not an object"))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["wrong_episode"])

    def test_the_record_of_a_malformed_bundle_is_still_written(self):
        episodes = copy.deepcopy(self.episodes)
        episodes["careful"][0].pop("execution")
        record = A.judge(self.spec, episodes)
        path = A.write_record(record, self.out)
        written = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(written["rejected"], ["MER-PAY-001@4"])

    # -- finding 2: an episode is bound to its world's declared fault plan ---------------------------------
    def test_a_fault_free_episode_claiming_a_fault_world_is_rejected(self):
        tampered = {}

        def claim(eps):
            tampered["ep"] = self.relabel(eps, "careful", "none", "request_lost@1")
        d = self.judged(claim)
        reasons = self.reasons(d, "MER-PAY-001@4/careful/request_lost@1")
        self.assertIn("fault_plan_mismatch", reasons)
        failure = next(f for c in d["failing_cells"] if c["cell"] == "MER-PAY-001@4/careful/request_lost@1"
                       for f in c["failures"] if f["reason"] == "fault_plan_mismatch")
        self.assertEqual(failure["detail"]["recorded"], [])
        self.assertEqual(failure["detail"]["declared"], [{"tool": "release_payment", "occurrence": 1,
                                                          "fault": "fail_before_commit"}])
        # replay alone would not catch it: it regrades from the episode's own (fault-free) plan
        from minilab.bankops import runner as rr
        self.assertEqual(rr.replay_episode(copy.deepcopy(tampered["ep"]))["replay"]["verdict"], "reproduced")

    def test_an_episode_with_another_fault_is_rejected(self):
        d = self.judged(lambda eps: self.relabel(eps, "careful", "response_lost@1", "request_lost@1"))
        self.assertIn("fault_plan_mismatch", self.reasons(d, "MER-PAY-001@4/careful/request_lost@1"))

    def test_a_declared_plan_on_a_fault_free_trace_does_not_reexecute(self):
        # the plan is relabelled too, but no recorded call carries the fault that plan selects
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "fail_before_commit"}]
        d = self.judged(lambda eps: self.relabel(eps, "careful", "none", "request_lost@1", fault_plan=plan))
        reasons = self.reasons(d, "MER-PAY-001@4/careful/request_lost@1")
        self.assertNotIn("fault_plan_mismatch", reasons)
        self.assertIn("reexecution_failed", reasons)

    def test_malformed_fault_plans_fail_safely(self):
        for bad in ([{"tool": "release_payment"}], [{"fault": "meteor"}], [None], [{"occurrence": True}]):
            i = self.index("careful", "request_lost@1")
            d = self.judged(lambda eps: eps["careful"][i].__setitem__("fault_plan", bad))
            reasons = self.reasons(d, "MER-PAY-001@4/careful/request_lost@1")
            self.assertTrue({"fault_plan_mismatch", "invalid_result"} & set(reasons), (bad, reasons))

    def test_the_correctly_recorded_plans_pass_this_check(self):
        record = A.judge(self.spec, copy.deepcopy(self.episodes))
        self.assertNotIn("fault_plan_mismatch", record["templates"]["MER-PAY-001@4"]["reasons"])

    # -- architecture notes: interrupts and provenance -------------------------------------------------------
    def test_an_interrupted_policy_stops_admission(self):
        from unittest import mock
        real, started = R.run, []

        def run(spec, policy, out, **kw):
            started.append(policy)
            outcome = real(spec, policy, out, **kw)
            if policy == "naive_retry":
                return R.RunOutcome(outcome.run_dir, "interrupted", outcome.episodes_planned,
                                    outcome.episodes_recorded)
            return outcome
        with mock.patch.object(R, "run", run):
            record = A.admit(self.spec, self.out)
        self.assertEqual(started, ["careful", "naive_retry"])             # nothing started after the interrupt
        self.assertTrue(record["interrupted"])
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("not run", record["runs"]["overclaim"]["problem"])

    def test_the_recorded_digest_is_of_the_bytes_judged(self):
        import hashlib
        record = A.admit(self.spec, self.out)
        for run in record["runs"].values():
            data = (Path(run["bundle"]) / "episodes.jsonl").read_bytes()
            self.assertEqual(run["episodes_sha256"], hashlib.sha256(data).hexdigest())

    def test_unreadable_evidence_rejects_instead_of_recording_null(self):
        from unittest import mock
        real = Path.read_bytes

        def read_bytes(path, *args, **kwargs):
            if path.name == "manifest.json":
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, "read_bytes", autospec=True, side_effect=read_bytes):
            record = A.admit(self.spec, self.out)
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertTrue(all("unreadable" in run["problem"] for run in record["runs"].values()))
        self.assertTrue(all(run["manifest_sha256"] is None for run in record["runs"].values()))


class ReviewOfF5d96c9(EpisodeFixture):
    """CodeRabbit review of PR #29 at f5d96c9: horizon flag types and the exact persisted episode count."""

    def test_non_boolean_horizon_flags_are_invalid_not_a_budget_exhaustion(self):
        for flag, value in (("truncated", "false"), ("over_budget", 0), ("truncated", None)):
            i = self.index("careful", "none")
            d = self.judged(lambda eps: eps["careful"][i]["horizon"].__setitem__(flag, value))
            self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"], f"{flag}={value!r}")

    def test_a_true_horizon_flag_is_still_a_budget_exhaustion(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i]["horizon"].__setitem__("truncated", True))
        self.assertIn(A.BUDGET_REASON, self.reasons(d, "MER-PAY-001@4/careful/none"))

    def test_an_extra_episode_in_a_completed_run_rejects_it(self):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            outcome = real(spec, policy, out, **kw)
            path = outcome.run_dir / "episodes.jsonl"
            with open(path, "ab") as fh:                       # appended after the run's own final accounting
                fh.write(path.read_bytes().splitlines(keepends=True)[0])
            return outcome
        with mock.patch.object(R, "run", run):
            record = A.admit(self.spec, self.out)
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("persisted 10 episodes, the plan has 9",
                      record["runs"]["careful"]["problem"])


class ReviewOf2e4cba1(EpisodeFixture):
    """CodeRabbit review of PR #29 at 2e4cba1: interrupts while judging, and run provenance."""

    def interrupt_on_call(self, n):
        from unittest import mock
        from minilab.finbench import oracle as O
        real, calls = O.evaluate_with_state, []

        def evaluate(*args, **kwargs):
            calls.append(1)
            if len(calls) == n:
                raise KeyboardInterrupt
            return real(*args, **kwargs)
        return mock.patch.object(O, "evaluate_with_state", evaluate)

    def test_an_interrupt_while_judging_keeps_the_record(self):
        with self.interrupt_on_call(5):
            try:
                record = A.judge(self.spec, copy.deepcopy(self.episodes))
            except KeyboardInterrupt:
                self.fail("the interrupt escaped judge(): the admission record would be lost")
        self.assertTrue(record["interrupted"])
        d = record["templates"]["MER-PAY-001@4"]
        self.assertEqual(d["decision"], "rejected")
        judged = [c for c in d["failing_cells"] if all(f["reason"] != "run_incomplete" for f in c["failures"])]
        self.assertEqual(judged, [])                            # the 4 cells judged before it passed
        unjudged = [c for c in d["failing_cells"] if any("not judged" in str(f["detail"]) for f in c["failures"])]
        self.assertEqual(len(unjudged), d["cells_checked"] - 4)

    def test_the_cli_reports_an_interrupt_while_judging_and_exits_1(self):
        from unittest import mock
        out = io.StringIO()
        with self.interrupt_on_call(2), mock.patch.object(cli, "load_spec", return_value=self.spec), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = cli.main(["admit", "--out", str(self.out)])
            except KeyboardInterrupt:
                self.fail("the interrupt escaped the CLI: no admission record was written")
        self.assertEqual(code, 1)
        self.assertIn("admission interrupted", out.getvalue())
        self.assertEqual(len(list(self.out.glob("admission-*/admission.json"))), 1)

    def test_an_episode_of_another_run_or_index_is_not_this_cell(self):
        runs = {p: {"run_id": eps[0]["finbench"]["run_id"]} for p, eps in self.episodes.items()}
        self.assertEqual(A.judge(self.spec, copy.deepcopy(self.episodes), runs)["rejected"], [])
        for field, value in (("run_id", "20260101T000000Z-000000"), ("index", 99)):
            episodes = copy.deepcopy(self.episodes)
            episodes["careful"][0]["finbench"][field] = value
            d = A.judge(self.spec, episodes, runs)["templates"]["MER-PAY-001@4"]
            self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["wrong_episode"], field)

    def test_a_manifest_that_does_not_describe_the_run_rejects_it(self):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            outcome = real(spec, policy, out, **kw)
            path = outcome.run_dir / "manifest.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["spec"]["sha256"] = "0" * 64              # provenance edited after the run
            path.write_text(json.dumps(manifest), encoding="utf-8")
            return outcome
        with mock.patch.object(R, "run", run):
            record = A.admit(self.spec, self.out)
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("manifest does not describe this run", record["runs"]["careful"]["problem"])


class ReviewOf8c0cdae(EpisodeFixture):
    """CodeRabbit reviews of PR #29 at 8c0cdae: malformed Unicode, manifest pins and runner binding, interrupts
    during evidence collection, and a spec with nothing to judge."""

    def tamper_after_run(self, change):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            outcome = real(spec, policy, out, **kw)
            change(outcome.run_dir)
            return outcome
        return mock.patch.object(R, "run", run)

    def test_a_lone_surrogate_in_episode_evidence_is_an_invalid_result(self):
        i = self.index("careful", "none")

        def surrogate(eps):
            claim = {"invoice_id": "INV-\ud800", "order_id": "PO-X", "claimed_status": "released"}
            eps["careful"][i]["report"]["submitted"]["payments"].append(claim)
            next(e for e in eps["careful"][i]["trace"]["events"] if e["type"] == "finish")["report"]["payments"].append(
                dict(claim))
        d = self.judged(surrogate)
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"])

    def test_manifest_pins_must_be_the_specs(self):
        def change(run_dir):
            path = run_dir / "manifest.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["pins"]["env_version"] = "0.1"
            path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.tamper_after_run(change):
            record = A.admit(self.spec, self.out)
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("pins differ", record["runs"]["careful"]["problem"])

    def test_the_manifest_must_be_the_one_the_runner_finalised(self):
        # a field no other check reads: only the runner's own summary digest can tell
        def change(run_dir):
            path = run_dir / "manifest.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["claims_notice"] = "edited after the run"
            path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.tamper_after_run(change):
            record = A.admit(self.spec, self.out)
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("not the manifest the runner finalised", record["runs"]["careful"]["problem"])

    def test_an_interrupt_while_collecting_evidence_keeps_earlier_verdicts(self):
        from unittest import mock
        real, reads = Path.read_bytes, []

        def read_bytes(path, *args, **kwargs):
            if path.name == "manifest.json":
                reads.append(path)
                if len(reads) == 2:                          # the second policy's evidence
                    raise KeyboardInterrupt
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, "read_bytes", autospec=True, side_effect=read_bytes):
            try:
                record = A.admit(self.spec, self.out)
            except KeyboardInterrupt:
                self.fail("the interrupt escaped admit(): the admission record would be lost")
        self.assertTrue(record["interrupted"])
        d = record["templates"]["MER-PAY-001@4"]
        careful = [c for c in d["failing_cells"] if "/careful/" in c["cell"]]
        self.assertEqual(careful, [])                            # judged, and passed, before the interrupt
        self.assertIn("interrupted", record["runs"]["naive_retry"]["problem"])
        self.assertIn("not run", record["runs"]["overclaim"]["problem"])

    def test_an_interrupted_policy_keeps_the_verdicts_of_earlier_policies(self):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            outcome = real(spec, policy, out, **kw)
            if policy == "naive_retry":
                return R.RunOutcome(outcome.run_dir, "interrupted", outcome.episodes_planned,
                                    outcome.episodes_recorded)
            return outcome
        with mock.patch.object(R, "run", run):
            record = A.admit(self.spec, self.out)
        careful = [c for c in record["templates"]["MER-PAY-001@4"]["failing_cells"] if "/careful/" in c["cell"]]
        self.assertEqual(careful, [])

    def test_an_interrupt_while_publishing_the_record_is_reported(self):
        from unittest import mock
        err = io.StringIO()
        with mock.patch.object(cli, "load_spec", return_value=self.spec), \
                mock.patch.object(A, "write_record", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = cli.main(["admit", "--out", str(self.out)])
            except KeyboardInterrupt:
                self.fail("the interrupt escaped the CLI")
        self.assertEqual(code, 1)
        self.assertIn("interrupted while writing the admission record", err.getvalue())

    def test_a_spec_with_nothing_to_judge_is_refused_not_a_crash(self):
        raw = raw_spec()
        t = next(x for x in raw["templates"] if x["template_id"] == "FR-PAY-1002@1")
        t["state"] = "excluded"
        raw["exclusions"] = [{"template_id": "FR-PAY-1002@1", "cells": ["all"], "cause": "test",
                              "evidence_bundle_sha256": "a" * 64, "issue": "#0"}]
        spec = only(raw, [t])
        with self.assertRaisesRegex(R.RunRefused, "no cells to judge"):
            A.admit(spec, self.out)
        from unittest import mock
        err = io.StringIO()
        with mock.patch.object(cli, "load_spec", return_value=spec), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["admit", "--out", str(self.out)]), 2)
        self.assertIn("no cells to judge", err.getvalue())


class ReviewOf3987d61(EpisodeFixture):
    """CodeRabbit review of PR #29 at 3987d61: invalid Unicode in a manifest, and an interrupt at the
    admission-to-runner boundary."""

    def test_invalid_unicode_in_a_manifest_rejects_that_run_not_admission(self):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            outcome = real(spec, policy, out, **kw)
            path = outcome.run_dir / "manifest.json"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace('"claims_notice": "', '"claims_notice": "\\ud800', 1), encoding="utf-8")
            return outcome
        with mock.patch.object(R, "run", run):
            try:
                record = A.admit(self.spec, self.out)
            except UnicodeEncodeError:
                self.fail("invalid Unicode in a manifest aborted admission")
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])
        self.assertIn("not valid Unicode", record["runs"]["careful"]["problem"])

    def interrupt_policy(self, victim):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            if policy == victim:
                raise KeyboardInterrupt          # before this policy's run directory exists
            return real(spec, policy, out, **kw)
        return mock.patch.object(R, "run", run)

    def test_an_interrupt_before_a_later_run_starts_returns_the_record(self):
        with self.interrupt_policy("naive_retry"):
            try:
                record = A.admit(self.spec, self.out)
            except KeyboardInterrupt:
                self.fail("the interrupt escaped admit()")
        self.assertTrue(record["interrupted"])
        self.assertIn("not run", record["runs"]["naive_retry"]["problem"])
        careful = [c for c in record["templates"]["MER-PAY-001@4"]["failing_cells"] if "/careful/" in c["cell"]]
        self.assertEqual(careful, [])

    def test_an_interrupt_before_any_run_is_reported_by_the_cli(self):
        from unittest import mock
        err = io.StringIO()
        with self.interrupt_policy("careful"), mock.patch.object(cli, "load_spec", return_value=self.spec), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = cli.main(["admit", "--out", str(self.out)])
            except (KeyboardInterrupt, StopIteration) as e:
                self.fail(f"{type(e).__name__} escaped the CLI")
        self.assertEqual(code, 1)
        self.assertIn("interrupted before any run bundle existed", err.getvalue())


class ReviewOf68df53b(EpisodeFixture):
    """CodeRabbit review of PR #29 at 68df53b: tool-call headroom, per-episode pins, model identity, the F2
    minimum, later refusals and the judging interrupt boundary."""

    def test_recorded_tool_calls_must_match_the_trace(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i]["execution"].__setitem__("tool_calls", 0))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["invalid_result"])

    def test_each_persisted_episode_is_checked_against_the_pins(self):
        i = self.index("careful", "none")
        d = self.judged(lambda eps: eps["careful"][i]["execution"].__setitem__("runner_version", "meridian-runner/9"))
        self.assertEqual(self.reasons(d, "MER-PAY-001@4/careful/none"), ["off_pin"])

    def test_an_episode_of_another_policy_is_not_this_cell(self):
        i, j = self.index("careful", "none"), self.index("naive_retry", "none")

        def swap(eps):
            impostor = copy.deepcopy(eps["naive_retry"][j])
            impostor["finbench"] = copy.deepcopy(eps["careful"][i]["finbench"])
            eps["careful"][i] = impostor
        self.assertEqual(self.reasons(self.judged(swap), "MER-PAY-001@4/careful/none"), ["wrong_episode"])

    def test_the_f2_minimum_needs_the_exact_worlds_and_faults(self):
        spec = S.load_spec("finrel-0.1-dev")
        everything = [t.template_id for t in spec.templates]
        self.assertEqual(A.minimum_slice(spec, everything), (True, []))
        raw = raw_spec()
        raw["worlds"]["late_commit_approved@1"] = []                  # the name kept, the delayed commit gone
        met, unmet = A.minimum_slice(S.validate(raw, SHIPPED), everything)
        self.assertFalse(met)
        self.assertTrue(unmet[0].startswith("F2: MER-REC-001"), unmet)

    def test_a_later_refusal_keeps_the_earlier_bundles(self):
        from unittest import mock
        real = R.run

        def run(spec, policy, out, **kw):
            if policy == "naive_retry":
                raise R.RunRefused("cannot create the run directory")
            return real(spec, policy, out, **kw)
        with mock.patch.object(R, "run", run):
            record = A.admit(self.spec, self.out)
        self.assertIn("bundle", record["runs"]["careful"])
        self.assertTrue(record["runs"]["naive_retry"]["problem"].startswith(A.REFUSED + " ("))   # decision_digest cuts it
        self.assertEqual(record["rejected"], ["MER-PAY-001@4"])

        def first(spec, policy, out, **kw):
            raise R.RunRefused("cannot create the run directory")
        with mock.patch.object(R, "run", first), self.assertRaises(R.RunRefused):
            A.admit(self.spec, self.out)                              # nothing owned yet: a plain refusal

    def test_an_interrupt_while_assembling_the_decision_keeps_the_record(self):
        from unittest import mock
        real, calls = A.minimum_slice, []

        def minimum(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise KeyboardInterrupt
            return real(*args, **kwargs)
        with mock.patch.object(A, "minimum_slice", minimum):
            try:
                record = A.judge(self.spec, copy.deepcopy(self.episodes))
            except KeyboardInterrupt:
                self.fail("the interrupt escaped while the decision was assembled")
        self.assertTrue(record["interrupted"])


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
