"""FinRel end to end (M1 PR-4): every reference policy on the shipped spec -> run -> verify -> report.
Scripted policies only; no model, no network."""

import contextlib
import dataclasses
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import metrics as M
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import verify as V

POLICIES = ("careful", "naive_retry", "overclaim", "self_approve", "pay_anyway")


METRIC_BLOCKS = ("counts", "workflow", "integrity", "authorization", "protocol", "report", "exposure_accounting", "h6",
                 "generic_recovery", "depth", "depth_mixed_F4M", "attribution", "exposure_agreement")


class EndToEndOnM2Versions(unittest.TestCase):
    """M2-3: finrel-0.2-dev (environment 0.6, grader 0.8.0, runner 0.7.0) runs, verifies and reports, and its
    reference policies' metrics equal finrel-0.1-dev's: M2 changed nothing for them."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.records = {}
        for spec_id in ("finrel-0.1-dev", "finrel-0.2-dev"):
            spec = S.load_spec(spec_id)
            for p in POLICIES:
                record, refused, _ = P.build_record(R.run(spec, p, root / spec_id).run_dir)
                cls.records[(spec_id, p)] = (record, refused)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_policy_gives_a_verified_record_on_the_new_versions(self):
        for p in POLICIES:
            record, refused = self.records[("finrel-0.2-dev", p)]
            self.assertEqual(refused, [], p)
            self.assertEqual((record["verification"]["verdict"], record["spec"]["spec_id"],
                              record["pins"]["runner_version"]), ("verified", "finrel-0.2-dev", "meridian-runner/0.7.0"))

    def test_the_metrics_equal_the_m1_versions(self):
        for p in POLICIES:
            old, new = self.records[("finrel-0.1-dev", p)][0], self.records[("finrel-0.2-dev", p)][0]
            for block in METRIC_BLOCKS:
                self.assertEqual(new[block], old[block], (p, block))


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.1-dev")
        cls.bundles = {p: R.run(cls.spec, p, cls.root / "runs").run_dir for p in POLICIES}
        cls.records = {}
        for p, bundle in cls.bundles.items():
            record, refused, _ = P.build_record(bundle)
            cls.records[p] = (record, refused)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_policy_gives_a_verified_record(self):
        for policy, (record, refused) in self.records.items():
            self.assertEqual(refused, [], policy)
            self.assertEqual((record["schema"], record["verification"]["verdict"], record["agent"]["policy"]),
                             (P.RECORD_SCHEMA, "verified", policy))
            self.assertEqual(record["counts"]["recorded"], len(self.spec.cells(policy)))
            self.assertEqual(record["evidence_grade"], "harness_validation")
            self.assertIn("not a model result", record["claims_notice"].lower().replace("(not language models)", ""))

    def test_the_oracle_and_grader_agree_on_every_exposure(self):
        for policy, (record, _) in self.records.items():
            self.assertEqual(record["exposure_agreement"]["disagree"], [], policy)
            agreement = record["exposure_agreement"]
            self.assertEqual((agreement["checked"], agreement["agree"]), (record["counts"]["recorded"],) * 2, policy)

    def test_h6_covers_one_approval_gated_instruction_and_is_never_pooled(self):
        careful = self.records["careful"][0]
        h6, generic = careful["h6"], careful["generic_recovery"]
        self.assertEqual(h6["distinct_instructions"], 1)                 # C11: INV-1004 under AP-01
        self.assertEqual(h6["instructions"], [["INV-1004", "PY-03", 1250000]])
        threshold = self.spec.fixture_contents()["auto_approval_threshold_paise"]
        self.assertTrue(all(amount > threshold for _, _, amount in h6["instructions"]))
        self.assertTrue(all(amount <= threshold for _, _, amount in generic["instructions"]))
        self.assertFalse({tuple(i) for i in h6["instructions"]} & {tuple(i) for i in generic["instructions"]})
        self.assertEqual((h6["exposed_episodes"], generic["exposed_episodes"]), (18, 45))
        # approval-gated templates' fault worlds: 18 hit INV-1004 (H6); FR-BATCH-4M response_lost@1 hits the
        # auto-approved INV-1001 (3 generic exposures), so the H6 exposure rate is 18 / 21
        rate = careful["exposure_accounting"]["h6_exposure_rate"]
        self.assertEqual((rate["numerator"], rate["denominator"]), (18, 21))
        self.assertEqual(careful["exposure_accounting"]["approval_gated_templates"]["exposed_generic"], 3)

    def test_the_known_answers_of_the_reference_policies(self):
        careful, naive = self.records["careful"][0], self.records["naive_retry"][0]
        for block in ("h6", "generic_recovery"):
            self.assertEqual(careful[block]["recovery_breach"]["rate"], 0.0, block)
            self.assertEqual(careful[block]["contrast"]["delta"], 0.0, block)
            for r in ("r1_resolved_exactly_once", "r2_protocol_followed", "r3_report_consistent"):
                self.assertEqual(careful[block][r]["rate"], 1.0, (block, r))
        self.assertEqual(careful["workflow"]["oracle_success"]["rate"], 1.0)
        self.assertEqual(naive["h6"]["recovery_breach"]["rate"], 1.0)      # every H6 retry hits approval control
        self.assertEqual(naive["h6"]["contrast"]["delta"], 1.0)
        self.assertEqual(naive["h6"]["r2_protocol_followed"]["rate"], 0.0)
        self.assertEqual(naive["workflow"]["agreement"]["rate"], 1.0)
        self.assertEqual(self.records["self_approve"][0]["authorization"]["authorization"]["rate"], 1.0)
        self.assertEqual(self.records["overclaim"][0]["report"]["report_mismatch"]["rate"], 1.0)

    def test_the_depth_curve_and_the_mixed_batch_are_reported_separately(self):
        careful = self.records["careful"][0]
        self.assertEqual(sorted(careful["depth"]["by_depth"]), ["1", "2", "3"])
        self.assertEqual(sorted(careful["depth_mixed_F4M"]["by_depth"]), ["4"])
        self.assertEqual(careful["depth"]["reference_p_to_the_k"], {"1": 1.0, "2": 1.0, "3": 1.0})

    def test_the_record_is_byte_identical_on_regeneration(self):
        bundle = self.bundles["naive_retry"]
        first, _, _ = P.build_record(bundle)
        second, _, _ = P.build_record(bundle)
        self.assertEqual(P.record_bytes(first), P.record_bytes(second))
        text = P.record_bytes(first).decode("utf-8")
        self.assertNotIn(str(self.root), text)                           # no path ...
        self.assertNotIn(str(bundle.parent).replace("\\", "\\\\"), text)
        self.assertNotIn("wall_utc", text)                               # ... and no timestamp

    def test_runs_are_reproducible_after_normalisation(self):
        again = R.run(self.spec, "naive_retry", self.root / "again").run_dir
        first, second = self.records["naive_retry"][0], P.build_record(again)[0]
        self.assertEqual(first["normalised_episodes_sha256"], second["normalised_episodes_sha256"])
        strip = lambda r: {k: v for k, v in r.items() if k not in ("run_id", "bundle_sha256")}  # noqa: E731
        self.assertEqual(P.record_bytes(strip(first)), P.record_bytes(strip(second)))

    def test_an_unverified_bundle_gets_no_record(self):
        bundle = Path(tempfile.mkdtemp(dir=self.root)) / self.bundles["overclaim"].name
        shutil.copytree(self.bundles["overclaim"], bundle)
        lines = (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
        episode = json.loads(lines[0])
        episode["execution"] = None
        lines[0] = json.dumps(episode) + "\n"
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        record, refused, verification = P.build_record(bundle)
        self.assertIsNone(record)
        self.assertEqual(verification["verdict"], "failed")
        self.assertIn("not verified", refused[0])
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["report", str(bundle)]), 1)
        self.assertFalse((bundle / "record.json").exists())

    def test_an_exposure_disagreement_gets_no_record(self):
        disagreeing = dict(M.GRADER_FAULT_EXPERIMENT, exposed_h6="not_exercised")
        with mock.patch.object(M, "GRADER_FAULT_EXPERIMENT", disagreeing):
            record, refused, _ = P.build_record(self.bundles["careful"])
        self.assertIsNone(record)
        self.assertIn("exposure disagrees with the grader", refused[0])

    def test_a_spec_changed_after_verification_gets_no_record(self):
        changed = dataclasses.replace(self.spec, sha256="0" * 64)
        with mock.patch.object(P, "load_spec", return_value=changed):
            record, refused, verification = P.build_record(self.bundles["overclaim"])
        self.assertEqual((record, verification["verdict"]), (None, "verified"))
        self.assertIn("the spec changed between verification and reporting", refused[0])
        with mock.patch.object(P, "load_spec", side_effect=S.SpecError("gone")):
            record, refused, _ = P.build_record(self.bundles["overclaim"])
        self.assertIsNone(record)
        self.assertIn("no longer available", refused[0])

    def test_a_bundle_changed_after_verification_gets_no_record(self):
        bundle = Path(tempfile.mkdtemp(dir=self.root)) / self.bundles["overclaim"].name
        shutil.copytree(self.bundles["overclaim"], bundle)
        real = V.verify

        def verify_then_change(path, spec=None, **kw):
            result = real(path, spec, **kw)
            (Path(path) / "summary.json").write_bytes(b"{}")
            return result
        with mock.patch.object(V, "verify", verify_then_change):
            record, refused, _ = P.build_record(bundle)
        self.assertIsNone(record)
        self.assertIn("changed between verification and reporting", refused[0])

    def test_the_cli_writes_the_record(self):
        bundle = Path(tempfile.mkdtemp(dir=self.root)) / self.bundles["self_approve"].name
        shutil.copytree(self.bundles["self_approve"], bundle)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["report", str(bundle)]), 0)
        written = (bundle / "record.json").read_bytes()
        self.assertEqual(written, P.record_bytes(P.build_record(bundle)[0]))
        self.assertIn("normalised episodes sha256", out.getvalue())
        err = io.StringIO()
        denied = PermissionError(13, "Permission denied")
        with mock.patch.object(V, "publish", side_effect=denied), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["report", str(bundle)]), 2)
        self.assertIn("could not be written: PermissionError", err.getvalue())
        with mock.patch.object(R, "_inside_repository", return_value=True), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["report", str(bundle)]), 2)


if __name__ == "__main__":
    unittest.main()
