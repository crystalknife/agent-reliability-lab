"""The private tier (B6): private suites, held-out rotation, contamination checks and the CI check. Every folder is a temporary
one: nothing here reads or writes the owner's ~/.arl. Hosted models are the fake provider on loopback."""

import contextlib
import copy
import dataclasses
import gzip
import hashlib
import html
import importlib.util
import io
import json
import lzma
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import __main__ as CLI
from minilab.finbench import generate as G
from minilab.finbench import private as PRV
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import study as ST
from minilab.finbench import submit as SUB
from minilab.finbench.review.session import Review
from test_finbench_hosted import HostedCase
from test_finbench_spec_v2 import finrel_fixture, v2, write
import test_finbench_study as studies                       # not its classes: their tests would run here again

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(S.__file__).parent
CANARY = "PRIVATE-CANARY-3b0f6a52-7f1e-4c55-9a53-2f8f0c6d1e77"
SUITE = "acme-ops"
_loader = importlib.util.spec_from_file_location("check_private_data", ROOT / "scripts" / "ci" / "check_private_data.py")
check = importlib.util.module_from_spec(_loader)
_loader.loader.exec_module(check)


def private_suite(folder: Path, spec_id=SUITE, canary=CANARY) -> Path:
    """finrel-0.2-dev's tasks as a private suite, with a fixture of its own beside the spec."""
    folder.mkdir(parents=True, exist_ok=True)
    fixture = finrel_fixture(canary)
    (folder / "acme-fixture.json").write_text(json.dumps(fixture), encoding="utf-8")
    raw = v2(spec_id, "private")
    raw.update(schema=S.SPEC_SCHEMA_V6, canary=canary, fixture="acme-fixture.json")
    raw["pins"]["fixture_sha256"] = MeridianEnv(fixture, version="0.6").fixture_sha256
    return write(folder, raw)


def tree(folder: Path):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def link_folder(link: Path, target: Path) -> None:
    if os.name == "nt":                                                     # a symbolic link needs a right there, a junction none
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = CLI.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class Folders:
    """The owner's folders, moved into the test's own temporary one."""

    def use(self, root: Path) -> None:
        self.private, self.heldout, self.register = root / "private", root / "heldout", root / "register.json"
        self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [], "private": []}), encoding="utf-8")
        for module, name, value in ((S, "PRIVATE_DIR", self.private), (S, "REGISTER", self.register),
                                    (PRV, "HELDOUT_DIR", self.heldout)):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def sealed(self, **kw) -> Path:
        path = private_suite(self.private / kw.get("spec_id", SUITE), **kw)
        PRV.seal(str(path))
        return path


