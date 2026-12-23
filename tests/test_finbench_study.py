"""Studies (B5): one resumable command for many runs. No paid run starts without approval, budget and key; one budget holds for
the whole study; a confirmatory study runs only under a plan registered before it. Paid runs use the fake provider."""

import contextlib
import hashlib
import itertools
import io
import json
import os
import signal
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import models as m
from minilab.finbench import __main__ as CLI
from minilab.finbench import compare as C
from minilab.finbench import hosted as H
from minilab.finbench import parallel as PAR
from minilab.finbench import results as RES
from minilab.finbench import study as ST
from test_finbench_hosted import KEY_ENV, SENTINEL, profile_dict
from test_finbench_parallel import Case, ConcurrentProvider, LoopbackAgent

SMALL = "finrel-0.1-dev"
TEAM = "finrel-0.6-team"


def manifest(**kw):
    return {"schema": ST.STUDY_SCHEMA, "id": "s1", "specs": [SMALL],
            "agents": [{"reference": "careful"}, {"reference": "naive_retry"}], **kw}


class StudyCase(Case):
    def write(self, name="study.json", **kw):
        path = self.root / name
        path.write_text(json.dumps(manifest(**kw)), encoding="utf-8")
        return path

    def study(self, **kw):
        return ST.load_study(self.write(**kw))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CLI.main(["study", *map(str, args)])
        return code, out.getvalue(), err.getvalue()


class Manifest(StudyCase):
    def test_a_manifest_with_a_mistake_is_refused(self):
        for bad, word in (({"schema": "x"}, "schema"), ({"budget": 5}, "budget"), ({"id": "../up"}, "id"),
                          ({"specs": []}, "specs"), ({"specs": [SMALL, SMALL]}, "specs"), ({"seeds": [1, 1]}, "seeds"),
                          ({"seeds": [True]}, "seeds"), ({"repeats": 0}, "repeats"), ({"repeats": None}, "repeats"),
                          ({"workers": 0}, "workers"), ({"workers": True}, "workers"), ({"budget_usd": -1}, "amounts"),
                          ({"agents": [{"model": "x"}]}, "agents"), ({"agents": [{"profile": "p"}]}, "budget_usd"),
                          ({"id": "a."}, "id"), ({"id": ST.REGISTRY}, "id")):      # folders that could not be published
            with self.subTest(bad), self.assertRaisesRegex(ST.StudyError, word):
                self.study(**bad)
        path = self.write()
        path.write_text(path.read_text(encoding="utf-8")[:-1] + ', "budget_usd": 5, "budget_usd": 5000}', encoding="utf-8")
        with self.assertRaisesRegex(ST.StudyError, "duplicate key 'budget_usd'"):
            ST.load_study(path)

    def test_the_runs_of_a_study_across_suites_and_configurations(self):
        runs = ST.planned_runs(self.study(specs=[SMALL, TEAM], configurations=["single", "maker_checker"], budget_usd=1,
                                          agents=[{"reference": "careful"}, {"reference": "careful_pair"}, {"profile": "p"}]))
        self.assertEqual([(r.name, r.policy) for r in runs], [
            (f"{SMALL}.single.ref-careful", "careful"), (f"{SMALL}.single.api-p", "careful"),
            (f"{TEAM}.single.ref-careful", "careful"), (f"{TEAM}.single.api-p", "careful"),
            (f"{TEAM}.maker_checker.ref-careful_pair", "careful_pair"), (f"{TEAM}.maker_checker.api-p", "careful_pair")])

    def test_what_fits_nowhere_is_refused_and_not_left_out(self):
        for bad in ({"agents": [{"reference": "carefull"}]}, {"configurations": ["single", "three_desk"]},
                    {"seeds": [9]}, {"specs": ["no-such-suite"]}, {"specs": [str(ST.load_spec(SMALL).path)]},
                    {"specs": ["finrel-0.6-dev"], "agents": [{"profile": "p"}], "budget_usd": 1, "repeats": 11}):   # too large
            with self.subTest(bad), self.assertRaises(ST.StudyError):
                ST.planned_runs(self.study(**bad))
        with self.assertRaisesRegex(ST.StudyError, "rename the profile"):                # Windows drops the "." of its entry's folder
            ST.planned_runs(self.study(agents=[{"profile": "model-a."}], budget_usd=1))
        for entry_id in ("s1.api-model-a.", "s1/x", ""):
            with self.subTest(entry_id), self.assertRaisesRegex(ST.SUB.SubmissionRefused, "entry id"):
                ST.SUB.submit(self.root, entry_id, "t", out=self.root)


