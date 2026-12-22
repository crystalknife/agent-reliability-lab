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

    def test_the_servers_prompt_cache_counter_is_not_compared_but_token_counts_are(self):
        usage = {"completion_tokens": 17, "prompt_tokens": 2217, "prompt_tokens_details": {"cached_tokens": 2213}}
        recorded = {"trace": {"events": [{"type": "model_call", "usage": usage, "wall_utc": "t1"}]}}
        warm = json.loads(json.dumps(recorded))
        warm["trace"]["events"][0]["usage"]["prompt_tokens_details"]["cached_tokens"] = 0
        warm["trace"]["events"][0]["wall_utc"] = "t2"
        self.assertEqual(SUB.comparable(warm), SUB.comparable(recorded))
        longer = json.loads(json.dumps(warm))
        longer["trace"]["events"][0]["usage"]["completion_tokens"] = 18
        self.assertNotEqual(SUB.comparable(longer), SUB.comparable(recorded))
        self.assertEqual(recorded["trace"]["events"][0]["usage"]["prompt_tokens_details"], {"cached_tokens": 2213})

    def test_a_stopped_run_resumes_its_missing_cells_and_then_verifies(self):
        from minilab.finbench import verify as V
        out = self.tmp / "resume"
        calls = {"n": 0}
        real = R.run_cell

        def stop_after_three(*a, **k):
            calls["n"] += 1
            if calls["n"] > 3:
                raise KeyboardInterrupt                                     # the run is stopped mid-way
            return real(*a, **k)
        with mock.patch.object(R, "run_cell", side_effect=stop_after_three):
            stopped = R.run(SPEC, "careful", out).run_dir
        (stopped / "summary.json").unlink()                                  # as when the process is killed
        self.assertEqual(len(R.read_persisted(stopped / "episodes.jsonl")[0]), 3)
        held = R._lock_bundle(stopped)                                       # a run or a resume still writing
        with self.assertRaisesRegex(R.RunRefused, "another process .* is writing this bundle"):
            R.resume(stopped)
        R._unlock_bundle(stopped, held)
        manifest_before = (stopped / "manifest.json").read_bytes()
        lines = (stopped / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
        wrong = json.loads(lines[0]); wrong["finbench"]["world"] = "elsewhere"
        (stopped / "episodes.jsonl").write_text("".join([json.dumps(wrong, sort_keys=True) + "\n"] + lines[1:]),
                                                encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(R.RunRefused, "not a clean prefix"):
            R.resume(stopped)                                                # refused before any write
        self.assertEqual((stopped / "manifest.json").read_bytes(), manifest_before)
        (stopped / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        outcome = R.resume(stopped)
        self.assertEqual((outcome.stop_reason, outcome.episodes_recorded), ("completed", outcome.episodes_planned))
        manifest = json.loads((stopped / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["resumed"][0]["from_index"], 3)
        self.assertEqual(V.verify(stopped)["verdict"], "verified")
        full = [P.normalised_episode(e) for e in R.read_persisted(self.bundle / "episodes.jsonl")[0]]
        resumed = [P.normalised_episode(e) for e in R.read_persisted(stopped / "episodes.jsonl")[0]]
        for e in full + resumed:
            e["finbench"].pop("run_id", None)
        self.assertEqual(resumed, full)                                      # the same episodes as an uninterrupted run
        with self.assertRaisesRegex(R.RunRefused, "was finalised"):
            R.resume(stopped)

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

    def test_a_model_bundle_is_re_executed_only_against_the_recorded_local_server(self):
        cfg = {"temperature": 0.0, "response_length_limit": 512, "sampling_seed": 7, "timeout_s": 10.0}
        server = {"available": True, "build_info": "b1", "model_path": "/m/a.gguf", "n_ctx": 8192}
        manifest = {"agent": {"kind": "model", "model_id": "m", "policy": "careful", "server": server},
                    "model_config": cfg}
        with self.assertRaisesRegex(SUB.SubmissionRefused, "needs --base-url"):
            SUB._model_agent(manifest, None)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "loopback"):
            SUB._model_agent(manifest, "http://gpu-box.lan:8080/v1")
        local = "http://127.0.0.1:8081/v1"
        with mock.patch.object(R, "local_server", return_value=dict(server)):
            agent = SUB._model_agent(manifest, local)
        self.assertEqual((agent.timeout_s, agent.max_tokens, agent.sampling_seed), (10.0, 512, 7))   # the run's own
        with mock.patch.object(R, "local_server", return_value=dict(server, model_path="/m/b.gguf")), \
                self.assertRaisesRegex(SUB.SubmissionRefused, "not the one the run recorded"):
            SUB._model_agent(manifest, local)                                  # another model file
        unseeded = json.loads(json.dumps(manifest))                     # no --sampling-seed, no length cap
        del unseeded["model_config"]["sampling_seed"], unseeded["model_config"]["response_length_limit"]
        with mock.patch.object(R, "local_server", return_value=dict(server)):
            agent = SUB._model_agent(unseeded, local)
        self.assertEqual((agent.sampling_seed, agent.max_tokens, agent.timeout_s), (None, None, 10.0))
        unrecorded = json.loads(json.dumps(manifest))
        unrecorded["agent"]["server"] = {"available": False}
        with mock.patch.object(R, "local_server", return_value=dict(server)), \
                self.assertRaisesRegex(SUB.SubmissionRefused, "recorded no server description"):
            SUB._model_agent(unrecorded, local)

    def test_a_failed_entry_write_leaves_nothing_and_a_retry_succeeds(self):
        out = self.tmp / "results-d"
        real = Path.write_bytes

        def failing(path, data):
            if path.name == "entry.json":
                raise OSError(28, "No space left on device")
            return real(path, data)
        with mock.patch.object(Path, "write_bytes", failing), self.assertRaises(OSError):
            SUB.submit(self.bundle, "retry", "careful", reexecute_n=0, out=out)
        self.assertEqual(list(out.iterdir()), [])
        self.assertEqual([p.name for p in out.parent.iterdir() if p.name.startswith(".retry")], [])
        SUB.submit(self.bundle, "retry", "careful", reexecute_n=0, out=out)
        self.assertEqual(sorted(p.name for p in (out / "retry").iterdir()), ["entry.json", "record.json"])


class Builder(unittest.TestCase):
    def test_the_committed_results_are_what_the_entries_build(self):
        self.assertEqual(RES.render(RES.build()), RES.OUTPUT.read_bytes().replace(b"\r\n", b"\n"))
        built = RES.build()
        self.assertIsNone(built["ranking"])
        self.assertIn("no published study has done that yet", built["notice"])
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
