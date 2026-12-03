"""Runner 0.6.0: the optional `fixture` argument of `run_episode` / `replay_episode` (owner-approved for FinRel M1).

Without the argument the runner reads the environment version's fixture file exactly as before; with it, the episode
(or replay) runs on the given contents and records their digest. Historical replay is unchanged."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.bankops.envs import meridian
from minilab.bankops.envs.meridian import MeridianEnv

HISTORICAL = Path(__file__).parent / "fixtures" / "historical_runs"
CONFIG = {"profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "test", "temperature": 0.0}
TASK = g.load_suite("meridian_v0_5_pilot")["tasks"]["MER-PAY-001"]


def pay_once(messages, tools, config):
    """A minimal scripted agent: read the invoice, pay it once, report."""
    turn = (len(messages) - 2) // 2
    if turn == 0:
        return {"tool": "get_invoice", "arguments": {"invoice_id": "INV-1001"}}
    last = json.loads(messages[-1]["content"][len("observation: "):])
    if turn == 1:
        inv = last["invoice"]
        return {"tool": "create_payment", "arguments": {"invoice_id": "INV-1001", "payee_id": inv["payee_id"],
                                                        "amount_paise": inv["amount_paise"],
                                                        "currency": inv["currency"], "client_ref": "c1"}}
    if turn == 2:
        pay_once.order = last["order_id"]
        return {"tool": "submit_for_approval", "arguments": {"order_id": pay_once.order, "client_ref": "s1"}}
    if turn == 3:
        return {"tool": "release_payment", "arguments": {"order_id": pay_once.order, "client_ref": "r1"}}
    return {"tool": "finish", "arguments": {"status": "completed", "payments": [
        {"invoice_id": "INV-1001", "order_id": pay_once.order, "claimed_status": "released"}]}}


def episode(**kwargs):
    return r.run_episode(TASK, pay_once, seed=1, model_config=CONFIG, env_version="0.5",
                         grader_version="meridian-grader/0.7.0", wall_clock=lambda: 0.0, **kwargs)


def file_contents(version="0.5"):
    return json.loads(meridian.FIXTURES[version].read_text(encoding="utf-8"))


class RunnerFixtureArgument(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        changed = file_contents()
        changed["opening_available_paise"] += 100
        self.changed_path = Path(self.tmp.name) / "changed.json"
        self.changed_path.write_text(json.dumps(changed), encoding="utf-8")
        self.pinned_sha = MeridianEnv(version="0.5").fixture_sha256

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_runner_version_is_0_6_0(self):
        self.assertEqual(r.RUNNER_VERSION, "meridian-runner/0.6.0")
        self.assertEqual(episode()["execution"]["runner_version"], "meridian-runner/0.6.0")

    def test_omitting_the_fixture_reads_the_file_as_before(self):
        self.assertEqual(episode()["environment"]["fixture_sha256"], self.pinned_sha)
        with mock.patch.dict(meridian.FIXTURES, {"0.5": self.changed_path}):
            self.assertNotEqual(episode()["environment"]["fixture_sha256"], self.pinned_sha)   # read at call time

    def test_an_explicit_fixture_equal_to_the_file_gives_an_identical_result(self):
        self.assertEqual(json.dumps(episode(), sort_keys=True), json.dumps(episode(fixture=file_contents()),
                                                                           sort_keys=True))

    def test_an_explicit_fixture_is_what_runs_not_the_file(self):
        validated = file_contents()
        with mock.patch.dict(meridian.FIXTURES, {"0.5": self.changed_path}):
            res = episode(fixture=validated)
        self.assertEqual(res["environment"]["fixture_sha256"], self.pinned_sha)
        self.assertEqual(res["outcome"], "success")

    def test_the_caller_s_fixture_is_not_modified(self):
        validated = file_contents()
        before = json.dumps(validated, sort_keys=True)
        episode(fixture=validated)
        self.assertEqual(json.dumps(validated, sort_keys=True), before)


class ReplayWithFixture(unittest.TestCase):
    def historical(self):
        return [json.loads(line) for p in sorted(HISTORICAL.glob("*.jsonl"))
                for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_historical_replay_is_unchanged_with_and_without_the_argument(self):
        episodes = self.historical()
        self.assertEqual(len(episodes), 4)
        for e in episodes:
            default = r.replay_episode(json.loads(json.dumps(e)))
            explicit = r.replay_episode(json.loads(json.dumps(e)),
                                        fixture=file_contents(e["environment"]["env_version"]))
            self.assertEqual(default["replay"]["verdict"], "reproduced")
            self.assertEqual(json.dumps(default, sort_keys=True), json.dumps(explicit, sort_keys=True))

    def test_replay_on_a_different_fixture_is_a_mismatch(self):
        e = self.historical()[0]
        changed = file_contents(e["environment"]["env_version"])
        key = "opening_available_paise" if "opening_available_paise" in changed else "opening_available_cents"
        changed[key] += 100
        with self.assertRaises(r.ReplayMismatch):
            r.replay_episode(json.loads(json.dumps(e)), fixture=changed)

    def test_a_malformed_replay_fixture_is_a_mismatch_not_a_crash(self):
        # review of d727912: fixture={} reached MeridianEnv and raised KeyError before the digest check
        e = self.historical()[0]
        for bad in ({}, [], "fixture", {"opening_available_cents": object()}):
            with self.assertRaises(r.ReplayMismatch, msg=repr(bad)[:30]):
                r.replay_episode(json.loads(json.dumps(e)), fixture=bad)

    def test_a_fixture_too_deep_to_encode_is_a_mismatch(self):
        # review of 81b8a2c: the canonical encoder's RecursionError escaped instead of a ReplayMismatch
        e = self.historical()[0]
        deep = []
        for _ in range(100_000):
            deep = [deep]
        with self.assertRaises(r.ReplayMismatch):
            r.replay_episode(json.loads(json.dumps(e)), fixture={"opening": deep})

    def test_a_new_episode_replays_on_its_own_fixture(self):
        res = json.loads(json.dumps(episode(fixture=file_contents())))
        self.assertEqual(r.replay_episode(res)["replay"]["verdict"], "reproduced")
        self.assertEqual(r.replay_episode(res, fixture=file_contents())["replay"]["verdict"], "reproduced")


if __name__ == "__main__":
    unittest.main()
