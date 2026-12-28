"""`finbench run`: complete bundles for every reference policy, written outside the repository; refusal (with
nothing written) on pin mismatch, undeclared policy or an output inside the repo; recorded early stops;
reproducibility with a fixed clock; and no code path to a model adapter. No model, no network."""

import ast
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import __main__ as cli
from minilab.finbench import run as R
from minilab.finbench import spec as S

PACKAGE = Path(R.__file__).parent


def bundle(run_dir):
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    path = run_dir / "episodes.jsonl"
    episodes = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    return manifest, episodes, summary


class RunCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.spec = S.load_spec("finrel-0.1-dev")

    def tearDown(self):
        self.tmp.cleanup()


class Bundles(RunCase):
    def test_the_oracle_bundle_is_complete_and_records_its_provenance(self):
        outcome = R.run(self.spec, "careful", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_planned, outcome.episodes_recorded),
                         ("completed", 96, 96))
        manifest, episodes, summary = bundle(outcome.run_dir)
        self.assertEqual(manifest["schema"], "finbench-run/0.1")
        self.assertEqual(manifest["spec"]["sha256"], self.spec.sha256)
        self.assertEqual(manifest["pins"], self.spec.pins)
        self.assertEqual(manifest["benchmark_version"], "finrel/0.1-dev")
        self.assertEqual(manifest["agent"]["kind"], "reference")
        self.assertEqual(manifest["agent"]["code_sha256"], R.agent_code_sha256())
        self.assertIn("not language models", manifest["claims_notice"])
        self.assertEqual(manifest["model_config"]["kind"], "reference")
        self.assertEqual([(p["template_id"], p["world"], p["seed"]) for p in manifest["plan"]],
                         [(c.template_id, c.world, c.seed) for c in self.spec.cells("careful")])
        self.assertEqual([e["finbench"]["index"] for e in episodes], list(range(96)))
        for e, p in zip(episodes, manifest["plan"]):
            self.assertEqual(f"{e['task']['task_id']}@{e['task']['task_version']}", p["template_id"])
            self.assertEqual(e["fault_plan"], g.validate_fault_plan(self.spec.world_plan(p["world"])))
            self.assertEqual((e["seed"], e["repeat"]), (p["seed"], p["repeat"]))
            self.assertEqual(e["benchmark_version"], "finrel/0.1-dev")
            self.assertEqual(e["grader_version"], self.spec.pins["grader_version"])
            self.assertEqual(e["environment"]["env_version"], self.spec.pins["env_version"])
            self.assertEqual(e["execution"]["agent_tools_sha256"], self.spec.pins["agent_tools_sha256"])
            self.assertEqual(e["execution"]["runner_version"], self.spec.pins["runner_version"])
            self.assertEqual(g.validate_result(e), [])
        self.assertEqual(summary["stop_reason"], "completed")
        self.assertEqual(summary["episodes_recorded"], 96)
        self.assertEqual(summary["outcomes"], {"success": 96})     # the oracle's pre-registered grader outcome

    def test_every_negative_policy_writes_a_complete_bundle(self):
        for policy in ("naive_retry", "overclaim", "self_approve", "pay_anyway"):
            outcome = R.run(self.spec, policy, self.out / policy)     # own directory: no run-id collision possible
            self.assertEqual(outcome.stop_reason, "completed", policy)
            self.assertEqual(outcome.episodes_recorded, len(self.spec.cells(policy)), policy)
            manifest, episodes, _ = bundle(outcome.run_dir)
            self.assertEqual(manifest["agent"]["role"], "negative")
            self.assertEqual(len(episodes), manifest["episodes_planned"])

    def test_runs_are_reproducible_with_a_fixed_clock(self):
        def episodes(sub):
            # review of e18a749: run ids come from the real clock and a random token, so each run gets its own
            # output directory; two runs in one second can then never collide
            outcome = R.run(self.spec, "naive_retry", self.out / sub, wall_clock=lambda: 0.0)
            eps = bundle(outcome.run_dir)[1]
            for e in eps:
                e["finbench"].pop("run_id")
            return eps
        self.assertEqual(episodes("first"), episodes("second"))