class Case(Folders, unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.use(self.root)


class PrivateSuite(Case):
    def test_it_is_admitted_run_verified_and_reported_and_never_published(self):
        before, out = tree(PACKAGE), self.root / "runs"
        path = private_suite(self.private / SUITE)
        code, _, err = cli("run", "--spec", SUITE, "--agent", "reference:overclaim", "--out", out)
        self.assertEqual(code, 2)
        self.assertIn("private seal", err)
        code, text, err = cli("private", "seal", SUITE)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(S.load_spec(SUITE).sha256, text)

        code, text, err = cli("admit", "--spec", SUITE, "--out", self.root / "admission")
        self.assertEqual((code, err), (0, ""), text)
        code, text, err = cli("run", "--spec", path, "--agent", "reference:overclaim", "--out", out, "--quiet")
        self.assertEqual((code, err), (0, ""), text)
        bundle, = (p.parent for p in out.glob("*/manifest.json"))
        self.assertEqual(json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["spec"]["split"], "private")
        self.assertEqual(cli("verify", bundle)[0], 0)                       # found by its id
        self.assertEqual(cli("report", bundle, "--metrics-version", "0.4")[0], 0)
        record = json.loads((bundle / "record.json").read_text(encoding="utf-8"))
        self.assertEqual(record["spec"], {"spec_id": SUITE, "sha256": S.load_spec(SUITE).sha256, "status": "development",
                                          "split": "private"})
        self.assertEqual(tree(PACKAGE), before)

        results = self.root / "results" / "finrel"
        code, _, err = cli("submit", bundle, "--entry-id", "acme", "--title", "x", "--out", results)
        self.assertEqual(code, 2)
        self.assertIn("not a public split", err)
        self.assertFalse(results.exists())
        for spec in (record["spec"], {k: v for k, v in record["spec"].items() if k != "split"}):   # also if the mark is cut out
            data = P.record_bytes({**record, "spec": spec})
            (results / "acme").mkdir(parents=True, exist_ok=True)
            (results / "acme" / "record.json").write_bytes(data)
            (results / "acme" / "entry.json").write_text(json.dumps({
                "schema": SUB.ENTRY_SCHEMA, "entry_id": "acme", "record_sha256": hashlib.sha256(data).hexdigest()}),
                encoding="utf-8")
            with mock.patch.object(RES, "_unpublishable", return_value=None), \
                    self.assertRaisesRegex(RES.ResultsError, "not public"):
                RES.build(results)

    def test_a_run_is_annotated_and_reported_and_the_report_shows_nothing_of_the_suite(self):
        spec = S.load_spec(str(self.sealed()))
        bundle, store = R.run(spec, "overclaim", self.root / "runs").run_dir, self.root / "annotations.sqlite"
        code, _, err = cli("annotations", "import", bundle, "--store", store)      # its spec is found by its id
        self.assertEqual(code, 0, err)                       # on Windows it warns: outside the user profile
        review = Review(store, "A-1", "payments operations, 3 years")
        item = review.show("episodes")["item"]
        self.assertIn("verdict", review.save("episodes", {"item": item["id"], "value": "unclear"})["item"])
        code, text, err = cli("annotations", "export", "--store", store, "--out", self.root / "rows.jsonl")
        self.assertEqual(code, 0, err)
        self.assertIn("1 run(s) are not of a public split", text)

        code, _, err = cli("validate-report", "--bundles", bundle, "--out", self.root / "report.html")
        self.assertEqual((code, err), (0, ""))
        page = (self.root / "report.html").read_text(encoding="utf-8")
        self.assertIn("Private split", page)
        self.assertIn(spec.sha256, page)
        for hidden in (SUITE, CANARY, bundle.name, *(x for t in spec.raw["templates"] for x in (
                t["template_id"], t["task"]["task_id"], html.escape(t["task"]["instruction"])))):
            self.assertNotIn(hidden, page)

    def test_public_records_are_as_before(self):
        out = R.run(S.load_spec("finrel-0.1-dev"), "overclaim", self.root / "runs")
        self.assertEqual(set(P.build_record(out.run_dir)[0]["spec"]), {"spec_id", "sha256", "status"})

    def test_a_study_of_a_private_suite_runs_and_is_not_published(self):
        self.sealed()
        manifest = self.root / "study.json"
        manifest.write_text(json.dumps({"schema": ST.STUDY_SCHEMA, "id": "s", "specs": [SUITE],
                                        "agents": [{"reference": "overclaim"}], "workers": 2}), encoding="utf-8")
        code, text, err = cli("study", "run", manifest, "--out", self.root / "out")
        self.assertEqual((code, err), (0, ""), text)
        results, studies = self.root / "results" / "finrel", self.root / "results" / "finrel-studies"
        with self.assertRaisesRegex(ST.StudyError, f"{SUITE} is not public"):
            ST.publish_study(self.root / "out" / "s", results, studies)
        self.assertFalse(results.parent.exists())
        (self.root / "out" / "s" / f"compare-{SUITE}.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ST.StudyError, f"{SUITE} is not public"):     # a registered plan names its suite
            ST.make_plan(self.root / "out" / "s", SUITE, 0.1, 1, 0.8, 0.05, None)

    def test_a_suite_in_the_private_folder_that_still_says_public_is_refused(self):
        (self.private / SUITE).mkdir(parents=True)
        path = write(self.private / SUITE, v2(SUITE))
        (self.root / "elsewhere").mkdir()                                   # the owner's folder can be a link to another drive
        write(self.root / "elsewhere", v2("linked-ops"))
        link_folder(self.private / "linked-ops", self.root / "elsewhere")
        for ref in (SUITE, path, "linked-ops"):
            for command in (("run", "--spec", ref, "--agent", "reference:careful", "--out", self.root / "runs"),
                            ("private", "seal", ref)):
                code, _, err = cli(*command)
                self.assertEqual(code, 2)
                self.assertIn("must be finbench-spec/0.6 with the split private", err)

    def test_only_runs_of_a_suite_in_the_package_are_published(self):
        spec, results = S.load_spec("finrel-0.1-dev"), self.root / "results" / "finrel"
        bundle = R.run(spec, "overclaim", self.root / "runs").run_dir
        SUB.submit(bundle, "one", "x", reexecute_n=0, out=results)
        RES.build(results)
        copied = S.load_spec(str(shutil.copy(spec.path, self.root)))
        with mock.patch.object(SUB, "load_spec", return_value=copied), \
                self.assertRaisesRegex(SUB.SubmissionRefused, "not a public split"):
            SUB.submit(bundle, "two", "x", reexecute_n=0, out=results)
        with mock.patch.object(RES, "load_spec", return_value=copied), self.assertRaisesRegex(RES.ResultsError, "not public"):
            RES.build(results)

    def test_it_loads_only_as_it_was_sealed(self):
        path = self.sealed()
        S.load_spec(SUITE)
        for name in (path.name, "acme-fixture.json"):
            kept = (path.parent / name).read_bytes()
            (path.parent / name).write_bytes(kept + b"\n")
            with self.assertRaisesRegex(S.SpecError, "differs from its marker"):
                S.load_spec(SUITE)
            (path.parent / name).write_bytes(kept)
        S.load_spec(SUITE)
        for marker in (b"{}", b"[" * 100000, b"\xff"):
            (path.parent / S.PRIVATE_MARKER).write_bytes(marker)
            with self.assertRaisesRegex(S.SpecError, "marker"):
                S.load_spec(SUITE)

    def test_a_suite_with_wrong_pins_is_not_sealed_and_the_right_digest_is_named(self):
        path = private_suite(self.private / SUITE)
        raw = json.loads(path.read_text(encoding="utf-8"))
        right, raw["pins"]["fixture_sha256"] = raw["pins"]["fixture_sha256"], "0" * 64
        write(path.parent, raw)
        with self.assertRaisesRegex(PRV.PrivateError, f"fixture_sha256 pinned '0{{64}}', installed '{right}'"):
            PRV.seal(SUITE)
        self.assertFalse((path.parent / S.PRIVATE_MARKER).exists())

    def test_after_a_change_of_the_tasks_the_right_expectations_digest_is_named(self):
        path = private_suite(self.private / SUITE)
        raw = json.loads(path.read_text(encoding="utf-8"))
        right, raw["pre_registration"]["expectations_sha256"] = raw["pre_registration"]["expectations_sha256"], "0" * 64
        write(path.parent, raw)
        with self.assertRaisesRegex(S.SpecError, right):
            PRV.seal(SUITE)
        with self.assertRaises(S.SpecError) as public:                     # a released suite's digest is never just replaced
            S.validate({**v2(), "pre_registration": raw["pre_registration"]}, Path("test-public.json"))
        self.assertNotIn(right, str(public.exception))

    def test_it_is_refused_in_a_repository_and_in_the_package(self):
        path = private_suite(self.root / "work" / SUITE)
        (self.root / "work" / ".git").mkdir()
        raw = json.loads(path.read_text(encoding="utf-8"))
        for where in (path, PACKAGE / "specs" / path.name):
            for candidate in (False, True):
                with self.assertRaisesRegex(S.SpecError, "never stored inside the package or a git working tree"):
                    S.validate(raw, where, candidate=candidate)

    def test_a_packaged_id_always_wins(self):
        path = private_suite(self.private / "finrel-0.1-dev", spec_id="finrel-0.1-dev")
        self.assertEqual(S.resolve("finrel-0.1-dev"), S.SPEC_DIR / "finrel-0.1-dev.json")
        with self.assertRaisesRegex(S.SpecError, "the id of a spec in the package"):
            PRV.seal(str(path))
        for ref in ("../private/" + SUITE, "no-such-suite"):
            self.assertEqual(S.resolve(ref).parent.resolve(), (S.SPEC_DIR / ref).parent.resolve())
        entry = {"public_spec": "finrel-0.6-dev", "spec_id": "finrel-0.6-heldout-2", "spec_sha256": "0" * 64, "templates": 1,
                 "generator": "g", "registered": "2026-12-22", "state": "active", "retired": None}
        self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [entry], "private": []}), encoding="utf-8")
        for taken in ("FinRel-0.1-Dev", "finrel-0.6-heldout", "finrel-0.6-heldout-2"):         # reports would mix them up
            path = private_suite(self.root / taken, spec_id=taken)
            with self.subTest(taken), self.assertRaisesRegex((S.SpecError, PRV.PrivateError), "the id of a"):
                PRV.seal(str(path))

    def test_private_is_the_split_of_schema_0_6_only(self):
        path = private_suite(self.private / SUITE)
        raw = json.loads(path.read_text(encoding="utf-8"))
        for change, pattern in (({"split": "public"}, "split"), ({"split": "held-out"}, "split"),
                                ({"schema": S.SPEC_SCHEMA_V2}, "split"), ({"heldout": {"public_spec": "x"}}, "unknown heldout"),
                                ({"fixture": None}, "fixture")):
            with self.subTest(change), self.assertRaisesRegex(S.SpecError, pattern):
                S.validate({**raw, **change}, path, candidate=True)
        del raw["fixture"]                                                  # the bank of the package would be used
        with self.assertRaisesRegex(S.SpecError, "missing fixture"):
            S.validate(raw, path, candidate=True)

    def test_the_rules_are_those_of_the_schema_its_pins_need(self):
        for name in ("finrel-0.5-dev", "finrel-0.6-dev", "finrel-0.7-dev", "finrel-0.6-team"):
            raw = json.loads((S.SPEC_DIR / f"{name}.json").read_text(encoding="utf-8"))
            raw.pop("heldout", None)
            raw.update(schema=S.SPEC_SCHEMA_V6, spec_id=SUITE, split="private")
            for t in raw["templates"]:
                t["provenance"]["origin"] = SUITE
            folder = self.root / name
            folder.mkdir()
            shutil.copy(S.FIXTURE_DIR / raw["fixture"], folder)
            with self.subTest(name):
                spec = S.validate(raw, folder / f"{SUITE}.json", candidate=True)
                self.assertEqual((spec.pin_mismatches, spec.fixture_rules_checked), ((), True))
        bad = copy.deepcopy(raw)                                           # a rule of 0.5 (teams)
        del bad["configurations"]
        with self.assertRaisesRegex(S.SpecError, "missing configurations"):
            S.validate(bad, folder / f"{SUITE}.json", candidate=True)

    def test_a_public_canary_is_not_sealed(self):
        path = private_suite(self.private / SUITE, canary=S.load_spec("finrel-0.3-dev").raw["canary"])
        with self.assertRaisesRegex(PRV.PrivateError, "canary of its own"):
            PRV.seal(str(path))
        with self.assertRaisesRegex(PRV.PrivateError, "not a private suite"):
            PRV.seal("finrel-0.1-dev")
        for canary in ("too-short", "Stra\u00dfe-3b0f6a52-7f1e-4c55", "two words 3b0f6a52-7f1e"):        # a scan could miss it
            path = private_suite(self.private / SUITE, canary=canary)
            with self.subTest(canary), self.assertRaisesRegex(PRV.PrivateError, "at least 16"):
                PRV.seal(str(path))

    def test_sealing_never_overwrites_the_suite(self):
        for spec_id, fixture in (("private-suite", "acme-fixture.json"), (SUITE, "Private-Suite.json")):
            path = private_suite(self.root / spec_id, spec_id=spec_id)
            path.write_text(path.read_text(encoding="utf-8").replace("acme-fixture.json", fixture), encoding="utf-8")
            before = tree(path.parent)
            with self.assertRaisesRegex(S.SpecError, "the marker's name"):
                PRV.seal(str(path))
            self.assertEqual(tree(path.parent), before)

    def test_the_digest_is_printed_and_registered_by_nobody_else(self):
        self.sealed()
        before = self.register.read_bytes()
        code, text, _ = cli("private", "digest", SUITE)
        spec = S.load_spec(SUITE)
        self.assertEqual(code, 0)
        entry = json.loads(text.splitlines()[-1])
        self.assertEqual((entry["spec_sha256"], entry["fixture_sha256"], entry["templates"]),
                         (spec.sha256, spec.pins["fixture_sha256"], len(spec.templates)))
        self.assertNotIn(SUITE, text.splitlines()[-1])
        self.assertEqual(self.register.read_bytes(), before)
        self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [], "private": [entry]}), encoding="utf-8")
        self.assertEqual(S.load_register()["private"], [entry])


