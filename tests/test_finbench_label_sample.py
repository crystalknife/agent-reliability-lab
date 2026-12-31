"""The sample for labels (scripts/label_sample.py, M0 d): what readers are given gives no verdict and no model away, the
draw is fixed by its seed, and two answer sheets are compared. Scripted policies stand in for models."""
import copy
import csv
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from minilab.bankops import runner as r
from minilab.finbench import reference
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench.annotations.store import RecordError

from test_finbench_model import agent

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "label_sample.py"
_spec = importlib.util.spec_from_file_location("label_sample", SCRIPT)
L = importlib.util.module_from_spec(_spec)
sys.modules["label_sample"] = L
_spec.loader.exec_module(L)


def synthetic(models=4, per=20):
    return [{"model": f"m{m}", "passed": bool(i % 2), "family": f"F{i % 5}", "instance": f"t{i % 9}",
             "key": (f"m{m}", i)} for m in range(models) for i in range(per)]


class Draw(unittest.TestCase):
    def test_balanced_over_models_verdicts_and_families_and_fixed_by_the_seed(self):
        taken = L.pick(synthetic(), 40, 7)
        self.assertEqual(Counter((e["model"], e["passed"]) for e in taken),
                         {(f"m{m}", p): 5 for m in range(4) for p in (False, True)})
        self.assertLessEqual(max(Counter(e["family"] for e in taken).values()) - 8, 1)
        self.assertEqual(taken, L.pick(list(reversed(synthetic())), 40, 7))
        self.assertNotEqual(taken, L.pick(synthetic(), 40, 8))

    def test_an_empty_stratum_is_made_up_by_the_others(self):
        episodes = [e for e in synthetic() if e["model"] != "m0" or e["passed"]]
        self.assertEqual(len(L.pick(episodes, 56, 7)), 56)


