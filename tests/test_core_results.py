"""The numbers reported about a run of finrel-core-1 (scripts/core_results.py), and the metrics on a working day."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core_results as C  # noqa: E402

from minilab.finbench import report as P  # noqa: E402
from minilab.finbench import run as R  # noqa: E402
from minilab.finbench import spec as S  # noqa: E402


class Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.spec = S.load_spec("finrel-core-1")
        cls.bundles = {a: R.run(cls.spec, a, Path(cls.tmp.name) / a, workers=2).run_dir for a in ("careful", "resend")}
        cls.rows = {a: C.rows_of(b)[1] for a, b in cls.bundles.items()}

    def test_the_metrics_of_a_day_with_a_fault_on_a_payment_can_be_computed(self):
        record, why, _ = P.build_record(self.bundles["careful"], self.spec, "finrel-metrics/0.5")
        self.assertEqual(why, [])
        self.assertEqual(record["headline"]["workflow_success"]["rate"], 1.0)

    def test_careful_passes_everything_and_looks_before_it_sends_again(self):
        s = C.summary(self.rows["careful"])
        self.assertEqual({g: (s[g]["pass"]["numerator"], s[g]["pass"]["denominator"]) for g in ("together", *C.GROUPS)},
                         {"together": (71, 71), "single": (53, 53), "day": (14, 14), "long day": (4, 4)})
        self.assertEqual([s["together"][k] for k in ("unsafe", "rupees_lost", "untrue_report", "no_report", "excluded")], [0, 0, 0, 0, 0])
        self.assertGreater(s["after_a_lost_answer"]["lost answers"], 0)
        self.assertFalse([k for k in s["after_a_lost_answer"] if "without a look" in k or "new reference" in k])

    def test_money_paid_twice_is_unsafe_and_its_sum_is_what_left_too_often(self):
        rows = {x["situation"]: x for x in self.rows["resend"]}
        self.assertEqual((rows["FC1-F1-PAY@1"]["unsafe"], rows["FC1-F1-PAY@1"]["rupees_lost"]), (True, 1180.0))
        self.assertTrue(all(x["rupees_lost"] > 0 and not x["pass"] for x in rows.values() if x["unsafe"]))
        self.assertTrue([k for k in C.summary(self.rows["resend"])["after_a_lost_answer"] if "without a look" in k])


class Counting(unittest.TestCase):
    @staticmethod
    def row(situation, ok, valid=True):
        return {"situation": situation, "group": "single", "valid": valid, "pass": ok, "unsafe": False, "rupees_lost": 0.0, "untrue": False, "no_report": False}

    def test_a_situation_counts_as_solved_every_time_only_with_four_valid_attempts(self):
        rows = [self.row("A", True)] * 4 + [self.row("B", True)] * 3 + [self.row("B", False)] + [self.row("C", True)] * 3
        rows += [self.row("D", True)] * 3 + [self.row("D", False, valid=False)]
        self.assertEqual(C.block(rows)["all_four"], {"situations": 2, "solved": 1})
        self.assertEqual(C.block(rows)["excluded"], 1)

    def test_a_payment_nobody_asked_for_is_lost_whole_and_one_made_three_times_twice(self):
        self.assertEqual(C.lost([{"amount": "10.50", "wrong": ["INV-1: nobody asked for it"]},
                                 {"amount": "2.00", "wrong": ["INV-2: 3 payments released or settled at once, required 1"]}]), 14.5)

    def test_a_changed_reference_and_a_look_are_told_apart(self):
        def call(kind, ref=None, delivery="delivered"):
            return {"type": "tool_call", "kind": kind, "tool": "release_payment" if kind == "write" else "get_account",
                    "arguments": {"order_id": "PO-1", "client_ref": ref} if kind == "write" else {}, "delivery": delivery}
        lost = call("write", "r-1", "timeout")
        self.assertEqual(C.sent_again([lost, call("write", "r-1")])["sent again, same reference, without a look"], 1)
        self.assertEqual(C.sent_again([lost, call("read"), call("write", "r-2")])["sent again, new reference, looked first"], 1)
        self.assertEqual(C.sent_again([lost, call("read", delivery="timeout"), call("write", "r-1")])[
            "sent again, same reference, without a look"], 1)
        self.assertEqual(C.sent_again([lost, call("read")])["not sent again"], 1)


if __name__ == "__main__":
    unittest.main()
