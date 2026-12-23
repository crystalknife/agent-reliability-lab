"""The annotation store's file, tables and rules (`finrel-annotations/0.1`).

**Where.** One SQLite file outside every git working tree and this source tree (default
`~/.arl/finrel/annotations.sqlite`), owner-only like the baseline records: 0600 in a 0700 folder on POSIX; on Windows
the file inherits its folder's permissions, so keep it inside the user profile.

**What.** `runs` (one per imported bundle), `tasks` (a spec's instance and its text, shared by the runs), `episodes`
(what the agent saw and did, and the grader's and oracle's verdict), `annotations` (labels of episodes),
`judgments` (task validity reviews and severity-weight submissions) and `baselines` (`finrel-baseline/0.1`
records). Every row names the digests and versions it was made against.

**Rules.** People's rows are added, never edited: a correction is a new row whose `replaces` names the annotator's
current one, so the first row of a chain is the label given before the verdict was shown. One person's rows can be
deleted (`withdraw`), and their bytes are overwritten in the file. Every change is one transaction, so an interruption
leaves the file as it was. Severity weights are submissions: nothing here changes the published placeholder weights.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .. import taxonomy as TX
from ..baseline.store import RecordError, check_directory, role_problems

SCHEMA = "finrel-annotations/0.1"
HANDBOOK = "bankops-annotation-handbook/0.1"          # docs/research/BANKOPS_FAILURE_TAXONOMY.md, section 5
DEFAULT_STORE = Path.home() / ".arl" / "finrel" / "annotations.sqlite"
MAX_NOTE = 2000                                       # characters; four bytes each still fit the page's request limit
BUSY_S = 10.0                                         # how long to wait for another writer before giving up
# beside the classes of the episode's taxonomy: nothing went wrong, a failure it has no class for, cannot be judged
GENERAL_LABELS = ("no_failure", "other_failure", "unclear")
VALIDITY = ("yes", "no", "with_changes")              # is this what a real operator would do?
# the taxonomies weights can be submitted for, by name
TAXONOMIES = {t.raw["schema"]: t for t in (TX.load_taxonomy(oracle_version=v) for v in TX.TAXONOMY_FILES)}
_ANNOTATOR = re.compile(r"A-[0-9]{1,6}")
_BASELINER = re.compile(r"B-[0-9]{1,6}")

_TABLES = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE runs (
      bundle_sha256 TEXT PRIMARY KEY, run_id TEXT NOT NULL, spec_id TEXT NOT NULL, spec_sha256 TEXT NOT NULL,
      split TEXT NOT NULL, agent_kind TEXT NOT NULL, model TEXT NOT NULL, agent TEXT NOT NULL, pins TEXT NOT NULL,
      oracle_version TEXT NOT NULL, claims_notice TEXT NOT NULL, imported_at TEXT NOT NULL)""",
    """CREATE TABLE tasks (
      id INTEGER PRIMARY KEY, spec_id TEXT NOT NULL, spec_sha256 TEXT NOT NULL, instance TEXT NOT NULL,
      task_sha256 TEXT NOT NULL, task TEXT NOT NULL, UNIQUE (spec_sha256, instance))""",
    """CREATE TABLE episodes (
      id INTEGER PRIMARY KEY, bundle_sha256 TEXT NOT NULL REFERENCES runs (bundle_sha256),
      episode_index INTEGER NOT NULL, episode_sha256 TEXT NOT NULL, spec_sha256 TEXT NOT NULL, instance TEXT NOT NULL,
      world TEXT NOT NULL, seed INTEGER NOT NULL, repeat INTEGER NOT NULL, model TEXT NOT NULL,
      attribution TEXT NOT NULL, outcome TEXT NOT NULL, failure_labels TEXT NOT NULL, goal_met INTEGER NOT NULL,
      oracle_classes TEXT NOT NULL, oracle_version TEXT NOT NULL, grader_version TEXT NOT NULL,
      transcript TEXT NOT NULL, UNIQUE (bundle_sha256, episode_index),
      FOREIGN KEY (spec_sha256, instance) REFERENCES tasks (spec_sha256, instance))""",
    # the order in which episodes are offered: fixed, the same for every annotator, and mixing models and tasks
    "CREATE INDEX episodes_in_review_order ON episodes (episode_sha256, id)",
    # AUTOINCREMENT: the number of a withdrawn row is never given to another one
    """CREATE TABLE annotations (
      id INTEGER PRIMARY KEY AUTOINCREMENT, episode_id INTEGER NOT NULL REFERENCES episodes (id),
      annotator TEXT NOT NULL, role TEXT NOT NULL, label TEXT NOT NULL, note TEXT NOT NULL, taxonomy TEXT NOT NULL,
      taxonomy_sha256 TEXT NOT NULL, handbook TEXT NOT NULL, created_at TEXT NOT NULL,
      replaces INTEGER UNIQUE REFERENCES annotations (id))""",
    "CREATE INDEX annotations_by_person ON annotations (annotator, episode_id)",
    """CREATE TABLE judgments (
      id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL CHECK (kind IN ('task_validity', 'severity_weights')),
      spec_sha256 TEXT, instance TEXT, task_sha256 TEXT, taxonomy TEXT, taxonomy_sha256 TEXT, annotator TEXT NOT NULL,
      role TEXT NOT NULL, value TEXT NOT NULL, note TEXT NOT NULL, handbook TEXT NOT NULL, created_at TEXT NOT NULL,
      replaces INTEGER UNIQUE REFERENCES judgments (id),
      FOREIGN KEY (spec_sha256, instance) REFERENCES tasks (spec_sha256, instance),
      CHECK ((kind = 'task_validity') = (instance IS NOT NULL)
             AND (kind = 'severity_weights') = (taxonomy IS NOT NULL)))""",
    "CREATE INDEX judgments_by_person ON judgments (annotator, kind)",
    """CREATE TABLE baselines (
      record_sha256 TEXT PRIMARY KEY, baseliner TEXT NOT NULL, actions_sha256 TEXT NOT NULL, spec_id TEXT NOT NULL,
      spec_sha256 TEXT NOT NULL, instance TEXT NOT NULL, record TEXT NOT NULL, imported_at TEXT NOT NULL,
      UNIQUE (baseliner, actions_sha256))""",
    "CREATE TRIGGER annotations_are_added BEFORE UPDATE ON annotations "
    "BEGIN SELECT RAISE(ABORT, 'annotations are never edited: add a row that replaces it'); END",
    "CREATE TRIGGER judgments_are_added BEFORE UPDATE ON judgments "
    "BEGIN SELECT RAISE(ABORT, 'judgments are never edited: add a row that replaces it'); END",
)


