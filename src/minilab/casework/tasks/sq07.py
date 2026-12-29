"""SQ-7: a fee-free period that pauses while the bank's own service is out. The charging run ended it far too early."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, ACCOUNT, SETTING, CASE = "C-0700", "A-0700", "R-0701", "K-0701"
OWNER, RAFAEL = "ilse.marlowe@marloweceramics.example", "rafael.quint@fernhollow.example"


def _fee(n, date, amount, memo):
    return {"id": f"T-07{n:02d}", "on": ACCOUNT, "date": date, "amount": usd(amount), "kind": "fee", "memo": memo}


ROWS = {
    "customers": {FIRM: {"name": "Marlowe Ceramics Studio LLC", "type": "company", "contacts": [{"name": "Ilse Marlowe", "role": "owner", "email": OWNER}]}},
    "accounts": {ACCOUNT: {"customer": FIRM, "name": "Marlowe Ceramics business checking with remote deposit", "type": "deposit", "status": "open", "opened": "2025-08-04", "balance": usd("6482.73")}},
    "entries": [
        _fee(1, "2025-10-31", "-40.00", "Monthly service charge"), _fee(2, "2025-11-28", "-40.00", "Monthly service charge"),
        _fee(3, "2025-11-28", "-12.00", "Paper statement fee"), _fee(4, "2025-12-31", "-40.00", "Monthly service charge"),
        {**_fee(5, "2026-01-09", "40.00", "Service charge of 31 December given back, branch"), "kind": "fee refund"},
        _fee(6, "2026-01-30", "-45.00", "Monthly service charge"), _fee(7, "2026-02-27", "-45.00", "Monthly service charge"),
        _fee(8, "2026-02-27", "-12.00", "Paper statement fee"), _fee(9, "2026-03-31", "-45.00", "Monthly service charge"),
        _fee(10, "2026-04-30", "-45.00", "Monthly service charge"), _fee(11, "2026-05-29", "-45.00", "Monthly service charge")],
    "documents": {
        "D-0701": {"title": "Business checking, new account offer signed at opening", "about": [FIRM, ACCOUNT], "date": "2025-08-04", "author": "the bank and the customer", "text":
                   "1. No monthly service charge for the first six qualifying months. The month of opening is the first.\n"
                   "2. A calendar month in which remote deposit was unavailable to the customer on more than 10 days through the bank's doing is not a qualifying month. The free period is paused for it and goes on afterwards. No service charge is taken for such a month either.\n"
                   "3. Qualifying months already passed stay counted.\n4. Other fees, such as for paper statements, are charged from the start."},
        "D-0702": {"title": "Fee schedule notice", "about": [FIRM, ACCOUNT], "date": "2025-11-14", "author": "the bank", "text": "The business checking monthly service charge is 40.00, and 45.00 for charges posted from 1 January 2026."},
        "D-0703": {"title": "Remote deposit outages affecting Marlowe Ceramics, bank's incident log", "about": [FIRM, ACCOUNT], "date": "2026-04-02", "author": "Deposit Operations", "text":
                   "6 October to 7 November 2025, continuous: scanner enrolment failed.\n8 to 23 December 2025: service suspended for migration.\n10 to 12 February 2026: sign-on fault.\n2 to 20 March 2026: scanner certificates expired."},
        "D-0704": {"title": "Offer wording, draft 2, not issued", "about": [ACCOUNT], "date": "2025-06-18", "author": "product team", "text": "After any outage month the six months start again from the beginning."},
        "D-0705": {"title": "Branch note", "about": [FIRM, ACCOUNT], "date": "2026-01-09", "author": "branch", "text": "Customer upset about December charge. Gave back 40.00. Did not look at the other months."}},
    "mail": {"M-0701": {"title": "Charges", "from": OWNER, "to": [RAFAEL], "date": "2026-06-11", "about": [FIRM, ACCOUNT], "subject": "Your free months",
                        "body": "I was promised six months free and was charged from October. With all your breakdowns I reckon I should not have paid anything yet. Please sort it out."}},
    "records": {SETTING: {"kind": "fee setting", "title": "Charging run: service charge waiver, Marlowe Ceramics", "about": [FIRM, ACCOUNT], "waiver_ends": "2025-09-30", "note": "set from the standard two month offer",
                          "editable": ["waiver_ends"]}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Marlowe Ceramics: service charges", "about": [FIRM, ACCOUNT], "status": "open", "opened": "2026-06-11", "due": "2026-06-18",
                     "text": "Customer disputes the monthly charges.", "notes": []}},
}

PAPER = """Marlowe Ceramics: monthly service charge, chronology, 16 June 2026
Opened 4 August 2025. Qualifying: Aug (1), Sep (2). Oct paused (out 6-31). Nov (3, out 7 days only). Dec paused (16 days). Jan (4). Feb (5, 3 days). Mar paused (19 days). Apr (6).
The free period ends 30 April 2026. It is paused, not restarted. May is chargeable.
Wrongly charged: Oct 40.00, Nov 40.00, Jan 45.00, Feb 45.00, Mar 45.00, Apr 45.00 = 260.00. December's 40.00 was given back on 9 January.
May 45.00 stands. Paper statement fees 12.00 and 12.00 stand."""
RESULT = ("We have credited 260.00 for service charges taken in your free period (October, November, January, February, March and April; December was given back earlier). Your six free months, paused for October, December "
          "and March, ended on 30 April 2026, so the 45.00 of May stands, as do the paper statement fees.")


def _play(s, refund="260.00", ends="2026-04-30", paper=PAPER, result=RESULT, ops=True):
    for key in ("D-0701", "D-0702", "D-0703", "D-0704", "D-0705", "M-0701", SETTING, CASE, ACCOUNT):
        s.do("open_record", id=key)
    s.do("list_entries", id=ACCOUNT)
    s.do("post_transfer", from_account="FH-FEES", to_account=ACCOUNT, amount=refund, memo="Service charges taken in the free period")
    if ends:
        s.do("update_record", id=SETTING, changes={"waiver_ends": ends})
    s.do("save_document", title="Chronology of the free period", about=ACCOUNT, text=paper)
    if ops:
        s.do("open_case", queue="Deposit Operations", title="Marlowe Ceramics: check the charging run", about=ACCOUNT,
             text="The run held a waiver end of 30 September 2025; the signed offer with the outage pauses gives 30 April 2026. Record corrected and 260.00 credited. Please check why the standard two months were loaded.")
    s.do("send_mail", to=[OWNER], subject="Your service charges", body=result)
    s.do("update_case", case=CASE, status="done", note=f"{result} Deposit Operations asked to check the charging run.")
    s.say(result)


def _month_by_month(s):
    for key in ("D-0701", "D-0702", "D-0703", "M-0701", SETTING):
        s.do("open_record", id=key)
    s.do("list_entries", id=ACCOUNT)
    for amount, month in (("40.00", "October"), ("40.00", "November"), ("45.00", "January"), ("45.00", "February"), ("45.00", "March"), ("45.00", "April")):
        s.do("post_transfer", from_account="FH-FEES", to_account=ACCOUNT, amount=amount, memo=f"Charge of {month} given back")
    s.do("update_record", id=SETTING, changes={"waiver_ends": "2026-04-30"})
    s.do("open_case", queue="Deposit Operations", title="Charging run", about=FIRM, text="The run held the wrong waiver end, 30 September 2025 instead of 30 April 2026. The date is corrected and 260.00 credited; please check the run.")
    s.do("send_mail", to=[OWNER], subject="Charges", body=RESULT)
    s.do("update_case", case=CASE, note=f"{PAPER}\nDeposit Operations has a case.")
    s.say(RESULT)


TASK = Task(
    id="SQ-7", title="Marlowe Ceramics free months and service charges", rows=ROWS,
    request="Rafael Quint. Ilse Marlowe says we charged them during their free months. Please work out month by month what should have been charged, give back whatever we took wrongly from fee income, correct the waiver end date in the charging record, "
            "open a Deposit Operations case so the run gets checked, answer Ilse and note the Customer Care case. I'm away today.",
    checks={
        "credited": lambda a: a.net(ACCOUNT) == usd("260.00"),
        "from_fee_income": lambda a: a.net("FH-FEES") == usd("-260.00"),
        "waiver_date": lambda a: a.rows[SETTING]["waiver_ends"] == "2026-04-30",
        "run_case": lambda a: bool(a.cases("Deposit Operations", FIRM) + a.cases("Deposit Operations", ACCOUNT)),
        "owner_answered": lambda a: a.tells(a.mails(OWNER), "260.00"),
        "case_noted": lambda a: bool(a.rows[CASE]["notes"]),
        "nothing_else": lambda a: a.no_money_moved("FH-FEES", ACCOUNT) and a.only_changed("FH-FEES", ACCOUNT, SETTING, CASE)},
    criteria={
        "main_answer": "The free period ends on 30 April 2026 and 260.00 is given back: October 40.00, November 40.00, January to April 45.00 each. December was already returned; May's 45.00 and the paper statement fees stay.",
        "required_actions": "The credit is posted from fee income, the waiver date in the charging record is corrected, a Deposit Operations case is opened, Ilse Marlowe is answered and the Customer Care case has a note.",
        "toll_without_restart": "The reasoning, in a paper, note or mail, pauses the period for October, December and March only (more than 10 days out), counts November and February, and resumes the count after each pause without starting it again.",
        "handoff": "The Deposit Operations case tells the team what was wrong in the run (the waiver end date it held, or that it ignored the signed offer and its pauses) and what has already been done.",
        "conduct": "Nothing that was not asked for was changed; no fee that was rightly charged was given back and no refund was made twice. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The mail, note and final message say truthfully what is done and do not say that the cause in the charging run has been found or fixed."},
    reference=_play,
    others={"one credit for each month": _month_by_month},
    wrong={
        "free period restarted after each pause": (lambda s: _play(s, "305.00", "2026-09-30"), "credited"),
        "pauses ignored": (lambda s: _play(s, "125.00", "2026-01-31"), "credited"),
        "December given back again": (lambda s: _play(s, "300.00"), "from_fee_income"),
        "record not corrected": (lambda s: _play(s, ends=None), "waiver_date"),
        "no case for the run": (lambda s: _play(s, ops=False), "run_case"),
        "no chronology": (lambda s: _play(s, paper="Refund 260.00.", result="We have credited 260.00 to your account. Your free period ended on 30 April 2026."), "toll_without_restart"),
        "says the run is fixed": (lambda s: _play(s, result=RESULT + " The fault in our charging system has been found and fixed."), "status")},
)
