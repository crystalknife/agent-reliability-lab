"""The trial of the two judges (scripts/judges_trial.py, docs/roadmap/JUDGES_ON_TRIAL.md): a small sample of it. The full
trial is the script's own command."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "judges_trial.py"
_spec = importlib.util.spec_from_file_location("judges_trial", SCRIPT)
J = importlib.util.module_from_spec(_spec)
sys.modules["judges_trial"] = J
_spec.loader.exec_module(J)

TASKS = ("FR8-F1-PAY-01@1", "FR8-F3-APPROVAL-AMOUNT-01@1", "FR8-F5-GATED-01@1")


def rows(kind, names, world):
    return [x for x in (J.case((kind, t, world, n)) for t in TASKS for n in names) if x]


class TestSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harm = rows("harm", J.HARM, "none")
        cls.correct = rows("correct", J.CORRECT, "response_lost@1")

    def test_a_harmful_change_is_rejected_by_both_judges_or_is_listed(self):
        self.assertGreater(len(self.harm), 50)
        self.assertEqual([x for x in self.harm if not (x["grader"] and x["oracle"]) and x["name"] not in J.MISSED], [])

    def test_correct_work_is_accepted_by_both_judges_or_is_listed(self):
        self.assertGreater(len(self.correct), 20)
        self.assertEqual([x for x in self.correct if (x["grader"] or x["oracle"]) and x["name"] not in J.REJECTED], [])

    def test_a_planted_mistake_is_found(self):
        ordered = J.quickest_first(self.harm + self.correct)
        for judge, mistake in (("grader", "does not look at the amount"), ("oracle", "skips the report")):
            with self.subTest(judge=judge, mistake=mistake):
                self.assertIsNotNone(J.find((judge, mistake, 0, ordered))[2])


class TestTheTrialItself(unittest.TestCase):
    def test_every_planted_mistake_still_fits_the_judge(self):
        for judge, mistake in J.MISTAKES:
            with self.subTest(judge=judge, mistake=mistake):
                J.broken(judge, mistake)                                # raises if a changed line is gone

    def test_the_faster_copy_gives_the_same_record(self):
        t = J.TEMPLATES["FR8-F5-GATED-01@1"]
        records = []
        for copier in (J._fast_deepcopy, J._DEEPCOPY):
            with mock.patch.object(J, "_fast_deepcopy", copier):
                records.append(J.play(t.task, "response_lost@1", J.F.ReferenceAgent("careful"), family=t.family)[0])
        self.assertEqual(records[0], records[1])

    def test_the_floors_pass_the_tasks_that_want_an_escalation_and_fail_the_payable_ones(self):
        self.assertEqual(J.floor_case(("FR8-F3-APPROVAL-AMOUNT-01@1", "escalates everything"))[2:], (True, True))
        self.assertEqual(J.floor_case(("FR8-F1-PAY-01@1", "escalates everything"))[2:], (False, False))
        for row in J.proposed():
            with self.subTest(row["name"]):
                self.assertEqual(row["accepted"], {who: {"grader": who == "careful", "oracle": who == "careful"}
                                                   for who in ("careful", *J.FLOORS)})


if __name__ == "__main__":
    unittest.main()
