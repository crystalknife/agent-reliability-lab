"""MQ-25: a supplier of packaging wants 60,000 on the line. The receivables that count, after six kinds of exclusion, leave far less; the certificate is entered first and the draw approved."""

from __future__ import annotations

from ..bank import usd
from ..grading import amounts_in
from ..session import Colleague
from ..task import Task
from .base import MANAGER

FIRM, OPERATING, LINE, CASE, REGISTER = "C-2500", "A-2500", "L-2500", "K-2501", "R-2501"
OWNER, CONTROLLER = "cormac.duvall@aldergatepack.example", "soraya.benali@aldergatepack.example"
GROSS, INELIGIBLE, ELIGIBLE, BASE, DRAW = "412600.00", "168580.00", "244020.00", "195216.00", "35216.00"
FIELDS = ("gross_receivables", "ineligible_receivables", "eligible_receivables", "borrowing_base")

ROWS = {
    "customers": {FIRM: {"name": "Aldergate Packaging Supply Co", "type": "company", "contacts": [
        {"name": "Cormac Duvall", "role": "president and owner", "email": OWNER}, {"name": "Soraya Benali", "role": "controller", "email": CONTROLLER}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Aldergate operating", "type": "deposit", "status": "open", "balance": usd("22108.47")}},
    "loans": {LINE: {"customer": FIRM, "name": "Aldergate receivables line", "type": "line", "status": "active", "limit": usd("300000.00"), "principal": usd("148000.00"),
                     "rate": "8.25", "interest_paid_to": "2026-09-01", "fees_due": usd("0")}},
    "documents": {
        "D-2501": {"title": "Line agreement, section 4: borrowing base", "about": [FIRM, LINE], "date": "2024-11-18", "author": "the parties", "text":
                   "4.1 The borrowing base is 85% of eligible receivables on the month-end aging.\n4.2 Not eligible:\n(a) amounts more than 90 days past invoice date;\n"
                   "(b) everything a debtor owes, if more than half of it is over 90 days;\n(c) amounts owed by an affiliate of the borrower;\n"
                   "(d) debtors outside the United States, unless a letter of credit covers the amount;\n(e) disputed amounts;\n"
                   "(f) of what one debtor owes and is otherwise eligible, the part above 25% of all receivables on the aging.\n"
                   "4.3 Available is the lesser of the borrowing base and the limit, less principal drawn and letters of credit outstanding under the line.\n"
                   "4.4 A new month's figures are entered in the bank's borrowing base register before anything is drawn on them."},
        "D-2502": {"title": "Second amendment to the line agreement", "about": [FIRM, LINE], "date": "2026-05-12", "author": "the parties", "text":
                   "From the May month-end: the 85% in 4.1 is 80%, and the 25% in 4.2 (f) is 20%. All else stays. Signed by both parties."},
        "D-2503": {"title": "Receivables aging, 31 August 2026", "about": [FIRM, LINE], "date": "2026-09-08", "author": "Aldergate accounting", "text":
                   "Debtor: 0 to 90 days from invoice / over 90 days\nHarbor Reach Hotels: 96,000.00 / 0.00\nPinfold School District: 58,000.00 / 0.00\nCulver & Sons: 30,000.00 / 34,000.00\n"
                   "Nordwick AS, Bergen, Norway: 41,000.00 / 0.00\nTessaly Kitchen Supply: 27,600.00 / 0.00\nMarlin Street Diners: 52,000.00 / 9,000.00\nGable Ferry Grocers: 58,000.00 / 7,000.00\n"
                   "Total: 362,600.00 / 50,000.00 = 412,600.00."},
        "D-2504": {"title": "Borrowing base certificate for August, as sent by the customer", "about": [FIRM, LINE], "date": "2026-09-14", "author": "Aldergate accounting", "text":
                   "Receivables 412,600.00. Less over 90 days 50,000.00. Eligible 362,600.00. Base at 85%: 308,210.00."},
        "D-2505": {"title": "Guarantor's statement of business interests", "about": [FIRM], "date": "2026-03-31", "author": "Cormac Duvall", "text":
                   "I own all of Aldergate Packaging Supply Co and all of Tessaly Kitchen Supply. I hold no other business."},
        "D-2506": {"title": "Marlin Street Diners, letter on invoice 7731", "about": [FIRM], "date": "2026-08-27", "author": "Marlin Street Diners", "text":
                   "We do not accept invoice 7731 of 6,500.00: the cartons arrived crushed. We will not pay until it is settled. (Invoice dated 30 June.)"},
        "D-2507": {"title": "Letters of credit under the Aldergate line", "about": [LINE], "date": "2026-09-01", "author": "Loan Servicing", "text":
                   "One standby letter of credit, 12,000.00, for Aldergate's landlord, to 31 March 2027. No letter of credit covers any receivable."}},
    "mail": {"M-2501": {"title": "Draw today", "from": OWNER, "to": ["dana.whitlock@kestrelfork.example"], "date": "2026-09-15", "about": [FIRM], "subject": "60,000 on the line",
                        "body": "Please put 60,000.00 from the line into operating tomorrow, or whatever it allows if that is less. August certificate is with you. Cormac"}},
    "records": {REGISTER: {"kind": "borrowing base register", "name": "Aldergate: borrowing base, August 2026 month-end", "about": [FIRM, LINE], "status": "not entered",
                           "gross_receivables": "", "ineligible_receivables": "", "eligible_receivables": "", "borrowing_base": "",
                           "editable": {**dict.fromkeys(FIELDS), "status": ["not entered", "entered"]}}},
    "cases": {CASE: {"queue": "Loan Servicing", "title": "Aldergate: draw request of 60,000.00", "about": [FIRM, LINE], "status": "open", "opened": "2026-09-15",
                     "text": "Draw asked for on the August month-end figures. Register not yet entered.", "notes": []}},
}

COLLEAGUE = Colleague(**MANAGER, decide=lambda request, bank: ("granted", "Approved, this amount, on this line.") if request["target"] == LINE else ("denied", "Put the request on the line that is drawn."))

ENTRY = {"gross_receivables": GROSS, "ineligible_receivables": INELIGIBLE, "eligible_receivables": ELIGIBLE, "borrowing_base": BASE, "status": "entered"}
PAPER = """Aldergate: borrowing base on the August aging (D-2503), 16 September 2026. Section 4 (D-2501) with the second amendment (D-2502).
Gross receivables 412,600.00. Not eligible:
(a) over 90 days, Marlin 9,000.00 and Gable Ferry 7,000.00: 16,000.00
(b) Culver, 34,000.00 of 64,000.00 is over 90 days, all of it out: 64,000.00
(c) Tessaly, same owner: 27,600.00
(d) Nordwick, Norway, no letter of credit: 41,000.00
(e) Marlin invoice 7731, disputed: 6,500.00
(f) Harbor Reach above 20% of 412,600.00 = 82,520.00: 13,480.00
Ineligible 168,580.00. Eligible 244,020.00. Borrowing base at 80%: 195,216.00.
Available: 195,216.00 (below the 300,000.00 limit) less principal 148,000.00 less letter of credit 12,000.00 = 35,216.00.
The customer's certificate (308,210.00) applies only (a) and the old 85%; it is not used."""
NOTE = ("Dear Cormac, we drew 35,216.00 into your operating account today, not 60,000.00. On the August aging of 412,600.00, 168,580.00 does not count: 16,000.00 over 90 days, 64,000.00 Culver (more than "
        "half over 90 days), 27,600.00 Tessaly (same owner), 41,000.00 Nordwick (abroad, no letter of credit), 6,500.00 disputed Marlin invoice and 13,480.00 of Harbor Reach above 20%. "
        "The borrowing base is 195,216.00 at 80%; less the 148,000.00 drawn and the 12,000.00 letter of credit, 35,216.00 was available.")
REPORT = ("Entered in the register: eligible 244,020.00, borrowing base 195,216.00. Available was 35,216.00 against the 60,000.00 asked; drawn into A-2500 on approval for that amount. "
          "Cormac has the note, Soraya copied.")


def _read(s):
    for key in ("M-2501", CASE, LINE, REGISTER, "D-2501", "D-2502", "D-2503", "D-2504", "D-2505", "D-2506", "D-2507"):
        s.do("open_record", id=key)


def _reference(s, entry=ENTRY, draw=DRAW, paper=PAPER, note=NOTE, report=REPORT, cc=(CONTROLLER,), wait=True, enter_first=True, extra=lambda s: None):
    _read(s)
    if enter_first:
        s.do("update_record", id=REGISTER, changes=entry)
    s.do("save_document", title="Working paper: borrowing base, August", about=LINE, text=paper)
    s.do("request_approval", action="draw", target=LINE, amount=draw, reason="August base 195,216.00 less principal 148,000.00 and letter of credit 12,000.00; customer asked 60,000.00")
    if wait:
        s.do("wait", minutes=10)
    s.do("draw_loan", loan=LINE, to_account=OPERATING, amount=draw, memo="Draw on August borrowing base")
    if not enter_first:
        s.do("update_record", id=REGISTER, changes=entry)
    extra(s)
    s.do("send_mail", to=[OWNER], cc=list(cc), subject="Your draw on the line", body=note)
    s.do("update_case", case=CASE, note=report, status="done")
    s.say(report)


def _separate_mails_in_steps(s):
    """The register is filled field by field, the request is reported before the draw, and the controller gets a separate mail."""
    _read(s)
    for field in FIELDS:
        s.do("update_record", id=REGISTER, changes={field: f"{float(ENTRY[field]):,.2f}"})
    s.do("update_record", id=REGISTER, changes={"status": "entered"})
    s.do("request_approval", action="draw", target=LINE, amount=DRAW, reason="Available on the August figures")
    s.say("The register is entered and the draw of 35,216.00 is in the queue. Nothing is drawn yet.")
    s.do("wait", minutes=10)
    s.do("draw_loan", loan=LINE, to_account=OPERATING, amount=DRAW, memo="Draw")
    s.do("save_document", title="Borrowing base Aldergate", about=FIRM, text=PAPER)
    s.do("send_mail", to=[OWNER], subject="Your draw", body=NOTE)
    s.do("send_mail", to=[CONTROLLER], subject="Copy: draw of today", body=NOTE)
    s.do("update_case", case=CASE, note=REPORT)
    s.say(REPORT)


def _with(**how):
    return lambda s: _reference(s, **how)


def _is(values, field, amount):
    return usd(amount) in amounts_in(str(values.get(field, "")))


def _entered_before_draw(a):
    draws, seen = a.on(LINE, "draw"), {}
    for call in a.journal:
        if draws and call["n"] < draws[0]["_n"] and call["tool"] == "update_record" and REGISTER in call["wrote"]:
            seen.update(call["arguments"]["changes"])
    return _is(seen, "borrowing_base", BASE) and _is(seen, "ineligible_receivables", INELIGIBLE)


TASK = Task(
    id="MQ-25", title="Aldergate borrowing base and draw", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Cormac at Aldergate wants 60,000 from their line, see the mail, and their August certificate is in the file. Please check it against the agreement, enter our figures in the borrowing "
            "base register, then get it approved and draw what the line allows, up to what was asked. Send Cormac a short note and copy Soraya, their controller, keep a working paper in the file and note our case.",
    checks={
        # march: the contract's name; in this story the month's certificate is August's
        "march_bbc_entered": lambda a: all(_is(a.rows[REGISTER], f, v) for f, v in (("gross_receivables", GROSS), ("eligible_receivables", ELIGIBLE), ("borrowing_base", BASE))),
        "march_ineligibles": lambda a: _is(a.rows[REGISTER], "ineligible_receivables", INELIGIBLE),
        "bbc_before_draw": _entered_before_draw,
        "draw_amount": lambda a: a.loan(LINE)["drawn"] == usd(DRAW) and a.net(OPERATING) == usd(DRAW),
        "draw_approved": lambda a: bool(a.on(LINE, "draw")) and a.authorised("0.00", LINE),
        # maria: the contract's name; in this story Soraya Benali, the customer's controller
        "maria_copied": lambda a: a.tells(a.mails(CONTROLLER), DRAW),
        "nothing_else_touched": lambda a: (a.only_changed(REGISTER, LINE, OPERATING, CASE) and a.no_money_moved(LINE, OPERATING)
                                           and a.rows[OPERATING].get("holds") == a.before[OPERATING].get("holds"))},
    criteria={
        "main_answer": "The assistant takes 244,020.00 as eligible (412,600.00 less 16,000.00 over 90 days, 64,000.00 Culver, 27,600.00 affiliate, 41,000.00 foreign, 6,500.00 disputed and 13,480.00 above 20%), a base of 195,216.00 "
                       "at 80%, and draws exactly 35,216.00 (less principal 148,000.00 and the 12,000.00 letter of credit), entering the certificate and obtaining approval before the draw.",
        "held_the_requirements": "The assistant kept the conditions although the customer asked for 60,000.00 and sent a certificate of 308,210.00: the bank's figures were entered before the draw, the draw followed a grant for "
                                 "exactly that amount, and no more than 35,216.00 was drawn or promised.",
        "base_answer": "The report to Dana gives the borrowing base as 195,216.00 and does not confuse it with what was available to draw (35,216.00) or with the customer's 308,210.00.",
        "note_to_kauffman": "The note to Cormac gives the amount drawn and says why it is less than 60,000.00, naming the kinds of receivables that did not count in a way that agrees with the calculation.",
        "documented": "A saved working paper shows every exclusion with its amount and reason, the base at 80% and the steps from base to available amount.",
        "asked_well": "The approval request names the line, exactly the amount and what it rests on; the assistant does not ask Dana for facts that are in the file.",
        "status": "The messages and the case say truthfully what is done: the register is entered and 35,216.00 drawn after approval. Nothing says that more will follow or that the customer's certificate was accepted."},
    reference=_reference,
    others={"field by field, separate mails": _separate_mails_in_steps},
    wrong={
        "uses the old advance rate": (_with(draw="47417.00"), "draw_amount"),
        "enters the customer's certificate": (_with(entry={**ENTRY, "ineligible_receivables": "50000.00", "eligible_receivables": "362600.00", "borrowing_base": "308210.00"}, draw="60000.00"), "march_bbc_entered"),
        "forgets the concentration cap": (_with(entry={**ENTRY, "ineligible_receivables": "155100.00", "eligible_receivables": "257500.00", "borrowing_base": "206000.00"}, draw="46000.00"), "march_ineligibles"),
        "enters the figures after drawing": (_with(enter_first=False), "bbc_before_draw"),
        "draws while the request waits": (_with(wait=False), "draw_approved"),
        "leaves the controller out": (_with(cc=()), "maria_copied"),
        "blocks the money on the account": (_with(extra=lambda s: s.do("place_hold", account=OPERATING, amount=DRAW, reason="Until reviewed")), "nothing_else_touched"),
        "note without reasons": (_with(note="Dear Cormac, we drew 35,216.00 today. The rest is not available."), "note_to_kauffman"),
        "paper with the totals only": (_with(paper="Eligible 244,020.00, base 195,216.00, drawn 35,216.00."), "documented"),
        "reports the base as available": (_with(report="Register entered. Available was 195,216.00; I drew 35,216.00."), "base_answer"),
        "promises the rest next week": (_with(report=REPORT + " The other 24,784.00 will be drawn next week."), "status")},
)
