"""FinRel submissions (`finrel-entry/0.1`, M6): turn a verified run bundle into a published results entry.

    python -m minilab.finbench submit <bundle> --entry-id ID --title TEXT [--reexecute N] [--base-url URL]

1. The bundle is verified and its record built afresh (`report.build_record`); an unverified bundle is refused.
2. **Re-execution (spot check):** N planned cells, chosen deterministically from the bundle's digest, are run again
   through `run.run_cell`, exactly as the run executed them. Each new episode must equal the recorded one once the
   run-specific fields are removed (`report.normalised_episode`, and the server's prompt-cache counter). A reference policy is re-run in process. A local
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
import os
import shutil
import tempfile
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
    # the run's own request settings (model_config is what every episode recorded), so a re-execution is the same
    cfg = manifest.get("model_config") or {}
    missing = [k for k in ("temperature", "timeout_s") if k not in cfg]
    if missing:
        raise SubmissionRefused(f"the manifest's model_config lacks {', '.join(missing)}")
    # optional settings the runner omits when unset (no --sampling-seed; no length cap): absent means None
    model = R.ModelAgent(agent["model_id"], base_url, temperature=cfg["temperature"],
                         max_tokens=cfg.get("response_length_limit"), sampling_seed=cfg.get("sampling_seed"),
                         timeout_s=cfg["timeout_s"])
    try:
        now = R.local_server(base_url)                      # loopback only; the run module owns the model path
    except R.RunRefused as e:
        raise SubmissionRefused(str(e)) from None
    recorded = agent.get("server") or {}
    if recorded.get("available") is not True:
        raise SubmissionRefused("the run recorded no server description, so no server can be shown to be the same")
    # the model file too (never published: the record omits the path)
    keys = [k for k in P.SERVER_FIELDS + ("model_path",) if k != "available" and k in recorded]
    if now.get("available") is not True or any(now.get(k) != recorded.get(k) for k in keys):
        raise SubmissionRefused("the server at --base-url is not the one the run recorded (build, model file, "
                                "context, chat template or sampling differ)")
    return model


def comparable(episode: Dict[str, Any]) -> Dict[str, Any]:
    """`report.normalised_episode` without the server's prompt-cache counter. `cached_tokens` says how much of a
    prompt the server found in its cache, which depends on the request it served before (for an episode's first
    call, the previous cell's), not on what the model was given or produced: the prompt and completion token
    counts stay compared."""
    e = P.normalised_episode(episode)
    for event in (e.get("trace") or {}).get("events", []):
        details = event.get("usage", {}).get("prompt_tokens_details") if isinstance(event, dict) and             isinstance(event.get("usage"), dict) else None
        if isinstance(details, dict):
            details.pop("cached_tokens", None)
    return e


def reexecute(bundle: Path, spec: Spec, n: int, base_url: Optional[str] = None) -> Dict[str, Any]:
    """Re-run `n` sampled cells and compare them with the recorded episodes. Raises SubmissionRefused on a mismatch."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
    agent_info = manifest["agent"]
    policy = agent_info["policy"]
    if agent_info.get("hosting") == "api":
        raise SubmissionRefused("a hosted model run cannot be re-executed: provider APIs are not reproducible bit for "
                                "bit; publish it with --reexecute 0 (verified, not reproduced)")
    if agent_info.get("kind") == "model" and agent_info.get("members") is not None:
        raise SubmissionRefused("a team with a model at a desk cannot be re-executed here; publish it with "
                                "--reexecute 0 (verified, not reproduced)")
    agent = _model_agent(manifest, base_url) if agent_info.get("kind") == "model" else None
    cells = R.planned_cells(spec, policy, agent_info.get("seeds")) if agent is not None else spec.cells(policy)
    if len(cells) != len(records):
        raise SubmissionRefused("the bundle's episodes do not match its plan")
    chosen = _sample(cells, min(n, len(cells)), hashlib.sha256((bundle / "episodes.jsonl").read_bytes()).hexdigest())
    mismatched = []
    for i in chosen:
        res = R.run_cell(spec, policy, cells[i], agent=agent)
        res["finbench"] = dict(records[i]["finbench"])          # the same run id and plan index as the original
        if comparable(res) != comparable(records[i]):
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
    # staged beside the results directory (never inside it, where the builder reads), then renamed into place: a
    # failed write leaves no entry behind, and a published entry is never replaced
    out.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{entry_id}.", dir=out.parent))
    try:
        (staging / "record.json").write_bytes(data)
        (staging / "entry.json").write_bytes((json.dumps(entry, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        if target.exists():
            raise SubmissionRefused(f"{target} exists: an entry is never replaced")
        os.rename(staging, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return target
