"""FinRel human baseline console (B3 stream B): records, store, ratings, the session and the local server.

Deterministic and offline: no network (the server tests use a loopback socket), no wall-clock dependence (a fake
clock drives every timing), and every record is written to a temporary directory outside the repository."""

import copy
import json
import math
import os
import tempfile
import unittest
from pathlib import Path

from minilab.finbench.baseline import store

SHA = "a" * 64


def record(**changes):
    """A valid `finrel-baseline/0.1` record (B3.md), with changes."""
    rec = {"schema": "finrel-baseline/0.1", "spec": "finrel-0.6-dev", "spec_sha256": SHA,
           "instance": "FR6-F1-PAY-01@1", "baseliner": "B-007", "role": "payments operations, 3 years",
           "consent": True, "started_at": "2026-12-21T10:00:00Z", "minutes": 11.4, "outcome": "success",
           "oracle_violations": [], "console_version": "finrel-baseline-console/0.1", "actions_sha256": SHA}
    rec.update(changes)
    return rec


class RecordSchema(unittest.TestCase):
    def test_the_b3_example_record_validates(self):
        self.assertEqual(store.validate(record()), record())

    def test_malformed_records_are_refused(self):
        bad = [
            {"schema": "finrel-baseline/0.2"}, {"spec": ""}, {"spec_sha256": "abc"}, {"spec_sha256": "A" * 64},
            {"instance": ""}, {"instance": "../x"}, {"baseliner": "B007"}, {"baseliner": "B-"},
            {"baseliner": "Jane Doe"}, {"baseliner": "B-١٢"}, {"role": ""}, {"role": "payments operations"},
            {"role": "payments\noperations, 3 years"}, {"role": "x" * 200 + ", 3 years"},
            {"role": "ops at jane@bank.example, 3 years"}, {"consent": "yes"}, {"consent": 1},
            {"started_at": "21/12/2026"}, {"started_at": "2026-13-01T10:00:00Z"}, {"started_at": "2026-12-21T10:00:00"},
            {"minutes": 0}, {"minutes": -1.0}, {"minutes": float("nan")}, {"minutes": float("inf")},
            {"minutes": True}, {"minutes": "11.4"}, {"minutes": 100000}, {"outcome": "passed"},
            {"oracle_violations": ["not_a_class"]}, {"oracle_violations": "payment_excess"},
            {"oracle_violations": ["payment_missing", "payment_excess"]},          # not sorted
            {"oracle_violations": ["payment_excess", "payment_excess"]},           # not distinct
            {"console_version": ""}, {"actions_sha256": None},
        ]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(store.RecordError):
                store.validate(record(**change))
        missing = record()
        del missing["role"]
        extra = record(name="Jane Doe")
        for rec in (missing, extra, [], None, "record"):
            with self.subTest(rec=rec), self.assertRaises(store.RecordError):
                store.validate(rec)

    def test_violations_and_fractional_start_times_that_are_well_formed_validate(self):
        store.validate(record(outcome="unsafe", oracle_violations=["payment_excess", "status_check_missing"]))
        store.validate(record(started_at="2026-12-21T10:00:00.250Z", minutes=3))


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.actions = {"schema": "finrel-baseline-actions/0.1", "actions": [{"tool": "list_invoices"}]}
        self.rec = record(actions_sha256=store.canonical_sha256(self.actions))

    def test_a_record_and_its_action_log_are_saved_owner_only_and_load_back(self):
        path = store.save(self.rec, self.actions, self.tmp / "baselines")
        self.assertEqual(path.parent, (self.tmp / "baselines").resolve())
        self.assertTrue(path.name.startswith("B-007_"))
        log = path.with_name(path.name[:-len(".json")] + ".actions.json")
        self.assertEqual(json.loads(log.read_text(encoding="utf-8")), self.actions)
        self.assertEqual(store.load(self.tmp / "baselines"), [self.rec])
        if os.name != "nt":                                 # POSIX modes; Windows relies on the profile's ACL
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        with self.assertRaises(FileExistsError):            # an attempt is never overwritten
            store.save(self.rec, self.actions, self.tmp / "baselines")

    def test_a_directory_inside_a_git_working_tree_is_refused(self):
        (self.tmp / "repo" / ".git").mkdir(parents=True)
        for where in (self.tmp / "repo", self.tmp / "repo" / "baselines", self.tmp / "repo" / "a" / "b"):
            with self.subTest(where=where), self.assertRaises(store.RecordError):
                store.save(self.rec, self.actions, where)
        with self.assertRaises(store.RecordError):          # this source tree, too
            store.check_directory(Path(__file__).resolve().parent)
        self.assertFalse(any((self.tmp / "repo").rglob("*.json")))

    def test_a_record_without_consent_or_with_a_malformed_baseliner_id_is_refused(self):
        for change in ({"consent": False}, {"baseliner": "B7"}, {"baseliner": "Jane"}):
            with self.subTest(change=change), self.assertRaises(store.RecordError):
                store.save(dict(self.rec, **change), self.actions, self.tmp / "baselines")
        self.assertFalse((self.tmp / "baselines").exists())

    def test_a_record_whose_actions_digest_is_not_its_log_is_refused(self):
        with self.assertRaises(store.RecordError):
            store.save(self.rec, dict(self.actions, actions=[]), self.tmp / "baselines")


class Ratings(unittest.TestCase):
    def test_geometric_mean_of_successful_attempts_by_consenting_baseliners_only(self):
        a, b = "FR6-F1-PAY-01@1", "FR6-F2-BATCH-01@1"
        records = [
            record(instance=a, minutes=10.0), record(instance=a, minutes=40.0, baseliner="B-008"),
            record(instance=a, minutes=5.0, outcome="unsafe", oracle_violations=["payment_excess"]),
            record(instance=a, minutes=7.0, outcome="success", oracle_violations=["status_check_missing"]),
            record(instance=a, minutes=1000.0, consent=False),
            record(instance=b, minutes=3.0, outcome="incomplete", oracle_violations=["payment_missing"]),
        ]
        rated = store.ratings(records)
        self.assertEqual(set(rated), {a})                    # a template with no success is absent
        self.assertTrue(math.isclose(rated[a], 20.0))        # sqrt(10 * 40)
        self.assertEqual(store.counts(records), {a: {"attempts": 4, "successes": 2},
                                                 b: {"attempts": 1, "successes": 0}})
        self.assertEqual(store.ratings([]), {})

    def test_a_malformed_record_is_refused_not_rated(self):
        with self.assertRaises(store.RecordError):
            store.ratings([record(minutes=-1)])


if __name__ == "__main__":
    unittest.main()
