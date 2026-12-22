"""The cells of one run on several worker processes (B5): `run --workers N`, `resume --workers N`, `study run`.

Each worker plays one episode at a time, exactly as a serial run does (`run.run_cell`). The parent process alone decides
which cell starts and writes the bundle:
- **Order.** `episodes.jsonl` always holds the plan's first episodes in plan order, as in a serial run. An episode that
  finishes before an earlier one waits in `pending/<plan index>.json`, on disk, and is moved when its turn comes.
- **Money.** A worker reserves every request in the run's ledger, under the ledger's lock, before it sends it, so the budget
  holds for any number of workers. The parent also starts a cell only if the budget covers its worst case beside the worst
  cases of the cells in flight; if it does not, the parent waits for them first.
- **Stops.** After a budget stop, repeated provider failures, an error or Ctrl-C, no new cell starts, the episodes in flight
  finish and are kept, and the bundle stays resumable (no `summary.json`). A second Ctrl-C ends the workers at once. So does
  the death of the parent, and a worker that dies ends the others: the episodes in flight are then lost, and what they
  reserved stays charged.

Workers are fresh interpreters ("spawn", the same on every system). Each loads the spec and the code itself and refuses to
play if either is not what the run's manifest records.
"""

from __future__ import annotations

import copy
import json
import multiprocessing as mp
import os
import pickle
import signal
import threading
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import run_manifest
from . import run as R
from .spec import Spec, load_spec

MAX_WORKERS = 60                     # a process pool on Windows takes at most 61
PENDING = "pending"

_worker: Dict[str, Any] = {}         # in a worker: its job, or the reason it cannot play


def pack(spec: Spec, policy: str, agent: Any, cfg: Dict[str, Any], seeds: Optional[Sequence[int]],
         repeats: Optional[int], wall_clock: Callable[[], float], workers: Any) -> bytes:
    """What a worker needs, or RunRefused, before anything is written."""
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise R.RunRefused(f"workers must be a whole number from 1 to {MAX_WORKERS}")
    try:
        return pickle.dumps({"spec_path": str(spec.path), "spec_sha256": spec.sha256, "policy": policy, "agent": agent,
                             "cfg": cfg, "seeds": seeds, "repeats": repeats, "wall_clock": wall_clock})
    except Exception as e:  # noqa: BLE001 - whatever a caller's agent holds
        raise R.RunRefused(f"this agent or clock cannot be sent to a worker process ({type(e).__name__})") from None


# -- in a worker -------------------------------------------------------------------------------------------------------
def _leave_with_the_parent(leash: Any) -> None:
    try:
        leash.recv_bytes()                               # nothing is ever sent: it returns when the parent lets go or dies
    except (EOFError, OSError):
        pass
    os._exit(1)


def _start(job: bytes, run_dir: str, source: Any, leash: Any) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)         # Ctrl-C reaches every process of the console: the parent decides
    threading.Thread(target=_leave_with_the_parent, args=(leash,), daemon=True).start()
    try:
        _worker.update(pickle.loads(job))
        spec = load_spec(_worker["spec_path"])
        if spec.sha256 != _worker["spec_sha256"] or run_manifest.source_manifest() != source:
            _worker["problem"] = "error:worker_code_or_spec_changed"
            return
        _worker.update(spec=spec, cells=R.planned_cells(spec, _worker["policy"], _worker["seeds"], _worker["repeats"]))
        if R._is_hosted(_worker["agent"]):
            _worker["agent"].open_run(Path(run_dir))
    except Exception as e:  # noqa: BLE001 - reported by the first episode: an initializer cannot return a reason
        _worker["problem"] = f"error:{type(e).__name__}"


def _play(index: int) -> Tuple[Optional[Dict[str, Any]], str]:
    """One planned episode -> (its result, "") or (None, the reason the run must stop)."""
    if "problem" in _worker:
        return None, _worker["problem"]
    try:
        if R._is_hosted(_worker["agent"]):
            _worker["agent"].begin_cell(index)
        return R.run_cell(_worker["spec"], _worker["policy"], _worker["cells"][index], agent=_worker["agent"],
                          cfg=_worker["cfg"], wall_clock=_worker["wall_clock"]), ""
    except Exception as e:  # noqa: BLE001 - recorded by class only, as a serial run does
        return None, R._budget_stop(e) if R._is_budget(e) else f"error:{type(e).__name__}"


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


