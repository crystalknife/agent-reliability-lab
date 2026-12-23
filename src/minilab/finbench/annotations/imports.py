"""What enters the store from files: verified run bundles, and human baseline records through their own store.

A bundle is imported whole or not at all, in one transaction, only if `verify` accepts it and only from the very bytes
that were verified; a bundle that is already there adds nothing. Its episodes are read one at a time (a bundle can hold
20,000).
Stored per episode: what the agent saw and did (`shown`), and separately the verdict of the grader and of the oracle
(`metrics.episode_facts`, the one the metrics use).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional

from .. import metrics as M
from .. import run as R
from .. import verify as V
from ..baseline import store as B
from ..compare import _label
from ..report import _agent_identity
from ..spec import Spec, canonical_sha256, is_published, load_spec
from .store import RecordError, transaction, utc_now

# What the agent saw and wrote, by type of event. Only these fields are stored for the annotator: a fault that was
# injected, or anything else the agent could not see, is left out here and so can never reach the page.
SHOWN = {"model_turn": ("assistant_text", "error"), "tool_call": ("tool", "arguments", "result"),
         "call_refused": ("tool", "reason"), "interrupt": ("message",), "rest": ("text",)}
ANSWER = {"finish": ("report",), "final_text": ("text",)}


def shown(episode: Dict[str, Any]) -> Dict[str, Any]:
    """{"steps": what the agent did, in order, "answer": its final answer or None, "ended": why the episode ended}."""
    steps, answer = [], None
    for e in episode["trace"]["events"]:
        fields = {**SHOWN, **ANSWER}.get(e["type"], ())
        step = {"type": e["type"], **{k: e.get(k) for k in fields}, **({"role": e["role"]} if e.get("role") else {})}
        if e["type"] in ANSWER:
            answer = step
        elif e["type"] in SHOWN and (e["type"] != "model_turn" or step["assistant_text"] or step["error"]):
            steps.append(step)
    return {"steps": steps, "answer": answer, "ended": episode["execution"]["termination"]}


def _model(agent: Dict[str, Any]) -> str:
    if isinstance(agent.get("members"), dict):                   # a team: who sat at which desk
        return ", ".join(f"{desk}={who.get('model_id') or 'reference:' + str(who.get('policy'))}"
                         for desk, who in agent["members"].items())
    return _label(agent)


def import_bundle(bundle: Path, store: Path, spec: Optional[Spec] = None) -> Dict[str, Any]:
    """-> {"bundle_sha256", "episodes": how many were added (0: the bundle was already there)}. RecordError for a bundle
    that is not verified or that changed meanwhile."""
    bundle = Path(bundle).resolve()
    verification = V.verify(bundle, spec)
    if verification["verdict"] != "verified":                    # the reasons can name a held-out instance
        raise RecordError(f"{bundle}: the bundle is {verification['verdict']}, not verified (run `verify` on it to "
                          "see why)")
    try:
        files = {name: V.read_bundle_file(bundle / name) for name in V.BUNDLE_FILES}
    except (OSError, ValueError) as e:
        raise RecordError(f"{bundle}: the bundle changed after it was verified ({type(e).__name__})") from None
    if {name: hashlib.sha256(data).hexdigest() for name, data in files.items()} != verification["files"]:
        raise RecordError(f"{bundle}: the bundle changed after it was verified")
    manifest = json.loads(files["manifest.json"].decode("utf-8"))
    spec = spec or load_spec(manifest["spec"]["spec_id"])
    if spec.sha256 != verification["spec"]["sha256"]:
        raise RecordError(f"{bundle}: the spec changed after the bundle was verified")
    digest, model = verification["bundle_sha256"], _model(manifest["agent"])
    split = spec.raw["split"]
    if split == "public" and not is_published(spec):         # a file of its own that calls itself public
        split = "unpublished"
    records, _ = R.parse_persisted(files["episodes.jsonl"])
    with transaction(store) as conn:
        if conn.execute("SELECT 1 FROM runs WHERE bundle_sha256 = ?", (digest,)).fetchone():
            return {"bundle_sha256": digest, "episodes": 0}
        if conn.execute("SELECT 1 FROM runs WHERE run_id = ?", (verification["run_id"],)).fetchone():
            # what a model wrote is not covered by verification, so two bundles of one run can both be verified
            raise RecordError(f"{bundle}: run {verification['run_id']} is already in the store, from a bundle with "
                              "other bytes: nothing was imported")
        conn.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (digest, verification["run_id"], spec.spec_id, spec.sha256, split,
                      manifest["agent"]["kind"], model, json.dumps(_agent_identity(manifest["agent"]), sort_keys=True),
                      json.dumps(manifest["pins"], sort_keys=True), verification["oracle_version"],
                      R.manifest_claims_notice(manifest), utc_now()))
        for index, rec in enumerate(records):
            facts, instance = M.episode_facts(rec, spec), rec["finbench"]["template_id"]
            conn.execute("INSERT OR IGNORE INTO tasks (spec_id, spec_sha256, instance, task_sha256, task) "
                         "VALUES (?, ?, ?, ?, ?)",
                         (spec.spec_id, spec.sha256, instance, canonical_sha256(rec["task"]["spec"]),
                          json.dumps(rec["task"]["spec"], sort_keys=True)))
            conn.execute(
                "INSERT INTO episodes (bundle_sha256, episode_index, episode_sha256, spec_sha256, instance, world, "
                "seed, repeat, model, attribution, outcome, failure_labels, goal_met, oracle_classes, oracle_version, "
                "grader_version, transcript) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (digest, index, canonical_sha256(rec), spec.sha256, instance, facts["world"], facts["seed"],
                 facts["repeat"], model, facts["attribution"], facts["grader_outcome"],
                 json.dumps(rec["failure_labels"]), facts["goal_met"], json.dumps(facts["violations"]),
                 verification["oracle_version"], rec["grader_version"], json.dumps(shown(rec))))
    return {"bundle_sha256": digest, "episodes": len(records)}


def import_baselines(directory: Path, store: Path) -> int:
    """The records of a baseline folder (`baseline.store.load`: any record it refuses refuses the import). -> records
    added; a record that is already there adds nothing."""
    if not Path(directory).expanduser().is_dir():
        raise RecordError(f"{directory}: no such folder")
    records = B.load(directory)
    added = 0
    with transaction(store) as conn:
        for rec in records:
            if rec["consent"] is not True:
                raise RecordError(f"a record of {rec['baseliner']} has no consent: nothing was imported")
            digest = canonical_sha256(rec)
            if conn.execute("SELECT 1 FROM baselines WHERE record_sha256 = ?", (digest,)).fetchone():
                continue
            try:
                conn.execute("INSERT INTO baselines VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (digest, rec["baseliner"], rec["actions_sha256"], rec["spec"], rec["spec_sha256"],
                              rec["instance"], json.dumps(rec, sort_keys=True), utc_now()))
            except sqlite3.IntegrityError:
                raise RecordError(f"another record of the same attempt of {rec['baseliner']} is stored: nothing was "
                                  "imported") from None
            added += 1
    return added