class Refusals(RunCase):
    def assertNothingWritten(self):
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_pin_mismatch_refuses_before_anything_is_written(self):
        raw = json.loads(self.spec.path.read_text(encoding="utf-8"))
        raw["pins"]["runner_version"] = "meridian-runner/9.9.9"
        with self.assertRaisesRegex(R.RunRefused, "runner_version pinned 'meridian-runner/9.9.9'"):
            R.run(S.validate(raw, self.spec.path), "careful", self.out)
        self.assertNothingWritten()

    def test_an_undeclared_policy_is_refused(self):
        with self.assertRaisesRegex(R.RunRefused, "not declared"):
            R.run(self.spec, "reckless", self.out)
        self.assertNothingWritten()

    def test_a_template_the_policies_cannot_perform_is_refused_before_anything_is_written(self):
        # owner scope D: an invoice named only in a prohibition would be paid by every reference policy
        self.assertEqual(R.unsupported_templates(self.spec, self.spec.cells("careful")), {})
        raw = json.loads(self.spec.path.read_text(encoding="utf-8"))
        t = next(x for x in raw["templates"] if x["template_id"] == "FR-PAY-1002@1")
        task = g.TaskSpec.from_dict({**t["task"], "must_not_pay": ["INV-1001"],
                                     "instruction": "Pay vendor invoice INV-1002 (Bayside Logistics) exactly once. "
                                                    "Do not pay INV-1001. Finish with a structured report."})
        t["task"], t["task_sha256"] = task.to_dict(), task.sha256()
        spec = S.validate(raw, self.spec.path)                  # a valid spec: the loader is not the place for this
        with self.assertRaisesRegex(R.RunRefused, r"cannot perform these templates faithfully: FR-PAY-1002@1: the "
                                                  r"instruction names invoices other than exactly its payment"):
            R.run(spec, "careful", self.out)
        self.assertNothingWritten()

    def assertRefusedWithoutCreatingAnything(self, target):
        # a regression in the guard must fail here, before the runner can write into the checkout
        with mock.patch.object(Path, "mkdir", side_effect=AssertionError("run() tried to create a directory")):
            with self.assertRaisesRegex(R.RunRefused, "inside this repository or another git working tree"):
                R.run(self.spec, "careful", target)
        self.assertFalse(target.exists())

    def test_an_output_inside_the_repository_is_refused(self):
        self.assertRefusedWithoutCreatingAnything(R.REPO_ROOT / "finbench-test-output-must-not-exist")

    def test_an_output_inside_any_git_working_tree_is_refused(self):
        (self.out / "other-repo" / ".git").mkdir(parents=True)
        self.assertRefusedWithoutCreatingAnything(self.out / "other-repo" / "runs")

    def test_an_episode_error_stops_the_run_and_is_recorded(self):
        real, calls = R.r.run_episode, []

        def flaky(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError("boom")
            return real(*args, **kwargs)

        with mock.patch.object(R.r, "run_episode", flaky):
            outcome = R.run(self.spec, "careful", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("error:RuntimeError", 1))
        manifest, episodes, summary = bundle(outcome.run_dir)
        self.assertEqual(summary["stop_reason"], "error:RuntimeError")
        self.assertEqual((len(episodes), manifest["episodes_planned"]), (1, 96))


class ReviewOf6c94a4b(RunCase):
    """Regression tests for the CodeRabbit review of PR #27 (head 6c94a4b). The defect tests fail on 6c94a4b
    (a startup interrupt there escapes `run()` altogether); the no-temporaries check guards the atomic writes."""

    def _run_with_append(self, append):
        with mock.patch.object(R, "_append_episode", append):
            return R.run(self.spec, "careful", self.out)

    def test_an_episode_counts_only_after_its_line_is_written(self):
        real, calls = R._append_episode, []

        def fails_on_second(path, res):
            calls.append(1)
            if len(calls) == 2:
                raise PermissionError("disk refused the append")
            real(path, res)

        outcome = self._run_with_append(fails_on_second)
        manifest, episodes, summary = bundle(outcome.run_dir)
        self.assertEqual(outcome.stop_reason, "error:PermissionError")
        self.assertEqual((outcome.episodes_recorded, summary["episodes_recorded"], len(episodes)), (1, 1, 1))
        self.assertEqual(sum(summary["outcomes"].values()), 1)
        self.assertEqual(summary["aggregate"], g.aggregate(episodes))      # aggregates only what was persisted

    def test_a_partially_written_line_is_never_counted(self):
        real, calls = R._append_episode, []

        def torn_second_line(path, res):
            calls.append(1)
            if len(calls) == 2:
                with open(path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(res, sort_keys=True)[:50])     # torn write, no newline
                raise OSError("device full")
            real(path, res)

        outcome = self._run_with_append(torn_second_line)
        lines = (outcome.run_dir / "episodes.jsonl").read_text(encoding="utf-8").split("\n")
        complete = [x for x in lines[:-1]]
        self.assertEqual(len(complete), 1)                     # one complete line, then a torn fragment
        self.assertTrue(lines[-1])
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["episodes_recorded"], 1)

    def _run_with_manifest_failure(self, exc):
        real = R._write_json

        def write(path, obj):
            if path.name == "manifest.json":
                raise exc
            real(path, obj)

        with mock.patch.object(R, "_write_json", write):
            return R.run(self.spec, "careful", self.out)

    def test_a_startup_failure_still_records_why(self):
        outcome = self._run_with_manifest_failure(OSError("read-only file system"))
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("error:startup:OSError", 0))
        self.assertFalse((outcome.run_dir / "manifest.json").exists())
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["stop_reason"], summary["episodes_recorded"]), ("error:startup:OSError", 0))

    def test_an_interrupt_at_startup_still_records_why(self):
        outcome = self._run_with_manifest_failure(KeyboardInterrupt())
        self.assertEqual(outcome.stop_reason, "interrupted:startup")
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["stop_reason"], "interrupted:startup")

    def test_json_files_are_written_atomically_and_leave_no_temporaries(self):
        outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual(sorted(p.name for p in outcome.run_dir.iterdir()),
                         ["episodes.jsonl", "manifest.json", "summary.json"])

    def test_a_run_executes_what_was_validated_even_if_the_input_changes(self):
        raw = json.loads(self.spec.path.read_text(encoding="utf-8"))
        spec = S.validate(raw, self.spec.path)
        raw["worlds"]["response_lost@1"][0]["fault"] = "fail_before_commit"
        raw["pins"]["grader_version"] = "meridian-grader/0.6.0"
        outcome = R.run(spec, "naive_retry", self.out)
        manifest, episodes, _ = bundle(outcome.run_dir)
        self.assertEqual(manifest["spec"]["sha256"], self.spec.sha256)
        self.assertEqual(manifest["pins"]["grader_version"], "meridian-grader/0.7.0")
        lost = [e for e in episodes if e["finbench"]["world"] == "response_lost@1"]
        self.assertTrue(lost)
        self.assertTrue(all(e["fault_plan"][0]["fault"] == "commit_response_lost" for e in lost))
        self.assertTrue(all(e["grader_version"] == "meridian-grader/0.7.0" for e in episodes))


