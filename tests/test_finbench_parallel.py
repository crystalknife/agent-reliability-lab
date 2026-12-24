"""Runs with worker processes (B5): the same bundle as a serial run, one spending cap for all workers, and nothing that
was paid for is lost when a run stops. The paid runs use the fake provider of `test_finbench_hosted` on loopback."""

import contextlib
import io
import itertools
import json
import mmap
import multiprocessing as mp
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops import models as m
from minilab.finbench import __main__ as CLI
from minilab.finbench import analysis as AN
from minilab.finbench import hosted as H
from minilab.finbench import parallel as PAR
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import verify as V
from test_finbench_hosted import KEY_ENV, SENTINEL, FakeProvider, _TlsTerminatedLoopback, profile_dict

SPEC = S.load_spec("finrel-0.2-dev")
HERE = Path(__file__).resolve().parent


def noon():
    return 1_800_000_000.0


class Scripted:
    """A local "model" that plays the careful policy; it leaves its process id in `folder`, and the process that reaches
    episode `dies_at` ends without a word, once."""

    def __init__(self, folder, dies_at=None, delay_s=0.0):
        self.folder, self.dies_at, self.delay_s = str(folder), dies_at, delay_s

    def __call__(self):
        folder = Path(self.folder)
        (folder / f"{os.getpid()}.pid").write_text(repr(signal.getsignal(signal.SIGINT)))
        started = len(list(folder.glob("*.start")))
        (folder / f"{started:04d}-{os.getpid()}.start").touch()
        if self.dies_at is not None and started >= self.dies_at and not (folder / "died").exists():
            (folder / "died").touch()
            os._exit(3)
        time.sleep(self.delay_s)
        return reference.ReferenceAgent("careful")


class LoadsSlowly(Scripted):
    """One worker takes `seconds` to load what it needs (less if an episode has started meanwhile), and then `dies`."""

    def __init__(self, folder, seconds, dies=False):
        super().__init__(folder)
        self.seconds, self.dies = seconds, dies

    def __setstate__(self, state):
        self.__dict__.update(state)
        try:
            (Path(self.folder) / "slow").touch(exist_ok=False)
        except FileExistsError:
            return
        deadline = time.time() + self.seconds
        while time.time() < deadline and not list(Path(self.folder).glob("*.start")):
            time.sleep(0.02)
        if self.dies:
            os._exit(3)


class LastOneDiesLoading(Scripted):
    """Of two workers, the one that was started last ends while it loads, when the other has loaded."""

    def __setstate__(self, state):
        self.__dict__.update(state)
        me, loads = mp.current_process().name.rsplit("-", 1)[1], Path(self.folder)
        (loads / f"{me}.loads").touch()
        while len(started := [int(p.stem) for p in loads.glob("*.loads")]) < 2:
            time.sleep(0.02)
        if int(me) == max(started):
            os._exit(3)


def local(folder, **kw):
    return R.ModelAgent("scripted", "http://127.0.0.1:9/v1", make_model_fn=Scripted(folder, **kw))


class LoopbackAgent(H.HostedAgent):
    """A hosted agent whose https hop is replaced inside each worker too, where a patch made by the test is not seen."""

    def open_run(self, run_dir):
        m._opener_for = lambda url: _TlsTerminatedLoopback()
        self._sleep = lambda seconds: None                   # between two attempts of a request
        super().open_run(run_dir)


class ConcurrentProvider(FakeProvider):
    """Answers each request from its own history, so episodes can be interleaved, and charges for long answers."""

    def answer(self, body):
        history, self.agent = self.history(body), reference.ReferenceAgent(self.policy)
        for n in range(2, len(history), 2):
            self.agent(history[:n], [], {})
        out = super().answer(body)
        out["usage"]["completion_tokens"] = 900
        return out


def alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marks = self.root / "marks"
        self.marks.mkdir()

    def episodes(self, bundle):
        records, integrity = R.read_persisted(bundle / "episodes.jsonl")
        self.assertEqual(sum(integrity.values()), 0)
        return records

    def verified(self, bundle):
        record = V.verify(bundle)
        self.assertEqual(record["verdict"], "verified", record["problems"][:3])


class SameBundle(Case):
    def test_a_parallel_reference_bundle_is_the_serial_one_byte_for_byte(self):
        files = []
        for workers in (None, 1, 4):
            out = R.run(SPEC, "careful", self.root / str(workers), wall_clock=noon, workers=workers)
            self.assertEqual((out.stop_reason, out.episodes_recorded), ("completed", out.episodes_planned))
            run_id = out.run_dir.name.encode()
            files.append({p.name: p.read_bytes().replace(run_id, b"RUN").replace(run_id[:16], b"CREATED")
                          for p in out.run_dir.iterdir()})
            self.verified(out.run_dir)
        for other in files[1:]:
            self.assertEqual(sorted(other), sorted(files[0]))
            self.assertEqual(other["episodes.jsonl"], files[0]["episodes.jsonl"])
            for name in ("manifest.json", "summary.json"):
                a, b = json.loads(files[0][name]), json.loads(other[name])
                a.pop("manifest_sha256", None), b.pop("manifest_sha256", None)
                self.assertEqual(a, b)

    def test_a_model_run_says_how_many_workers_it_had_and_that_is_not_who_it_is(self):
        runs = [R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], workers=w).run_dir
                for w in (None, 2)]
        manifests = [json.loads((b / "manifest.json").read_text(encoding="utf-8")) for b in runs]
        self.assertEqual([x.get("workers") for x in manifests], [None, 2])
        self.assertEqual(*[AN.cohort_key(x) for x in manifests])
        self.verified(runs[1])

    def test_what_cannot_run_in_a_worker_is_refused_before_anything_is_written(self):
        for kw, why in (({"workers": 0}, "workers"), ({"workers": True}, "workers"), ({"workers": 61}, "workers"),
                        ({"workers": 2, "wall_clock": lambda: 0.0}, "worker process")):
            with self.subTest(**{k: str(v) for k, v in kw.items()}), self.assertRaisesRegex(R.RunRefused, why):
                R.run(SPEC, "careful", self.root / "refused", **kw)
        self.assertFalse((self.root / "refused").exists())


