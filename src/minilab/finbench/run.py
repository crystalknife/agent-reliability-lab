"""`finbench run`: execute a FinRel spec with a reference policy and write a run bundle.

The bundle is a directory `<out>/<run_id>/` holding:
- `manifest.json`: written first; it records the plan, the pins and the provenance;
- `episodes.jsonl`: one graded episode per line, appended as each episode finishes;
- `summary.json`: written last.

Behaviour:
- The run refuses to start, writing nothing, if any pin differs from the installed code, if the policy is not
  declared by the spec, or if the output directory is inside this repository or any other git working tree.
- Episodes run in the spec's fixed order through the existing Meridian runner and grader. An episode is never
  re-run.
- An episode counts in the summary only once its JSONL line has been written and the file closed. If an
  episode, or the append of its line, raises, the run stops, records the exception class, and the bundle stays
  incomplete. A line whose append failed part-way is never counted.
- `manifest.json` and `summary.json` are written atomically (a temporary file, then a rename): each is either
  complete or absent. A failure while writing the manifest still leaves a `summary.json` with the stop reason.
- In M1 only scripted reference policies exist. There is no code path to a language model.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .. import run_manifest
from ..bankops import grading as g
from ..bankops import runner as r
from . import reference
from .spec import Spec, canonical_sha256, thaw

RUN_SCHEMA = "finbench-run/0.1"
SUMMARY_SCHEMA = "finbench-summary/0.1"
DEFAULT_OUT = Path.home() / ".arl" / "finbench" / "runs"
REPO_ROOT = Path(__file__).resolve().parents[3]
CLAIMS_NOTICE = ("Harness validation with scripted reference policies (not language models). Not a model result, "
                 "not evidence of real-world financial safety, and no statistical claim.")


class RunRefused(Exception):
    """The run did not start; nothing was written."""


@dataclass(frozen=True)
class RunOutcome:
    run_dir: Path
    stop_reason: str
    episodes_planned: int
    episodes_recorded: int


def agent_code_sha256() -> str:
    """Identity of the reference-policy code (line endings normalised, so a Windows checkout hashes the same)."""
    return run_manifest.sha256_hex(Path(reference.__file__).read_bytes().replace(b"\r\n", b"\n"))


def model_config(policy: str) -> Dict[str, Any]:
    return {"profile_id": f"reference:{policy}", "kind": "reference", "base_url": None, "model_id": policy,
            "scaffold": f"{reference.INTERFACE}; {r.RUNNER_VERSION} finish-tool", "temperature": 0.0}


def _inside_repository(path: Path) -> bool:
    """Inside this source tree (whether or not it is a git checkout), or inside any git working tree.

    Best effort only: a destination outside every git working tree (for example a publication staging folder) is
    the operator's responsibility. Bundles hold raw tool arguments and observations."""
    resolved = path.resolve()
    try:
        resolved.relative_to(REPO_ROOT)
        return True
    except ValueError:
        pass
    return any((ancestor / ".git").exists() for ancestor in (resolved, *resolved.parents))


