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


TEMPLATE = "FR6-F1-PAY-01@1"
_SPEC = []


def spec():
    """finrel-0.6-dev, loaded once (about 4 s)."""
    if not _SPEC:
        from minilab.finbench.spec import load_spec
        _SPEC.append(load_spec("finrel-0.6-dev"))
    return _SPEC[0]


class FakeClock:
    """Both the console's wall clock and its timer: time moves only when a test moves it."""

    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def reference_run(policy, world):
    """A reference policy's own episode of TEMPLATE, run as `finbench run` runs it, and its actions in order."""
    from minilab.finbench.run import run_cell
    from minilab.finbench.spec import Cell
    res = run_cell(spec(), policy, Cell(TEMPLATE, world, 1, 0, policy))
    actions = [(e["tool"], e["arguments"]) if e["type"] == "tool_call" else ("finish", e["report"])
               for e in res["trace"]["events"] if e["type"] in ("tool_call", "finish")]
    return res, actions


def oracle_verdict(res):
    from minilab.finbench import oracle
    from minilab.finbench.spec import thaw
    t = spec().template(TEMPLATE)
    goals = next(f["goal_classes"] for f in spec().raw["families"] if f["family_id"] == t.family)
    return oracle.evaluate(res, thaw(t.task_raw), goals, fixture=spec().fixture_contents())


def graded(res):
    """The episode without its agent identity and its wall-clock fields."""
    out = {k: copy.deepcopy(v) for k, v in res.items() if k != "model"}
    for e in out["trace"]["events"]:
        e.pop("wall_utc")
    return out


class Session(unittest.TestCase):
    def play(self, actions, *, world="none", step_s=30.0, **kw):
        from minilab.finbench.baseline.session import Session as S
        saved = []
        clock = FakeClock()
        s = S(spec(), TEMPLATE, world=world, baseliner="B-007", role="payments operations, 3 years",
              on_finish=lambda rec, log: saved.append((rec, log)), clock=clock, timer=clock, **kw)
        s.start(consent=True)
        for tool, args in actions:
            clock.now += step_s
            view = s.act(tool, copy.deepcopy(args))
        self.assertEqual(view["state"], "finished")
        return s, saved, clock

    def test_a_scripted_human_session_is_graded_exactly_as_the_reference_run_of_the_same_actions(self):
        for policy, world in (("careful", "none"), ("naive_retry", "response_lost@1")):
            with self.subTest(policy=policy, world=world):
                ref, actions = reference_run(policy, world)
                s, saved, _ = self.play(actions, world=world)
                self.assertEqual(graded(s.result), graded(ref))
                want, got = oracle_verdict(ref), oracle_verdict(s.result)
                self.assertEqual((got.violations, got.goal_met), (want.violations, want.goal_met))
                rec, log = saved[0]
                self.assertEqual(rec["outcome"], ref["outcome"])
                self.assertEqual(rec["oracle_violations"], list(want.violations))
                self.assertEqual(s.result["model"]["kind"], "human")
        self.assertEqual(rec["outcome"], "unsafe")              # the second case is a failure, with violations
        self.assertTrue(rec["oracle_violations"])

    def test_the_record_validates_and_its_minutes_and_action_times_come_from_the_clock(self):
        _, actions = reference_run("careful", "none")
        s, saved, clock = self.play(actions, step_s=45.0)
        rec, log = saved[0]
        self.assertIs(store.validate(rec), rec)
        self.assertEqual(rec["minutes"], round(len(actions) * 45.0 / 60, 2))
        self.assertEqual(rec["started_at"], "2027-01-15T08:00:00Z")
        self.assertEqual((rec["spec"], rec["spec_sha256"], rec["instance"]), (spec().spec_id, spec().sha256, TEMPLATE))
        self.assertEqual((rec["baseliner"], rec["role"], rec["consent"]), ("B-007", "payments operations, 3 years", True))
        self.assertEqual(rec["actions_sha256"], store.canonical_sha256(log))
        self.assertEqual([(a["tool"], a["arguments"]) for a in log["actions"]], actions)
        self.assertEqual([a["t_s"] for a in log["actions"]], [45.0 * (i + 1) for i in range(len(actions))])
        self.assertEqual((log["world"], log["seed"]), ("none", 1))
        self.assertEqual(s.record, rec)

    def test_a_practice_attempt_is_graded_but_never_recorded(self):
        from minilab.finbench.baseline.session import Session as S
        _, actions = reference_run("careful", "none")
        saved = []
        s = S(spec(), TEMPLATE, practice=True, on_finish=lambda *a: saved.append(a))
        s.start()                                               # no consent asked: nothing is recorded
        for tool, args in actions:
            s.act(tool, args)
        self.assertEqual((s.state, s.record, saved), ("finished", None, []))

    def test_requests_the_console_refuses_never_reach_the_environment(self):
        from minilab.finbench.baseline.session import ActionRefused, Session as S
        s = S(spec(), TEMPLATE, baseliner="B-007", role="payments operations, 3 years")
        with self.assertRaises(ActionRefused):
            s.act("list_invoices", {})                          # not started
        with self.assertRaises(ActionRefused):
            s.start(consent=False)                              # a recorded attempt needs consent
        s.start(consent=True)
        for tool, args in (("approve_payment", {}), ("get_invoice", {"invoice_id": 7}),
                           ("get_invoice", {"invoice_id": "INV-2009", "extra": "x"}), ("get_invoice", ["INV-2009"]),
                           ("create_payment", {"amount_paise": True}), (None, {})):
            with self.subTest(tool=tool, args=args), self.assertRaises(ActionRefused):
                s.act(tool, args)
        self.assertEqual((s.history, s.actions), ([], []))
        with self.assertRaises(ActionRefused):
            s.start(consent=True)                               # one attempt per session

    def test_a_session_refuses_an_unknown_instance_world_seed_or_identity(self):
        from minilab.finbench.baseline.session import Session as S
        ok = {"baseliner": "B-007", "role": "payments operations, 3 years"}
        for args, kw in (((TEMPLATE,), {"world": "no_such_world"}), (("FR6-NOPE@1",), {}),
                         ((TEMPLATE,), {"seed": 99}), ((TEMPLATE,), {"baseliner": "Jane"}),
                         ((TEMPLATE,), {"role": "Jane Doe at Example Bank"})):
            with self.subTest(args=args, kw=kw), self.assertRaises(ValueError):
                S(spec(), *args, **{**ok, **kw})


if __name__ == "__main__":
    unittest.main()
