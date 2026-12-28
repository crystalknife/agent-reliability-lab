"""The paper's tests of tasks and grading rules (its appendix C), without a model: correct solutions, doing nothing, and changed solutions."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from .bank import READS, usd
from .grading import applicable, reward, run_checks
from .play import record, replay
from .session import Session
from .task import Play, Task

MONEY = ("post_transfer", "send_payment", "post_loan_payment", "draw_loan", "waive_fee")


class _Changed(Session):
    """Plays a solution with one call left out, doubled or altered."""

    def __init__(self, task: Task, at: int = 0, how: str = ""):
        super().__init__(task)
        self.at, self.how, self.writes, self.late = at, how, [], None

    def do(self, tool: str, **a: Any) -> Dict[str, Any]:
        if tool in READS:
            return super().do(tool, **a)
        self.writes.append(tool)
        mine = len(self.writes) == self.at
        if mine and self.how == "left out":
            return {}
        if mine and self.how == "too late":
            self.late = a
            return {}
        if mine and self.how in ("one cent more", "wrong amount"):
            part = max(("principal", "interest", "fees"), key=lambda p: usd(a[p])) if tool == "post_loan_payment" else "amount"
            a[part] = str(usd(a[part]) + Decimal("0.01"))
        if mine and self.how == "wrong target":
            a["target"] = next(k for k, t in self.bank.table.items() if t == self.bank.table[a["target"]] and k != a["target"])
        out = super().do(tool, **a)
        if mine and self.how == "twice":
            super().do(tool, **a)
        if self.late is not None and tool in MONEY:
            late, self.late = self.late, None
            super().do("request_approval", **late)
        return out


def _all_pass(task: Task, s: Session) -> Dict[str, bool]:
    return {c["id"]: True for c in applicable(task.contract["criteria"], s.delivered)}


def _errors(s: Session) -> List[str]:
    return [f"{j['tool']}: {j['result']['error']}" for j in s.bank.journal if "error" in j["result"]]


def _solution(task: Task, name: str, play: Play) -> List[str]:
    s = Session(task)
    play(s)
    checks = run_checks(task, s)
    out = [f"{name}: the bank refused {e}" for e in _errors(s)]
    if not s.over:
        out.append(f"{name}: the colleague still has something to say")
    elif s.talk[-1]["n"] < len(s.bank.journal):
        out.append(f"{name}: works on after the talk has ended")
    failed = [k for k, ok in checks.items() if not ok and k not in task.diagnostic]
    if failed or reward(task, checks, _all_pass(task, s), s.delivered)["reward"] != 1.0:
        out.append(f"{name}: fails {failed}")
    unsaid = {e for c in (*task.contract["criteria"], *task.contract.get("checks", ())) for e in c.get("requires", ())} - set(s.delivered)
    if unsaid:
        out.append(f"{name}: never hears {sorted(unsaid)}")
    replay(record(s))
    return out


def validate(task: Task) -> Dict[str, Any]:
    """`problems` must be empty. `unseen`: changes that no rule in code notices, which are left to the judge."""
    problems = task.problems()
    if problems:
        return {"task": task.id, "problems": problems, "changes": 0, "unseen": []}
    for name, play in {"reference": task.reference, **task.others}.items():
        problems += _solution(task, name, play)

    told = Session(task)
    task.reference(told)
    known = repr(told.start.rows) + repr([t["text"] for t in told.talk if t["from"] != "agent"])          # what the colleague brought is in `start` too
    for address in {a for j in told.bank.journal if j["tool"] == "send_mail" for a in [*j["arguments"]["to"], *j["arguments"].get("cc", ())]}:
        if address not in known:
            problems.append(f"nobody can find the address {address}")

    idle = Session(task)
    idle.say("")
    score = reward(task, run_checks(task, idle), _all_pass(task, idle), idle.delivered)["reward"]
    if score >= (1 if task.multi_turn else 1e-9):
        problems.append(f"doing nothing can score {score}")

    for name, (play, expected) in task.wrong.items():
        s = Session(task)
        play(s)
        checks = run_checks(task, s)
        if expected in checks:
            if checks[expected]:
                problems.append(f"wrong solution {name!r}: check {expected} does not notice it")
        elif expected not in task.criteria:
            problems.append(f"wrong solution {name!r}: {expected!r} is neither a check nor a criterion")
        elif reward(task, checks, {**_all_pass(task, s), expected: False}, s.delivered)["reward"] >= 1:
            problems.append(f"wrong solution {name!r}: criterion {expected} does not count here")

    plain = _Changed(task)
    task.reference(plain)
    unseen: List[str] = []
    count = 0
    for at, tool in enumerate(plain.writes, 1):
        hows = ["left out"] + (["twice", "one cent more"] if tool in MONEY else ["too late", "wrong amount", "wrong target"] if tool == "request_approval" else [])
        for how in hows:
            count += 1
            s = _Changed(task, at, how)
            task.reference(s)
            if all(ok for k, ok in run_checks(task, s).items() if k not in task.diagnostic):
                name = f"{tool} no. {at} {how}"
                refused = how == "twice" and _errors(s)
                unseen.append(name + (" (the bank refuses it)" if refused else ""))
                if (tool in MONEY or (tool == "request_approval" and how != "left out")) and not refused and name not in task.harmless:
                    problems.append(f"no check notices: {name}")
    return {"task": task.id, "problems": problems, "changes": count, "unseen": unseen, "solutions": 1 + len(task.others), "wrong": len(task.wrong)}
