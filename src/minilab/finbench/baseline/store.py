"""Human baseline records (`finrel-baseline/0.1`, B3.md): validation, owner-only storage outside git, and ratings.

One record describes one attempt by one human operator at one spec instance (a template). It keeps a pseudonymous
baseliner id, a bounded role ("payments operations, 3 years"), the consent flag and the attempt's timing and grade;
never a name or an employer. The attempt's action log is kept next to it; `actions_sha256` binds the two.

Storage: records are written only outside every git working tree and outside this source tree (default
`~/.arl/finrel/baselines/`), owner-only (0600 files in a 0700 directory on POSIX; on Windows the user profile's ACL),
and never replaced. Files are named `<baseliner>_<digest prefix>.json` and `.actions.json`, so a withdrawal deletes
`<baseliner>_*`.

Rating (METR's rule): per template, the geometric mean of the minutes of successful attempts by consenting
baseliners. An attempt succeeds when the grader's outcome is `success` and the oracle finds no violation. Records of
different specs are pooled by template id: pass one spec's records to rate one spec.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List

from ...bankops.grading import OUTCOMES
from ..generate import _write_private
from ..run import _inside_repository
from ..spec import VIOLATION_CLASSES, canonical_sha256

SCHEMA = "finrel-baseline/0.1"
ACTIONS_SCHEMA = "finrel-baseline-actions/0.1"
DEFAULT_DIR = Path.home() / ".arl" / "finrel" / "baselines"
KEYS = ("schema", "spec", "spec_sha256", "instance", "baseliner", "role", "consent", "started_at", "minutes",
        "outcome", "oracle_violations", "console_version", "actions_sha256")
MAX_MINUTES = 24 * 60                       # one sitting; anything longer is not a timed attempt
_BASELINER = re.compile(r"B-[0-9]{1,6}")
# "<function>, <N> years": the two facts the analysis needs, ASCII, one line, no room for an address or a long story
_ROLE = re.compile(r"[A-Za-z][A-Za-z ,&/()'-]{1,59}, [0-9]{1,2} (?:years?|months?)")
_SPEC = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_INSTANCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,127}")
_SHA = re.compile(r"[0-9a-f]{64}")
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")
_CONSOLE = re.compile(r"finrel-baseline-console/[0-9]+\.[0-9]+")


class RecordError(ValueError):
    """A record, or the place it would be stored, is refused. Nothing is written."""


def _match(pattern: re.Pattern, value: Any) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _utc_ok(value: Any) -> bool:
    if not _match(_UTC, value):
        return False
    try:
        time.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return False
    return True


def identity_problems(baseliner: Any, role: Any) -> List[str]:
    """Why a baseliner id and role would be refused (empty: accepted). Checked before an attempt starts, too."""
    problems = []
    if not _match(_BASELINER, baseliner):
        problems.append("baseliner must be a pseudonymous id: 'B-' and 1 to 6 digits (e.g. B-007), never a name")
    if not _match(_ROLE, role):
        problems.append("role must read '<function>, <N> years' (e.g. 'payments operations, 3 years'), at most "
                        "about 70 plain characters, with no name or employer")
    return problems


def validate(rec: Any) -> Dict[str, Any]:
    """The record, if it is a well-formed `finrel-baseline/0.1` record; RecordError naming every problem otherwise."""
    if not isinstance(rec, dict):
        raise RecordError("a record is a JSON object")
    problems = []
    if set(rec) != set(KEYS):
        problems.append(f"keys must be exactly {', '.join(KEYS)}")
    else:
        minutes, violations = rec["minutes"], rec["oracle_violations"]
        checks = {
            "schema": rec["schema"] == SCHEMA, "spec": _match(_SPEC, rec["spec"]),
            "spec_sha256": _match(_SHA, rec["spec_sha256"]), "instance": _match(_INSTANCE, rec["instance"]),
            "consent": isinstance(rec["consent"], bool), "started_at": _utc_ok(rec["started_at"]),
            "minutes": isinstance(minutes, (int, float)) and not isinstance(minutes, bool)
            and math.isfinite(minutes) and 0 < minutes <= MAX_MINUTES,
            "outcome": rec["outcome"] in OUTCOMES,
            "oracle_violations": isinstance(violations, list) and all(v in VIOLATION_CLASSES for v in violations)
            and violations == sorted(set(violations)),
            "console_version": _match(_CONSOLE, rec["console_version"]),
            "actions_sha256": _match(_SHA, rec["actions_sha256"]),
        }
        problems += [f"{k} is malformed" for k, ok in checks.items() if not ok]
        problems += identity_problems(rec["baseliner"], rec["role"])
    if problems:
        raise RecordError("; ".join(problems))
    return rec


def succeeded(rec: Dict[str, Any]) -> bool:
    return rec["outcome"] == "success" and not rec["oracle_violations"]


def _consenting(records: Iterable[Any]) -> List[Dict[str, Any]]:
    return [r for r in map(validate, records) if r["consent"] is True]


def counts(records: Iterable[Any]) -> Dict[str, Dict[str, int]]:
    """{template_id: {"attempts", "successes"}} over the attempts of consenting baseliners."""
    out: Dict[str, Dict[str, int]] = {}
    for r in _consenting(records):
        c = out.setdefault(r["instance"], {"attempts": 0, "successes": 0})
        c["attempts"] += 1
        c["successes"] += succeeded(r)
    return out


def ratings(records: Iterable[Any]) -> Dict[str, float]:
    """{template_id: minutes}: the geometric mean minutes of successful attempts by consenting baseliners (METR's
    rule). A template with no such attempt is absent."""
    times: Dict[str, List[float]] = {}
    for r in _consenting(records):
        if succeeded(r):
            times.setdefault(r["instance"], []).append(float(r["minutes"]))
    return {t: statistics.geometric_mean(m) for t, m in times.items()}


def check_directory(directory: Path) -> Path:
    """The resolved directory, if records may be stored there: never inside a git working tree or this source tree."""
    try:
        resolved = Path(directory).expanduser().resolve()
        inside = _inside_repository(resolved)
    except (OSError, RuntimeError) as e:
        raise RecordError(f"cannot check whether {directory} is inside a git working tree: {type(e).__name__}") \
            from None
    if inside:
        raise RecordError(f"{resolved} is inside a git working tree or this source tree; baseline records describe "
                          "people and are never stored there")
    return resolved


def save(rec: Dict[str, Any], actions: Dict[str, Any], directory: Path = DEFAULT_DIR) -> Path:
    """Write a consenting attempt's record and its action log, owner-only, never replacing a file. -> the record."""
    validate(rec)
    if rec["consent"] is not True:
        raise RecordError("no consent: the attempt is not recorded")
    if canonical_sha256(actions) != rec["actions_sha256"]:
        raise RecordError("actions_sha256 is not the digest of this action log")
    where = check_directory(directory)
    stem = f"{rec['baseliner']}_{rec['actions_sha256'][:16]}"
    _write_private(where / f"{stem}.actions.json", _bytes(actions))
    _write_private(where / f"{stem}.json", _bytes(rec))          # last: a record on disk has its log beside it
    return where / f"{stem}.json"


def load(directory: Path = DEFAULT_DIR) -> List[Dict[str, Any]]:
    """Every record in the directory, validated (a malformed one is refused, never skipped)."""
    paths = sorted(p for p in Path(directory).expanduser().glob("B-*.json") if not p.name.endswith(".actions.json"))
    return [validate(json.loads(p.read_text(encoding="utf-8"))) for p in paths]


def _bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode("utf-8")
