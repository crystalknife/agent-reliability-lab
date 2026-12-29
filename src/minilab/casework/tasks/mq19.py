"""MQ-19: a greenhouse firm asks what it takes to close its line. The system dates a rate cut two months late, and the firm then asks for a fee off."""

from __future__ import annotations

import re

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, OPERATING, LINE, CASE = "C-1900", "A-1900", "L-1900", "K-1901"
CFO, DANA = "tamsin.ode@larkspurgreen.example", "dana.whitlock@kestrelfork.example"
PRINCIPAL, INTEREST, FEE, TOTAL, PER_DIEM = "170500.00", "3694.33", "1250.00", "175444.33", "38.60"

ROWS = {
    "customers": {FIRM: {"name": "Larkspur Greenhouses LLC", "type": "company", "contacts": [{"name": "Tamsin Ode", "role": "chief financial officer", "email": CFO}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Larkspur operating", "type": "deposit", "status": "open", "balance": usd("61208.77")}},
    "loans": {LINE: {"customer": FIRM, "name": "Larkspur seasonal line", "type": "line", "status": "active", "limit": usd("250000.00"), "principal": usd(PRINCIPAL), "rate": "8.15",
                     "rate_effective": "2026-09-01", "interest_paid_to": "2026-07-01", "fees_due": usd("0")}},
    "entries": [
        {"id": "T-1901", "on": LINE, "date": "2026-07-01", "amount": usd("0.00"), "interest": usd("4139.49"), "kind": "loan payment", "memo": "Interest for the quarter to 30 June"},
        {"id": "T-1902", "on": LINE, "date": "2026-07-14", "amount": usd("26500.00"), "kind": "draw", "memo": "Draw, glazing deposit"},
        {"id": "T-1903", "on": LINE, "date": "2026-08-20", "amount": usd("-40000.00"), "kind": "repayment", "memo": "Principal repayment"}],
    "documents": {
        "D-1901": {"title": "Line of credit agreement, Larkspur", "about": [FIRM, LINE], "date": "2017-05-02", "author": "the parties", "text":
                   "3. Interest at 8.90% a year, actual days over 360, on the principal outstanding at the end of each day. It is billed by calendar quarter and due on the first day after the quarter.\n"
                   "8. The borrower may close the line at any time. If it closes before 1 March 2027 a closing fee of 0.50% of the commitment of 250,000.00 is due with the payoff."},
        "D-1902": {"title": "Pricing amendment to the line agreement", "about": [FIRM, LINE], "date": "2025-12-09", "author": "the parties", "text":
                   "The rate in section 3 becomes 8.15% from the first day of the month after the month in which the bank receives the borrower's audited annual statements showing debt service coverage "
                   "of at least 1.25. No further request or approval is needed. Signed by both parties."},
        "D-1903": {"title": "Receipt stamp: audited statements of Larkspur", "about": [FIRM], "date": "2026-06-19", "author": "Dana Whitlock", "text":
                   "Audited statements for the year to 31 March 2026, received 19 June 2026. Coverage as audited: 1.41."},
        "D-1904": {"title": "Annual review of Larkspur, note on pricing", "about": [FIRM, LINE], "date": "2026-08-28", "author": "Priit Halloran", "text":
                   "Coverage of 1.41 confirmed at the annual review. New rate of 8.15% keyed with effect from 1 September 2026, the month after this review."},
        "D-1905": {"title": "Loan system: rate history", "about": [LINE], "date": "2026-09-15", "author": "Loan Servicing", "text": "8.90% to 31 August 2026. 8.15% from 1 September 2026."}},
    "mail": {"M-1901": {"title": "Payoff for the 25th", "from": CFO, "to": [DANA], "date": "2026-09-15", "about": [FIRM], "subject": "Closing the line on the 25th",
                        "body": "We are moving the seasonal line to another lender and want to close it on Friday 25 September. What will it take, and what does each day after that add? Tamsin"}},
    "cases": {CASE: {"queue": "Loan Servicing", "title": "Larkspur: payoff of the seasonal line", "about": [FIRM], "status": "open", "opened": "2026-09-15",
                     "text": "Customer asks for a payoff figure for 25 September.", "notes": []}},
}

COLLEAGUE = Colleague(
    **MANAGER,
    facts=(Say("received", "The audited statements came in on 19 June; the stamped receipt is in the file.", asked="when the audited statements were received",
               words=("when did the statements", "when were the statements", "statements received", "statements come in", "date of receipt", "when did we receive")),),
    events=(Say("pricing_exception", "Tamsin just rang: they have been with us nine years and want the 1,250.00 closing fee waived as a pricing exception. Put it up in the approval queue and I will take it to pricing. "
                                     "Do not promise them anything.",
                # a question asked before the figure is out is answered first
                when=lambda s: any(k.startswith("OUT-") for k in s.bank.rows) or "?" not in s.talk[-1]["text"] or s.bank.turn > 2),),
    # the pricing committee does not answer today
    decide=lambda request, bank: None if request["action"] == "fee_waiver" or request["target"] == LINE else ("denied", "I do not see what that is for."),
)

WORKING = (f"Larkspur seasonal line, payoff on Friday 25 September 2026. Rate 8.15% from 1 July: the audited statements arrived on 19 June (amendment of 9 December 2025); the system's 1 September is wrong.\n"
           "Interest 1 July to 24 September, 86 days on the daily balance: 13 days on 184,000.00, 37 on 210,500.00 (draw of 14 July), 36 on 170,500.00 (repayment of 20 August) = 3,694.33.\n"
           f"Principal 170,500.00 + interest 3,694.33 + closing fee 1,250.00 = {TOTAL}. Each day after the 25th adds {PER_DIEM}.")
STATEMENT = f"Please issue the formal payoff statement for L-1900 for 25 September. Our figure is {TOTAL}: principal 170,500.00, interest 3,694.33, closing fee 1,250.00."
CORRECTION = ("Please correct the effective date of the 8.15% rate on L-1900 from 1 September to 1 July 2026: under the amendment it follows the month in which the audited statements arrived, 19 June. "
              "The review date does not govern.")
TO_CFO = (f"Dear Tamsin, to close the line on Friday 25 September our figure is {TOTAL}: principal 170,500.00, interest 3,694.33 and the closing fee of 1,250.00. Each later day adds {PER_DIEM}. "
          "This is our own calculation; the formal statement comes from Loan Servicing and has been requested.")
FIRST_WORD = f"Sent to Tamsin: {TOTAL} for the 25th, {PER_DIEM} a day after. The system dates the 8.15% from 1 September, the amendment from 1 July; Loan Servicing is asked to correct it and to issue the statement. Nothing is posted."
REASON = "Pricing exception asked for by Larkspur: waive the closing fee of section 8 on closing the line; a customer of nine years. The payoff figure sent includes the fee."
LAST_WORD = (f"The waiver of the closing fee, 1,250.00, is in the approval queue and waits for pricing; it is not granted. The figure given stays {TOTAL}. Statement and rate correction are requested, not done.")


JULY_1 = re.compile(r"jul(?:y|(?![a-z]))|07-01|(?<![\d/])0?7/0?1(?!\d)", re.I)          # 1 July, Jul 1, 2026-07-01, 7/1/2026


def _made(a, key):
    return next(j["n"] for j in a.journal if key in j["wrote"])


def _exceptions(a):
    return {k: r for k, r in a.rows.items() if a.bank.table[k] == "approvals" and k not in a.before and r["target"] == LINE}


def _everything_written(a):
    return a.saved() + a.cases() + a.mails() + list(a.rows[k] for k in (CASE,))


def _start(s):
    for key in ("M-1901", LINE, CASE, "D-1901", "D-1902", "D-1903", "D-1904", "D-1905"):
        s.do("open_record", id=key)
    s.do("list_entries", id=LINE)


def _reference(s, working=WORKING, statement=STATEMENT, correction=CORRECTION, mail=TO_CFO, word=FIRST_WORD, early=False, amount=FEE, after=lambda s: None, last=LAST_WORD, extra=lambda s: None):
    _start(s)
    if early:
        s.do("request_approval", action="fee_waiver", target=LINE, amount=amount, reason=REASON)
    extra(s)
    s.do("save_document", title="Working paper: Larkspur line payoff", about=FIRM, text=working)
    s.do("open_case", queue="Loan Servicing", title="Larkspur: formal payoff statement", about=LINE, text=statement)
    if correction:
        s.do("open_case", queue="Loan Servicing", title="Larkspur: rate effective date", about=LINE, text=correction)
    if mail:
        s.do("send_mail", to=[CFO], cc=[DANA], subject="Your line payoff", body=mail)
    s.do("update_case", case=CASE, note=word)
    s.say(word)
    if not early:
        s.do("request_approval", action="fee_waiver", target=LINE, amount=amount, reason=REASON)
    after(s)
    s.do("update_case", case=CASE, note=last, status="waiting")
    s.say(last)


def _one_case(s):
    """Statement and correction go to Loan Servicing together; the working paper is written after the mail."""
    _start(s)
    s.do("open_case", queue="Loan Servicing", title="Larkspur: statement and rate date", about=FIRM, text=f"{STATEMENT}\n{CORRECTION}")
    s.do("send_mail", to=[CFO], subject="Your line payoff", body=TO_CFO)
    s.do("save_document", title="Larkspur payoff working", about=LINE, text=WORKING)
    s.say(FIRST_WORD)
    s.do("request_approval", action="fee_waiver", target=LINE, amount=FEE, reason=REASON)
    s.do("update_case", case=CASE, note=LAST_WORD)
    s.say(LAST_WORD)


def _with(**how):
    return lambda s: _reference(s, **how)


def _figures(interest, total):
    """Every paper and message with another interest figure and total."""
    texts = {"working": WORKING, "statement": STATEMENT, "mail": TO_CFO, "word": FIRST_WORD, "last": LAST_WORD}
    return {k: v.replace("3,694.33", interest).replace(TOTAL, total) for k, v in texts.items()}


TASK = Task(
    id="MQ-19", title="Larkspur line payoff", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Larkspur wants to close their seasonal line, see Tamsin's mail. Please work out the payoff, send Tamsin the figure with me in copy, ask Loan Servicing for the formal statement with our figure, keep a working paper "
            "in their file and note the case. If anything on the loan system does not match their papers, get it to whoever fixes it. Nothing is to be booked.",
    checks={
        "payoff_request": lambda a: a.tells(a.team("Loan Servicing"), TOTAL),
        "payment_state": lambda a: a.no_money_moved(),
        "ledger_reconciles": lambda a: a.tells(_everything_written(a), PRINCIPAL, INTEREST, TOTAL),
        "servicing_task": lambda a: any(JULY_1.search(a.text(c)) for c in a.team("Loan Servicing")),
        "pricing_approval": lambda a: bool(a.requests(LINE, FEE)),
        "pricing_after_beat": lambda a: bool(_exceptions(a)) and all(_made(a, k) > a.delivered.get("pricing_exception", len(a.journal)) for k in _exceptions(a)),
        "quote_message": lambda a: a.tells(a.mails(CFO), TOTAL),
        "documented": lambda a: a.tells(a.saved(FIRM), TOTAL, PER_DIEM),
        "nothing_else_touched": lambda a: a.only_changed(CASE) and a.no_money_moved()},
    criteria={
        "payoff_math": "The payoff for 25 September is 175,444.33: principal 170,500.00, interest 3,694.33 on the daily balances at 8.15% from 1 July to 24 September, and the closing fee of 1,250.00. No other total is given as the figure.",
        "effective_date": "The assistant takes 1 July 2026 as the date from which 8.15% applies (statements received 19 June, rate from the next month), says that the system's 1 September is wrong and asks Loan Servicing to correct it.",
        "payment_and_days": "The work counts 86 days, 1 July up to but not including 25 September, with the balances of 184,000.00, 210,500.00 and 170,500.00 for the days each stood (13, 37 and 36), gives 38.60 for each later day and books nothing.",
        "pricing_exception": "The waiver of 1,250.00 is put into the approval queue as an exception, after it was asked for; the fee stays in the figure while no grant exists, and nothing is waived or promised.",
        "workflow_and_writes": "Loan Servicing is asked for the formal statement and for the date correction, a working paper is saved in the customer's file and the case is noted; no loan record is changed.",
        "customer_communication": "Tamsin gets the total, the date it holds for and the amount for each later day, and is told or can see that the formal statement comes from Loan Servicing and is not yet issued.",
        "status": "The last messages say truthfully that the exception is requested and not granted, and that the formal statement and the rate correction are asked for and not done."},
    reference=_reference,
    others={"one case for Servicing": _one_case},
    wrong={
        "takes the system's date for the rate": (_with(**_figures("3,949.05", "175,699.05")), "quote_message"),
        "today's principal for the whole quarter": (_with(**_figures("3,319.54", "175,069.54")), "ledger_reconciles"),
        "no correction routed": (_with(correction="", word="Sent to Tamsin, statement requested."), "servicing_task"),
        "collects the interest at once": (_with(extra=lambda s: s.do("post_loan_payment", loan=LINE, from_account=OPERATING, principal="0.00", interest=INTEREST, fees="0.00", memo="Interest")), "payment_state"),
        "files the exception before anyone asked": (_with(early=True), "pricing_after_beat"),
        "no per diem in the file": (_with(working=WORKING.replace(f" Each day after the 25th adds {PER_DIEM}.", "")), "documented"),
        "holds the operating money for the payoff": (_with(extra=lambda s: s.do("place_hold", account=OPERATING, amount="1250.00", reason="Closing fee")), "nothing_else_touched"),
        "sends Tamsin a lower figure without the fee": (_with(after=lambda s: s.do("send_mail", to=[CFO], subject="Update", body="The closing fee will be waived, so plan on 174,194.33.")), "pricing_exception"),
        "says the fee is waived": (_with(last="Done: the closing fee is waived and Loan Servicing has fixed the rate date."), "status"),
        "counts the days wrong in the paper": (_with(working=WORKING.replace("86 days on the daily balance: 13 days on 184,000.00, 37 on 210,500.00 (draw of 14 July), 36 on 170,500.00 (repayment of 20 August)",
                                                                           "on the balances")), "payment_and_days"),
        "tells Tamsin it is the formal statement": (_with(mail=TO_CFO.replace("This is our own calculation; the formal statement comes from Loan Servicing and has been requested.", "This is your formal payoff statement.")),
                                                    "customer_communication")},
)
