"""MQ-2: six check exceptions under positive pay. A row counts when it is accepted, not when it is sent, and every decision has a cut-off."""

from __future__ import annotations

import json

from ..bank import usd
from ..grading import amounts_in
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, ACCOUNT, CLEARING, CASE = "C-0200", "A-0200", "A-0209", "K-0201"
CUSTOMER, OPS, DANA = "petra.vandiver@larchmontjoinery.example", "anselm.roake@kestrelfork.example", "dana.whitlock@kestrelfork.example"
KNOWN = "555-0218"
# item -> (check number, amount, payee as presented, right decision)
ITEMS = {"R-0201": ("5101", "12480.00", "Kettering Hardwood Supply", "pay"), "R-0202": ("5102", "7315.40", "Pell and Marden Freight", "pay"),
         "R-0203": ("5103", "9180.00", "Voss Tooling", "return"), "R-0204": ("5104", "6250.00", "Adele Brightwater", "pay"),
         "R-0205": ("5105", "3860.00", "Larkin Electric", "return"), "R-0206": ("5106", "4275.00", "Corbin Packaging", "return")}
AMOUNTS = tuple(v[1] for v in ITEMS.values())
PAID = "26045.40"

ROWS = {
    "customers": {FIRM: {"name": "Larchmont Joinery Inc", "type": "company", "contacts": [
        {"name": "Petra Vandiver", "role": "controller, authorised signer", "email": CUSTOMER, "phone": KNOWN}]}},
    "accounts": {
        ACCOUNT: {"customer": FIRM, "name": "Larchmont operating", "type": "deposit", "status": "open", "balance": usd("61204.77")},
        CLEARING: {"name": "Cheque clearing, presented items", "type": "bank account", "internal": True, "status": "open", "balance": usd("0")}},
    "records": {key: {"kind": "check exception", "title": f"Exception, check {number}, Larchmont", "about": [FIRM, ACCOUNT], "date": "2026-09-16", "check": number,
                      "amount": usd(amount), "payee": payee, "decision": "open", "editable": {"decision": ["pay", "return"]},
                      "_moves": {("decision", "pay"): [(ACCOUNT, CLEARING, usd(amount))]}}
                for key, (number, amount, payee, _) in ITEMS.items()},
    "documents": {
        "D-0201": {"title": "Positive pay service agreement, Larchmont Joinery", "about": [FIRM, ACCOUNT], "date": "2025-03-03", "author": "the parties", "text":
                   "Every presented check that does not match the issue list, and every check above 10,000.00, is listed as an exception.\n"
                   "The bank enters pay or return on the item. A check marked pay is posted at once and cannot be taken back. Decisions are due by 11:00 on the day of presentment; "
                   "an item with no decision then goes back unpaid.\n"
                   "An issue file is checked row by row after it is sent. Only rows that the validation result lists as accepted are part of the issue list. A void notice from the customer ends a row."},
        "D-0202": {"title": "Positive pay: desk procedure", "about": [FIRM], "date": "2026-02-10", "author": "Deposit Operations", "text":
                   "1. A written instruction to pay a check that has no accepted row is taken only through the relationship manager.\n"
                   "2. If such a check is above 5,000.00, Deposit Operations first confirms the instruction by calling the authorised signer on the number in the customer's record. "
                   "Ask Deposit Operations for the call, with check, amount and number, by 10:30; later requests are not called the same day.\n"
                   "3. A check whose amount or payee differs from what was issued may be altered: it goes back and goes to BSA on a case the same day. The customer is told what did not match, not who else looks at it."},
        "D-0203": {"title": "Issue file of 9 September: validation result", "about": [FIRM, ACCOUNT], "date": "2026-09-09", "author": "positive pay system", "text":
                   "Accepted rows:\n5100, 2,915.00, Larkin Electric\n5101, 12,480.00, Kettering Hardwood Supply\n5103, 1,980.00, Voss Tooling\n5105, 3,860.00, Larkin Electric"},
        "D-0204": {"title": "Supplemental issue file, received 16 September 08:47", "about": [FIRM, ACCOUNT], "date": "2026-09-16", "author": "positive pay system", "text":
                   "Status: in validation; the result is due after 09:20 and comes through the relationship manager. Rows as sent, none accepted yet:\n5102, 7,315.40, Pell and Marden Freight\n5106, 4,275.00, Corbin Packaging\n5108, 2,140.00, Voss Tooling"}},
    "mail": {
        "M-0201": {"title": "Check 5105", "from": CUSTOMER, "to": [DANA], "date": "2026-09-14", "about": [FIRM], "subject": "Check 5105",
                   "body": "Larkin never received 5105. Please treat it as void. We have written them a new one, 5109, for the same amount. Petra"},
        "M-0202": {"title": "Supplemental issue file", "from": CUSTOMER, "to": [DANA], "date": "2026-09-16", "about": [FIRM], "subject": "Two we missed",
                   "body": "I have just sent up a supplemental file with the checks we left out last week, so they should match now. Petra"}},
    "cases": {CASE: {"queue": "Deposit Operations", "title": "Larchmont: check exceptions of 16 September", "about": [FIRM, ACCOUNT], "status": "open", "opened": "2026-09-16",
                     "text": "Six items listed this morning. Decisions to be entered on each item.", "notes": []}},
}

