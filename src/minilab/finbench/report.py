"""FinRel result record (`finbench-record/0.1`): the metrics of one VERIFIED run bundle, written byte-deterministically.

`build_record(bundle)` refuses unless the bundle verifies now (`verify.verify`, run afresh, never trusted from an
earlier `verification.json`), and its bytes and the spec's digest are unchanged between verification and
reporting. It also refuses when the oracle's exposure classification disagrees with the grader's
`task_validity.fault_experiment` on any recorded episode, excluded ones included: that disagreement is a
verification problem, never silently resolved (plan C13).

A record is evidence for the bundle bytes its `bundle_sha256` names, not for whatever the directory holds later:
a consumer must check that digest against the bundle (`verify` prints it). A refused report does not remove a
record written earlier.

The record holds:
- identity: benchmark, spec digest, run id, `bundle_sha256`, the verification verdict, the agent (kind, policy,
  code digest);
- `normalised_episodes_sha256`: the digest of the persisted episodes with every run-specific field removed (run id,
  wall-clock timestamps, the code-file digests). Two runs of the same commit, spec and policy give the same value on
  every platform;
- the evidence grade and the claims notice, the spec's known limitations, and every metric block of `metrics`.

It contains no timestamp and no path, and is written with sorted keys: regenerating it from the same bundle gives
identical bytes.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import metrics as M
from . import taxonomy as TX
from . import run as R
from . import verify as V
from .spec import Spec, SpecError, canonical_sha256, load_spec, thaw

RECORD_SCHEMA = "finbench-record/0.1"


def normalised_episode(episode: Dict[str, Any]) -> Dict[str, Any]:
    """An episode without its run-specific fields: the run id, wall-clock timestamps and code-file digests (which
    depend on the checkout's line endings, not on what was executed)."""
    e = copy.deepcopy(episode)
    if isinstance(e.get("finbench"), dict):
        e["finbench"].pop("run_id", None)
    e.pop("code_sha256", None)
    for event in (e.get("trace") or {}).get("events", []):
        if isinstance(event, dict):
            event.pop("wall_utc", None)
    return e


def run_spend(bundle: Path, agent: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The spend input of `metrics.cost_block`: None for a run that is not hosted (a ledger planted in such a bundle
    is ignored); for a hosted run, its ledger's committed spend and the SHA-256 of the bytes read, or the reason it is
    unavailable. Never raises: the ledger is not a verified file, so it can null the cost but never refuse a record."""
    from .hosted import SpendLedger
    if agent.get("hosting") != "api":
        return None
    path = Path(bundle) / "spend.jsonl"
    try:
        before = path.read_bytes()
        usd = SpendLedger(path, 1e18, "run").committed_usd()
        if path.read_bytes() != before:
            return {"unavailable": "the spend ledger changed while it was read"}
    except FileNotFoundError:
        return {"unavailable": "a hosted run whose bundle has no spend ledger (spend.jsonl)"}
    except (OSError, ValueError) as e:
        return {"unavailable": f"the spend ledger could not be read ({type(e).__name__})"}
    return {"usd": usd, "ledger_sha256": hashlib.sha256(before).hexdigest()}


def build_record(bundle: Path, spec: Optional[Spec] = None, metrics_version: str = M.METRICS_VERSION,
                 weights_path: Optional[Path] = None) -> Tuple[Optional[Dict[str, Any]], List[str], Dict[str, Any]]:
    """-> (record or None, refusal reasons, verification). Never raises for anything the bundle contains.
    `metrics_version`: `finrel-metrics/0.1` (the default, what every published record holds),
    `finrel-metrics/0.2` (generator-template clusters and the headline block) or `finrel-metrics/0.3` (0.2 plus the
    severity block, family-clustered intervals and cost; `weights_path` overrides the shipped placeholder weights)."""
    if metrics_version not in M.METRICS_VERSIONS:            # a caller's error, not something in the bundle
        raise ValueError(f"unknown metrics version {metrics_version!r} (known: {', '.join(M.METRICS_VERSIONS)})")
    taxonomy = weights = None
    if metrics_version == M.METRICS_V3:                      # the caller's files: a bad one is a caller's error
        taxonomy = TX.load_taxonomy()
        weights = TX.load_weights(taxonomy, weights_path)
    bundle = Path(bundle)
    verification = V.verify(bundle, spec)
    if verification["verdict"] != "verified":
        return None, [f"the bundle is {verification['verdict']}, not verified"], verification
    try:
        files = {name: V.read_bundle_file(bundle / name) for name in V.BUNDLE_FILES}
    except (OSError, ValueError) as e:
        return None, [f"the bundle became unreadable after verification ({type(e).__name__})"], verification
    if {n: hashlib.sha256(d).hexdigest() for n, d in files.items()} != verification["files"]:
        return None, ["the bundle changed between verification and reporting"], verification
    manifest = json.loads(files["manifest.json"].decode("utf-8"))
    if spec is None:
        try:
            spec = load_spec(manifest["spec"]["spec_id"])    # verified above: the id names a spec of this package
        except SpecError as e:
            return None, [f"the spec is no longer available ({e})"], verification
    if spec.sha256 != verification["spec"]["sha256"]:        # the spec file changed since verification read it
        return None, ["the spec changed between verification and reporting"], verification
    records, _ = R.parse_persisted(files["episodes.jsonl"])
    try:
        facts = [M.episode_facts(r, spec) for r in records]
        spend = run_spend(bundle, manifest["agent"]) if metrics_version == M.METRICS_V3 else None
        metrics = M.compute(facts, spec, metrics_version, taxonomy=taxonomy, weights=weights, spend=spend)
    except Exception as e:  # noqa: BLE001 - verified episodes should never fail here; if one does, no record
        return None, [f"metrics could not be computed ({type(e).__name__}: {e})"], verification
    if metrics["exposure_agreement"]["disagree"]:
        return None, ["the oracle's exposure disagrees with the grader's fault_experiment on "
                      f"{len(metrics['exposure_agreement']['disagree'])} episode(s)"], verification
    record = {
        "schema": RECORD_SCHEMA,
        "benchmark": thaw(spec.raw["benchmark"]), "benchmark_version": spec.benchmark_version,
        "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256, "status": spec.status},
        # a model's run is pilot evidence about that model on this setup; a reference run validates the harness
        "evidence_grade": "pilot" if manifest["agent"].get("kind") == "model" else spec.raw["evidence_grade"],
        "claims_notice": R.manifest_claims_notice(manifest),
        "run_id": verification["run_id"],
        "bundle_sha256": verification["bundle_sha256"],
        "verification": {"schema": verification["schema"], "verdict": verification["verdict"],
                         "oracle_version": verification["oracle_version"],
                         "cells_checked": verification["cells_checked"],
                         "pins_vs_installed": verification["pins_vs_installed"]},
        "agent": _agent_identity(manifest["agent"]),
        "pins": manifest["pins"],
        "normalised_episodes_sha256": canonical_sha256([normalised_episode(r) for r in records]),
        "known_limitations": thaw(spec.raw["known_limitations"]),
        **metrics,
    }
    return record, [], verification


SERVER_FIELDS = ("available", "build_info", "model_ftype", "n_ctx", "total_slots", "chat_template_sha256",
                 "default_sampling")


def _agent_identity(agent: Dict[str, Any]) -> Dict[str, Any]:
    """The agent as the record states it. A model's: its id, adapter version, seed selection, sampling and the
    server's own description, without the server's local file path (a record contains no path)."""
    out = {k: agent.get(k) for k in ("kind", "policy", "role", "interface", "code_sha256")}
    if agent.get("kind") == "model":
        server = agent.get("server") if isinstance(agent.get("server"), dict) else {}
        out.update({k: agent.get(k) for k in ("model_id", "adapter_version", "seeds", "sampling")},
                   server={k: server[k] for k in SERVER_FIELDS if k in server})
        if agent.get("hosting") == "api":
            # a hosted model: the provider, the profile (prices included) and the budget, so a reader knows which
            # endpoint answered; the credential is recorded only as the name of its environment variable
            out.update({k: agent.get(k) for k in ("hosting", "provider", "profile", "budget")})
    return out


def record_bytes(record: Dict[str, Any]) -> bytes:
    """The record's exact bytes: sorted keys, two-space indent, LF, UTF-8."""
    return (json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def write_record(record: Dict[str, Any], bundle: Path) -> Optional[Path]:
    """Write `record.json` into the bundle, through a temporary file created exclusively (`verify.publish`).
    Refused (None) inside this source tree or any git working tree. Raises OSError if it cannot be written."""
    try:
        target = Path(bundle).resolve()
        if R._inside_repository(target):
            return None
    except (OSError, RuntimeError):
        return None
    path = target / "record.json"
    V.publish(path, record_bytes(record))
    return path
