"""The cells of one run on several worker processes (B5): `run --workers N`, `resume --workers N`, `study run`.

Each worker plays one episode at a time, exactly as a serial run does (`run.run_cell`), and hands back its finished line. The
parent process alone decides which cell starts and writes the bundle:
- **Order.** `episodes.jsonl` always holds the plan's first episodes in plan order, as in a serial run. An episode that
  finishes before an earlier one waits in `pending/<plan index>.json`, on disk, and is moved when its turn comes. A scripted
  policy's waits in memory: after a kill it is simply played again.
- **Money.** A worker reserves every request in the run's ledger, under the ledger's lock, before it sends it, so the budget
  holds for any number of workers. The parent also starts a cell only if the budget covers its worst case beside the worst
  cases of the cells in flight; if it does not, the parent waits for them first.
- **Start.** The first cell starts when every worker has loaded its modules. Ctrl-C ends a worker that is still loading,
  and a worker's end ends the others too, so an episode that already played beside it would be lost.
- **Stops.** After a budget stop, repeated provider failures, a refused key or account, an error or Ctrl-C, no new cell
  starts, the episodes in flight finish and are kept, and the bundle stays resumable (no `summary.json`). Each worker
  counts the provider's failures in a row by itself. A second Ctrl-C ends the workers at once. So does the death of the
  parent, and a worker that dies ends the others: the episodes in flight are then lost, and what they reserved stays
  charged.

Workers are fresh interpreters ("spawn", the same on every system). Each loads the spec and the code itself and refuses to
play if either is not what the run's manifest records.
"""

from __future__ import annotations

import contextlib
import json
import multiprocessing as mp
import os
import pickle
import signal
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import run_manifest
from . import run as R
from . import verify as V
from .spec import Spec, load_spec

MAX_WORKERS = 60                     # a process pool on Windows takes at most 61
PENDING = "pending"
WRITE_TRIES = 4

_worker: Dict[str, Any] = {}         # in a worker: its job, or the reason it cannot play


def pack(spec: Spec, policy: str, agent: Any, cfg: Dict[str, Any], seeds: Optional[Sequence[int]],
         repeats: Optional[int], templates: Optional[Sequence[str]], wall_clock: Callable[[], float],
         workers: Any) -> bytes:
    """What a worker needs, or RunRefused, before anything is written."""
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise R.RunRefused(f"workers must be a whole number from 1 to {MAX_WORKERS}")
    try:
        return pickle.dumps({"spec_path": str(spec.path), "spec_sha256": spec.sha256, "policy": policy, "agent": agent,
                             "cfg": cfg, "seeds": seeds, "repeats": repeats, "templates": templates,
                             "wall_clock": wall_clock})
    except Exception as e:  # noqa: BLE001 - whatever a caller's agent holds
        raise R.RunRefused(f"this agent or clock cannot be sent to a worker process ({type(e).__name__})") from None


# -- in a worker -------------------------------------------------------------------------------------------------------
def _leave_with_the_parent(leash: Any) -> None:
    try:
        leash.recv_bytes()                               # nothing is ever sent: it returns when the parent lets go or dies
    except (EOFError, OSError):
        pass
    door = sys.modules.get("minilab.finbench.agent_door")        # loaded only when a tester's own agent plays
    try:
        if door is not None:
            door.end_programs()
    finally:
        os._exit(1)


def _start(job: bytes, run_dir: str, source: Any, leash: Any, crew: Any) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)         # Ctrl-C reaches every process of the console: the parent decides
    threading.Thread(target=_leave_with_the_parent, args=(leash,), daemon=True).start()
    _worker["crew"] = crew
    try:
        _worker.update(pickle.loads(job))
        spec = load_spec(_worker["spec_path"])
        if spec.sha256 != _worker["spec_sha256"] or run_manifest.source_manifest() != source:
            _worker["problem"] = "error:worker_code_or_spec_changed"
            return
        _worker.update(spec=spec, cells=R.planned_cells(spec, *(_worker[k] for k in ("policy", "seeds", "repeats", "templates"))),
                       run_id=Path(run_dir).name, pins=spec.pins_of(_worker["policy"]),
                       configuration=spec.configuration(_worker["policy"])[1])
        if R._is_hosted(_worker["agent"]):
            _worker["agent"].open_run(Path(run_dir))
    except Exception as e:  # noqa: BLE001 - reported by the first episode: an initializer cannot return a reason
        _worker["problem"] = f"error:{type(e).__name__}"