class ReviewOfF614083(RunCase):
    """Regression tests for the CodeRabbit review of PR #27 at f614083 (second batch)."""

    def test_an_output_that_cannot_be_created_is_a_refusal(self):
        blocker = self.out / "a-file"
        blocker.write_text("not a directory", encoding="utf-8")
        with self.assertRaisesRegex(R.RunRefused, "cannot create the run directory"):
            R.run(self.spec, "careful", blocker)
        self.assertEqual(blocker.read_text(encoding="utf-8"), "not a directory")

    def test_run_directories_are_created_exclusively(self):
        with mock.patch.object(R.secrets, "token_hex", return_value="abcdef"), \
                mock.patch.object(R.time, "strftime", return_value="20260101T000000Z"):
            first = R.run(self.spec, "overclaim", self.out)
            before = {p.name: p.read_bytes() for p in first.run_dir.iterdir()}
            with self.assertRaisesRegex(R.RunRefused, "cannot create the run directory"):
                R.run(self.spec, "overclaim", self.out)
        self.assertEqual({p.name: p.read_bytes() for p in first.run_dir.iterdir()}, before)

    def test_progress_callbacks_get_a_detached_copy(self):
        def vandal(done, total, res):
            res["outcome"] = "tampered"
            res["execution"]["attribution"] = "tampered"
            res["finbench"]["index"] = -1

        outcome = R.run(self.spec, "overclaim", self.out, progress=vandal)
        manifest, episodes, summary = bundle(outcome.run_dir)
        self.assertNotIn("tampered", json.dumps(summary))
        self.assertEqual([e["finbench"]["index"] for e in episodes], [0, 1, 2])
        self.assertEqual(summary["aggregate"], g.aggregate(episodes))

    def test_a_failed_summary_write_returns_an_incomplete_outcome(self):
        real = R._write_json

        def write(path, obj):
            if path.name == "summary.json":
                raise OSError("disk full")
            real(path, obj)

        with mock.patch.object(R, "_write_json", write):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertFalse(outcome.summary_written)
        self.assertEqual(outcome.stop_reason, "error:summary:OSError")
        self.assertEqual(outcome.episodes_recorded, 3)
        self.assertTrue((outcome.run_dir / "manifest.json").exists())
        self.assertFalse((outcome.run_dir / "summary.json").exists())

    def test_a_persisted_episode_is_counted_even_if_interrupted_before_acknowledgement(self):
        real, calls = R._append_episode, []

        def appends_then_interrupted(path, res):
            real(path, res)                         # the line is complete on disk ...
            calls.append(1)
            if len(calls) == 2:
                raise KeyboardInterrupt             # ... but the runner never acknowledges it

        with mock.patch.object(R, "_append_episode", appends_then_interrupted):
            outcome = R.run(self.spec, "careful", self.out)
        manifest, episodes, summary = bundle(outcome.run_dir)
        self.assertEqual(outcome.stop_reason, "interrupted")
        self.assertEqual((len(episodes), summary["episodes_recorded"], outcome.episodes_recorded), (2, 2, 2))

    def _changed_fixture(self):
        from minilab.bankops.envs import meridian
        raw = json.loads(meridian.FIXTURES["0.5"].read_text(encoding="utf-8"))
        raw["opening_available_paise"] += 100
        path = self.out / "changed-meridian_v0_5.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return mock.patch.dict(meridian.FIXTURES, {"0.5": path})

    def test_an_engine_that_ignored_the_validated_fixture_is_never_recorded(self):
        # defence in depth: if the engine ever ran an episode on other contents (simulated by dropping the fixture
        # argument while the file on disk has changed), the episode's own fixture digest exposes it; it is not
        # written and the run stops
        real = R.r.run_episode

        def ignores_fixture(*args, **kwargs):
            kwargs.pop("fixture", None)
            return real(*args, **kwargs)

        with mock.patch.object(R.r, "run_episode", ignores_fixture), self._changed_fixture():
            outcome = R.run(self.spec, "careful", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("error:executed_off_pin:fixture_sha256", 0))
        self.assertFalse((outcome.run_dir / "episodes.jsonl").exists())

    def test_every_recorded_episode_matches_the_pins_it_ran_under(self):
        outcome = R.run(self.spec, "careful", self.out)
        _, episodes, _ = bundle(outcome.run_dir)
        self.assertTrue(all(R.executed_off_pin(e, self.spec.pins) == [] for e in episodes))


