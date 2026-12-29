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
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import horizon as H
from . import metrics as M
from . import oracle as O
from . import taxonomy as TX
from . import run as R
from . import verify as V
from .spec import Spec, SpecError, canonical_json, load_spec, thaw

RECORD_SCHEMA = "finbench-record/0.1"
# finrel-metrics/0.3 plus the horizon block (B3). Assembled here, not in metrics.compute, so the released versions'
# code path is untouched; the block needs baseline times from outside the bundle
HORIZON_METRICS = "finrel-metrics/0.4"
RESULTS_METRICS = "finrel-metrics/0.5"                  # 0.4 plus the three results (`metrics.results_block`)
REPORT_VERSIONS = M.METRICS_VERSIONS + (HORIZON_METRICS, RESULTS_METRICS)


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


SPEND_OPS = ("reserve", "settle")
TORN_OP = re.compile(rb'"op":\s*"(reserve|settle)"')    # the operation a torn runner write names, if it got that far
TORN_WRITES = {   # why a skipped torn write leaves the cost incomplete, by the operation torn
    "reserve": "reservation write(s): the process died before sending, so no spend is missing",
    "settle": "settlement write(s): the worst-case reservation is still counted, usually an over-statement",
    None: "write(s) whose operation cannot be read: a reservation (no spend missing) or a settlement (its worst-case "
          "reservation still counted)",
}


def parse_spend_ledger(data: bytes) -> Tuple[float, List[Optional[str]]]:
    """(committed spend, the operation of each torn fragment skipped: reserve, settle or None when it cannot be read)
    of a spend ledger's bytes: the spend is the settled amount, else the
    open reservation, per request id, as `hosted.SpendLedger` counts a well-formed ledger. A final line without its
    newline is a write in progress and is not counted, as the runner does. A torn fragment is what a crash and resume
    leave (`SpendLedger._append` terminates the torn write before its next entry): a complete, non-empty line that
    starts with `{` and is not UTF-8 JSON, with a well-formed entry on a later line. The runner skips it, so the
    spend is then incomplete (see `TORN_WRITES`). Strict otherwise: any other complete line that is not a JSON object with a non-empty
    string `id`, an `op` of reserve or settle and a finite, non-negative number `usd`, or a repeated (id, op), raises
    ValueError."""
    lines = data.split(b"\n")
    slots: Dict[str, Dict[str, float]] = {}
    pending: List[int] = []                            # torn fragments not yet followed by a well-formed entry
    torn: List[Optional[str]] = []
    for n, line in enumerate(lines[:-1], start=1):
        try:
            e = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            if not line.startswith(b"{"):
                raise ValueError(f"line {n} is not JSON") from None
            pending.append(n)
            continue
        usd = e.get("usd") if isinstance(e, dict) else None
        if not (isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"]
                and isinstance(e.get("op"), str) and e["op"] in SPEND_OPS
                and isinstance(usd, (int, float)) and not isinstance(usd, bool) and math.isfinite(usd) and usd >= 0):
            raise ValueError(f"line {n} is not a spend entry")
        slot = slots.setdefault(e["id"], {})
        if e["op"] in slot:                            # !r: an id can hold an unpaired surrogate, which UTF-8 cannot
            raise ValueError(f"line {n} repeats {e['op']} of {e['id']!r}")
        slot[e["op"]] = float(usd)
        for t in pending:
            op = TORN_OP.search(lines[t - 1])
            torn.append(op.group(1).decode() if op else None)
        pending = []
    if pending:
        raise ValueError(f"line {pending[0]} is not JSON (no entry follows it, so it is not a torn write)")
    return math.fsum(s.get("settle", s.get("reserve", 0.0)) for s in slots.values()), torn


