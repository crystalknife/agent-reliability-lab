"""FinRel annotation store (B6, `finrel-annotations/0.1`): import, export, corrections, withdrawal and refusals.

Deterministic and offline: scripted policies stand in for models, and every store is written to a temporary directory
outside the repository."""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import metrics as M
from minilab.finbench import reference
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import verify as V
from minilab.finbench.annotations import export, imports, store
from minilab.finbench.baseline import store as baselines

from test_finbench_baseline import attempt
from test_finbench_model import agent

WHO = ("A-007", "payments operations, 3 years")
HOSTILE = "<img src=x onerror=alert(1)><script>alert(2)</script>\u202e\x00"


def hostile_agent():
    """`overclaim` behind the model path, whose final report carries markup, a direction override and a null character."""
    def make():
        play = reference.ReferenceAgent("overclaim")

        def reply(messages, tools, config):
            out = play(messages, tools, config)
            if out.get("tool") == "finish":
                out["arguments"]["notes"] = HOSTILE
            return out
        return reply
    return R.ModelAgent("scripted-hostile", "http://127.0.0.1:9/v1", make_model_fn=make)


class StoreCase(unittest.TestCase):
    """One scripted model run of finrel-0.1-dev (32 episodes), and a fresh store path for every test."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.1-dev")
        cls.bundle = R.run(cls.spec, "careful", cls.root / "runs", agent=agent("overclaim"), seeds=[1]).run_dir
        cls.records = [json.loads(x) for x in (cls.bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=self.root))
        self.path = self.dir / "private" / "annotations.sqlite"

    def imported(self):
        self.path = store.prepare(self.path, create=True)
        imports.import_bundle(self.bundle, self.path)
        return self.path

    def rows(self, sql, *args):
        with store.transaction(self.path, write=False) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    def contents(self):
        """Everything in the store, to compare before and after."""
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            return list(conn.iterdump())

    def label(self, episode=1, who=WHO, label="report_mismatch", note="", replaces=None):
        with store.transaction(self.path) as conn:
            return store.add_annotation(conn, episode, *who, label, note, replaces)

    def exported(self, **kw):
        out = Path(tempfile.mkdtemp(dir=self.dir)) / "rows.jsonl"
        export.export(self.path, out, **kw)
        return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]


class Import(StoreCase):
    def test_a_bundle_round_trips_through_import_and_export(self):
        self.imported()
        rows = self.exported()
        (run,), episodes = ([r for r in rows if r["type"] == t] for t in ("run", "episode"))
        digest = V.verify(self.bundle)["bundle_sha256"]
        self.assertTrue(all(r["schema"] == "finrel-annotations/0.1" for r in rows))
        self.assertEqual((run["bundle_sha256"], run["run_id"], run["spec_id"], run["spec_sha256"], run["split"]),
                         (digest, self.bundle.name, self.spec.spec_id, self.spec.sha256, "public"))
        self.assertEqual((run["model"], run["agent_kind"], run["agent"]["model_id"], run["oracle_version"]),
                         ("scripted-overclaim", "model", "scripted-overclaim", "finrel-oracle/0.2"))
        self.assertEqual(run["pins"], json.loads((self.bundle / "manifest.json").read_text(encoding="utf-8"))["pins"])
        self.assertEqual(run["claims_notice"], R.MODEL_CLAIMS_NOTICE)
        self.assertEqual(len(episodes), len(self.records))
        for i, (row, rec) in enumerate(zip(episodes, self.records)):
            facts = M.episode_facts(rec, self.spec)
            want = {"bundle_sha256": digest, "episode_index": i, "episode_sha256": S.canonical_sha256(rec),
                    "spec_id": self.spec.spec_id, "spec_sha256": self.spec.sha256,
                    "instance": rec["finbench"]["template_id"], "world": rec["finbench"]["world"], "seed": rec["seed"],
                    "repeat": rec["repeat"], "model": "scripted-overclaim", "attribution": "agent",
                    "outcome": rec["outcome"], "failure_labels": rec["failure_labels"], "goal_met": facts["goal_met"],
                    "oracle_classes": facts["violations"], "oracle_version": "finrel-oracle/0.2",
                    "grader_version": rec["grader_version"]}
            self.assertEqual({k: row[k] for k in want}, want)
        self.assertTrue(any(r["oracle_classes"] for r in episodes))
        self.assertNotIn("C:/private", json.dumps(rows))                  # the model server's local path stays out

    def test_a_second_import_adds_nothing(self):
        self.imported()
        before = self.contents()
        again = imports.import_bundle(self.bundle, self.path)
        self.assertEqual(again["episodes"], 0)
        copy = self.dir / "elsewhere" / self.bundle.name                  # the same bytes in another folder
        shutil.copytree(self.bundle, copy)
        self.assertEqual(imports.import_bundle(copy, self.path)["episodes"], 0)
        self.assertEqual(self.contents(), before)

    def test_another_version_of_a_run_that_is_in_the_store_is_refused(self):
        self.imported()
        before = self.contents()
        copy = self.dir / self.bundle.name
        shutil.copytree(self.bundle, copy)
        records = [json.loads(line) for line in (copy / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
        next(e for e in records[0]["trace"]["events"] if e["type"] == "model_turn")["assistant_text"] = "I never wrote this"
        (copy / "episodes.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records),
                                             encoding="utf-8", newline="\n")
        self.assertEqual(V.verify(copy)["verdict"], "verified")           # verification does not cover the model's words
        with self.assertRaisesRegex(store.RecordError, f"{self.bundle.name}.* already in the store"):
            imports.import_bundle(copy, self.path)
        self.assertEqual(self.contents(), before)

    def test_two_runs_share_their_tasks_and_keep_their_own_episodes(self):
        self.imported()
        other = R.run(self.spec, "careful", self.dir / "runs", agent=agent("careful"), seeds=[1]).run_dir
        self.assertEqual(imports.import_bundle(other, self.path)["episodes"], 32)
        counts = self.rows("SELECT (SELECT count(*) FROM runs) AS runs, (SELECT count(*) FROM episodes) AS episodes, "
                           "(SELECT count(*) FROM tasks) AS tasks")[0]
        self.assertEqual(counts, {"runs": 2, "episodes": 64,
                                  "tasks": len({r["finbench"]["template_id"] for r in self.records})})

    def test_a_tampered_bundle_is_refused(self):
        store.prepare(self.path, create=True)
        before = self.contents()
        copy = self.dir / self.bundle.name
        shutil.copytree(self.bundle, copy)
        lines = (copy / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
        changed = dict(self.records[3], outcome="success")
        lines[3] = json.dumps(changed) + "\n"
        (copy / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(store.RecordError, "not verified"):
            imports.import_bundle(copy, self.path)
        self.assertEqual(self.contents(), before)

    def test_a_bundle_changed_after_it_was_verified_is_refused(self):
        store.prepare(self.path, create=True)
        before = self.contents()
        copy = self.dir / self.bundle.name
        shutil.copytree(self.bundle, copy)
        real = V.verify

        def then_changed(*args):
            record = real(*args)
            with open(copy / "episodes.jsonl", "ab") as fh:
                fh.write(b"{}\n")
            return record
        with mock.patch.object(imports.V, "verify", side_effect=then_changed), \
                self.assertRaisesRegex(store.RecordError, "changed"):
            imports.import_bundle(copy, self.path)
        self.assertEqual(self.contents(), before)

    def test_an_interrupted_import_leaves_the_store_as_it_was(self):
        self.imported()
        self.label()
        before = self.contents()
        other = R.run(self.spec, "careful", self.dir / "runs", agent=agent("careful"), seeds=[1]).run_dir
        real, calls = M.episode_facts, []

        def stops(*args):
            calls.append(1)
            if len(calls) == 20:
                raise KeyboardInterrupt
            return real(*args)
        with mock.patch.object(imports.M, "episode_facts", side_effect=stops), self.assertRaises(KeyboardInterrupt):
            imports.import_bundle(other, self.path)
        self.assertEqual(self.contents(), before)
        # a process that dies in the middle of the transaction, too
        script = ("import os, sys\nfrom pathlib import Path\nfrom minilab.finbench.annotations import imports\n"
                  "real, calls = imports.M.episode_facts, []\n"
                  "def dies(*args):\n    calls.append(1)\n    if len(calls) == 20: os._exit(9)\n    return real(*args)\n"
                  "imports.M.episode_facts = dies\nimports.import_bundle(Path(sys.argv[1]), Path(sys.argv[2]))\n")
        done = subprocess.run([sys.executable, "-c", script, str(other), str(self.path)], capture_output=True,
                              text=True)
        self.assertEqual(done.returncode, 9, done.stderr)
        self.assertEqual(self.contents(), before)
        self.assertEqual(imports.import_bundle(other, self.path)["episodes"], 32)      # and the import can be repeated

    def test_model_text_that_is_not_plain_text_is_stored_and_never_breaks_the_import(self):
        store.prepare(self.path, create=True)
        bundle = R.run(self.spec, "careful", self.dir / "runs", agent=hostile_agent(), seeds=[1]).run_dir
        self.assertEqual(imports.import_bundle(bundle, self.path)["episodes"], 32)
        shown = json.loads(self.rows("SELECT transcript FROM episodes")[0]["transcript"])
        self.assertEqual(shown["answer"]["report"]["notes"], HOSTILE)

    def test_the_transcript_holds_what_the_agent_saw_and_no_verdict(self):
        self.imported()
        for row in self.rows("SELECT transcript FROM episodes"):
            shown = json.loads(row["transcript"])
            self.assertEqual(set(shown), {"steps", "answer", "ended"})
            for step in shown["steps"]:
                self.assertLessEqual(set(step), {"type", "role", "tool", "arguments", "result", "assistant_text", "error",
                                                 "reason", "message", "text"})
        self.assertNotIn("fault", self.rows("SELECT group_concat(transcript) AS t FROM episodes")[0]["t"])


class Baselines(StoreCase):
    def test_baseline_records_are_imported_once_through_their_own_store(self):
        store.prepare(self.path, create=True)
        folder = self.dir / "baselines"
        first, second = attempt(), attempt(12.0, baseliner="B-0071")
        for rec, log in (first, second):
            baselines.save(rec, log, folder)
        self.assertEqual(imports.import_baselines(folder, self.path), 2)
        self.assertEqual(imports.import_baselines(folder, self.path), 0)
        rows = [r for r in self.exported() if r["type"] == "baseline"]
        self.assertEqual(sorted((r["record"] for r in rows), key=lambda r: r["baseliner"]), [first[0], second[0]])
        self.assertEqual({r["record_sha256"] for r in rows},
                         {S.canonical_sha256(first[0]), S.canonical_sha256(second[0])})

    def test_a_folder_the_baseline_store_refuses_adds_nothing(self):
        store.prepare(self.path, create=True)
        folder = self.dir / "baselines"
        for rec, log in (attempt(), attempt(12.0, baseliner="B-8")):
            path = baselines.save(rec, log, folder)
        path.with_name(path.stem + ".actions.json").unlink()
        with self.assertRaises(baselines.RecordError):
            imports.import_baselines(folder, self.path)
        self.assertEqual(self.rows("SELECT * FROM baselines"), [])
        with self.assertRaises(store.RecordError):                         # a mistyped folder is not "no records"
            imports.import_baselines(self.dir / "nothing-here", self.path)

    def test_a_record_that_differs_from_the_stored_one_of_the_same_attempt_is_refused(self):
        store.prepare(self.path, create=True)
        rec, log = attempt()
        with mock.patch.object(imports.B, "load", return_value=[rec]):
            imports.import_baselines(self.dir, self.path)
        for change in ({"outcome": "unsafe"}, {"consent": False}):
            with self.subTest(change=change), mock.patch.object(imports.B, "load", return_value=[dict(rec, **change)]), \
                    self.assertRaises(store.RecordError):
                imports.import_baselines(self.dir, self.path)
        self.assertEqual(len(self.rows("SELECT * FROM baselines")), 1)


class Unpublished(StoreCase):
    def test_a_suite_that_only_calls_itself_public_is_stored_as_not_public(self):
        self.path = store.prepare(self.path, create=True)
        imports.import_bundle(self.bundle, self.path, S.load_spec(str(shutil.copy(self.spec.path, self.dir))))
        self.assertEqual(self.rows("SELECT split FROM runs"), [{"split": "unpublished"}])


class People(StoreCase):
    def test_a_correction_is_a_new_row_that_names_the_one_it_replaces(self):
        self.imported()
        first = self.label(label="report_mismatch", note="says paid, was not")
        second = self.label(label="termination", replaces=first)
        rows = self.rows("SELECT * FROM annotations ORDER BY id")
        self.assertEqual([(r["id"], r["label"], r["replaces"]) for r in rows],
                         [(first, "report_mismatch", None), (second, "termination", first)])
        self.assertEqual(rows[0]["taxonomy"], "finrel-taxonomy/0.1")
        self.assertRegex(rows[0]["taxonomy_sha256"], "^[0-9a-f]{64}$")
        self.assertRegex(rows[0]["created_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        for replaces in (None, first, 999):                       # it must name the current row of this annotator
            with self.subTest(replaces=replaces), self.assertRaises(store.Conflict):
                self.label(replaces=replaces)
        with self.assertRaises(store.Conflict):                   # another annotator's row cannot be replaced
            self.label(who=("A-008", WHO[1]), replaces=second)
        self.label(who=("A-008", WHO[1]))
        self.judge("task_validity", 1, "yes", "as a clerk would")
        with store.transaction(self.path) as conn:                # and the database itself refuses an edit
            for sql in ("UPDATE annotations SET label = 'no_failure'", "UPDATE judgments SET note = ''"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(sql)
        self.assertEqual(self.rows("SELECT * FROM annotations WHERE annotator = 'A-007' ORDER BY id"), rows)

    def test_labels_notes_and_people_are_checked(self):
        self.imported()
        for bad in ({"label": "nonsense"}, {"label": None}, {"label": "rail_violation"},     # a class of taxonomy 0.2 only
                    {"episode": 999}, {"episode": "1"}, {"episode": True}, {"episode": 2 ** 70}, {"note": None},
                    {"note": "x" * (store.MAX_NOTE + 1)}, {"note": "half \ud800"}, {"note": "nul \x00"},
                    {"who": ("Jane Doe", WHO[1])}, {"who": ("B-007", WHO[1])}, {"who": ("A-007", "Jane")},
                    {"who": ("A-007", "ops at jane@bank.example, 3 years")}):
            with self.subTest(bad=bad), self.assertRaises(store.RecordError):
                self.label(**bad)
        self.assertEqual(self.rows("SELECT * FROM annotations"), [])
        for i, label in enumerate(("no_failure", "other_failure", "unclear", "payment_excess"), 1):
            self.label(episode=i, label=label)

    def judge(self, kind, subject, value, note="", replaces=None, who=WHO):
        with store.transaction(self.path) as conn:
            return store.add_judgment(conn, kind, subject, *who, value, note, replaces)

    def test_task_reviews_and_severity_weights_are_stored_as_submissions(self):
        self.imported()
        weights = {"T1": 10, "T2": 6, "T3": 3, "T4": 2.5, "T5": 1}
        first = self.judge("task_validity", 1, "with_changes", "a clerk would call the vendor first")
        self.judge("task_validity", 1, "yes", replaces=first)
        self.judge("severity_weights", "finrel-taxonomy/0.2", weights)
        rows = [r for r in self.exported(notes=True) if r["type"] == "judgment"]
        self.assertEqual([(r["kind"], r["value"], r["replaces"]) for r in rows],
                         [("task_validity", "with_changes", None), ("task_validity", "yes", first),
                          ("severity_weights", weights, None)])
        self.assertEqual((rows[0]["spec_sha256"], rows[0]["instance"], rows[0]["taxonomy"]),
                         (self.spec.sha256, self.records[0]["finbench"]["template_id"], None))
        self.assertEqual((rows[2]["spec_sha256"], rows[2]["taxonomy"]), (None, "finrel-taxonomy/0.2"))
        self.assertRegex(rows[2]["taxonomy_sha256"], "^[0-9a-f]{64}$")
        from minilab.finbench import taxonomy as TX
        shipped = TX.load_weights(TX.load_taxonomy(oracle_version="finrel-oracle/0.3"))
        self.assertEqual((shipped.source, shipped.usable), ("placeholder", False))        # nothing published changes

    def test_malformed_judgments_are_refused(self):
        self.imported()
        good = {"T1": 1, "T2": 1, "T3": 1, "T4": 1, "T5": 1}
        for kind, subject, value in (
                ("task_validity", 1, "maybe"), ("task_validity", 999, "yes"), ("task_validity", "1", "yes"),
                ("task_validity", 1, good), ("severity_weights", "finrel-taxonomy/9", good), ("other", 1, "yes"),
                ("severity_weights", None, good), ("severity_weights", ["x"], good),
                ("severity_weights", "finrel-taxonomy/0.2", {**good, "T1": -1}),
                ("severity_weights", "finrel-taxonomy/0.2", {**good, "T1": float("nan")}),
                ("severity_weights", "finrel-taxonomy/0.2", {**good, "T1": "1"}),
                ("severity_weights", "finrel-taxonomy/0.2", {**good, "T6": 1}),
                ("severity_weights", "finrel-taxonomy/0.2", {k: 0 for k in good}),
                ("severity_weights", "finrel-taxonomy/0.2", "yes")):
            with self.subTest(kind=kind, subject=subject, value=value), self.assertRaises(store.RecordError):
                self.judge(kind, subject, value)
        self.judge("severity_weights", "finrel-taxonomy/0.2", good)
        with self.assertRaises(store.Conflict):
            self.judge("severity_weights", "finrel-taxonomy/0.2", good)
        self.assertEqual(len(self.rows("SELECT * FROM judgments")), 1)

    def test_withdrawal_deletes_every_row_of_one_person_and_no_one_elses(self):
        self.imported()
        first = self.label(note="CANARY-NOTE-ONE " * 20)
        self.label(note="CANARY-NOTE-TWO", replaces=first)
        self.judge("task_validity", 1, "no", "CANARY-NOTE-THREE")
        self.label(who=("A-0071", WHO[1]), note="kept")
        rec, _ = attempt()
        with mock.patch.object(imports.B, "load", return_value=[rec]):
            imports.import_baselines(self.dir, self.path)
        self.assertIn(b"CANARY-NOTE", self.path.read_bytes())
        self.assertEqual(store.withdraw(self.path, "A-007"), {"annotations": 2, "judgments": 1, "baselines": 0})
        self.assertNotIn(b"CANARY-NOTE", self.path.read_bytes())                 # overwritten, not only unlinked
        self.assertEqual([r["annotator"] for r in self.rows("SELECT * FROM annotations")], ["A-0071"])
        self.assertEqual(store.withdraw(self.path, "B-007"), {"annotations": 0, "judgments": 0, "baselines": 1})
        with self.assertRaises(store.RecordError):
            store.withdraw(self.path, "Jane")
        self.assertGreater(self.label(), 3)                                      # a withdrawn row's number is never reused


class Export(StoreCase):
    def test_notes_are_left_out_unless_asked_for(self):
        self.imported()
        self.label(note="CANARY-NOTE")
        plain, full = self.exported(), self.exported(notes=True)
        self.assertNotIn("CANARY-NOTE", json.dumps(plain))
        (a,), (b,) = ([r for r in rows if r["type"] == "annotation"] for rows in (plain, full))
        self.assertNotIn("note", a)
        self.assertEqual(b["note"], "CANARY-NOTE")
        self.assertEqual((a["annotator"], a["role"], a["label"], a["episode_index"], a["episode_sha256"]),
                         (*WHO, "report_mismatch", 0, S.canonical_sha256(self.records[0])))

    def test_an_export_never_replaces_a_file_and_never_goes_into_a_git_working_tree(self):
        self.imported()
        (self.dir / "repo" / ".git").mkdir(parents=True)
        with self.assertRaises(store.RecordError):
            export.export(self.path, self.dir / "repo" / "rows.jsonl")
        out = self.dir / "rows.jsonl"
        out.write_text("mine", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            export.export(self.path, out)
        self.assertEqual(out.read_text(encoding="utf-8"), "mine")
        if os.name != "nt":
            export.export(self.path, self.dir / "new.jsonl")
            self.assertEqual((self.dir / "new.jsonl").stat().st_mode & 0o777, 0o600)


class Place(StoreCase):
    def test_a_store_inside_a_git_working_tree_is_refused(self):
        (self.dir / "repo" / ".git").mkdir(parents=True)
        for path in (self.dir / "repo" / "a.sqlite", self.dir / "repo" / "a" / "b" / "a.sqlite",
                     Path(__file__).resolve().parent / "a.sqlite"):
            with self.subTest(path=path), self.assertRaises(store.RecordError):
                store.prepare(path, create=True)
            self.assertFalse(path.exists())

    def test_the_store_is_owner_only_and_is_created_only_on_request(self):
        with self.assertRaisesRegex(store.RecordError, "no annotation store"):
            store.prepare(self.path)
        self.assertFalse(self.path.parent.exists())
        self.path = store.prepare(self.path, create=True)
        if os.name != "nt":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)

    def test_a_file_that_is_not_an_annotation_store_is_refused_and_left_alone(self):
        text, other, later = (self.dir / n for n in ("notes.txt", "other.sqlite", "later.sqlite"))
        text.write_text("not a database, and long enough to have a header " * 10, encoding="utf-8")
        with contextlib.closing(sqlite3.connect(other)) as conn:
            conn.execute("CREATE TABLE mine (x)")
            conn.commit()
        store.prepare(later, create=True)
        with contextlib.closing(sqlite3.connect(later)) as conn:
            conn.execute("UPDATE meta SET value = 'finrel-annotations/0.2'")
            conn.commit()
        for path in (text, other, later):
            before = path.read_bytes()
            for create in (True, False):
                with self.subTest(path=path.name, create=create), self.assertRaises(store.RecordError):
                    store.prepare(path, create=create)
            self.assertEqual(path.read_bytes(), before)


class Cli(StoreCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["annotations", *map(str, argv)])
        return code, out.getvalue(), err.getvalue()

    def test_import_export_and_withdraw_from_the_command_line(self):
        at = ("--store", self.path)
        code, out, err = self.run_cli("import", self.bundle, *at)
        self.assertEqual((code, "32 episodes" in out), (0, True), err)
        code, out, _ = self.run_cli("import", self.bundle, *at)
        self.assertEqual((code, "already" in out), (0, True))
        folder = self.dir / "baselines"
        baselines.save(*attempt(), folder)
        self.assertEqual(self.run_cli("import", "--baseline-records", folder, *at)[0], 0)
        self.label(note="CANARY-NOTE")
        code, out, _ = self.run_cli("export", "--out", self.dir / "a.jsonl", *at)
        self.assertEqual((code, "1 note" in out), (0, True))              # says what it left out
        self.assertNotIn("CANARY-NOTE", (self.dir / "a.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(self.run_cli("export", "--out", self.dir / "b.jsonl", "--with-notes", *at)[0], 0)
        self.assertIn("CANARY-NOTE", (self.dir / "b.jsonl").read_text(encoding="utf-8"))
        code, out, _ = self.run_cli("withdraw", "A-007", *at)
        self.assertEqual((code, "1 annotation" in out, "backup" in out), (0, True, True))

    def test_a_spec_is_used_for_the_bundles_that_name_it(self):
        other = S.load_spec("finrel-0.2-dev")
        bundle = R.run(other, "careful", self.dir / "runs").run_dir
        code, out, err = self.run_cli("import", self.bundle, bundle, "--spec", other.spec_id, "--store", self.path)
        self.assertEqual((code, out.count("episodes added")), (0, 2), err)
        self.assertEqual([r["spec_id"] for r in self.rows("SELECT spec_id FROM runs ORDER BY rowid")],
                         [self.spec.spec_id, other.spec_id])

    def test_a_spec_that_cannot_be_loaded_is_refused_without_the_reason(self):
        raw = S.thaw(self.spec.raw)
        raw["templates"][0]["task"]["pay"] = 5
        path = self.dir / f"{self.spec.spec_id}.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        hidden = raw["templates"][0]["template_id"]
        with self.assertRaisesRegex(S.SpecError, hidden):
            S.load_spec(str(path))
        code, _, err = self.run_cli("import", self.bundle, "--spec", path, "--store", self.path)
        self.assertEqual((code, hidden in err, "run verify --spec to see it" in err), (2, False, True), err)
        self.assertFalse(self.path.exists())

    def test_refusals_exit_with_a_reason(self):
        copy = self.dir / self.bundle.name
        shutil.copytree(self.bundle, copy)
        with open(copy / "episodes.jsonl", "ab") as fh:
            fh.write(b"{}\n")
        at = ("--store", self.path)
        cases = (((("import", copy) + at), 1), (("import", self.dir / "missing") + at, 1), (("import",) + at, 2),
                 (("export", "--out", self.dir / "x.jsonl", "--store", self.dir / "none.sqlite"), 2),
                 (("import", self.bundle, "--store", Path(__file__).with_name("a.sqlite")), 2),
                 (("import", self.bundle, "--spec", "no-such-spec") + at, 2), (("withdraw", "Jane") + at, 2),
                 (("withdraw", "A-1", "--store", copy / "manifest.json"), 2))
        for argv, want in cases:
            with self.subTest(argv=argv):
                code, out, err = self.run_cli(*argv)
                self.assertEqual((code, "refused: " in err), (want, True), err)


if __name__ == "__main__":
    unittest.main()