def _ready() -> None:
    """Ends when every worker is in it, so each takes one, and the pool must start them all."""
    _worker["crew"].wait()


def _play(index: int) -> Tuple[bytes, str]:
    """One planned episode -> (its line of episodes.jsonl, "") or (b"", the reason the run must stop)."""
    if "problem" in _worker:
        return b"", _worker["problem"]
    cell = _worker["cells"][index]
    try:
        if R._is_hosted(_worker["agent"]):
            _worker["agent"].begin_cell(index)
        res = R.run_cell(_worker["spec"], _worker["policy"], cell, agent=_worker["agent"], cfg=_worker["cfg"],
                         wall_clock=_worker["wall_clock"])
        off_pin = R._checked(res, index, cell, _worker["pins"], _worker["configuration"], _worker["run_id"])
        return (b"", off_pin) if off_pin else (R.episode_line(res), "")
    except Exception as e:  # noqa: BLE001 - recorded by class only, as a serial run does
        return b"", R._budget_stop(e) if R._is_budget(e) else f"error:{type(e).__name__}"


# -- in the parent -----------------------------------------------------------------------------------------------------
def read_pending(run_dir: Path, plan: List[Dict[str, Any]], recorded: int, policy: str, run_id: str) -> List[int]:
    """The plan indices of the finished episodes that wait in `pending/`. RunRefused if a file there is not one."""
    found = []
    for path in sorted((run_dir / PENDING).glob("*.json")):
        try:
            index = int(path.stem)
            problem = R.persisted_plan_problem([json.loads(path.read_text(encoding="utf-8"))], [plan[index]], {}, policy,
                                               run_id)
        except (OSError, ValueError, IndexError, AttributeError, RecursionError) as e:
            problem = type(e).__name__
        if problem:
            raise R.RunRefused(f"{PENDING}/{path.name} is not an episode of this run ({problem})")
        if index >= recorded:                            # else it was written to episodes.jsonl just before the stop
            found.append(index)
    return found


def _again(do: Callable[[], Any]) -> Any:
    """On Windows another program, such as a virus scanner, can hold a file for a moment."""
    for n in range(1, WRITE_TRIES + 1):
        try:
            return do()
        except OSError:
            if n == WRITE_TRIES:
                raise
            time.sleep(0.2 * n)