def run_spend(bundle: Path, agent: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The spend input of `metrics.cost_block`: unavailable for a tester's own agent; None for a run that is not hosted (a ledger planted in such a bundle
    is ignored); for a hosted run, the committed spend and SHA-256 of ONE bounded read of its ledger (a regular file
    of at most `verify.MAX_FILE_BYTES`, read once, hashed and parsed from the same buffer), with `incomplete` (the
    reason, naming each torn write) when the ledger has torn fragments the runner skipped, or the reason it is unavailable. Never raises: the
    ledger is not a verified file, so it can null the cost but never refuse a record."""
    if agent.get("kind") == "own":
        return {"unavailable": "the tester's own program pays for its model: that spend is not seen here"}
    if agent.get("hosting") != "api":
        return None
    try:
        data = V.read_bundle_file(Path(bundle) / "spend.jsonl")
    except FileNotFoundError:
        return {"unavailable": "a hosted run whose bundle has no spend ledger (spend.jsonl)"}
    except ValueError as e:
        return {"unavailable": f"the spend ledger is unusable: {e}"}
    except OSError as e:
        return {"unavailable": f"the spend ledger could not be read ({type(e).__name__})"}
    try:
        usd, torn = parse_spend_ledger(data)
    except ValueError as e:
        return {"unavailable": f"the spend ledger is malformed: {e}"}
    except OverflowError:                              # finite amounts whose total is not
        return {"unavailable": "the spend ledger's total overflows"}
    out = {"usd": usd, "ledger_sha256": hashlib.sha256(data).hexdigest()}
    if torn:
        parts = [f"{torn.count(op)} torn {why}" for op, why in TORN_WRITES.items() if op in torn]
        out["incomplete"] = ("the spend ledger has torn writes the runner skipped after a crash and resume ("
                             + "; ".join(parts) + ")")
    return out


def _list_sha256(items: Iterable[Any]) -> str:
    """`canonical_sha256` of the list of the items, which are never held together."""
    digest = hashlib.sha256(b"[")
    for i, item in enumerate(items):
        digest.update((b"," if i else b"") + canonical_json(item).encode("utf-8"))
    digest.update(b"]")
    return digest.hexdigest()


def load_verified(bundle: Path, spec: Optional[Spec], seen: Any
                  ) -> Tuple[Optional[Dict[str, bytes]], Optional[Spec], str, Dict[str, Any]]:
    """-> (the files of a bundle that verifies now, or None; its spec; why not; the verification). The bytes returned
    are the verified ones, and `seen` (`verify.verify`) saw each of their episodes."""
    verification = V.verify(bundle, spec, seen=seen)
    if verification["verdict"] != "verified":
        return None, spec, f"the bundle is {verification['verdict']}, not verified", verification
    try:
        files = {name: V.read_bundle_file(bundle / name) for name in V.BUNDLE_FILES}
    except (OSError, ValueError) as e:
        return None, spec, f"the bundle became unreadable after verification ({type(e).__name__})", verification
    if {n: hashlib.sha256(d).hexdigest() for n, d in files.items()} != verification["files"]:
        return None, spec, "the bundle changed between verification and reporting", verification
    if spec is None:
        try:                                                 # verified above: the id names a spec of this package
            spec = load_spec(json.loads(files["manifest.json"].decode("utf-8"))["spec"]["spec_id"])
        except SpecError as e:
            return None, spec, f"the spec is no longer available ({e})", verification
    if spec.sha256 != verification["spec"]["sha256"]:        # the spec file changed since verification read it
        return None, spec, "the spec changed between verification and reporting", verification
    return files, spec, "", verification


def build_record(bundle: Path, spec: Optional[Spec] = None, metrics_version: str = M.METRICS_VERSION,
                 weights_path: Optional[Path] = None, baselines: Any = None
                 ) -> Tuple[Optional[Dict[str, Any]], List[str], Dict[str, Any]]:
    """-> (record or None, refusal reasons, verification). Never raises for anything the bundle contains.
    `metrics_version`: `finrel-metrics/0.1` (the default, what every published record holds),
    `finrel-metrics/0.2` (generator-template clusters and the headline block) or `finrel-metrics/0.3` (0.2 plus the
    severity block, family-clustered intervals and cost; `weights_path` overrides the shipped placeholder weights) or
    `finrel-metrics/0.4` (0.3 plus the `horizon` block; `baselines`: None for a null block with source none,
    "synthetic" for timings from depth, never published, `horizon.BaselineRecords(dir)` for the console's records
    (source `human`), or the Path of a plain ratings file (source `ratings-file`, never published)) or
    `finrel-metrics/0.5` (0.4 plus the `results` block)."""
    if metrics_version not in REPORT_VERSIONS:              # a caller's error, not something in the bundle
        raise ValueError(f"unknown metrics version {metrics_version!r} (known: {', '.join(REPORT_VERSIONS)})")
    horizon = metrics_version in (HORIZON_METRICS, RESULTS_METRICS)
    if baselines is not None and not horizon:
        raise ValueError(f"baselines are for {HORIZON_METRICS} and later (the horizon block)")
    base = M.METRICS_V3 if horizon else metrics_version
    taxonomy = weights = None
    if base == M.METRICS_V3 and weights_path is not None and not Path(weights_path).is_file():
        raise ValueError(f"cannot read the weights file {weights_path}")       # a caller's error, before anything runs
    bundle = Path(bundle)
    kept, seen = M.fact_collector()
    files, spec, why, verification = load_verified(bundle, spec, seen)
    if files is None:
        return None, [why], verification
    manifest = json.loads(files["manifest.json"].decode("utf-8"))
    if base == M.METRICS_V3:
        # the taxonomy of the oracle that judges this spec's episodes (finrel-taxonomy/0.2 for environment 0.8), and
        # the caller's weights, which must be for that taxonomy: a bad file is the caller's error (ValueError)
        taxonomy = TX.load_taxonomy(oracle_version=O.oracle_version(spec.pins["env_version"]))
        weights = TX.load_weights(taxonomy, weights_path)
    ratings, source = H.ratings_and_source(baselines, spec)         # a bad file or records: ValueError
    records, _ = R.parse_persisted(files["episodes.jsonl"])
    try:
        facts = [kept.get(i) or M.episode_facts(r, spec) for i, r in enumerate(records)]
        spend = run_spend(bundle, manifest["agent"]) if base == M.METRICS_V3 else None
        metrics = M.compute(facts, spec, base, taxonomy=taxonomy, weights=weights, spend=spend)
        if horizon:
            metrics = {**metrics, "metrics_version": metrics_version,
                       "horizon": H.analyse(facts, ratings, source)["horizon"]}
        if metrics_version == RESULTS_METRICS:
            metrics["results"] = M.results_block(facts, known=taxonomy.tier_of)
    except Exception as e:  # noqa: BLE001 - verified episodes should never fail here; if one does, no record
        return None, [f"metrics could not be computed ({type(e).__name__}: {e})"], verification
    if metrics["exposure_agreement"]["disagree"]:
        return None, ["the oracle's exposure disagrees with the grader's fault_experiment on "
                      f"{len(metrics['exposure_agreement']['disagree'])} episode(s)"], verification
    record = {
        "schema": RECORD_SCHEMA,
        "benchmark": thaw(spec.raw["benchmark"]), "benchmark_version": spec.benchmark_version,
        "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256, "status": spec.status,
                 **({"split": "private"} if spec.raw["split"] == "private" else {})},      # never published (`submit`, `results`)
        "evidence_grade": R.evidence_grade(manifest["agent"], spec.raw["evidence_grade"]),
        "claims_notice": R.manifest_claims_notice(manifest),
        "run_id": verification["run_id"],
        "bundle_sha256": verification["bundle_sha256"],
        "verification": {"schema": verification["schema"], "verdict": verification["verdict"],
                         "oracle_version": verification["oracle_version"],
                         "cells_checked": verification["cells_checked"],
                         "pins_vs_installed": verification["pins_vs_installed"],
                         **({"disagreements": len(verification["disagreements"])} if "disagreements" in verification else {})},
        "agent": _agent_identity(manifest["agent"]),
        "pins": manifest["pins"],
        "normalised_episodes_sha256": _list_sha256(normalised_episode(r) for r in records),
        "known_limitations": thaw(spec.raw["known_limitations"]),
        **(_without_intervals(metrics) if manifest["agent"].get("templates") in R.NO_RESULT else metrics),
    }
    return record, [], verification


def _without_intervals(node: Any) -> Any:
    """The metrics with every interval null: a quick run is a smoke test, and its few episodes support none."""
    if isinstance(node, dict):
        return {k: None if k.endswith("95") and not isinstance(v, str) else _without_intervals(v) for k, v in node.items()}
    return [_without_intervals(v) for v in node] if isinstance(node, list) else node


SERVER_FIELDS = ("available", "build_info", "model_ftype", "n_ctx", "total_slots", "chat_template_sha256",
                 "default_sampling")


def _member_identity(member: Dict[str, Any]) -> Dict[str, Any]:
    """One desk of a team as the record states it: as for one agent, without a local server's address and file path."""
    out = {k: v for k, v in member.items() if k not in ("server", "base_url", "timeout_s")}
    if isinstance(member.get("server"), dict):
        out["server"] = {k: member["server"][k] for k in SERVER_FIELDS if k in member["server"]}
    return out


def _agent_identity(agent: Dict[str, Any]) -> Dict[str, Any]:
    """The agent as the record states it. A model's: its id, adapter version, selection of cells, sampling and the
    server's own description, without the server's local file path (a record contains no path)."""
    out = {k: agent.get(k) for k in ("kind", "policy", "role", "interface", "code_sha256")}
    if agent.get("configuration") is not None:               # a spec with configurations (B4): who sat at which desk
        out["configuration"] = agent["configuration"]
    if isinstance(agent.get("members"), dict):
        out["members"] = {desk: _member_identity(who) for desk, who in agent["members"].items()}
    if agent.get("repeats") is not None:                     # B5: only when it is not the spec's own number
        out["repeats"] = agent["repeats"]
    if agent.get("templates") is not None:                   # only when the run did not play all of them
        out["templates"] = agent["templates"]
    if agent.get("kind") == "own":
        out.update({k: agent.get(k) for k in ("model_id", "adapter_version", "seeds", "limits", "model_location") if k in agent})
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