class Conflict(RecordError):
    """The row this one would replace is not the annotator's current one (saved twice, or from an out-of-date page)."""


# -- the file ----------------------------------------------------------------------------------------------------------
@contextlib.contextmanager
def transaction(path: Path, write: bool = True) -> Iterator[sqlite3.Connection]:
    """One connection and one transaction: committed at the end, rolled back whole by any exception (and by SQLite at
    the next opening if the process died). `sqlite3.OperationalError` if another writer keeps the store longer than
    BUSY_S."""
    conn = sqlite3.connect(path, timeout=BUSY_S, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")             # a withdrawn person's bytes are overwritten
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with conn:
            yield conn
    finally:
        conn.close()


def prepare(path: Path = DEFAULT_STORE, create: bool = False) -> Path:
    """The resolved path of an annotation store, made if it does not exist and `create` says so. RecordError for a place
    inside a git working tree, for a missing store and for a file that is not a store of this version (left alone)."""
    where = check_directory(path)
    if not where.exists():
        if not create:
            raise RecordError(f"{where}: no annotation store here (`annotations import` makes one)")
        where.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.close(os.open(where, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600))
    try:
        with transaction(where, write=create) as conn:
            if create and conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0:
                for statement in _TABLES:
                    conn.execute(statement)
                conn.execute("INSERT INTO meta VALUES ('schema', ?)", (SCHEMA,))
            found = conn.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    except sqlite3.DatabaseError as e:                        # not a database, no such table, or locked
        raise RecordError(f"{where} cannot be used as an annotation store: {e}") from None
    if found is None or found["value"] != SCHEMA:
        raise RecordError(f"{where} is not a {SCHEMA} store")
    return where


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# -- what people write -------------------------------------------------------------------------------------------------
def identity_problems(annotator: Any, role: Any) -> List[str]:
    """Why an annotator's id and role would be refused (empty: accepted)."""
    named = isinstance(annotator, str) and _ANNOTATOR.fullmatch(annotator)
    return ([] if named else ["annotator must be a pseudonymous id: 'A-' and 1 to 6 digits (e.g. A-007), never a name"]
            ) + role_problems(role)


def _check(annotator: Any, role: Any, note: Any) -> None:
    problems = identity_problems(annotator, role)
    if not isinstance(note, str) or len(note) > MAX_NOTE or any(
            "\ud800" <= c <= "\udfff" or (c < " " and c not in "\t\n\r") for c in note):
        problems.append(f"a note is plain text of at most {MAX_NOTE} characters")
    if problems:
        raise RecordError("; ".join(problems))


def _row_id(value: Any, what: str) -> int:
    if type(value) is not int or not 0 < value < 2 ** 63:
        raise RecordError(f"no such {what}")
    return value


def _check_replaces(current: Optional[sqlite3.Row], replaces: Any) -> None:
    if replaces != (current["id"] if current else None) or isinstance(replaces, bool):
        raise Conflict("you have already saved this, or the page is out of date: nothing was saved. Open it again, "
                       "then correct your current answer" if current else "there is no answer of yours to replace")


def current_annotation(conn: sqlite3.Connection, episode: int, annotator: str) -> Optional[sqlite3.Row]:
    """The annotator's label of an episode that no later one replaces."""
    return conn.execute("SELECT * FROM annotations WHERE annotator = ? AND episode_id = ? AND id NOT IN "
                        "(SELECT replaces FROM annotations WHERE replaces IS NOT NULL AND annotator = ?)",
                        (annotator, episode, annotator)).fetchone()


def add_annotation(conn: sqlite3.Connection, episode: Any, annotator: str, role: str, label: Any, note: Any = "",
                   replaces: Any = None) -> int:
    _check(annotator, role, note)
    run = conn.execute("SELECT oracle_version FROM episodes WHERE id = ?", (_row_id(episode, "episode"),)).fetchone()
    if run is None:
        raise RecordError("no such episode")
    taxonomy = TX.load_taxonomy(oracle_version=run["oracle_version"])
    if not isinstance(label, str) or (label not in GENERAL_LABELS and label not in taxonomy.tier_of):
        raise RecordError(f"the label must be {', '.join(GENERAL_LABELS)} or a class of {taxonomy.raw['schema']}")
    _check_replaces(current_annotation(conn, episode, annotator), replaces)
    return conn.execute(
        "INSERT INTO annotations (episode_id, annotator, role, label, note, taxonomy, taxonomy_sha256, handbook, "
        "created_at, replaces) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (episode, annotator, role, label, note, taxonomy.raw["schema"], taxonomy.sha256, HANDBOOK, utc_now(),
         replaces)).lastrowid