def play(run_dir: Path, plan: List[Dict[str, Any]], recorded: int, waiting: List[int], *, job: bytes, workers: int,
         agent: Any, source: Any, progress: Optional[Callable[[int, int, Dict[str, Any]], None]]) -> str:
    """Play the plan from its episode `recorded` on, except those `waiting` in `pending/`. -> the stop reason
    ("completed" when every planned episode is in episodes.jsonl)."""
    episodes, pending = run_dir / "episodes.jsonl", run_dir / PENDING
    pending.mkdir(exist_ok=True)
    todo = [i for i in range(recorded, len(plan)) if i not in set(waiting)][::-1]
    finished, stop, presses = recorded + len(waiting), "", 0
    context, crew = mp.get_context("spawn"), min(workers, len(todo)) or 1
    # a pipe, not an Event: a worker that dies while it holds an Event's lock would hang the parent
    leash, held = context.Pipe(duplex=False)

    def pressed(signum: int, frame: Any) -> None:
        nonlocal presses, stop
        presses += 1
        stop = stop or "stopped:interrupted"

    def keep(index: int, line: bytes) -> None:
        nonlocal recorded
        early[index] = line                              # in memory until it is on disk
        if index != recorded:
            if agent is not None:
                _again(lambda: V.publish(pending / f"{index:05d}.json", line))
                early[index] = b""
            return
        while recorded in early:
            path = pending / f"{recorded:05d}.json"
            line = early[recorded] or _again(path.read_bytes)
            with _again(lambda: open(episodes, "ab")) as fh:     # only the opening: half a line must not be followed by a whole
                fh.write(line)
            with contextlib.suppress(OSError):           # a file that stays is not counted twice, and goes with the folder
                path.unlink(missing_ok=True)
            del early[recorded]
            recorded += 1

    pool = ProcessPoolExecutor(crew, mp_context=context, initializer=_start,
                               initargs=(job, str(run_dir), source, leash, context.Barrier(crew)))
    # a handler, not KeyboardInterrupt: an interrupt in the middle of a write would tear the bundle. After the pool, which
    # can fail: only the `finally` below takes it away
    main = threading.current_thread() is threading.main_thread()
    previous = signal.signal(signal.SIGINT, pressed) if main else None
    starting: Any = []
    flying: Dict[Any, int] = {}
    early: Dict[int, bytes] = dict.fromkeys(waiting, b"")        # finished before their turn; empty: the line is on disk
    # a scripted episode takes milliseconds: one more per worker is queued, so that none waits for the parent
    room = workers * 2 if agent is None else workers
    try:
        for path in pending.glob("*.json"):
            if int(path.stem) < recorded:                # written to episodes.jsonl just before the stop
                with contextlib.suppress(OSError):
                    path.unlink()
        if recorded in early:
            keep(recorded, (pending / f"{recorded:05d}.json").read_bytes())
        try:
            for _ in range(crew if todo else 0):
                starting.append(pool.submit(_ready))
            if starting:                                 # nothing to do, but it wakes the pool's own thread, which does not
                starting.append(pool.submit(int))        # watch a worker that was started after it last looked
            while starting and not stop:
                done, starting = wait(starting, timeout=0.5)
                for future in done:
                    future.result()
        except BrokenProcessPool:
            stop = stop or "stopped:worker_died"
        while flying or (todo and not stop):
            while todo and not stop and len(flying) < room:
                if R._is_hosted(agent):
                    try:
                        agent.begin_cell(todo[-1], beside=list(flying.values()))
                    except Exception as e:  # noqa: BLE001 - only a budget that is too small now may fit later
                        if not (R._is_budget(e) and flying):
                            stop = R._budget_stop(e) if R._is_budget(e) else f"error:{type(e).__name__}"
                        break
                try:
                    flying[pool.submit(_play, todo[-1])] = todo[-1]
                    todo.pop()
                except BrokenProcessPool:
                    stop = "stopped:worker_died"
            for future in wait(flying, timeout=0.5, return_when=FIRST_COMPLETED).done:
                index = flying.pop(future)
                try:
                    line, reason = future.result()
                except BrokenProcessPool:                # the others may still hold finished episodes: look at them all
                    line, reason = b"", "stopped:worker_died"
                if reason:
                    stop = stop or reason
                    continue
                try:
                    keep(index, line)
                except OSError as e:                     # tried again at the end, after the episodes in flight
                    stop = stop or f"error:{type(e).__name__}"
                    continue
                finished += 1
                if progress is not None:
                    try:
                        progress(finished, len(plan), json.loads(line))
                    except Exception as e:  # noqa: BLE001 - the caller's code: stop, but keep the episodes in flight
                        stop = stop or f"error:{type(e).__name__}"
            if presses > 1:
                break
    except Exception as e:  # noqa: BLE001 - recorded by class only, as a serial run does
        stop = stop or f"error:{type(e).__name__}"
    finally:
        try:
            closing = threading.Thread(target=pool.shutdown, kwargs={"cancel_futures": True})
            closing.start()
            while closing.is_alive():
                if starting or flying or presses > 1:    # nothing was paid for yet, or a second Ctrl-C: do not wait
                    held.close()
                closing.join(0.5)                        # in steps: Windows shows a Ctrl-C only between them
            held.close()
            leash.close()
            for future, index in flying.items():         # finished just before a second Ctrl-C, and not looked at any more
                if future.done() and not future.cancelled() and not future.exception():
                    early[index] = future.result()[0]
            for index, line in early.items():
                if line:                                 # a scripted episode, or one that could not be written before
                    try:
                        _again(lambda: V.publish(pending / f"{index:05d}.json", line))
                    except OSError as e:                 # this one is played again; the others are still kept
                        stop = f"error:{type(e).__name__}"
        finally:                                         # not before: a Ctrl-C would lose an episode that was paid for
            if main:
                signal.signal(signal.SIGINT, previous)
    if presses and not stop.startswith("error"):
        stop = "stopped:interrupted"                     # also after a provider stop, which a study would go on from
    return stop or "completed"
