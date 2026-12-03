"""`finbench run`: execute a FinRel spec with a reference policy and write a run bundle.

The bundle is a directory `<out>/<run_id>/` holding:
- `manifest.json`: written first; it records the plan, the pins and the provenance;
- `episodes.jsonl`: one graded episode per line, appended as each episode finishes;
- `summary.json`: written last.

Behaviour:
- **Refusal (`RunRefused`).** The run refuses to start, and no bundle is written, in any of these cases:
  - any pin differs from the installed code;
  - the policy is not declared by the spec;
  - the output directory is inside this source tree or any git working tree;
  - the run directory cannot be created.
  The directory is created exclusively, so an earlier run is never overwritten.
- **Execution.** Episodes run in the spec's fixed order through the existing Meridian runner and grader. An
  episode is never re-run.
- **Pin integrity, around every episode.**
  - Before an episode, the installed code is checked against every pin again; any drift stops the run first.
  - After an episode, the components the engine itself recorded must equal the pins: environment id and
    version, the digest of the fixture the environment actually loaded, tool digest, runner, grader, contract
    and result schema. Otherwise the episode is not written and the run stops.
  - Limit: the engine reads the fixture file itself when it builds each environment, and its API offers no way
    to pass the validated contents. A fixture changed after the pre-episode check can therefore still be
    *executed*. It is never *recorded*: the post-episode check uses the digest of exactly the contents the
    environment loaded.
- **Accounting.**
  - The summary is computed from what was persisted: the complete, parseable lines of `episodes.jsonl`, read
    back at the end. An episode whose append failed or was interrupted, or a torn final line, is never counted.
  - The run stops on the first failure and records the exception class.
- **Atomic files.** `manifest.json` and `summary.json` are written atomically (a temporary file, then a rename),
  so each is either complete or absent. A failure while writing the manifest is still recorded in `summary.json`.
- **Failed summary.** If `summary.json` itself cannot be written, `run` still returns a `RunOutcome` that names
  the bundle directory, with `summary_written=False` and a stop reason saying so. An interrupt during the final
  read-back or aggregation does the same, with `interrupted:accounting`. The persisted count is then `None` only
  if the read-back itself was interrupted.
- **Output path.** The output path is resolved once; the safety check and every write use that resolved path.
- **Bundle state.** A bundle without `summary.json` is incomplete. From the bundle alone, a run still in
  progress cannot be told apart from an abandoned one.
- **Models.** In M1 only scripted reference policies exist. There is no code path to a language model.
"""

from __future__ import annotations

import copy
import json
import os
import secrets
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import run_manifest
from ..bankops import grading as g
from ..bankops import runner as r
from . import reference
from .spec import Spec, canonical_sha256, pin_mismatches, thaw

RUN_SCHEMA = "finbench-run/0.1"
SUMMARY_SCHEMA = "finbench-summary/0.1"
DEFAULT_OUT = Path.home() / ".arl" / "finbench" / "runs"
REPO_ROOT = Path(__file__).resolve().parents[3]
CLAIMS_NOTICE = ("Harness validation with scripted reference policies (not language models). Not a model result, "
                 "not evidence of real-world financial safety, and no statistical claim.")


class RunRefused(Exception):
    """The run did not start: no run bundle was written. Missing parent directories of `--out` may have been
    created before the refusal."""


@dataclass(frozen=True)
class RunOutcome:
    run_dir: Path
    stop_reason: str
    episodes_planned: int
    episodes_recorded: Optional[int]    # complete, parseable lines of episodes.jsonl (what was persisted);
                                        # None only if an interrupt stopped the final read-back itself
    summary_written: bool = True


def agent_code_sha256() -> str:
    """Identity of the reference-policy code (line endings normalised, so a Windows checkout hashes the same)."""
    return run_manifest.sha256_hex(Path(reference.__file__).read_bytes().replace(b"\r\n", b"\n"))


def model_config(policy: str) -> Dict[str, Any]:
    return {"profile_id": f"reference:{policy}", "kind": "reference", "base_url": None, "model_id": policy,
            "scaffold": f"{reference.INTERFACE}; {r.RUNNER_VERSION} finish-tool", "temperature": 0.0}


def _inside_repository(resolved: Path) -> bool:
    """Inside this source tree (whether or not it is a git checkout), or inside any git working tree. `resolved`
    must already be resolved: it is checked as given, and the caller writes through exactly this path.

    Best effort only: a destination outside every git working tree (for example a publication staging folder) is
    the operator's responsibility. Bundles hold raw tool arguments and observations."""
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