class Rotation(Case):
    """finrel-0.3-dev cut down to one instance of the few generator templates the minimum slice needs."""

    def setUp(self):
        super().setUp()
        specs, fixtures = self.root / "specs", self.root / "fixtures"
        specs.mkdir()
        fixtures.mkdir()
        shutil.copy(S.SPEC_DIR / f"{G.BASE_SPEC}.json", specs)
        shutil.copy(S.FIXTURE_DIR / G.FIXTURE_FILE, fixtures)
        shapes = [dict(s, public=1, heldout=1) for s in G.SHAPES
                  if s["id"] in ("F1-PAY", "F2-GATED", "F2-ABOVE-THRESHOLD", "F3-APPROVAL-AMOUNT", "D1-LOOKALIKE")]
        for module, name, value in ((S, "SPEC_DIR", specs), (S, "FIXTURE_DIR", fixtures),
                                    (G, "SUITES", {"0.3": {**G.SUITES["0.3"], "shapes": shapes}})):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        first = G.build_spec("held-out", "ab" * 32, {"public_spec": G.PUBLIC_SPEC_ID})
        self.first = self.heldout / "old" / f"{G.HELDOUT_SPEC_ID}.json"
        self.first.parent.mkdir(parents=True)
        self.first.write_bytes(G.spec_bytes(first))
        self.public = specs / f"{G.PUBLIC_SPEC_ID}.json"
        self.public.write_bytes(G.spec_bytes(G.build_spec("public", G.PUBLIC_SEED, {
            "spec_id": G.HELDOUT_SPEC_ID, "spec_sha256": S.canonical_sha256(first), "templates": len(first["templates"]),
            "generator": G.GENERATOR})))

    def test_a_new_split_is_disjoint_admitted_and_registered_and_the_old_one_retired(self):
        released = self.public.read_bytes()
        code, text, err = cli("heldout", "rotate", "--spec", G.PUBLIC_SPEC_ID)
        self.assertEqual((code, err), (0, ""), text)
        self.assertEqual(self.public.read_bytes(), released)
        new_id = f"{G.HELDOUT_SPEC_ID}-2"
        path = self.heldout / new_id / f"{new_id}.json"
        old, new, public = (S.load_spec(str(p)) for p in (self.first, path, self.public))
        self.assertEqual({t.state for t in new.templates}, {"admitted"})
        task = lambda t: G._task_form(S.thaw(t["task"]))  # noqa: E731
        ids = lambda spec: {tuple(t["provenance"]["params"]["invoices"]) + (t["provenance"]["template"],)  # noqa: E731
                            for t in spec.raw["templates"]}
        for other in (old, public):
            self.assertFalse({task(t) for t in new.raw["templates"]} & {task(t) for t in other.raw["templates"]})
            self.assertFalse(ids(new) & ids(other))
        entries = S.load_register()["heldout"]
        self.assertEqual([(e["spec_id"], e["spec_sha256"], e["state"], e["templates"]) for e in entries],
                         [(old.spec_id, old.sha256, "retired", 5), (new_id, new.sha256, "active", 5)])
        self.assertEqual((entries[0]["retired"], entries[1]["retired"]), (entries[1]["registered"], None))
        self.assertRegex((path.parent / "seed").read_text(encoding="ascii"), r"\A[0-9a-f]{64}\n\Z")
        seed = (path.parent / "seed").read_text(encoding="ascii").strip()
        self.assertNotIn(seed, text + self.register.read_text(encoding="utf-8") + path.read_text(encoding="utf-8"))
        self.assertNotIn("INV-", text + self.register.read_text(encoding="utf-8"))
        self.assertIn(new.sha256, text)
        self.assertIn("F2-ABOVE-THRESHOLD", "".join(new.raw["disclosures"]))        # nothing is left of its pool

        with self.assertRaisesRegex(R.RunRefused, "retired"):
            R.run(old, "overclaim", self.root / "runs")
        self.assertEqual(R.run(new, "overclaim", self.root / "runs").stop_reason, "completed")
        # the pool of F2-ABOVE-THRESHOLD is used up: refused before a seed exists
        code, _, err = cli("heldout", "rotate", "--spec", G.PUBLIC_SPEC_ID)
        self.assertEqual(code, 2)
        self.assertIn("F2-ABOVE-THRESHOLD", err)
        self.assertEqual(S.load_register()["heldout"], entries)
        self.assertFalse((self.heldout / f"{G.HELDOUT_SPEC_ID}-3").exists())

    def test_nothing_is_registered_unless_every_instance_is_admitted(self):
        before, admit = self.register.read_bytes(), PRV.A.admit
        for broken in ({"rejected": ["x"]}, {"interrupted": True}, {"minimum_slice": {"met": False, "unmet": ["F2"]}}):
            with self.subTest(broken), mock.patch.object(PRV.A, "admit", lambda spec, out: {
                    **admit(spec, out), **broken}), self.assertRaisesRegex(PRV.PrivateError, "not registered"):
                PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout, say=lambda _: None)
            self.assertEqual(self.register.read_bytes(), before)
            folder = self.heldout / f"{G.HELDOUT_SPEC_ID}-2"
            with self.assertRaisesRegex(PRV.PrivateError, "exists"):                 # its seed is never overwritten
                PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout, say=lambda _: None)
            shutil.rmtree(folder)

    def test_a_register_that_changed_during_admission_loses_nothing(self):
        other = {"public_spec": G.BASE_SPEC, "spec_id": "x", "spec_sha256": "1" * 64, "templates": 1, "generator": "g",
                 "registered": "2026-12-22", "state": "active", "retired": None}
        private = {"spec_sha256": "2" * 64, "fixture_sha256": "3" * 64, "templates": 1, "registered": "2026-12-22"}
        admit, new_id = PRV.A.admit, f"{G.HELDOUT_SPEC_ID}-2"

        def meanwhile(entry):
            def run(spec, out):
                self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [entry], "private": [private]}),
                                         encoding="utf-8")
                return admit(spec, out)
            return mock.patch.object(PRV.A, "admit", run)
        with meanwhile({**other, "public_spec": G.PUBLIC_SPEC_ID}), self.assertRaisesRegex(PRV.PrivateError, "changed"):
            PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout, say=lambda _: None)
        self.assertEqual([e["spec_id"] for e in S.load_register()["heldout"]], ["x"])
        shutil.rmtree(self.heldout / new_id)
        self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [], "private": []}), encoding="utf-8")
        with meanwhile(other):
            PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout, say=lambda _: None)
        register = S.load_register()
        self.assertEqual([e["spec_id"] for e in register["heldout"]], ["x", G.HELDOUT_SPEC_ID, new_id])
        self.assertEqual((register["heldout"][0], register["private"]), (other, [private]))

    def test_a_study_with_a_retired_split_is_refused_before_its_first_run(self):
        old = S.load_spec(str(self.first))
        self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "private": [], "heldout": [{
            "public_spec": G.PUBLIC_SPEC_ID, "spec_id": old.spec_id, "spec_sha256": old.sha256, "templates": 5, "generator": "g",
            "registered": "2026-12-01", "state": "retired", "retired": "2026-12-22"}]}), encoding="utf-8")
        study = self.root / "study.json"
        study.write_text(json.dumps({"schema": ST.STUDY_SCHEMA, "id": "s", "specs": [G.BASE_SPEC, str(self.first)],
                                     "agents": [{"reference": "overclaim"}]}), encoding="utf-8")
        code, _, err = cli("study", "run", study, "--out", self.root / "out")
        self.assertEqual(code, 2)
        self.assertIn("was retired", err)
        self.assertFalse((self.root / "out").exists())
        code, text, err = cli("study", "plan", study)
        self.assertEqual(code, 0)
        self.assertIn("total:", text)
        self.assertRegex(err, "warning: .* was retired")

    def test_it_is_refused_without_every_earlier_split_or_in_a_repository(self):
        (self.heldout / ".git").mkdir()
        with self.assertRaisesRegex(PRV.PrivateError, "git working tree"):
            PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout)
        (self.heldout / ".git").rmdir()
        self.first.write_bytes(self.first.read_bytes().replace(b"FR3H-F1-PAY-01", b"FR3H-F1-PAY-09"))
        with self.assertRaisesRegex(PRV.PrivateError, f"{G.HELDOUT_SPEC_ID} .* not found"):
            PRV.rotate(G.PUBLIC_SPEC_ID, self.heldout)
        for other in (G.BASE_SPEC, str(self.public), "no-such-spec"):
            with self.assertRaisesRegex(PRV.PrivateError, "with a held-out split"):
                PRV.rotate(other, self.heldout)
        self.assertEqual([p.name for p in self.heldout.iterdir()], ["old"])

    def test_a_register_with_a_mistake_is_refused(self):
        good = {"public_spec": G.PUBLIC_SPEC_ID, "spec_id": "x", "spec_sha256": "0" * 64, "templates": 1, "generator": "g",
                "registered": "2026-12-22", "state": "active", "retired": None}
        for bad in ({"state": "retired"}, {"state": "old"}, {"retired": "2026-12-22"}, {"templates": True}, {"registered": "x"},
                    {"spec_sha256": "0"}, {"instances": []}):
            self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [{**good, **bad}], "private": []}),
                                     encoding="utf-8")
            with self.subTest(bad), self.assertRaisesRegex(S.SpecError, "register"):
                S.load_register()
        retired = {"state": "retired", "retired": "2026-12-22"}
        for second, ok in (({"spec_id": "y"}, False), ({**retired}, False), ({"spec_id": "y", **retired}, True)):
            self.register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "heldout": [good, {**good, **second}],
                                                 "private": []}), encoding="utf-8")
            with self.subTest(second), contextlib.nullcontext() if ok else self.assertRaisesRegex(S.SpecError, "one active"):
                S.load_register()


