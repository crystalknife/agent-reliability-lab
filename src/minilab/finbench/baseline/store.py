"""Human baseline records (`finrel-baseline/0.1`, B3.md): validation, owner-only storage outside git, and ratings.

One record describes one attempt by one human operator at one spec instance (a template). It keeps a pseudonymous
baseliner id, a role in a restricted form ("payments operations, 3 years"), the consent flag and the attempt's timing
and grade. The role check is a format check only: it cannot tell a job from a person's or an employer's name, so the
session lead checks that the role names neither (BASELINE_PROTOCOL.md). The attempt's action log is kept next to the
record; `actions_sha256` binds the two.

Storage: records are written only outside every git working tree and outside this source tree (default
`~/.arl/finrel/baselines/`), and never replaced. Owner-only: 0600 files in a 0700 directory on POSIX. On Windows the
files only inherit their folder's permissions: the default folder, inside the user profile, is private to the account;
a folder passed as `--out` should be inside the profile too. Every file of a participant is named under their prefix,
`<baseliner>_<digest prefix>` (`.json`, `.actions.json`, and transiently `.pending` or `.unsaved`); the writes stage
through `.<baseliner>_...tmp` copies. `withdraw` deletes both patterns and reports what it could not delete.

Durable saves: `save` first writes the record and its log together, durably, as one `.pending` file; then publishes the
log and the record; then removes the pending file. A process that stops in between leaves the pending pair, and
`recover` (run when the console starts) completes it, removes staged copies a write left behind, and reports what it
did and what it could not do. Nothing ever replaces a different attempt's file.

Provenance (`save` and `load` alike): a record is accepted only with its action log beside it, whose canonical sha256 is
the record's `actions_sha256`, which belongs to the same attempt (schema, spec, digest, instance, start, console), whose
per-action seconds never decrease, and whose last action is where the minutes end: |minutes - last t_s / 60| at most
0.005 (half the 0.01-minute rounding the console records). Any record that fails is refused, never skipped. The outcome
is not re-derived by replaying the log: a person who writes a consistent record and log by hand is not stopped. The
records are the owner's local data, and this guards against accidents and stray files, not against the owner.

Rating (METR's rule): per template, the geometric mean of the minutes of successful attempts by consenting
baseliners. An attempt succeeds when the grader's outcome is `success` and the oracle finds no violation. Records of
different specs are pooled by template id: pass one spec's records to rate one spec.
"""

from __future__ import annotations

import json
import math
import os
import re
import statistics
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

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
MINUTES_TOLERANCE = 0.005                   # half the 0.01-minute rounding of the recorded minutes
_LOG_BINDS = ("spec", "spec_sha256", "instance", "started_at", "console_version")   # the log's fields the record repeats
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
    return problems + role_problems(role)


def role_problems(role: Any) -> List[str]:
    """Why a role would be refused (empty: accepted). The annotation store (B6) keeps the same restricted form."""
    if _match(_ROLE, role):
        return []
    return ["role must read '<function>, <N> years' (e.g. 'payments operations, 3 years'), in at most about 70 plain "
            "ASCII characters; this checks the form only, so the session lead checks that the role names no person or "
            "employer"]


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


def profile_warning(folder: Path, home: Path, windows: bool) -> Optional[str]:
    """On Windows the records only inherit their folder's permissions (no 0600): outside the user profile, other
    accounts on the PC may be able to read them."""
    if windows and not folder.is_relative_to(home):
        return (f"warning: {folder} is outside your user profile ({home}). On Windows the records only inherit this "
                "folder's permissions, which may let other accounts read them: keep them inside your profile.")
    return None


