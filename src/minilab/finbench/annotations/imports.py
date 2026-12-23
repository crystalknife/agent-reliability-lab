"""What enters the store from files: verified run bundles, human baseline records through their own store, and the answers
file of the page that practitioners are sent (`review.kit`).

A bundle is imported whole or not at all, in one transaction, only if `verify` accepts it and only from the very bytes
that were verified; a bundle that is already there adds nothing. Its episodes are read one at a time (a bundle can hold
20,000).
Stored per episode: what the agent saw and did (`shown`), and separately the verdict of the grader and of the oracle
(`metrics.episode_facts`, the one the metrics use).

An answers file comes from outside by mail and is untrusted: its size, its JSON, every field and every value are checked,
and it is stored whole or not at all. No message repeats what such a file says.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .. import metrics as M
from .. import run as R
from .. import verify as V
from ..baseline import store as B
from ..compare import _label
from ..report import _agent_identity
from ..spec import (SPEC_DIR, Spec, _no_constant, _object_without_duplicates, canonical_sha256, is_published,
                    load_spec, thaw)
from .store import RecordError, add_judgment, current_judgment, identity_problems, transaction, utc_now

ANSWERS_SCHEMA = "finrel-review-answers/0.1"
MAX_ANSWERS = 2 ** 20                    # bytes; 57 tasks with a full note each, in any script, are about half of it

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


def _add_task(conn: sqlite3.Connection, spec: Spec, instance: str, task: Dict[str, Any]) -> None:
    conn.execute("INSERT OR IGNORE INTO tasks (spec_id, spec_sha256, instance, task_sha256, task) VALUES (?, ?, ?, ?, ?)",
                 (spec.spec_id, spec.sha256, instance, canonical_sha256(task), json.dumps(task, sort_keys=True)))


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
            _add_task(conn, spec, instance, rec["task"]["spec"])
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


def _has(value: Any, *keys: str) -> bool:
    return isinstance(value, dict) and set(value) == set(keys)


def _read_answers(path: Path) -> Tuple[Dict[str, Any], Spec]:
    """An answers file of the right shape, and the public suite it is about. RecordError otherwise."""
    with open(path, "rb") as fh:
        raw = fh.read(MAX_ANSWERS + 1)
    if len(raw) > MAX_ANSWERS:
        raise RecordError(f"the file is larger than {MAX_ANSWERS} bytes: it is not an answers file of the review page")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_object_without_duplicates, parse_constant=_no_constant)
        json.dumps(doc, ensure_ascii=False, allow_nan=False).encode("utf-8")       # refuses half a character and 1e999
    except (ValueError, RecursionError):                       # the reason would repeat what the file says
        raise RecordError("the file is not valid JSON: ask for it again, as it was saved by the review page") from None
    if (not _has(doc, "schema", "spec_id", "spec_sha256", "saved_at", "tasks", "severity_weights")
            or doc["schema"] != ANSWERS_SCHEMA or not B._utc_ok(doc["saved_at"]) or not isinstance(doc["tasks"], dict)
            or not all(_has(a, "value", "note") for a in doc["tasks"].values())
            or not (doc["severity_weights"] is None or _has(doc["severity_weights"], "taxonomy", "value", "note")
                    and isinstance(doc["severity_weights"]["taxonomy"], str))):
        raise RecordError(f"the file is not a {ANSWERS_SCHEMA} file")
    if not doc["tasks"] and doc["severity_weights"] is None:
        raise RecordError("the file holds no answer")
    # looked up among the package's own names: what the file says never becomes a path
    if doc["spec_id"] not in [p.stem for p in SPEC_DIR.glob("*.json")]:
        raise RecordError("the file is about a suite that is not in this installation")
    spec = load_spec(doc["spec_id"])
    if not is_published(spec) or doc["spec_sha256"] != spec.sha256:
        raise RecordError(f"the file is about another version of {spec.spec_id}: the digests differ")
    return doc, spec


def import_answers(path: Path, store: Path, annotator: str, role: str) -> Dict[str, int]:
    """Store what one practitioner answered on the review kit's page, as the review page stores it. -> how many answers were
    added, corrected (another answer of this person was there: the new one is stored beside it) and unchanged. The same
    file again adds nothing, and is refused under another person's number."""
    problems = identity_problems(annotator, role)
    if problems:
        raise RecordError("; ".join(problems))
    doc, spec = _read_answers(path)
    tasks = {t.template_id: t for t in spec.templates}
    if not set(doc["tasks"]) <= set(tasks):
        raise RecordError(f"the file answers a task that {spec.spec_id} does not have")
    weights = doc["severity_weights"]
    count = {"added": 0, "corrected": 0, "unchanged": 0}
    with transaction(store) as conn:
        # a file is remembered by its digest: people answer independently, so one file is never two people's answers
        key = f"answers {canonical_sha256(doc)}"
        seen = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if seen is not None and seen["value"] != annotator:
            raise RecordError(f"this file is already in the store as the answers of {seen['value']}")
        if seen is not None:
            return {**count, "unchanged": len(doc["tasks"]) + (weights is not None)}
        conn.execute("INSERT INTO meta VALUES (?, ?)", (key, annotator))
        answers = [] if weights is None else [("severity_weights", weights["taxonomy"], weights)]
        for instance, answer in doc["tasks"].items():
            _add_task(conn, spec, instance, thaw(tasks[instance].task_raw))
            row = conn.execute("SELECT id FROM tasks WHERE spec_sha256 = ? AND instance = ?", (spec.sha256, instance))
            answers.append(("task_validity", row.fetchone()["id"], answer))
        for kind, subject, answer in answers:
            now = current_judgment(conn, kind, subject, annotator)
            # as the store writes it: in Python True == 1, and an answer that is not allowed must reach the store's check
            if now is not None and (now["value"], now["note"]) == (json.dumps(answer["value"], sort_keys=True), answer["note"]):
                count["unchanged"] += 1
                continue
            add_judgment(conn, kind, subject, annotator, role, answer["value"], answer["note"],
                         now["id"] if now else None)
            count["corrected" if now else "added"] += 1
    return count
