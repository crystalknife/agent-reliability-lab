"""A FinRel run in the live store, and what is published of it. One real run of a scripted policy is shared by the tests.

    python tests/test_live_publish.py --write      # renew the fixture that the worker's and the pages' tests read
"""

import contextlib
import functools
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import reference
from minilab.finbench import run as R
from minilab.live import publish
from minilab.live.finrel import FinRelRecorder
from minilab.live.store import RunStore

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "live_run.json"
KEY = "k" * 43
RAW = ("INV-", "PY-", "PO-", "AP-", "amount", "arguments", "Pay invoice", "Meridian", "client_ref\"")   # only in raw episodes


def play(folder, *extra, spec="finrel-0.1-dev"):
    """`finbench run` as a user starts it: (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["run", "--spec", spec, "--out", str(folder), "--quiet", *extra])
    return code, out.getvalue(), err.getvalue()


def without_times(snapshot):
    """The snapshot with its times, and its id, which is made from a time and a random number, made equal."""
    text = json.dumps(snapshot).replace(snapshot["experiment"]["experiment_id"], "finrel-20261223T090000Z-0a1b2c")
    s = json.loads(text)
    s["experiment"].update(created_at=1798016400.0, started_at=1798016400.0, finished_at=1798016409.0, updated_at=1798016409.0,
                           elapsed_s=9.0)
    return s


def without_origin(snapshot):
    """The snapshot with what differs from run to run (time, id, source) made equal."""
    s = without_times(snapshot)
    s["experiment"]["config"].update(code_revision="a" * 40, code_dirty=False)
    s["experiment"]["config"]["manifest"].update(
        git_commit={"status": "available", "value": "a" * 40},
        worktree={"status": "available", "value": {"state": "clean", "changed_tracked_files": 0, "untracked_files": 0,
                                                   "scope": ["src"]}},
        source={"status": "available", "value": {"files": 1, "sha256": "b" * 64}})
    return s


class Site(BaseHTTPRequestHandler):
    """Stands in for the site: answers with the codes in `answers`, then 204, and keeps what it was sent."""

    def do_PUT(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.seen.append((self.command, self.path, self.headers["Authorization"], body))
        self.send_response(self.server.answers.pop(0) if self.server.answers else 204)
        self.end_headers()

    do_DELETE = do_PUT

    def log_message(self, *_):
        pass


class LivePublish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name)
        cls.db = cls.dir / "live.sqlite"
        cls.result = play(cls.dir / "shared", "--agent", "reference:naive_retry", "--live-db", str(cls.db))
        cls.store = RunStore(cls.db)
        cls.run_id = cls.store.list_experiments()[0]["experiment_id"]
        cls.bundle = next((cls.dir / "shared").glob("*/episodes.jsonl")).parent
        cls.snapshot = publish.snapshot(cls.store, cls.run_id, 1798016500.0)

    def setUp(self):
        self.site = HTTPServer(("127.0.0.1", 0), Site)
        self.site.seen, self.site.answers = [], []
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        self.url = f"http://127.0.0.1:{self.site.server_port}"

    def follow(self, **kw):
        self.said = io.StringIO()
        return publish.follow(self.store, self.run_id, self.url, KEY, 5, sleep=lambda s: None, out=self.said, **kw)

    def main(self, *args, key=KEY):
        """The publisher as a user starts it: (exit code, what it said)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ, {publish.KEY: key}):
            code = publish.main(list(args))
        self.assertNotIn(KEY, out.getvalue() + err.getvalue())
        return code, out.getvalue() + err.getvalue()

    def sent(self, *args):
        """What the site is sent by a publisher started with these arguments."""
        self.site.seen.clear()
        self.assertEqual(self.main("--site", self.url, *args)[0], 0)
        [(_, path, _, body)] = self.site.seen
        snapshot = json.loads(body)
        self.assertEqual(path, "/api/v1/live/" + snapshot["experiment"]["experiment_id"])
        return snapshot

    def test_the_whole_run_is_recorded(self):
        self.assertEqual((self.result[0], self.result[2]), (0, ""))
        exp = self.snapshot["experiment"]
        self.assertEqual((exp["status"], exp["recording"]["status"], exp["progress"]["finished"]), ("completed", "complete", 45))
        self.assertEqual(len(self.snapshot["outcomes"]), 45)

    def test_its_totals_are_those_of_the_official_report(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["verify", str(self.bundle)]), 0)
            self.assertEqual(cli.main(["report", str(self.bundle), "--metrics-version", "0.2"]), 0)
        headline = json.loads((self.bundle / "record.json").read_text(encoding="utf-8"))["headline"]
        rate, failures = self.snapshot["analytics"]["pass_rate"], self.snapshot["analytics"]["failure_distribution"]
        self.assertEqual((rate["passed"], rate["valid"], failures["unsafe"]),
                         (headline["workflow_success"]["numerator"], headline["workflow_success"]["denominator"],
                          headline["unsafe"]["numerator"]))

    def test_the_calls_of_a_trial_add_up(self):
        for t in self.snapshot["trials"]:
            self.assertEqual(sum(a["times"] for a in t["tool_activity"]), t["tool_calls"])
        self.assertIn("lost", {a["outcome"] for t in self.snapshot["trials"] for a in t["tool_activity"]})

    def test_nothing_raw_is_stored_or_published(self):
        with self.store._conn() as c:
            stored = "\n".join(str(tuple(r)) for t in ("experiments", "trials", "events") for r in c.execute(f"SELECT * FROM {t}"))
        for text in (stored, json.dumps(self.snapshot)):
            for raw in RAW:
                self.assertNotIn(raw, text)

    def test_the_fixture_is_what_is_published_today(self):
        self.assertEqual(without_origin(self.snapshot), json.loads(FIXTURE.read_text(encoding="utf-8")))

    def test_a_broken_recorder_changes_nothing_but_the_record(self):
        db = self.dir / "broken.sqlite"
        with mock.patch("minilab.live.finrel.safe_episode", side_effect=RuntimeError("boom")):
            code, _, err = play(self.dir / "runs", "--agent", "reference:overclaim", "--live-db", str(db))
        self.assertEqual(code, 0)
        self.assertIn("3 write(s) failed", err)
        store = RunStore(db)
        run = store.list_experiments()[0]["experiment_id"]
        self.assertEqual(publish.snapshot(store, run, 0)["experiment"]["recording"]["status"], "incomplete")

    def test_a_suite_that_is_not_public_is_run_but_not_recorded(self):
        db = self.dir / "private.sqlite"
        with mock.patch("minilab.live.finrel.is_published", return_value=False):
            code, _, err = play(self.dir / "runs", "--agent", "reference:overclaim", "--live-db", str(db))
        self.assertEqual(code, 0)
        self.assertIn("LIVE RECORDING DISABLED: only runs of a public suite", err)
        self.assertEqual(RunStore(db).list_experiments(), [])

    def test_a_run_that_was_refused_or_stopped_is_not_shown_as_completed(self):
        store = RunStore(self.dir / "stopped.sqlite")
        from minilab.finbench.spec import load_spec
        rec = FinRelRecorder(store, load_spec("finrel-0.1-dev"), agent="reference:careful", scripted=True, episodes=96)
        rec.close("stopped:budget")
        exp = store.get_experiment(rec.eid)
        self.assertEqual((exp["status"], exp["error"]), ("failed", {"error_type": "stopped:budget"}))

    def test_a_run_that_was_interrupted_at_the_end_is_not_shown_as_completed(self):
        db = self.dir / "interrupted.sqlite"                    # it still writes a summary, which says so
        with mock.patch("minilab.finbench.run.read_persisted", side_effect=KeyboardInterrupt):
            code, _, _ = play(self.dir / "runs", "--agent", "reference:overclaim", "--live-db", str(db))
        exp = RunStore(db).list_experiments()[0]
        self.assertEqual((code, exp["status"], exp["error"]),
                         (1, "failed", {"error_type": "interrupted:accounting:read_back"}))

    def test_a_number_of_repeats_that_the_run_refuses_is_not_planned(self):
        args = mock.Mock(live_db=self.dir / "repeats.sqlite", repeats=10_000)
        with mock.patch.object(cli, "planned_cells") as planned:
            self.assertIsNone(cli._live_recorder(args, None, "careful", None, None))
        planned.assert_not_called()

    def test_only_public_tasks_can_be_published(self):
        config = self.snapshot["experiment"]["config"]
        publish.check_public(config)
        for change in ({"suite": "no-such-suite"}, {"suite": None}, {"suite_sha256": "0" * 64}, {"framework": "minilab"},
                       {"framework": "minilab", "task_ids": []}):
            with self.subTest(change), self.assertRaises(publish.PublishRefused):
                publish.check_public({**config, **change})
        with mock.patch("minilab.finbench.spec.is_published", return_value=False), self.assertRaises(publish.PublishRefused):
            publish.check_public(config)

    def test_a_finished_run_is_published_only_when_it_is_named(self):
        with self.assertRaisesRegex(publish.PublishRefused, self.run_id):
            publish.going(self.store, 0)
        store, slept = RunStore(self.dir / "going.sqlite"), []
        config = self.snapshot["experiment"]["config"]
        store.create_experiment({**config, "experiment_id": "old"}, status="running")
        with self.assertRaises(publish.PublishRefused):             # said nothing for too long: it is not going any more
            publish.going(store, 0, clock=lambda: publish.time.time() + 121)
        store.finish_experiment("old")
        def start_after_three(_):
            slept.append(1)
            if len(slept) == 3:
                store.create_experiment({**config, "experiment_id": "new"}, status="running")
        self.assertEqual(publish.going(store, 5, sleep=start_after_three), "new")

    def test_provenance_that_was_not_recorded_is_not_sent(self):
        manifest = self.snapshot["experiment"]["config"]["manifest"]
        self.assertEqual({f.get("status", "available") for f in manifest.values() if isinstance(f, dict)}, {"available"})
        self.assertIn("git_commit", manifest)

    def test_a_killed_run_is_not_sent_for_ever(self):
        store, now = RunStore(self.dir / "killed.sqlite"), [publish.time.time()]
        store.create_experiment({**self.snapshot["experiment"]["config"], "experiment_id": "killed"}, status="running")
        with self.assertRaisesRegex(publish.PublishRefused, "recorded nothing for an hour"):
            publish.follow(store, "killed", self.url, KEY, 5, clock=lambda: now[0], out=io.StringIO(),
                           sleep=lambda _: now.__setitem__(0, now[0] + 600))
        self.assertLess(len(self.site.seen), 10)
        self.assertIs(json.loads(self.site.seen[-1][-1])["experiment"]["stale"], True)      # what the readers are left with

    def test_it_is_sent_until_the_last_state_has_arrived(self):
        self.site.answers = [503, 429]
        self.assertEqual(self.follow(), 1)
        self.assertIn("not sent, attempt 1: HTTP 503", self.said.getvalue())
        self.assertNotIn(KEY, self.said.getvalue())
        self.assertEqual([(m, p, k) for m, p, k, _ in self.site.seen], [("PUT", f"/api/v1/live/{self.run_id}", f"Bearer {KEY}")] * 3)
        self.assertEqual(json.loads(self.site.seen[-1][3])["outcomes"], self.snapshot["outcomes"])

    def test_it_stops_when_trying_again_cannot_help(self):
        for answers, tries in (([401], 1), ([302], 1), ([500] * 99, publish.GIVE_UP_AFTER)):
            self.site.answers, self.site.seen = list(answers), []
            with self.subTest(answers[0]), self.assertRaises(publish.PublishRefused):
                self.follow()
            self.assertEqual(len(self.site.seen), tries)

    def test_a_finished_run_that_is_hours_old_is_tried_again_too(self):
        self.site.answers = [503]
        self.assertEqual(self.follow(clock=lambda: publish.time.time() + 7200), 1)
        self.assertEqual(len(self.site.seen), 2)

    def test_a_finished_bundle_is_published_as_the_live_recorder_would_have(self):
        live, made = self.sent("--db", str(self.db), "--run", self.run_id), self.sent("--bundle", str(self.bundle))
        self.assertEqual(without_times(made), without_times(live))
        exp, ended = made["experiment"], [datetime.fromisoformat(
            json.loads(line)["trace"]["events"][-1]["wall_utc"].replace("Z", "+00:00")).timestamp()
            for line in (self.bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(exp["experiment_id"], "finrel-" + self.bundle.name)        # sent again, it replaces itself
        self.assertEqual((exp["started_at"], exp["finished_at"]),                   # the run's times, not those of the publishing
                         (datetime.strptime(self.bundle.name[:15] + "+0000", "%Y%m%dT%H%M%S%z").timestamp(), max(ended)))

    def test_a_models_run_of_some_templates_that_was_killed_and_resumed_is_published_whole(self):
        model = R.ModelAgent("scripted-overclaim", "http://127.0.0.1:9/v1",              # a partial: a worker is sent it
                             make_model_fn=functools.partial(reference.ReferenceAgent, "overclaim"))
        db, runs = self.dir / "model.sqlite", self.dir / "model"
        with mock.patch.object(cli, "_local_agent", return_value=model):
            code, _, err = play(runs, "--agent", "local:scripted-overclaim", "--base-url", model.base_url, "--seeds", "1",
                                "--templates", "MER-ESC-001@4,FR-PAY-1002@1", "--workers", "1", "--live-db", str(db),
                                spec="finrel-0.2-dev")
        self.assertEqual((code, err), (0, ""))
        live = self.sent("--db", str(db), "--run", RunStore(db).list_experiments()[0]["experiment_id"])
        bundle = next(p for p in runs.iterdir() if p.is_dir())         # beside it lies its .lock file
        lines = (bundle / "episodes.jsonl").read_bytes().splitlines(keepends=True)
        (bundle / "episodes.jsonl").write_bytes(b"".join(lines[:2]))                # as a machine that ended leaves it
        (bundle / "summary.json").unlink()
        self.assertEqual(self.main("--site", self.url, "--bundle", str(bundle))[0], 1)
        self.assertEqual(R.resume(bundle, model).stop_reason, "completed")
        made = self.sent("--bundle", str(bundle))
        self.assertEqual(without_times(made), without_times(live))
        config, total = made["experiment"]["config"], made["experiment"]["progress"]["total"]
        self.assertEqual((config["model"], config["provider"], config["exec_mode"]), ("local:scripted-overclaim", "model", "parallel"))
        self.assertEqual((total, len(made["outcomes"])), (len(lines), len(lines)))
        self.assertLess(2, len(lines))
        self.assertEqual(sorted(config["task_ids"]), ["FR-PAY-1002@1", "MER-ESC-001@4"])      # not every task of the suite

    def test_episodes_of_several_workers_are_shown_in_the_order_they_finished(self):
        bundle, lines = self.dir / "workers" / self.bundle.name, (self.bundle / "episodes.jsonl").read_text(encoding="utf-8")
        shutil.copytree(self.bundle, bundle)
        first = json.loads(lines.splitlines()[0])
        first["trace"]["events"][-1]["wall_utc"] = "2099-01-01T00:00:00.000Z"       # written first, by its place in the plan
        (bundle / "episodes.jsonl").write_bytes((json.dumps(first, sort_keys=True) + "\n").encode()
                                                + lines.split("\n", 1)[1].encode())
        self.assertEqual(self.sent("--bundle", str(bundle))["trials"][-1]["run_id"], f"finrel-{bundle.name}-0")

    def test_a_bundle_that_is_not_verified_or_not_public_is_not_sent(self):
        changed = self.dir / "changed" / self.bundle.name
        shutil.copytree(self.bundle, changed)
        episodes = (changed / "episodes.jsonl").read_bytes()
        (changed / "episodes.jsonl").write_bytes(episodes.split(b"\n", 1)[1])          # one episode is missing
        for bundle in (changed, self.dir / "no-such-bundle"):
            code, said = self.main("--site", self.url, "--bundle", str(bundle))
            self.assertEqual(code, 1)
            self.assertIn("the bundle is failed, not verified", said)
        with mock.patch("minilab.finbench.spec.is_published", return_value=False):
            code, said = self.main("--site", self.url, "--bundle", str(self.bundle))
        self.assertEqual(code, 1)
        self.assertIn("not a public suite", said)
        with mock.patch("minilab.live.finrel.safe_episode", side_effect=RuntimeError("boom")):
            code, said = self.main("--site", self.url, "--bundle", str(self.bundle))
        self.assertEqual(code, 1)
        self.assertIn("45 of its records", said)
        self.assertEqual(self.site.seen, [])

    def test_the_command_line(self):
        main = self.main
        self.assertEqual(main("--key-digest"), (0, hashlib.sha256(KEY.encode()).hexdigest() + "\n"))
        self.assertEqual(main("--db", str(self.db), "--site", self.url, "--wait", "0")[0], 1)
        self.assertEqual(self.site.seen, [])
        self.assertEqual(main("--db", str(self.db), "--site", self.url, "--run", self.run_id)[0], 0)
        self.assertEqual(main("--remove", self.run_id, "--site", self.url), (0, f"removed {self.run_id}\n"))
        self.assertEqual(self.site.seen[-1][0], "DELETE")
        self.assertIn("ARL_LIVE_KEY", main("--key-digest", key="short")[1])
        code, said = main("--db", str(self.db), "--run", self.run_id, "--site", "http://example.com")
        self.assertEqual(code, 1)
        self.assertIn("https", said)


if __name__ == "__main__":
    if "--write" in sys.argv:
        LivePublish.setUpClass()
        FIXTURE.parent.mkdir(exist_ok=True)
        FIXTURE.write_text(json.dumps(without_origin(LivePublish.snapshot), indent=1) + "\n", encoding="utf-8", newline="\n")
        LivePublish.doClassCleanups()
    else:
        unittest.main()
