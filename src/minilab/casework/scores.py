"""The statistics of the paper (section 4): mean reward, full passes, success in all of k attempts, intervals over tasks, agreement of two judges."""

from __future__ import annotations

import random
from math import comb
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

RESAMPLES = 20_000
SEED = 20261224
Row = Mapping[str, Any]                                   # {"task", "reward", "full_pass"} of one graded attempt


def _by_task(rows: Sequence[Row]) -> Dict[str, List[Row]]:
    out: Dict[str, List[Row]] = {}
    for r in rows:
        out.setdefault(r["task"], []).append(r)
    return out


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def interval(values: Sequence[float], level: float = 0.95, resamples: int = RESAMPLES) -> Optional[Tuple[float, float]]:
    """Percentile bootstrap over tasks: `values` holds one number for each task, so a task's attempts stay together. None below two tasks."""
    if len(values) < 2:
        return None
    rng = random.Random(SEED)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(resamples))
    tail = (1 - level) / 2
    return means[int(tail * resamples)], means[min(resamples - 1, int((1 - tail) * resamples))]


def pass_k(rows: Sequence[Row], k: int) -> Optional[float]:
    """The share of all groups of k attempts in which every attempt fully passes, averaged over tasks. None if a task has fewer than k."""
    groups = _by_task(rows)
    if not groups or any(len(g) < k for g in groups.values()):
        return None
    return _mean([comb(sum(r["full_pass"] for r in g), k) / comb(len(g), k) for g in groups.values()])


def summary(rows: Sequence[Row]) -> Dict[str, Any]:
    """One setting of one agent. Every task counts the same."""
    groups = _by_task(rows)
    rewards = [_mean([r["reward"] for r in g]) for g in groups.values()]
    full = [_mean([bool(r["full_pass"]) for r in g]) for g in groups.values()]
    n = sorted({len(g) for g in groups.values()})
    return {"tasks": len(groups), "attempts": len(rows), "attempts_per_task": n[0] if len(n) == 1 else n,
            "mean_reward": _mean(rewards), "mean_reward_95": interval(rewards), "full_pass_rate": _mean(full), "full_pass_rate_95": interval(full),
            "full_passes": sum(bool(r["full_pass"]) for r in rows), "pass_k": {str(k): pass_k(rows, k) for k in (1, 2, 4, 8)},
            "tasks_never_sometimes_always": [sum(f == 0 for f in full), sum(0 < f < 1 for f in full), sum(f == 1 for f in full)],
            "attempts_zero_partial_full": [sum(r["reward"] == 0 for r in rows), sum(0 < r["reward"] and not r["full_pass"] for r in rows),
                                           sum(bool(r["full_pass"]) for r in rows)]}


def difference(a: Sequence[Row], b: Sequence[Row], comparisons: int = 1, value: Callable[[Row], float] = lambda r: r["reward"]) -> Dict[str, Any]:
    """Agent a minus agent b on the tasks both played, with an interval that allows for the number of comparisons made."""
    ga, gb = _by_task(a), _by_task(b)
    both = [_mean([float(value(r)) for r in ga[t]]) - _mean([float(value(r)) for r in gb[t]]) for t in ga if t in gb]
    if not both:
        raise ValueError("the two runs have no task in common")
    found = interval(both, 1 - 0.05 / comparisons)
    return {"tasks": len(both), "difference": _mean(both), "interval": found, "comparisons": comparisons, "shown": bool(found and (found[0] > 0 or found[1] < 0))}


def agreement(first: Mapping[Any, bool], second: Mapping[Any, bool]) -> Dict[str, Any]:
    """Two judges on the same criteria: the share on which they agree, and Cohen's kappa."""
    keys = [k for k in first if k in second]
    if not keys:
        return {"pairs": 0, "agree": None, "kappa": None}
    n = len(keys)
    agree = sum(first[k] == second[k] for k in keys) / n
    p, q = sum(first[k] for k in keys) / n, sum(second[k] for k in keys) / n
    chance = p * q + (1 - p) * (1 - q)
    return {"pairs": n, "agree": agree, "kappa": None if chance == 1 else (agree - chance) / (1 - chance)}
