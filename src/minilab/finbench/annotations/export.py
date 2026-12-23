"""The store as JSON lines (`finrel-annotations/0.1`): one row a line, each with its `type` and every digest and version
it was made against. Episodes are named by their bundle's digest, index and own digest, without what the agent did (the
bundle holds it); tasks by spec digest and instance, without their text. Free-text notes only when asked for.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict

from ..generate import _write_private
from .store import SCHEMA, check_directory, transaction

_ROWS = (
    ("run", "SELECT * FROM runs ORDER BY rowid"),
    ("episode", "SELECT e.id, e.bundle_sha256, e.episode_index, e.episode_sha256, r.spec_id, "
                "e.spec_sha256, e.instance, e.world, e.seed, e.repeat, e.model, e.attribution, e.outcome, "
                "e.failure_labels, e.goal_met, e.oracle_classes, e.oracle_version, e.grader_version FROM episodes e "
                "JOIN runs r USING (bundle_sha256) ORDER BY e.id"),
    ("annotation", "SELECT a.*, e.bundle_sha256, e.episode_index, e.episode_sha256 FROM annotations a "
                   "JOIN episodes e ON e.id = a.episode_id ORDER BY a.id"),
    ("judgment", "SELECT j.*, t.spec_id FROM judgments j LEFT JOIN tasks t USING (spec_sha256, instance) "
                 "ORDER BY j.id"),
    ("baseline", "SELECT * FROM baselines ORDER BY rowid"),
)
_JSON = ("agent", "pins", "failure_labels", "oracle_classes", "value", "record")


def export(store: Path, out: Path, notes: bool = False) -> Dict[str, int]:
    """Write every row to `out` (owner-only, never replacing a file, never inside a git working tree). -> rows per type,
    `notes_left_out`, and `not_public`: runs whose instances must stay private."""
    where, lines, count = check_directory(out), [], Counter()
    with transaction(store, write=False) as conn:
        for kind, sql in _ROWS:
            for found in conn.execute(sql):
                row: Dict[str, Any] = {k: json.loads(v) if k in _JSON else v for k, v in dict(found).items()}
                if "goal_met" in row:
                    row["goal_met"] = bool(row["goal_met"])
                if not notes and row.pop("note", None):
                    count["notes_left_out"] += 1
                count[kind] += 1
                count["not_public"] += row.get("split", "public") != "public"
                lines.append(json.dumps({"schema": SCHEMA, "type": kind, **row}, sort_keys=True) + "\n")
    _write_private(where, "".join(lines).encode("ascii"))
    return dict(count)