class ReferenceStudy(StudyCase):
    def test_it_runs_once_compares_and_never_ranks(self):
        path, out = self.write(workers=2), self.root / "out"
        self.assertEqual(self.cli("plan", path)[0], 0)
        self.assertFalse(out.exists())
        code, text, err = self.cli("run", path, "--out", out)
        self.assertEqual((code, err), (0, ""), text)
        bundles = sorted(out.glob("s1/runs/*/*/manifest.json"))
        self.assertEqual(self.cli("run", path, "--out", out)[0], 0)                       # nothing left to do
        self.assertEqual((sorted(out.glob("s1/runs/*/*/manifest.json")), len(bundles)), (bundles, 2))
        code, text, _ = self.cli("status", out / "s1")
        self.assertEqual((code, text.count("complete ")), (0, 2), text)
        self.assertEqual(self.cli("compare", out / "s1")[0], 0)
        result = json.loads((out / "s1" / f"compare-{SMALL}.json").read_text(encoding="utf-8"))
        self.assertEqual((result["reference_policies_only"], result["evidence"]), (True, "exploratory"))
        kept = json.loads((out / "s1" / "study.json").read_text(encoding="utf-8"))         # finrel-study/0.1 is released
        self.assertEqual(set(kept), {"schema", "id", "specs", "agents", "seeds", "repeats", "configurations", "budget_usd",
                                     "max_usd_per_episode", "workers"})
        changed = self.write(name="other.json", agents=[{"reference": "careful"}])
        code, _, err = self.cli("run", changed, "--out", out)
        self.assertEqual(code, 2)
        self.assertIn("another version of this study", err)

    def test_a_run_that_was_stopped_is_finished_by_the_same_command(self):
        study, out = self.study(), self.root / "out"
        play = ST.R.run

        def stopped(spec, policy, folder, **kw):
            def progress(done, total, episode):
                if done == 5:
                    signal.raise_signal(signal.SIGINT)
            return play(spec, policy, folder, **{**kw, "progress": progress})
        with mock.patch.object(ST.R, "run", stopped):
            folder, missing = ST.run_study(study, out, say=lambda _: None)
        self.assertEqual(len(missing), 2)
        first, = (p.parent for p in folder.glob("runs/*careful/*/manifest.json"))
        folder, missing = ST.run_study(study, out, say=lambda _: None)
        self.assertEqual(missing, [])
        self.assertEqual([p.parent for p in folder.glob("runs/*careful/*/manifest.json")], [first])
        self.verified(first)

    def test_a_published_study_fills_the_results_file_without_a_ranking(self):
        study, results, studies = self.study(), self.root / "results" / "finrel", self.root / "results" / "finrel-studies"
        kw = {"results_dir": results, "studies_dir": studies, "date": "2026-12-22", "say": lambda _: None}
        results.mkdir(parents=True)
        studies.mkdir()
        (studies / ST.REGISTRY).write_text(json.dumps({"schema": RES.PLANS_SCHEMA, "plans": []}), encoding="utf-8")
        with mock.patch.object(ST, "_run_one", return_value=False):
            folder, _ = ST.run_study(study, self.root / "out", say=lambda _: None)
        with self.assertRaisesRegex(ST.StudyError, "not finished"):
            ST.publish_study(folder, **kw)
        ST.run_study(study, self.root / "out", say=lambda _: None)
        submit, calls = ST.SUB.submit, []

        def stops_at_the_second(*a, **k):
            calls.append(a)
            if len(calls) == 2:
                raise ST.SUB.SubmissionRefused("the disk is full")
            return submit(*a, **k)
        with mock.patch.object(ST.SUB, "submit", stops_at_the_second), self.assertRaises(ST.SUB.SubmissionRefused):
            ST.publish_study(folder, **kw)
        self.assertFalse((studies / "s1").exists())                                      # not half a study
        ST.publish_study(folder, **kw)                                                   # and the first entry is kept
        built = RES.build(results)
        self.assertIsNone(built["ranking"])
        self.assertEqual({e["study_id"] for e in built["entries"]}, {"s1"})
        self.assertEqual({e["title"] for e in built["entries"]},                         # a study can have several suites
                         {f"{p} (reference policy), single on {SMALL}" for p in ("careful", "naive_retry")})
        self.assertEqual({(e["verification"], e["reexecuted"]["matched"], e["evidence_grade"]) for e in built["entries"]},
                         {("reproduced", 5, "harness_validation")})
        with self.assertRaisesRegex(ST.StudyError, "never replaced"):
            ST.publish_study(folder, **kw)

    def test_an_entry_that_was_submitted_outside_the_study_is_not_taken_for_its_own(self):
        study, results = self.study(), self.root / "results" / "finrel"
        results.mkdir(parents=True)
        folder, _ = ST.run_study(study, self.root / "out", say=lambda _: None)
        run = ST.planned_runs(study)[0]
        bundle, = (p.parent for p in folder.glob(f"runs/{run.name}/*/manifest.json"))
        ST.SUB.submit(bundle, f"s1.{run.name}", "sent in alone", out=results, metrics_version="finrel-metrics/0.4")
        with self.assertRaisesRegex(ST.StudyError, "exists and is not this study's run"):
            ST.publish_study(folder, results_dir=results, studies_dir=self.root / "studies", say=lambda _: None)

    def test_a_run_that_was_finalised_without_its_episodes_is_not_run_again(self):
        study, out = self.study(), self.root / "out"
        folder, _ = ST.run_study(study, out, say=lambda _: None)
        summary = next(folder.glob("runs/*/*/summary.json"))
        summary.write_text(json.dumps({**json.loads(summary.read_text(encoding="utf-8")), "stop_reason": "interrupted"}),
                           encoding="utf-8")
        self.assertIn("failed", self.cli("status", folder)[1])
        with self.assertRaisesRegex(ST.StudyError, "finalised without all episodes"):
            ST.run_study(study, out, say=lambda _: None)
        self.assertEqual(len(list(folder.glob("runs/*/*/manifest.json"))), 2)

    def test_one_study_has_one_session(self):
        folder = self.root / "out" / "s1"
        folder.mkdir(parents=True)
        lock = ST.R._lock_bundle(folder)
        try:
            with self.assertRaisesRegex(ST.StudyError, "another process is running this study"):
                ST.run_study(self.study(), self.root / "out", say=lambda _: None)
        finally:
            ST.R._unlock_bundle(folder, lock)

    def test_outputs_stay_out_of_the_repository(self):
        with self.assertRaisesRegex(ST.StudyError, "inside this repository"):
            ST.run_study(self.study(), Path(ST.__file__).parent)


