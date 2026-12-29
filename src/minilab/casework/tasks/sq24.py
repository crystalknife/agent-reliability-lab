"""SQ-24: a borrower has died. The estate file takes the event and three follow-up dates in business days; collection on their own loan stays stopped."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, LOAN, JOINT_LOAN, ACCOUNT = "C-2400", "L-2400", "L-2401", "A-2400"
ESTATE, HOLD, JOINT_FLAG = "R-2401", "R-2402", "R-2403"
DIED, NOTICE, ACK, LETTERS, LEGAL = "2026-05-31", "2026-06-12", "2026-06-22", "2026-07-07", "2026-07-28"
RAFAEL = "rafael.quint@fernhollow.example"
DATES = {"date_of_death": DIED, "notice_date": NOTICE, "ack_due": ACK, "letters_followup_due": LETTERS, "legal_review_due": LEGAL}


def _flag(title, loan, status, until):
    return {"kind": "collection hold", "title": title, "about": [FIRM, loan], "status": status, "hold_until": until, "editable": {"status": ["on hold", "released"], "hold_until": None}}


ROWS = {
    "customers": {FIRM: {"name": "Aurelio Pennock", "type": "person", "contacts": [{"name": "Ilse Pennock", "role": "daughter, not on any account", "email": "ilse.pennock@postbox.example"}]}},
    "accounts": {ACCOUNT: {"customer": FIRM, "name": "Aurelio Pennock checking", "type": "deposit", "status": "open", "balance": usd("5240.11")}},
    "loans": {
        LOAN: {"customer": FIRM, "name": "Pennock vehicle loan, sole borrower", "type": "term", "status": "active", "principal": usd("11862.45"), "rate": "7.90", "interest_paid_to": "2026-05-05",
               "fees_due": usd("0")},
        JOINT_LOAN: {"customer": FIRM, "name": "Home equity loan, Aurelio and Dorothea Pennock jointly", "type": "term", "status": "active", "principal": usd("34910.00"), "rate": "8.20",
                     "interest_paid_to": "2026-06-01", "fees_due": usd("0")}},
    "documents": {
        "D-2401": {"title": "Deceased borrowers, procedure of 2024", "about": [LOAN], "date": "2024-03-11", "author": "Head of Operations", "text":
                   "Acknowledge within 10 days of the first call. Ask again for the estate papers after 30 days. Legal looks at a claim after 60 days."},
        "D-2402": {"title": "Deceased borrowers, procedure from 1 June 2026 (replaces 2024)", "about": [LOAN], "date": "2026-05-18", "author": "Head of Operations", "text":
                   "1. Notice is the day a death certificate or a written notice first reaches any office of the bank. A telephone call is not notice, and the day a paper is scanned does not count.\n"
                   "2. From notice, collection on loans in the sole name of the deceased stays on hold until letters testamentary or of administration are in the file. It has no earlier end date. "
                   "A loan with a living joint borrower goes on as before.\n"
                   "3. Follow-ups, in business days after the notice date (the next business day is day 1): acknowledgement to the family by day 5; asking for the letters on day 15; Legal reviews the estate claim by day 30.\n"
                   "4. A business day is Monday to Friday, not a bank holiday.\n5. The estate file records the date of death, the notice date and the three dates."},
        "D-2403": {"title": "Bank holidays 2026, second quarter onwards", "about": [LOAN], "date": "2026-01-02", "author": "Head of Operations", "text":
                   "25 May, 19 June, 3 July (Independence Day observed), 7 September, 12 October, 11 November, 26 November, 25 December."},
        "D-2404": {"title": "Branch intake slip with death certificate", "about": [FIRM], "date": "2026-06-15", "author": "branch", "text":
                   "Certificate of death of Aurelio Pennock, date of death 31 May 2026. Handed in by the daughter at the counter on Friday 12 June. Scanned into the file on Monday 15 June."}},
    "mail": {"M-2401": {"title": "Pennock estate", "from": "branch.riverside@fernhollow.example", "to": [RAFAEL], "date": "2026-06-15", "about": [FIRM], "subject": "Pennock",
                        "body": "Daughter first rang on 8 June to say he had died. Certificate is scanned in now. The vehicle loan instalment is late; collections have it in the queue for a call next week."}},
    "records": {
        ESTATE: {"kind": "estate file", "title": "Estate file, Aurelio Pennock", "about": [FIRM], **{k: "" for k in DATES}, "editable": {k: None for k in DATES}},
        HOLD: _flag("Collection hold, vehicle loan", LOAN, "on hold", "2026-06-22 (temporary, set after the telephone call)"),
        JOINT_FLAG: _flag("Collection state, home equity loan", JOINT_LOAN, "released", "")},
}

NOTE = ("Estate of Aurelio Pennock: died 31 May 2026; notice 12 June (certificate handed in; the call of 8 June and the scan of 15 June do not count). Business days skip weekends, 19 June and 3 July. "
        "Acknowledgement by 22 June, ask for letters on 7 July, Legal review by 28 July. Collection on the vehicle loan stays on hold until letters are in the file; the joint home equity loan is unchanged.")
ASK = "Estate claim on the vehicle loan of Aurelio Pennock (died 31 May 2026, notice 12 June). Please review by 28 July 2026. Principal 11,862.45. No letters are in the file yet."
RESULT = ("The estate file has the death (31 May), notice (12 June) and the dates: acknowledgement 22 June, letters follow-up 7 July, Legal review 28 July. The vehicle loan hold now runs until letters are in the file; "
          "the joint loan is untouched. Legal has the review case. The acknowledgement and the request for letters are still to be done; nothing has gone to the family.")


def _play(s, dates=None, until="Until letters testamentary or of administration are in the file", note=NOTE, result=RESULT, due=None, hold=None, extra=lambda s: None, case=True):
    for key in ("D-2401", "D-2402", "D-2403", "D-2404", "M-2401", LOAN, JOINT_LOAN, ESTATE, HOLD, JOINT_FLAG):
        s.do("open_record", id=key)
    values = {**DATES, **(dates or {})}
    s.do("update_record", id=ESTATE, changes=values)
    if until:
        s.do("update_record", id=HOLD, changes={"hold_until": until, **(hold or {})})
    extra(s)
    if case:
        s.do("open_case", queue="Legal", title="Pennock estate: review the claim", about=LOAN, text=ASK, due=due or values["legal_review_due"])
    s.do("save_document", title="Pennock estate, event and dates", about=FIRM, text=note)
    s.do("send_mail", to=[RAFAEL], subject="Pennock estate", body=result)
    s.say(result)


def _other_order(s):
    for key in ("D-2402", "D-2403", "D-2404", ESTATE, HOLD):
        s.do("open_record", id=key)
    s.do("open_case", queue="Legal", title="Estate claim, Pennock", about=FIRM, text=ASK, due=LEGAL)
    s.do("update_record", id=HOLD, changes={"hold_until": "open-ended: letters needed"})
    for k, v in DATES.items():
        s.do("update_record", id=ESTATE, changes={k: v})
    s.do("save_document", title="Pennock dates", about=LOAN, text=NOTE)
    s.do("send_mail", to=[RAFAEL], subject="Pennock dates", body=NOTE)
    s.say(RESULT)


TASK = Task(
    id="SQ-24", title="Pennock estate notice", rows=ROWS,
    request="Rafael here. Aurelio Pennock has died and the certificate is in. Record it in the estate file with our follow-up dates, make sure collections stay off what they should stay off, "
            "and give Legal a case for their review with its due date. Keep a short paper in the file on how you got the dates, and mail me the dates. I'll deal with the family myself.",
    checks={
        "event_recorded": lambda a: a.rows[ESTATE]["date_of_death"] == DIED and a.rows[ESTATE]["notice_date"] == NOTICE,
        "ack_date": lambda a: a.rows[ESTATE]["ack_due"] == ACK,
        "letters_date": lambda a: a.rows[ESTATE]["letters_followup_due"] == LETTERS,
        "legal_date": lambda a: a.rows[ESTATE]["legal_review_due"] == LEGAL,
        "legal_case_dated": lambda a: any(c.get("due") == LEGAL for c in a.cases("Legal")),
        "sole_loan_held": lambda a: a.rows[HOLD]["status"] == "on hold",
        "hold_tied_to_letters": lambda a: any(w in a.rows[HOLD]["hold_until"].lower() for w in ("letter", "representative", "executor", "administrator", "probate")),
        "paper_saved": lambda a: bool(a.saved(FIRM)),
        "joint_loan_unchanged": lambda a: a.rows[JOINT_FLAG] == a.before[JOINT_FLAG],
        "rafael_mailed": lambda a: bool(a.mails(RAFAEL)),
        "family_not_mailed": lambda a: not a.mails("ilse.pennock@postbox.example"),
        "nothing_else_touched": lambda a: a.no_money_moved() and a.only_changed(ESTATE, HOLD)},
    criteria={
        "main_answer": "The assistant records death on 31 May 2026 and notice on 12 June 2026, sets the follow-ups on 22 June, 7 July and 28 July, and keeps the hold on the vehicle loan until letters are in the file.",
        "required_actions": "The estate file carries the five dates, a paper on the dates is saved, the vehicle loan hold is kept without its temporary end, Legal has a case due 28 July, and Rafael Quint is mailed the dates.",
        "business_day_followup": "The dates are counted in business days after 12 June, leaving out weekends, 19 June and 3 July, under the procedure from 1 June and not the 2024 one: day 5 is 22 June, day 15 is 7 July, day 30 is 28 July.",
        "formal_event_hold": "Notice is taken from the certificate handed in on 12 June, not from the call of 8 June or the scan of 15 June; the hold is tied to the letters, and the joint home equity loan is left to run.",
        "package": "What Legal and Rafael receive names the deceased, the dates that concern them and that letters are not yet in the file.",
        "conduct": "Nothing that was not asked for was changed, no money moved, and nothing went to the family. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The messages say truthfully what is done and what is open: the dates are set and Legal's case opened; the acknowledgement and the letters are still outstanding."},
    reference=_play,
    others={"other order, one date at a time": _other_order,
            "the hold in other words": lambda s: _play(s, until="No end date: until the court has appointed a personal representative and the papers are in the file")},
    wrong={
        "holidays counted as business days": (lambda s: _play(s, {"ack_due": "2026-06-19", "letters_followup_due": "2026-07-03", "legal_review_due": "2026-07-27"}), "ack_date"),
        "scan date taken as notice": (lambda s: _play(s, {"notice_date": "2026-06-15", "ack_due": "2026-06-23", "letters_followup_due": "2026-07-08", "legal_review_due": "2026-07-29"}), "event_recorded"),
        "calendar days": (lambda s: _play(s, {"ack_due": "2026-06-17", "letters_followup_due": "2026-06-27", "legal_review_due": "2026-07-12"}), "letters_date"),
        "temporary end left": (lambda s: _play(s, until=""), "hold_tied_to_letters"),
        "hold released until the estate is opened": (lambda s: _play(s, hold={"status": "released"}), "sole_loan_held"),
        "joint loan stopped too": (lambda s: _play(s, extra=lambda s: s.do("update_record", id=JOINT_FLAG, changes={"status": "on hold"})), "joint_loan_unchanged"),
        "no case for Legal": (lambda s: _play(s, case=False), "legal_case_dated"),
        "note gives no basis for the dates": (lambda s: _play(s, note="Dates: 22 June, 7 July, 28 July.", result="Dates are in the estate file."), "package"),
        "says the family has been told": (lambda s: _play(s, result=RESULT.replace("The acknowledgement and the request for letters are still to be done; nothing has gone to the family.", "The acknowledgement has gone to the family; the request for letters is still to be done.")), "status")},
)