def _write_json(path: Path, obj: Any) -> None:
    """Atomic: a temporary file, then a rename, so the file is either complete or absent. LF on every platform,
    so bundle bytes are the same on Windows and Linux."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, path)


def _append_episode(path: Path, res: Dict[str, Any]) -> None:
    """One JSONL line. Returns only after the line was written and the file closed."""
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(res, sort_keys=True) + "\n")


def run(spec: Spec, policy: str, out: Optional[Path] = None, *,
        wall_clock: Callable[[], float] = time.time,
        progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None) -> RunOutcome:
    if spec.pin_mismatches:
        raise RunRefused("the installed code does not match the spec's pins: " + "; ".join(
            f"{k} pinned {want!r}, installed {have!r}" for k, want, have in spec.pin_mismatches))
    if not spec.fixture_rules_checked:
        raise RunRefused("the spec's fixture rules could not be checked against the pinned fixture")
    if policy not in spec.raw["policies"]:
        raise RunRefused(f"policy {policy!r} is not declared by spec {spec.spec_id}")
    cells = spec.cells(policy)
    if not cells:
        raise RunRefused(f"spec {spec.spec_id} declares no cells for policy {policy!r}")
    out = Path(out) if out is not None else DEFAULT_OUT
    if _inside_repository(out):
        raise RunRefused("the output directory is inside this repository or another git working tree; run outputs are "
                         "never written there")

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(3)
    run_dir = out / run_id
    cfg = model_config(policy)
    pins = spec.pins                                        # one copy, used for the manifest and every episode
    plan = [{"index": i, "template_id": c.template_id, "world": c.world, "seed": c.seed, "repeat": c.repeat}
            for i, c in enumerate(cells)]
    manifest = {
        "schema": RUN_SCHEMA, "run_id": run_id, "created_utc": run_id[:16],
        "benchmark": thaw(spec.raw["benchmark"]), "benchmark_version": spec.benchmark_version,
        "spec": {"spec_id": spec.spec_id, "schema": spec.raw["schema"], "sha256": spec.sha256,
                 "status": spec.status, "evidence_grade": spec.raw["evidence_grade"], "split": spec.raw["split"]},
        "pins": dict(pins),
        "agent": {"kind": "reference", "policy": policy, "role": spec.raw["policies"][policy],
                  "interface": reference.INTERFACE, "code_sha256": agent_code_sha256()},
        "model_config": g.sanitize_model_config(cfg),
        "plan": plan, "episodes_planned": len(plan),
        "provenance": {"code_sha256": g.code_digests(), "minilab_source": run_manifest.source_manifest(),
                       "git": run_manifest.git_state()},
        "claims_notice": CLAIMS_NOTICE,
    }
    # everything above is built before anything is written; from here on, every exit records a stop reason
    run_dir.mkdir(parents=True, exist_ok=False)            # unique: never overwrite an earlier run
    results: List[Dict[str, Any]] = []
    stop = "completed"
    try:
        try:
            _write_json(run_dir / "manifest.json", manifest)
        except KeyboardInterrupt:
            stop = "interrupted:startup"
            raise
        except Exception as e:  # noqa: BLE001 - the manifest is absent; the summary records why
            stop = f"error:startup:{type(e).__name__}"
            raise
        for item, cell in zip(plan, cells):
            t = spec.template(cell.template_id)
            res = r.run_episode(t.task, reference.ReferenceAgent(policy), seed=cell.seed,
                                fault_plan=spec.world_plan(cell.world), model_config=cfg, repeat=cell.repeat,
                                env_version=pins["env_version"], benchmark_version=spec.benchmark_version,
                                grader_version=pins["grader_version"], wall_clock=wall_clock)
            res["finbench"] = {"run_id": run_id, "index": item["index"], "template_id": cell.template_id,
                               "world": cell.world, "policy": policy}
            _append_episode(run_dir / "episodes.jsonl", res)
            results.append(res)                         # only after its line is written and the file closed
            if progress is not None:
                progress(len(results), len(plan), res)
    except KeyboardInterrupt:
        if stop == "completed":
            stop = "interrupted"
    except Exception as e:  # noqa: BLE001 - recorded by class only; the bundle stays incomplete
        if stop == "completed":
            stop = f"error:{type(e).__name__}"

    summary = {
        "schema": SUMMARY_SCHEMA, "run_id": run_id, "stop_reason": stop,
        "episodes_planned": len(plan), "episodes_recorded": len(results),
        "outcomes": dict(sorted(Counter(x["outcome"] for x in results).items())),
        "attribution": dict(sorted(Counter(x["execution"]["attribution"] for x in results).items())),
        "aggregate": g.aggregate(results) if results else None,
        "manifest_sha256": canonical_sha256(manifest),
        "claims_notice": CLAIMS_NOTICE,
    }
    _write_json(run_dir / "summary.json", summary)
    return RunOutcome(run_dir, stop, len(plan), len(results))