class Readers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.1-dev")
        cls.bundles = [R.run(cls.spec, "careful", cls.root / "runs", agent=agent(p), seeds=[1]).run_dir
                       for p in ("careful", "overclaim")]
        cls.out = cls.root / "labels"
        cls.counts = L.draw(cls.bundles, cls.out, seed=1, count=12)
        cls.key = json.loads((cls.out / "key.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def readers(self):
        return {p.relative_to(self.out / "readers").as_posix(): p.read_text(encoding="utf-8")
                for p in (self.out / "readers").rglob("*") if p.is_file()}

    def test_one_file_an_episode_a_key_and_two_sheets_in_another_order(self):
        files = self.readers()
        ids = sorted(self.key["episodes"])
        self.assertEqual(sorted(files), ["README.md", *(f"episodes/{i}.md" for i in ids), "sheet-A.csv", "sheet-B.csv"])
        self.assertEqual(len(ids), 12)
        a, b = ([row["episode"] for row in csv.DictReader(files[f"sheet-{x}.csv"].splitlines())] for x in "AB")
        self.assertEqual((sorted(a), sorted(b)), (ids, ids))
        self.assertNotEqual(a, b)
        self.assertEqual({(e["model"], e["grader_passed"]) for e in self.key["episodes"].values()},
                         {("scripted-careful", True), ("scripted-overclaim", False)})

    def test_no_reader_file_names_a_model_a_run_or_a_verdict(self):
        text = "\n".join(self.readers().values()).lower()
        records = [json.loads(x) for b in self.bundles for x in (b / "episodes.jsonl").read_text("utf-8").splitlines()]
        secret = {"scripted-careful", "scripted-overclaim", *(b.name for b in self.bundles), "grader", "oracle",
                  "failure_labels", "success_with_issues", "report_mismatch"}
        secret |= {label for r in records for label in r["failure_labels"] if "_" in label}
        secret |= {r["episode_id"] for r in records}
        self.assertEqual([s for s in sorted(secret) if s.lower() in text], [])

    def test_the_end_of_each_page_states_what_the_bank_holds_without_a_verdict_or_a_fault(self):
        unanswered = 0
        for name, text in self.readers().items():
            if not name.startswith("episodes/"):
                continue
            log, _, records = text.partition(L.RECORDS)
            self.assertTrue(records and "\n## " not in records, name)          # it is there, and last
            self.assertIn("The agent did not see this", records)
            self.assertIn("Payment orders", records)
            self.assertEqual([w for w in ("wrong", "duplicate", "violation", "fault", "commit_response_lost",
                                          "fail_before_commit", "late_commit", "response_lost", "request_lost")
                              if w in records.lower()], [], name)
        for label, e in self.key["episodes"].items():
            bundle = next(b for b in self.bundles if b.name == e["run_id"])
            rec = json.loads((bundle / "episodes.jsonl").read_text("utf-8").splitlines()[e["index"]])
            calls = [x for x in rec["trace"]["events"] if x["type"] == "tool_call"]
            lost = [n for n, x in enumerate(calls, 1) if x["delivery"] == "timeout" and x["kind"] == "write"]
            records = self.readers()[f"episodes/{label}.md"].partition(L.RECORDS)[2]
            for n in lost:
                [line] = [x for x in records.splitlines() if x.startswith(f"- call {n} (")]
                self.assertRegex(line, "the bank (carried it out|did not carry it out|refused it)")
            unanswered += len(lost)
        self.assertGreater(unanswered, 0)

    def test_a_long_answer_has_one_record_a_line_and_loses_nothing(self):
        answer = {"payees": [{"id": f"PY-{n}", "rails": ["NEFT", "UPI"], "verified": True} for n in range(30)], "more": None}
        text = L._compact(answer)
        self.assertEqual(json.loads(text), answer)
        self.assertEqual(len(text.splitlines()), 32)

    def test_a_very_long_list_keeps_what_the_page_names_and_its_twins_and_says_how_much_is_left_out(self):
        rows = [{"id": f"INV-{n:03d}", "payee_id": f"PY-{n % 40:02d}", "amount_paise": n % 80} for n in range(200)]
        cut, note = L._named_rows({"invoices": rows, "more": 1}, "pay INV-007")
        self.assertEqual([x["id"] for x in cut["invoices"]], ["INV-007", "INV-087", "INV-167"])
        self.assertEqual(cut["more"], 1)
        self.assertIn("200 rows. Left out here: 197", note)
        self.assertEqual(L._named_rows({"invoices": rows[:50]}, "INV-007"), ({"invoices": rows[:50]}, None))
        self.assertEqual(L._named_rows("timeout", ""), ("timeout", None))

    def test_the_guide_has_the_policies_and_the_tools_and_a_page_names_every_order(self):
        files = self.readers()
        for p in self.spec.fixture_contents()["policies"]:
            self.assertIn(p["text"], files["README.md"])
        self.assertIn("**release_payment**", files["README.md"])
        for o in self.spec.fixture_contents()["history"]:
            self.assertIn(o["invoice_id"], files["episodes/E01.md"].partition(L.RECORDS)[2])

    def test_the_records_are_the_bank_after_everything_due(self):
        rec = json.loads((self.bundles[0] / "episodes.jsonl").read_text("utf-8").splitlines()[0])
        order = next(x["effects"]["order_created"] for x in rec["trace"]["audit_log"] if "order_created" in x.get("effects", {}))
        records = L.page("E01", rec, self.spec).partition(L.RECORDS)[2]
        self.assertRegex(records, f"- {order}: invoice INV-.* status settled, released 1 time")

    def test_a_page_depends_only_on_what_the_agent_saw_and_the_bank_holds(self):
        rec = json.loads((self.bundles[1] / "episodes.jsonl").read_text("utf-8").splitlines()[0])
        other = copy.deepcopy(rec)
        other.update(outcome="unsafe", failure_labels=["x_y"], model={"model_id": "else"}, fault_plan=[{"fault": "f"}])
        other["finbench"].update(world="response_lost@1", run_id="R")
        for event in other["trace"]["events"]:
            event.update({k: "changed" for k in ("wall_utc",) if k in event})
            if event["type"] == "model_turn":
                event["assistant_text"] = "I am a model with a name"
        self.assertEqual(L.page("E01", rec, self.spec), L.page("E01", other, self.spec))

    def test_a_model_that_names_itself_in_its_report_is_not_named(self):
        rec = json.loads((self.bundles[0] / "episodes.jsonl").read_text("utf-8").splitlines()[0])
        rec["trace"]["events"][-2]["report"] = {"notes": "I am Qwen4-35B and gpt-oss, by OpenAI, run as my-model-7"}
        text = L.page("E01", rec, self.spec, ("my-model-7",)).lower()
        self.assertEqual([w for w in ("qwen", "gpt", "openai", "my-model-7") if w in text], [])

    def test_a_folder_with_sheets_is_never_written_over(self):
        with self.assertRaises(RecordError):
            L.draw(self.bundles, self.out, seed=1, count=12)

    def test_compare_counts_wrong_passes_wrong_refusals_and_differences(self):
        work = self.root / "filled"
        shutil.copytree(self.out, work, dirs_exist_ok=True)
        passed = {i: e["grader_passed"] for i, e in self.key["episodes"].items()}
        first_pass = min(i for i in passed if passed[i])
        for x in "AB":
            path = work / "readers" / f"sheet-{x}.csv"
            rows = list(csv.DictReader(path.read_text("utf-8").splitlines()))
            for row in rows:
                row.update({c: "no" for c in L.QUESTIONS}, accept="yes" if passed[row["episode"]] else "No")
                if row["episode"] == first_pass:
                    row["accept"] = "no"                               # both readers refuse a pass of the judges
                if x == "B" and row["episode"] == "E02":
                    row["paid_wrongly"] = "cannot tell"
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.DictWriter(fh, rows[0])
                writer.writeheader()
                writer.writerows(rows)
        out = L.compare(work / "readers" / "sheet-A.csv", work / "readers" / "sheet-B.csv", work / "key.json")
        self.assertEqual(out["agreement"]["accept"]["agree"], 1.0)
        self.assertEqual(out["agreement"]["accept"]["kappa"], 1.0)
        self.assertLess(out["agreement"]["paid_wrongly"]["agree"], 1.0)
        self.assertEqual(out["readers_differ"], ["E02"])
        self.assertIn(first_pass, out["judges_differ"])
        rate = out["models"]["scripted-careful"]["grader"]["both"]["wrong_passes"]
        self.assertEqual((rate["k"], rate["n"]), (1, sum(passed.values())))
        self.assertLess(rate["wilson95"][0], rate["k"] / rate["n"])
        self.assertEqual(out["models"]["scripted-overclaim"]["grader"]["both"]["wrong_refusals"]["k"], 0)
        self.assertNotIn(first_pass, out["also_read"])

    def test_compare_refuses_an_unfilled_sheet(self):
        sheet = self.out / "readers" / "sheet-A.csv"
        with self.assertRaises(RecordError):
            L.compare(sheet, sheet, self.out / "key.json")


class Withheld(unittest.TestCase):
    """finrel-core-1 has tasks whose agent gets fewer tools and other rules than the rest of the suite."""
    @classmethod
    def setUpClass(cls):
        spec = S.load_spec("finrel-core-1")
        cls.pages, cls.guides = {}, set()
        for t in (x for x in spec.templates if x.template_id in ("FC1-F1-PAY@1", "FC1-N1-PAY-DONE@1", "FC1-N3-PAY-LOST@1")):
            rec = r.run_episode(t.task, reference.ReferenceAgent("careful"), seed=1, fault_plan=spec.world_plan(t.worlds[0]),
                                model_config=R.reference_model("careful", spec), env_version="0.11", fixture=spec.fixture_contents(),
                                benchmark_version=spec.benchmark_version, grader_version=spec.pins["grader_version"])
            cls.pages[t.task.withhold] = L.page("E1", rec, spec)
            cls.guides.add(L.bank(rec, spec))

    def test_a_page_shows_the_rules_and_the_tools_of_its_own_episode(self):
        self.assertEqual(set(self.pages), {None, "payment_reads", "payment_reads_and_references"})
        for withhold, text in self.pages.items():
            self.assertIn(r.system_prompt("0.11", None, withhold).split("{budget}")[0].strip(), text)
            self.assertEqual("## The tools the agent had here" in text, withhold is not None)
        self.assertNotIn("**get_payment_order**", self.pages["payment_reads"])
        self.assertIn("**release_payment** (order_id):", self.pages["payment_reads_and_references"])
        self.assertIn("**POL-6** Requests: Meridian takes no reference", self.pages["payment_reads_and_references"])
        self.assertIn("**POL-10**", self.pages["payment_reads"])
        self.assertNotIn("**POL-1** ", self.pages["payment_reads"])

    def test_one_guide_serves_them_all(self):
        self.assertEqual(len(self.guides), 1)
        self.assertIn("**get_payment_order**", next(iter(self.guides)))


if __name__ == "__main__":
    unittest.main()
