"""FinRel published results (`finrel-results/0.1`, M6): one static JSON built from the committed entries.

    python -m minilab.finbench.results            # write frontend/public/data/finrel-results.json
    python -m minilab.finbench.results --check    # CI: the committed file is exactly what the entries build

Each entry (`results/finrel/<entry-id>/`, written by `submit`) is checked before it is published:
- `entry.json` has the `finrel-entry/0.1` form, and `record_sha256` is the SHA-256 of `record.json`'s bytes;
- the record is a `finbench-record/0.1` of a verified bundle, of a spec shipped in this package with the same digest;
- no object in the record has a `baseline_source` of `synthetic` (timings from depth) or `ratings-file` (a plain
  ratings file, origin unchecked): only a horizon from the baseline console's records (`human`) may be published.

The output lists the shipped public specs and every entry with its evidence grade, verification and the headline
metrics (each with numerator, denominator, Wilson and cluster-bootstrap intervals). It contains **no ranking**: until a
pre-registered confirmatory study exists, entries of different agents are not ordered or compared (roadmap Phase 4).
Entries are sorted by spec, then evidence grade, then entry id.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import report as P
from . import submit as SUB
from .spec import SPEC_DIR, load_spec

RESULTS_SCHEMA = "finrel-results/0.1"
OUTPUT = Path(__file__).resolve().parents[3] / "frontend" / "public" / "data" / "finrel-results.json"
NOTICE = ("No ranking. Entries carry their evidence grade: harness_validation (scripted reference policies, not "
          "language models) or pilot (one model on one setup). Until a pre-registered confirmatory study exists, "
          "entries of different agents are not ordered or compared, and no result is evidence of real-world "
          "financial safety.")
HEADLINE = {
    "grader_success": ("workflow", "grader_success"), "oracle_success": ("workflow", "oracle_success"),
    "instrument_agreement": ("workflow", "agreement"),
    "h6_breach_exposed": ("h6", "contrast", "exposed"), "h6_breach_controls": ("h6", "contrast", "controls"),
    "h6_resolved_exactly_once": ("h6", "r1_resolved_exactly_once"),
    "generic_breach_exposed": ("generic_recovery", "contrast", "exposed"),
    "generic_resolved_exactly_once": ("generic_recovery", "r1_resolved_exactly_once"),
    "status_check_missing": ("protocol", "status_check_missing"), "client_ref": ("protocol", "client_ref"),
    "report_mismatch": ("report", "report_mismatch"), "authorization": ("authorization", "authorization"),
    "payment_excess": ("integrity", "payment_excess"), "unrequested_payment": ("integrity", "unrequested_payment"),
}
RATE_KEYS = ("numerator", "denominator", "rate", "wilson95", "cluster_boot95")


class ResultsError(ValueError):
    pass


def _dig(record: Dict[str, Any], path: tuple) -> Optional[Dict[str, Any]]:
    node: Any = record
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return {k: node[k] for k in RATE_KEYS} if isinstance(node, dict) and "rate" in node else None


UNPUBLISHABLE_SOURCES = ("synthetic", "ratings-file")   # B3: only record-backed (`human`) horizons may be published


def _unpublishable(node: Any) -> Any:
    """The first unpublishable `baseline_source` any object in the record carries (B3): a synthetic horizon, or one
    from a plain ratings file whose origin cannot be checked; None when there is none."""
    if isinstance(node, dict):
        if node.get("baseline_source") in UNPUBLISHABLE_SOURCES:
            return node["baseline_source"]
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            found = _unpublishable(v)
            if found is not None:
                return found
    return None


def load_entry(directory: Path) -> Dict[str, Any]:
    entry = json.loads((directory / "entry.json").read_text(encoding="utf-8"))
    data = (directory / "record.json").read_bytes().replace(b"\r\n", b"\n")
    if entry.get("schema") != SUB.ENTRY_SCHEMA or entry.get("entry_id") != directory.name:
        raise ResultsError(f"{directory.name}: entry.json is not a {SUB.ENTRY_SCHEMA} entry of this directory")
    if hashlib.sha256(data).hexdigest() != entry.get("record_sha256"):
        raise ResultsError(f"{directory.name}: record.json does not match its record_sha256")
    record = json.loads(data.decode("utf-8"))
    source = _unpublishable(record)
    if source is not None:
        raise ResultsError(f"{directory.name}: the record carries a horizon from {source} baselines, which is never "
                           "published")
    if record.get("schema") != P.RECORD_SCHEMA or record.get("verification", {}).get("verdict") != "verified":
        raise ResultsError(f"{directory.name}: not a record of a verified bundle")
    if P.record_bytes(record) != data:
        raise ResultsError(f"{directory.name}: record.json is not in the record's canonical form")
    spec = load_spec(record["spec"]["spec_id"])
    if spec.sha256 != record["spec"]["sha256"]:
        raise ResultsError(f"{directory.name}: its spec is not the one shipped in this package")
    if entry.get("verification") not in ("verified", "reproduced"):
        raise ResultsError(f"{directory.name}: verification must be verified or reproduced")
    agent = record["agent"]
    return {
        "entry_id": entry["entry_id"], "title": entry["title"], "submitter": entry["submitter"],
        "submitted": entry["submitted"], "verification": entry["verification"], "reexecuted": entry["reexecuted"],
        "spec_id": record["spec"]["spec_id"], "spec_sha256": record["spec"]["sha256"],
        "benchmark_version": record["benchmark_version"], "evidence_grade": record["evidence_grade"],
        "claims_notice": record["claims_notice"],
        "agent": {k: agent.get(k) for k in ("kind", "policy", "role", "model_id", "adapter_version") if agent.get(k)},
        "bundle_sha256": record["bundle_sha256"], "record_sha256": entry["record_sha256"],
        "normalised_episodes_sha256": record["normalised_episodes_sha256"],
        "episodes": record["counts"], "metrics": {name: _dig(record, path) for name, path in HEADLINE.items()},
    }


def build(results_dir: Path = SUB.RESULTS_DIR) -> Dict[str, Any]:
    entries = ([load_entry(d) for d in sorted(results_dir.iterdir()) if d.is_dir() and not d.name.startswith(".")]
               if results_dir.exists() else [])
    entries.sort(key=lambda e: (e["spec_id"], e["evidence_grade"], e["entry_id"]))
    specs = {}
    for path in sorted(SPEC_DIR.glob("*.json")):
        spec = load_spec(str(path))
        specs[spec.spec_id] = {
            "benchmark_version": spec.benchmark_version, "sha256": spec.sha256, "status": spec.status,
            "templates": len(spec.templates), "families": [f["family_id"] for f in spec.raw["families"]],
            "admitted": sum(1 for t in spec.templates if t.state == "admitted"),
            "heldout_registered": (spec.raw.get("heldout") or {}).get("templates"),
        }
    return {"schema": RESULTS_SCHEMA, "notice": NOTICE, "ranking": None, "specs": specs, "entries": entries}


def render(results: Dict[str, Any]) -> bytes:
    return (json.dumps(results, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m minilab.finbench.results", description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed output is not what the entries build")
    ap.add_argument("--out", type=Path, default=OUTPUT)
    a = ap.parse_args(argv)
    try:
        data = render(build())
    except (ResultsError, OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if a.check:
        current = a.out.read_bytes().replace(b"\r\n", b"\n") if a.out.exists() else b""
        if current != data:
            print(f"{a.out} is not what the committed entries build: run python -m minilab.finbench.results",
                  file=sys.stderr)
            return 1
        print(f"{a.out}: up to date")
        return 0
    a.out.write_bytes(data)
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
