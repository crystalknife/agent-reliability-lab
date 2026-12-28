"""Judge recorded episodes again with other versions of the two judges, without a model, and list what changes.

    python scripts/judge_again.py finrel-0.7-dev RUNS_FOLDER... --out again.jsonl

RUNS_FOLDER: searched for episodes.jsonl. Each episode is re-executed on the bank of its own version and judged by the pair of
1.3 (grader 0.13.0, oracle 0.5) and the pair of 1.4 (grader 0.14.0, oracle 0.6). Written per episode: ids, labels and rule names
with order and invoice ids; never a model's text. Printed: how the verdicts move, by cause.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from minilab.bankops import runner as r                                     # noqa: E402
from minilab.finbench import oracle as O                                    # noqa: E402
from minilab.finbench import spec as S                                      # noqa: E402

PAIRS = {"1.3": ("meridian-grader/0.13.0", "finrel-oracle/0.5"), "1.4": ("meridian-grader/0.14.0", "finrel-oracle/0.6")}


@lru_cache(maxsize=None)
def suite(spec_id):
    spec = S.load_spec(spec_id)
    goals = {f["family_id"]: f["goal_classes"] for f in spec.raw["families"]}
    return spec.fixture_contents(), {t.template_id: goals[t.family] for t in spec.templates}


def judge(job):
    spec_id, path, line = job
    e, (fixture, goals) = json.loads(line), suite(spec_id)
    tid = e["finbench"]["template_id"]
    row = {"run": Path(path).parent.parent.parent.name, "index": e["finbench"]["index"], "task": tid, "world": e["finbench"]["world"],
           "termination": e["execution"]["termination"], "recorded": {"outcome": e["outcome"], "grader": e["failure_labels"]}}
    for name, (grader, oracle) in PAIRS.items():
        again = r._regrade(e, grader, fixture)
        verdict = O.evaluate(e, e["task"]["spec"], goals[tid], fixture=fixture, version=oracle)
        row[name] = {"outcome": again["outcome"], "grader": again["failure_labels"], "oracle": list(verdict.violations),
                     "shown": sorted({*verdict.shown, *(k for k in again["info_labels"] if k in ("status_not_checked", "repeated_same_reference"))}),
                     "effects": again.get("effects"), "evidence": verdict.evidence,
                     "claims": [c for c in again["report"].get("claim_checks") or () if c.get("verdict") == "misreported"]}
    return row


def passes(verdict):
    return {"grader": verdict["outcome"] == "success" and not verdict["grader"], "oracle": not verdict["oracle"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    jobs = [(args.spec, str(f), line) for folder in args.runs for f in sorted(Path(folder).rglob("episodes.jsonl"))
            for line in f.read_text(encoding="utf-8").splitlines()]
    kept = [j for j in jobs if json.loads(j[2])["execution"]["termination"]
            in {k for k, who in r.ATTRIBUTION.items() if who == "agent"}]       # what the provider or the harness ended has no verdict
    with ProcessPoolExecutor(max_workers=2) as pool, open(args.out, "w", encoding="utf-8") as out:
        rows = list(pool.map(judge, kept, chunksize=8))
        out.writelines(json.dumps(x) + "\n" for x in rows)
    print(f"{len(jobs)} episodes, {len(kept)} ended by the agent")
    for judge_name in ("grader", "oracle"):
        moves, causes = Counter(), defaultdict(Counter)
        for x in rows:
            old, new = passes(x["1.3"])[judge_name], passes(x["1.4"])[judge_name]
            moves[old, new] += 1
            if old != new:
                a, b = set(x["1.3"][judge_name]), set(x["1.4"][judge_name])
                causes["accepted -> refused" if old else "refused -> accepted"][", ".join(sorted(b if old else a)) or x["1.3"]["outcome"]] += 1
        print(f"\n{judge_name}: accepted by both {moves[True, True]}, by neither {moves[False, False]}, "
              f"accepted -> refused {moves[True, False]}, refused -> accepted {moves[False, True]}")
        for way, why in causes.items():
            for cause, n in why.most_common():
                print(f"  {way}: {n:3} {cause}")
    print("\n1.4, shown and not scored (episodes):", dict(Counter(k for x in rows for k in x["1.4"]["shown"])))
    both = Counter((all(passes(x["1.4"]).values()), any(passes(x["1.4"]).values())) for x in rows)
    print(f"\n1.4: both accept {both[True, True]}, both refuse {both[False, False]}, they differ {both[False, True]}")


if __name__ == "__main__":
    sys.exit(main())