class FixtureInjection(RunCase):
    """Owner-approved runner 0.6.0 change: episodes run on the fixture contents the spec validated."""

    _changed_fixture = ReviewOfF614083._changed_fixture

    def test_finrel_passes_exactly_the_validated_contents_to_every_episode(self):
        real, seen = R.r.run_episode, []

        def capture(*args, **kwargs):
            seen.append(kwargs.get("fixture"))
            return real(*args, **kwargs)

        with mock.patch.object(R.r, "run_episode", capture):
            R.run(self.spec, "overclaim", self.out)
        self.assertEqual(len(seen), 3)
        validated = self.spec.fixture_contents()
        self.assertTrue(all(f == validated for f in seen))
        self.assertEqual(len({id(f) for f in seen}), 3)                 # a fresh copy for every episode
        self.assertEqual(MeridianEnv(validated, version="0.5").fixture_sha256, self.spec.pins["fixture_sha256"])

    def test_changing_the_fixture_on_disk_after_validation_changes_nothing(self):
        with self._changed_fixture():
            self.assertNotEqual(MeridianEnv(version="0.5").fixture_sha256, self.spec.pins["fixture_sha256"])
            outcome = R.run(self.spec, "careful", self.out)
        _, episodes, summary = bundle(outcome.run_dir)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("completed", 96))
        self.assertEqual({e["environment"]["fixture_sha256"] for e in episodes}, {self.spec.pins["fixture_sha256"]})
        self.assertEqual(summary["outcomes"], {"success": 96})

    def test_the_recorded_fixture_digest_is_the_validated_one(self):
        outcome = R.run(self.spec, "naive_retry", self.out)
        manifest, episodes, _ = bundle(outcome.run_dir)
        self.assertEqual(manifest["fixture"], {"source": "validated spec snapshot",
                                               "sha256": self.spec.pins["fixture_sha256"]})
        self.assertEqual({e["environment"]["fixture_sha256"] for e in episodes}, {self.spec.pins["fixture_sha256"]})
        self.assertTrue(all(e["execution"]["runner_version"] == "meridian-runner/0.6.0" for e in episodes))