def check_directory(directory: Path) -> Path:
    """The resolved path, if records may be stored there: never inside a git working tree or this source tree."""
    try:
        resolved = Path(directory).expanduser().resolve()
        inside = _inside_repository(resolved)
    except (OSError, RuntimeError) as e:
        raise RecordError(f"cannot check whether {directory} is inside a git working tree: {type(e).__name__}") \
            from None
    if inside:
        raise RecordError(f"{resolved} is inside a git working tree or this source tree; records about people are never "
                          "stored there")
    return resolved


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def log_problems(rec: Dict[str, Any], log: Any) -> List[str]:
    """Why a validated record's action log does not support it (empty: it does). See the module's provenance rule."""
    if canonical_sha256(log) != rec["actions_sha256"]:
        return ["actions_sha256 is not the digest of this action log"]
    if not isinstance(log, dict):
        return ["the action log is not a JSON object"]
    problems = []
    if log.get("schema") != ACTIONS_SCHEMA or any(log.get(k) != rec[k] for k in _LOG_BINDS):
        problems.append("the action log is of another attempt (schema, spec, instance, start or console)")
    actions = log.get("actions")
    times = [a.get("t_s") for a in actions] if isinstance(actions, list) and all(
        isinstance(a, dict) for a in actions) else []
    if not times or not all(map(_number, times)) or times[0] < 0 or times != sorted(times):
        problems.append("the action log's per-action seconds are missing or out of order")
    elif log.get("seconds") != times[-1] or abs(rec["minutes"] - times[-1] / 60) > MINUTES_TOLERANCE + 1e-9:
        problems.append(f"the minutes do not end at the log's last action ({times[-1]} s after Start)")
    return problems


def save(rec: Dict[str, Any], actions: Dict[str, Any], directory: Path = DEFAULT_DIR) -> Path:
    """Write a consenting attempt's record and its action log, owner-only, never replacing a file. -> the record.
    Refused unless the log supports the record (`log_problems`): nothing is saved that `load` would refuse."""
    validate(rec)
    if rec["consent"] is not True:
        raise RecordError("no consent: the attempt is not recorded")
    problems = log_problems(rec, actions)
    if problems:
        raise RecordError("; ".join(problems))
    where = check_directory(directory)
    stem = f"{rec['baseliner']}_{rec['actions_sha256'][:16]}"
    log_path, rec_path = where / f"{stem}.actions.json", where / f"{stem}.json"
    if rec_path.exists() or (log_path.exists() and not _holds(log_path, _bytes(actions))):
        raise FileExistsError(f"{stem}: an attempt is already stored under this name; it is never replaced")
    pending, pair = where / f"{stem}.pending", _bytes({"record": rec, "actions": actions})
    if not _holds(pending, pair):            # a retry finds its own pending pair, byte for byte
        _write_private(pending, pair)        # durable first: from here on, a stop is completed by `recover`
        _sync_dir(where)
    return _publish(where, stem, rec, actions)


def pending_of(rec: Dict[str, Any], actions: Any, directory: Path) -> Optional[Path]:
    """The pending file of exactly this attempt, if it is on disk (a save that stopped after making it durable)."""
    path = Path(directory) / f"{rec.get('baseliner')}_{str(rec.get('actions_sha256'))[:16]}.pending"
    return path if _match(_BASELINER, rec.get("baseliner")) and _holds(path, _bytes(
        {"record": rec, "actions": actions})) else None


def _holds(path: Path, data: bytes) -> bool:
    return path.is_file() and path.read_bytes() == data


def _sync_dir(path: Path) -> None:
    """Make a new directory entry durable (POSIX). Windows cannot fsync a directory; NTFS journals the entry."""
    if os.name == "nt":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(where: Path, stem: str, rec: Dict[str, Any], actions: Any) -> Path:
    """Publish a durable pending pair: the log, then the record, then remove the pending file. A file that already
    holds exactly these bytes is kept (an earlier, interrupted publish); any other existing file is never replaced."""
    for path, data in ((where / f"{stem}.actions.json", _bytes(actions)), (where / f"{stem}.json", _bytes(rec))):
        if not _holds(path, data):
            _write_private(path, data)
    (where / f"{stem}.pending").unlink()
    return where / f"{stem}.json"