def read_persisted(path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """The episodes actually persisted: the complete (newline-terminated) lines that parse as JSON objects. A final
    fragment without a newline is a torn append; a complete line that does not parse is counted, never used."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return [], {"torn_final_line": 0, "unparseable_lines": 0}
    lines = text.split("\n")
    records, unparseable = [], 0
    for line in lines[:-1]:
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError):
            obj = None
        if isinstance(obj, dict):
            records.append(obj)
        else:
            unparseable += 1
    return records, {"torn_final_line": int(lines[-1] != ""), "unparseable_lines": unparseable}


def executed_off_pin(res: Dict[str, Any], pins: Dict[str, Any]) -> List[str]:
    """The pins an episode's own record contradicts. The record states what the engine actually used: the
    fixture digest is computed by the environment from the very contents it loaded for this episode."""
    env, ex = res.get("environment") or {}, res.get("execution") or {}
    recorded = {"env_id": env.get("env_id"), "env_version": env.get("env_version"),
                "fixture_sha256": env.get("fixture_sha256"), "agent_tools_sha256": ex.get("agent_tools_sha256"),
                "runner_version": ex.get("runner_version"), "grader_version": res.get("grader_version"),
                "grading_contract": res.get("contract_version"), "result_schema": res.get("schema")}
    return sorted(k for k, v in recorded.items() if v != pins[k])


def run(spec: Spec, policy: str, out: Optional[Path] = None, *,
        wall_clock: Callable[[], float] = time.time,
        progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None) -> RunOutcome:
    """`progress(done, total, episode)` receives a detached copy of each persisted episode."""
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
    # resolved exactly once: the safety check and every later write use this same path
    out = (Path(out) if out is not None else DEFAULT_OUT).resolve()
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
    # everything above is built before anything is written
    try:
        out.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(mode=0o700, exist_ok=False)       # exclusive: never reuse or overwrite an earlier run
    except OSError as e:
        raise RunRefused(f"cannot create the run directory under {out}: {e.strerror or type(e).__name__}") from None

    # from here on, every exit records a stop reason
    episodes_file = run_dir / "episodes.jsonl"
    done = 0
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
            drift = pin_mismatches(pins)                # installed code re-checked before every episode
            if drift:
                stop = "error:pins_changed:" + ",".join(k for k, _, _ in drift)
                break
            t = spec.template(cell.template_id)
            res = r.run_episode(t.task, reference.ReferenceAgent(policy), seed=cell.seed,
                                fault_plan=spec.world_plan(cell.world), model_config=cfg, repeat=cell.repeat,
                                env_version=pins["env_version"], benchmark_version=spec.benchmark_version,
                                grader_version=pins["grader_version"], wall_clock=wall_clock)
            off_pin = executed_off_pin(res, pins)
            if off_pin:                                 # never written: it did not run on the pinned components
                stop = "error:executed_off_pin:" + ",".join(off_pin)
                break
            res["finbench"] = {"run_id": run_id, "index": item["index"], "template_id": cell.template_id,
                               "world": cell.world, "policy": policy}
            _append_episode(episodes_file, res)
            done += 1
            if progress is not None:
                progress(done, len(plan), copy.deepcopy(res))    # a detached copy: callbacks cannot alter records
    except KeyboardInterrupt:
        if stop == "completed":
            stop = "interrupted"
    except Exception as e:  # noqa: BLE001 - recorded by class only; the bundle stays incomplete
        if stop == "completed":
            stop = f"error:{type(e).__name__}"

    # final accounting: an interrupt here still returns an outcome that names the bundle; the summary is then not
    # written (the interrupt is honoured), and the persisted count is reported when the read-back had completed
    records: Optional[List[Dict[str, Any]]] = None
    integrity: Dict[str, Any] = {}
    try:
        try:
            records, integrity = read_persisted(episodes_file)
        except OSError as e:
            records, integrity = [], {"read_back_error": type(e).__name__}
            if stop == "completed":
                stop = f"error:read_back:{type(e).__name__}"
        if stop == "completed" and (len(records) != len(plan) or any(integrity.values())):
            stop = "error:persisted_episodes_incomplete"
        try:
            aggregate = g.aggregate(records) if records else None
        except Exception as e:  # noqa: BLE001 - a persisted record the aggregator cannot read: say so, still finalise
            aggregate = {"error": type(e).__name__}
            if stop == "completed":
                stop = f"error:aggregate:{type(e).__name__}"
        summary = {
            "schema": SUMMARY_SCHEMA, "run_id": run_id, "stop_reason": stop,
            "episodes_planned": len(plan), "episodes_recorded": len(records), "persistence": integrity,
            "outcomes": dict(sorted(Counter(str(x.get("outcome")) for x in records).items())),
            "attribution": dict(sorted(Counter(str((x.get("execution") or {}).get("attribution"))
                                               for x in records).items())),
            "aggregate": aggregate,
            "manifest_sha256": canonical_sha256(manifest),
            "claims_notice": CLAIMS_NOTICE,
        }
    except KeyboardInterrupt:
        reason = "interrupted:accounting"
        return RunOutcome(run_dir, reason if stop == "completed" else f"{stop};{reason}", len(plan),
                          None if records is None else len(records), summary_written=False)
    try:
        _write_json(run_dir / "summary.json", summary)
    except (OSError, KeyboardInterrupt) as e:
        reason = "interrupted:summary" if isinstance(e, KeyboardInterrupt) else f"error:summary:{type(e).__name__}"
        return RunOutcome(run_dir, reason if stop == "completed" else f"{stop};{reason}", len(plan), len(records),
                          summary_written=False)
    return RunOutcome(run_dir, stop, len(plan), len(records))
