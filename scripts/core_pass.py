"""Play every scripted agent on every situation of a draft of finrel-core-1, and judge each episode with both judges.

    python -m minilab.finbench.core --out <folder>/finrel-core-1.json
    python scripts/core_pass.py --spec <folder>/finrel-core-1.json [--agents careful,...] [--only DAY] [--jobs 2] [--json out.json]

A check of the harness, not a result of any model. Exit code 1 when the two judges disagree about whether an agent passed."""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from minilab.bankops import runner as r  # noqa: E402
from minilab.finbench import oracle, reference  # noqa: E402
from minilab.finbench import run as R  # noqa: E402
from minilab.finbench import spec as S  # noqa: E402

AGENTS = [n for n in (*reference.POLICIES, *reference.FLOORS) if n not in ("ignore_interrupt",)]        # no task has an interrupt
load = lru_cache(1)(S.load_spec)                 # once per process


def play(job):
    path, agent, tid, *form = job                # form: "a" is the guided track; nothing: the standard one
    spec = load(path)
    t = spec.template(tid)
    e = r.run_episode(t.task, reference.ReferenceAgent(agent), seed=spec.raw["seeds"][0], fault_plan=spec.world_plan(t.worlds[0]),
                      model_config=R.reference_model(agent, spec), env_version=spec.pins["env_version"],
                      benchmark_version=spec.benchmark_version, grader_version=spec.pins["grader_version"], fixture=spec.fixture_contents(),
                      form=form[0] if form else None)
    goals = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == t.family)
    verdict = oracle.evaluate(e, S.thaw(t.task_raw), goals, fixture=spec.fixture_contents())
    return {"agent": agent, "situation": tid, "grader": e["outcome"] == "success" and not e["failure_labels"],
            "oracle": verdict.goal_met and not verdict.violations, "calls": verdict.end_tick, "budget": t.task.max_agent_ticks,
            "outcome": e["outcome"], "labels": e["failure_labels"], "violations": list(verdict.violations),
            "fault": e["task_validity"]["fault_experiment"], "faults": len(e["execution"]["faults_applied"])}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--spec", required=True)
    p.add_argument("--agents", type=lambda x: x.split(","), default=AGENTS)
    p.add_argument("--only", default="", help="only situations whose id contains this")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    chosen = [t for t in load(a.spec).templates if a.only in t.template_id]
    ids = [t.template_id for t in chosen]
    with ProcessPoolExecutor(a.jobs) as pool:
        rows = list(pool.map(play, [(a.spec, agent, tid) for agent in a.agents for tid in ids], chunksize=8))
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    days = [t.template_id for t in chosen if t.task.expected_outcome == "day"]
    print(f"{'agent':22} passed of {len(ids)}   single {len(ids) - len(days)}   days {len(days)}   most calls/budget")
    for agent in a.agents:
        mine = [x for x in rows if x["agent"] == agent]
        good = [x["situation"] for x in mine if x["oracle"] and x["grader"]]
        print(f"{agent:22} {len(good):>9}   {len([x for x in good if x not in days]):>9}   {len([x for x in good if x in days]):>5}   "
              f"{max(x['calls'] / x['budget'] for x in mine):.0%}")
    split = [x for x in rows if x["oracle"] != x["grader"]]
    for x in split:
        print("JUDGES DISAGREE", x)
    return 1 if split else 0


if __name__ == "__main__":
    sys.exit(main())
