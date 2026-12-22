"""FinRel human baseline console (B3 stream B): records, store, ratings, the session and the local server.

Deterministic and offline: no network (the server tests use a loopback socket), no wall-clock dependence (a fake
clock drives every timing), and every record is written to a temporary directory outside the repository."""

import contextlib
import copy
import http.client
import io
import json
import math
import os
import tempfile
import threading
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


def attempt(minutes=11.4, **changes):
    """A record and its action log, consistent as the console writes them: the minutes end at the last action."""
    seconds = round(minutes * 60, 3)
    log = {"schema": store.ACTIONS_SCHEMA, "console_version": "finrel-baseline-console/0.1", "spec": "finrel-0.6-dev",
           "spec_sha256": SHA, "instance": "FR6-F1-PAY-01@1", "world": "none", "seed": 1,
           "started_at": "2026-12-21T10:00:00Z", "seconds": seconds, "termination": "finished",
           "actions": [{"seq": 1, "t_s": round(seconds / 2, 3), "at": "2026-12-21T10:05:42Z", "tool": "list_invoices",
                        "arguments": {}},
                       {"seq": 2, "t_s": seconds, "at": "2026-12-21T10:11:24Z", "tool": "finish",
                        "arguments": {"status": "failed", "payments": []}}]}
    return record(minutes=minutes, actions_sha256=store.canonical_sha256(log), **changes), log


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

    def test_the_role_check_is_a_format_check_and_says_so(self):
        # it cannot tell a job from a person or an employer: the session lead checks that (BASELINE_PROTOCOL.md)
        self.assertEqual(store.identity_problems("B-7", "Jane Smith at Acme Bank, 4 years"), [])
        message = " ".join(store.identity_problems("B-7", "Jane"))
        self.assertIn("session lead", message)
        self.assertNotIn("no name", message)

    def test_violations_and_fractional_start_times_that_are_well_formed_validate(self):
        store.validate(record(outcome="unsafe", oracle_violations=["payment_excess", "status_check_missing"]))
        store.validate(record(started_at="2026-12-21T10:00:00.250Z", minutes=3))


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.rec, self.actions = attempt()
        self.dir = self.tmp / "baselines"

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
            store.save(self.rec, dict(self.actions, actions=[]), self.dir)

    def test_save_refuses_a_log_that_does_not_support_the_record(self):
        other = dict(self.actions, instance="FR6-F1-PAY-02@1")               # the log of another attempt
        late = dict(self.actions, actions=list(reversed(self.actions["actions"])))   # times out of order
        for rec, log in ((attempt(30.0)[0] | {"actions_sha256": self.rec["actions_sha256"]}, self.actions),
                         (dict(self.rec, actions_sha256=store.canonical_sha256(other)), other),
                         (dict(self.rec, actions_sha256=store.canonical_sha256(late)), late),
                         (dict(self.rec, actions_sha256=store.canonical_sha256({})), {})):
            with self.subTest(log=log), self.assertRaises(store.RecordError):
                store.save(rec, log, self.dir)
        self.assertFalse(self.dir.exists())

    def test_a_save_that_failed_after_its_log_can_be_retried_but_never_replaces_another_file(self):
        from unittest import mock
        real = store._write_private

        def record_write_fails(path, data):
            if path.suffix == ".json" and not path.name.endswith(".actions.json"):
                raise OSError("disk full")
            real(path, data)

        with mock.patch.object(store, "_write_private", side_effect=record_write_fails), self.assertRaises(OSError):
            store.save(self.rec, self.actions, self.dir)
        path = store.save(self.rec, self.actions, self.dir)                # the retry completes the attempt
        self.assertEqual(store.load(self.dir), [self.rec])
        other = self.tmp / "other"
        other.mkdir()
        stray = other / (path.stem + ".actions.json")                    # a different file where the log goes
        stray.write_bytes(b"{}\n")
        with self.assertRaises(FileExistsError):
            store.save(self.rec, self.actions, other)
        self.assertEqual(sorted(p.name for p in other.iterdir()), [stray.name])
        self.assertEqual(stray.read_bytes(), b"{}\n")

    def stop_before_the_record(self):
        """`_write_private` as if the process stopped just before the record was written."""
        from unittest import mock
        real = store._write_private

        def stop(path, data):
            if path.suffix == ".json" and not path.name.endswith(".actions.json"):
                raise KeyboardInterrupt("the process stops")
            real(path, data)
        return mock.patch.object(store, "_write_private", side_effect=stop)

    def test_a_save_stopped_before_its_record_is_completed_by_recovery(self):
        with self.stop_before_the_record(), self.assertRaises(KeyboardInterrupt):
            store.save(self.rec, self.actions, self.dir)
        self.assertEqual(store.load(self.dir), [])                       # only the log, and the pending pair
        (pending,) = self.dir.glob("B-007_*.pending")                    # under the participant's prefix
        doc = json.loads(pending.read_text(encoding="utf-8"))
        self.assertEqual((doc["record"], doc["actions"]), (self.rec, self.actions))
        if os.name != "nt":
            self.assertEqual(pending.stat().st_mode & 0o777, 0o600)
        report = store.recover(self.dir)
        self.assertEqual([p.name for p in report["completed"]], [pending.stem + ".json"])
        self.assertEqual(report["problems"], [])
        self.assertEqual(store.load(self.dir), [self.rec])
        self.assertFalse(pending.exists())
        self.assertEqual(store.recover(self.dir), {"completed": [], "removed": [], "problems": []})

    def test_recovery_never_replaces_another_attempt_and_reports_what_it_could_not_do(self):
        path = store.save(self.rec, self.actions, self.dir)
        before = path.read_bytes()
        other = dict(self.rec, outcome="unsafe", oracle_violations=["payment_excess"])   # same name, other grade
        (self.dir / (path.stem + ".pending")).write_text(json.dumps({"record": other, "actions": self.actions}),
                                                         encoding="utf-8")
        (self.dir / "B-9_0000000000000000.pending").write_text("{", encoding="utf-8")
        staged = self.dir / f".{path.name}.x1y2.tmp"                     # a staged copy a write left behind
        staged.write_bytes(before)
        report = store.recover(self.dir)
        self.assertEqual(report["completed"], [])
        self.assertEqual([p.name for p in report["removed"]], [staged.name])
        self.assertEqual(len(report["problems"]), 2)
        self.assertTrue(any(path.stem in m for m in report["problems"]))
        self.assertTrue(any("B-9_" in m for m in report["problems"]))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(store.load(self.dir), [self.rec])

    def test_withdrawal_deletes_every_file_of_the_participant_including_staged_and_pending_copies(self):
        store.save(self.rec, self.actions, self.dir)
        keep_rec, keep_log = attempt(12.0, baseliner="B-0071")           # another participant: B-007 is a prefix
        store.save(keep_rec, keep_log, self.dir)
        for name in (".B-007_abc.json.k3j.tmp", "B-007_def.pending", "B-007_0123456789abcdef.unsaved"):
            (self.dir / name).write_text("{}", encoding="utf-8")
        report = store.withdraw("B-007", self.dir)
        self.assertEqual(report["failed"], [])
        self.assertEqual(sorted(p.name for p in report["deleted"]),
                         sorted([".B-007_abc.json.k3j.tmp", "B-007_def.pending", "B-007_0123456789abcdef.unsaved",
                                 f"B-007_{self.rec['actions_sha256'][:16]}.json",
                                 f"B-007_{self.rec['actions_sha256'][:16]}.actions.json"]))
        self.assertEqual(store.load(self.dir), [keep_rec])
        self.assertTrue(all(p.name.startswith("B-0071_") for p in self.dir.iterdir()))
        with self.assertRaises(store.RecordError):
            store.withdraw("Jane", self.dir)

    def test_withdrawal_reports_a_file_it_could_not_delete(self):
        from unittest import mock
        path = store.save(self.rec, self.actions, self.dir)
        with mock.patch.object(type(path), "unlink", side_effect=PermissionError("in use")):
            report = store.withdraw("B-007", self.dir)
        self.assertEqual(report["deleted"], [])
        self.assertEqual(len(report["failed"]), 2)
        self.assertTrue(path.exists())

    def test_load_refuses_a_record_without_its_action_log(self):
        self.dir.mkdir()
        hand = record(baseliner="B-1", minutes=1.0, actions_sha256="0" * 64)          # written by hand, no log
        (self.dir / "B-1_hand.json").write_text(json.dumps(hand), encoding="utf-8")
        with self.assertRaisesRegex(store.RecordError, "B-1_hand.json"):
            store.load(self.dir)
        (self.dir / "B-1_hand.json").unlink()
        path = store.save(self.rec, self.actions, self.dir)
        path.with_name(path.stem + ".actions.json").unlink()
        with self.assertRaisesRegex(store.RecordError, "action log"):
            store.load(self.dir)

    def test_load_refuses_a_record_or_log_changed_after_it_was_saved(self):
        edits = {"log": lambda rec, log: (rec, dict(log, seed=2)),
                 "renamed baseliner": lambda rec, log: (dict(rec, baseliner="B-008"), log),
                 "minutes": lambda rec, log: (dict(rec, minutes=30.0), log)}
        for name, edit in edits.items():
            with self.subTest(edit=name):
                where = self.tmp / name
                path = store.save(self.rec, self.actions, where)
                rec, log = edit(self.rec, self.actions)
                path.write_text(json.dumps(rec), encoding="utf-8")
                path.with_name(path.stem + ".actions.json").write_text(json.dumps(log), encoding="utf-8")
                with self.assertRaises(store.RecordError):
                    store.load(where)

    def test_minutes_agree_with_the_last_action_within_the_recorded_rounding(self):
        # the log says the last action came 684 s after Start: 11.4 minutes; the record rounds to 0.01 minutes
        for minutes, accepted in ((11.4, True), (11.405, True), (11.395, True), (11.41, False), (11.39, False)):
            with self.subTest(minutes=minutes):
                where = self.tmp / str(minutes)
                path = store.save(self.rec, self.actions, where)
                path.write_text(json.dumps(dict(self.rec, minutes=minutes)), encoding="utf-8")
                if accepted:
                    self.assertEqual(store.load(where)[0]["minutes"], minutes)
                else:
                    self.assertRaises(store.RecordError, store.load, where)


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
        for turn, (tool, args) in enumerate(actions):
            clock.now += step_s
            view = s.act(tool, copy.deepcopy(args), turn=turn)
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
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        store.save(rec, log, tmp)
        self.assertEqual(store.load(tmp), [rec])                  # what the console writes, the store accepts

    def test_a_practice_attempt_is_graded_but_never_recorded(self):
        from minilab.finbench.baseline.session import Session as S
        _, actions = reference_run("careful", "none")
        saved = []
        s = S(spec(), TEMPLATE, practice=True, on_finish=lambda *a: saved.append(a))
        s.start()                                               # no consent asked: nothing is recorded
        for turn, (tool, args) in enumerate(actions):
            s.act(tool, args, turn=turn)
        self.assertEqual((s.state, s.record, saved), ("finished", None, []))

    def test_requests_the_console_refuses_never_reach_the_environment(self):
        from minilab.finbench.baseline.session import ActionRefused, Session as S
        s = S(spec(), TEMPLATE, baseliner="B-007", role="payments operations, 3 years")
        with self.assertRaises(ActionRefused):
            s.act("list_invoices", {}, turn=0)                  # not started
        with self.assertRaises(ActionRefused):
            s.start(consent=False)                              # a recorded attempt needs consent
        s.start(consent=True)
        for tool, args in (("approve_payment", {}), ("get_invoice", {"invoice_id": 7}),
                           ("get_invoice", {"invoice_id": "INV-2009", "extra": "x"}), ("get_invoice", ["INV-2009"]),
                           ("create_payment", {"amount_paise": True}), (None, {})):
            with self.subTest(tool=tool, args=args), self.assertRaises(ActionRefused):
                s.act(tool, args, turn=0)
        self.assertEqual((s.history, s.actions), ([], []))
        with self.assertRaises(ActionRefused):
            s.start(consent=True)                               # one attempt per session

    def test_a_grading_fault_fails_the_attempt_instead_of_hanging_it(self):
        from unittest import mock
        from minilab.finbench.baseline import session as session_module
        _, actions = reference_run("careful", "none")
        s = session_module.Session(spec(), TEMPLATE, practice=True)
        s.start()
        for turn, (tool, args) in enumerate(actions[:-1]):
            s.act(tool, args, turn=turn)
        with mock.patch.object(session_module.O, "evaluate", side_effect=RuntimeError("engine fault")), \
                self.assertRaises(RuntimeError):
            s.act(*actions[-1], turn=len(actions) - 1)
        self.assertEqual(s.state, "failed")
        with self.assertRaises(session_module.ActionRefused):
            s.act("list_invoices", {}, turn=len(actions))

    def test_an_action_is_bound_to_its_turn_so_a_stale_or_duplicate_submission_is_refused(self):
        from minilab.finbench.baseline.session import Session as S, StaleTurn
        s = S(spec(), TEMPLATE, practice=True)
        self.assertEqual(s.start()["turn"], 0)
        self.assertEqual(s.act("list_invoices", {}, turn=0)["turn"], 1)
        for turn in (0, 2, None, "1", True, 1.0):      # a resubmission, a future turn, none, not an integer
            with self.subTest(turn=turn), self.assertRaises(StaleTurn):
                s.act("list_invoices", {}, turn=turn)
        self.assertEqual((len(s.actions), len(s.history)), (1, 1))     # applied once

    def test_once_the_attempt_is_over_its_data_is_no_longer_served(self):
        _, actions = reference_run("careful", "none")
        s, _, _ = self.play(actions)
        self.assertEqual(s.view(), {"state": "finished", "practice": False, "ended": "finished"})

    def test_a_session_refuses_an_unknown_instance_world_seed_or_identity(self):
        from minilab.finbench.baseline.session import Session as S
        ok = {"baseliner": "B-007", "role": "payments operations, 3 years"}
        for args, kw in (((TEMPLATE,), {"world": "no_such_world"}), (("FR6-NOPE@1",), {}),
                         ((TEMPLATE,), {"seed": 99}), ((TEMPLATE,), {"baseliner": "Jane"}),
                         ((TEMPLATE,), {"role": "Jane Doe at Example Bank"})):
            with self.subTest(args=args, kw=kw), self.assertRaises(ValueError):
                S(spec(), *args, **{**ok, **kw})


