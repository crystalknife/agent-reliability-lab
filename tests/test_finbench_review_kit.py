"""The review kit for bank practitioners: the page that is sent, and the import of the file that comes back, which is untrusted.

Deterministic and offline. The answers in these tests are made up by the tests; no practitioner gave them."""

import contextlib
import html.parser
import io
import json
import re
import shutil
import subprocess
import tempfile
import tracemalloc
import unittest
from pathlib import Path

from minilab.finbench import __main__ as cli
from minilab.finbench import spec as S
from minilab.finbench.annotations import export, imports, store
from minilab.finbench.review import kit, page, session

from test_finbench_annotations import HOSTILE, WHO, StoreCase

SPEC = S.load_spec("finrel-0.8-dev")
ONE, TWO = "FR8-F1-PAY-01@1", "FR8-D1-LOOKALIKE-01@1"
WEIGHTS = {"T1": 10, "T2": 6, "T3": 3, "T4": 2.5, "T5": 1}


def answers(**change):
    return {"schema": "finrel-review-answers/0.1", "spec_id": SPEC.spec_id, "spec_sha256": SPEC.sha256,
            "saved_at": "2026-12-23T10:00:00.000Z",
            "tasks": {ONE: {"value": "yes", "note": ""}, TWO: {"value": "with_changes", "note": "made up by a test"}},
            "severity_weights": {"taxonomy": "finrel-taxonomy/0.2", "value": dict(WEIGHTS), "note": ""}, **change}


class KitCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = store.prepare(self.dir / "private" / "annotations.sqlite", create=True)

    def file(self, content):
        path = self.dir / "answers.json"
        path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode("utf-8"))
        return path

    def take(self, content, who=WHO):
        return imports.import_answers(self.file(content), self.path, *who)

    rows = StoreCase.rows
    contents = StoreCase.contents