class Stops(Case):
    def whole(self, bundle):
        """The finished bundle holds the episodes of an uninterrupted run."""
        self.verified(bundle)
        self.assertEqual(sorted(p.name for p in bundle.iterdir()), ["episodes.jsonl", "manifest.json", "summary.json"])
        plain = R.run(SPEC, "careful", self.root / "plain").run_dir
        self.assertEqual([x["trace"]["final"] if "final" in x["trace"] else x["outcome"] for x in self.episodes(bundle)],
                         [x["trace"]["final"] if "final" in x["trace"] else x["outcome"] for x in self.episodes(plain)])

    def test_ctrl_c_keeps_the_episodes_in_flight_and_the_run_resumes(self):
        done = []

        def press(n, total, episode):
            done.append(episode["finbench"]["index"])
            if n == 5:
                signal.raise_signal(signal.SIGINT)
        out = R.run(SPEC, "careful", self.root / "runs", workers=3, progress=press)
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:interrupted", False))
        self.assertLess(len(done), out.episodes_planned)
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
        kept = len(self.episodes(out.run_dir)) + len(list(out.run_dir.glob("pending/*.json")))
        self.assertEqual(kept, len(done))
        again = []
        finished = R.resume(out.run_dir, workers=3, progress=lambda n, total, e: again.append(e["finbench"]["index"]))
        self.assertEqual((finished.stop_reason, finished.summary_written), ("completed", True))
        self.assertEqual(sorted(done + again), list(range(out.episodes_planned)))         # nothing ran twice
        self.whole(out.run_dir)

    def test_a_stopped_run_of_some_templates_goes_on_with_these(self):
        chosen = ["FR-BATCH-2@1", "FR-PAY-1002@1"]
        stop = lambda n, total, episode: signal.raise_signal(signal.SIGINT) if n == 2 else None        # noqa: E731
        out = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], templates=chosen, workers=1,
                    progress=stop)
        self.assertEqual(out.stop_reason, "stopped:interrupted")
        finished = R.resume(out.run_dir, local(self.marks), workers=1)
        self.assertEqual((finished.stop_reason, finished.episodes_recorded), ("completed", out.episodes_planned))
        self.assertEqual({x["finbench"]["template_id"] for x in self.episodes(out.run_dir)}, set(chosen))
        self.verified(out.run_dir)

    def test_a_worker_that_dies_leaves_the_run_resumable(self):
        agent = local(self.marks, dies_at=6)
        out = R.run(SPEC, "careful", self.root / "runs", agent=agent, seeds=[1], workers=3)
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:worker_died", False))
        self.assertGreater(out.episodes_recorded + len(list(out.run_dir.glob("pending/*.json"))), 0)
        finished = R.resume(out.run_dir, agent)                  # without --workers: what waits in pending/ is still used
        self.assertEqual(finished.stop_reason, "completed")
        self.verified(out.run_dir)
        self.assertFalse((out.run_dir / "pending").exists())

    def test_a_finished_run_that_could_not_be_counted_is_not_lost(self):
        """Ctrl-C, or a file that is in use, after the last episode: the bundle was finalised as failed, for good."""
        def once(problem, real):
            left = [problem]
            return lambda *a, **kw: (left.pop()() if left else None, real(*a, **kw))[1]

        def busy():
            raise PermissionError("in use")
        for i, (name, problem, stop) in enumerate((
                ("for_aggregate", lambda: signal.raise_signal(signal.SIGINT), "interrupted:accounting:aggregate"),
                ("read_persisted", busy, "error:read_back:PermissionError"))):
            with self.subTest(name):
                with mock.patch.object(R, name, once(problem, getattr(R, name))):
                    out = R.run(SPEC, "careful", self.root / str(i), workers=2)
                self.assertEqual((out.stop_reason, out.summary_written), (stop, False))
                with mock.patch.object(R, name, once(problem, getattr(R, name))) if name == "for_aggregate" else \
                        contextlib.nullcontext():
                    again = R.resume(out.run_dir)            # the same once more, in `resume`, which is not told of the workers
                if name == "for_aggregate":
                    self.assertEqual((again.stop_reason, again.summary_written), (stop, False))
                self.assertEqual(R.resume(out.run_dir).stop_reason if not again.summary_written else again.stop_reason,
                                 "completed")
                self.whole(out.run_dir)

    def stopped_after(self, n):
        def press(done, *a):
            if done == n:
                signal.raise_signal(signal.SIGINT)
        return press

    def test_a_run_with_workers_stays_one_when_it_is_resumed_without_them(self):
        agent = local(self.marks)
        for name, given in (("model", {"agent": agent, "seeds": [1]}), ("reference", {})):         # its manifest names no workers
            with self.subTest(name):
                out = R.run(SPEC, "careful", self.root / name, workers=1, progress=self.stopped_after(3), **given)
                self.assertFalse(list(out.run_dir.glob("pending/*")))
                for n in (6, 9):
                    again = R.resume(out.run_dir, given.get("agent"), progress=self.stopped_after(n))
                    self.assertEqual((again.stop_reason, again.summary_written), ("stopped:interrupted", False))
                self.assertEqual(R.resume(out.run_dir, given.get("agent")).stop_reason, "completed")
                self.assertFalse((out.run_dir / "pending").exists())
                self.verified(out.run_dir) if given else self.whole(out.run_dir)

    def test_a_run_is_not_finished_with_another_version_of_the_adapter(self):
        """What the adapter sends to a model differs between its versions, and the bundle names only one."""
        agent = local(self.marks)
        out = R.run(SPEC, "careful", self.root / "runs", agent=agent, seeds=[1], workers=1, progress=self.stopped_after(3))
        with self.assertRaisesRegex(R.RunRefused, m.ADAPTER_VERSION + ".*bankops-adapter/9.9"), \
                mock.patch.object(m, "ADAPTER_VERSION", "bankops-adapter/9.9"):
            R.resume(out.run_dir, agent)
        self.assertEqual(R.resume(out.run_dir, agent).stop_reason, "completed")

    def test_ctrl_c_while_a_stopped_run_is_counted_still_names_its_bundle(self):
        with mock.patch.object(R, "read_persisted", side_effect=KeyboardInterrupt):
            out = R._unfinalised(self.root, "stopped:interrupted", [{}], self.root / "episodes.jsonl")
        self.assertEqual((out.run_dir, out.stop_reason, out.episodes_recorded), (self.root, "stopped:interrupted", None))

    def slowly(self, seconds, **kw):
        return R.ModelAgent("scripted", "http://127.0.0.1:9/v1", make_model_fn=LoadsSlowly(self.marks, seconds, **kw))

    def test_no_episode_starts_before_every_worker_can(self):
        """One Ctrl-C ends a worker that is still loading, and its end ends the others with their episodes."""
        out = R.run(SPEC, "careful", self.root / "runs", agent=self.slowly(4, dies=True), seeds=[1], workers=2)
        self.assertEqual((out.stop_reason, out.episodes_recorded, out.summary_written),
                         ("stopped:worker_died", 0, False))
        self.assertEqual(list(self.marks.glob("*.start")), [])
        self.assertEqual(R.resume(out.run_dir, local(self.marks), workers=2).stop_reason, "completed")
        self.verified(out.run_dir)

    def test_the_last_worker_dies_while_it_loads(self):
        """The pool's own thread does not watch a worker that was started after it last looked: the run hung."""
        agent = R.ModelAgent("scripted", "http://127.0.0.1:9/v1", make_model_fn=LastOneDiesLoading(self.marks))
        too_long = threading.Timer(60, signal.raise_signal, [signal.SIGINT])         # ends a run that hangs
        too_long.start()
        self.addCleanup(too_long.cancel)
        out = R.run(SPEC, "careful", self.root / "runs", agent=agent, seeds=[1], workers=2)
        self.assertEqual((out.stop_reason, out.episodes_recorded), ("stopped:worker_died", 0))

    def test_ctrl_c_while_the_workers_start_ends_the_run_at_once(self):
        real, pressed = PAR.wait, []

        def press(*a, **kw):
            if not pressed:
                pressed.append(signal.raise_signal(signal.SIGINT))
            return real(*a, **kw)
        started = time.time()
        with mock.patch.object(PAR, "wait", press):
            out = R.run(SPEC, "careful", self.root / "runs", agent=self.slowly(60), seeds=[1], workers=3)
        self.assertEqual((out.stop_reason, out.episodes_recorded), ("stopped:interrupted", 0))
        self.assertLess(time.time() - started, 40)
        self.assertEqual(list(self.marks.glob("*.start")), [])

    def play(self, answers, at_the_end=lambda leash: None, **kw):
        """The parent's part alone: the pool answers cell n with answers[n], a (line, reason), an exception or a Future; one
        that is not there never comes. -> (the stop reason, the files that wait, the number of episodes written)."""
        class Pool:
            def __init__(self, *a, initargs, **k):
                self.leash = initargs[3]

            def submit(self, fn, index=None):
                answer = answers.get(index) if index is not None else (b"", "")          # None: a worker has started
                if answer == "refused":
                    raise BrokenProcessPool("gone")
                if isinstance(answer, Future):
                    return answer
                future = Future()
                if isinstance(answer, Exception):
                    future.set_exception(answer)
                elif answer is not None:
                    future.set_result(answer)
                return future

            def shutdown(self, **k):
                at_the_end(self.leash)
        run_dir = self.root / "run"
        run_dir.mkdir()
        with mock.patch.object(PAR, "ProcessPoolExecutor", Pool):
            stop = PAR.play(run_dir, [{}] * 9, 0, [], job=b"", workers=4, agent=object(), source=None,
                            **{"progress": None, **kw})
        return stop, sorted(x.name for x in run_dir.glob("pending/*")), len(self.episodes(run_dir))

    def good(self):
        return R.episode_line(R.run_cell(SPEC, "careful", R.planned_cells(SPEC, "careful")[0])), ""

    def test_what_other_workers_finished_before_one_died_is_kept(self):
        """Every future that holds a result counts, also those that are seen together with, or after, the broken one."""
        good = self.good()
        self.assertEqual(self.play({0: BrokenProcessPool("gone"), 1: good, 2: good, 3: "refused"}),
                         ("stopped:worker_died", ["00001.json", "00002.json"], 0))

    def test_ctrl_c_counts_also_after_a_provider_stopped_the_run(self):
        """A study goes on with its next run after a provider stop, and must not after Ctrl-C."""
        first = Future()

        def press(*a):
            signal.raise_signal(signal.SIGINT)
            first.done() or first.set_result((b"", "stopped:provider_errors"))
        good = self.good()
        self.assertEqual(self.play({0: first, 1: (b"", "stopped:provider_errors"), 2: good, 3: good}, progress=press),
                         ("stopped:interrupted", ["00002.json", "00003.json"], 0))

    def test_a_second_ctrl_c_does_not_wait_for_the_episodes_in_flight(self):
        def twice(*a):
            signal.raise_signal(signal.SIGINT)
            signal.raise_signal(signal.SIGINT)
        self.assertEqual(self.play({0: self.good()}, progress=twice), ("stopped:interrupted", [], 1))

    def test_a_second_ctrl_c_keeps_what_was_finished_but_not_yet_seen(self):
        late, good = Future(), self.good()

        def twice(*a):
            signal.raise_signal(signal.SIGINT)
            signal.raise_signal(signal.SIGINT)
            late.set_result(good)
        self.assertEqual(self.play({0: good, 1: late}, progress=twice), ("stopped:interrupted", ["00001.json"], 1))

    def test_ctrl_c_works_again_when_the_pool_cannot_be_closed(self):
        before = signal.getsignal(signal.SIGINT)
        with mock.patch.object(PAR.threading, "Thread", side_effect=RuntimeError("can't start new thread")):
            with self.assertRaises(RuntimeError):
                self.play({i: self.good() for i in range(9)})
        self.assertIs(signal.getsignal(signal.SIGINT), before)

    def test_ctrl_c_while_the_workers_end_is_not_lost(self):
        """All episodes are there, and a study must still not go on with its next run."""
        good = self.good()
        self.assertEqual(self.play({i: good for i in range(9)}, lambda leash: signal.raise_signal(signal.SIGINT)),
                         ("stopped:interrupted", [], 9))

    def test_a_second_ctrl_c_ends_workers_that_do_not_end(self):
        good, let_go = self.good(), []

        def hang(leash):
            signal.raise_signal(signal.SIGINT)
            time.sleep(1)                                       # two at the same moment are one
            signal.raise_signal(signal.SIGINT)
            try:
                let_go.append(leash.poll(5))
            except OSError:                                     # Windows: the other end is closed
                let_go.append(True)
        self.assertEqual(self.play({i: good for i in range(9)}, hang), ("stopped:interrupted", [], 9))
        self.assertEqual(let_go, [True])

    def test_one_episode_that_cannot_be_written_does_not_lose_the_others(self):
        good, publish, tries = self.good(), V.publish, []

        def busy(path, data):
            tries.append(path.name)
            if path.name == "00001.json" or tries.count("00002.json") in range(1, PAR.WRITE_TRIES + 1):
                raise PermissionError("in use")
            publish(path, data)
        with mock.patch.object(V, "publish", busy), mock.patch.object(PAR.time, "sleep", lambda s: None):
            self.assertEqual(self.play({0: BrokenProcessPool("gone"), 1: good, 2: good, 3: good}),
                             ("error:PermissionError", ["00002.json", "00003.json"], 0))

    def test_ctrl_c_while_the_last_episodes_are_written_loses_none(self):
        """An episode whose first write failed is only in memory until then, and may have been paid for."""
        good, publish, tries = self.good(), V.publish, []

        def busy(path, data):
            tries.append(path.name)
            if len(tries) <= PAR.WRITE_TRIES:
                raise PermissionError("in use")
            signal.raise_signal(signal.SIGINT)
            publish(path, data)
        before = signal.getsignal(signal.SIGINT)
        with mock.patch.object(V, "publish", busy), mock.patch.object(PAR.time, "sleep", lambda s: None):
            self.assertEqual(self.play({0: BrokenProcessPool("gone"), 1: good, 2: "refused"}),
                             ("stopped:interrupted", ["00001.json"], 0))
        self.assertIs(signal.getsignal(signal.SIGINT), before)

    def blocked(self, times):
        """`publish` fails so often (a virus scanner holds the file), and cell 0 is the last one to finish."""
        first, good, publish, left = Future(), self.good(), V.publish, [times]

        def busy(path, data):
            if left[0]:
                left[0] -= 1
                raise PermissionError("in use")
            first.done() or first.set_result(good)
            publish(path, data)
        with mock.patch.object(V, "publish", busy), mock.patch.object(PAR.time, "sleep", lambda s: None):
            return self.play({0: first, **{i: good for i in range(1, 9)}})

    def test_a_file_that_is_in_use_for_a_moment_does_not_stop_the_run(self):
        self.assertEqual(self.blocked(1), ("completed", [], 9))

    def once(self, real):
        """`real`, but the file is in use the first time."""
        left = [1]

        def busy(*a, **kw):
            if left:
                left.pop()
                raise PermissionError("in use")
            return real(*a, **kw)
        return busy

    def test_the_episodes_file_can_be_in_use_for_a_moment_too(self):
        with mock.patch.object(PAR, "open", self.once(open), create=True):
            self.assertEqual(self.blocked(0), ("completed", [], 9))

    def test_a_waiting_file_that_cannot_be_removed_does_not_stop_the_run(self):
        with mock.patch.object(Path, "unlink", self.once(Path.unlink)):
            self.assertEqual(self.blocked(0), ("completed", [], 9))

    def test_an_episode_that_cannot_be_written_stops_the_run_and_is_not_lost(self):
        """Neither are those that the other workers still finish."""
        self.assertEqual(self.blocked(PAR.WRITE_TRIES), ("error:PermissionError", [], 4))

    def test_a_worker_with_other_code_plays_nothing(self):
        play = PAR.play
        with mock.patch.object(PAR, "play", lambda *a, **kw: play(*a, **{**kw, "source": {"src": "other"}})):
            out = R.run(SPEC, "careful", self.root / "runs", workers=2)
        self.assertEqual((out.stop_reason, out.episodes_recorded, out.summary_written),
                         ("error:worker_code_or_spec_changed", 0, False))

    def test_a_finished_run_leaves_no_folder_of_waiting_episodes(self):
        """What a second Ctrl-C, or a kill during a write, leaves of a scripted run."""
        out = R.run(SPEC, "careful", self.root / "runs", workers=2, progress=lambda n, *a: n == 8 and signal.raise_signal(
            signal.SIGINT))
        lines = (out.run_dir / "episodes.jsonl").read_bytes().splitlines(keepends=True)
        (out.run_dir / "episodes.jsonl").write_bytes(b"".join(lines[:3]))
        (out.run_dir / "pending").mkdir(exist_ok=True)
        for i in (4, 5):
            (out.run_dir / "pending" / f"{i:05d}.json").write_bytes(lines[i])
        (out.run_dir / "pending" / ".00006.json.x.tmp").write_bytes(b"cut")
        played = []
        done = R.resume(out.run_dir, workers=2, progress=lambda n, total, e: played.append(e["finbench"]["index"]))
        self.assertEqual(done.stop_reason, "completed")
        self.assertEqual(sorted(played), [3, *range(6, out.episodes_planned)])
        self.whole(out.run_dir)

    def test_killing_the_run_ends_its_workers_and_it_resumes(self):
        code = ("import sys; from pathlib import Path; import test_finbench_parallel as T; from minilab.finbench import run as R\n"
                "if __name__ == '__main__':\n"
                "    R.run(T.SPEC, 'careful', Path(sys.argv[1]), agent=T.local(sys.argv[2], delay_s=0.2), seeds=[1], workers=3)\n")
        script = self.root / "go.py"
        script.write_text(code, encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE.parent / "src"), str(HERE)])}
        parent = subprocess.Popen([sys.executable, str(script), str(self.root / "runs"), str(self.marks)], env=env)
        try:
            deadline = time.time() + 60
            while time.time() < deadline and not (len(list(self.marks.glob("*.pid"))) == 3 and any(
                    f.stat().st_size for f in self.root.glob("runs/*/episodes.jsonl"))):
                time.sleep(0.05)
        finally:
            parent.kill()
            parent.wait(10)
        pids = [int(p.stem) for p in self.marks.glob("*.pid")]
        self.assertEqual(len(pids), 3)
        for mark in self.marks.glob("*.pid"):                   # Ctrl-C is the parent's to handle
            self.assertIn("SIG_IGN", mark.read_text())
        deadline = time.time() + 20
        while time.time() < deadline and any(map(alive, pids)):
            time.sleep(0.2)
        self.assertEqual([p for p in pids if alive(p)], [])
        bundle, = (p.parent for p in self.root.glob("runs/*/manifest.json"))
        self.assertFalse((bundle / "summary.json").exists())
        with open(bundle / "episodes.jsonl", "ab") as fh:
            fh.write(b'{"cut": "in the middle of a wr')              # what a kill during a write leaves
        self.assertEqual(R.resume(bundle, local(self.marks), workers=2).stop_reason, "completed")
        self.verified(bundle)

    def test_a_waiting_episode_that_is_not_the_plans_is_refused(self):
        out = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks, dies_at=6), seeds=[1], workers=3)
        pending = out.run_dir / "pending"
        pending.mkdir(exist_ok=True)
        (pending / "00020.json").write_text(json.dumps(self.episodes(out.run_dir)[0]), encoding="utf-8")
        before = (out.run_dir / "manifest.json").read_bytes()
        with self.assertRaisesRegex(R.RunRefused, "00020.json"):
            R.resume(out.run_dir, local(self.marks), workers=2)
        self.assertEqual((out.run_dir / "manifest.json").read_bytes(), before)