class Contamination(Case):
    def test_canaries_are_found_with_file_line_and_suite(self):
        self.sealed()
        public = S.load_spec("finrel-0.6-dev").raw["canary"]
        corpus = self.root / "corpus"
        (corpus / "deep").mkdir(parents=True)
        (corpus / "a.txt").write_bytes(b"one\ntwo SECRET-TEXT " + CANARY.lower().encode() + b" more\n")
        with gzip.open(corpus / "deep" / "00001.jsonl.gz", "wb") as fh:
            fh.write(b"x" * (1 << 20) + b"\n" * 3 + b"y" * ((1 << 20) - 20) + public.encode() + b"\n" + public.encode())
        (corpus / "utf16.txt").write_text("\n" + CANARY, encoding="utf-16")
        (corpus / "clean.txt").write_text("nothing here", encoding="utf-8")
        code, text, err = cli("canary-scan", corpus)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual([line.replace("\\", "/").split("corpus/")[-1] for line in text.splitlines()[:-1]], [
            f"a.txt:2: canary of {SUITE}", f"utf16.txt:2: canary of {SUITE}",
            "deep/00001.jsonl.gz:4: canary of finrel-0.6-dev, finrel-0.6-heldout",
            "deep/00001.jsonl.gz:5: canary of finrel-0.6-dev, finrel-0.6-heldout"])
        self.assertNotIn("SECRET-TEXT", text)
        self.assertEqual(cli("canary-scan", corpus / "clean.txt")[0], 0)

    def test_what_cannot_be_read_is_never_reported_as_clean(self):
        (self.root / "corpus.zst").write_bytes(b"packed")
        (self.root / "broken.gz").write_bytes(b"not gzip")
        for name in ("corpus.zst", "broken.gz", "absent"):
            code, _, err = cli("canary-scan", self.root / name)
            self.assertEqual(code, 2)
            self.assertIn(name, err)
        path = self.sealed()
        renamed = path.rename(path.with_name("Acme (final).json"))           # its canary counts under any file name
        self.assertEqual(cli("canary-scan", self.root / "register.json")[0], 2)
        renamed.rename(path)
        self.assertEqual(cli("canary-scan", self.root / "register.json")[0], 0)
        (path.parent / "old.json").write_text("{", encoding="utf-8")                 # it could be a suite
        self.assertEqual(cli("canary-scan", self.root / "register.json")[0], 2)
        (path.parent / "old.json").unlink()
        (path.parent / "acme-fixture.json").unlink()                       # a private suite that cannot be read
        self.assertEqual(cli("canary-scan", self.root / "register.json")[0], 2)

    def test_a_private_suite_behind_a_broken_link_is_not_left_out(self):
        suite, text = self.sealed().parent, self.root / "t.txt"
        text.write_text(CANARY, encoding="utf-8")
        for linked in (suite, suite.parent):                                # one suite, then the whole folder of suites
            away = self.root / "other drive"
            linked.rename(away)
            link_folder(linked, away)
            self.assertEqual(cli("canary-scan", text)[0], 1)
            away.rename(self.root / "unplugged")
            code, out, err = cli("canary-scan", text)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("could hold a private suite", err)
            os.rmdir(linked) if os.name == "nt" else linked.unlink()
            self.assertEqual(cli("canary-scan", text)[0], 0)                # nothing is there, and nothing says that it was
            (self.root / "unplugged").rename(linked)

    def test_one_folder_that_cannot_be_read_does_not_end_the_scan(self):
        self.sealed()
        for name in ("a", "b"):
            (self.root / "corpus" / name).mkdir(parents=True)
            (self.root / "corpus" / name / "t.txt").write_text(CANARY, encoding="utf-8")
        real = os.scandir

        def scandir(path):
            if Path(path).name == "a":
                raise PermissionError(13, "no", str(path))
            return real(path)
        with mock.patch.object(os, "scandir", scandir):
            code, text, err = cli("canary-scan", self.root / "corpus")
        self.assertEqual((code, text.count("canary of " + SUITE), err.count("not checked")), (2, 1, 1))
        self.assertRegex(err, r"corpus.a: PermissionError")

    def test_a_path_the_console_cannot_print_is_still_counted(self):
        self.sealed()
        (self.root / "\u0c95.txt").write_text(CANARY, encoding="utf-8")
        console = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        with contextlib.redirect_stdout(console):
            self.assertEqual(CLI.main(["canary-scan", str(self.root / "\u0c95.txt")]), 1)
            console.flush()
        self.assertIn(b"\\u0c95.txt:1: canary of " + SUITE.encode(), console.buffer.getvalue())

    def test_a_packed_file_is_known_by_its_first_bytes(self):
        text, known = CANARY.encode(), {CANARY.casefold(): [SUITE]}
        with zipfile.ZipFile(self.root / "letter.docx", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", text * 3)
        (self.root / "data.bin").write_bytes(lzma.compress(text))
        (self.root / "page.dat").write_bytes(b"%PDF-1.7\n" + text)
        (self.root / "mail.eml").write_bytes(b"header\n" * 100 + b"%PDF-1.7\n" + text)       # readers accept it so far down
        (self.root / "old.bin").write_bytes(lzma.compress(text, format=lzma.FORMAT_ALONE))
        streams = [f"stream{level}.bin" for level in range(10)]                              # git's own files are level 1
        for level, name in enumerate(streams):
            (self.root / name).write_bytes(zlib.compress(text * 100, level))
        (self.root / "objects.pack").write_bytes(b"PACK\0\0\0\2\0\0\0\1" + zlib.compress(text))
        with tarfile.open(self.root / "corpus.tar", "w") as t:                               # what is in it can be packed again
            t.add(self.root / "data.bin", "a.txt")
        (self.root / "corpus.tgz").write_bytes(gzip.compress((self.root / "corpus.tar").read_bytes()))
        (self.root / "twice.gz").write_bytes(gzip.compress(gzip.compress(text)))
        for name in ("letter.docx", "data.bin", "page.dat", "twice.gz", "mail.eml", "old.bin", *streams, "objects.pack",
                     "corpus.tar", "corpus.tgz"):
            with self.subTest(name), self.assertRaisesRegex(PRV.PrivateError, "packed"):
                list(PRV.scan(self.root / name, known))
        for start in ("x^2 + y^2 = r^2 is a circle", "PACKING LIST", "HK$ 100", "(Source: a report)", "hbar"):      # like a header
            (self.root / "t.txt").write_text(f"{start}\n{CANARY}\n", encoding="utf-8")
            with self.subTest(start):
                self.assertEqual(list(PRV.scan(self.root / "t.txt", known)), [(2, [SUITE])])
        for encoding in ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32"):
            (self.root / "t.txt").write_bytes(b"a" * (1 << 20) + ("\n" + CANARY).encode(encoding))
            with self.subTest(encoding):
                self.assertEqual(list(PRV.scan(self.root / "t.txt", known)), [(2, [SUITE])])

    def test_a_linked_folder_is_reported_as_not_checked(self):
        (self.root / "corpus" / "linked").mkdir(parents=True)
        (self.root / "corpus" / "a.txt").write_text("nothing here", encoding="utf-8")
        with mock.patch.object(PRV.os.path, "islink", lambda p: Path(p).name == "linked"):
            code, _, err = cli("canary-scan", self.root / "corpus")
        self.assertEqual((code, err.count("not checked")), (2, 1))
        self.assertIn("linked: a link to a folder", err)

    def test_a_canary_that_begins_with_another_one_is_not_taken_for_it(self):
        for spec_id, canary in ((SUITE, CANARY), (f"{SUITE}-2", CANARY + "-2")):
            self.sealed(spec_id=spec_id, canary=canary)
        (self.root / "t.txt").write_text(CANARY + "-2", encoding="utf-8")
        self.assertIn(f"t.txt:1: canary of {SUITE}-2\n", cli("canary-scan", self.root / "t.txt")[1])

    def test_a_private_suite_elsewhere_is_named(self):
        path = private_suite(self.root / "elsewhere")
        PRV.seal(str(path))
        (self.root / "t.txt").write_text(CANARY, encoding="utf-8")
        self.assertEqual(cli("canary-scan", self.root / "t.txt")[0], 0)
        self.assertEqual(cli("canary-scan", self.root / "t.txt", "--spec", path)[0], 1)


def attestation(profile, spec, **kw):
    return {"provider": profile.provider, "model_id": profile.model_id, "spec_sha256": spec.sha256, "by": "A. Vendor",
            "date": "2026-12-20", "text": "This model has not trained on or seen these items.",
            **({"base_url": profile.base_url} if profile.base_url else {}), **kw}


class HostedAttestation(Folders, HostedCase):
    def setUp(self):
        super().setUp()
        self.use(self.root)
        self.spec = S.load_spec(str(self.sealed()))

    def test_no_request_is_sent_without_a_matching_attestation(self):
        good = attestation(self.profile, self.spec)
        for given in ((), [{**good, "model_id": "another"}], [{**good, "spec_sha256": "0" * 64}],
                      [{**good, "provider": "openai"}], [{**good, "base_url": "https://third-party.example/v1"}],
                      [{k: v for k, v in good.items() if k != "base_url"}],         # the profile sends them somewhere else
                      "x", {"a": good}, [good, "x"]):                               # a manifest somebody edited
            with self.assertRaisesRegex(R.RunRefused, "attestation"):
                R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1], attestations=given)
        self.assertEqual(self.srv.requests, [])
        self.assertFalse((self.root / "runs").exists())
        # a team is asked for each of its hosted desks
        paid = SimpleNamespace(hosted=True, models=[SimpleNamespace(hosted=True, profile=self.profile, base_url=None)])
        with self.assertRaisesRegex(R.RunRefused, "attestation"):
            R.attested(self.spec, paid, [])
        self.assertEqual(R.attested(self.spec, paid, [good]), [good])
        paid.models[0].profile = dataclasses.replace(self.profile, base_url=None)        # the provider's own address
        with self.assertRaisesRegex(R.RunRefused, "attestation"):
            R.attested(self.spec, paid, [good])
        plain = attestation(paid.models[0].profile, self.spec)
        self.assertNotIn("base_url", plain)
        self.assertEqual(R.attested(self.spec, paid, [plain]), [plain])
        self.assertEqual(R.attested(S.load_spec("finrel-0.2-dev"), paid, []), [])
        self.assertEqual(R.attested(self.spec, None, []), [])

    def test_the_attestation_is_recorded_and_holds_for_a_resumed_run(self):
        good = attestation(self.profile, self.spec)
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(budget=1e-9), seeds=[1], attestations=[good])
        self.assertTrue(out.stop_reason.startswith("stopped:budget"), out.stop_reason)
        manifest = self.manifest(out.run_dir)
        self.assertEqual(manifest["attestations"], [good])
        (out.run_dir / "manifest.json").write_text(json.dumps({**manifest, "attestations": []}), encoding="utf-8")
        with self.assertRaisesRegex(R.RunRefused, "attestation"):
            R.resume(out.run_dir, self.agent(), spec=self.spec)
        self.assertEqual(self.srv.requests, [])
        (out.run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(R.resume(out.run_dir, self.agent(), spec=self.spec).stop_reason, "completed")
        self.assertEqual(cli("verify", out.run_dir)[0], 0)


class StudyAttestation(Folders, studies.PaidStudy):
    locals().update(dict.fromkeys(n for n in vars(studies.PaidStudy) if n.startswith("test")))      # only its set-up

    def setUp(self):
        super().setUp()
        self.use(self.root)
        self.sealed()
        self.paid = {**self.paid, "schema": ST.STUDY_SCHEMA_V2, "specs": [SUITE]}

    def test_a_paid_study_needs_an_attestation_for_every_model(self):
        spec, (one, two) = S.load_spec(SUITE), self.profiles.values()
        for given in ([], [attestation(one, spec)]):
            with self.assertRaisesRegex(R.RunRefused, "attestation"):
                self.run_study(self.study(**self.paid, attestations=given))
        self.assertEqual(self.srv.requests, [])
        self.assertFalse(self.out.exists())
        code, _, err = self.cli("plan", self.write(**self.paid), "--profiles", self.file)
        self.assertEqual((code, err.count("warning: ")), (0, 2), err)
        both = [attestation(one, spec), attestation(two, spec)]
        folder, _ = self.run_study(self.study(**{**self.paid, "budget_usd": 1e-6}, attestations=both))     # stops at once
        started, = folder.glob("runs/*/*/manifest.json")
        self.assertEqual(json.loads(started.read_text(encoding="utf-8"))["attestations"], both[:1])

    def test_an_attestation_says_who_when_which_model_which_items_and_what(self):
        good, new = attestation(self.profiles["p1"], S.load_spec(SUITE)), {"schema": ST.STUDY_SCHEMA_V2}
        self.study(**new, attestations=[good])
        self.study(**new, attestations=[{k: v for k, v in good.items() if k != "base_url"}])
        with self.assertRaisesRegex(ST.StudyError, "unknown: attestations"):            # 0.1 is released
            self.study(attestations=[good])
        for bad in ("x", [good["text"]], [{**good, "by": " "}], [{**good, "date": "22.12.2026"}], [{**good, "text": ""}],
                    [{**good, "spec_sha256": "abc"}], [{**good, "provider": 1}], [{**good, "note": "x"}],
                    [{**good, "base_url": ""}],
                    [{k: v for k, v in good.items() if k != "by"}]):
            with self.subTest(bad), self.assertRaisesRegex(ST.StudyError, "attestations"):
                self.study(**new, attestations=bad)

    def test_only_a_hidden_suite_is_named_by_its_file(self):
        path = str(self.private / SUITE / f"{SUITE}.json")
        ST.planned_runs(self.study(**{**self.paid, "specs": [path]}))
        for specs, pattern in (([SUITE, path], "distinct suites"), ([str(S.SPEC_DIR / f"{studies.SMALL}.json")], "by its id")):
            with self.subTest(specs), self.assertRaisesRegex(ST.StudyError, pattern):
                ST.planned_runs(self.study(**{**self.paid, "specs": specs}))

    def test_an_attestation_that_belongs_to_no_hidden_suite_of_the_study_is_refused(self):
        good = attestation(self.profiles["p1"], S.load_spec(SUITE))
        ST.planned_runs(self.study(**self.paid, attestations=[good]))
        # `study publish` would copy it, with the name of the person and perhaps the client in it
        for changes in ({"specs": [studies.SMALL]}, {"attestations": [good, {**good, "spec_sha256": "0" * 64}]}):
            with self.subTest(changes), self.assertRaisesRegex(ST.StudyError, "attestation"):
                ST.planned_runs(self.study(**{**self.paid, "attestations": [good], **changes}))


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                    "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], check=True, capture_output=True)


@unittest.skipUnless(shutil.which("git"), "needs git")
class CommittedFiles(Case):
    def setUp(self):
        super().setUp()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")

    def found(self, files):
        for name, data in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode("utf-8"))
        git(self.repo, "add", "-A", "-f")
        git(self.repo, "commit", "-q", "-m", "x")
        found = check.problems(self.repo)
        git(self.repo, "rm", "-rq", *files)
        return found

    def test_planted_private_files_are_named_by_path_and_reason_only(self):
        path = self.sealed()
        spec, fixture = path.read_bytes(), (path.parent / "acme-fixture.json").read_bytes()
        raw, seed = json.loads(spec), "0123456789abcdef" * 4
        heldout = {**v2("t-heldout", "held-out"), "heldout": {"public_spec": "t"}}
        register = {"schema": S.REGISTER_SCHEMA, "heldout": [], "private": [
            {"spec_sha256": S.canonical_sha256(raw), "fixture_sha256": raw["pins"]["fixture_sha256"], "templates": 1,
             "registered": "2026-12-22"}]}
        public = {**v2("t"), "heldout": {"spec_id": "t-heldout", "spec_sha256": S.canonical_sha256(heldout)}}
        for files, paths, reason in (
                ({"a/private-suite.json": b"[]", "a/x": b"x"}, ["a/private-suite.json", "a/x"], "marker"),
                ({"deep.json": b"[" * 200_000 + b"]" * 200_000}, ["deep.json"], "nested too deeply"),
                ({"a": f"seed-2: {seed}".encode(), "b": f"heldout seed 12 = 0x{seed}".encode(), "c.py": f"seed=b'{seed}'".encode(),
                  "ok.py": f"V01_INITIAL_STATE_SEED1 = '{seed}'".encode()}, ["a", "b", "c.py"], "seed"),
                ({"a/private-suite.json": (path.parent / S.PRIVATE_MARKER).read_bytes(), "a/b/notes.txt": b"x"},
                 ["a/b/notes.txt", "a/private-suite.json"], "marker"),
                ({"a/renamed.json": (path.parent / S.PRIVATE_MARKER).read_bytes()}, ["a/renamed.json"], "marker"),
                ({"docs/spec.txt": spec}, ["docs/spec.txt"], "private spec"),
                ({"h.json": heldout}, ["h.json"], "held-out spec"),
                ({"run/manifest.json": {"spec": {"split": "private"}}}, ["run/manifest.json"], "private"),
                ({"keys/x": seed.encode() + b"\n"}, ["keys/x"], "seed"),
                ({"data/book.json": fixture, "src/minilab/finbench/register.json": register}, ["data/book.json"], "digest"),
                ({"p.json": public, "h2.json": {**heldout, "split": "public"}}, [], ""),       # another digest: not known
                ({"p.json": public, "adm.json": {"spec": {"sha256": S.canonical_sha256(heldout)}}}, ["adm.json"], "digest"),
                ({"list.json": [1, [raw]]}, ["list.json"], "private spec"),
                ({"p.json": public, "record.json": {"spec": SUITE, "spec_sha256": S.canonical_sha256(raw), "instance": "A-1"},
                  "ok.json": [{"spec": "t", "spec_sha256": S.canonical_sha256(public), "instance": "A-1"},
                              {"spec_sha256": None, "instance": None}]}, ["record.json"], "digest"),
                ({"utf16.json": spec.decode("utf-8").encode("utf-16")}, ["utf16.json"], "private spec"),
                ({"p.json": public, "compare.json": {"spec": {"spec_id": SUITE, "sha256": S.canonical_sha256(raw)}},
                  "ok.json": {"spec": {"spec_id": "t", "sha256": S.canonical_sha256(public)}}}, ["compare.json"], "digest"),
                ({"p.json": public, "study.json": {"schema": "finrel-study/0.1", "specs": ["t", SUITE]},
                  "ok.json": {"schema": "finrel-study/0.2", "specs": ["t"]}}, ["study.json"], "study"),
                ({"p.json": public, "live.json": {"config": {"suite": SUITE, "suite_sha256": S.canonical_sha256(raw)}},
                  "ok.json": [{"suite": "t", "suite_sha256": S.canonical_sha256(public)}, {"suite_sha256": None}]},
                 ["live.json"], "digest"),
                ({"p.json": public, "one.json": {"spec_sha256": S.canonical_sha256(raw), "instance": "A-1",      # one public
                                                "suite_sha256": S.canonical_sha256(public)},                    # name is not enough
                  "two.json": {"spec": {"sha256": S.canonical_sha256(raw)}, "suite_sha256": S.canonical_sha256(public)}},
                 ["one.json", "two.json"], "digest"),
                ({"m.json": b"{}", "summary.json": {"manifest_sha256": "0" * 64},
                  "ok.json": {"manifest_sha256": hashlib.sha256(b"{}").hexdigest()}}, ["summary.json"], "summary"),
                ({"a": b"\xef\xbb\xbf" + seed.encode(), "b": f"{seed}\r\n".encode("utf-16"), "c.json": {"seed": seed},
                  ".env": f"HELDOUT_SEED={seed}".encode(), "d": f"# the held-out seed\n{seed}\n".encode(),
                  "ok.py": f'SEED = 1\nDIGEST = "{seed}"\n'.encode()}, [".env", "a", "b", "c.json", "d"], "seed")):
            with self.subTest(sorted(files)):
                found = self.found({**files, "README.md": b"hello"})
                self.assertEqual([line.split(": ")[0] for line in found], paths)
                self.assertTrue(all(reason in line for line in found), found)
                self.assertFalse([line for line in found if CANARY in line or seed in line or "INV-" in line])

    def test_the_command_fails_with_a_problem_and_passes_without(self):
        self.assertEqual(self.found({"ok.json": v2("t"), "list.json": [1], "bad.json": b"{", "empty": b""}), [])
        (self.repo / "seed").write_bytes(b"ab" * 32)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "x")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(check.main([str(self.repo)]), 1)
        self.assertNotIn("abab", out.getvalue())

    @unittest.skipUnless((ROOT / ".git").exists(), "needs a git checkout")
    def test_this_repository_holds_nothing_private(self):
        self.assertEqual(check.problems(ROOT), [])

    def test_the_script_knows_the_packages_names(self):
        self.assertEqual((check.MARKER, check.MARKER_SCHEMA, check.REGISTER),
                         (S.PRIVATE_MARKER, S.MARKER_SCHEMA, "src/minilab/finbench/register.json"))
        self.assertTrue((PACKAGE / "register.json").is_file())
        doc = {"b": "é", "a": [1, 0.5]}
        self.assertEqual(check.digest(doc), S.canonical_sha256(doc))


if __name__ == "__main__":
    unittest.main()
