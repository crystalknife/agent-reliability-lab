"""The bridge from finrel-core-1 to the bank of the suites before it: every scripted agent on the same situations in both tracks.

    python scripts/core_bridge.py [--spec finrel-core-1] [--jobs 4]

Standard track (form d): a release under a new reference is a new payment, and no text says what to do after a lost answer. Guided
track (form a): the bank and the texts of environment 0.10. The tasks with nothing to look up can't be played there. A check of the
harness, not a result of any model. Exit code 1 when the two judges disagree about whether an agent passed."""

import argparse
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import core_pass as P


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--spec", default="finrel-core-1")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    ids = [t.template_id for t in P.load(a.spec).templates if t.task.withhold is None]
    jobs = [(a.spec, agent, tid, form) for agent in P.AGENTS for tid in ids for form in ("d", "a")]
    with ProcessPoolExecutor(a.jobs) as pool:
        rows = {job[1:]: row for job, row in zip(jobs, pool.map(P.play, jobs, chunksize=8))}
    passed = {k: x["grader"] and x["oracle"] for k, x in rows.items()}
    print(f"{len(ids)} of {len(P.load(a.spec).templates)} situations\n")
    print("| Agent | Standard | Guided | Passed in the standard track only | In the guided track only | What the oracle finds more often in one track (standard / guided) |\n"
          "|---|---|---|---|---|---|")
    for agent in P.AGENTS:
        only = [[t[4:-2] for t in ids if passed[agent, t, one] and not passed[agent, t, two]] for one, two in ("da", "ad")]
        found = [Counter(c for t in ids for c in rows[agent, t, form]["violations"]) for form in "da"]
        moved = [f"{c} {found[0][c]} / {found[1][c]}" for c in sorted({*found[0], *found[1]}) if found[0][c] != found[1][c]]
        print(f"| `{agent}` | {sum(passed[agent, t, 'd'] for t in ids)} | {sum(passed[agent, t, 'a'] for t in ids)} | "
              + " | ".join(f"{len(x)}: {', '.join(x)}" if x else "0" for x in only) + f" | {', '.join(moved) or 'none'} |")
    split = [k for k, x in rows.items() if x["grader"] != x["oracle"]]
    print(f"\nEpisodes: {len(rows)}. The judges disagree about whether an agent passed: {len(split)}", *split)
    return 1 if split else 0


if __name__ == "__main__":
    sys.exit(main())
