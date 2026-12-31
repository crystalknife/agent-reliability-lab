"""How small a difference between two agents finrel-core-1 can find: simulated verdicts, nothing is played.

    python scripts/core_ladder.py [--draws 2000]

Two agents fail shares p and p + d of the 71 situations, four attempts each. `finbench compare` tests the pair with a sign-flip test
over the situations, here with every sign counted instead of 20,000 drawn. Printed is the smallest d that it finds in 80% of the draws
at the 5% level, for one comparison that was named beforehand. A real agent lies between two ways to fail:
- `always`: the situations it fails are drawn at random, and it fails all four attempts there. More attempts do not help;
- `by chance`: each attempt fails with the same chance, whatever the situation.
shortcut: the two agents fail independently of each other. Agents that fail in the same situations are told apart sooner."""

import argparse
import math
import random

SITUATIONS, ATTEMPTS, LEVEL, WANTED = 71, 4, 0.05, 0.8
SHARES = (0, 0.05, 0.1, 0.2, 0.4)
SEED = "finrel-core-1 ladder"
SLOT = 80                                       # bits for one count; there are at most 2**71


def p_value(units):
    """Two-sided p-value of the sign-flip test on whole numbers: `ways` holds, in slot j, how many choices of signs make the positive
    ones add up to j."""
    sizes = [abs(u) for u in units if u]
    ways, total, seen = 1, sum(sizes), abs(sum(units))
    for u in sizes:
        ways += ways << (u * SLOT)
    hits = sum((ways >> (j * SLOT)) & ((1 << SLOT) - 1) for j in range(total + 1) if abs(2 * j - total) >= seen)
    return hits / 2 ** len(sizes)


def always(rnd, share):
    failed = {*rnd.sample(range(SITUATIONS), round(share * SITUATIONS))}
    return [ATTEMPTS * (i not in failed) for i in range(SITUATIONS)]


def by_chance(rnd, share):
    return [sum(rnd.random() >= share for _ in range(ATTEMPTS)) for _ in range(SITUATIONS)]


WAYS = {"always": always, "by chance": by_chance}


def power(fails, better, worse, draws):
    """The share of the draws in which the comparison finds the better agent better."""
    rnd, found = random.Random(f"{SEED}|{fails.__name__}|{better:.4f}|{worse:.4f}"), 0
    for _ in range(draws):
        units = [a - b for a, b in zip(fails(rnd, better), fails(rnd, worse))]
        found += sum(units) > 0 and p_value(units) < LEVEL
    return found / draws


def smallest(fails, better, draws):
    """-> (the smallest difference found often enough, the lowest and the highest that the number of draws leaves open), in situations"""
    low = value = None
    for n in range(1, SITUATIONS):
        share = power(fails, better, better + n / SITUATIONS, draws)
        error = 1.96 * math.sqrt(WANTED * (1 - WANTED) / draws)
        low = low or (n if share >= WANTED - error else None)
        value = value or (n if share >= WANTED else None)
        if share >= WANTED + error:
            return value, low, n


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--draws", type=int, default=2000)
    a = p.parse_args()
    print(f"{SITUATIONS} situations, {ATTEMPTS} attempts each, {a.draws} draws. In points of the pass rate; in brackets what the number of draws leaves "
          "open.\n")
    print("| The better agent fails | " + " | ".join(f"Smallest difference, failing {w}" for w in WAYS) + " |\n|---|---|---|")
    for share in SHARES:
        cells = [smallest(fails, share, a.draws) for fails in WAYS.values()]
        print(f"| {share:.0%} | " + " | ".join(f"{100 * v / SITUATIONS:.0f} ({100 * lo / SITUATIONS:.0f} to {100 * hi / SITUATIONS:.0f})"
                                              for v, lo, hi in cells) + " |")
    print("\n| Two rungs | " + " | ".join(f"Told apart, failing {w}" for w in WAYS) + " |\n|---|---|---|")
    for one, two in zip(SHARES, SHARES[1:]):
        print(f"| {one:.0%} and {two:.0%} | " + " | ".join(f"{power(fails, one, two, a.draws):.0%}" for fails in WAYS.values()) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
