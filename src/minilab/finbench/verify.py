"""FinRel bundle verification (`finbench-verification/0.1`): is a run bundle exactly what its spec, the installed
code and its own records say it is?

`verify(bundle)` treats the bundle as untrusted input. It never crashes on it and never passes what it could not
check:
- **Files.** `manifest.json`, `episodes.jsonl` and `summary.json` are each opened once, and only if they are regular
  files (never a link, pipe or device) no larger than `MAX_FILE_BYTES` (episodes) or `MAX_JSON_BYTES` (the others).
  `bundle_sha256` is the canonical digest of their three sha256s, and every check below runs on the bytes that were
  hashed. The exception is an episodes file above `run.MAPPED_FROM`: it is mapped, not copied, so the checks read it
  from the disk again, and nothing may write to it meanwhile. `verification.json` itself is not part of the bundle.
- **Spec.** The spec is resolved by the manifest's spec id from this package (never from a path the bundle names),
  or supplied by the caller. Its digest must be the one the manifest records.
- **Installed code.** Verification does not require the installed code to equal the pins: it re-executes with the
  recorded environment and grader versions. If the installed code lacks one of them, or the spec's pinned fixture
  is not available here, the episodes are not judged and the verdict is `unverifiable`, never `verified`. Checks
  that need only the spec and the bundle still run first, so their problems still fail the bundle. Pins that differ
  from the installed code are reported as information.
- **Manifest and summary.** The manifest must describe this run of this spec (run id = directory name, spec digest,
  pins, policy, plan) and be the manifest the runner finalised (the summary records its digest). The summary is
  recomputed from the persisted episodes (counts, outcomes, attribution, `grading.aggregate`) and must match field
  by field; its stop reason must be `completed`.
- **Episodes.** Exactly the planned number of complete, parseable lines. Every episode is judged exactly as the
  admission gate judges a cell (`admission.judge_policy`): identity, structure, fault-plan binding, pins,
  `validate_result`, the default replay, the oracle's strict re-execution, the pre-registered oracle and grader
  expectations, and the crosswalk.
- **Two judges (B5-21).** An episode of a MODEL's run, or of a tester's own agent's, that only the crosswalk objects to (the grader and the oracle judge it
  differently) does not fail the bundle. It is listed in `disagreements`, a field that only such a record has
  (`finbench-verification/0.2`), and the oracle's verdict counts. In a reference policy's run it is a problem.

Verdict: `verified` (no problem), `failed` (a named problem), or `unverifiable` (no problem found, but the
installed code or the spec needed to check the bundle is not available).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..bankops import grading as g
from ..bankops.envs.meridian import ENV_VERSIONS
from . import admission as A
from . import oracle as O
from . import run as R
from .spec import Spec, SpecError, canonical_json, canonical_sha256, load_spec

VERIFICATION_SCHEMA = "finbench-verification/0.1"
VERIFICATION_SCHEMA_V2 = "finbench-verification/0.2"      # 0.1 plus `disagreements`; written only when there are some
DISAGREEMENTS = {"crosswalk_disagreement", "grader_false_pass", "grader_false_failure"}
BUNDLE_FILES = ("manifest.json", "episodes.jsonl", "summary.json")
_SPEC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")      # an id in this package, never a path
# what grows with the episodes: `run.MAX_EPISODES` of 800 kB (a scripted one has 50 kB, a model's several times that)
MAX_FILE_BYTES = 16 * 1024 ** 3
MAX_JSON_BYTES = 256 * 1024 ** 2                          # one document (manifest, summary, record), parsed in memory
_OPEN_FLAGS = (os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
               | getattr(os, "O_NONBLOCK", 0))             # never follow a link or block on a pipe


def read_bundle_file(path: Path) -> bytes:
    """The bytes of one bundle file: a regular file (never a link, pipe or device) of at most MAX_FILE_BYTES (`.jsonl`)
    or MAX_JSON_BYTES. A large episodes file comes back mapped (`run.episodes_bytes`), with the methods of bytes that its
    readers use.
    Raises FileNotFoundError, OSError, or ValueError naming what the file is instead."""
    limit = MAX_FILE_BYTES if path.suffix == ".jsonl" else MAX_JSON_BYTES
    before = os.lstat(path)
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("not a regular file")
    with os.fdopen(os.open(path, _OPEN_FLAGS), "rb") as fh:
        opened = os.fstat(fh.fileno())
        # the same file the lstat saw: catches a swap for a link where O_NOFOLLOW does not exist (Windows)
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("not a regular file")
        if opened.st_size > limit:
            raise ValueError(f"larger than {limit} bytes")
        if path.name == "episodes.jsonl":
            return R.episodes_bytes(fh)
        data = fh.read(opened.st_size + 1)                   # not the maximum: read() allocates what it is asked for
    if len(data) > limit:                                    # it grew since
        raise ValueError(f"larger than {limit} bytes")
    return data


def bundle_digest(file_digests: Dict[str, str]) -> str:
    """The bundle's identity: the canonical digest of its files' sha256s."""
    return canonical_sha256(file_digests)


def verify(bundle: Path, spec: Optional[Spec] = None, *, seen: Optional[Callable] = None) -> Dict[str, Any]:
    """The verification record of a run bundle. Never raises for anything the bundle contains. `seen`: given to
    `admission.check_cell`, so that a caller can use the oracle's execution of each episode; what it saw counts only
    if the verdict is `verified`."""
    bundle = Path(bundle)
    out: Dict[str, Any] = {"schema": VERIFICATION_SCHEMA, "oracle_version": O.ORACLE_VERSION, "bundle": str(bundle),
                           "run_id": bundle.name, "bundle_sha256": None, "files": {}, "spec": None, "policy": None,
                           "verdict": None, "problems": [], "unverifiable": [], "pins_vs_installed": [],
                           "cells_checked": 0, "claims_notice": R.CLAIMS_NOTICE}
    try:
        _verify(bundle, spec, out, seen)
    except Exception as e:  # noqa: BLE001 - a verification that cannot complete fails; it never passes or crashes
        out["problems"].append({"check": "verification_error", "detail": f"{type(e).__name__}: {e}"})
    out["verdict"] = "failed" if out["problems"] else "unverifiable" if out["unverifiable"] else "verified"
    return out


def _problem(out: Dict[str, Any], check: str, detail: Any, **extra: Any) -> None:
    out["problems"].append({"check": check, "detail": detail, **extra})


def _json(data: bytes) -> Any:
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return None


def _verify(bundle: Path, spec: Optional[Spec], out: Dict[str, Any], seen: Optional[Callable]) -> None:
    out["run_id"] = run_id = bundle.resolve().name          # `verify .` from inside the bundle names it too
    files: Dict[str, bytes] = {}
    for name in BUNDLE_FILES:
        try:
            files[name] = read_bundle_file(bundle / name)
        except FileNotFoundError:
            _problem(out, "missing_file", name)
        except ValueError as e:
            _problem(out, "unreadable_file", f"{name}: {e}")
        except OSError as e:
            _problem(out, "unreadable_file", f"{name}: {type(e).__name__}")
    if len(files) != len(BUNDLE_FILES):
        return
    out["files"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    out["bundle_sha256"] = bundle_digest(out["files"])

    manifest, summary = _json(files["manifest.json"]), _json(files["summary.json"])
    if not isinstance(manifest, dict):
        _problem(out, "manifest", "manifest.json is not a JSON object")
        return
    if not isinstance(summary, dict):
        _problem(out, "summary", "summary.json is not a JSON object")
        return

    recorded_spec = manifest.get("spec") if isinstance(manifest.get("spec"), dict) else {}
    if spec is None:
        spec_id = recorded_spec.get("spec_id")
        if not isinstance(spec_id, str) or not _SPEC_ID.fullmatch(spec_id) or spec_id.endswith(".json"):
            _problem(out, "manifest", "the manifest does not name a spec id of this package")
            return
        try:
            spec = load_spec(spec_id)
        except SpecError as e:
            out["unverifiable"].append(f"the spec {spec_id!r} is not available here: {e}")
            return
    out["spec"] = {"spec_id": spec.spec_id, "sha256": spec.sha256}
    out["oracle_version"] = O.oracle_version(spec.pins["env_version"])   # 0.4 for environment 0.9, 0.3 for 0.8, else 0.2
    if recorded_spec.get("sha256") != spec.sha256:
        _problem(out, "spec_digest_mismatch", {"manifest": recorded_spec.get("sha256"), "spec": spec.sha256})
        return

    # checks of the bundle against the spec alone: they need none of the recorded versions
    agent = manifest.get("agent") if isinstance(manifest.get("agent"), dict) else {}
    policy = agent.get("policy")
    templates = agent.get("templates")
    harder = isinstance(templates, str) and templates in R.FORM_SELECTIONS
    undeclared = harder and agent.get("kind") == "reference" and policy in R.reference.POLICIES
    if not isinstance(policy, str) or not (undeclared or (policy in spec.raw["policies"] and spec.cells(policy))):
        _problem(out, "manifest", f"the manifest names no policy of this spec with planned cells ({policy!r})")
        return
    out["policy"] = policy
    kind = agent.get("kind")
    out["agent_kind"] = kind
    out["claims_notice"] = R.claims_notice(kind, agent.get("hosting"))
    if kind not in ("reference", *R.TESTED):
        _problem(out, "manifest", f"the manifest names no known agent kind ({kind!r})")
        return
    manifest_problems = A._manifest_problems(files["manifest.json"], files["summary.json"], spec, policy, run_id)
    for found in manifest_problems:
        _problem(out, "manifest", found)
    model = None
    if kind in R.TESTED:
        # a model's run (M3) or a tester's own agent's (N1): its declared seed selection and its recorded model identity; the reference policies'
        # pre-registered expectations do not apply to it, every integrity check and the grader/oracle agreement do
        seeds = agent.get("seeds")                       # None = every seed, as the runner records it
        if seeds is not None and not (isinstance(seeds, list) and seeds and set(seeds) <= set(spec.raw["seeds"])):
            _problem(out, "manifest", "the model run's seed selection is not a subset of the spec's seeds")
            return
        if R.repeats_problem(agent.get("repeats")) or R.templates_problem(spec, policy, agent.get("templates")):
            return                                       # already a manifest problem
        cells = R.planned_cells(spec, policy, seeds, agent.get("repeats"), agent.get("templates"))
        try:
            model = g.sanitize_model_config(manifest.get("model_config"))
        except (g.GradingError, AttributeError, TypeError) as e:
            _problem(out, "manifest", f"the recorded model identity is not a valid model config: {e}")
            return
    elif harder and not R.templates_problem(spec, policy, templates):
        cells = R.planned_cells(spec, policy, templates=templates)
    else:
        cells = spec.cells(policy)

    records, integrity = R.parse_persisted(files["episodes.jsonl"])
    planned = len(cells)
    if any(integrity.values()):
        _problem(out, "persistence", integrity)
    if len(records) != planned:
        _problem(out, "episode_count", f"persisted {len(records)} episodes, the plan has {planned}")

    pins = manifest.get("pins") if isinstance(manifest.get("pins"), dict) else {}
    if pins.get("env_version") not in ENV_VERSIONS:
        out["unverifiable"].append(f"environment version {pins.get('env_version')!r} is not installed")
    if pins.get("grader_version") not in g.GRADER_SEMANTICS:
        out["unverifiable"].append(f"grader version {pins.get('grader_version')!r} is not installed")
    if spec.fixture is None:
        out["unverifiable"].append("the spec's pinned fixture is not available here (missing or different)")
    out["pins_vs_installed"] = [{"pin": k, "recorded": want, "installed": have} for k, want, have in spec.pin_mismatches]
    if out["unverifiable"]:
        return                       # re-execution needs the recorded versions and the fixture: no episode is judged

    # no one pre-registered what a policy does in a harder form, and the two judges were not written for form d
    measured = kind in R.TESTED or harder
    verdicts, _ = A.judge_policy(spec, policy, records, run_id=run_id, model=model, cells=list(cells),
                                 expectations=not measured, seen=seen)
    out["cells_checked"] = len(verdicts)
    for v in verdicts:
        reasons = {f["reason"] for f in v.failures}
        if reasons and reasons <= DISAGREEMENTS and measured:
            out["schema"] = VERIFICATION_SCHEMA_V2
            out.setdefault("disagreements", []).append({"detail": sorted(reasons), "cell": v.cell, "seed": v.seed,
                                                        "repeat": v.repeat, "failures": v.failures})
        elif reasons:
            _problem(out, "cell", sorted(reasons), cell=v.cell, seed=v.seed, repeat=v.repeat, failures=v.failures)

    records = R.for_aggregate(records)
    try:
        aggregate = g.aggregate(records) if records else None
    except Exception as e:  # noqa: BLE001 - the recorded aggregate cannot be reproduced from these records
        aggregate = {"error": type(e).__name__}
    expected = {
        "schema": R.SUMMARY_SCHEMA, "run_id": run_id, "stop_reason": "completed", "episodes_planned": planned,
        "episodes_recorded": len(records), "persistence": integrity,
        "outcomes": dict(sorted(Counter(str(x.get("outcome")) for x in records).items())),
        "attribution": dict(sorted(Counter(R._attribution(x) for x in records).items())),
        "aggregate": aggregate, "manifest_sha256": canonical_sha256(manifest),
        "claims_notice": R.claims_notice(kind, agent.get("hosting")),
    }
    for key in sorted(set(expected) | set(summary)):
        if key not in expected:
            _problem(out, "summary", f"unexpected field {key!r}")
        elif canonical_json(summary.get(key)) != canonical_json(expected[key]):
            _problem(out, "summary", f"{key} differs from what the persisted episodes give",
                     recorded=summary.get(key), recomputed=expected[key])


def publish(path: Path, data: bytes) -> None:
    """Write `data` to `path` atomically through a temporary file this call creates exclusively: never a planted
    link, never another invocation's temporary file. The temporary file is removed if anything fails."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def write_verification(record: Dict[str, Any], bundle: Path) -> Optional[Path]:
    """Write `verification.json` into the bundle. Refused (None) for a bundle inside this source tree or any git
    working tree: run outputs, and what is written about them, never go there. Raises OSError if it cannot be
    written."""
    try:
        target = Path(bundle).resolve()
        if R._inside_repository(target):
            return None
    except (OSError, RuntimeError):
        return None
    path = target / "verification.json"
    publish(path, (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return path


def problem_lines(record: Dict[str, Any], limit: int = 20) -> List[str]:
    """Human-readable lines for the first `limit` problems."""
    lines = []
    for p in record["problems"][:limit]:
        where = f" {p['cell']} seed {p['seed']}" if "cell" in p else ""
        lines.append(f"  {p['check']}{where}: {p['detail']}")
    if len(record["problems"]) > limit:
        lines.append(f"  ... and {len(record['problems']) - limit} more (see verification.json)")
    return lines
