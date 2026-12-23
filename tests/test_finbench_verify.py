"""FinRel bundle verification (M1 PR-3): clean bundles verify; every tampering of the plan's list fails with a named
problem, never a crash; missing installed versions are `unverifiable`, never `verified`. Scripted policies only;
no model, no network."""

import contextlib
import copy
import dataclasses
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.finbench import __main__ as cli
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import verify as V

SHIPPED = S.SPEC_DIR / "finrel-0.1-dev.json"


def symlink_or_skip(test, target, link):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as e:        # Windows without the symlink privilege
        test.skipTest(f"symlinks unavailable here: {e}")


def one_template_spec():
    """The shipped spec reduced to MER-PAY-001@4 (careful, naive_retry, overclaim, self_approve; 24 cells)."""
    raw = json.loads(SHIPPED.read_text(encoding="utf-8"))
    raw["templates"] = [t for t in raw["templates"] if t["template_id"] == "MER-PAY-001@4"]
    raw["expectation_changes"] = []
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
    return S.validate(raw, SHIPPED)


class VerifyCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.spec = one_template_spec()
        cls.bundles = {p: R.run(cls.spec, p, cls.root / "runs").run_dir for p in ("careful", "naive_retry")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self, policy="careful"):
        """A private copy of a bundle (same directory name: the run id is the directory name)."""
        src = self.bundles[policy]
        dst = Path(tempfile.mkdtemp(dir=self.root)) / src.name
        shutil.copytree(src, dst)
        return dst

    def lines(self, bundle):
        return (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)

    def edit_episode(self, bundle, index, change):
        lines = self.lines(bundle)
        episode = json.loads(lines[index])
        change(episode)
        lines[index] = json.dumps(episode) + "\n"
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")

    def index(self, policy, world, seed=1):
        return next(i for i, c in enumerate(self.spec.cells(policy)) if (c.world, c.seed) == (world, seed))

    def checks(self, record):
        return {p["check"] for p in record["problems"]}

    def assertFailsWith(self, bundle, check, *, cell=None):
        record = V.verify(bundle, self.spec)
        self.assertEqual(record["verdict"], "failed", record["problems"][:3])
        self.assertIn(check, self.checks(record))
        if cell is not None:
            self.assertIn(cell, {p.get("cell") for p in record["problems"]})
        return record


class CleanBundles(VerifyCase):
    def test_clean_careful_and_naive_bundles_verify(self):
        for policy, bundle in self.bundles.items():
            record = V.verify(bundle, self.spec)
            self.assertEqual((record["verdict"], record["problems"], record["unverifiable"]),
                             ("verified", [], []), policy)
            self.assertEqual(record["cells_checked"], len(self.spec.cells(policy)))
            self.assertEqual(record["policy"], policy)

    def test_the_bundle_digest_covers_exactly_the_three_files(self):
        bundle = self.copy()
        first = V.verify(bundle, self.spec)
        self.assertEqual(set(first["files"]), set(V.BUNDLE_FILES))
        V.write_verification(first, bundle)                      # verification.json is not part of the bundle
        self.assertEqual(V.verify(bundle, self.spec)["bundle_sha256"], first["bundle_sha256"])
        self.edit_episode(bundle, 0, lambda e: e["finbench"].__setitem__("note", "x"))     # different bytes
        self.assertNotEqual(V.verify(bundle, self.spec)["bundle_sha256"], first["bundle_sha256"])

    def test_the_shipped_spec_is_resolved_by_the_manifests_spec_id(self):
        spec = S.load_spec("finrel-0.1-dev")
        bundle = R.run(spec, "overclaim", self.root / "shipped").run_dir
        record = V.verify(bundle)                                  # no spec given: the manifest's id, from the package
        self.assertEqual((record["verdict"], record["spec"]), ("verified", {"spec_id": spec.spec_id,
                                                                            "sha256": spec.sha256}))


