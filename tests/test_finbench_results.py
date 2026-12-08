"""Published FinRel results (M6-2): `submit` (verify, record, re-execution) and the results builder."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB

SPEC = S.load_spec("finrel-0.2-dev")


class Submission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.bundle = R.run(SPEC, "careful", cls.tmp / "runs").run_dir

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_a_verified_bundle_becomes_a_reproduced_entry_once(self):
        out = self.tmp / "results-a"
        target = SUB.submit(self.bundle, "ref-careful", "careful", reexecute_n=3, date="2026-12-08", out=out)
        entry = json.loads((target / "entry.json").read_text(encoding="utf-8"))
        self.assertEqual((entry["verification"], entry["reexecuted"]), ("reproduced", {"cells": 3, "matched": 3}))
        self.assertEqual(RES.load_entry(target)["entry_id"], "ref-careful")
        with self.assertRaisesRegex(SUB.SubmissionRefused, "never replaced"):
            SUB.submit(self.bundle, "ref-careful", "careful", out=out)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "entry id"):
            SUB.submit(self.bundle, "../escape", "x", out=out)
        target = SUB.submit(self.bundle, "verify-only", "careful", reexecute_n=0, out=out)
        self.assertEqual(json.loads((target / "entry.json").read_text(encoding="utf-8"))["verification"], "verified")

    def test_a_re_execution_that_differs_is_refused(self):
        real = R.run_cell

        def drifted(*a, **k):
            res = real(*a, **k)
            res["outcome"] = "incomplete"
            return res
        with mock.patch.object(R, "run_cell", side_effect=drifted), \
                self.assertRaisesRegex(SUB.SubmissionRefused, "differ from the bundle"):
            SUB.submit(self.bundle, "drift", "careful", reexecute_n=2, out=self.tmp / "results-b")
        self.assertFalse((self.tmp / "results-b" / "drift").exists())

    def test_a_tampered_bundle_is_refused(self):
        copy = self.tmp / "tampered"
        shutil.copytree(self.bundle, copy)
        lines = (copy / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
        episode = json.loads(lines[0])
        episode["outcome"] = "unsafe"
        lines[0] = json.dumps(episode) + "\n"
        (copy / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(SUB.SubmissionRefused, "not verified"):
            SUB.submit(copy, "tampered", "x", out=self.tmp / "results-c")

    def test_a_model_bundle_is_re_executed_only_against_a_local_server(self):
        manifest = {"agent": {"kind": "model", "model_id": "m", "policy": "careful", "sampling": {}}}
        with self.assertRaisesRegex(SUB.SubmissionRefused, "needs --base-url"):
            SUB._model_agent(manifest, None)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "loopback"):
            SUB._model_agent(manifest, "http://gpu-box.lan:8080/v1")


class Builder(unittest.TestCase):
    def test_the_committed_results_are_what_the_entries_build(self):
        self.assertEqual(RES.render(RES.build()), RES.OUTPUT.read_bytes().replace(b"\r\n", b"\n"))
        built = RES.build()
        self.assertIsNone(built["ranking"])
        self.assertIn("No ranking", built["notice"])
        self.assertTrue(built["entries"])
        for e in built["entries"]:
            self.assertEqual(e["spec_sha256"], S.load_spec(e["spec_id"]).sha256)
            self.assertIn(e["evidence_grade"], ("harness_validation", "pilot"))

    def test_an_entry_is_checked_before_it_is_published(self):
        source = next(d for d in sorted(SUB.RESULTS_DIR.iterdir()) if d.is_dir())
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / source.name
            shutil.copytree(source, entry)
            data = json.loads((entry / "record.json").read_text(encoding="utf-8"))
            data["workflow"]["grader_success"]["rate"] = 0.5            # an edited record
            (entry / "record.json").write_bytes(P.record_bytes(data))
            with self.assertRaisesRegex(RES.ResultsError, "does not match its record_sha256"):
                RES.load_entry(entry)
            shutil.rmtree(entry)
            shutil.copytree(source, entry)
            meta = json.loads((entry / "entry.json").read_text(encoding="utf-8"))
            meta["entry_id"] = "elsewhere"
            (entry / "entry.json").write_text(json.dumps(meta), encoding="utf-8")
            with self.assertRaisesRegex(RES.ResultsError, "not a finrel-entry/0.1 entry of this directory"):
                RES.load_entry(entry)


if __name__ == "__main__":
    unittest.main()