class Paid(Case):
    def setUp(self):
        super().setUp()
        self.srv = ConcurrentProvider("openai")
        self.addCleanup(self.srv.close)
        os.environ[KEY_ENV] = SENTINEL
        self.addCleanup(os.environ.pop, KEY_ENV, None)
        self.addCleanup(setattr, m, "_opener_for", m._opener_for)          # LoopbackAgent.open_run replaces it here too
        self.profile = H.parse_profile(profile_dict("openai", self.srv.tls_url))
        self.worst = H.estimate_run(SPEC, "careful", [1], self.profile)["admission_usd"]

    def agent(self, budget, **kw):
        return LoopbackAgent(self.profile, budget_usd=budget, approve_paid=True, admission_usd=self.worst, **kw)

    def spent(self, bundle):
        return H.SpendLedger(bundle / "spend.jsonl", 1e9, "run").committed_usd()

    def test_one_cap_holds_for_all_workers_and_no_episode_is_started_that_cannot_be_paid(self):
        budget = max(self.worst.values()) * 2.5                              # two worst cases fit, a third does not
        out = R.run(SPEC, "careful", self.root / "runs", agent=self.agent(budget), seeds=[1], workers=4)
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:budget:run", False))
        self.assertLessEqual(self.spent(out.run_dir), budget)
        finished = {x["finbench"]["index"] for x in self.episodes(out.run_dir)} | {
            int(p.stem) for p in out.run_dir.glob("pending/*.json")}
        started = {int(p.name[:5]) for p in out.run_dir.glob("transcripts/*.gz")}
        self.assertEqual(started, finished)                                  # nothing half paid for
        self.assertGreater(len(finished), 2)                                 # settled money was used again
        sent = len(self.srv.requests)
        done = R.resume(out.run_dir, self.agent(100.0), workers=4)
        self.assertEqual((done.stop_reason, done.summary_written), ("completed", True))
        self.verified(out.run_dir)
        turns = sum(x["execution"]["model_turns"] for x in self.episodes(out.run_dir))
        self.assertEqual(len(self.srv.requests), turns)                      # no episode was paid for twice
        self.assertGreater(turns, sent)
        manifest = json.loads((out.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["workers"], manifest["resumed"][0]["workers"]), (4, 4))
        self.assertNotIn(SENTINEL, json.dumps(manifest))

    def test_a_cell_starts_only_if_the_budget_covers_the_cells_in_flight_too(self):
        agent = self.agent(max(self.worst.values()) * 2.5)
        agent.admission_usd = dict.fromkeys(self.worst, max(self.worst.values()))
        (self.root / "run").mkdir()
        agent.open_run(self.root / "run")
        agent.begin_cell(0, beside=[])
        agent.begin_cell(1, beside=[0])
        with self.assertRaises(H.BudgetExhausted):
            agent.begin_cell(2, beside=[0, 1])

    def test_an_outage_leaves_no_excluded_attempt_if_requests_are_tried_often_enough(self):
        """What a confirmatory study rests on: with max_retries 4 the fifth failure in a row, which ends the run, comes before
        the attempt is given up. With fewer, attempts are recorded as excluded and never played again."""
        for retries, excluded in ((4, False), (0, True)):
            self.profile = H.parse_profile(profile_dict("openai", self.srv.tls_url, max_retries=retries))
            self.worst = H.estimate_run(SPEC, "careful", [1], self.profile)["admission_usd"]
            asked = len(self.srv.requests)

            def down(n, *a):
                if n == 6:
                    self.srv.steps = [("status", 503)] * 1000
            out = R.run(SPEC, "careful", self.root / "runs", agent=self.agent(1000.0), seeds=[1], workers=3, progress=down)
            self.srv.steps = []
            with self.subTest(retries=retries):
                self.assertEqual(out.stop_reason, "stopped:provider_errors")
                self.assertGreater(len(self.srv.requests), asked)
                self.assertEqual(R.resume(out.run_dir, self.agent(1000.0), workers=3).stop_reason, "completed")
                self.assertEqual(any(x["execution"]["termination"] == "model_error" for x in self.episodes(out.run_dir)),
                                 excluded)

    def test_a_refused_key_or_account_stops_the_run_before_an_attempt_is_lost(self):
        for status, workers in ((402, 3), (401, 1), (402, None)):
            asked = len(self.srv.requests)
            self.srv.steps = [("status", status)] * 1000
            out = R.run(SPEC, "careful", self.root / "runs", agent=self.agent(1000.0), seeds=[1], workers=workers)
            self.srv.steps = []
            with self.subTest(status=status, workers=workers):
                self.assertEqual((out.stop_reason, out.summary_written), ("stopped:provider_errors", False))
                self.assertLessEqual(len(self.srv.requests) - asked, workers or 1)
                self.assertEqual(R.resume(out.run_dir, self.agent(1000.0), workers=workers).stop_reason, "completed")
                self.assertEqual({x["execution"]["attribution"] for x in self.episodes(out.run_dir)}, {"agent"})

    def test_two_runs_share_one_ledger(self):
        shared, budget = self.root / "study.jsonl", max(self.worst.values()) * 2.5
        for _ in range(2):
            out = R.run(SPEC, "careful", self.root / "runs", seeds=[1], workers=3, agent=self.agent(
                100.0, pilot_ledger=shared, pilot_budget_usd=budget))
            self.assertEqual(out.stop_reason, "stopped:budget:pilot")
        self.assertLessEqual(H.SpendLedger(shared, 1e9, "pilot").committed_usd(), budget)

    def test_a_provider_that_keeps_failing_stops_every_worker(self):
        self.srv.steps = [("status", 503)] * 1000
        out = R.run(SPEC, "careful", self.root / "runs", agent=self.agent(1000.0), seeds=[1], workers=3)
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:provider_errors", False))
        self.assertLessEqual(len(self.srv.requests), 3 * H.MAX_CONSECUTIVE_PROVIDER_ERRORS)