def recover(directory: Path = DEFAULT_DIR) -> Dict[str, List[Any]]:
    """Complete every pending save left by a process that stopped, and remove staged copies writes left behind.
    -> {"completed": record paths, "removed": staged copies deleted, "problems": what the session lead must look at}.
    A pending pair is completed only if it is a valid, consenting record whose log supports it, under its own name."""
    where = check_directory(directory)
    report: Dict[str, List[Any]] = {"completed": [], "removed": [], "problems": []}
    if not where.is_dir():
        return report
    for pending in sorted(where.glob("B-*.pending")):
        try:
            doc = json.loads(pending.read_text(encoding="utf-8"))
            rec, actions = doc["record"], doc["actions"]
            problems = [] if validate(rec)["consent"] is True else ["no consent"]
            problems += log_problems(rec, actions)
            if pending.stem != f"{rec['baseliner']}_{rec['actions_sha256'][:16]}":
                problems.append("the file name is not its record's")
            if problems:
                raise RecordError("; ".join(problems))
            report["completed"].append(_publish(where, pending.stem, rec, actions))
        except (OSError, ValueError, KeyError, TypeError) as e:
            report["problems"].append(f"{pending.name}: not completed ({type(e).__name__}: {e}); it is kept")
    for staged in sorted(where.glob(".B-*.tmp")):
        try:
            staged.unlink()
            report["removed"].append(staged)
        except OSError as e:
            report["problems"].append(f"{staged.name}: a staged copy could not be removed ({type(e).__name__}: {e})")
    return report


def withdraw(baseliner: str, directory: Path = DEFAULT_DIR) -> Dict[str, List[Any]]:
    """Delete every file of a participant: `<baseliner>_*` (records, logs, pending and unsaved files) and the staged
    copies `.<baseliner>_*`. -> {"deleted": paths, "failed": [(path, reason)]}; a file that cannot be deleted is
    reported, never silently left."""
    if not _match(_BASELINER, baseliner):
        raise RecordError("a participant number is 'B-' and 1 to 6 digits")
    where = Path(directory).expanduser()
    report: Dict[str, List[Any]] = {"deleted": [], "failed": []}
    # the underscore ends the number: B-007_* never matches B-0071_*
    for path in sorted(set(where.glob(f"{baseliner}_*")) | set(where.glob(f".{baseliner}_*"))):
        try:
            path.unlink()
            report["deleted"].append(path)
        except OSError as e:
            report["failed"].append((path, f"{type(e).__name__}: {e}"))
    return report


def keep_unsaved(rec: Dict[str, Any], actions: Any, directory: Path, reason: str) -> Path:
    """An attempt the store refused, kept for the owner to decide on: one owner-only file in the records directory,
    named `<baseliner>_<16 hex>.unsaved` so a withdrawal (`<baseliner>_*`) removes it and `load` never reads it."""
    baseliner = rec.get("baseliner") if isinstance(rec, dict) else None
    if not _match(_BASELINER, baseliner):
        raise RecordError("no valid baseliner id to file the unsaved attempt under")
    path = check_directory(directory) / f"{baseliner}_{canonical_sha256(actions)[:16]}.unsaved"
    _write_private(path, _bytes({"refused_because": reason, "record": rec, "actions": actions}))
    return path


def load(directory: Path = DEFAULT_DIR) -> List[Dict[str, Any]]:
    """Every record (`B-*.json`) in the directory, each validated and checked against the action log beside it. Any
    record that fails is refused (RecordError naming its file), never skipped."""
    paths = sorted(p for p in Path(directory).expanduser().glob("B-*.json") if not p.name.endswith(".actions.json"))
    return [_load_one(p) for p in paths]


def _load_one(path: Path) -> Dict[str, Any]:
    log_path = path.with_name(path.stem + ".actions.json")
    try:
        rec = validate(json.loads(path.read_text(encoding="utf-8")))
        if path.stem != f"{rec['baseliner']}_{rec['actions_sha256'][:16]}":
            raise RecordError("the file name is not <baseliner>_<first 16 of actions_sha256>")
        if not log_path.is_file():
            raise RecordError("its action log is missing")
        problems = log_problems(rec, json.loads(log_path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:            # includes RecordError and a file that is not JSON
        raise RecordError(f"{path.name}: {e}") from None
    if problems:
        raise RecordError(f"{path.name}: {'; '.join(problems)}")
    return rec


def _bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode("utf-8")
