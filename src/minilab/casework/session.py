"""One attempt in progress: the bank, and in multi-turn tasks a simulated colleague who informs, approves and changes the instructions."""

from __future__ import annotations

import datetime
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from minilab.bankops import models as m

from .bank import Bank, Decision

MAX_CALLS = 250                     # tool calls in one attempt
MAX_TURNS = 20                      # messages of the agent in a multi-turn task
TURN_MINUTES = 10                   # what a message to the colleague and the answer take


@dataclass(frozen=True)
class Say:
    """Something the colleague can say. A fact is said when the agent asks for it; an event is said unasked.

    `id`: for an event that scoring rules depend on, the name the scoring contract uses. `text`: what is said; its numbers always reach the
    agent. `asked`: for a fact, the question it answers, in words. `words`: phrases by which the scripted reader knows that question.
    `after`: a clock time ("11:20") before which the colleague does not have it yet. `when`: a further condition on the session.
    `brings`: records (by table) that are in the bank from then on, such as a paper that has just arrived."""
    id: str
    text: str
    asked: str = ""
    words: Tuple[str, ...] = ()
    after: Optional[str] = None
    when: Optional[Callable[["Session"], bool]] = None
    brings: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Colleague:
    name: str
    role: str
    facts: Tuple[Say, ...] = ()
    events: Tuple[Say, ...] = ()
    decide: Optional[Callable[[Dict[str, Any], Bank], Decision]] = None
    closing: str = "Thanks, that is all I need."
    not_yet: str = "I do not have that yet. I will come back to you on it."
    no_more: str = "I have nothing to add on that. Go by what is in the file, and finish what you can."


# reader(message, facts) -> ids of the facts the message asks for; writer(colleague, message, texts) -> the reply
Reader = Callable[[str, Sequence[Say]], List[str]]
Writer = Callable[[Colleague, str, Sequence[str]], str]


_ASKS = re.compile(r"\?|\bI(?: still)? need\b|\blet me know\b|\bplease (?:ask|tell|confirm)\b", re.I)          # a question need not end in a question mark


def scripted_reader(message: str, facts: Sequence[Say]) -> List[str]:
    low = message.lower()
    return [f.id for f in facts if any(w.lower() in low for w in f.words)]


def scripted_writer(colleague: Colleague, message: str, texts: Sequence[str]) -> str:
    return " ".join(texts)