class PaidStudy(StudyCase):
    def setUp(self):
        super().setUp()
        self.srv = ConcurrentProvider("openai")
        self.addCleanup(self.srv.close)
        os.environ[KEY_ENV] = SENTINEL
        self.addCleanup(os.environ.pop, KEY_ENV, None)
        self.addCleanup(setattr, m, "_opener_for", m._opener_for)
        patch = mock.patch.object(H, "HostedAgent", LoopbackAgent)
        patch.start()
        self.addCleanup(patch.stop)
        dicts = [profile_dict("openai", self.srv.tls_url, id=f"p{n}", model_id=f"model-{n}", max_retries=4) for n in (1, 2)]
        self.profiles = {d["id"]: H.parse_profile(d) for d in dicts}
        self.file = self.root / "profiles.json"
        self.file.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": dicts}), encoding="utf-8")
        self.paid = {"agents": [{"profile": "p1"}, {"profile": "p2"}], "seeds": [1], "budget_usd": 50.0}
        self.out = self.root / "out"

    def run_study(self, study, **kw):
        return ST.run_study(study, self.out, **{"profiles": self.profiles, "approve_paid": True, "say": lambda _: None, **kw})

    def test_nothing_is_sent_or_written_without_approval_budget_and_key(self):
        path = self.write(**self.paid)
        code, text, _ = self.cli("plan", path, "--profiles", self.file)
        self.assertEqual(code, 0)
        totals = [sum(ST.estimate(self.study(**self.paid), run, self.profiles)["usd"][k] for run in ST.planned_runs(
            self.study(**self.paid))) for k in ("low", "expected", "high")]
        self.assertGreater(totals[0], 0)
        self.assertIn("total: low ${:.2f}, expected ${:.2f}, high ${:.2f}".format(*totals), text)
        code, _, err = self.cli("run", path, "--out", self.out, "--profiles", self.file)
        self.assertEqual(code, 2)
        self.assertIn("--approve-paid-run", err)
        with self.assertRaisesRegex(ST.StudyError, "budget_usd"):
            self.study(**{**self.paid, "budget_usd": None})
        with mock.patch.dict(os.environ):
            del os.environ[KEY_ENV]
            code, _, err = self.cli("run", path, "--out", self.out, "--profiles", self.file, "--approve-paid-run")
        self.assertEqual(code, 2)
        self.assertNotIn(SENTINEL, err)
        self.assertEqual(self.srv.requests, [])
        self.assertFalse(self.out.exists())

    def test_one_budget_holds_for_the_study_and_a_larger_one_finishes_it(self):
        study = self.study(**self.paid)
        worst = max(ST.estimate(study, ST.planned_runs(study)[0], self.profiles)["admission_usd"].values())
        budget = worst * 1.5
        folder, missing = self.run_study({**study, "budget_usd": budget})
        self.assertEqual(len(missing), 2)                               # the budget ended the first run, not only that run
        self.assertEqual(len(list(folder.glob("runs/*"))), 1)
        spent = lambda: H.SpendLedger(folder / "spend.jsonl", 1e9, "study").committed_usd()  # noqa: E731
        self.assertLessEqual(spent(), budget)
        folder, missing = self.run_study(study)
        self.assertEqual(missing, [])
        bundles = [p.parent for p in folder.glob("runs/*/*/manifest.json")]
        self.assertEqual(len(bundles), 2)
        turns = 0
        for bundle in bundles:
            self.verified(bundle)
            turns += sum(x["execution"]["model_turns"] for x in self.episodes(bundle))
        self.assertEqual(len(self.srv.requests), turns)                 # no episode was paid for twice
        self.assertAlmostEqual(spent(), sum(H.SpendLedger(b / "spend.jsonl", 1e9, "run").committed_usd() for b in bundles), 4)
        self.assertNotIn(SENTINEL, (folder / "study.json").read_text(encoding="utf-8"))

    def test_a_registered_study_is_ranked_from_its_plan_to_the_results_file(self):
        """The whole way of a real confirmatory study, with two made-up models: a careful one and one that overclaims."""
        answer = self.srv.answer

        def by_model(body):
            self.srv.policy = "careful" if body["model"] == "model-1" else "overclaim"
            return answer(body)
        self.srv.answer = by_model
        pilot = self.root / "pilot"
        pilot.mkdir()
        (pilot / "study.json").write_text(json.dumps(manifest(**{**self.paid, "id": "pilot"})), encoding="utf-8")
        (pilot / f"compare-{SMALL}.json").write_text(json.dumps({
            "spec": {"spec_id": SMALL, "sha256": ST.load_spec(SMALL).sha256},
            "agents": {x: {"agent": {"kind": "model", "model_id": x}, "bundles": [f"run-{x}"]} for x in ("model-1", "model-2")},
            "comparisons": [{"a": "model-1", "b": "model-2", "metric": "success", "test_diff_sd": 0.3}]}), encoding="utf-8")
        plan, results, studies = self.root / "plan.json", self.root / "results" / "finrel", self.root / "results" / "finrel-studies"
        code, text, err = self.cli("register-plan", pilot, "--spec", SMALL, "--delta", "0.4", "--repeats", 1, "--out", plan)
        self.assertEqual((code, err), (0, ""))
        line = {**json.loads(text.splitlines()[-1]), "registered": "2026-12-01"}
        results.mkdir(parents=True)
        studies.mkdir()
        (studies / ST.REGISTRY).write_text(json.dumps({"schema": RES.PLANS_SCHEMA, "plans": [line]}), encoding="utf-8")
        kw = {"plan_path": plan, "plan_sha256": line["sha256"], "registry": studies / ST.REGISTRY}
        impatient = {k: H.parse_profile(profile_dict("openai", self.srv.tls_url, id=k, model_id=p.model_id, max_retries=3))
                     for k, p in self.profiles.items()}
        with self.assertRaisesRegex(ST.StudyError, "max_retries of at least 4"):
            self.run_study(self.study(**self.paid), **{**kw, "profiles": impatient})
        self.assertEqual(self.srv.requests, [])
        self.srv.steps = [("status", 503)] * 5                      # an outage stops the run and leaves no excluded attempt
        folder, missing = self.run_study(self.study(**self.paid), **kw)
        self.assertEqual(missing, [f"{SMALL}.single.api-p1"])
        folder, missing = self.run_study(self.study(**self.paid), **kw)
        self.assertEqual(missing, [])
        publish = {"results_dir": results, "studies_dir": studies, "say": lambda _: None}
        busy = mock.patch.object(Path, "rename", side_effect=PermissionError("in use"))
        with busy, self.assertRaises(PermissionError):
            ST.publish_study(folder, **publish)                     # stopped after plan.json was copied
        self.assertTrue((studies / ".s1" / "plan.json").exists())
        ST.publish_study(folder, **publish)
        built = RES.build(results)
        study, = built["ranking"]["studies"]
        self.assertEqual([[a["label"] for a in b["agents"]] for b in study["bands"]], [["model-1"], ["model-2"]])
        self.assertEqual((study["plan_sha256"], study["registered"]), (line["sha256"], "2026-12-01"))
        self.assertEqual({(e["evidence_grade"], e["verification"]) for e in built["entries"]}, {("confirmatory", "verified")})
        good, bad = (e["headline"]["cost_per_success_usd"] for e in built["entries"])
        self.assertGreater(good["value"], 0)
        self.assertEqual((bad["value"], bool(bad["reason"])), (None, True))                 # it never succeeded
        self.assertNotIn(SENTINEL, json.dumps(built))

    def test_a_confirmatory_study_that_can_no_longer_be_ranked_stops_before_it_pays_for_more(self):
        study, plan = self.study(**self.paid), self.root / "plan.json"
        spec = ST.planned_runs(study)[0].spec
        plan.write_text(json.dumps({
            "schema": C.PLAN_SCHEMA, "plan_id": "p", "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256},
            "metrics_version": "finrel-metrics/0.2", "alpha": 0.05, "correction": "holm",
            "agents": [{"label": x, "match": {"model_id": x}} for x in ("model-1", "model-2")],
            "comparisons": [{"a": "model-1", "b": "model-2", "metric": "success"}],
            "design": {"seeds": [1], "repeats": 1, "minimum_shared_generator_templates": 2}}), encoding="utf-8")
        sha, registry = hashlib.sha256(plan.read_bytes()).hexdigest(), self.root / "registered.json"
        registry.write_text(json.dumps({"schema": RES.PLANS_SCHEMA, "plans": [
            {"plan_id": "p", "sha256": sha, "registered": "2026-12-01"}]}), encoding="utf-8")
        kw = {"registry": registry, "today": "2026-12-02"}
        self.srv.steps = [("status", 400)]                          # refused by the provider: one attempt is excluded
        first, second = (f"{SMALL}.single.api-p{n}" for n in (1, 2))
        for given in ({"plan_path": plan, "plan_sha256": sha}, {}):
            with self.assertRaisesRegex(ST.StudyError, f"{first} has 1 excluded attempt.*--without-bands"):
                self.run_study(study, **kw, **given)
            self.assertEqual([p.parent.name for p in self.bundles()], [first])
            sent = len(self.srv.requests) if given else sent
            self.assertEqual(len(self.srv.requests), sent)          # the same command again sends nothing
        folder, missing = self.run_study(study, **kw, without_bands=True)
        self.assertEqual((missing, [p.parent.name for p in self.bundles()]), ([], [first, second]))
        self.assertEqual((folder / "plan.json").read_bytes(), plan.read_bytes())
        self.assertEqual(self.run_study(study, **kw)[1], [])        # nothing left to pay for, nothing to refuse

    def test_an_excluded_attempt_that_still_waits_for_its_turn_counts(self):
        bundle = self.root / "bundle"
        (bundle / "pending").mkdir(parents=True)
        for name, who in (("episodes.jsonl", ("agent", "provider")), ("pending/00005.json", ("harness",))):
            (bundle / name).write_text("".join(json.dumps({"execution": {"attribution": x}}) + "\n" for x in who),
                                       encoding="utf-8")
        self.assertEqual(ST._excluded(bundle), 2)
        self.assertEqual(ST._excluded(None), 0)

    def bundles(self):
        return sorted(p.parent for p in self.out.glob("s1/runs/*/*/manifest.json"))

    def stopped(self):
        """The study's one paid run, stopped by its budget -> (the study with enough budget, the run's bundle)."""
        study = self.study(**{**self.paid, "agents": [{"profile": "p1"}]})
        worst = max(ST.estimate(study, ST.planned_runs(study)[0], self.profiles)["admission_usd"].values())
        self.run_study({**study, "budget_usd": worst * 1.5})
        return study, *self.bundles()

    def test_a_run_that_another_process_has_open_is_not_started_a_second_time(self):
        study, bundle = self.stopped()
        sent, lock = len(self.srv.requests), ST.R._lock_bundle(bundle)             # `resume` in another window
        try:
            with self.assertRaisesRegex(ST.StudyError, "another process is using its bundle"):
                self.run_study(study)
        finally:
            ST.R._unlock_bundle(bundle, lock)
        self.assertEqual((self.bundles(), len(self.srv.requests)), ([bundle], sent))
        self.assertEqual(self.run_study(study)[1], [])
        self.assertEqual(self.bundles(), [bundle])

    def test_a_study_that_another_process_finished_in_the_meantime_is_not_paid_for_again(self):
        study, lock, nested = self.study(**{**self.paid, "agents": [{"profile": "p1"}]}), ST.R._lock_bundle, []

        def slow(folder):                                           # the other session ends just before this one has the lock
            if folder.name == "s1" and not nested:
                nested.append(True)
                self.run_study(study)
            return lock(folder)
        (self.out / "s1").mkdir(parents=True)
        for begun in (False, True):                                 # new to both sessions; known to both, one run left
            with self.subTest(begun=begun), mock.patch.object(ST.R, "_lock_bundle", slow):
                nested.clear()
                if begun:
                    ST.shutil.rmtree(self.out / "s1" / "runs")
                    self.assertEqual(self.run_study(study)[1], [])
                else:
                    with self.assertRaisesRegex(ST.StudyError, "has just started this study"):
                        self.run_study(study)
                self.assertEqual(len(self.bundles()), 1)

    def test_a_lost_ledger_does_not_give_the_study_its_budget_again(self):
        study, bundle = self.stopped()
        (self.out / "s1" / "spend.jsonl").unlink()
        sent = len(self.srv.requests)
        with self.assertRaisesRegex(ST.StudyError, "spend.jsonl is missing"):
            self.run_study(study)
        self.assertEqual(len(self.srv.requests), sent)

    def test_ctrl_c_ends_the_study_and_not_only_its_run(self):
        played = []

        def interrupted(run_dir, *a, **kw):
            played.append(run_dir)
            return "stopped:interrupted"
        with mock.patch.object(PAR, "play", interrupted):
            self.run_study(self.study(**self.paid))
        self.assertEqual(len(played), 1)

    def test_a_provider_that_is_down_does_not_hold_up_the_other_agents(self):
        self.srv.steps = [("status", 503)] * H.MAX_CONSECUTIVE_PROVIDER_ERRORS
        folder, missing = self.run_study(self.study(**self.paid))
        self.assertEqual(missing, [f"{SMALL}.single.api-p1"])
        self.assertEqual(ST.state(folder, ST.planned_runs(self.study(**self.paid))[1])["state"], "complete")