class Large(Case):
    """A confirmatory run with 8 repeats is about 800 MB: it must be possible to verify it on an ordinary PC."""

    def test_episodes_are_not_held_in_memory_together(self):
        cell = R.planned_cells(SPEC, "careful")[0]
        line = R.episode_line(R.run_cell(SPEC, "careful", cell))
        data = line * 400
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        records, integrity = R.parse_persisted(data + b'[1]\n{"torn')
        small = R.for_aggregate(records)
        self.assertEqual(sum(1 for x in records if x["trace"]), 400)
        self.assertLess(tracemalloc.get_traced_memory()[1], 2.5 * len(data))
        self.assertEqual((len(records), integrity), (400, {"torn_final_line": 1, "unparseable_lines": 1}))
        self.assertEqual(records[-1], json.loads(line))
        self.assertEqual(g.aggregate(small), g.aggregate(list(records)))

    def test_a_file_larger_than_the_memory_is_mapped_and_reads_the_same(self):
        """A model that lists many invoices writes several times as much as a scripted policy: 8 repeats can be 4 GB."""
        out = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], workers=2,
                    progress=lambda n, *a: n == 8 and signal.raise_signal(signal.SIGINT))
        with open(out.run_dir / "episodes.jsonl", "ab") as fh:
            fh.write(b'{"cut": ')
        with mock.patch.object(R, "MAPPED_FROM", 0):
            self.assertIsInstance(V.read_bundle_file(out.run_dir / "episodes.jsonl"), mmap.mmap)
            self.assertIsInstance(V.read_bundle_file(out.run_dir / "manifest.json"), bytes)
            self.assertEqual(R.resume(out.run_dir, local(self.marks), workers=2).stop_reason, "completed")
            mapped = V.verify(out.run_dir), P.build_record(out.run_dir, metrics_version="finrel-metrics/0.4")[0]
        self.assertEqual(mapped, (V.verify(out.run_dir), P.build_record(out.run_dir, metrics_version="finrel-metrics/0.4")[0]))
        self.assertEqual(mapped[0]["verdict"], "verified")

    def test_the_digest_of_the_episodes_is_the_one_of_the_whole_list(self):
        for items in ([], [{"b": 1, "a": "\u00e9"}], [{"a": 1}, {"a": [2.5, None]}]):
            self.assertEqual(P._list_sha256(iter(items)), S.canonical_sha256(items))

    def test_a_file_over_the_limit_is_refused_before_it_is_read(self):
        path = self.root / "episodes.jsonl"
        path.write_bytes(b"x" * 100)

        class Unread(io.FileIO):
            def read(self, *a):
                raise AssertionError("it was read")
        with mock.patch.object(V, "MAX_FILE_BYTES", 99), mock.patch.object(V.os, "fdopen", Unread):
            with self.assertRaisesRegex(ValueError, "larger than 99 bytes"):
                V.read_bundle_file(path)

    def test_ctrl_c_works_again_when_the_workers_could_not_be_made(self):
        before = signal.getsignal(signal.SIGINT)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        with mock.patch.object(PAR, "ProcessPoolExecutor", side_effect=OSError("too many open files")):
            self.assertEqual(R.run(SPEC, "careful", self.root / "runs", workers=2).stop_reason, "error:OSError")
        self.assertIs(signal.getsignal(signal.SIGINT), before)

    def test_a_run_that_could_not_be_verified_is_refused_at_the_start(self):
        big = S.load_spec("finrel-0.3-dev")
        with self.assertRaisesRegex(R.RunRefused, "too many for one bundle"):
            R.run(big, "careful", self.root / "runs", agent=local(self.marks), repeats=30)
        self.assertFalse((self.root / "runs").exists())