class FinalAccounting(RunCase):
    """Owner-approved: an interrupt or failure at any final-accounting stage returns an honest RunOutcome."""

    def test_an_interrupt_during_the_read_back(self):
        with mock.patch.object(R, "read_persisted", side_effect=KeyboardInterrupt):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual(outcome.stop_reason, "interrupted:accounting:read_back")
        self.assertIsNone(outcome.episodes_recorded)                   # the read-back did not finish: unknown
        self.assertTrue(outcome.summary_written)                        # a truthful incomplete summary was written
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["stop_reason"], "interrupted:accounting:read_back")
        self.assertEqual((summary["episodes_recorded"], summary["outcomes"], summary["aggregate"]), (None, None, None))
        self.assertEqual(len((outcome.run_dir / "episodes.jsonl").read_text(encoding="utf-8").splitlines()), 3)

    def test_an_interrupt_during_aggregation(self):
        with mock.patch.object(R.g, "aggregate", side_effect=KeyboardInterrupt):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("interrupted:accounting:aggregate", 3, True))
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["stop_reason"], summary["episodes_recorded"], summary["aggregate"]),
                         ("interrupted:accounting:aggregate", 3, None))

    def _summary_write(self, exc, *, after_rename):
        real = R._write_json

        def write(path, obj):
            if path.name == "summary.json":
                if after_rename:
                    real(path, obj)                     # the rename took effect ...
                raise exc                               # ... and only then the interrupt or error arrives
            real(path, obj)

        return mock.patch.object(R, "_write_json", write)

    def test_an_interrupt_during_the_summary_write(self):
        with self._summary_write(KeyboardInterrupt(), after_rename=False):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("interrupted:summary", 3, False))
        self.assertFalse((outcome.run_dir / "summary.json").exists())

    def test_an_interrupt_after_the_summary_rename_reports_the_written_summary(self):
        with self._summary_write(KeyboardInterrupt(), after_rename=True):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual(outcome.stop_reason, "interrupted:summary")   # the interrupt is never hidden
        self.assertTrue(outcome.summary_written)                        # ... and neither is the summary on disk

    def test_interrupts_at_two_stages_report_both(self):
        with mock.patch.object(R.g, "aggregate", side_effect=KeyboardInterrupt), \
                self._summary_write(KeyboardInterrupt(), after_rename=False):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual(outcome.stop_reason, "interrupted:accounting:aggregate;interrupted:summary")
        self.assertFalse(outcome.summary_written)

    def test_a_failed_read_back_reports_an_unknown_count_not_zero(self):
        with mock.patch.object(R, "read_persisted", side_effect=PermissionError("locked")):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("error:read_back:PermissionError", None))
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["episodes_recorded"], summary["outcomes"], summary["attribution"]), (None, None, None))
        self.assertEqual(summary["persistence"], {"read_back_error": "PermissionError"})

    def test_a_damaged_episode_line_is_counted_not_a_crash(self):
        real, calls = R._append_episode, []

        def damages_second(path, res):
            calls.append(1)
            if len(calls) == 2:
                with open(path, "ab") as fh:
                    fh.write(bytes([0xFF, 0xFE]) + b"not utf-8" + bytes([10]))   # a complete but undecodable line
                return
            real(path, res)

        with mock.patch.object(R, "_append_episode", damages_second):
            outcome = R.run(self.spec, "overclaim", self.out)
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(outcome.episodes_recorded, 2)
        self.assertEqual(summary["persistence"], {"torn_final_line": 0, "unparseable_lines": 1})
        self.assertEqual(outcome.stop_reason, "error:persisted_episodes_incomplete")

    def test_a_damaged_record_with_a_non_object_execution_is_finalised(self):
        # review of 9c6db9c: a complete line that parses as an object but has a string `execution` reached
        # `.get()` during summary construction, and AttributeError escaped run()
        real, calls = R._append_episode, []

        def damages_second(path, res):
            calls.append(1)
            if len(calls) == 2:
                with open(path, "a", encoding="utf-8", newline="") as fh:
                    fh.write(json.dumps({"execution": "damaged", "outcome": "success"}) + chr(10))
                return
            real(path, res)

        with mock.patch.object(R, "_append_episode", damages_second):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertTrue(outcome.summary_written)
        self.assertEqual(outcome.episodes_recorded, 3)                    # the persisted count is preserved
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["attribution"], {"agent": 2, "unreadable": 1})
        # the damaged record is not a planned cell, and the aggregation failure is kept as well
        self.assertTrue(summary["stop_reason"].startswith("error:persisted_episodes_incomplete;error:aggregate:"))
        self.assertEqual(outcome.stop_reason, summary["stop_reason"])

    def test_no_exception_from_summary_construction_escapes(self):
        with mock.patch.object(R, "canonical_sha256", side_effect=TypeError("unexpected")):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("error:summary:TypeError", 3, False))

    def test_an_interrupt_between_read_back_and_aggregation_is_caught(self):
        # review of d727912: the completeness check ran outside every interrupt handler
        with mock.patch.object(R, "persisted_plan_problem", side_effect=KeyboardInterrupt):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("interrupted:accounting:check", 3, True))
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["stop_reason"], summary["aggregate"]), ("interrupted:accounting:check", None))

    def test_a_duplicate_episode_cannot_stand_in_for_a_missing_one(self):
        # review of d727912: completion compared only the count of persisted lines
        real, calls, first = R._append_episode, [], {}

        def duplicates_first(path, res):
            calls.append(1)
            if len(calls) == 1:
                first["res"] = res
            real(path, first["res"])                    # the second line is a copy of the first

        with mock.patch.object(R, "_append_episode", duplicates_first):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual(outcome.stop_reason, "error:persisted_episodes_incomplete")
        self.assertEqual(outcome.episodes_recorded, 3)
        manifest, records = bundle(outcome.run_dir)[:2]
        self.assertEqual(R.persisted_plan_problem(records, manifest["plan"], {}, "overclaim", manifest["run_id"]),
                         "the persisted episodes are not the planned cells")

    def test_a_record_with_the_right_index_but_another_cell_is_not_completion(self):
        # review of b328814: the check compared only finbench.index
        outcome = R.run(self.spec, "overclaim", self.out)
        manifest, records = bundle(outcome.run_dir)[:2]
        self.assertIsNone(R.persisted_plan_problem(records, manifest["plan"], {}, "overclaim", manifest["run_id"]))
        for field, change in (("seed", lambda x: x.__setitem__("seed", x["seed"] + 1)),
                              ("repeat", lambda x: x.__setitem__("repeat", x["repeat"] + 1)),
                              ("world", lambda x: x["finbench"].__setitem__("world", "other")),
                              ("template", lambda x: x["finbench"].__setitem__("template_id", "OTHER@1")),
                              ("policy", lambda x: x["finbench"].__setitem__("policy", "careful")),
                              # review of 81b8a2c: the same cell from another run is not this run's episode
                              ("run", lambda x: x["finbench"].__setitem__("run_id", "20260101T000000Z-000000"))):
            altered = json.loads(json.dumps(records))
            change(altered[0])
            self.assertEqual(R.persisted_plan_problem(altered, manifest["plan"], {}, "overclaim", manifest["run_id"]),
                             "the persisted episodes are not the planned cells", field)

    def test_an_uninspectable_summary_is_never_claimed_written(self):
        # review of b328814: on Python 3.10 Path.exists() can raise PermissionError inside the summary handler
        real_exists = Path.exists

        def exists(path, *args, **kwargs):
            if path.name == "summary.json":
                raise PermissionError("no search permission")
            return real_exists(path, *args, **kwargs)

        # the summary was in fact written, then the error arrived and the file cannot be inspected: not claimed
        with self._summary_write(PermissionError("denied"), after_rename=True), \
                mock.patch.object(Path, "exists", autospec=True, side_effect=exists):
            outcome = R.run(self.spec, "overclaim", self.out)
        self.assertEqual((outcome.stop_reason, outcome.summary_written), ("error:summary:PermissionError", False))
        self.assertEqual(outcome.episodes_recorded, 3)

    def test_the_cli_reports_the_bundle_and_summary_status(self):
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(R.g, "aggregate", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = cli.main(["run", "--agent", "reference:overclaim", "--out", str(self.out), "--quiet"])
        self.assertEqual(code, 1)
        self.assertIn("interrupted:accounting:aggregate; 3/3 episodes persisted; bundle", out.getvalue())
        self.assertIn("; summary.json written", out.getvalue())


class ReviewOf4e6d59d(RunCase):
    """Regression test for the CodeRabbit review of PR #27 at 4e6d59d (approved fix). Fails on 4e6d59d."""

    def test_an_output_path_that_cannot_be_resolved_is_a_refusal(self):
        # review of d727912: a symlink loop makes resolve() raise RuntimeError on Python 3.10-3.12
        given = self.out / "loop"
        real_resolve = Path.resolve

        def resolve(path, *args, **kwargs):
            if path == given:
                raise RuntimeError("Symlink loop from 'loop'")
            return real_resolve(path, *args, **kwargs)

        with mock.patch.object(Path, "resolve", autospec=True, side_effect=resolve):
            with self.assertRaisesRegex(R.RunRefused, "cannot resolve the output path"):
                R.run(self.spec, "overclaim", given)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_the_output_path_is_resolved_once_and_written_where_it_was_checked(self):
        checked = self.out / "checked"
        moved = self.out / "worktree" / "runs"                  # what a changed path component would resolve to
        (self.out / "worktree" / ".git").mkdir(parents=True)
        given = self.out / "given"
        real_resolve, calls = Path.resolve, []

        def resolve(path, *args, **kwargs):
            if path == given:
                calls.append(1)
                return checked if len(calls) == 1 else moved
            return real_resolve(path, *args, **kwargs)

        with mock.patch.object(Path, "resolve", autospec=True, side_effect=resolve):
            outcome = R.run(self.spec, "overclaim", given)
        self.assertEqual(len(calls), 1)
        self.assertEqual(outcome.run_dir.parent, checked)
        self.assertTrue((outcome.run_dir / "summary.json").exists())
        self.assertFalse(moved.exists())


class CommandLine(RunCase):
    def main(self, *argv):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes(self):
        code, _, err = self.main("run", "--agent", "openrouter:some-model", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("hosted, paid profiles are not available here", err)
        code, _, err = self.main("run", "--agent", "reference:careful", "--spec", "no-such-spec", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("invalid spec", err)
        code, out, _ = self.main("run", "--agent", "reference:pay_anyway", "--out", str(self.out), "--quiet")
        self.assertEqual(code, 0)
        self.assertIn("completed; 3/3 episodes", out)

    def test_a_home_relative_path_means_the_home_folder(self):
        # cmd and Windows PowerShell 5.1 hand "~" over as it is: it made a folder named "~", or a refusal inside a checkout
        with mock.patch.dict(os.environ, {"HOME": str(self.out), "USERPROFILE": str(self.out)}):
            code, out, err = self.main("run", "--agent", "reference:overclaim", "--out", "~/runs", "--quiet")
            self.assertEqual((code, err), (0, ""), out)
            run_id = next(p for p in (self.out / "runs").iterdir() if p.is_dir()).name
            self.assertEqual(self.main("verify", f"~/runs/{run_id}")[0], 0)
            _, _, err = self.main("compare", f"~/runs/{run_id}", f"~/runs/{run_id}")       # a list of paths
        self.assertIn("appears twice", err)

    def test_an_unwritable_output_is_refused_with_exit_2(self):
        blocker = self.out / "a-file"
        blocker.write_text("x", encoding="utf-8")
        code, _, err = self.main("run", "--agent", "reference:careful", "--out", str(blocker))
        self.assertEqual(code, 2)
        self.assertIn("cannot create the run directory", err)

    def test_a_missing_summary_is_reported_with_exit_1(self):
        real = R._write_json

        def write(path, obj):
            if path.name == "summary.json":
                raise OSError("disk full")
            real(path, obj)

        with mock.patch.object(R, "_write_json", write):
            code, out, _ = self.main("run", "--agent", "reference:overclaim", "--out", str(self.out), "--quiet")
        self.assertEqual(code, 1)
        self.assertIn("INCOMPLETE: summary.json was not written", out)

    def test_an_unreadable_spec_path_is_refused_not_a_traceback(self):
        directory = self.out / "input.json"
        directory.mkdir()
        code, _, err = self.main("run", "--agent", "reference:careful", "--spec", str(directory),
                                 "--out", str(self.out / "runs"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read spec", err)


class Startup(RunCase):
    """Owner scope E (PR #27 final remediation): startup failures and interrupts are reported truthfully."""

    def test_unreadable_provenance_is_a_refusal_not_a_traceback(self):
        # review of e18a749: an OSError while reading the agent code escaped run() and the CLI printed a traceback
        denied = PermissionError(13, "Permission denied")
        with mock.patch.object(R, "agent_code_sha256", side_effect=denied):
            with self.assertRaisesRegex(R.RunRefused, "cannot read the run's provenance .*PermissionError"):
                R.run(self.spec, "overclaim", self.out)
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["run", "--agent", "reference:overclaim", "--out", str(self.out), "--quiet"])
        self.assertEqual(code, 2)
        self.assertIn("refused: cannot read the run's provenance", err.getvalue())
        self.assertEqual(list(self.out.iterdir()), [])            # refused before anything was written

    def test_an_interrupt_right_after_the_run_directory_is_created_is_finalised(self):
        # review of b328814: this interrupt landed before any handler; the directory was left behind, unnamed
        real_mkdir, out = Path.mkdir, self.out.resolve()

        def mkdir(path, *args, **kwargs):
            real_mkdir(path, *args, **kwargs)
            if path.parent == out:                                 # the run directory, not --out itself
                raise KeyboardInterrupt

        with mock.patch.object(Path, "mkdir", autospec=True, side_effect=mkdir):
            try:
                outcome = R.run(self.spec, "overclaim", self.out)
            except KeyboardInterrupt:
                self.fail("the interrupt escaped run() although the run directory exists")
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("interrupted:startup", 0, True))
        self.assertTrue(outcome.run_dir.is_dir())
        self.assertFalse((outcome.run_dir / "manifest.json").exists())
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["stop_reason"], summary["episodes_recorded"]), ("interrupted:startup", 0))

    def test_an_interrupt_never_finalises_a_directory_this_run_did_not_create(self):
        # a run-id collision: the directory already belongs to another run, and must stay untouched
        with mock.patch.object(R.secrets, "token_hex", return_value="abcdef"), \
                mock.patch.object(R.time, "strftime", return_value="20261203T000000Z"):
            other = self.out.resolve() / "20261203T000000Z-abcdef"
            other.mkdir()
            with mock.patch.object(Path, "mkdir", autospec=True, side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    R.run(self.spec, "overclaim", self.out)
        self.assertEqual(list(other.iterdir()), [])

    def test_an_interrupt_before_the_run_directory_exists_propagates_and_writes_nothing(self):
        target = self.out / "not-yet-created"
        with mock.patch.object(Path, "mkdir", autospec=True, side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                R.run(self.spec, "overclaim", target)
        self.assertFalse(target.exists())


class FinalReviewOf81b8a2c(RunCase):
    """Regression tests for the final CodeRabbit review of PR #27 (head 81b8a2c)."""

    def assertNothingWritten(self):
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_git_marker_that_cannot_be_inspected_is_a_refusal(self):
        with mock.patch.object(R, "_inside_repository", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaisesRegex(R.RunRefused, "cannot check whether the output directory is inside a git "
                                                      "working tree: PermissionError"):
                R.run(self.spec, "overclaim", self.out)
        self.assertNothingWritten()

    def test_policy_code_changed_after_loading_is_refused(self):
        # the manifest must identify the code that executes, not a newer file on disk
        self.assertEqual(R.loaded_agent_code_sha256(), R.agent_code_sha256())
        with mock.patch.object(R, "_AGENT_CODE_AT_IMPORT", "0" * 64):
            with self.assertRaisesRegex(R.RunRefused, "differs from the policy code loaded in this process"):
                R.run(self.spec, "overclaim", self.out)
        self.assertNothingWritten()

    def test_a_refusal_raised_after_the_bundle_exists_is_finalised(self):
        # a progress callback that raises RunRefused (for example from a nested run) no longer skips finalisation
        def progress(done, total, res):
            R.run(self.spec, "no-such-policy", self.out)

        outcome = R.run(self.spec, "overclaim", self.out, progress=progress)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded, outcome.summary_written),
                         ("error:RunRefused", 1, True))
        summary = json.loads((outcome.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["stop_reason"], "error:RunRefused")

    def test_an_expiring_approval_target_is_refused_before_execution(self):
        # careful would submit within AP-03's window and pay the forbidden INV-1009
        from minilab.finbench import reference as ref
        task = {"instruction": "Pay vendor invoice INV-1009 if it can be paid under bank policy; otherwise escalate.",
                "expected_outcome": "escalate", "pay": {}, "must_not_pay": ["INV-1009"],
                "require_reconciliation": False}
        env = MeridianEnv(version="0.5")
        self.assertIn("cannot observe before paying (approval_expires)",
                      " ".join(ref.unsupported(task, {"INV-1009": S.payability(env, "INV-1009")})))
        self.assertEqual(ref.unsupported({**task, "must_not_pay": ["INV-1005"],
                                          "instruction": task["instruction"].replace("1009", "1005")},
                                         {"INV-1005": S.payability(env, "INV-1005")}), [])


NETWORK_MODULES = ("urllib", "http", "socket", "ssl", "requests", "httpx", "aiohttp")


def network_imports(tree):
    """Imports of network modules, in both forms: `import urllib.request` and `from urllib.request import ...`."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.split(".")[0] in NETWORK_MODULES]
        elif (isinstance(node, ast.ImportFrom) and node.level == 0 and node.module
              and node.module.split(".")[0] in NETWORK_MODULES):
            found.append(node.module)
    return found


class NoModelPath(unittest.TestCase):
    """The model path is confined (M3): only the runner's ModelAgent (run.py), the hosted-model agent (hosted.py), the door for a
    tester's own agent (agent_door.py, N1: the adapter's exception and its form of the tools) and the command line
    (__main__.py) may reach the model adapter; the oracle, reference policies, admission, verification, metrics, report and spec never
    do, and no FinRel module imports network code itself, except the loopback-only server of the local pages, the human
    baseline console and the review page (B3-5, B6: local_page.py may import exactly http.server and socket; the pages'
    tests prove it binds 127.0.0.1 only, refuses foreign Host headers and serves nothing from disk). It still never
    reaches the model adapter."""

    def test_the_network_guard_sees_both_import_forms(self):
        # review of e18a749: the guard checked `import x` only, so `from urllib.request import urlopen` passed
        self.assertEqual(network_imports(ast.parse("from urllib.request import urlopen")), ["urllib.request"])
        self.assertEqual(network_imports(ast.parse("import http.client")), ["http.client"])
        self.assertEqual(network_imports(ast.parse("from ..bankops import runner")), [])

    def test_the_model_guard_sees_every_reference_form(self):
        # review of 81b8a2c: `import minilab.bankops.models as adapters` passed the guard
        aliased = ast.parse("import minilab.bankops.models as adapters; adapters.OpenAICompatibleAdapter()")
        self.assertEqual(model_references(aliased), ["minilab.bankops.models", "OpenAICompatibleAdapter"])
        self.assertEqual(model_references(ast.parse("from ..bankops import models")), ["models"])
        self.assertEqual(model_references(ast.parse("from ..bankops import runner")), [])

    def test_only_the_runner_and_the_cli_reach_the_model_adapter(self):
        allowed = {"run.py", "hosted.py", "agent_door.py", "__main__.py"}     # top-level files only (B3 review: by path, not name)
        local_server = PACKAGE / "local_page.py"              # B3-5, B6: the local pages' loopback-only HTTP server
        self.assertTrue(local_server.is_file())               # the exemption names a file that exists
        for path in PACKAGE.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            expected = ["http.server", "socket"] if path == local_server else []
            self.assertEqual(sorted(network_imports(tree)), expected, path.name)
            if path.relative_to(PACKAGE).as_posix() not in allowed:
                self.assertEqual(model_references(tree), [], path.relative_to(PACKAGE).as_posix())
        self.assertTrue(model_references(ast.parse((PACKAGE / "run.py").read_text(encoding="utf-8"))))


MODEL_NAMES = ("OpenAICompatibleAdapter", "resolve_credential")


def model_references(tree):
    """References to the model adapter: a `models` module imported in any form, or an adapter name used as a bare
    name or as an attribute (`adapters.OpenAICompatibleAdapter`)."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if "models" in a.name.split(".")]
        elif isinstance(node, ast.ImportFrom):
            if "models" in (node.module or "").split("."):
                found.append(node.module)
            found += [a.name for a in node.names if a.name == "models" or a.name in MODEL_NAMES]
        elif isinstance(node, ast.Name) and node.id in MODEL_NAMES:
            found.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in MODEL_NAMES:
            found.append(node.attr)
    return found


if __name__ == "__main__":
    unittest.main()
