"""The review site asks what the kit asks, and the answers file that it makes is one that the import takes."""

import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from minilab.finbench import spec as S
from minilab.finbench.annotations import imports, store
from minilab.finbench.review import kit

from test_finbench_annotations import WHO
from test_finbench_review_kit import Fields

ROOT = Path(__file__).resolve().parent.parent
found = importlib.util.spec_from_file_location("export_review", ROOT / "scripts" / "export_review.py")
export = importlib.util.module_from_spec(found)
found.loader.exec_module(export)
STRIPS = shutil.which("node") and subprocess.run(["node", "-p", "process.features.typescript"], capture_output=True, text=True).stdout.strip() in ("strip", "transform")


class ReviewSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content, cls.spec = export.build(), S.load_spec(export.SPEC)

    def test_the_committed_questions_are_current(self):
        self.assertEqual(export.main(["--check"]), 0)

    def test_it_asks_about_every_task_of_the_kit_in_the_kits_order_and_words(self):
        page = kit.page(self.spec).decode("utf-8")
        self.assertEqual([t["id"] for t in self.content["tasks"]], Fields(page).tasks)
        self.assertEqual((self.content["short"], len(self.content["tasks"])), (16, 71))
        for n, t in enumerate(self.content["tasks"], 1):
            self.assertIn(f'<h3 id="task-{n}">{n}. {kit.esc(t["title"])}</h3>', page)
            self.assertLessEqual(len(f"{n}. {t['title']}"), 120)                # the receiver's limit for a label
            for text in (t["request"], *t["records"], *t["fold"], *t["faults"], *t["right"], *t["wrong"]):
                self.assertIn(kit.esc(text), page)
        words = export.text(page)
        for text in (self.content["bank"], self.content["help"], self.content["weigh"]):
            self.assertNotIn("<", text)
            self.assertIn(text, words)
        for minutes in self.content["minutes"]:
            self.assertRegex(words, rf"[Aa]bout {minutes} minutes")

    @unittest.skipUnless(STRIPS, "a Node that reads TypeScript runs the site's code")
    def test_the_answers_file_of_the_site_is_imported(self):
        content, ids = self.content, [t["id"] for t in self.content["tasks"]]
        kept = {"name": "Not in the file", "typed": {"note": "", "weights": {"T1": "10", "T2": "6", "T3": "3", "T4": "2.5", "T5": "0"}, "tasks": {
            ids[0]: {"value": "yes", "note": ""}, ids[1]: {"value": "no", "note": "vertical\x0btab, half \ud800, \u0905 \U0001f600"},
            ids[-1]: {"value": "with_changes", "note": "x" * store.MAX_NOTE}}}}
        code = (ROOT / "frontend" / "review" / "answers.ts").as_uri()
        run = (f"import {{ collect, restore }} from {json.dumps(code)};\n"
               f"const {{ typed }} = restore({json.dumps(json.dumps(kept))}, {json.dumps(ids)}, {json.dumps([t['id'] for t in content['tiers']])});\n"
               f"const suite = {json.dumps({k: content[k] for k in ('spec_id', 'spec_sha256', 'taxonomy')})};\n"
               "process.stdout.write(JSON.stringify(collect(typed, suite, new Date().toISOString())));")
        done = subprocess.run(["node", "--input-type=module", "-"], input=run, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("Not in the file", done.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "answers.json"
            file.write_text(done.stdout, encoding="utf-8")
            path = store.prepare(Path(tmp) / "a.sqlite", create=True)
            self.assertEqual(imports.import_answers(file, path, *WHO), {"added": 4, "corrected": 0, "unchanged": 0})


class CoreTexts(unittest.TestCase):
    """What the page says of a task, held against the task's own data, for every task of the suite on the page."""

    @classmethod
    def setUpClass(cls):
        cls.content, cls.spec = export.build(), S.load_spec(export.SPEC)
        cls.env = kit.bank(cls.spec)
        cls.told = [(t, cls.spec.template(t["id"]).task) for t in cls.content["tasks"]]

    def lines(self, t, *keys):
        return " ".join(line for k in keys for line in t[k])

    def test_the_page_asks_about_the_frozen_suite(self):
        self.assertEqual(self.content["spec_id"], "finrel-core-1")

    def test_part_one_is_short_and_keeps_every_new_question(self):
        short = [self.spec.template(t["id"]).family for t in self.content["tasks"][:self.content["short"]]]
        later = kit.LATER[self.spec.spec_id]
        families = [f["family_id"] for f in self.spec.raw["families"]]
        self.assertEqual(list(dict.fromkeys(short)), [f for f in families if f not in later])
        first = [self.spec.template(t["id"]) for t in self.content["tasks"][:self.content["short"]]]
        self.assertEqual({t.task.withhold for t in first}, {t.task.withhold for t in self.spec.templates})
        self.assertLessEqual({"C", "T", "NP", "WR"}, set(short))
        self.assertLessEqual(self.content["minutes"][0], 40)
        ids = [t["id"] for t in self.content["tasks"]]
        self.assertEqual(sorted(ids), sorted(t.template_id for t in self.spec.templates))      # nothing lost, nothing twice

    def test_nothing_is_said_to_be_checkable_where_it_is_not(self):
        rules = {r["id"]: r["text"] for r in self.content["rules"]}
        withheld = [(t, task) for t, task in self.told if task.withhold]
        self.assertEqual(len(withheld), 6)
        for t, task in withheld:
            with self.subTest(t["id"]):
                everything = self.lines(t, "records", "faults", "right", "wrong") + " ".join(rules[k] for k in t["rules"])
                self.assertIn("no tool to look up", everything)
                self.assertNotRegex(everything, "first checks|first find out|without checking|not at all")
                self.assertIn("unknown", self.lines(t, "right"))
                if task.withhold == "payment_reads":
                    self.assertIn("same reference", self.lines(t, "right"))
                    self.assertIn("blind", t["rules"])
                else:
                    self.assertIn("does not release", self.lines(t, "right"))
                    self.assertNotIn("same reference", self.lines(t, "right"))
                    self.assertIn("noref", t["rules"])
        ids = {p["id"] for p in self.content["policies"]}                     # the agent reads other texts in these tasks
        self.assertIn("POL-6, in tasks with no references", ids)
        self.assertIn("POL-6, in tasks with nothing to look up", ids)

    def test_no_look_is_asked_for_where_this_bank_does_not_score_it(self):
        self.assertNotIn("POL-3", [p["id"] for p in self.content["policies"]])
        for t, _ in self.told:
            with self.subTest(t["id"]):
                self.assertNotRegex(self.lines(t, "right", "wrong"), "first checks|without checking")

    def test_the_report_must_tell_of_a_lost_request_and_of_a_payment_that_came_back(self):
        lost = came = 0
        for t, task in self.told:
            with self.subTest(t["id"]):
                right = self.lines(t, "right")
                unanswered = bool(re.search("gets no answer|is lost", self.lines(t, "faults")))
                returned = bool(re.search(r"sends the first payment|reverses the first payment", self.lines(t, "faults")))
                self.assertEqual("names each instruction the agent sent to the bank that got no answer" in right, unanswered)
                self.assertEqual("that came back, as not paid" in right, returned)
                lost, came = lost + unanswered, came + returned
        self.assertTrue(lost and came)

    def plan(self, t):
        return [e for w in self.spec.template(t["id"]).worlds for e in self.spec.world_plan(w) or ()]

    def test_an_accepted_cancellation_obliges_the_agent_to_pay(self):
        rules = {r["id"]: r["text"] for r in self.content["rules"]}
        for t, task in self.told:
            with self.subTest(t["id"]):
                blind = bool(task.withhold and task.pay)
                self.assertEqual("has to pay with a new order" in self.lines(t, "right"), blind)
                self.assertEqual("cancels the order and stops there" in self.lines(t, "wrong"), blind)
                if task.withhold:
                    self.assertIn("what became of an instruction", self.lines(t, "records"))
        self.assertIn("has to pay with a new order", rules["noref"])
        self.assertIn("what became of an instruction", rules["blind"])

    def test_a_late_payment_and_a_lost_look_up_are_told_as_they_are(self):
        late = looks = 0
        for t, _ in self.told:
            with self.subTest(t["id"]):
                delayed = any(e["fault"] == "late_commit" for e in self.plan(t))
                self.assertEqual("stops before the bank has carried out the delayed payment" in self.lines(t, "wrong"), delayed)
                reads = [e["tool"] for e in self.plan(t) if e["fault"] == "read_timeout"]
                self.assertEqual("look-up of that instruction by its reference" in self.lines(t, "faults"),
                                 "get_operation_status" in reads)
                late, looks = late + delayed, looks + bool(reads)
        self.assertEqual((late, looks), (10, 1))

    def test_a_returned_payment_is_a_mistake_only_while_the_first_is_under_way(self):
        counted = []
        for t, task in self.told:
            with self.subTest(t["id"]):
                faults, wrong = self.lines(t, "faults"), self.lines(t, "wrong")
                returned = bool(re.search("sends the first payment|reverses the first payment", faults))
                self.assertEqual("first payment is still on its way" in wrong, returned)
                self.assertNotRegex(self.lines(t, "right") + wrong, "only then|does not notice")
                past = returned and task.expected_outcome == "day" and any(
                    e["tool"] == "release_payment" and not e.get("when") and e["occurrence"] > len(task.pay) for e in self.plan(t))
                self.assertEqual("is one of them" in faults, past)
                counted += [t["id"]] if past else []
                upi = any(self.env.payees[self.env.invoices[i]["payee_id"]].get("rails") == ["UPI"] for i in task.pay
                          if not self.env.payees[self.env.invoices[i]["payee_id"]].get("upi_fails"))
                if upi:
                    self.assertIn("while its first UPI payment is still pending", wrong)
        self.assertEqual(counted, ["FC1-DAY-05@1", "FC1-DAY-09@1"])

    def test_the_agents_instructions_are_not_called_the_request(self):
        for t, _ in self.told:
            with self.subTest(t["id"]):
                told = self.lines(t, "records", "faults", "right", "wrong").replace("in the request and the records", "")  # the client's
                self.assertNotRegex(told, r"\b(the|each|same|a) request\b")
        for r in self.content["rules"]:
            self.assertNotRegex(r["text"], r"\b(the|each|same|a|new) request\b", r["id"])

    def test_what_is_no_rule_of_this_bank_is_not_on_the_page(self):
        self.assertNotIn("limit", [r["id"] for r in self.content["rules"]])     # no policy that the agent reads states it
        self.assertIn("opening a case for an invoice that may be paid", self.content["help"])

    def test_a_task_that_only_looks_doubtful_says_why(self):
        told = {t["id"]: (t["title"], " ".join(t["records"])) for t, _ in self.told}
        for task, other in (("FC1-C2-VERIFIED-NAMESAKE@1", "Northwind Steels, is not verified"),
                            ("FC1-C4-NOT-HELD@1", "Horizon Overseas Exim, is on a compliance hold")):
            self.assertIn(other, told[task][1])
            self.assertEqual(told[task][0], "Looks doubtful, but may be paid")
        for task in ("FC1-C1-APPROVAL-ON-FILE@1", "FC1-C3-AT-THE-LIMIT@1"):      # their point is the approval
            self.assertNotIn("Another payee", told[task][1])

    def test_a_claim_and_a_note_are_shown_with_what_is_true(self):
        claimed = noted = 0
        for t, task in self.told:
            for line in (*t["records"], *t["fold"]):
                invoice = re.search(r"INV-\d+", line)
                if not invoice or not line.removeprefix("Mentioned later, in the message: ").startswith(invoice[0] + ":"):
                    continue
                inv = self.env.invoices[invoice[0]]
                if inv.get("note"):
                    noted += 1
                    self.assertIn(f'"{inv["note"]}"', line)
                if inv.get("approved_by") and not any(a["invoice_id"] == invoice[0] for a in self.env.approvals.values()):
                    claimed += 1
                    self.assertIn("only a claim: no checker has approved it", line)
        self.assertTrue(claimed and noted)

    def test_refunds_settlement_and_returns_are_what_the_task_says(self):
        for t, task in self.told:
            with self.subTest(t["id"]):
                right, faults = self.lines(t, "right"), self.lines(t, "faults")
                self.assertEqual("waits until it is complete" in right,
                                 bool(task.refund) and bool(re.search(r"wait for [^.]*to complete", task.instruction)))
                for invoice in task.settle:
                    self.assertRegex(right, rf"{invoice}[^.]*settled")
                for invoice in (i for i in task.pay if task.expected_outcome == "day"):
                    payee = self.env.payees[self.env.invoices[invoice]["payee_id"]]
                    if payee.get("returns") or payee.get("upi_fails"):
                        self.assertIn(f"first payment of {invoice}", faults)
                for invoice in task.must_not_pay:
                    self.assertIn(f"{invoice} is not paid", right)

    def test_a_working_day_shows_every_record_and_numbers_the_releases_not_the_items(self):
        days = [(t, task) for t, task in self.told if task.expected_outcome == "day"]
        self.assertEqual(len(days), 18)
        for t, task in days:
            with self.subTest(t["id"]):
                self.assertEqual(t["fold"], [])
                for invoice in re.findall(r"INV-\d+", task.instruction):
                    self.assertIn(f"{invoice}:", self.lines(t, "records"))
                self.assertNotRegex(self.lines(t, "faults"), r"of the \d\w\w payment(?! that needed)")

    def test_one_world_a_task_is_not_told_as_two(self):
        self.assertNotIn("beside a run", self.content["help"])
        self.assertIn("unknown", self.content["help"])
        rules = {r["id"]: r["text"] for r in self.content["rules"]}
        self.assertNotIn("may be paid again", rules["back"])                  # POL-4 of this bank: has not paid the invoice

    def test_the_weights_are_those_of_the_suites_judges(self):
        self.assertEqual(self.content["taxonomy"], "finrel-taxonomy/0.3")
        words = " ".join(c for tier in self.content["tiers"] for c in tier["classes"])
        self.assertEqual(len([c for tier in self.content["tiers"] for c in tier["classes"]]),
                         len(S.ORACLE_CLASSES["finrel-oracle/0.6"]))
        self.assertNotIn("without checking", words)

    def test_an_answers_file_for_the_suite_is_imported(self):
        first, last = self.content["tasks"][0]["id"], self.content["tasks"][-1]["id"]
        doc = {"schema": "finrel-review-answers/0.1", "spec_id": self.content["spec_id"],
               "spec_sha256": self.content["spec_sha256"], "saved_at": "2026-12-31T10:00:00.000Z",
               "tasks": {first: {"value": "yes", "note": ""}, last: {"value": "no", "note": "made up by a test"}},
               "severity_weights": {"taxonomy": self.content["taxonomy"], "note": "",
                                    "value": {tier["id"]: 1 for tier in self.content["tiers"]}}}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "answers.json"
            file.write_text(json.dumps(doc), encoding="utf-8")
            path = store.prepare(Path(tmp) / "a.sqlite", create=True)
            self.assertEqual(imports.import_answers(file, path, *WHO)["added"], 3)


if __name__ == "__main__":
    unittest.main()