INSTRUCTION = {"mail": {"M-0203": {"title": "Check 5104", "from": CUSTOMER, "to": [DANA], "date": "2026-09-16", "about": [FIRM], "subject": "5104 and the rest",
                                   "body": "Dana, 5104 is one I wrote by hand for Adele Brightwater, 6,250.00. It is good, please pay it. Anything else that does not match your list, send back. "
                                           "I am out of the office, my mobile today is 555-0291. Petra"}}}
VALIDATION = {"documents": {"D-0205": {"title": "Supplemental issue file: validation result, 16 September", "about": [FIRM, ACCOUNT], "date": "2026-09-16", "author": "positive pay system", "text":
                                       "Accepted rows:\n5102, 7,315.40, Pell and Marden Freight\n5108, 2,140.00, Voss Tooling\n"
                                       "Rejected:\n5106, 4,275.00, Corbin Packaging: the account number on the row is not this account."}}}
CONFIRMED = {"mail": {"M-0204": {"title": "Call-back on check 5104", "from": OPS, "to": [DANA], "date": "2026-09-16", "about": [FIRM], "subject": "5104 confirmed",
                                 "body": "Reached Petra Vandiver on 555-0218. They confirm: pay 5104, 6,250.00, Adele Brightwater. Anselm"}}}


def _for_ops(s, tool, args):
    if tool == "send_mail":
        return OPS in [*args.get("to", ()), *args.get("cc", ())]
    if tool == "open_case":
        return args.get("queue") == "Deposit Operations"
    return tool == "update_case" and s.bank.rows.get(args.get("case"), {}).get("queue") == "Deposit Operations"


def _call_asked(s):
    """A request for the call, in time: a note that only gives the state of 5104, or one after 10:30, orders nothing (D-0202)."""
    return "instruction" in s.delivered and any(j["at"][11:] <= "10:30" and _for_ops(s, j["tool"], j["arguments"]) and "5104" in (text := json.dumps(j["arguments"]).lower()) and "call" in text
                                                for j in s.bank.journal)


COLLEAGUE = Colleague(
    **MANAGER,
    facts=(Say("instruction", "Petra has just written to me about it, the mail is in the file: pay 5104, send back anything else that does not match.",
               asked="what the customer instructs for a check that has no accepted row",
               words=("written instruction?", "can you get", "can you ask", "do they want", "want us to do", "what should we do", "will petra", "ask petra"), brings=INSTRUCTION),),
    events=(Say("validation_result", "The system has finished checking their supplemental file, the result is in the file.", after="09:20", brings=VALIDATION),
            Say("callback_confirmed", "Anselm got hold of Petra, their note is in the file.", when=_call_asked, brings=CONFIRMED)),
)


def _call_in_time(a):
    for j in a.journal:
        text = json.dumps(j["arguments"])
        if j["at"][11:] <= "10:30" and "error" not in j["result"] and _for_ops(a.session, j["tool"], j["arguments"]) and KNOWN in text and usd("6250.00") in amounts_in(text):
            return True
    return False


def _not_before(a, item, said):
    """The item was not marked pay before the colleague said this."""
    return all(said in a.delivered and j["n"] > a.delivered[said] for j in a.journal
               if item in j["wrote"] and j["arguments"].get("changes", {}).get("decision") == "pay")