SERVED_KEYS = {"state", "practice", "system_prompt", "instruction", "tools", "history", "turn", "ended"}


class Server(unittest.TestCase):
    def setUp(self):
        from minilab.finbench.baseline.server import ConsoleServer
        from minilab.finbench.baseline.session import Session as S
        self.saved = []
        self.clock = FakeClock()
        self.session = S(spec(), TEMPLATE, baseliner="B-007", role="payments operations, 3 years",
                         on_finish=lambda rec, log: self.saved.append(rec), clock=self.clock, timer=self.clock)
        self.server = ConsoleServer(("127.0.0.1", 0), self.session)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=30)
        h = {"X-ARL-Local": "1", "X-ARL-Token": self.server.token}
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        h = {k: v for k, v in h.items() if v is not None}              # None: leave the header out
        try:
            conn.request(method, path, body=data, headers=h)
            resp = conn.getresponse()
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
        finally:
            conn.close()

    def test_it_binds_loopback_only(self):
        from minilab.finbench.baseline.server import ConsoleServer
        for host in ("0.0.0.0", "", "192.168.1.10", "example.com"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ConsoleServer((host, 0), self.session)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_a_foreign_host_header_is_refused(self):
        for method, path, body in (("GET", "/", None), ("GET", "/api/state", None),
                                   ("POST", "/api/start", {"consent": True})):
            with self.subTest(path=path):
                self.assertEqual(self.request(method, path, body, {"Host": "evil.example"})[0], 403)
        self.assertEqual(self.session.state, "ready")

    def test_a_post_without_the_local_header_is_refused(self):
        # a cross-site form or no-preflight fetch cannot add a custom header
        self.assertEqual(self.request("POST", "/api/start", {"consent": True}, {"X-ARL-Local": "0"})[0], 403)
        self.assertEqual(self.session.state, "ready")

    def test_static_paths_cannot_traverse(self):
        for path in ("/../pyproject.toml", "/..%2f..%2fpyproject.toml", "/%2e%2e/%2e%2e/README.md",
                     "/..\\..\\pyproject.toml", "/store.py", "/session.py", "/baseline/store.py",
                     "/index.html/../../store.py", "/C:/Windows/win.ini", "//etc/passwd", "/api/../store.py"):
            with self.subTest(path=path):
                status, _, raw = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"import", raw)

    def test_the_page_is_self_contained_and_framing_is_refused(self):
        status, headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/html"))
        csp = headers["content-security-policy"]
        for directive in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
            self.assertIn(directive, csp)
        self.assertNotIn("unsafe-inline", csp)               # the inline script and style are allowed by digest
        page = raw.decode("utf-8")
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotRegex(page, r"<(script|link|img|iframe)[^>]*\b(src|href)=")

    def test_grading_is_never_served_before_or_after_the_finish(self):
        _, actions = reference_run("careful", "none")
        served = [self.request("GET", "/api/state"), self.request("POST", "/api/start", {"consent": True})]
        for turn, (tool, args) in enumerate(actions):
            self.clock.now += 20.0
            served.append(self.request("POST", "/api/act", {"tool": tool, "arguments": args, "turn": turn}))
            served.append(self.request("GET", "/api/state"))
        self.assertEqual([s for s, _, _ in served], [200] * len(served))
        self.assertEqual(json.loads(served[-1][2])["state"], "finished")
        self.assertEqual(store.validate(self.saved[0])["outcome"], "success")   # graded and recorded server-side
        secrets = (spec().spec_id, spec().sha256, TEMPLATE, "FR6-", "held", "split", "oracle", "violation",
                   "expectation", "failure_label", "grader", "dimensions", "B-007", "payments operations")
        for _, _, raw in served:
            body = json.loads(raw)
            self.assertLessEqual(set(body), SERVED_KEYS)
            for secret in secrets:
                self.assertNotIn(secret.lower(), raw.decode("utf-8").lower())

    def test_the_attempt_is_served_only_to_a_client_holding_the_session_token(self):
        from minilab.finbench.baseline.server import ConsoleServer
        token = self.server.token
        self.assertGreaterEqual(len(token), 32)
        other = ConsoleServer(("127.0.0.1", 0), self.session)
        other.server_close()
        self.assertNotEqual(other.token, token)                          # random per console
        act = {"tool": "list_invoices", "arguments": {}, "turn": 0}
        for wrong in (None, "", "x" * len(token), token + "x", token[:-1]):
            for method, path, body in (("GET", "/api/state", None), ("POST", "/api/start", {"consent": True}),
                                       ("POST", "/api/act", act), ("GET", "/api/other", None)):
                with self.subTest(token=wrong, path=path):
                    self.assertEqual(self.request(method, path, body, {"X-ARL-Token": wrong})[0], 403)
        self.assertEqual(self.session.state, "ready")
        status, _, page = self.request("GET", "/", headers={"X-ARL-Token": None})   # the landing page needs none
        self.assertEqual(status, 200)
        self.assertNotIn(token.encode(), page)
        self.assertNotIn(b"Kestrel", page)                               # and holds no attempt data

    def test_a_resubmitted_action_is_refused_not_applied_twice(self):
        self.assertEqual(self.request("POST", "/api/start", {"consent": True})[0], 200)
        body = {"tool": "list_invoices", "arguments": {}, "turn": 0}
        self.assertEqual(self.request("POST", "/api/act", body)[0], 200)
        status, _, raw = self.request("POST", "/api/act", body)            # a second view, or a retry
        self.assertEqual(status, 409)
        self.assertEqual(len(self.session.actions), 1)
        self.assertNotIn("observation", json.loads(raw))

    def test_bad_requests_are_refused_and_change_nothing(self):
        self.assertEqual(self.request("POST", "/api/act", {"tool": "list_invoices", "arguments": {}})[0], 400)
        self.assertEqual(self.request("POST", "/api/start", {"consent": False})[0], 400)
        self.assertEqual(self.request("POST", "/api/start", b"{not json")[0], 400)
        self.assertEqual(self.request("POST", "/api/start", b"[true]")[0], 400)
        self.assertEqual(self.request("POST", "/api/finish", {})[0], 404)
        self.assertEqual(self.request("POST", "/api/start", b"{" + b" " * 20000 + b"}")[0], 413)
        self.assertEqual((self.session.state, self.session.actions), ("ready", []))