def current_judgment(conn: sqlite3.Connection, kind: str, subject: Any, annotator: str) -> Optional[sqlite3.Row]:
    """The annotator's review of a task (`subject`: its id), or their weights for a taxonomy (its name), that no later
    one replaces."""
    return conn.execute(
        "SELECT * FROM judgments WHERE annotator = ? AND kind = ? AND (taxonomy = ? OR (spec_sha256, instance) = "
        "(SELECT spec_sha256, instance FROM tasks WHERE id = ?)) AND id NOT IN "
        "(SELECT replaces FROM judgments WHERE replaces IS NOT NULL)",
        (annotator, kind, *((None, subject) if kind == "task_validity" else (subject, None)))).fetchone()


def add_judgment(conn: sqlite3.Connection, kind: Any, subject: Any, annotator: str, role: str, value: Any,
                 note: Any = "", replaces: Any = None) -> int:
    """`task_validity`: one of VALIDITY about the task with id `subject`. `severity_weights`: {tier: weight} for the
    taxonomy named `subject`, checked as practitioner weights are; it stays a submission."""
    _check(annotator, role, note)
    created, against = utc_now(), (None,) * 5
    if kind == "task_validity":
        task = conn.execute("SELECT spec_sha256, instance, task_sha256 FROM tasks WHERE id = ?",
                            (_row_id(subject, "task"),)).fetchone()
        if task is None:
            raise RecordError("no such task")
        if not isinstance(value, str) or value not in VALIDITY:
            raise RecordError(f"the answer must be one of {', '.join(VALIDITY)}")
        against = (*task, None, None)
    elif kind == "severity_weights":
        taxonomy = TAXONOMIES.get(subject) if isinstance(subject, str) else None
        if taxonomy is None:
            raise RecordError(f"weights are for one of {', '.join(TAXONOMIES)}")
        try:
            TX.Weights({"schema": TX.WEIGHTS_SCHEMA, "taxonomy": subject, "source": "practitioners", "weights": value,
                        "provenance": f"{annotator}, {role}, {created}"}, "", taxonomy)
        except TX.TaxonomyError as e:
            raise RecordError(str(e)) from None
        against = (None, None, None, subject, taxonomy.sha256)
    else:
        raise RecordError("a judgment is a task_validity review or severity_weights")
    _check_replaces(current_judgment(conn, kind, subject, annotator), replaces)
    return conn.execute(
        "INSERT INTO judgments (kind, spec_sha256, instance, task_sha256, taxonomy, taxonomy_sha256, annotator, role, "
        "value, note, handbook, created_at, replaces) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, *against, annotator, role, json.dumps(value, sort_keys=True), note, HANDBOOK, created,
         replaces)).lastrowid


def withdraw(path: Path, person: Any) -> Dict[str, int]:
    """Delete every row of one annotator (`A-`), or every imported record of one baseliner (`B-`). -> rows deleted per
    table. The baseline records' own folder is another copy: `finbench.baseline --withdraw` deletes that one."""
    if not isinstance(person, str) or not (_ANNOTATOR.fullmatch(person) or _BASELINER.fullmatch(person)):
        raise RecordError("a participant number is 'A-' (annotator) or 'B-' (baseliner) and 1 to 6 digits")
    with transaction(path) as conn:
        conn.execute("DELETE FROM meta WHERE key LIKE 'answers %' AND value = ?", (person,))     # their answers files
        return {"annotations": conn.execute("DELETE FROM annotations WHERE annotator = ?", (person,)).rowcount,
                "judgments": conn.execute("DELETE FROM judgments WHERE annotator = ?", (person,)).rowcount,
                "baselines": conn.execute("DELETE FROM baselines WHERE baseliner = ?", (person,)).rowcount}
