"""Admit finrel-core-1 with several processes: each plays and judges one scripted agent, and the parts make one record.

    python scripts/core_admission.py --out <folder outside the repository> [--jobs 4] [--spec finrel-core-1]

The record is what `python -m minilab.finbench admit` writes, with the same decision digest. Exit code 1 when a situation is
rejected or the minimum is not met."""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from minilab.finbench import admission as A  # noqa: E402
from minilab.finbench import run as R  # noqa: E402
from minilab.finbench import spec as S  # noqa: E402


def part(job):
    name, policy, out = job
    spec = S.load_spec(name)
    records, run, stopped = A.evidence(spec, policy, R.run(spec, policy, Path(out)))
    verdicts, stopped = A.judge_policy(spec, policy, records, run_problem=run.get("problem"), run_id=run["run_id"], stopped=stopped)
    return policy, verdicts, run, stopped


def admit(name, out, jobs):
    spec = S.load_spec(name)
    by_template, runs, interrupted = {t.template_id: [] for t in spec.templates if t.state != "excluded"}, {}, False
    with ProcessPoolExecutor(jobs) as pool:
        for policy, verdicts, run, stopped in pool.map(part, [(name, p, str(out)) for p in spec.raw["policies"]]):
            runs[policy], interrupted = run, interrupted or stopped
            for v in verdicts:
                by_template[v.template_id].append(v)
    return A._assemble(spec, by_template, runs, interrupted)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--spec", default="finrel-core-1")
    a = p.parse_args()
    record = admit(a.spec, a.out, a.jobs)
    print(A.write_record(record, a.out))
    for tid in record["rejected"]:
        for cell in record["templates"][tid]["failing_cells"]:
            print(cell["cell"], [(f["reason"], {k: v for k, v in f["detail"].items() if k != "evidence"} if isinstance(f["detail"], dict)
                                  else f["detail"]) for f in cell["failures"]])
    checked = sum(t["cells_checked"] for t in record["templates"].values())
    print(f"admitted {len(record['admitted'])} of {len(record['templates'])}; cells {checked}; minimum met: {record['minimum_slice']}; "
          f"spec {record['spec']['sha256']}; decision digest {record['decision_digest']}")
    return int(bool(record["rejected"]) or not record["minimum_slice"]["met"] or record["interrupted"])


if __name__ == "__main__":
    raise SystemExit(main())