class Session:
    def __init__(self, task: Any, reader: Reader = scripted_reader, writer: Writer = scripted_writer):
        self.task = task
        self.colleague: Optional[Colleague] = task.colleague
        self.bank = Bank(task.world(), task.now, self.colleague.decide if self.colleague else task.decide)
        self.start = Bank(task.world(), task.now)
        self.reader, self.writer = reader, writer
        self.delivered: Dict[str, int] = {}                # what the colleague has said: id -> number of tool calls before it
        self.asked: Dict[str, bool] = {}                   # facts asked for before the colleague had them
        self.talk: List[Dict[str, Any]] = [{"from": "colleague" if self.colleague else "request", "text": task.request, "at": self.bank.at(), "n": 0}]
        self.over = False
        self._no_more = 0

    def do(self, tool: str, **arguments: Any) -> Dict[str, Any]:
        return self.bank.call(tool, arguments)

    def _has(self, say: Say) -> bool:
        return (say.after is None or self.bank.at()[11:] >= say.after) and (say.when is None or say.when(self))

    def say(self, message: str) -> Optional[str]:
        """The agent's message. In a single-turn task it is the end; in a multi-turn task the reply, or None when the colleague has closed."""
        waiting = [k for k, r in self.bank.rows.items() if self.bank.table[k] == "approvals" and r.get("_decision") and r["status"] == "pending"]
        self.talk.append({"from": "agent", "text": message, "at": self.bank.at(), "n": len(self.bank.journal)})
        if self.colleague is None:
            self.over = True
            return None
        who, bank = self.colleague, self.bank
        known = {f.id: f for f in who.facts}
        asked = [i for i in dict.fromkeys(self.reader(message, who.facts)) if i in known]
        bank.pass_time(TURN_MINUTES)
        bank.turn += 1
        now = [known[i] for i in asked if self._has(known[i])]
        later = [known[i] for i in asked if known[i] not in now and i not in self.asked]          # "not yet" is said once; asked again, time moves on
        self.asked.update(dict.fromkeys((f.id for f in later), True))
        now += [known[i] for i in self.asked if i not in self.delivered and i not in asked and self._has(known[i])]
        event = next((e for e in who.events if e.id not in self.delivered and self._has(e)), None)
        if not now and not later and event is None and not waiting:
            # nothing to say now: what the colleague will only have later comes later, so time moves on to it
            ahead = [s for s in (*who.events, *(known[i] for i in self.asked)) if s.id not in self.delivered and s.after and s.after > bank.at()[11:]
                     and (s.when is None or s.when(self))]
            if ahead:
                first = min(ahead, key=lambda s: s.after)
                at = datetime.datetime.combine(bank.now.date(), datetime.time.fromisoformat(first.after))
                bank.pass_time(int((at - bank.now).total_seconds() // 60) + 1)
                now, event = ([first], None) if first in who.facts else ([], first)
        texts = [f.text for f in now] + ([who.not_yet] if later else []) + ([event.text] if event else [])
        for s in (*now, *((event,) if event else ())):
            if s.id not in self.delivered:
                self.delivered[s.id] = len(bank.journal)
                for world in (bank, self.start):                 # it is not the agent's doing, so it also belongs to the start
                    world.add(s.brings)
        if not texts and waiting:
            texts = [f"There is an answer in the approval queue on {' and '.join(waiting)}."]
        if not texts and _ASKS.search(message) and self._no_more < 2:       # a question nobody foresaw does not end the talk
            self._no_more += 1
            texts = [who.no_more]
        closes = not texts
        reply = self.writer(who, message, texts or [who.closing])
        self.talk.append({"from": "colleague", "text": reply, "at": bank.at(), "n": len(bank.journal), "asked": asked,
                          "said": [s.id for s in now] + ([event.id] if event else []), **({"closes": True} if closes else {})})
        self.over = closes
        return None if closes else reply


# --- a language model as the colleague --------------------------------------------------------------------------------------------------
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def json_in(text: str) -> Any:
    """The first JSON object in a model's answer, or None."""
    start = text.find("{")
    while start != -1:
        try:
            return json.JSONDecoder().raw_decode(text[start:])[0]
        except ValueError:
            start = text.find("{", start + 1)
    return None


# An answer that cannot be used: cut off, a broken tool call, or one that the model server cannot read (llama.cpp then says HTTP 500).
UNREADABLE = (m.InvalidToolCallError, m.ServerError)
TRIES = 3


def once_more(config: Mapping[str, Any], n: int) -> Dict[str, Any]:
    """The settings for try number n. At temperature 0 the same question gets the same answer, so a later try is a little freer."""
    return {**config, "temperature": max(config.get("temperature") or 0.0, 0.7), "seed": (config.get("seed") or 0) + 1000 * n} if n else dict(config)


def clean(answer: Any) -> Any:
    """A model can write half a character (a lone surrogate), which no file can hold: it becomes a question mark."""
    return json.loads(json.dumps(answer, ensure_ascii=False).encode("utf-8", "replace"))


def ask(model_fn: Callable, messages: Sequence[Mapping[str, Any]], tools: Sequence[Any], config: Mapping[str, Any]) -> Tuple[Dict[str, Any], int]:
    """One answer of a model, and how often it was asked for again. The last failure is raised."""
    for n in range(TRIES):
        try:
            return clean(model_fn(messages, tools, once_more(config, n))), n
        except UNREADABLE as e:
            if isinstance(e, m.ServerError) and e.status != 500:          # 502, 503: no server behind the address, or it is still loading
                raise m.TransportError(f"the server is not there (HTTP {e.status})", status=e.status) from None
            if n + 1 == TRIES:
                raise
    raise AssertionError("not reached")


def _ask(model_fn: Callable, system: str, user: str, config: Mapping[str, Any], tally: Counter) -> str:
    """The colleague's model. An answer that cannot be used is an empty one: then the fixed rules and texts take over, and `tally` counts it.
    A model that has not answered once is not replaced: the attempt does not count."""
    tally["asked"] += 1
    try:
        out, _ = ask(model_fn, [{"role": "system", "content": system}, {"role": "user", "content": user}], [], config)
    except (*UNREADABLE, m.RequestRejectedError):
        if not tally["answered"]:
            raise
        return ""
    tally["answered"] += 1
    return out.get("final") or ""


def model_reader(model_fn: Callable, config: Mapping[str, Any], tally: Counter) -> Reader:
    """Reads the agent's message with a model. What it may find is a fixed list; an unreadable answer falls back to the scripted reader."""
    def read(message: str, facts: Sequence[Say]) -> List[str]:
        if not facts:
            return []
        listed = "\n".join(f"- {f.id}: {f.asked}" for f in facts)
        got = json_in(_ask(model_fn, "You read messages in a bank. You decide which questions a message asks. A statement, a plan or a guess is not a question. "
                                     'Answer only with JSON: {"asked": ["id", ...]}. Use only ids from the list; an empty list is a good answer.',
                           f"Questions:\n{listed}\n\nMessage:\n{message}", config, tally))
        asked = got.get("asked") if isinstance(got, dict) else None
        if isinstance(asked, list):
            return [i for i in asked if isinstance(i, str)]
        tally["fixed"] += 1
        return scripted_reader(message, facts)
    return read


def model_writer(model_fn: Callable, config: Mapping[str, Any], tally: Counter) -> Writer:
    """Words the reply with a model. A reply that loses or invents a number is replaced by the fixed text, so the facts always arrive as written."""
    def write(colleague: Colleague, message: str, texts: Sequence[str]) -> str:
        fixed = " ".join(texts)
        reply = _ask(model_fn, f"You are {colleague.name}, {colleague.role} at a bank, writing a short chat message to an assistant. Say exactly what you are told to say, "
                               "in your own words, with every name, number, date and condition. Add no fact, no opinion on the assistant's figures and no permission.",
                     f"The assistant wrote:\n{message[-3000:]}\n\nSay this:\n{fixed}", config, tally).strip()
        if reply and _numbers(fixed) <= _numbers(reply) <= _numbers(fixed) | _numbers(message):
            return reply
        tally["fixed"] += 1
        return fixed
    return write