class CommandLine(Case):
    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CLI.main([*map(str, args)])
        return code, out.getvalue() + err.getvalue()

    def test_workers_and_repeats_reach_the_run(self):
        with mock.patch.object(CLI, "run", side_effect=R.RunRefused("stop here")) as play:
            self.cli("run", "--spec", "finrel-0.2-dev", "--agent", "reference:careful", "--workers", 3)
            self.assertEqual((play.call_args.kwargs["workers"], play.call_args.kwargs["repeats"]), (3, None))
        for flags, word in ((("--agent", "reference:careful", "--repeats", 8), "--repeats"),
                            (("--spec", "finrel-0.6-team", "--team", "maker=reference:careful,checker=reference:careful",
                              "--repeats", 8), "whole grid once"),
                            (("--agent", "reference:careful", "--workers", 0), "workers")):
            with self.subTest(flags):
                code, text = self.cli("run", *flags, "--out", self.root / "runs")
                self.assertEqual(code, 2, text)
                self.assertIn(word, text)
        self.assertFalse((self.root / "runs").exists())

    def test_every_stop_of_a_run_with_workers_says_how_to_go_on(self):
        for stop in ("stopped:interrupted", "stopped:worker_died", "error:PermissionError"):
            with self.subTest(stop), contextlib.redirect_stdout(io.StringIO()) as out, mock.patch.object(
                    CLI, "run", return_value=R.RunOutcome(Path("a-run"), stop, 9, None, summary_written=False)):
                self.assertEqual(CLI.main(["run", "--spec", "finrel-0.2-dev", "--agent", "reference:careful", "--workers", "3",
                                           "--out", str(self.root)]), 1)
                self.assertIn("resume a-run --workers 3", out.getvalue())

    def test_a_dry_run_counts_repeats(self):
        profiles = self.root / "profiles.json"
        profiles.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": [
            profile_dict("openai", "https://127.0.0.1:9/v1")]}), encoding="utf-8")
        base = ("run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--profiles", profiles, "--seeds", 1, "--dry-run")
        one, eight = self.cli(*base), self.cli(*base, "--repeats", 8)
        self.assertEqual((one[0], eight[0]), (0, 0))
        self.assertIn(": 32 cells", one[1])
        self.assertIn(": 256 cells", eight[1])
        self.assertEqual(self.cli(*base, "--repeats", 10 ** 9)[0], 2)


