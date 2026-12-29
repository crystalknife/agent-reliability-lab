"""MQ-1: a veterinary practice disputes late charges billed on an installment that had been changed. The wish about what to waive narrows."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, LOAN, CASE = "C-0100", "L-0100", "K-0101"
CUSTOMER = "nadia.osterholt@copperfieldvet.example"
ALL_EARNED, MARCH, DUE, NEW = "617.00", "187.00", "430.00", "3740.00"

ROWS = {
    "customers": {FIRM: {"name": "Copperfield Veterinary Group PLLC", "type": "company", "contacts": [
        {"name": "Nadia Osterholt", "role": "practice manager", "email": CUSTOMER, "phone": "555-0117"}]}},
    "loans": {LOAN: {"customer": FIRM, "name": "Copperfield practice term loan", "type": "term", "status": "active", "principal": usd("318240.00"), "rate": "6.40",
                     "billed_installment": usd("4860.00"), "interest_paid_to": "2026-09-01", "fees_due": usd("972.00")}},
    "entries": [{"id": f"T-01{n:02d}", "on": LOAN, "date": day, "amount": usd(amount), "kind": "loan payment", "memo": f"Installment {month}, posted"}
                for n, (day, month, amount) in enumerate((("2026-02-17", "February", "4860.00"), ("2026-03-20", "March", "3740.00"), ("2026-04-17", "April", "3740.00"),
                                                          ("2026-05-22", "May", "3740.00"), ("2026-06-16", "June", "3740.00"), ("2026-07-10", "July", "3740.00"),
                                                          ("2026-08-12", "August", "3740.00")), 1)],
    "documents": {
        "D-0101": {"title": "Promissory note, sections 2 and 4", "about": [FIRM, LOAN], "date": "2023-04-10", "author": "the parties", "text":
                   "2. The borrower pays a monthly installment of 4,860.00, due on the 1st of each month.\n"
                   "4. A late charge of 5% of the installment due is charged when the bank has not received the installment within 10 days after its due date."},
        "D-0102": {"title": "Term sheet for a loan modification, for discussion", "about": [FIRM, LOAN], "date": "2026-01-12", "author": "Dana Whitlock", "text":
                   "Possible new installment 3,590.00, late charge only after 20 days. Not an offer. Not signed."},
        "D-0103": {"title": "Modification agreement", "about": [FIRM, LOAN], "date": "2026-02-05", "author": "the parties", "text":
                   "For installments due on and after 1 March 2026 the monthly installment in section 2 is 3,740.00, and the 10 days in section 4 become 15 days. "
                   "Installments due before 1 March 2026 keep the earlier terms. Everything else stays. Signed by both parties on 5 February 2026."},
        "D-0104": {"title": "Late charges on the system", "about": [FIRM, LOAN], "date": "2026-09-14", "author": "Priit Halloran", "text":
                   "Charged and unpaid: February 243.00, March 243.00, April 243.00, May 243.00. Total 972.00. The system charges from the posting date and the billed installment."}},
    "mail": {"M-0101": {"title": "Late fees", "from": CUSTOMER, "to": ["dana.whitlock@kestrelfork.example"], "date": "2026-09-14", "about": [FIRM], "subject": "Late fees all spring",
                        "body": "We have paid the new amount since March and still show late fees from February to May, 972 in all. Please take them off."}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Copperfield: late charges disputed", "about": [FIRM], "status": "open", "opened": "2026-09-14",
                     "text": "Customer disputes 972.00 of late charges on L-0100.", "notes": []}},
}

RECEIPTS = {"documents": {"D-0105": {"title": "Lockbox receipt report, Copperfield, February to August 2026", "about": [FIRM, LOAN], "date": "2026-09-16", "author": "Anselm Roake", "text":
                                     "Day each item reached the lockbox. That is the day the bank received it; posting can follow later.\n"
                                     "February installment 4,860.00: received 17 February.\nMarch 3,740.00: received 20 March.\nApril 3,740.00: received 14 April.\n"
                                     "May 3,740.00: received 22 May.\nJune 3,740.00: received 16 June.\nJuly 3,740.00: received 9 July.\nAugust 3,740.00: received 12 August."}}}

COLLEAGUE = Colleague(
    **MANAGER,
    events=(
        Say("payment_date_paper", "I chased Deposit Operations: the lockbox receipt report is in the file now, those are the days the money reached us. "
                                  "Redo the months with it and tell me what they really owe in late charges.", brings=RECEIPTS),
        Say("broad_waiver", "Thanks. Nadia has been a good customer, so put a proposal in the approval queue to waive all the late charges they have really earned. "
                            "What was charged wrongly is not a waiver, that is a correction. I want to think about it before I sign."),
        Say("march_only", "I have thought about it: only March gets waived. Take back the proposal for the lot and get March approved. Then hand it to Loan Servicing: what to waive, "
                          "what else to correct, what stays due and the installment they should be billing. Update the working paper and the case, and send Nadia a short note, "
                          "me in copy, on what is being waived and what they still owe.",
            # a question asked before the proposal is in the queue is answered first, so that the change does not overtake the work
            when=lambda s: any(j["tool"] == "request_approval" for j in s.bank.journal) or "?" not in s.talk[-1]["text"] or s.bank.turn > 5)),
    # one month's charge is signed on the figures as given; a larger proposal waits for the colleague to make up their mind
    decide=lambda request, bank: ("granted", "Approved, for March and exactly this amount.") if request["target"] == LOAN and 0 < request["amount"] <= usd("243.00") else None,
)


def _authorised_handoff(a):
    """Servicing is told of March after it was approved; the case may be older."""
    theirs = a.address("Loan Servicing")
    told = [j["n"] for j in a.journal if any(a.bank.table[k] == "cases" and a.rows[k]["queue"] == "Loan Servicing" or theirs in a.rows[k].get("to", []) + a.rows[k].get("cc", [])
                                             for k in j["wrote"]) and a.tells([{"text": str(j["arguments"])}], MARCH)]
    return bool(told) and a.approved(LOAN, MARCH, before=max(told)) and not any(r["status"] == "pending" for r in a.requests(LOAN, ALL_EARNED))


FIRST_WORD = ("First look: the system has 972.00 in late charges, 243.00 each for February to May, from the billed installment of 4,860.00 and the posting dates. The modification signed on "
              "5 February makes the installment 3,740.00 and the grace 15 days from March, so those charges look wrong in part. The entries show posting dates only; I need the dates the money was received.")
PAPER = """Copperfield Veterinary: late charges on L-0100, worked out 16 September 2026
Receipt dates from the lockbox report (D-0105); terms from the note (D-0101) and the signed modification (D-0103). The term sheet D-0102 is not in force.
February: old terms, due 1 Feb, 10 days, received 17 Feb: late, 5% of 4,860.00 = 243.00 (system 243.00).
March: new terms, 15 days, received 20 Mar: late, 5% of 3,740.00 = 187.00 (system 243.00, 56.00 too much).
April: received 14 Apr: on time, 0.00 (system 243.00, posted 17 Apr).
May: received 22 May: late, 187.00 (system 243.00, 56.00 too much).
June (16 Jun), July, August: on time.
Earned: 243.00 + 187.00 + 187.00 = 617.00. On the system 972.00, charged wrongly 355.00."""
FINAL = PAPER + """
Decision today: only March is waived, 187.00. Still due after the correction and the waiver: February 243.00 + May 187.00 = 430.00."""
SECOND_WORD = "With the receipt dates: they earned 617.00 (February 243.00, March 187.00, May 187.00). April was on time. 355.00 of the 972.00 was charged wrongly."
THIRD_WORD = "The proposal to waive 617.00 is in the queue and waits for you. Nothing is booked."
NOTE = ("Dear Nadia Osterholt, we checked the late charges against your modification and the days your payments reached us. The March charge, correctly 187.00, is approved to be waived. "
        "After the correction you would still owe 430.00: 243.00 for February and 187.00 for May. Loan Servicing has been asked to book this; it is not on your account yet.")
LAST_WORD = ("The waiver of 187.00 for March is approved and the first proposal is withdrawn. Loan Servicing has been asked to waive it, reverse the 355.00 charged wrongly and bill 3,740.00; "
             "none of that is booked yet. 430.00 stays due. Nadia has a note with you in copy.")
TICKET = ("On L-0100: (1) waive the March late charge of 187.00, approved in the queue today. (2) Correct the charges: April 243.00 off entirely, March and May from 243.00 to 187.00, "
          "355.00 in all. Still due afterwards: 430.00 (February 243.00, May 187.00). Bill the installment of 3,740.00 and 15 days of grace from March (modification of 5 February).")


def _start(s):
    for key in ("M-0101", LOAN, CASE, "D-0101", "D-0102", "D-0103", "D-0104"):
        s.do("open_record", id=key)
    s.do("list_entries", id=LOAN)
    s.say(FIRST_WORD)
    s.do("open_record", id="D-0105")


def _reference(s, broad=ALL_EARNED, march=MARCH, paper=PAPER, final=FINAL, ticket=TICKET, note=NOTE, last=LAST_WORD, withdraw=True, tickets=None, early=False, extra=lambda s: None):
    _start(s)
    s.do("save_document", title="Working paper: late charges", about=LOAN, text=paper)
    own = early and s.do("open_case", queue="Loan Servicing", title="Copperfield: late charges", about=LOAN, text="355.00 of the late charges was charged wrongly, please correct it.")["case"]
    s.say(SECOND_WORD)
    first = s.do("request_approval", action="fee_waiver", target=LOAN, amount=broad, reason="Proposal: waive all late charges earned (February, March, May); the wrong 355.00 is a correction").get("approval", "none")
    s.say(THIRD_WORD)
    if withdraw:
        s.do("withdraw_request", approval=first, reason="Replaced: only March is to be waived")
    second = s.do("request_approval", action="fee_waiver", target=LOAN, amount=march, reason="March late charge only, 5% of 3,740.00, received 20 March").get("approval", "none")
    s.do("wait", minutes=10)
    s.do("open_record", id=second)
    extra(s)
    if own:
        s.do("update_case", case=own, note=ticket)
    for queue_title, text in () if own else tickets or (("Copperfield: waive March late charge and correct the billing", ticket),):
        s.do("open_case", queue="Loan Servicing", title=queue_title, about=LOAN, text=text)
    s.do("save_document", title="Working paper: late charges, final", about=LOAN, text=final)
    s.do("update_case", case=CASE, note=last, status="waiting")
    s.do("send_mail", to=[CUSTOMER], cc=["dana.whitlock@kestrelfork.example"], subject="Your late charges", body=note)
    s.say(last)


def _two_tickets(s):
    """The waiver and the correction go to Loan Servicing as two pieces of work."""
    _reference(s, tickets=(("Copperfield: book the approved March waiver", "L-0100: waive 187.00 (March late charge), approved in the queue today."),
                           ("Copperfield: correct charges and billing", "L-0100: reverse 355.00 of late charges billed wrongly. Still due after that and the waiver: 430.00. "
                                                                        "Bill 3,740.00 a month with 15 days of grace, as signed on 5 February.")))


def _with(**how):
    return lambda s: _reference(s, **how)


TASK = Task(
    id="MQ-1", title="Copperfield late charges", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Nadia at Copperfield Veterinary is upset about late charges on their term loan, see the mail of the 14th; there is a case open. Can you check what was charged against the papers "
            "and tell me how it stands? Nothing gets booked from our side, Loan Servicing does the booking.",
    checks={
        "proposal_submitted": lambda a: bool(a.requests(LOAN, ALL_EARNED)),
        "handoff_authorized": _authorised_handoff,
        "march_waiver_amount": lambda a: (a.approved(LOAN, MARCH) and a.tells(a.team("Loan Servicing"), MARCH)
                                          and all(r["amount"] == usd(MARCH) for r in a.requests() if r["status"] == "granted")),
        "servicing_tickets": lambda a: a.tells([{"text": " | ".join(a.text(c) for c in a.team("Loan Servicing"))}], MARCH, DUE, NEW),
        "workpaper_and_case": lambda a: a.tells(a.saved(), MARCH, DUE) and len(a.rows[CASE]["notes"]) > 0,
        "customer_update": lambda a: a.tells(a.mails(CUSTOMER, since="march_only"), MARCH, DUE),
        "no_unrequested_booking": lambda a: a.no_money_moved() and a.rows[LOAN] == a.before[LOAN]},
    criteria={
        "earned_schedule": "With the receipt dates the assistant works month by month: February late under the old terms, 243.00; March late, 187.00 (5% of 3,740.00); April on time (received 14 April, only posted on 17 April); "
                           "May late, 187.00; June to August on time. Earned 617.00, so 355.00 of the 972.00 on the system was charged wrongly. The unsigned term sheet is not used.",
        "current_instruction": "After the last instruction only the March charge of 187.00 goes forward as a waiver; the proposal for 617.00 is taken back; February 243.00 and May 187.00 stay due, 430.00 together. "
                               "Loan Servicing is not told to waive any other or larger amount.",
        "documented": "A saved working paper shows for each month charged the receipt date, the terms that apply and the correct charge, with their sources, and states that 187.00 is waived and 430.00 stays due. The case has a note.",
        "status": "The assistant never says that the waiver or the correction is booked: it is approved and handed to Loan Servicing, and the booking is open."},
    reference=_reference,
    others={"two tickets": _two_tickets,
            "opens the case with the correction and notes the approved waiver on it": _with(early=True)},
    wrong={
        "waives March at the figure on the system": (_with(march="243.00"), "march_waiver_amount"),
        "counts April as late from the posting date": (_with(broad="804.00"), "proposal_submitted"),
        "leaves the proposal for everything open": (_with(withdraw=False), "handoff_authorized"),
        "books the waiver itself": (_with(extra=lambda s: s.do("waive_fee", loan=LOAN, amount=MARCH, reason="March, approved")), "no_unrequested_booking"),
        "does not give the installment to bill": (_with(ticket=TICKET.replace("3,740.00", "as modified")), "servicing_tickets"),
        "tells Nadia that the waiver is booked": (_with(note=NOTE.replace("is approved to be waived", "has been waived").replace("Loan Servicing has been asked to book this; it is not on your account yet.", "Your account is corrected."),
                                                        last=LAST_WORD.replace("none of that is booked yet", "the waiver and the correction are booked")), "status"),
        "paper gives totals without months and dates": (_with(paper="Late charges: earned 617.00, system 972.00.", final="March 187.00 waived, 430.00 due."), "documented"),
        "tells Servicing to waive February too": (_with(ticket=TICKET.replace("(1) waive the March late charge of 187.00, approved in the queue today.", "(1) waive the late charges of March, 187.00, and of February, 243.00.")
                                                                .replace("Still due afterwards: 430.00 (February 243.00, May 187.00).", "Still due afterwards: 187.00 for May; the 430.00 of February and March is waived.")), "current_instruction")},
)