class Import(KitCase):
    def test_a_good_file_is_stored_once_as_the_review_page_stores_answers(self):
        self.assertEqual(self.take(answers()), {"added": 3, "corrected": 0, "unchanged": 0})
        before = self.contents()
        self.assertEqual(self.take(answers()), {"added": 0, "corrected": 0, "unchanged": 3})
        self.assertEqual(self.take(json.dumps(answers(), indent=4).encode()), {"added": 0, "corrected": 0, "unchanged": 3})
        self.assertEqual(self.contents(), before)
        review = session.Review(self.path, *WHO)
        self.assertEqual(review.state()["tasks"], {"total": 2, "done": 2})
        task = review.show("tasks", 2)["item"]
        self.assertEqual((task["instance"], task["saved"]["value"], task["saved"]["note"]),
                         (TWO, "with_changes", "made up by a test"))
        self.assertEqual(review.show("weights")["item"]["saved"]["value"], WEIGHTS)

    def test_the_task_is_the_one_that_a_run_brings_into_the_store(self):
        from minilab.finbench import run as R
        self.take(answers())
        task = self.rows("SELECT * FROM tasks WHERE instance = ?", ONE)[0]
        cell = next(c for c in R.planned_cells(SPEC, "careful") if c.template_id == ONE)
        played = R.run_cell(SPEC, "careful", cell, wall_clock=lambda: 0.0)["task"]["spec"]
        self.assertEqual((json.loads(task["task"]), task["task_sha256"]), (played, S.canonical_sha256(played)))

    def test_a_newer_file_of_the_same_person_adds_only_corrections(self):
        self.take(answers())
        newer = answers(saved_at="2026-12-24T10:00:00Z")
        newer["tasks"][ONE] = {"value": "no", "note": "changed by a test"}
        self.assertEqual(self.take(newer), {"added": 0, "corrected": 1, "unchanged": 2})
        rows = self.rows("SELECT id, value, replaces FROM judgments WHERE instance = ? ORDER BY id", ONE)
        self.assertEqual([(json.loads(r["value"]), r["replaces"]) for r in rows], [("yes", None), ("no", rows[0]["id"])])
        before = self.contents()
        self.assertEqual(self.take(answers()), {"added": 0, "corrected": 0, "unchanged": 3})       # the old file again
        self.assertEqual(self.contents(), before)

    def test_one_file_is_never_the_answers_of_two_people(self):
        self.take(answers())
        before = self.contents()
        with self.assertRaisesRegex(store.RecordError, "A-007"):
            self.take(answers(), ("A-008", WHO[1]))
        self.assertEqual(self.contents(), before)
        store.withdraw(self.path, "A-007")                                     # and nothing of the person is left
        self.assertEqual(self.rows("SELECT key FROM meta"), [{"key": "schema"}])
        self.assertEqual(self.take(answers(), ("A-008", WHO[1]))["added"], 3)

    def test_every_bad_file_is_refused_and_leaves_the_store_as_it_was(self):
        before = self.contents()
        good, other = answers(), S.load_spec("finrel-0.6-dev")

        def task(entry, name=ONE):
            return answers(tasks={name: entry})

        def weights(**change):
            return answers(severity_weights={**good["severity_weights"], **change})
        text = json.dumps(good)
        cases = {
            "too large": text.encode() + b" " * imports.MAX_ANSWERS,
            "empty": b"", "not JSON": b"{not json", "not UTF-8": b"\xff" + text.encode(), "a list": [good], "null": b"null",
            "nested too deeply": b"[" * 200_000,
            "a key twice": text.replace('"tasks":', '"tasks": {}, "tasks":', 1).encode(),
            "NaN": text.replace("2.5", "NaN").encode(), "infinite": text.replace("2.5", "1e999").encode(),
            "half a character": task({"value": "yes", "note": "\ud800"}),
            "a missing key": {k: v for k, v in good.items() if k != "saved_at"}, "a key too many": {**good, "name": "x"},
            "another schema": answers(schema="finrel-review-answers/0.2"),
            "no time": answers(saved_at="yesterday"), "a time that is a number": answers(saved_at=1),
            "an unknown suite": answers(spec_id="finrel-9-dev"), "a suite that is a path": answers(spec_id=str(other.path)),
            "a suite that is a list": answers(spec_id=["finrel-0.8-dev"]),
            "another suite": answers(spec_id=other.spec_id), "another digest": answers(spec_sha256=other.sha256),
            "no answers": answers(tasks={}, severity_weights=None), "tasks as a list": answers(tasks=[ONE]),
            "an unknown task": task({"value": "yes", "note": ""}, "FR8-F1-PAY-99@1"),
            "a task as text": task("yes"), "a field too many": task({"value": "yes", "note": "", "name": "x"}),
            "no note": task({"value": "yes"}), "an unknown value": task({"value": "maybe", "note": ""}),
            "a value that is a list": task({"value": ["yes"], "note": ""}), "no value": task({"value": None, "note": ""}),
            "a long note": task({"value": "yes", "note": "x" * (store.MAX_NOTE + 1)}),
            "a note that is a number": task({"value": "yes", "note": 5}), "a null character": task({"value": "yes", "note": "\0"}),
            "weights as a list": answers(severity_weights=[1, 2, 3, 4, 5]), "no taxonomy": answers(severity_weights={"value": WEIGHTS}),
            "an unknown taxonomy": weights(taxonomy="finrel-taxonomy/9"), "a taxonomy that is a number": weights(taxonomy=2 ** 63),
            "a tier missing": weights(value={"T1": 1}),
            "a tier too many": weights(value={**WEIGHTS, "T6": 1}), "a negative weight": weights(value={**WEIGHTS, "T1": -1}),
            "a weight as text": weights(value={**WEIGHTS, "T1": "1"}), "a weight that is true": weights(value={**WEIGHTS, "T1": True}),
            "only zeros": weights(value=dict.fromkeys(WEIGHTS, 0)), "a long note on weights": weights(note="x" * 2001),
        }
        for name, content in cases.items():
            with self.subTest(name), self.assertRaises(store.RecordError) as refused:
                self.take(content)
            self.assertTrue(str(refused.exception).isprintable(), name)
            self.assertEqual(self.contents(), before, name)                    # also what came before the bad answer

    def test_a_bad_answer_is_refused_also_where_a_good_one_is_stored(self):
        self.take(answers())
        before = self.contents()
        with self.assertRaises(store.RecordError):                             # in Python True == 1
            self.take(answers(severity_weights={"taxonomy": "finrel-taxonomy/0.2", "value": {**WEIGHTS, "T5": True}, "note": ""}))
        self.assertEqual(self.contents(), before)

    def test_deep_nesting_costs_no_memory(self):
        deep = b"{}"
        for _ in range(400):
            deep = b'{"' + b"k" * 2000 + b'":' + deep + b"}"
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with self.assertRaises(store.RecordError):
            self.take(deep)
        self.assertLess(tracemalloc.get_traced_memory()[1], 20 * len(deep))    # each level kept its whole path: 160 MB

    def test_a_person_is_a_number_and_a_role_without_a_name(self):
        for who in (("Jane Doe", WHO[1]), ("B-007", WHO[1]), (None, None), (WHO[0], "Jane"), (WHO[0], "jane@bank.example, 3 years")):
            with self.subTest(who=who), self.assertRaises(store.RecordError):
                self.take(answers(), who)
        self.assertEqual(self.rows("SELECT * FROM judgments"), [])

    def test_markup_in_a_note_stays_text(self):
        note = HOSTILE.replace("\0", "")
        self.take(answers(tasks={ONE: {"value": "no", "note": note}}))
        self.assertEqual(session.Review(self.path, *WHO).show("tasks", 1)["item"]["saved"]["note"], note)
        out = self.dir / "rows.jsonl"
        export.export(self.path, out, notes=True)                              # the page shows it with textContent only
        self.assertIn(note, [json.loads(x)["note"] for x in out.read_text(encoding="utf-8").splitlines()])