def reserve_until_full(path):
    ledger = H.SpendLedger(path, 2.0, "run")
    with contextlib.suppress(H.BudgetExhausted):
        for n in itertools.count():
            ledger.reserve(0.01, f"{os.getpid()}-{n}", {})


class Ledger(Case):
    def test_processes_that_reserve_at_the_same_time_never_pass_the_budget(self):
        """Without the ledger's lock two of them count the same money as free."""
        context = mp.get_context("spawn")
        crowd = [context.Process(target=reserve_until_full, args=(self.root / "l.jsonl",)) for _ in range(5)]
        for one in crowd:
            one.start()
        for one in crowd:
            one.join(60)
        self.assertEqual([one.exitcode for one in crowd], [0] * 5)
        self.assertAlmostEqual(H.SpendLedger(self.root / "l.jsonl", 1e9, "run").committed_usd(), 2.0, 6)

    def test_a_ledger_reads_only_what_is_new_and_still_sees_every_writer(self):
        a, b = (H.SpendLedger(self.root / "l.jsonl", 10, "run") for _ in range(2))
        a.reserve(1.0, "x", {})
        self.assertEqual(b.committed_usd(), 1.0)
        b.settle("x", 0.25, {})
        with open(a.path, "ab") as fh:
            fh.write(b'{"op": "reserve", "id": "torn", "usd": 5')           # a write cut short
        self.assertEqual(a.committed_usd(), 0.25)
        b.reserve(2.0, "y", {})
        self.assertEqual((a.committed_usd(), b.committed_usd()), (2.25, 2.25))
        self.assertEqual(H.SpendLedger(a.path, 10, "run").committed_usd(), 2.25)
        a.path.write_bytes(b"")                                             # another file under the same name
        self.assertEqual(a.committed_usd(), 0)