def play(run_dir: Path, plan: List[Dict[str, Any]], recorded: int, waiting: List[int], *, job: bytes, workers: int,
         agent: Any, source: Any, checked: Callable[[Dict[str, Any], Dict[str, Any]], Optional[str]],
         progress: Optional[Callable[[int, int, Dict[str, Any]], None]]) -> str:
    """Play the plan from its episode `recorded` on, except those `waiting` in `pending/`. -> the stop reason
    ("completed" when every planned episode is in episodes.jsonl). `checked(episode, plan item)` completes the episode's
    record, or returns the reason to stop."""
    episodes, pending = run_dir / "episodes.jsonl", run_dir / PENDING
    pending.mkdir(exist_ok=True)
    todo = [i for i in range(recorded, len(plan)) if i not in set(waiting)][::-1]
    finished, stop, presses = recorded + len(waiting), "", 0
    context = mp.get_context("spawn")
    # a pipe, not an Event: a worker that dies while it holds an Event's lock would hang the parent
    leash, held = context.Pipe(duplex=False)

    def pressed(signum: int, frame: Any) -> None:
        nonlocal presses
        presses += 1

    def move() -> None:
        nonlocal recorded
        while (path := pending / f"{recorded:05d}.json").exists():
            R._append_episode(episodes, json.loads(path.read_text(encoding="utf-8")))
            path.unlink()
            recorded += 1

    # a handler, not KeyboardInterrupt: an interrupt in the middle of a write would tear the bundle
    main = threading.current_thread() is threading.main_thread()
    previous = signal.signal(signal.SIGINT, pressed) if main else None
    pool = ProcessPoolExecutor(workers, mp_context=context, initializer=_start,
                               initargs=(job, str(run_dir), source, leash))
    flying: Dict[Any, int] = {}
    try:
        for path in pending.glob("*.json"):
            if int(path.stem) < recorded:
                path.unlink()
        move()
        while flying or (todo and not stop):
            while todo and not stop and len(flying) < workers:
                if R._is_hosted(agent):
                    try:
                        agent.begin_cell(todo[-1], beside=list(flying.values()))
                    except Exception as e:  # noqa: BLE001 - only a budget that is too small now may fit later
                        if not (R._is_budget(e) and flying):
                            stop = R._budget_stop(e) if R._is_budget(e) else f"error:{type(e).__name__}"
                        break
                index = todo.pop()
                flying[pool.submit(_play, index)] = index
            for future in wait(flying, timeout=0.5, return_when=FIRST_COMPLETED).done:
                index = flying.pop(future)
                result, reason = future.result()
                reason = reason or checked(result, plan[index])
                if reason:
                    stop = stop or reason
                    continue
                R._write_json(pending / f"{index:05d}.json", result)
                finished += 1
                move()
                if progress is not None:
                    try:
                        progress(finished, len(plan), copy.deepcopy(result))
                    except Exception as e:  # noqa: BLE001 - the caller's code: stop, but keep the episodes in flight
                        stop = stop or f"error:{type(e).__name__}"
            if presses:
                stop = stop or "stopped:interrupted"
            if presses > 1:
                break
    except BrokenProcessPool:
        stop = stop or "stopped:worker_died"
    except Exception as e:  # noqa: BLE001 - recorded by class only, as a serial run does
        stop = stop or f"error:{type(e).__name__}"
    finally:
        if flying:
            held.close()                                 # a second Ctrl-C, or a pool that broke: do not wait for them
        pool.shutdown(wait=True, cancel_futures=True)
        held.close()
        leash.close()
        if main:
            signal.signal(signal.SIGINT, previous)
    if not any(pending.iterdir()):
        pending.rmdir()
    return stop or "completed"