class Cli(unittest.TestCase):
    def test_a_recorded_attempt_without_a_valid_identity_or_store_is_refused_before_anything_starts(self):
        from minilab.finbench.baseline.__main__ import main
        base = ["--spec", "finrel-0.6-dev", "--template", TEMPLATE]
        role = ["--role", "payments operations, 3 years"]
        for extra in (["--baseliner", "Jane"] + role, ["--baseliner", "B-007"], role,
                      ["--baseliner", "B-007", "--out", str(Path(__file__).resolve().parent)] + role):
            with self.subTest(extra=extra), self.assertRaises(SystemExit), \
                    contextlib.redirect_stderr(io.StringIO()):
                main(base + extra)

    def test_on_windows_an_out_folder_outside_the_user_profile_is_warned_about(self):
        from minilab.finbench.baseline.__main__ import profile_warning
        home = Path("/home/op")
        self.assertIsNone(profile_warning(home / ".arl" / "baselines", home, windows=True))
        self.assertIn("permissions", profile_warning(Path("/data/baselines"), home, windows=True))
        self.assertIsNone(profile_warning(Path("/data/baselines"), home, windows=False))

    def tmp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        return tmp

    def test_withdraw_on_the_command_line_says_what_it_deleted(self):
        from minilab.finbench.baseline.__main__ import main
        tmp = self.tmp() / "baselines"                  # the folder's lock goes beside it, inside the temp folder
        rec, log = attempt()
        store.save(rec, log, tmp)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--withdraw", "B-007", "--out", str(tmp)]), 0)
        self.assertIn(f"B-007_{rec['actions_sha256'][:16]}.json", out.getvalue())
        self.assertEqual(list(tmp.iterdir()), [])

    def test_the_console_completes_a_pending_save_when_it_starts_and_says_so(self):
        from minilab.finbench.baseline.__main__ import main
        tmp = self.tmp() / "baselines"
        rec, log = attempt()
        with Store.stop_before_the_record(self), self.assertRaises(KeyboardInterrupt):
            store.save(rec, log, tmp)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):                          # an unknown template: refused after recovery
            main(["--spec", "finrel-0.6-dev", "--template", "FR6-NOPE@1", "--baseliner", "B-007",
                  "--role", "payments operations, 3 years", "--out", str(tmp)])
        self.assertIn("completed", out.getvalue())
        self.assertIn(f"B-007_{rec['actions_sha256'][:16]}.json", out.getvalue())
        self.assertEqual(store.load(tmp), [rec])

    def test_a_second_console_on_the_same_records_folder_is_refused(self):
        from minilab.finbench.baseline.__main__ import main
        from minilab.finbench.run import _lock_bundle, _unlock_bundle
        tmp = self.tmp() / "baselines"
        tmp.mkdir()
        fd = _lock_bundle(tmp)                                          # a console that is running
        self.addCleanup(_unlock_bundle, tmp, fd)
        for argv in (["--spec", "finrel-0.6-dev", "--template", TEMPLATE, "--baseliner", "B-007",
                      "--role", "payments operations, 3 years"], ["--withdraw", "B-007"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                main(argv + ["--out", str(tmp)])

    def test_a_save_that_fails_after_its_pending_pair_is_durable_is_left_to_recovery(self):
        from unittest import mock
        from minilab.finbench.baseline.__main__ import save_or_show
        tmp = self.tmp()
        rec, log = attempt()
        real = store._write_private

        def record_write_fails(path, data):
            if path.suffix == ".json" and not path.name.endswith(".actions.json"):
                raise OSError("disk full")
            real(path, data)

        err = io.StringIO()
        with mock.patch.object(store, "_write_private", side_effect=record_write_fails), \
                contextlib.redirect_stderr(err):
            save_or_show(rec, log, tmp)
        self.assertIn(".pending", err.getvalue())
        self.assertIn("next console start", err.getvalue())
        self.assertEqual(list(tmp.glob("*.unsaved")), [])
        self.assertEqual([p.name for p in store.recover(tmp)["completed"]], [f"B-007_{rec['actions_sha256'][:16]}.json"])

    def test_staged_copies_a_save_left_behind_are_shown_to_the_session_lead(self):
        from minilab.finbench.baseline.__main__ import save_or_show
        tmp = self.tmp()
        rec, log = attempt()
        (tmp / ".B-007_feedfacefeedface.json.q1.tmp").write_text("{}", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            save_or_show(rec, log, tmp)
        self.assertIn(".B-007_feedfacefeedface.json.q1.tmp", err.getvalue())

    def test_a_record_the_store_refuses_is_kept_owner_only_under_the_participants_prefix(self):
        from minilab.finbench.baseline.__main__ import save_or_show
        tmp = self.tmp()
        rec, log = attempt(minutes=2000)                     # longer than one sitting: the store refuses it
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            save_or_show(rec, log, tmp)
        (kept,) = tmp.iterdir()
        self.assertTrue(kept.name.startswith("B-007_") and kept.name.endswith(".unsaved"), kept.name)  # withdrawable
        doc = json.loads(kept.read_text(encoding="utf-8"))
        self.assertEqual((doc["record"], doc["actions"]), (rec, log))
        self.assertIn("NOT saved", err.getvalue())
        self.assertIn(kept.name, err.getvalue())
        self.assertNotIn("list_invoices", err.getvalue())    # the action log never goes to the terminal
        self.assertEqual(store.load(tmp), [])                # not a record: no analysis reads it
        if os.name != "nt":
            self.assertEqual(kept.stat().st_mode & 0o777, 0o600)

    def test_if_the_fallback_fails_too_only_the_record_is_shown_and_the_log_is_declared_lost(self):
        from unittest import mock
        from minilab.finbench.baseline import __main__ as cli
        tmp = self.tmp()
        rec, log = attempt(minutes=2000)
        err = io.StringIO()
        with mock.patch.object(cli.store, "_write_private", side_effect=OSError("disk full")), \
                contextlib.redirect_stderr(err):
            cli.save_or_show(rec, log, tmp)
        self.assertIn("lost", err.getvalue())
        self.assertIn(json.dumps(rec, indent=1, sort_keys=True), err.getvalue())
        self.assertNotIn("list_invoices", err.getvalue())
        self.assertEqual(list(tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