class Repeats(Case):
    def test_a_model_run_repeats_every_cell_and_verifies(self):
        out = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], repeats=3, workers=4)
        self.assertEqual(out.episodes_planned, 3 * len(R.planned_cells(SPEC, "careful", [1])))
        manifest = json.loads((out.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["agent"]["repeats"], 3)
        self.assertEqual([p["repeat"] for p in manifest["plan"][:6]], [0, 1, 2, 0, 1, 2])
        self.verified(out.run_dir)
        record, refused, _ = P.build_record(out.run_dir, metrics_version="finrel-metrics/0.2")
        self.assertEqual((refused, record["agent"]["repeats"]), ([], 3))
        self.assertEqual({b["k"]: b["cells"] > 0 for b in record["headline"]["pass_hat_k"]}, {1: True, 4: False, 8: False})
        once = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], repeats=1)
        plain = json.loads((once.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("repeats", plain["agent"])                          # the suite's own number: nothing to say
        self.assertEqual(AN.cohort_key(plain), AN.cohort_key(manifest))
        for damage in (True, 0, 10 ** 9, "3", 2):
            manifest["agent"]["repeats"] = damage
            (out.run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.subTest(damage=damage):
                self.assertEqual(V.verify(out.run_dir)["verdict"], "failed")

    def test_a_run_with_repeats_is_re_executed_from_its_own_plan(self):
        out = R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), seeds=[1], repeats=2)
        with mock.patch.object(SUB, "_model_agent", return_value=local(self.marks)):
            target = SUB.submit(out.run_dir, "repeats", "x", reexecute_n=2, out=self.root / "results")
        entry = json.loads((target / "entry.json").read_text(encoding="utf-8"))
        self.assertEqual(entry["reexecuted"], {"cells": 2, "matched": 2})

    def test_repeats_are_for_models(self):
        with self.assertRaisesRegex(R.RunRefused, "repeats"):
            R.run(SPEC, "careful", self.root / "runs", repeats=2)
        for bad in (0, True, 101):
            with self.subTest(bad=bad), self.assertRaisesRegex(R.RunRefused, "repeats"):
                R.run(SPEC, "careful", self.root / "runs", agent=local(self.marks), repeats=bad)

    def test_the_estimate_counts_repeats(self):
        profile = H.parse_profile(profile_dict("openai", "https://example.invalid/v1"))
        one, three = (H.estimate_run(SPEC, "careful", [1], profile, repeats=n) for n in (None, 3))
        self.assertEqual(three["cells"], 3 * one["cells"])
        self.assertAlmostEqual(three["usd"]["high"], 3 * one["usd"]["high"], places=3)


if __name__ == "__main__":
    unittest.main()
