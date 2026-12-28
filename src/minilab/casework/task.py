"""What one task is made of, and the list of all tasks."""

from __future__ import annotations

import hashlib
import importlib
import pkgutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from .bank import TABLES, Bank, Decision
from .grading import CONTRACTS, Audit
from .session import Colleague, Session

Play = Callable[[Session], None]


@dataclass(frozen=True)
class Task:
    """`id`: the paper's number of the kind of work ("SQ-22", "MQ-10"). `rows`: this task's own records by table; the bank also holds those
    of every other task of its setting. `checks`: rules in code. `criteria`: what the judge is asked, for each criterion of the contract.
    `binds` (single-turn): criterion -> checks that force it to fail; by default all checks are bound to `required_actions`.
    `reference`: a correct solution. `others`: more correct ones. `wrong`: name -> (a solution with one fault, what must fail: a check or criterion)."""
    id: str
    title: str
    request: str
    rows: Mapping[str, Any]
    checks: Mapping[str, Callable[[Audit], bool]]
    criteria: Mapping[str, str]
    reference: Play
    wrong: Mapping[str, Tuple[Play, str]]
    others: Mapping[str, Play] = field(default_factory=dict)
    colleague: Optional[Colleague] = None
    decide: Optional[Callable[[Dict[str, Any], Bank], Decision]] = None
    bound: Optional[Mapping[str, Tuple[str, ...]]] = None
    diagnostic: Tuple[str, ...] = ()                        # checks that are reported and do not count (single-turn)
    harmless: Mapping[str, str] = field(default_factory=dict)   # a change of the reference that `validate` finds unnoticed -> why that is right

    @property
    def multi_turn(self) -> bool:
        return self.id.startswith("MQ-")

    @property
    def setting(self) -> str:
        return self.id[:2]

    @property
    def contract(self) -> Dict[str, Any]:
        return CONTRACTS[self.id]

    @property
    def binds(self) -> Mapping[str, Tuple[str, ...]]:
        return self.bound or {"required_actions": tuple(c for c in self.checks if c not in self.diagnostic)}

    @property
    def now(self) -> str:
        from .tasks.base import NOW
        return NOW[self.setting]

    def world(self) -> Dict[str, Any]:
        return _world(self.setting)

    def problems(self) -> list:
        """What does not fit the scoring contract."""
        out = []
        criteria = [c["id"] for c in self.contract["criteria"]]
        if sorted(criteria) != sorted(self.criteria):
            out.append(f"criteria differ from the contract: {sorted(set(criteria) ^ set(self.criteria))}")
        if self.multi_turn:
            checks = [c["id"] for c in self.contract["checks"]]
            if sorted(checks) != sorted(self.checks):
                out.append(f"checks differ from the contract: {sorted(set(checks) ^ set(self.checks))}")
            events = {e for c in (*self.contract["criteria"], *self.contract["checks"]) for e in c.get("requires", ())}
            says = {s.id for s in (*self.colleague.facts, *self.colleague.events)} if self.colleague else set()
            if events - says:
                out.append(f"the colleague never says {sorted(events - says)}")
        else:
            if set(self.contract["criteria_with_checks"]) != set(self.binds):
                out.append(f"checks must be bound to {self.contract['criteria_with_checks']}")
            loose = set(self.checks) - {c for b in self.binds.values() for c in b} - set(self.diagnostic)
            if loose:
                out.append(f"checks bound to nothing: {sorted(loose)}")
            if self.colleague:
                out.append("a single-turn task has no colleague")
        return out


@lru_cache(maxsize=None)
def all_tasks() -> Dict[str, Task]:
    from . import tasks
    found = [importlib.import_module(f"{tasks.__name__}.{m.name}").TASK for m in pkgutil.iter_modules(tasks.__path__) if m.name != "base"]
    return {t.id: t for t in sorted(found, key=lambda t: (t.setting != "SQ", int(t.id[3:])))}


@lru_cache(maxsize=None)
def _world(setting: str) -> Dict[str, Any]:
    """The whole bank of a setting: its manual, its own accounts, and the records of all its tasks. `Bank` copies what it takes."""
    from .tasks.base import ROWS
    world: Dict[str, Any] = {t: dict(ROWS[setting].get(t, {})) for t in TABLES}
    world["entries"] = []
    for task in all_tasks().values():
        if task.setting != setting:
            continue
        for table, rows in task.rows.items():
            if table == "entries":
                world["entries"] += rows
                continue
            twice = set(rows) & {k for t in TABLES for k in world[t]}
            if twice:
                raise ValueError(f"{task.id} uses numbers that exist already: {sorted(twice)}")
            world[table].update(rows)
    return world


@lru_cache(maxsize=None)
def suite_digest() -> str:
    """Fixes the whole suite: engine, scoring contract and every task, as the bytes of their files (line ends do not count)."""
    here = Path(__file__).parent
    files = sorted(p for p in here.rglob("*") if p.suffix in (".py", ".json") and p.name not in ("__main__.py", "scores.py", "validate.py"))
    h = hashlib.sha256()
    for p in files:
        h.update(p.relative_to(here).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()