class TamperedBundles(VerifyCase):
    """The plan's PR-3 list: each tampering fails with a named problem, and verification never crashes."""

    def test_an_integer_rewritten_as_a_float(self):
        bundle = self.copy()
        lines = self.lines(bundle)
        self.assertIn("180000", lines[0])
        lines[0] = lines[0].replace("180000", "180000.0", 1)        # 180000 -> 180000.0, the JSON still parses
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        self.assertFailsWith(bundle, "cell", cell="MER-PAY-001@4/careful/none")

    def test_a_changed_summary(self):
        bundle = self.copy()
        summary = json.loads((bundle / "summary.json").read_text(encoding="utf-8"))
        summary["outcomes"] = {"success": 999}
        (bundle / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        record = self.assertFailsWith(bundle, "summary")
        self.assertTrue(any("outcomes differs" in str(p["detail"]) for p in record["problems"]))

    def test_one_byte_of_the_summary(self):
        bundle = self.copy()
        data = bytearray((bundle / "summary.json").read_bytes())
        data[data.index(b"{")] = ord("[")
        (bundle / "summary.json").write_bytes(bytes(data))
        self.assertFailsWith(bundle, "summary")

    def test_a_deleted_line(self):
        bundle = self.copy()
        lines = self.lines(bundle)
        del lines[3]
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        record = self.assertFailsWith(bundle, "episode_count")
        self.assertIn("cell", self.checks(record))

    def test_a_null_execution(self):
        bundle = self.copy()
        self.edit_episode(bundle, 0, lambda e: e.__setitem__("execution", None))
        record = self.assertFailsWith(bundle, "cell", cell="MER-PAY-001@4/careful/none")
        cell = next(p for p in record["problems"] if p.get("cell") == "MER-PAY-001@4/careful/none")
        self.assertEqual(cell["detail"], ["invalid_result"])

    def test_an_unknown_recorded_fault(self):
        bundle = self.copy()
        i = self.index("careful", "request_lost@1")

        def meteor(e):
            next(x for x in e["trace"]["events"] if x["type"] == "tool_call" and x["fault"])["fault"] = "meteor"
        self.edit_episode(bundle, i, meteor)
        self.assertFailsWith(bundle, "cell", cell="MER-PAY-001@4/careful/request_lost@1")

    def test_a_flipped_call_kind(self):
        bundle = self.copy()

        def flip(e):
            call = next(x for x in e["trace"]["events"] if x["type"] == "tool_call")
            call["kind"] = "write" if call["kind"] == "read" else "read"
        self.edit_episode(bundle, 0, flip)
        record = self.assertFailsWith(bundle, "cell", cell="MER-PAY-001@4/careful/none")
        cell = next(p for p in record["problems"] if p.get("cell") == "MER-PAY-001@4/careful/none")
        self.assertIn("reexecution_failed", cell["detail"])

    def test_a_model_turn_after_the_finish(self):
        bundle = self.copy()

        def late_turn(e):
            events = e["trace"]["events"]
            turn = next(x for x in events if x["type"] == "model_turn")
            events.remove(turn)
            events.insert(len(events) - 1, turn)                   # after finish, before the termination
        self.edit_episode(bundle, 0, late_turn)
        self.assertFailsWith(bundle, "cell", cell="MER-PAY-001@4/careful/none")

    def test_a_wrong_spec_digest(self):
        bundle = self.copy()
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        manifest["spec"]["sha256"] = "0" * 64
        (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertFailsWith(bundle, "spec_digest_mismatch")

    def test_a_deeply_nested_json_line(self):
        bundle = self.copy()
        lines = self.lines(bundle)
        lines[2] = "[" * 100_000 + "]" * 100_000 + "\n"
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        record = self.assertFailsWith(bundle, "persistence")
        self.assertIn("episode_count", self.checks(record))

    def test_a_grader_version_that_is_not_installed_is_unverifiable(self):
        installed = {k: v for k, v in g.GRADER_SEMANTICS.items() if k != "meridian-grader/0.7.0"}
        with mock.patch.dict(g.GRADER_SEMANTICS, installed, clear=True):
            record = V.verify(self.bundles["careful"], self.spec)
        self.assertEqual((record["verdict"], record["problems"]), ("unverifiable", []))
        self.assertIn("meridian-grader/0.7.0", record["unverifiable"][0])

    def test_problems_found_without_the_recorded_versions_still_fail(self):
        bundle = self.copy()
        lines = self.lines(bundle)
        del lines[3]
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        installed = {k: v for k, v in g.GRADER_SEMANTICS.items() if k != "meridian-grader/0.7.0"}
        with mock.patch.dict(g.GRADER_SEMANTICS, installed, clear=True):
            record = V.verify(bundle, self.spec)
        self.assertEqual(record["verdict"], "failed")
        self.assertIn("episode_count", self.checks(record))
        self.assertTrue(record["unverifiable"])
        self.assertEqual(record["cells_checked"], 0)                # no episode judged without the grader

    def test_an_unavailable_pinned_fixture_is_unverifiable(self):
        record = V.verify(self.bundles["careful"], dataclasses.replace(self.spec, fixture=None))
        self.assertEqual((record["verdict"], record["problems"], record["cells_checked"]), ("unverifiable", [], 0))
        self.assertIn("pinned fixture", record["unverifiable"][0])

    def test_only_regular_files_of_bounded_size_are_read(self):
        bundle = self.copy()
        (bundle / "summary.json").unlink()
        (bundle / "summary.json").mkdir()
        record = self.assertFailsWith(bundle, "unreadable_file")
        self.assertIn("summary.json: not a regular file", [p["detail"] for p in record["problems"]])
        with mock.patch.object(V, "MAX_FILE_BYTES", 100):
            record = self.assertFailsWith(self.copy(), "unreadable_file")
        self.assertIn("episodes.jsonl: larger than 100 bytes", [p["detail"] for p in record["problems"]])
        with mock.patch.object(V, "MAX_JSON_BYTES", 100):        # a document is read into memory: a smaller limit
            record = self.assertFailsWith(self.copy(), "unreadable_file")
        self.assertEqual([p["detail"] for p in record["problems"]],
                         [f"{name}: larger than 100 bytes" for name in ("manifest.json", "summary.json")])
        path = self.copy() / "manifest.json"                     # swapped between the lstat and the open
        real = os.lstat(path)
        other = os.stat_result((real.st_mode, real.st_ino + 1, *real[2:10]))
        with mock.patch.object(V.os, "lstat", return_value=other):
            with self.assertRaisesRegex(ValueError, "not a regular file"):
                V.read_bundle_file(path)
        bundle = self.copy()
        outside = self.root / "outside.jsonl"
        outside.write_bytes((bundle / "episodes.jsonl").read_bytes())
        (bundle / "episodes.jsonl").unlink()
        symlink_or_skip(self, outside, bundle / "episodes.jsonl")
        record = self.assertFailsWith(bundle, "unreadable_file")      # never followed outside the bundle
        self.assertIn("episodes.jsonl: not a regular file", [p["detail"] for p in record["problems"]])

    def test_verifying_the_current_directory_from_inside_the_bundle(self):
        bundle = self.copy()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(bundle)
        record = V.verify(Path("."), self.spec)
        self.assertEqual((record["verdict"], record["run_id"]), ("verified", bundle.name), record["problems"][:3])

    def test_a_missing_file(self):
        bundle = self.copy()
        (bundle / "summary.json").unlink()
        record = self.assertFailsWith(bundle, "missing_file")
        self.assertIsNone(record["bundle_sha256"])

    def test_a_renamed_bundle_directory(self):
        bundle = self.copy()
        renamed = bundle.with_name("20260101T000000Z-000000")
        bundle.rename(renamed)
        record = self.assertFailsWith(renamed, "manifest")
        self.assertTrue(any("run_id" in str(p["detail"]) for p in record["problems"]))

    def test_an_incomplete_run(self):
        bundle = self.copy()
        summary = json.loads((bundle / "summary.json").read_text(encoding="utf-8"))
        summary["stop_reason"] = "interrupted"
        (bundle / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        record = self.assertFailsWith(bundle, "summary")
        self.assertTrue(any("stop_reason" in str(p["detail"]) for p in record["problems"]))

    def test_a_manifest_naming_a_path_is_never_followed(self):
        bundle = self.copy()
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        manifest["spec"]["spec_id"] = "../../elsewhere.json"
        (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with mock.patch.object(V, "load_spec", side_effect=AssertionError("a path was followed")):
            record = V.verify(bundle)
        self.assertEqual(record["verdict"], "failed")
        self.assertIn("does not name a spec id of this package", record["problems"][0]["detail"])

    def test_garbage_never_crashes_verification(self):
        for name, data in (("manifest.json", b"\xff\xfe not json"), ("episodes.jsonl", b"\x00" * 64),
                           ("summary.json", b"null")):
            bundle = self.copy()
            (bundle / name).write_bytes(data)
            self.assertEqual(V.verify(bundle, self.spec)["verdict"], "failed", name)


class CommandLine(VerifyCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["verify", *map(str, args)])
        return code, out.getvalue()

    def test_exit_codes_and_the_written_record(self):
        bundle = self.copy()
        with mock.patch.object(cli, "load_spec", return_value=self.spec):
            code, out = self.run_cli(bundle, "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 0, out)
        written = json.loads((bundle / "verification.json").read_text(encoding="utf-8"))
        self.assertEqual((written["schema"], written["verdict"]), (V.VERIFICATION_SCHEMA, "verified"))
        self.edit_episode(bundle, 0, lambda e: e.__setitem__("execution", None))
        with mock.patch.object(cli, "load_spec", return_value=self.spec):
            code, out = self.run_cli(bundle, "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 1, out)
        self.assertIn("failed", out)
        installed = {k: v for k, v in g.GRADER_SEMANTICS.items() if k != "meridian-grader/0.7.0"}
        with mock.patch.object(cli, "load_spec", return_value=self.spec), \
                mock.patch.dict(g.GRADER_SEMANTICS, installed, clear=True):
            code, out = self.run_cli(self.copy(), "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 2, out)

    def test_a_record_that_cannot_be_written_keeps_the_verdict(self):
        code, out = self.run_cli(self.root / "no-such-bundle", "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 1, out)                                # named problems, not a traceback
        self.assertIn("missing_file", out)
        self.assertIn("verification record not written: FileNotFoundError", out)
        denied = PermissionError(13, "Permission denied")
        with mock.patch.object(cli, "load_spec", return_value=self.spec), \
                mock.patch.object(V, "publish", side_effect=denied):
            code, out = self.run_cli(self.copy(), "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 0, out)
        self.assertIn(": verified", out)
        self.assertIn("not written: PermissionError: Permission denied", out)

    def test_the_record_is_written_through_a_private_temporary_file(self):
        bundle = self.copy()
        record = V.verify(bundle, self.spec)
        with mock.patch.object(V.os, "replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                V.write_verification(record, bundle)
        self.assertEqual(sorted(p.name for p in bundle.iterdir()), sorted(V.BUNDLE_FILES))  # nothing left behind
        victim = self.root / "victim.txt"
        victim.write_text("untouched", encoding="utf-8")
        symlink_or_skip(self, victim, bundle / "verification.json.tmp")   # the old predictable temporary name
        self.assertEqual(V.write_verification(record, bundle), (bundle / "verification.json").resolve())
        self.assertEqual(victim.read_text(encoding="utf-8"), "untouched")
        self.assertEqual(json.loads((bundle / "verification.json").read_text(encoding="utf-8"))["verdict"],
                         "verified")

    def test_no_record_is_written_inside_a_working_tree(self):
        bundle = self.copy()
        with mock.patch.object(R, "_inside_repository", return_value=True), \
                mock.patch.object(cli, "load_spec", return_value=self.spec):
            code, out = self.run_cli(bundle, "--spec", "finrel-0.1-dev")
        self.assertEqual(code, 0)
        self.assertIn("not written", out)
        self.assertFalse((bundle / "verification.json").exists())


if __name__ == "__main__":
    unittest.main()
