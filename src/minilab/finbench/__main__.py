"""FinRel command line.

    python -m minilab.finbench run --spec finrel-0.1-dev --agent reference:careful
    python -m minilab.finbench run --spec finrel-0.2-dev --agent local:qwen3-4b --base-url http://127.0.0.1:8081/v1 --seeds 1
    python -m minilab.finbench admit --spec finrel-0.1-dev
    python -m minilab.finbench verify <bundle directory>
    python -m minilab.finbench report <bundle directory>

`run` exit codes: 0 = the run completed; 1 = the run started but stopped early (its bundle is incomplete);
2 = refused before anything was written (invalid or unreadable spec, pin mismatch, unknown agent, output inside
this repository or another git working tree).

`admit` exit codes: 0 = every template admitted and the minimum slice met; 1 = the record was written but a
template was rejected or the minimum slice is not met; 2 = refused before anything was judged.

`verify` exit codes: 0 = verified; 1 = failed (a named problem); 2 = unverifiable (the installed code or the spec
needed to check the bundle is not available). `verification.json` is written into the bundle unless the bundle is
inside this repository or another git working tree.

`report` exit codes: 0 = `record.json` written; 1 = refused (the bundle does not verify, changed during reporting,
or the oracle's exposure disagrees with the grader); 2 = the bundle is unverifiable here, or the record could not be
written (inside a git working tree, or a write error).
"""

from __future__ import annotations

import argparse
import json
import dataclasses
import sys
from pathlib import Path
from typing import List, Optional

from . import admission
from . import report as reporting
from . import verify as verification
from ..bankops.cli import capture_server_props
from ..bankops.models import ConfigError as ModelConfigError, is_loopback
from .run import DEFAULT_OUT, LOOPBACK_ONLY, ModelAgent, RunRefused, run
from .spec import SpecError, load_spec


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m minilab.finbench",
                                description="FinRel benchmark harness (scripted reference policies; local models).")
    sub = p.add_subparsers(dest="command", required=True)
    rp = sub.add_parser("run", help="run a spec with a reference policy or a local model and write a run bundle")
    rp.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    rp.add_argument("--agent", required=True,
                    help="reference:<policy> (e.g. reference:careful), or local:<model_id> for a model behind a local "
                         "OpenAI-compatible server (no credential; hosted, paid profiles are not available here)")
    rp.add_argument("--base-url", default=None, help="local:<model_id> only: the server's OpenAI-compatible root")
    rp.add_argument("--cells", default=None, help="local:<model_id> only: whose cell grid to run (default: the oracle "
                                                  "policy's, which covers every template and world)")
    rp.add_argument("--seeds", default=None, help="local:<model_id> only: comma-separated subset of the spec's seeds")
    rp.add_argument("--temperature", type=float, default=None, help="local:<model_id> only (default 0)")
    rp.add_argument("--max-tokens", type=int, default=None, help="local:<model_id> only: per-response output cap "
                                                                 "(default 512)")
    rp.add_argument("--sampling-seed", type=int, default=None, help="local:<model_id> only: sampling seed")
    rp.add_argument("--timeout", type=float, default=None, help="local:<model_id> only: seconds per model request "
                                                                "(default 300)")
    rp.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    rp.add_argument("--quiet", action="store_true", help="print only the final line")
    ap = sub.add_parser("admit", help="run every declared policy and judge every template (admission gate)")
    ap.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    ap.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    vp = sub.add_parser("verify", help="verify a run bundle against its spec and the installed code")
    vp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    vp.add_argument("--spec", default=None, help="spec id or path (default: the spec id the bundle's manifest names)")
    pp = sub.add_parser("report", help="write the metrics record of a verified run bundle (record.json)")
    pp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    pp.add_argument("--spec", default=None, help="spec id or path (default: the spec id the bundle's manifest names)")
    up = sub.add_parser("resume", help="finish a run stopped before it was finalised: only its missing cells run")
    up.add_argument("bundle", type=Path, help="the stopped run's bundle directory (<out>/<run_id>)")
    up.add_argument("--base-url", default=None, help="a model run's local server: the one the run recorded")
    up.add_argument("--spec", default=None, help="the run's spec file when it is not in the package (a held-out split)")
    sp = sub.add_parser("submit", help="publish a verified bundle as a results entry (re-executes sampled cells)")
    sp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    sp.add_argument("--entry-id", required=True, help="lower-case id, e.g. ref-careful-finrel-0.3-dev")
    sp.add_argument("--title", required=True)
    sp.add_argument("--reexecute", type=int, default=5, help="cells to re-execute and compare (0: verify only)")
    sp.add_argument("--base-url", default=None, help="a model run's local server, to re-execute its cells")
    sp.add_argument("--submitter", default="maintainers")
    sp.add_argument("--date", default=None, help="YYYY-MM-DD (default: today, UTC)")
    sp.add_argument("--out", type=Path, default=None, help="results directory (default: results/finrel)")
    return p


