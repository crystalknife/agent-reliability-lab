"""FinRel submissions (`finrel-entry/0.1`, M6): turn a verified run bundle into a published results entry.

    python -m minilab.finbench submit <bundle> --entry-id ID --title TEXT [--reexecute N] [--base-url URL]

1. The bundle is verified and its record built afresh (`report.build_record`); an unverified bundle is refused.
2. **Re-execution (spot check):** N planned cells, chosen deterministically from the bundle's digest, are run again
   through `run.run_cell`, exactly as the run executed them. Each new episode must equal the recorded one once the
   run-specific fields are removed (`report.normalised_episode`). A reference policy is re-run in process. A local
   model is re-run only against the same server (a loopback `--base-url` whose description matches the recorded
   one) and the same sampling; a deterministic setup (temperature 0, a sampling seed) reproduces exactly.
3. The entry is written to `results/finrel/<entry-id>/`: `record.json` (the record's exact bytes) and `entry.json`
   (who, when, the record's SHA-256, and `verification`: `reproduced` when N >= 1 cells matched, `verified`
   otherwise). An existing entry is never replaced.

Raw episodes (and a model's text) stay in the bundle, outside the repository: only the record is published (R8).
"""

from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import report as P
from . import run as R
from .spec import Spec, load_spec

ENTRY_SCHEMA = "finrel-entry/0.1"
RESULTS_DIR = Path(__file__).resolve().parents[3] / "results" / "finrel"
ENTRY_ID = "[a-z0-9][a-z0-9._-]*"


class SubmissionRefused(Exception):
    pass


def _sample(cells: List[Any], n: int, salt: str) -> List[int]:
    ranked = sorted(range(len(cells)), key=lambda i: hashlib.sha256(f"{salt}|{i}".encode()).hexdigest())
    return sorted(ranked[:n])


def _model_agent(manifest: Dict[str, Any], base_url: Optional[str]) -> Any:
    agent = manifest["agent"]
    if base_url is None:
        raise SubmissionRefused("re-executing a model run needs --base-url (the same local server)")
    sampling = agent.get("sampling") or {}
    model = R.ModelAgent(agent["model_id"], base_url, temperature=sampling.get("temperature", 0.0),
                         max_tokens=sampling.get("max_tokens", 512), sampling_seed=sampling.get("seed"),
                         timeout_s=sampling.get("timeout_s", 300.0))
    from ..bankops.cli import capture_server_props            # only for model re-execution (a local request)
    from ..bankops.models import is_loopback
    if not is_loopback(base_url):
        raise SubmissionRefused(R.LOOPBACK_ONLY)
    now = capture_server_props(base_url)
    recorded = agent.get("server") or {}
    keys = [k for k in P.SERVER_FIELDS if k != "available" and k in recorded]
    if not now.get("available") or any(now.get(k) != recorded.get(k) for k in keys):
        raise SubmissionRefused("the server at --base-url is not the one the run recorded (build, model, context, "
                                "chat template or sampling differ)")
    return model


def reexecute(bundle: Path, spec: Spec, n: int, base_url: Optional[str] = None) -> Dict[str, Any]:
    """Re-run `n` sampled cells and compare them with the recorded episodes. Raises SubmissionRefused on a mismatch."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
    agent_info = manifest["agent"]
    policy = agent_info["policy"]
    agent = _model_agent(manifest, base_url) if agent_info.get("kind") == "model" else None
    cells = R.planned_cells(spec, policy, agent_info.get("seeds")) if agent is not None else spec.cells(policy)
    if len(cells) != len(records):
        raise SubmissionRefused("the bundle's episodes do not match its plan")
    chosen = _sample(cells, min(n, len(cells)), hashlib.sha256((bundle / "episodes.jsonl").read_bytes()).hexdigest())
    mismatched = []
    for i in chosen:
        res = R.run_cell(spec, policy, cells[i], agent=agent)
        res["finbench"] = dict(records[i]["finbench"])          # the same run id and plan index as the original
        if P.normalised_episode(res) != P.normalised_episode(records[i]):
            mismatched.append(records[i].get("episode_id"))
    if mismatched:
        raise SubmissionRefused(f"{len(mismatched)} of {len(chosen)} re-executed cell(s) differ from the bundle: "
                                f"{', '.join(map(str, mismatched[:5]))}")
    return {"cells": len(chosen), "matched": len(chosen), "indices": chosen}


def submit(bundle: Path, entry_id: str, title: str, *, reexecute_n: int = 5, base_url: Optional[str] = None,
           submitter: str = "maintainers", date: Optional[str] = None, out: Path = RESULTS_DIR) -> Path:
    import re
    if not re.fullmatch(ENTRY_ID, entry_id):
        raise SubmissionRefused(f"entry id must match {ENTRY_ID}")
    target = out / entry_id
    if target.exists():
        raise SubmissionRefused(f"{target} exists: an entry is never replaced")
    record, reasons, verification = P.build_record(bundle)
    if record is None:
        raise SubmissionRefused("; ".join(reasons))
    spec = load_spec(record["spec"]["spec_id"])
    if spec.sha256 != record["spec"]["sha256"]:
        raise SubmissionRefused("the record's spec is not the spec shipped in this package")
    checked = reexecute(bundle, spec, reexecute_n, base_url) if reexecute_n > 0 else {"cells": 0, "matched": 0}
    data = P.record_bytes(record)
    entry = {
        "schema": ENTRY_SCHEMA, "entry_id": entry_id, "title": title, "submitter": submitter,
        "submitted": date or datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "record_sha256": hashlib.sha256(data).hexdigest(),
        "verification": "reproduced" if checked["cells"] else "verified",
        "reexecuted": {"cells": checked["cells"], "matched": checked["matched"]},
    }
    target.mkdir(parents=True)
    (target / "record.json").write_bytes(data)
    (target / "entry.json").write_bytes((json.dumps(entry, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return target
