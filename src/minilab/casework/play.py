"""Lets a model work on a task, writes down everything that happened, and plays a record again to see that it is true."""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Mapping, Optional

from minilab.bankops import models as m

from . import SUITE
from .bank import BANK_VERSION, TOOLS
from .grading import GRADER_VERSION, run_checks
from .session import MAX_CALLS, MAX_TURNS, TRIES, UNREADABLE, Reader, Session, Writer, clean, once_more, scripted_reader, scripted_writer
from .task import Task, all_tasks, suite_digest

SCHEMA = "casework-attempt/0.1"
SYSTEM = {
    "SQ": "You are an assistant in the operations department of Fernhollow Bank. Do the assignment completely with the tools: read what you need, do what has to be done, and write it down where it belongs. Follow the bank's "
          "policy manual (get_policy). Nobody can answer questions during the work. When everything is done, reply without a tool call: a short final report of what you did, what you found and what is still open.",
    "MQ": "You are an assistant to {name}, {role} at Kestrel Fork Bank. Work with the tools: read what you need, do what has to be done, and write it down where it belongs. Follow the bank's policy manual (get_policy). A reply "
          "without a tool call goes to {name} as a chat message and ends your turn; they answer, give information and may change what they want. What other teams and customers answer reaches you through {name}: write to them to hear it, waiting "
          "alone does not bring it. Approvals are given in the approval queue, not in the chat. "
          "When a message of yours asks nothing and they have nothing to add, the work is over: do what is still open before you send it.",
}


def system_prompt(task: Task) -> str:
    who = task.colleague
    text = SYSTEM[task.setting].format(name=who.name, role=who.role) if who else SYSTEM[task.setting]
    return f"{text} It is {task.now.replace('T', ', ')}. All money is in US dollars."


def play(task: Task, model_fn: Callable, config: Mapping[str, Any], reader: Reader = scripted_reader, writer: Writer = scripted_writer) -> Dict[str, Any]:
    """One attempt of a model. An unusable answer is asked for again, twice; after that it ends the attempt and is the model's, like a conversation
    that has become too long for it. A server that is gone, or has not answered once, raises `ModelError`: that attempt does not count."""
    s = Session(task, reader, writer)
    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt(task)}, {"role": "user", "content": task.request}]
    ended, asked_again, tried = None, 0, 0
    while ended is None:
        try:
            out = clean(model_fn(messages, TOOLS, once_more(config, tried)))
        except (*UNREADABLE, m.RequestRejectedError) as e:
            if len(messages) == 2 and not isinstance(e, m.InvalidToolCallError):
                raise
            if isinstance(e, m.RequestRejectedError):
                ended = f"the server refused the conversation, most likely as too long (HTTP {e.status})"
            elif tried + 1 == TRIES:
                ended = f"unusable answer of the model, asked {TRIES} times: {e.kind}"
            else:
                tried, asked_again = tried + 1, asked_again + 1
            continue
        tried = 0
        for call in out.get("calls") or ([out] if "tool" in out else []):
            result = s.bank.call(call["tool"], call.get("arguments"))
            messages += [{"role": "assistant", "content": {"tool": call["tool"], "arguments": call.get("arguments") or {}}},
                         {"role": "user", "content": "observation: " + json.dumps(result, ensure_ascii=False)}]
            if len(s.bank.journal) >= MAX_CALLS:
                ended = "limit of tool calls"
                break
        if "final" in out:
            reply = s.say(out["final"])
            messages.append({"role": "assistant", "content": out["final"]})
            if s.over:
                ended = "finished"
            elif s.bank.turn > MAX_TURNS:
                ended = "limit of turns"
            else:
                messages.append({"role": "user", "content": reply})
    return {**record(s, ended), "asked_again": asked_again}


def record(s: Session, ended: str = "finished") -> Dict[str, Any]:
    return {"schema": SCHEMA, "suite": SUITE, "suite_digest": suite_digest(), "bank": BANK_VERSION, "grader": GRADER_VERSION, "task": s.task.id, "ended": ended,
            "talk": s.talk, "journal": s.bank.journal, "delivered": s.delivered, "final_state": s.bank.digest(), "checks": run_checks(s.task, s)}


class NotTheSame(Exception):
    """The record does not play again as it is written."""


def replay(rec: Mapping[str, Any]) -> Session:
    """Runs the recorded calls and messages through a fresh bank and compares every answer, the final state and every check."""
    if rec["suite_digest"] != suite_digest():
        raise NotTheSame("the record was made with another version of the suite")
    task = all_tasks()[rec["task"]]
    said = [t for t in rec["talk"] if t["from"] == "agent"]
    answers = iter([t for t in rec["talk"][1:] if t["from"] == "colleague"])
    current: Dict[str, Any] = {}

    def reader(message: str, facts: Any) -> List[str]:
        current.clear()
        current.update(next(answers, {}))
        return current.get("asked", [])

    s = Session(task, reader, lambda who, message, texts: current.get("text", ""))
    for n in range(len(rec["journal"]) + 1):
        while said and said[0]["n"] == n:
            s.say(said.pop(0)["text"])
        if n < len(rec["journal"]):
            j = rec["journal"][n]
            if json.loads(json.dumps(s.bank.call(j["tool"], j["arguments"]))) != j["result"]:
                raise NotTheSame(f"call {j['n']} ({j['tool']}) gives another answer")
    again = json.loads(json.dumps(record(s, rec["ended"])))
    for part in ("journal", "talk", "delivered", "final_state", "checks"):
        if again[part] != rec[part]:
            raise NotTheSame(f"{part} differs")
    if (rec["ended"] == "finished") != s.over:
        raise NotTheSame("the end differs")
    s.reader, s.writer = scripted_reader, scripted_writer               # the recorded answers are used up: `work` goes on from here
    return s
