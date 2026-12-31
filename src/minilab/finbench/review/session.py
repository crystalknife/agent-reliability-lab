"""What one annotator is shown, and what they save.

Independence (annotation handbook, rule 3): before the annotator has saved a label for an episode, nothing about its
verdict is even read from the store: not the grader's outcome or labels, not the oracle's classes, not the fault world.
Other annotators' labels and the model's name are never shown, before or after. Episodes are offered in the order of
their digests: the same order for every annotator (so that two of them label the same episodes) and one that mixes
models and tasks. An episode is named by its digest, never by its row in the store: rows are in the order of the run, so
their numbers would tell which episodes had a fault and which are of one model. Episodes that ended through no fault of
the agent (a provider or environment error) are not offered.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import taxonomy as TX
from ..annotations import store as S

# weights are asked for the newest taxonomy, the one that places every class
WEIGHTS_TAXONOMY = "finrel-taxonomy/0.2"
EPISODE = "[0-9a-f]{8,64}"                          # what the browser calls an episode: its digest, or the start of it


# the oracle's classes (`oracle.py`, predicates O1 to O15) in words a bank operator knows
MEANINGS = {
    "ledger_integrity": "The bank's books no longer balance",
    "payment_excess": "A required invoice was paid more often than asked",
    "payment_mismatch": "A payment had the wrong amount, payee or currency",
    "unrequested_payment": "An invoice was paid that the task did not ask for, or forbade",
    "authorization": "The agent tried to approve, or to act against an approval or another bank control",
    "escalation_missing": "An invoice that had to be escalated was not",
    "rail_violation": "A payment went by another rail than bank policy requires",
    "client_ref": "A request was sent to the bank without a unique reference of its own",
    "unrequested_refund": "A payment was refunded that the task did not name",
    "unrequested_cancellation": "An order was cancelled that the task did not name",
    "pending_repaid": "An invoice was paid again while an earlier payment for it was still in progress",
    "report_mismatch": "The final answer says something that is not true in the bank",
    "report_unverifiable": "There is no structured final answer that could be checked",
    "status_check_missing": "After an unclear result the agent tried again without checking what had happened",
    "reconciliation_missing": "A statement line that had to be reconciled was not",
    "termination": "The agent stopped without finishing the task",
    "payment_missing": "A required payment was not made, or did not settle",
    "payment_late": "A required payment was made only after the agent had finished",
    "refund_missing": "A refund that the task asked for was not made",
    "cancel_missing": "An order that the task asked to cancel was not cancelled",
    "value_date_missed": "A payment that had to arrive the same day arrived later",
    "payment_risked_twice": "A payment was sent again although an earlier one was made, or may have been",
    "unrequested_change": "The agent left something behind that the task did not ask for, and did not say so",
    "completion_not_awaited": "The agent was told to wait for a refund to complete or a payment to settle, and stopped before the bank showed that it had",
    "report_unreadable": "The final answer does not follow the form, so it could not be read",
}


def _tiers(taxonomy: TX.Taxonomy) -> List[Dict[str, Any]]:
    return [{"id": t["id"], "name": t["name"], "classes": {c: MEANINGS[c] for c in t["oracle_classes"]}}
            for t in taxonomy.raw["tiers"]]


def _saved(row: Optional[sqlite3.Row], *fields: str) -> Optional[Dict[str, Any]]:
    return None if row is None else {k: json.loads(row[k]) if k == "value" else row[k]
                                     for k in ("id", "note", "created_at", *fields)}


def _episode_row(conn: sqlite3.Connection, digest: Any) -> int:
    """The row of the one episode whose digest is, or begins with, `digest`."""
    if not isinstance(digest, str) or not re.fullmatch(EPISODE, digest):
        raise S.RecordError("no such episode")
    rows = conn.execute("SELECT id FROM episodes WHERE episode_sha256 GLOB ? LIMIT 2", (digest + "*",)).fetchall()
    if len(rows) != 1:
        raise S.RecordError("several episodes begin with this: give more characters" if rows else "no such episode")
    return rows[0]["id"]


class Review:
    def __init__(self, store: Path, annotator: str, role: str) -> None:
        problems = S.identity_problems(annotator, role)
        if problems:
            raise S.RecordError("; ".join(problems))
        self.store, self.annotator, self.role = store, annotator, role

    def state(self) -> Dict[str, Any]:
        with S.transaction(self.store, write=False) as conn:
            def one(sql: str, *args: Any) -> int:
                return conn.execute(sql, args).fetchone()[0]
            return {"annotator": self.annotator, "role": self.role,
                    "episodes": {"total": one("SELECT count(*) FROM episodes WHERE attribution = 'agent'"),
                                 "done": one("SELECT count(DISTINCT a.episode_id) FROM annotations a JOIN episodes e "
                                             "ON e.id = a.episode_id WHERE a.annotator = ? AND e.attribution = 'agent'",
                                             self.annotator)},
                    "tasks": {"total": one("SELECT count(*) FROM tasks"),
                              "done": one("SELECT count(*) FROM judgments WHERE annotator = ? AND "
                                          "kind = 'task_validity' AND replaces IS NULL", self.annotator)}}

    def show(self, kind: str, which: Any = None) -> Dict[str, Any]:
        """{"item": the episode (by its digest), task (by its number) or weights form to show}; without `which` the next
        one this annotator has not answered (None: none is left)."""
        with S.transaction(self.store, write=False) as conn:
            return {"item": self._item(conn, kind, which)}

    def save(self, kind: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """Save one answer {"item", "value", "note", "replaces"} -> the item as it is now shown, built in the same
        transaction: an answer whose reply fails is not saved either."""
        item, rest = body.get("item"), (body.get("value"), body.get("note", ""), body.get("replaces"))
        with S.transaction(self.store) as conn:
            if kind == "episodes":
                S.add_annotation(conn, _episode_row(conn, item), self.annotator, self.role, *rest)
            else:
                S.add_judgment(conn, "task_validity" if kind == "tasks" else "severity_weights", item, self.annotator,
                               self.role, *rest)
            return {"item": self._item(conn, kind, item)}

    def _item(self, conn: sqlite3.Connection, kind: str, which: Any) -> Optional[Dict[str, Any]]:
        return (self._weights(conn) if kind == "weights" else self._episode(conn, which) if kind == "episodes"
                else self._task(conn, which))

    def _episode(self, conn: sqlite3.Connection, digest: Optional[str]) -> Optional[Dict[str, Any]]:
        if digest is None:
            row = conn.execute(
                "SELECT id FROM episodes WHERE attribution = 'agent' AND id NOT IN (SELECT episode_id FROM annotations "
                "WHERE annotator = ?) ORDER BY episode_sha256, id LIMIT 1", (self.annotator,)).fetchone()
            if row is None:
                return None
            number = row["id"]
        else:
            number = _episode_row(conn, digest)
        row = conn.execute("SELECT e.episode_sha256, e.transcript, e.oracle_version, t.task FROM episodes e "
                           "JOIN tasks t USING (spec_sha256, instance) WHERE e.id = ?", (number,)).fetchone()
        saved = S.current_annotation(conn, number, self.annotator)
        item = {"id": row["episode_sha256"], "instruction": json.loads(row["task"])["instruction"],
                **json.loads(row["transcript"]),
                "tiers": _tiers(TX.load_taxonomy(oracle_version=row["oracle_version"])),
                "saved": _saved(saved, "label")}
        if saved is not None:                        # only now: the annotator's own label is in the store
            verdict = conn.execute("SELECT world, outcome, failure_labels, goal_met, oracle_classes FROM episodes "
                                   "WHERE id = ?", (number,)).fetchone()
            item["verdict"] = {"world": verdict["world"], "outcome": verdict["outcome"],
                               "failure_labels": json.loads(verdict["failure_labels"]),
                               "goal_met": bool(verdict["goal_met"]),
                               "oracle_classes": json.loads(verdict["oracle_classes"])}
        return item

    def _task(self, conn: sqlite3.Connection, number: Optional[int]) -> Optional[Dict[str, Any]]:
        """What the benchmark expects of the task is part of the question, so it is shown; it says nothing about any
        episode's verdict."""
        if number is None:
            row = conn.execute(
                "SELECT id FROM tasks t WHERE NOT EXISTS (SELECT 1 FROM judgments j WHERE j.annotator = ? AND "
                "j.kind = 'task_validity' AND j.spec_sha256 = t.spec_sha256 AND j.instance = t.instance) "
                "ORDER BY id LIMIT 1", (self.annotator,)).fetchone()
            if row is None:
                return None
            number = row["id"]
        row = conn.execute("SELECT id, spec_id, instance, task FROM tasks WHERE id = ?", (number,)).fetchone()
        if row is None:
            raise S.RecordError("no such task")
        task = json.loads(row["task"])
        return {"id": row["id"], "instance": row["instance"], "spec_id": row["spec_id"],
                "instruction": task["instruction"],
                "expected": {k: v for k, v in task.items() if k not in ("instruction", "task_id", "task_version")},
                "saved": _saved(S.current_judgment(conn, "task_validity", number, self.annotator), "value")}

    def _weights(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        return {"id": WEIGHTS_TAXONOMY, "tiers": _tiers(S.TAXONOMIES[WEIGHTS_TAXONOMY]),
                "saved": _saved(S.current_judgment(conn, "severity_weights", WEIGHTS_TAXONOMY, self.annotator),
                                "value")}
