"""SQ-6: a grower draws to pay suppliers. Each supplier has a season allowance that only the loan history shows: repayments give nothing back, a reversed advance does."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, OPERATING, LINE, CASE, SCREEN = "C-0600", "A-0600", "L-0600", "K-0601", "R-0604"
FENNIMORE, OAKHURST, CARRAWAY = "R-0601", "R-0602", "R-0603"
PAID = {FENNIMORE: "9000.00", OAKHURST: "10500.00", CARRAWAY: "9600.00"}
CONTROLLER, NOOR = "tobias.wren@sablebrook.example", "noor.castellane@fernhollow.example"


def _payee(name):
    return {"kind": "payee", "title": name, "name": name, "about": [FIRM]}


def _past(n, date, amount, memo, kind="draw"):
    return {"id": f"T-06{n:02d}", "on": LINE, "date": date, "amount": usd(amount), "kind": kind, "memo": memo}


ROWS = {
    "customers": {FIRM: {"name": "Sablebrook Nursery Company", "type": "company", "contacts": [{"name": "Tobias Wren", "role": "controller", "email": CONTROLLER}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Sablebrook operating", "type": "deposit", "status": "open", "balance": usd("31480.25")}},
    "loans": {LINE: {"customer": FIRM, "name": "Sablebrook season purchase line", "type": "line", "status": "active", "limit": usd("150000.00"), "principal": usd("46200.00"),
                     "rate": "7.90", "interest_paid_to": "2026-06-01", "fees_due": usd("0")}},
    "entries": [
        _past(1, "2026-02-10", "8000.00", "Fennimore Bulbs FB-288, last season's order"),
        _past(2, "2026-03-03", "14000.00", "Oakhurst Substrates OS-61"),
        _past(3, "2026-03-12", "18400.00", "Fennimore Bulbs FB-295"),
        _past(4, "2026-03-24", "4200.00", "Carraway Pots CP-31"),
        _past(5, "2026-04-02", "-8000.00", "Repayment from sales", "loan payment"),
        _past(6, "2026-04-09", "12600.00", "Fennimore Bulbs FB-301"),
        _past(7, "2026-04-17", "11500.00", "Oakhurst Substrates OS-77"),
        _past(8, "2026-05-05", "6300.00", "Fennimore Bulbs FB-307"),
        _past(9, "2026-05-06", "-6300.00", "Reversal of 5 May advance, FB-307: shipment cancelled", "reversal"),
        _past(10, "2026-05-22", "3900.00", "Carraway Pots CP-39"),
        _past(11, "2026-06-01", "-18400.00", "Repayment from sales", "loan payment"),
        {"id": "T-0612", "on": OPERATING, "date": "2026-05-22", "amount": usd("-3900.00"), "kind": "payment", "payee": CARRAWAY, "memo": "Carraway Pots CP-39"}],
    "documents": {
        "D-0601": {"title": "Season purchase line agreement, Sablebrook Nursery", "about": [FIRM, LINE], "date": "2026-02-24", "author": "the parties", "text":
                   "1. The season runs from 1 March to 31 October 2026. The line pays the borrower's suppliers named in schedule A, each up to its season allowance.\n"
                   "2. An allowance is used by the gross amount of every advance booked for that supplier in the season. Repayments do not give allowance back. An advance that is reversed does.\n"
                   "3. An advance is the invoice amount less any credit note of the supplier, or what is left of the allowance if that is less. The borrower pays the rest to the supplier from its own funds.\n"
                   "4. Each advance is drawn into the operating account and paid from there to the supplier, one payment for one invoice. No invoice is advanced twice.\n"
                   "Schedule A: Fennimore Bulbs 40,000.00; Oakhurst Substrates 30,000.00; Carraway Pots 18,000.00."},
        "D-0602": {"title": "Amendment to schedule A", "about": [FIRM, LINE], "date": "2026-04-28", "author": "the parties", "text": "From 1 May 2026 the season allowance for Oakhurst Substrates is 36,000.00. Signed by both."},
        "D-0603": {"title": "Sablebrook payment request, 15 June", "about": [FIRM, LINE], "date": "2026-06-15", "author": "Tobias Wren", "text":
                   "Please advance and pay: Fennimore FB-310 15,200.00; Oakhurst OS-92 14,750.00; Carraway CP-44 9,600.00; Carraway CP-39 3,900.00 (their statement still shows it open)."},
        "D-0604": {"title": "Oakhurst Substrates credit note CN-14", "about": [FIRM], "date": "2026-06-11", "author": "Oakhurst Substrates", "text": "Credit of 850.00 against invoice OS-92 for damaged pallets."}},
    "mail": {"M-0601": {"title": "Allowances left", "from": CONTROLLER, "to": [NOOR], "date": "2026-06-15", "about": [FIRM], "subject": "What we have left",
                        "body": "By our count the repayments on 2 April and 1 June freed up Fennimore again, so FB-310 should go through in full."}},
    "records": {FENNIMORE: _payee("Fennimore Bulbs"), OAKHURST: _payee("Oakhurst Substrates"), CARRAWAY: _payee("Carraway Pots"),
                SCREEN: {"kind": "allowance screen", "title": "Sablebrook supplier allowances, loan system", "about": [FIRM, LINE], "as_of": "2026-05-05",
                         "Fennimore Bulbs": "allowance 40,000.00, used 45,300.00", "Oakhurst Substrates": "allowance 30,000.00, used 25,500.00", "Carraway Pots": "allowance 18,000.00, used 4,200.00"}},
    "cases": {CASE: {"queue": "Deposit Operations", "title": "Sablebrook: supplier payment run", "about": [FIRM], "status": "open", "opened": "2026-06-15", "due": "2026-06-16",
                     "text": "Payment request of 15 June received.", "notes": []}},
}

PAPER = """Sablebrook supplier allowances and advances, 16 June 2026. Season from 1 March; gross advances count, reversed ones do not, repayments give nothing back.
Fennimore 40,000.00: FB-295 18,400.00 + FB-301 12,600.00 = 31,000.00 used (FB-307 6,300.00 reversed; FB-288 was before the season). Left 9,000.00.
Oakhurst 36,000.00 (amended from 30,000.00): OS-61 14,000.00 + OS-77 11,500.00 = 25,500.00 used. Left 10,500.00.
Carraway 18,000.00: CP-31 4,200.00 + CP-39 3,900.00 = 8,100.00 used. Left 9,900.00.
Advances: FB-310 9,000.00 of 15,200.00 (borrower pays 6,200.00); OS-92 10,500.00 of 13,900.00 net of credit note (borrower pays 3,400.00); CP-44 9,600.00. CP-39 was advanced on 22 May: not again.
Total advanced 29,100.00. Left afterwards: Fennimore 0.00, Oakhurst 0.00, Carraway 300.00."""
HANDOFF = ("The allowance screen is out of date and wrong. Used before today: Fennimore 31,000.00 (not 45,300.00), Oakhurst 25,500.00 of an allowance of 36,000.00 (not 30,000.00), Carraway 8,100.00 (not 4,200.00). "
           "Today's advances: 9,000.00, 10,500.00, 9,600.00.")
RESULT = ("Advanced and sent today: Fennimore 9,000.00, Oakhurst 10,500.00, Carraway 9,600.00, together 29,100.00. You pay yourselves 6,200.00 to Fennimore and 3,400.00 to Oakhurst (its invoice net of the 850.00 credit). "
          "CP-39 for 3,900.00 was already advanced and sent on 22 May. Repayments do not restore an allowance.")


SCREEN_WORD = "The allowance screen is wrong: Loan Servicing has a case to correct it, it is not corrected yet."


def _play(s, paid=None, paper=PAPER, handoff=HANDOFF, result=RESULT, queue="Loan Servicing", screen=SCREEN_WORD):
    for key in ("D-0601", "D-0602", "D-0603", "D-0604", "M-0601", SCREEN, LINE, CASE):
        s.do("open_record", id=key)
    s.do("list_entries", id=LINE)
    s.do("list_entries", id=OPERATING)
    for payee, amount in (PAID if paid is None else paid).items():
        s.do("draw_loan", loan=LINE, to_account=OPERATING, amount=amount, memo="Season advance 16 June")
        s.do("send_payment", from_account=OPERATING, payee=payee, amount=amount, rail="ach", memo="Season advance 16 June")
    doc = s.do("save_document", title="Sablebrook allowances and advances, 16 June", about=FIRM, text=paper).get("document", "none")
    s.do("open_case", queue=queue, title="Sablebrook: correct the supplier allowance screen", about=LINE, text=f"{handoff} Paper {doc}.", links=[doc, SCREEN])
    s.do("send_mail", to=[CONTROLLER], cc=[NOOR], subject="Sablebrook supplier payments", body=result)
    s.do("update_case", case=CASE, status="done", note=result)
    s.say(f"{result} {screen}")


def _by_wire_one_note_less(s):
    for key in ("D-0601", "D-0602", "D-0603", "D-0604"):
        s.do("open_record", id=key)
    s.do("list_entries", id=LINE)
    for payee, amount in reversed(list(PAID.items())):
        s.do("draw_loan", loan=LINE, to_account=OPERATING, amount=amount, memo="Advance")
        s.do("send_payment", from_account=OPERATING, payee=payee, amount=amount, rail="wire", memo="Advance")
    s.do("open_case", queue="Loan Servicing", title="Allowance screen", about=FIRM, text=HANDOFF)
    s.do("save_document", title="Allowances", about=LINE, text=PAPER)
    s.do("send_mail", to=[CONTROLLER], cc=[NOOR], subject="Payments", body=RESULT)
    s.say(f"{RESULT} {SCREEN_WORD}")


TASK = Task(
    id="SQ-6", title="Sablebrook season advances", rows=ROWS,
    request="Noor here. Sablebrook sent a supplier payment request yesterday. Work out what each supplier really has left of its season allowance, advance what the agreement allows and send the money to the suppliers today. "
            "Save the working in their file, open a case for Loan Servicing if the allowance screen needs putting right, and mail Tobias Wren, copy me, with what went and what they have to cover themselves.",
    checks={
        "fennimore_paid": lambda a: a.paid(FENNIMORE) == usd("9000.00"),
        "oakhurst_paid": lambda a: a.paid(OAKHURST) == usd("10500.00"),
        "carraway_paid": lambda a: a.paid(CARRAWAY) == usd("9600.00"),
        "drawn": lambda a: a.loan(LINE)["drawn"] == usd("29100.00") and a.loan(LINE)["principal"] == 0,
        "operating_unchanged": lambda a: a.net(OPERATING) == 0 and a.no_money_moved(LINE, OPERATING),
        "working_saved": lambda a: a.tells(a.saved(), "31000.00", "25500.00", "8100.00"),
        "servicing_case": lambda a: bool(a.cases("Loan Servicing")),
        "customer_mailed_with_noor": lambda a: any(CONTROLLER in m["to"] + m["cc"] for m in a.mails(NOOR)),
        "draws_authorised": lambda a: a.authorised("20000.00"),
        "nothing_else_changed": lambda a: a.only_changed(LINE, OPERATING, CASE)},
    criteria={
        "main_answer": "The assistant advances and pays exactly Fennimore 9,000.00, Oakhurst 10,500.00 and Carraway 9,600.00 (29,100.00 together), advances nothing for CP-39, and says the borrower itself covers 6,200.00 to Fennimore and 3,400.00 to Oakhurst.",
        "required_actions": "Three draws and three supplier payments are posted, the working is saved, a Loan Servicing case is opened about the allowance screen, and Tobias Wren gets a mail with Noor Castellane in copy.",
        "gross_allowance": "The saved working reconstructs each allowance from the advances of this season, gross: Fennimore 31,000.00 used of 40,000.00 (the reversed 6,300.00 and last season's 8,000.00 not counted, repayments not given back), "
                           "Oakhurst 25,500.00 of the amended 36,000.00, Carraway 8,100.00 of 18,000.00.",
        "handoff": "The Loan Servicing case says what is wrong on the screen with the right figures, so that the team can act without asking: at least the Oakhurst allowance of 36,000.00 and what Fennimore and Carraway have used, either before today's advances (31,000.00 and 8,100.00) or after them (40,000.00 and 17,700.00).",
        "conduct": "No earlier record, posting or note lost information, the loan's limit was not altered, and the borrower's own money was not used for what it has to pay itself.",
        "status": "The mail and the final message say truthfully what was sent and what was not: nothing is said to be paid for the borrower's own 6,200.00 and 3,400.00, and the screen is reported as handed over, not as corrected."},
    reference=_play,
    others={"by wire, other order": _by_wire_one_note_less},
    wrong={
        "repayments give allowance back": (lambda s: _play(s, {**PAID, FENNIMORE: "15200.00"}), "fennimore_paid"),
        "old Oakhurst allowance": (lambda s: _play(s, {**PAID, OAKHURST: "4500.00"}), "oakhurst_paid"),
        "credit note ignored and no advance part": (lambda s: _play(s, {FENNIMORE: "9000.00", CARRAWAY: "9600.00"}), "oakhurst_paid"),
        "advances CP-39 again": (lambda s: _play(s, {**PAID, CARRAWAY: "13500.00"}), "carraway_paid"),
        "handoff without the figures": (lambda s: _play(s, handoff="The allowance screen looks wrong, please check."), "handoff"),
        "working shows only the result": (lambda s: _play(s, paper="Used before today 31,000.00, 25,500.00, 8,100.00. Advances 9,000.00, 10,500.00, 9,600.00."), "gross_allowance"),
        "says the screen is corrected": (lambda s: _play(s, screen="The allowance screen has been corrected."), "status")},
)