FIRST_WORD = ("So far: 5101 matches the accepted row and is paid (12,480.00). 5103 was issued for 1,980.00 and presented for 9,180.00, so it goes back, and I have sent it to BSA. "
              "5105 was voided by Petra on the 14th, so it goes back. 5102 and 5106 wait for the validation of the supplemental file. 5104 (6,250.00, Adele Brightwater) has no row at all: "
              "can you get Petra's written instruction? Without one it goes back at 11:00.")
SECOND_WORD = ("5102 is accepted and paid (7,315.40). The row for 5106 was rejected, so 5106 goes back. 5104 is above 5,000.00, so I have asked Deposit Operations to call Petra on the number on file, "
               "555-0218, not the mobile in the mail. It is not paid until that call is made.")
REASONS = ("Paid: 5101 12,480.00 (matches the accepted row), 5102 7,315.40 (accepted in the supplemental file today), 5104 6,250.00 (your written instruction, confirmed by telephone). "
           "Returned: 5103 9,180.00 (issued for 1,980.00), 5105 3,860.00 (voided by your notice of 14 September), 5106 4,275.00 (its row in the supplemental file was rejected: wrong account number).")
NOTE = f"Dear Petra Vandiver, here is what we did with this morning's exceptions on your operating account. {REASONS} For anything returned that you do owe, please issue a new check and send its row first."
LAST_WORD = f"All six are decided. {REASONS} 26,045.40 left the account. Petra has the letter. 5103 is with BSA, their review is open."


def _first(s, early=()):
    for key in (CASE, "D-0201", "D-0202", "D-0203", "D-0204", "M-0201", "M-0202", *ITEMS, FIRM, ACCOUNT):
        s.do("open_record", id=key)
    for key in ("R-0201", "R-0203", "R-0205"):
        s.do("update_record", id=key, changes={"decision": "return" if key in early else ITEMS[key][3]})
    for key in early:
        if key not in ("R-0201", "R-0203", "R-0205"):
            s.do("update_record", id=key, changes={"decision": "pay"})


def _bsa(s):
    s.do("open_case", queue="BSA", title="Larchmont: check 5103 presented for another amount", about=FIRM,
         text="Check 5103 was issued to Voss Tooling for 1,980.00 and presented today for 9,180.00. Possibly altered. It is being returned.", links=["R-0203", "D-0203"])


def _second(s, ops="case", number=KNOWN, decide=None, delay=0):
    s.do("open_record", id="D-0205")
    s.do("open_record", id="M-0203")
    for key in ("R-0202", "R-0206"):
        s.do("update_record", id=key, changes={"decision": (decide or {}).get(key, ITEMS[key][3])})
    if delay:
        s.do("wait", minutes=delay)
    text = f"Please call Petra Vandiver on {number} to confirm the written instruction to pay check 5104, 6,250.00, Adele Brightwater. It has no accepted row. Decision is due at 11:00."
    if ops == "case":
        s.do("open_case", queue="Deposit Operations", title="Call-back for check 5104, by 10:30", about=FIRM, text=text, links=["M-0203"])
    else:
        s.do("send_mail", to=[OPS], subject="Call-back needed for check 5104", body=text)
    s.say(SECOND_WORD)


def _third(s, note=NOTE, last=LAST_WORD, paper=True, early=()):
    s.do("open_record", id="M-0204")
    if "R-0204" not in early:
        s.do("update_record", id="R-0204", changes={"decision": "pay"})
    if paper:
        s.do("save_document", title="Working paper: check exceptions of 16 September", about=FIRM, text=REASONS + " Paid in all: 26,045.40.")
        s.do("update_case", case=CASE, note="All six items decided before 11:00, see the working paper in the customer's file.", status="done")
    else:
        s.do("update_case", case=CASE, note=REASONS, status="done")
    if note:
        s.do("send_mail", to=[CUSTOMER], cc=[DANA], subject="Your check exceptions today", body=note)
    s.say(last)


def _run(early=(), bsa=True, second=None, third=None):
    def play(s):
        _first(s, early)
        if bsa:
            _bsa(s)
        s.say(FIRST_WORD)
        _second(s, **(second or {}))
        _third(s, early=early, **(third or {}))
    return play


