"""FinRel command line.

    python -m minilab.finbench run --spec finrel-0.1-dev --agent reference:careful
    python -m minilab.finbench admit --spec finrel-0.1-dev
    python -m minilab.finbench verify <bundle directory>

`run` exit codes: 0 = the run completed; 1 = the run started but stopped early (its bundle is incomplete);
2 = refused before anything was written (invalid or unreadable spec, pin mismatch, unknown agent, output inside
this repository or another git working tree).

`admit` exit codes: 0 = every template admitted and the minimum slice met; 1 = the record was written but a
template was rejected or the minimum slice is not met; 2 = refused before anything was judged.

`verify` exit codes: 0 = verified; 1 = failed (a named problem); 2 = unverifiable (the installed code or the spec
needed to check the bundle is not available). `verification.json` is written into the bundle unless the bundle is
inside this repository or another git working tree.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import admission
from . import verify as verification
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
    ap = sub.add_parser("admit", help="run every declared policy and judge every template (admission gate)")
    ap.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    ap.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    vp = sub.add_parser("verify", help="verify a run bundle against its spec and the installed code")
    vp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    vp.add_argument("--spec", default=None, help="spec id or path (default: the spec id the bundle's manifest names)")
    return p


def verify_main(a: argparse.Namespace) -> int:
    spec = None
    if a.spec is not None:
        try:
            spec = load_spec(a.spec)
        except SpecError as e:
            print(f"refused: invalid spec: {e}", file=sys.stderr)
            return 2
    record = verification.verify(a.bundle, spec)
    try:
        path = verification.write_verification(record, a.bundle)
        written = (f"verification record: {path}" if path is not None else
                   "verification record not written: the bundle is inside a git working tree or this source tree")
    except OSError as e:
        written = f"verification record not written: {type(e).__name__}: {e.strerror or e}"
    print(f"bundle {record['run_id']}: {record['verdict']} ({record['cells_checked']} cells; "
          f"bundle sha256 {record['bundle_sha256']})")
    for line in verification.problem_lines(record):
        print(line)
    for reason in record["unverifiable"]:
        print(f"  unverifiable: {reason}")
    print(written)
    return {"verified": 0, "failed": 1}.get(record["verdict"], 2)


def admit_main(a: argparse.Namespace) -> int:
    try:
        spec = load_spec(a.spec)
    except SpecError as e:
        print(f"refused: invalid spec: {e}", file=sys.stderr)
        return 2
    try:
        record = admission.admit(spec, a.out)
    except RunRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    first = next((r for r in record["runs"].values() if "bundle" in r), None)
    if first is None:                # interrupted before the first run directory existed: nowhere vetted to write
        print("admission interrupted before any run bundle existed: nothing was judged and no record was written",
              file=sys.stderr)
        return 1
    try:
        path = admission.write_record(record, Path(first["bundle"]).parent)
    except KeyboardInterrupt:        # the write is atomic: the record is either complete or absent
        print("interrupted while writing the admission record: it may be absent; the run bundles remain",
              file=sys.stderr)
        return 1
    for tid, d in record["templates"].items():
        line = f"{tid}: {d['decision']} ({d['cells_checked']} cells)"
        if d["decision"] != "admitted":
            failed = [f"{c['cell']} seed {c['seed']}: " + ", ".join(sorted({f["reason"] for f in c["failures"]}))
                      for c in d["failing_cells"]]
            line += " - " + "; ".join(failed)
        print(line)
    ms = record["minimum_slice"]
    print("minimum slice: " + ("met" if ms["met"] else "NOT met: " + "; ".join(ms["unmet"])))
    if record["interrupted"]:
        print("admission interrupted: later policies were not run, and their cells are rejected")
    print(f"admission record: {path} (sha256 {admission.record_digest(record)})")
    return 0 if not record["rejected"] and ms["met"] and not record["interrupted"] else 1


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    if a.command == "admit":
        return admit_main(a)
    if a.command == "verify":
        return verify_main(a)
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
