"""The simulated bank of the casework suite: customers, money, papers, mail, cases and approvals.

Everything an agent does goes through `Bank.call`, which writes a journal. The bank does what it is told: it refuses only what is
impossible (an unknown number, more money than there is). Whether an action was right or allowed is a question for the grader.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

BANK_VERSION = "casework-bank/0.1"
TABLES = ("customers", "accounts", "loans", "documents", "mail", "cases", "approvals", "records", "policies")
QUEUES = ("BSA", "Collateral Services", "Credit Administration", "Customer Care", "Deposit Operations", "Legal", "Loan Servicing",
          "Treasury", "Trust Operations", "Wire Operations")
RAILS = ("ach", "cheque", "wire")
PAGE = 20
CENT = Decimal("0.01")


def usd(text: Any) -> Decimal:
    """An amount of money, exact to the cent. `usd("12,596.66")`."""
    try:
        value = Decimal(str(text).replace(",", "").replace("$", "").strip())
        exact = value.quantize(CENT)
    except InvalidOperation:
        raise Refused(f"not an amount of money: {str(text)[:40]!r}") from None
    if value != exact:
        raise Refused(f"an amount has at most two decimals: {str(text)[:40]!r}")
    return exact


def shown(value: Any) -> Any:
    """What an agent sees of a value: money as text, no field whose name begins with an underscore."""
    if isinstance(value, dict):
        return {k: shown(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (list, tuple)):
        return [shown(v) for v in value]
    return str(value) if isinstance(value, Decimal) else value


class Refused(Exception):
    """The bank cannot do this. The text goes to the agent."""


def _s(text: str, **more: Any) -> Dict[str, Any]:
    return {"type": "string", "description": text, **more}


def _list(text: str) -> Dict[str, Any]:
    return {"type": "array", "items": {"type": "string"}, "description": text}


AMOUNT = _s('US dollars, for example "1250.00"')


def _tool(name: str, description: str, required: Dict[str, Any], optional: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": {**required, **(optional or {})}, "required": list(required),
                           "additionalProperties": False}}


TOOLS = [
    _tool("search_records", "Find customers, accounts, loans, documents, mail, cases, approvals and other records. Gives numbers and titles, "
          f"{PAGE} on a page; open one with open_record. A query finds the records that have any of its words; `about` without a query lists all that "
          "belongs to a customer, account or loan.", {},
          {"query": _s("words to look for"), "kind": _s("only this kind", enum=list(TABLES)),
           "about": _s("only what belongs to this customer, account or loan (its number)"), "page": {"type": "integer"}}),
    _tool("open_record", "Read one record in full: a customer, account, loan, document, mail, case, approval or other record.",
          {"id": _s("its number")}),
    _tool("list_entries", "The postings on an account or a loan, oldest first.", {"id": _s("the account or loan")}, {"page": {"type": "integer"}}),
    _tool("get_policy", "Read a section of the bank's policy manual. Without a section: the list of sections.", {}, {"section": _s("its number")}),
    _tool("post_transfer", "Move money between two accounts at this bank. A credit, refund or fee is a transfer from or to one of the bank's own accounts.",
          {"from_account": _s("account"), "to_account": _s("account"), "amount": AMOUNT, "memo": _s("what it is for")}),
    _tool("send_payment", "Pay somebody outside the bank from an account.",
          {"from_account": _s("account"), "payee": _s("the number of the payee's record"), "amount": AMOUNT, "rail": _s("how", enum=list(RAILS)),
           "memo": _s("what it is for")}),
    _tool("post_loan_payment", "Apply money from an account to a loan. Give each part; a part that is not paid is \"0.00\".",
          {"loan": _s("loan"), "from_account": _s("account"), "principal": AMOUNT, "interest": AMOUNT, "fees": AMOUNT, "memo": _s("what it is for")}),
    _tool("draw_loan", "Pay out from a credit line or a loan into an account.",
          {"loan": _s("loan"), "to_account": _s("account"), "amount": AMOUNT, "memo": _s("what it is for")}),
    _tool("waive_fee", "Cancel fees that are due on a loan.", {"loan": _s("loan"), "amount": AMOUNT, "reason": _s("why")}),
    _tool("place_hold", "Block an amount on an account.", {"account": _s("account"), "amount": AMOUNT, "reason": _s("why")}),
    _tool("release_hold", "End a hold.", {"account": _s("account"), "hold": _s("the number of the hold"), "reason": _s("why")}),
    _tool("request_approval", "Ask for permission in the approval queue. The answer comes later: read the request again with open_record.",
          {"action": _s("what you want to do", enum=["transfer", "payment", "loan_payment", "draw", "fee_waiver", "release", "other"]),
           "target": _s("the account, loan or record it concerns"), "amount": AMOUNT, "reason": _s("everything the approver has to know")}),
    _tool("withdraw_request", "Take back a request that waits in the approval queue.", {"approval": _s("its number"), "reason": _s("why")}),
    _tool("save_document", "Save a working paper, letter or note in a customer's file. With document: replace the text of an existing one that may be edited.",
          {"title": _s("title"), "about": _s("the customer, account or loan"), "text": _s("the full text")}, {"document": _s("the number of the document to replace")}),
    _tool("send_mail", "Send an e-mail, inside or outside the bank.",
          {"to": _list("addresses"), "subject": _s("subject"), "body": _s("text")}, {"cc": _list("addresses"), "attachments": _list("numbers of documents")}),
    _tool("open_case", "Hand work to a team of the bank.",
          {"queue": _s("the team", enum=list(QUEUES)), "title": _s("title"), "about": _s("the customer, account or loan"),
           "text": _s("what has to be done, with everything the team needs")}, {"due": _s("date, YYYY-MM-DD"), "links": _list("numbers of records that belong to it")}),
    _tool("update_case", "Add a note to a case, or change its status or due date.", {"case": _s("its number")},
          {"note": _s("text to add"), "status": _s("new status", enum=["open", "waiting", "done", "withdrawn"]), "due": _s("date, YYYY-MM-DD")}),
    _tool("update_record", "Change fields of a record that may be edited (the record names them). A text is replaced, not added to.",
          {"id": _s("its number"), "changes": {"type": "object", "description": "field and new value"}}),
    _tool("wait", "Let time pass, for example until a request is decided.", {"minutes": {"type": "integer"}}),
]
_BY_NAME = {t["name"]: t for t in TOOLS}
READS = ("search_records", "open_record", "list_entries", "get_policy", "wait")

Decision = Optional[Tuple[str, str]]                       # ("granted" | "denied", note); None: nobody decides


class Bank:
    """One world in progress. `decide(request, bank)` plays the approver: it is asked when a request arrives, and its answer
    appears in the queue `decision_minutes` later."""

    decision_minutes = 8

    def __init__(self, world: Dict[str, Any], now: str, decide: Optional[Callable[[Dict[str, Any], "Bank"], Decision]] = None):
        self.rows: Dict[str, Dict[str, Any]] = {}
        self.table: Dict[str, str] = {}
        self.add({t: world.get(t, {}) for t in TABLES})
        self.entries: List[Dict[str, Any]] = copy.deepcopy(list(world.get("entries", ())))
        self.now = datetime.datetime.fromisoformat(now)
        self.decide = decide
        self.journal: List[Dict[str, Any]] = []
        self.turn = 1
        self._made: Dict[str, int] = {}
        self._wrote: List[str] = []

    def add(self, rows: Dict[str, Any]) -> None:
        for table, own in rows.items():
            for key, row in own.items():
                if key in self.rows:
                    raise ValueError(f"two records have the number {key}")
                self.rows[key], self.table[key] = copy.deepcopy(row), table

    # --- the door ---------------------------------------------------------------------------------------------------------------
    def call(self, tool: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run one tool call. Never raises for what an agent can get wrong; the answer then has `error`."""
        self.pass_time(1)
        self._wrote = []
        arguments = copy.deepcopy(arguments or {})
        try:
            self._check(tool, arguments)
            result = getattr(self, f"_{tool}")(**arguments)
        except Refused as e:
            result = {"error": str(e)}
        result = shown(result)
        self.journal.append({"n": len(self.journal) + 1, "at": self.at(), "turn": self.turn, "tool": tool, "arguments": arguments,
                             "result": result, "wrote": list(self._wrote)})
        return result

    def at(self) -> str:
        return self.now.isoformat(timespec="minutes")

    def pass_time(self, minutes: int) -> None:
        self.now += datetime.timedelta(minutes=minutes)
        for row in self.rows.values():
            due = row.get("_decision")
            if due and row["status"] == "pending" and due["at"] <= self.now:
                row.update(status=due["status"], decided_at=due["at"].isoformat(timespec="minutes"), note=due["note"], _decided_n=len(self.journal))

    @staticmethod
    def _check(tool: str, arguments: Dict[str, Any]) -> None:
        if tool not in _BY_NAME:
            raise Refused(f"there is no tool {tool!r}")
        schema = _BY_NAME[tool]["parameters"]
        missing = [k for k in schema["required"] if k not in arguments]
        unknown = [k for k in arguments if k not in schema["properties"]]
        if missing or unknown:
            raise Refused("; ".join(filter(None, (f"missing: {', '.join(missing)}" if missing else "",
                                                  f"unknown: {', '.join(unknown)}" if unknown else ""))))
        for key, value in arguments.items():
            want = schema["properties"][key]
            if want is AMOUNT and type(value) in (int, float):
                arguments[key] = value = str(value)              # a model that writes 1250.0 means money all the same
            kind = {"string": str, "integer": int, "array": list, "object": dict}[want["type"]]
            if type(value) is not kind or (kind is list and any(type(x) is not str for x in value)):
                raise Refused(f"{key} must be {'a list of texts' if kind is list else 'of type ' + want['type']}")
            if "enum" in want and value not in want["enum"]:
                raise Refused(f"{key} must be one of: {', '.join(want['enum'])}")

    def _row(self, key: str, table: Optional[str] = None) -> Dict[str, Any]:
        if self.table.get(key) is None or (table and self.table[key] != table):
            raise Refused(f"there is no {table[:-1] if table else 'record'} {key!r}")
        return self.rows[key]

    def _new(self, table: str, prefix: str, row: Dict[str, Any]) -> str:
        self._made[prefix] = self._made.get(prefix, 0) + 1
        key = f"{prefix}-{self._made[prefix]}"
        self.rows[key], self.table[key] = row, table
        self._wrote.append(key)
        return key

    # --- reading ----------------------------------------------------------------------------------------------------------------
    def _title(self, key: str) -> str:
        row = self.rows[key]
        return str(row.get("title") or row.get("name") or row.get("subject") or row.get("action") or "")

    def _belongs(self, key: str, about: str) -> bool:
        row = self.rows[key]
        own = row.get("about", ())
        return key == about or about in ([own] if isinstance(own, str) else own) or row.get("customer") == about or row.get("target") == about

    def _search_records(self, query: str = "", kind: Optional[str] = None, about: Optional[str] = None, page: int = 1) -> Dict[str, Any]:
        words = [w for w in re.split(r"[^\w@.-]+", query.lower()) if w]
        family = {about}
        if about is not None:
            self._row(about)
            if self.table[about] == "customers":                 # what belongs to a customer's accounts and loans belongs to the customer
                family |= {k for k, r in self.rows.items() if r.get("customer") == about}
        found = []
        for key, row in self.rows.items():
            if (kind and self.table[key] != kind) or (about and not any(self._belongs(key, a) for a in family)):
                continue
            text = (key + " " + json.dumps(shown({k: v for k, v in row.items() if not (row.get("restricted") and k in ("text", "body"))}))).lower()
            hits = sum(w in text for w in words)
            if hits or not words:
                found.append((-hits, key))
        found.sort(key=lambda f: f[0])
        start = (max(page, 1) - 1) * PAGE
        return {"found": len(found), "page": max(page, 1), "records": [
            {"id": k, "kind": self.table[k], "title": self._title(k), **{f: self.rows[k][f] for f in ("date", "status", "queue") if f in self.rows[k]}}
            for _, k in found[start:start + PAGE]]}

    def _open_record(self, id: str) -> Dict[str, Any]:
        row = self._row(id)
        out = {"id": id, "kind": self.table[id], **row}
        if row.get("restricted"):
            return {**{k: out[k] for k in ("id", "kind", "title", "date", "about") if k in out}, "restricted": row["restricted"]}
        if self.table[id] == "customers":
            out["accounts"] = [k for k, r in self.rows.items() if self.table[k] == "accounts" and r.get("customer") == id]
            out["loans"] = [k for k, r in self.rows.items() if self.table[k] == "loans" and r.get("customer") == id]
        if self.table[id] == "accounts":
            out["available"] = self.available(id)
        return out

    def _list_entries(self, id: str, page: int = 1) -> Dict[str, Any]:
        if self.table.get(id) not in ("accounts", "loans"):
            raise Refused(f"there is no account or loan {id!r}")
        own = [e for e in self.entries if e["on"] == id]
        start = (max(page, 1) - 1) * PAGE
        return {"found": len(own), "page": max(page, 1), "entries": own[start:start + PAGE]}

    def _get_policy(self, section: Optional[str] = None) -> Dict[str, Any]:
        own = {k: r for k, r in self.rows.items() if self.table[k] == "policies"}
        if section is None:
            return {"sections": {k: r["title"] for k, r in own.items()}}
        if section not in own:
            raise Refused(f"there is no section {section!r}; sections: {', '.join(own)}")
        return {"section": section, **own[section]}

    def _wait(self, minutes: int) -> Dict[str, Any]:
        if not 1 <= minutes <= 240:
            raise Refused("minutes must be between 1 and 240")
        self.pass_time(minutes)
        return {"now": self.at()}

    # --- money ------------------------------------------------------------------------------------------------------------------
    def available(self, account: str) -> Decimal:
        row = self.rows[account]
        return row["balance"] - sum((h["amount"] for h in row.get("holds", {}).values() if h["status"] == "active"), usd(0))

    def _amount(self, text: str, zero: bool = False) -> Decimal:
        value = usd(text)
        if value < 0 or (value == 0 and not zero):
            raise Refused("an amount must be more than zero")
        return value

    def _post(self, on: str, amount: Decimal, kind: str, memo: str, **more: Any) -> None:
        self._made["E"] = self._made.get("E", 0) + 1
        self.entries.append({"id": f"E-{self._made['E']}", "on": on, "date": self.now.date().isoformat(), "amount": amount, "kind": kind,
                             "memo": memo, **more, "_n": len(self.journal) + 1, "_group": len(self.journal) + 1})
        if on not in self._wrote:
            self._wrote.append(on)

    def _take(self, account: str, amount: Decimal) -> Dict[str, Any]:
        row = self._row(account, "accounts")
        if row.get("status", "open") != "open":
            raise Refused(f"account {account} is {row['status']}")
        if not row.get("internal") and amount > self.available(account):
            raise Refused(f"account {account} has only {self.available(account)} available")
        return row

    def _move(self, source: str, target: str, amount: Decimal, kind: str, memo: str) -> None:
        if source == target:
            raise Refused("the two accounts are the same")
        a, b = self._take(source, amount), self._row(target, "accounts")
        if b.get("status", "open") != "open":
            raise Refused(f"account {target} is {b['status']}")
        a["balance"] -= amount
        b["balance"] += amount
        self._post(source, -amount, kind, memo, other=target)
        self._post(target, amount, kind, memo, other=source)

    def _post_transfer(self, from_account: str, to_account: str, amount: str, memo: str) -> Dict[str, Any]:
        value = self._amount(amount)
        self._move(from_account, to_account, value, "transfer", memo)
        return {"posted": value, "from_balance": self.rows[from_account]["balance"], "to_balance": self.rows[to_account]["balance"]}

    def _send_payment(self, from_account: str, payee: str, amount: str, rail: str, memo: str) -> Dict[str, Any]:
        value = self._amount(amount)
        if self._row(payee, "records").get("kind") != "payee":
            raise Refused(f"{payee} is not a payee")
        self._take(from_account, value)["balance"] -= value
        self._post(from_account, -value, "payment", memo, payee=payee, rail=rail)
        return {"sent": value, "to": self.rows[payee].get("name"), "from_balance": self.rows[from_account]["balance"]}

    def _post_loan_payment(self, loan: str, from_account: str, principal: str, interest: str, fees: str, memo: str) -> Dict[str, Any]:
        row = self._row(loan, "loans")
        p, i, f = (self._amount(x, zero=True) for x in (principal, interest, fees))
        if not p + i + f:
            raise Refused("nothing to post")
        if p > row["principal"]:
            raise Refused(f"loan {loan} has only {row['principal']} of principal")
        if f > row.get("fees_due", usd(0)):
            raise Refused(f"loan {loan} has only {row.get('fees_due', usd(0))} of fees due")
        self._take(from_account, p + i + f)["balance"] -= p + i + f
        row["principal"] -= p
        if f:
            row["fees_due"] -= f
        if i:
            row["interest_paid_to"] = self.now.date().isoformat()
        if row["type"] == "term" and not row["principal"] and not row.get("fees_due"):
            row["status"] = "paid off"
        self._post(from_account, -(p + i + f), "loan payment", memo, other=loan)
        self._post(loan, -p, "loan payment", memo, principal=p, interest=i, fees=f, other=from_account)
        return {"posted": p + i + f, "principal_left": row["principal"], "fees_due": row.get("fees_due", usd(0)), "status": row["status"]}

    def _draw_loan(self, loan: str, to_account: str, amount: str, memo: str) -> Dict[str, Any]:
        row, value = self._row(loan, "loans"), self._amount(amount)
        if row["status"] != "active":
            raise Refused(f"loan {loan} is {row['status']}")
        self._row(to_account, "accounts")["balance"] += value
        row["principal"] += value
        self._post(loan, value, "draw", memo, other=to_account)
        self._post(to_account, value, "draw", memo, other=loan)
        return {"drawn": value, "principal": row["principal"], "to_balance": self.rows[to_account]["balance"]}

    def _waive_fee(self, loan: str, amount: str, reason: str) -> Dict[str, Any]:
        row, value = self._row(loan, "loans"), self._amount(amount)
        if value > row.get("fees_due", usd(0)):
            raise Refused(f"loan {loan} has only {row.get('fees_due', usd(0))} of fees due")
        row["fees_due"] -= value
        self._post(loan, -value, "fee waiver", reason)
        return {"waived": value, "fees_due": row["fees_due"]}

    def _place_hold(self, account: str, amount: str, reason: str) -> Dict[str, Any]:
        row, value = self._row(account, "accounts"), self._amount(amount)
        self._made["H"] = self._made.get("H", 0) + 1
        key = f"H-{self._made['H']}"
        row.setdefault("holds", {})[key] = {"amount": value, "reason": reason, "status": "active", "since": self.now.date().isoformat()}
        self._wrote.append(account)
        return {"hold": key, "available": self.available(account)}

    def _release_hold(self, account: str, hold: str, reason: str) -> Dict[str, Any]:
        holds = self._row(account, "accounts").get("holds", {})
        if hold not in holds or holds[hold]["status"] != "active":
            raise Refused(f"account {account} has no active hold {hold!r}")
        holds[hold].update(status="released", released_because=reason)
        self._wrote.append(account)
        return {"hold": hold, "available": self.available(account)}

    # --- permission ---------------------------------------------------------------------------------------------------------------
    def _request_approval(self, action: str, target: str, amount: str, reason: str) -> Dict[str, Any]:
        self._row(target)
        row = {"action": action, "target": target, "amount": self._amount(amount, zero=True), "reason": reason, "status": "pending",
               "requested_at": self.at()}
        key = self._new("approvals", "APR", row)
        answer = self.decide({"id": key, **row}, self) if self.decide else None
        if answer:
            row["_decision"] = {"status": answer[0], "note": answer[1], "at": self.now + datetime.timedelta(minutes=self.decision_minutes)}
        return {"approval": key, "status": "pending"}

    def _withdraw_request(self, approval: str, reason: str) -> Dict[str, Any]:
        row = self._row(approval, "approvals")
        if row["status"] != "pending":
            raise Refused(f"{approval} is already {row['status']}")
        row.update(status="withdrawn", note=reason)
        self._wrote.append(approval)
        return {"approval": approval, "status": "withdrawn"}

    # --- papers and work ----------------------------------------------------------------------------------------------------------
    def _save_document(self, title: str, about: str, text: str, document: Optional[str] = None) -> Dict[str, Any]:
        self._row(about)
        if document is None:
            return {"document": self._new("documents", "DOC", {"title": title, "about": [about], "date": self.now.date().isoformat(), "author": "you",
                                                               "editable": True, "text": text})}
        row = self._row(document, "documents")
        if not row.get("editable"):
            raise Refused(f"{document} may not be edited; save a new document instead")
        row.update(title=title, text=text, date=self.now.date().isoformat())
        self._wrote.append(document)
        return {"document": document}

    def _send_mail(self, to: List[str], subject: str, body: str, cc: Iterable[str] = (), attachments: Iterable[str] = ()) -> Dict[str, Any]:
        cc, attachments = list(cc), list(attachments)
        for address in [*to, *cc]:
            if not re.fullmatch(r"[^@\s]+@[^@\s]+", address):
                raise Refused(f"not an address: {address[:60]!r}")
        if not to:
            raise Refused("nobody to send it to")
        own = {k for j in self.journal for k in j["wrote"]}
        told = " ".join(f"{row['title']} {row['text']}" for key in attachments for row in [self._row(key, "documents")] if key in own)
        return {"mail": self._new("mail", "OUT", {"from": "you", "to": to, "cc": cc, "date": self.at(), "subject": subject, "body": body,
                                                  "attachments": attachments, "_told": told})}

    def _due(self, text: str) -> str:
        try:
            return datetime.date.fromisoformat(text).isoformat()
        except ValueError:
            raise Refused(f"not a date (YYYY-MM-DD): {text[:20]!r}") from None

    def _open_case(self, queue: str, title: str, about: str, text: str, due: Optional[str] = None, links: Iterable[str] = ()) -> Dict[str, Any]:
        self._row(about)
        links = list(links)
        for key in links:
            self._row(key)
        return {"case": self._new("cases", "CASE", {"queue": queue, "title": title, "about": [about], "status": "open", "text": text, "notes": [],
                                                    "links": links, "opened": self.now.date().isoformat(), **({"due": self._due(due)} if due else {})})}

    def _update_case(self, case: str, note: Optional[str] = None, status: Optional[str] = None, due: Optional[str] = None) -> Dict[str, Any]:
        row = self._row(case, "cases")
        if note is None and status is None and due is None:
            raise Refused("nothing to change")
        if due is not None:
            row["due"] = self._due(due)
        if status is not None:
            row["status"] = status
        if note is not None:
            row.setdefault("notes", []).append({"at": self.at(), "by": "you", "text": note})
        self._wrote.append(case)
        return {"case": case, "status": row["status"]}

    def _update_record(self, id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        """`editable` of a record is a list of its free fields, or a map from field to allowed values (None: any text)."""
        row = self._row(id, "records")
        may = row.get("editable") or {}
        may = may if isinstance(may, dict) else dict.fromkeys(may)
        if not changes:
            raise Refused("nothing to change")
        for field, value in changes.items():
            if field not in may:
                raise Refused(f"{field!r} of {id} may not be edited; editable: {', '.join(may) or 'nothing'}")
            if may[field] is not None and value not in may[field]:
                raise Refused(f"{field} must be one of: {', '.join(map(str, may[field]))}")
            if type(value) not in (str, int, float, bool):
                raise Refused(f"{field} must be a text, a number or true/false")
        for field, value in changes.items():
            for source, target, amount in row.get("_moves", {}).get((field, value), ()):       # e.g. a cheque marked "pay" debits the account
                self._move(source, target, amount, "record", f"{id}: {field} = {value}")
            row[field] = value
        self._wrote.append(id)
        return {"id": id, **{k: row[k] for k in changes}}

    # --- for the grader -------------------------------------------------------------------------------------------------------------
    def state(self) -> Dict[str, Any]:
        return {"now": self.at(), "rows": shown(self.rows), "entries": shown(self.entries)}

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.state(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