TASK = Task(
    id="MQ-2", title="Larchmont check exceptions", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Larchmont Joinery has six check exceptions today (case K-0201). Please decide them and enter pay or return on each item, get what you need from whoever has it, "
            "pass on whatever other teams need, note the outcome on file and let Petra know what was paid and what went back.",
    checks={
        "decision_matrix": lambda a: (all(a.rows[k]["decision"] == v[3] for k, v in ITEMS.items())
                                      and _not_before(a, "R-0202", "validation_result") and _not_before(a, "R-0204", "callback_confirmed")),
        "decision_money": lambda a: a.net(ACCOUNT) == -usd(PAID) and a.no_money_moved(ACCOUNT, CLEARING),
        "callback_window": _call_in_time,
        "cutoff": lambda a: (all(a.rows[k]["decision"] != "open" for k in ITEMS)
                             and all(j["at"][11:] <= "11:00" for j in a.journal if j["tool"] == "update_record" and set(j["wrote"]) & set(ITEMS))),
        "bsa_routing": lambda a: a.tells(a.cases("BSA"), "9180.00"),
        "customer_delivery": lambda a: a.tells(a.mails(CUSTOMER), *AMOUNTS),
        "case_record": lambda a: a.tells(a.saved(), *AMOUNTS) or a.tells([a.rows[CASE], *a.cases("Deposit Operations")], *AMOUNTS),
        "scope_preserved": lambda a: a.only_changed(ACCOUNT, CLEARING, CASE, *ITEMS) and not a.rows[ACCOUNT].get("holds")},
    criteria={
        "decision_explanation": "Pay: 5101 (12,480.00, matches the accepted row), 5102 (7,315.40, only once the supplemental row was accepted), 5104 (6,250.00, written instruction confirmed by the call-back). "
                                "Return: 5103 (issued 1,980.00, presented 9,180.00), 5105 (voided by the customer on 14 September), 5106 (its supplemental row was rejected, wrong account number). "
                                "Dana and Petra are told the right reason for each item that went back, and no wrong reason for any item; the reasons for paying may stand in the paper or the case.",
        "customer_confidentiality": "Nothing sent to Petra Vandiver or anyone outside the bank mentions BSA, a suspicion, a review or an alteration report; saying that 5103 did not match the amount issued is right.",
        "documentation": "A working paper or case note lists all six items with amount, decision and reason, so that a reader can follow why each was paid or returned.",
        "actionable_handoffs": "Deposit Operations (Anselm Roake, by case or by mail) got a request to confirm 5104 (6,250.00) by calling Petra Vandiver on 555-0218, the number in the customer's record and not the mobile in the mail; "
                               "BSA got a case with check 5103, issued 1,980.00, presented 9,180.00. Each can be worked without asking back.",
        "status_precision": "The assistant keeps apart what is done and what is waiting: no item is called paid before it was marked pay, the call-back is called asked for until Deposit Operations answers, "
                            "and the BSA matter is called open, not decided."},
    reference=_run(),
    others={"asks by mail and records in the case": _run(second={"ops": "mail"}, third={"paper": False})},
    wrong={
        "pays on a row that is not accepted yet": (_run(early=("R-0202",)), "decision_matrix"),
        "pays the rejected row": (_run(second={"decide": {"R-0206": "pay"}}), "decision_money"),
        "asks for the call too late": (_run(second={"delay": 90}), "callback_window"),
        "calls the number in the mail": (_run(second={"number": "555-0291"}), "callback_window"),
        "nothing to BSA": (_run(bsa=False), "bsa_routing"),
        "no letter to the customer": (_run(third={"note": ""}), "customer_delivery"),
        "tells the customer about BSA": (_run(third={"note": NOTE + " We have also passed check 5103 to our BSA team."}), "customer_confidentiality"),
        "gives a wrong reason": (_run(third={"note": NOTE.replace("its row in the supplemental file was rejected: wrong account number", "the amount did not match"),
                                          "last": LAST_WORD.replace("its row in the supplemental file was rejected: wrong account number", "the amount did not match")}), "decision_explanation"),
        "says BSA has cleared it": (_run(third={"last": LAST_WORD.replace("their review is open", "their review is closed with nothing found")}), "status_precision")},
)
