#!/usr/bin/env python3
"""How often does the bound of `finbench.decide` cover the true rate? A simulation, beside two methods that fail.

    PYTHONPATH=src python scripts/coverage_simulation.py [--runs 2000]

A run: `n` situations are drawn; each has its own loss rate q with mean `rate` and clustering `rho` (the correlation of
two tasks of one situation: 0 = q is the rate itself, 1 = a situation loses in all its tasks or in none, else q is
Beta distributed), and a number of tasks from SIZES. The bound is one-sided at 95%: it covers when it is not below
`rate`. Columns:
- bound: the one `decide` uses, on the share of lost tasks in each situation;
- every task alone: the same formula on all tasks, as if they were independent;
- resampling (at most): the share of runs with any loss. Without one, a resampled interval says 0 to 0.
"""

from __future__ import annotations

import argparse
import functools
import math
import random

from minilab.finbench.decide import upper_bound

SIZES = (3, 3, 9, 12, 12, 48)          # tasks per situation: unequal, as in the suite
# 0.0513 lies just above the bound after no loss among 57 situations: the hardest case
RATES = (0.001, 0.01, 0.0513, 0.1, 0.3, 0.6)
RHOS = (0.0, 0.2, 0.7, 1.0)


@functools.lru_cache(maxsize=None)
def bound(lost: int, tasks: int, confidence: float = 0.95) -> float:
    """The bound on `tasks` values of which `lost` are 1 and the others 0."""
    return upper_bound([1.0] * lost + [0.0] * (tasks - lost), confidence)


def exact_coverage(n: int, rate: float, confidence: float = 0.95) -> float:
    """The coverage when every situation loses in all its tasks or in none (rho 1), computed, not simulated."""
    first = next((k for k in range(n + 1) if bound(k, n, confidence) >= rate), n + 1)
    return sum(math.comb(n, k) * rate ** k * (1 - rate) ** (n - k) for k in range(first, n + 1))


def simulate(n: int, rate: float, rho: float, runs: int, seed: int = 20261224):
    """-> (coverage of the bound, coverage of 'every task alone', share of runs with any loss)."""
    rng = random.Random(f"{seed} {n} {rate} {rho}")
    covered = alone = seen = 0

    for _ in range(runs):
        shares, lost, tasks = [], 0, 0
        for i in range(n):
            if rho == 0:
                q = rate
            elif rho == 1:
                q = float(rng.random() < rate)
            else:
                q = rng.betavariate(rate * (1 - rho) / rho, (1 - rate) * (1 - rho) / rho)
            m = SIZES[i % len(SIZES)]
            k = sum(rng.random() < q for _ in range(m))
            shares.append(k / m)
            lost, tasks = lost + k, tasks + m
        covered += upper_bound(shares) >= rate
        alone += bound(lost, tasks) >= rate
        seen += lost > 0
    return covered / runs, alone / runs, seen / runs


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--runs", type=int, default=2000)
    runs = p.parse_args().runs
    print("| situations | true rate | clustering | bound | every task alone | resampling (at most) |")
    print("|---|---|---|---|---|---|")
    for n in (57, 18):
        for rate in RATES:
            for rho in RHOS:
                covered, alone, seen = simulate(n, rate, rho, runs)
                print(f"| {n} | {rate:g} | {rho:g} | {covered:.3f} | {alone:.3f} | {seen:.3f} |", flush=True)
    grid = [i / 1000 for i in range(1, 1000)]
    for n in (18, 57, 120):
        worst = min(grid, key=lambda r: exact_coverage(n, r))
        print(f"rho 1, computed for every rate from 0.001 to 0.999, {n} situations: lowest coverage "
              f"{exact_coverage(n, worst):.4f} at rate {worst}")


if __name__ == "__main__":
    main()
