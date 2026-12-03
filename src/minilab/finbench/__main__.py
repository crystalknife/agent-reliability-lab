"""FinRel command line: `python -m minilab.finbench run --spec finrel-0.1-dev --agent reference:careful`.

Exit codes: 0 = the run completed; 1 = the run started but stopped early (its bundle is incomplete);
2 = refused before anything was written (invalid or unreadable spec, pin mismatch, unknown agent, output inside
this repository or another git working tree).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .run import DEFAULT_OUT, RunRefused, run
from .spec import SpecError, load_spec


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m minilab.finbench",
                                description="FinRel benchmark harness (M1: scripted reference policies only).")
    sub = p.add_subparsers(dest="command", required=True)
    rp = sub.add_parser("run", help="run a spec with a reference policy and write a run bundle")
    rp.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    rp.add_argument("--agent", required=True, help="reference:<policy>, e.g. reference:careful")
    rp.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    rp.add_argument("--quiet", action="store_true", help="print only the final line")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    kind, _, policy = a.agent.partition(":")
    if kind != "reference" or not policy:
        print("refused: --agent must be reference:<policy> (M1 has no model agents)", file=sys.stderr)
        return 2
    try:
        spec = load_spec(a.spec)
    except SpecError as e:
        print(f"refused: invalid spec: {e}", file=sys.stderr)
        return 2

    def progress(done, total, res):
        if not a.quiet:
            f = res["finbench"]
            print(f"[{done}/{total}] {f['template_id']} {f['world']} seed={res['seed']}: {res['outcome']} "
                  f"({res['execution']['termination']})")

    try:
        outcome = run(spec, policy, a.out, progress=progress)
    except RunRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    recorded = "unknown" if outcome.episodes_recorded is None else outcome.episodes_recorded
    print(f"run {outcome.run_dir.name}: {outcome.stop_reason}; {recorded}/{outcome.episodes_planned} "
          f"episodes persisted; bundle {outcome.run_dir}"
          + ("; summary.json written" if outcome.summary_written else " (INCOMPLETE: summary.json was not written)"))
    return 0 if outcome.stop_reason == "completed" and outcome.summary_written else 1


if __name__ == "__main__":
    sys.exit(main())