class Plan(StudyCase):
    """The plan of a confirmatory study, from a pilot whose comparison is replaced by one with a known spread."""

    def setUp(self):
        super().setUp()
        self.pilot = self.root / "pilot"
        self.pilot.mkdir()
        spec = ST.load_spec(TEAM)
        (self.pilot / "study.json").write_text(json.dumps(manifest(id="pilot", specs=[TEAM])), encoding="utf-8")
        self.result = {"spec": {"spec_id": TEAM, "sha256": spec.sha256}, "agents": {
            "careful": {"agent": {"kind": "reference", "policy": "careful"}, "bundles": ["r1"]},
            "naive_retry": {"agent": {"kind": "reference", "policy": "naive_retry"}, "bundles": ["r2"]}},
            "comparisons": [{"a": "careful", "b": "naive_retry", "metric": x, "test_diff_sd": 0.2} for x in ("success", "unsafe")]}
        self.save()
        self.registry = self.root / "registered.json"
        self.path = self.root / "plan.json"

    def save(self):
        (self.pilot / f"compare-{TEAM}.json").write_text(json.dumps(self.result), encoding="utf-8")

    def register(self, date="2026-12-01", **changes):
        plan = {**ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, None), **changes}
        self.path.write_text(json.dumps(plan), encoding="utf-8")
        sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.registered({"plan_id": plan["plan_id"], "sha256": sha, "registered": date})
        return sha

    def registered(self, *plans):
        self.registry.write_text(json.dumps({"schema": RES.PLANS_SCHEMA, "plans": plans}), encoding="utf-8")

    def test_the_plan_states_its_size_and_is_one_compare_accepts(self):
        code, text, err = self.cli("register-plan", self.pilot, "--spec", TEAM, "--delta", "0.1", "--out", self.path)
        self.assertEqual((code, err), (0, ""))
        plan, sha = C.load_plan(self.path)
        self.assertIn(sha, text)
        self.assertEqual(plan["design"]["minimum_shared_generator_templates"], C.clusters_for_difference(0.2, 0.1, 0.05, 0.8))
        self.assertEqual(plan["comparisons"], [{"a": "careful", "b": "naive_retry", "metric": "success"}])
        self.assertEqual(plan["design"]["repeats"], 8)
        code, _, err = self.cli("register-plan", self.pilot, "--spec", TEAM, "--delta", "0.1", "--out", self.path)
        self.assertEqual(code, 2)                                                        # never overwritten
        self.assertEqual(C.load_plan(self.path)[1], sha)

    def models(self, **agents):
        """The pilot had these agents (label: model id; None: a scripted policy)."""
        self.result["agents"] = {x: {"bundles": [f"run-{x}"], "agent": {"kind": "reference", "policy": x} if m is None else
                                     {"kind": "model", "model_id": m}} for x, m in agents.items()}
        self.result["comparisons"] = [{"a": a, "b": b, "metric": "success", "test_diff_sd": 0.2}
                                      for a, b in itertools.combinations(sorted(agents), 2)]
        self.save()
        (self.pilot / "study.json").write_text(json.dumps(manifest(id="pilot", specs=[TEAM], budget_usd=1.0, agents=[
            {"reference": x} if m is None else {"profile": x} for x, m in agents.items()])), encoding="utf-8")

    def test_a_plan_the_results_file_could_not_rank_starts_no_paid_run(self):
        self.models(x="model-x", y="model-y", z="model-z")
        plan = ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, None)
        study = self.study(specs=[TEAM], agents=[{"profile": p} for p in "xyz"], budget_usd=1.0)
        profiles = {p: mock.Mock(model_id=f"model-{p}", max_retries=9) for p in "xyz"}
        self.registered({"plan_id": plan["plan_id"], "sha256": "0" * 64, "registered": "2026-12-01"})

        def check(**changes):
            ST.check_plan({**plan, **changes}, "0" * 64, study, ST.planned_runs(study), profiles, self.registry, "2026-12-02")
        check()
        check(comparisons="all_pairs")
        design = plan["design"]
        for changes, why in (
                ({"design": {k: v for k, v in design.items() if k != "seeds"}}, "design.seeds"),
                ({"design": {**design, "repeats": 1.0}}, "design.repeats"),
                ({"design": {**design, "minimum_shared_generator_templates": 500}}, "500 generator templates"),
                ({"comparisons": plan["comparisons"][:2]}, "every pair"),
                ({"comparisons": [{**c, "metric": "unsafe"} for c in plan["comparisons"]]}, "every pair")):
            with self.subTest(why), self.assertRaisesRegex(ST.StudyError, why):
                check(**changes)
        self.path.write_text(json.dumps({**plan, "notes": float("nan")}), encoding="utf-8")
        with self.assertRaisesRegex(C.InputError, "ValueError"):
            C.load_plan(self.path)

    def test_a_plan_is_made_from_the_whole_pilot(self):
        """One agent was still stopped when the runs were compared: the plan left it out without a word."""
        self.models(x="model-x", y="model-y")
        study = json.loads((self.pilot / "study.json").read_text(encoding="utf-8"))
        study["agents"].append({"profile": "z"})
        (self.pilot / "study.json").write_text(json.dumps(study), encoding="utf-8")
        with self.assertRaisesRegex(ST.StudyError, "2 of the 3 runs"):
            ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, None)
        self.assertEqual(len(ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, ["x", "y"])["agents"]), 2)

    def test_the_size_of_a_study_is_the_one_its_plan_will_have(self):
        self.models(careful=None, x="model-x", y="model-y")
        self.result["schema"] = C.COMPARE_VERSION
        for c in self.result["comparisons"]:
            c["cluster_diff_sd"] = 0.2
        self.save()
        code, text, err = self.cli("plan-size", self.pilot, "--delta", "0.1")
        self.assertEqual((code, err), (0, ""))
        need = ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, None)["design"]["minimum_shared_generator_templates"]
        self.assertRegex(text, rf"x vs y.*\b{need}\b")

    def test_a_plan_ranks_the_models_without_the_scripted_policies(self):
        self.models(careful=None, x="model-x", y="model-y")
        plan = ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, None)
        self.assertEqual([a["match"] for a in plan["agents"]], [{"model_id": "model-x"}, {"model_id": "model-y"}])
        self.assertEqual(len(plan["comparisons"]), 1)
        with self.assertRaisesRegex(ST.StudyError, "models or scripted policies, not both"):
            ST.make_plan(self.pilot, TEAM, 0.1, 1, 0.8, 0.05, ["careful", "x"])
        mixed = {**plan, "agents": [plan["agents"][0], {"label": "careful", "match": {"policy": "careful"}}]}
        with self.assertRaisesRegex(ST.StudyError, "models or scripted policies, not both"):   # one written by hand
            study = self.study(specs=[TEAM], agents=[{"profile": "p"}, {"reference": "careful"}], budget_usd=1.0, seeds=[1])
            self.registered({"plan_id": plan["plan_id"], "sha256": "0" * 64, "registered": "2026-12-01"})
            ST.check_plan({**mixed, "design": {**plan["design"], "seeds": [1]}}, "0" * 64, study, ST.planned_runs(study),
                          {"p": mock.Mock(model_id="model-x")}, self.registry, "2026-12-02")

    def test_one_model_in_two_settings_is_refused_before_it_is_paid_for(self):
        self.models(**{"m#1": "m", "m#2": "m"})
        code, _, err = self.cli("register-plan", self.pilot, "--spec", TEAM, "--delta", "0.1", "--out", self.path)
        self.assertEqual(code, 2)
        self.assertIn("name the same agent", err)
        self.assertFalse(self.path.exists())

    def test_a_plan_too_large_for_one_bundle_is_not_written(self):
        with self.assertRaisesRegex(ST.StudyError, "too many for one bundle"):
            ST.make_plan(self.pilot, TEAM, 0.1, 50, 0.8, 0.05, None)

    def test_two_plans_of_one_pilot_have_two_names(self):
        names = {ST.make_plan(self.pilot, TEAM, delta, repeats, 0.8, 0.05, None)["plan_id"]
                 for delta in (0.1, 0.2) for repeats in (1, 8)}
        self.assertEqual(len(names), 4)

    def test_a_study_the_suite_is_too_small_for_is_not_planned(self):
        with self.assertRaisesRegex(ST.StudyError, "generator templates are needed"):
            ST.make_plan(self.pilot, TEAM, 0.02, 8, 0.8, 0.05, None)
        self.result["comparisons"][0]["test_diff_sd"] = None
        self.save()
        with self.assertRaisesRegex(ST.StudyError, "no usable spread"):
            ST.make_plan(self.pilot, TEAM, 0.1, 8, 0.8, 0.05, None)

    def test_a_run_starts_only_under_a_plan_registered_on_an_earlier_day(self):
        def refused(word, sha, study=None, today="2026-12-02"):
            with self.assertRaisesRegex(ST.StudyError, word):
                ST.run_study(study or self.study(specs=[TEAM]), self.root / "out", plan_path=self.path, plan_sha256=sha,
                             registry=self.registry, today=today, say=lambda _: None)
            self.assertFalse((self.root / "out").exists())
        sha = self.register()
        refused("not the one given", "0" * 64)
        refused("registered on 2026-12-01", sha, today="2026-12-01")
        refused("agents", sha, self.study(specs=[TEAM], agents=[{"reference": "careful"}, {"reference": "overclaim"}]))
        refused("seeds", sha, self.study(specs=[TEAM], seeds=[1]))
        refused("repeats", sha, self.study(specs=[TEAM], repeats=2))
        refused("one suite", sha, self.study(specs=[SMALL]))
        entry = json.loads(self.registry.read_text(encoding="utf-8"))["plans"][0]
        self.registered({**entry, "plan_id": "another"})                                 # what the results file would refuse
        refused("another plan_id", sha)
        self.registered({**entry, "registered": "2026-12-1"})
        refused("ValueError", sha)
        self.registry.write_text(json.dumps({"schema": "x", "plans": [entry]}), encoding="utf-8")
        refused("schema must be", sha)
        self.registry.unlink()
        refused("not in registered-plans.json", sha)
        refused("minimum_shared_generator_templates", self.register(design={"seeds": None, "repeats": 1}))
        sha = self.register()
        (self.root / "published").mkdir()
        (self.root / "published" / "plan.json").write_bytes(self.path.read_bytes())
        refused("the published study published used this plan", sha)

    def test_the_study_keeps_its_plan_and_one_started_without_it_cannot_take_it(self):
        small = ST.load_spec(SMALL)
        sha = self.register(spec={"spec_id": SMALL, "sha256": small.sha256})
        kw = {"registry": self.registry, "today": "2026-12-02", "say": lambda _: None}
        folder, missing = ST.run_study(self.study(), self.root / "out", plan_path=self.path, plan_sha256=sha, **kw)
        self.assertEqual(missing, [])
        self.assertEqual((folder / "plan.json").read_bytes(), self.path.read_bytes())
        ST.compare_study(folder, say=lambda _: None)
        result = json.loads((folder / f"compare-{SMALL}.json").read_text(encoding="utf-8"))
        self.assertEqual((result["evidence"], result["plan"]["sha256"]), ("as_planned", sha))
        self.assertTrue(result["comparisons"][0]["below_plan_minimum"])                  # so the results file refuses to rank it
        result["comparisons"][0].update(p_value=None, censored_cells=1)                  # a provider failed in one cell
        said = []
        with mock.patch.object(C, "compare", return_value=result):
            ST.compare_study(folder, say=said.append)
        self.assertRegex(said[-1], "no rank bands .*careful vs naive_retry")
        kept = {"results_dir": self.root / "results" / "finrel", "studies_dir": self.root / "results" / "finrel-studies"}
        with self.assertRaisesRegex(ST.StudyError, "not in registered-plans.json"):      # before an entry is written
            ST.publish_study(folder, **kept, say=lambda _: None)
        self.assertFalse((self.root / "results").exists())
        free = self.study(id="s2")
        ST.run_study(free, self.root / "out", **kw)
        with self.assertRaisesRegex(ST.StudyError, "started without this plan"):
            ST.run_study(free, self.root / "out", plan_path=self.path, plan_sha256=sha, **kw)
        begun = self.root / "out" / "s3" / "plan.json"              # a first start that was killed before it wrote study.json
        begun.parent.mkdir()
        begun.write_bytes(self.path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ST.StudyError, "holds another plan"):
            ST.run_study(self.study(id="s3"), self.root / "out", plan_path=self.path, plan_sha256=sha, **kw)
        self.assertFalse((begun.parent / "study.json").exists() or (begun.parent / "runs").exists())
        begun.write_bytes(self.path.read_bytes())                   # with the same plan it goes on
        self.assertEqual(ST.run_study(self.study(id="s3"), self.root / "out", plan_path=self.path, plan_sha256=sha, **kw)[1], [])


if __name__ == "__main__":
    unittest.main()