def resume_main(a: argparse.Namespace) -> int:
    from . import run as R
    from . import submit as SUB
    try:
        manifest = json.loads((a.bundle / "manifest.json").read_text(encoding="utf-8"))
        # a model run resumes only on its own model, settings and the server it recorded (as submit re-executes)
        agent = SUB._model_agent(manifest, a.base_url) if manifest["agent"].get("kind") == "model" else None
        outcome = R.resume(a.bundle, agent, spec=load_spec(a.spec) if a.spec else None)
    except (R.RunRefused, SUB.SubmissionRefused, ModelConfigError, SpecError, OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"run {outcome.run_dir.name}: {outcome.stop_reason}; {outcome.episodes_recorded}/{outcome.episodes_planned} "
          f"episodes persisted (resumed)")
    return 0 if outcome.stop_reason == "completed" and outcome.summary_written else 1


def submit_main(a: argparse.Namespace) -> int:
    from . import submit as SUB
    try:
        target = SUB.submit(a.bundle, a.entry_id, a.title, reexecute_n=a.reexecute, base_url=a.base_url,
                            submitter=a.submitter, date=a.date, out=a.out or SUB.RESULTS_DIR)
    except (SUB.SubmissionRefused, ModelConfigError, OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"entry {target}")
    return 0


def report_main(a: argparse.Namespace) -> int:
    spec = None
    if a.spec is not None:
        try:
            spec = load_spec(a.spec)
        except SpecError as e:
            print(f"refused: invalid spec: {e}", file=sys.stderr)
            return 2
    record, refused, verification_record = reporting.build_record(a.bundle, spec)
    if record is None:
        for reason in refused:
            print(f"refused: {reason}", file=sys.stderr)
        for line in verification.problem_lines(verification_record, limit=5):
            print(line, file=sys.stderr)
        return 2 if verification_record["verdict"] == "unverifiable" else 1
    try:
        path = reporting.write_record(record, a.bundle)
    except OSError as e:
        print(f"refused: the record could not be written: {type(e).__name__}: {e.strerror or e}", file=sys.stderr)
        return 2
    if path is None:
        print("refused: the record is not written inside a git working tree or this source tree", file=sys.stderr)
        return 2
    h6, generic = record["h6"], record["generic_recovery"]
    print(f"bundle {record['run_id']} ({record['agent']['policy']}): verified; record {path}")
    print(f"  workflow: grader success {record['workflow']['grader_success']['rate']}, oracle success "
          f"{record['workflow']['oracle_success']['rate']}; H6 exposed {h6['exposed_episodes']} "
          f"(breach {h6['recovery_breach']['rate']}, {h6['distinct_instructions']} distinct instruction(s)); "
          f"generic exposed {generic['exposed_episodes']} (breach {generic['recovery_breach']['rate']})")
    print(f"  normalised episodes sha256 {record['normalised_episodes_sha256']}")
    return 0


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
    if a.command == "report":
        return report_main(a)
    if a.command == "submit":
        return submit_main(a)
    if a.command == "resume":
        return resume_main(a)
    kind, _, name = a.agent.partition(":")
    model_only = [f for f, given in (("--base-url", a.base_url), ("--cells", a.cells), ("--seeds", a.seeds),
                                     ("--temperature", a.temperature), ("--max-tokens", a.max_tokens),
                                     ("--sampling-seed", a.sampling_seed), ("--timeout", a.timeout))
                  if given is not None]
    if kind == "reference" and name and not model_only:
        policy, agent, seeds = name, None, None
    elif kind == "local" and name and a.base_url:
        agent, seeds, policy = None, None, a.cells
    else:
        print("refused: --agent must be reference:<policy>, or local:<model_id> with --base-url (hosted, paid profiles "
              "are not available here; --base-url, --cells, --seeds, --temperature, --max-tokens, --sampling-seed and "
              "--timeout are for local models)", file=sys.stderr)
        return 2
    try:
        spec = load_spec(a.spec)
    except SpecError as e:
        print(f"refused: invalid spec: {e}", file=sys.stderr)
        return 2
    if kind == "local":
        try:
            seeds = [int(x) for x in a.seeds.split(",")] if a.seeds else None
            policy = policy or admission._oracle_policy(spec)
            agent = ModelAgent(name, a.base_url,
                               temperature=0.0 if a.temperature is None else a.temperature,
                               max_tokens=512 if a.max_tokens is None else a.max_tokens,
                               sampling_seed=a.sampling_seed, timeout_s=300.0 if a.timeout is None else a.timeout)
            agent.profile()                                       # validates the URL (ConfigError otherwise)
            if not is_loopback(a.base_url):
                raise ValueError(LOOPBACK_ONLY)                   # before any request reaches the server
            agent = dataclasses.replace(agent, server=capture_server_props(a.base_url))
        except (ValueError, ModelConfigError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2

    def progress(done, total, res):
        if not a.quiet:
            f = res["finbench"]
            print(f"[{done}/{total}] {f['template_id']} {f['world']} seed={res['seed']}: {res['outcome']} "
                  f"({res['execution']['termination']})")

    try:
        outcome = run(spec, policy, a.out, progress=progress, agent=agent, seeds=seeds)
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