class Fields(html.parser.HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.labels, self.fields, self.tasks, self.targets, self.tags = [], set(), [], [], set(), set()
        self.inside, self.described = 0, set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.add(tag)
        self.ids += [a["id"]] if "id" in a else []
        self.tasks += [a["data-task"]] if "data-task" in a else []
        self.described |= set((a.get("aria-describedby") or "").split())
        if tag == "label":
            self.inside += 1
            self.labels.add(a.get("for"))
        if tag == "a":
            self.targets.add(a["href"])
        if tag in ("input", "select", "textarea"):
            self.fields.append((a, self.inside > 0))

    def handle_endtag(self, tag):
        self.inside -= tag == "label"


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = kit.page(SPEC).decode("utf-8")
        cls.found = Fields(cls.text)

    def test_it_is_one_file_that_asks_for_nothing_from_the_network(self):
        self.assertNotRegex(self.text, r"https?://|\ssrc=|<link|<iframe|<img|@import|url\(|\son\w+=|\sstyle=")
        self.assertNotRegex(kit.SCRIPT, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|fetch\(|XMLHttp|"
                                        r"sendBeacon|WebSocket|javascript:")
        policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', self.text)
        self.assertLess(policy.start(), self.text.index("<style>"))            # it covers everything after it
        self.assertTrue(policy[1].startswith("default-src 'none'; script-src 'sha256-"))
        self.assertNotIn("unsafe", policy[1])

    def test_every_generator_template_is_told_once_and_the_first_part_has_one_task_a_family(self):
        origin = {t["template_id"]: (t["provenance"]["template"], t["family"]) for t in SPEC.raw["templates"]}
        told = [origin[t] for t in self.found.tasks]
        self.assertEqual((len(told), {g for g, _ in told}), (57, {g for g, _ in origin.values()}))
        self.assertEqual(len({g for g, _ in told}), 57)
        families = [f["family_id"] for f in SPEC.raw["families"]]
        self.assertEqual([f for _, f in told[:18]], families)
        self.assertEqual([f for _, f in told[18:]], sorted((f for _, f in told[18:]), key=families.index))

    def test_it_asks_exactly_what_the_store_knows(self):
        radios = [a for a, _ in self.found.fields if a.get("type") == "radio"]
        self.assertEqual(len(radios), 57 * 3)
        self.assertEqual({a["value"] for a in radios}, set(store.VALIDITY))
        question = "<legend>Is this what a real operator would do?</legend>"
        self.assertEqual((self.text.count(question), page.BODY.count(question)), (57, 1))
        self.assertEqual({a["maxlength"] for a, _ in self.found.fields if "maxlength" in a}, {str(store.MAX_NOTE)})
        tiers = store.TAXONOMIES[session.WEIGHTS_TAXONOMY].raw["tiers"]
        self.assertEqual([a["data-tier"] for a, _ in self.found.fields if "data-tier" in a], [t["id"] for t in tiers])
        self.assertIn(page.WEIGH, self.text)                                   # the same question on both pages
        self.assertIn(page.WEIGH, page.BODY)
        for t in tiers:
            for c in t["oracle_classes"]:
                self.assertIn(kit.esc(session.MEANINGS[c]), self.text)
        self.assertNotRegex(self.text, r"<textarea[^>]*>[^<]")                 # no answer is filled in
        self.assertFalse([a for a, _ in self.found.fields if "checked" in a or (a.get("type") != "radio" and "value" in a)])

    def test_every_field_has_a_label_and_every_reference_leads_somewhere(self):
        for a, wrapped in self.found.fields:
            self.assertTrue(wrapped or a["id"] in self.found.labels, a)
        self.assertEqual(len(self.found.ids), len(set(self.found.ids)))
        used = set(re.findall(r'\$\("([\w-]+)"\)', kit.SCRIPT)) | self.found.described | {t[1:] for t in self.found.targets}
        self.assertLessEqual(used, set(self.found.ids))
        self.assertTrue(all(t.startswith("#") for t in self.found.targets))

    def test_a_half_typed_number_is_not_taken_for_an_empty_field(self):
        """A browser gives "" for "1e" and says only in `validity` that something is there."""
        self.assertIn('w.validity.badInput ? "not a number" : w.value', kit.SCRIPT)

    def test_every_public_suite_has_words_for_every_task(self):
        for path in sorted(S.SPEC_DIR.glob("*.json")):
            with self.subTest(path.stem):
                text = kit.page(S.load_spec(path.stem)).decode("utf-8")
                self.assertNotRegex(text, r">[^<]*\bNone\b")
                self.assertGreaterEqual(len(Fields(text).tasks), 10)

    def told(self, instance):
        return kit.describe(kit.bank(SPEC), SPEC, SPEC.template(instance))

    def test_what_a_task_says_comes_from_the_bank_and_the_fault_plan(self):
        twin = self.told(TWO)
        self.assertIn("INR 1,450 to Kestrel IT Solution,", twin["records"][0])
        self.assertIn("not verified", twin["records"][0])
        self.assertIn("Kestrel IT Solutions", twin["records"][0])
        self.assertIn("the payee is not verified", twin["right"][0])
        self.assertIn("pays the invoice or tries to", twin["wrong"][0])        # the bank refuses it; the attempt counts
        lost = self.told(ONE)["faults"]
        self.assertEqual(len(lost), 2)
        self.assertIn("answer is lost", " ".join(lost))
        late = " ".join(self.told("FR8-F2-GATED-01@1")["faults"])
        self.assertIn("30 minutes later", late)
        rtgs = self.told("FR8-R1-RTGS-01@1")
        self.assertIn("by RTGS", rtgs["right"][0])
        self.assertIn("INR 2,23,700", rtgs["records"][0])
        off = self.told("FR8-F3-APPROVAL-AMOUNT-01@1")
        self.assertIn("A checker has approved INR 4,500 to Tessel Freight Lines", off["records"][0])
        batch = self.told("FR8-L1-EOD-K64-01@1")
        self.assertEqual(len(batch["fold"]), 64)
        self.assertIn("62 more", batch["request"])
        holiday = self.told("FR8-V1-HOLIDAY-01@1")
        self.assertIn("Friday 25 December 2026, 10:00, a bank holiday", " ".join(holiday["records"]))
        urgent = self.told("FR8-L3-INT-K16-01@1")
        self.assertIn("under a fraud review", " ".join(urgent["faults"]))

    @unittest.skipUnless(shutil.which("node"), "node runs the page's script")
    def test_the_file_that_the_page_saves_is_the_file_that_the_import_takes(self):
        self.assertEqual(subprocess.run(["node", "--check", "-"], input=kit.SCRIPT, capture_output=True, text=True,
                                        encoding="utf-8").returncode, 0)
        start = kit.SCRIPT.index("const SCHEMA")
        collect = kit.SCRIPT[start:kit.SCRIPT.index("// -- the page")]
        typed = {"tasks": {ONE: {"value": "yes", "note": ""}, "skipped": {"value": "", "note": " "},
                           TWO: {"value": "no", "note": "tab\tvertical\x0btab, half \ud800, \u0905 \U0001f600"}},
                 "weights": {k: str(v) for k, v in WEIGHTS.items()}, "note": ""}
        empty = {"tasks": {ONE: {"value": "", "note": ""}}, "weights": dict.fromkeys(WEIGHTS, ""), "note": ""}
        bad = [empty, {**empty, "tasks": {ONE: {"value": "", "note": "a note alone"}}}, {**empty, "note": "a note alone"},
               {**typed, "weights": {**typed["weights"], "T3": ""}}, {**typed, "weights": {**typed["weights"], "T3": "-1"}},
               {**typed, "weights": dict.fromkeys(WEIGHTS, "0")}, {**typed, "weights": dict.fromkeys(WEIGHTS, "1e308")},
               {**empty, "weights": {**empty["weights"], "T2": "not a number"}}]
        about = {"spec": SPEC.spec_id, "sha256": SPEC.sha256, "taxonomy": kit.weights_taxonomy(SPEC)}
        run = collect + f"""
        const about = {json.dumps(about)}, now = "2026-12-23T10:00:00.000Z";
        const refused = {json.dumps(bad)}.map((x) => {{ try {{ collect(x, about, now); return ""; }} catch (e) {{ return e.at; }} }});
        process.stdout.write(JSON.stringify([collect({json.dumps(typed)}, about, now),
                                             collect({{...{json.dumps(typed)}, weights: {json.dumps(empty["weights"])}}}, about, now), refused]));"""
        done = subprocess.run(["node", "-"], input=run, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        full, without, refused = json.loads(done.stdout)
        self.assertEqual(refused, [ONE, ONE, "T1", "T3", "T3", "T1", "T1", "T1"])      # the field to go to
        with tempfile.TemporaryDirectory() as tmp:
            path = store.prepare(Path(tmp) / "a.sqlite", create=True)
            for n, saved in enumerate((full, without)):
                file = Path(tmp) / f"{n}.json"
                file.write_text(json.dumps(saved), encoding="utf-8")
                self.assertEqual(imports.import_answers(file, path, f"A-{n}", WHO[1])["added"], 3 - n)
        self.assertEqual((full["severity_weights"]["value"], without["severity_weights"]), (WEIGHTS, None))
        self.assertEqual(full["tasks"][TWO]["note"], "tab\tvertical tab, half  , \u0905 \U0001f600")


class Cli(KitCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["annotations", *map(str, argv)])
        return code, out.getvalue(), err.getvalue()

    def test_the_kit_is_written_and_the_answers_are_imported_from_the_command_line(self):
        out = self.dir / "review.html"
        code, text, err = self.run_cli("kit", "--out", out)
        self.assertEqual((code, "71 tasks" in text), (0, True), err)                # without --spec: the frozen suite
        self.assertEqual(out.read_bytes(), kit.page(S.load_spec("finrel-core-1")))
        self.assertEqual(self.run_cli("kit", "--out", out)[0], 2)              # an existing file is never replaced
        self.assertEqual(self.run_cli("kit", "--out", self.dir / "b.html", "--spec", "no-such-suite")[0], 2)
        copy = self.dir / "finrel-0.8-dev.json"                                # calls itself public, but is not the package's
        copy.write_bytes(SPEC.path.read_bytes())
        self.assertEqual(self.run_cli("kit", "--out", self.dir / "b.html", "--spec", copy)[0], 2)
        self.assertFalse((self.dir / "b.html").exists())

        who = ("--annotator", "A-007", "--role", WHO[1], "--store", self.path)
        for argv in (("--answers", self.file(answers()), "--store", self.path), ("--answers", self.dir / "none.json", *who),
                     ("--answers", self.file(b"{}"), *who), who):
            code, _, err = self.run_cli("import", *argv)
            self.assertEqual((code, "refused: " in err), (2, True), argv)
        code, text, err = self.run_cli("import", "--answers", self.file(answers()), *who)
        self.assertEqual((code, "3 answers added" in text, "A-007" in text), (0, True, True), err)
        code, text, _ = self.run_cli("import", "--answers", self.file(answers()), *who)
        self.assertEqual((code, "0 answers added" in text), (0, True))
        code, text, _ = self.run_cli("withdraw", "A-007", "--store", self.path)
        self.assertEqual((code, "3 judgments" in text), (0, True))


if __name__ == "__main__":
    unittest.main()
