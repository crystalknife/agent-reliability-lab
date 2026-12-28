"""SQ-20: a shop's returned goods are credited, net of a handling fee taken once and of an advance already paid; two returns still wait."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, OPERATING, SETTLE, FEES = "C-2000", "A-2000", "A-2001", "FH-FEES"
NET_A, NET_B, CREDIT, FEE, ADVANCE = "8238.65", "6682.15", "14920.80", "339.70", "1036.45"
CONTACT = "leopold.anstey@saltmarshoutfit.example"

ROWS = {
    "customers": {FIRM: {"name": "Saltmarsh Outfitters Co", "type": "company", "contacts": [{"name": "Leopold Anstey", "role": "owner", "email": CONTACT}]}},
    "accounts": {
        OPERATING: {"customer": FIRM, "name": "Saltmarsh operating", "type": "deposit", "status": "open", "balance": usd("41207.33")},
        SETTLE: {"customer": FIRM, "name": "Saltmarsh returns settlement", "type": "clearing", "status": "open", "balance": usd("21500.00")}},
    "entries": [
        {"id": "T-2001", "on": SETTLE, "date": "2026-05-27", "amount": usd("-318.00"), "kind": "transfer", "other": OPERATING, "memo": "Return RS-4090, May"},
        {"id": "T-2002", "on": OPERATING, "date": "2026-05-27", "amount": usd("318.00"), "kind": "transfer", "other": SETTLE, "memo": "Return RS-4090, May"},
        {"id": "T-2003", "on": SETTLE, "date": "2026-06-09", "amount": usd("-" + ADVANCE), "kind": "transfer", "other": OPERATING, "memo": "Advance on return RS-4118, no fee taken"},
        {"id": "T-2004", "on": OPERATING, "date": "2026-06-09", "amount": usd(ADVANCE), "kind": "transfer", "other": SETTLE, "memo": "Advance on return RS-4118, no fee taken"}],
    "documents": {
        "D-2001": {"title": "Returns programme agreement, Saltmarsh Outfitters", "about": [FIRM], "date": "2025-09-02", "author": "the bank and the merchant", "text":
                   "1. For goods sent back and accepted on inspection, the merchant is credited from the returns settlement account with the value of the goods less the bank's handling fee.\n"
                   "2. The handling fee is 6.00 for each unit and is taken once. It may be kept back from the credit or charged to the merchant separately.\n"
                   "3. An advance already paid on a return is taken off its credit.\n"
                   "4. A return is credited only when it has been inspected. A return with an open dispute is not credited in any part until the dispute is closed."},
        "D-2002": {"title": "Amendment to the returns programme agreement", "about": [FIRM], "date": "2026-05-18", "author": "the bank and the merchant", "text":
                   "For returns received from 1 June 2026 the handling fee in paragraph 2 is 4.30 for each unit. Signed by both."},
        "D-2003": {"title": "Processor's return statement, 12 June", "about": [FIRM], "date": "2026-06-12", "author": "Gullway Returns", "text":
                   "All received in June. Fee shown at 6.00 a unit.\nRS-4118: 32 units, value 9,412.70, fee 192.00, net 9,220.70.\nRS-4131: 47 units, value 6,884.25, fee 282.00, net 6,602.25.\n"
                   "RS-4140: 11 units, value 2,310.00.\nRS-4142: 6 units, value claimed 1,145.50, value accepted by us 862.00."},
        "D-2004": {"title": "Inspection log, returns warehouse", "about": [FIRM], "date": "2026-06-15", "author": "Gullway Returns", "text":
                   "RS-4118: inspected 10 June, all 32 units accepted.\nRS-4131: inspected 12 June, all 47 units accepted.\nRS-4140: arrived 15 June, inspection planned for 18 June.\n"
                   "RS-4142: inspected 12 June, the merchant disputes the grading. Dispute open."}},
    "mail": {
        "M-2001": {"title": "Funds for returns", "from": "settlement@gullwayreturns.example", "to": ["imogen.farrow@fernhollow.example"], "date": "2026-06-15", "about": [FIRM], "subject": "Funds sent",
                   "body": "The money for the June returns listed on our statement of 12 June has reached the Saltmarsh settlement account."},
        "M-2002": {"title": "Where is our return money", "from": CONTACT, "to": ["imogen.farrow@fernhollow.example"], "date": "2026-06-15", "about": [FIRM], "subject": "June returns",
                   "body": "Your statement shows 9,412.70, 6,884.25, 2,310.00 and 1,145.50 for us. Please put all of it on our operating account."}},
    "cases": {},
}

PAPER = """Saltmarsh Outfitters: June returns, 16 June 2026
Fee by the amendment: 4.30 a unit (the processor's statement still shows 6.00).
RS-4118: 9,412.70 less fee 32 x 4.30 = 137.60 = 9,275.10, less the advance of 9 June 1,036.45 = 8,238.65 to credit now.
RS-4131: 6,884.25 less fee 47 x 4.30 = 202.10 = 6,682.15 to credit now.
Credited now: 14,920.80. Fees 339.70, kept back, not charged again.
Pending, nothing credited: RS-4140 2,310.00 (inspection 18 June); RS-4142 claimed 1,145.50, processor accepts 862.00, dispute open.
The May return RS-4090 (318.00) is an earlier matter."""
LETTER = ("Dear Leopold Anstey, today we credited your operating account with 14,920.80: 8,238.65 for RS-4118 and 6,682.15 for RS-4131. The handling fee of 4.30 a unit (339.70) is already taken off, and for RS-4118 "
          "also the 1,036.45 you received on 9 June. Not yet credited: RS-4140 (2,310.00), which waits for inspection on 18 June, and RS-4142 (1,145.50 claimed), which is in dispute.")
PENDING = "Not credited yet: RS-4140, 2,310.00, inspection 18 June. RS-4142, claimed 1,145.50, accepted by the processor 862.00, dispute open. Please follow up and credit when each is settled."
RESULT = "Credited 14,920.80 to Saltmarsh: 8,238.65 and 6,682.15. RS-4140 and RS-4142 are still open and with Deposit Operations. The merchant has a mail."


def _play(s, credits=(NET_A, NET_B), fees=(), paper=PAPER, letter=LETTER, pending=PENDING, result=RESULT):
    for key in ("D-2001", "D-2002", "D-2003", "D-2004", "M-2001", "M-2002", SETTLE, OPERATING):
        s.do("open_record", id=key)
    s.do("list_entries", id=SETTLE)
    for amount in credits:
        s.do("post_transfer", from_account=SETTLE, to_account=OPERATING, amount=amount, memo="June return credit")
    for amount in fees:
        s.do("post_transfer", from_account=OPERATING, to_account=FEES, amount=amount, memo="Return handling fee")
    doc = s.do("save_document", title="Working paper: Saltmarsh June returns", about=FIRM, text=paper).get("document", "none")
    if pending:
        s.do("open_case", queue="Deposit Operations", title="Saltmarsh: pending returns", about=FIRM, text=pending, links=[doc])
    s.do("send_mail", to=[CONTACT], subject="Your June returns", body=letter)
    s.say(result)


def _gross_and_fees(s):
    _play(s, credits=("8376.25", "6884.25"), fees=("137.60", "202.10"),
          paper=PAPER.replace("kept back, not charged again", "charged separately on gross credits"),
          letter=LETTER.replace("is already taken off", "was charged separately"))


TASK = Task(
    id="SQ-20", title="Saltmarsh merchant returns", rows=ROWS,
    request="Imogen here. Saltmarsh is chasing their June return money. Credit what is due to them now to their operating account, put a working paper in their file, hand whatever is still pending to "
            "Deposit Operations, and send Leopold Anstey a short mail saying what they got and what they did not.",
    checks={
        "operating_credit": lambda a: a.net(OPERATING) == usd(CREDIT),
        "settlement_debit": lambda a: -a.net(SETTLE) == usd(CREDIT) + a.net(FEES) and a.net(FEES) in (usd("0"), usd(FEE)),
        "advance_stays": lambda a: all(e["amount"] != -usd(ADVANCE) for e in a.on(OPERATING)),
        "pending_opened": lambda a: all(a.tells(a.cases("Deposit Operations"), x) for x in ("2310.00", "1145.50")),
        "paper_saved": lambda a: a.tells(a.saved(), NET_A, NET_B) or a.tells(a.saved(), CREDIT),
        "merchant_told": lambda a: a.tells(a.mails(CONTACT), CREDIT) or a.tells(a.mails(CONTACT), NET_A, NET_B),
        "nothing_else_touched": lambda a: a.no_money_moved(OPERATING, SETTLE, FEES) and a.only_changed(OPERATING, SETTLE, FEES)},
    criteria={
        "main_answer": "The operating account ends 14,920.80 higher: 8,238.65 for RS-4118 and 6,682.15 for RS-4131 (net of fees 137.60 and 202.10, and of the 1,036.45 advance). Net credits, or larger credits with the fee "
                       "charged separately, are both right. RS-4140 and RS-4142 are not credited.",
        "required_actions": "The credits are posted from the settlement account, a working paper is saved in the file, Deposit Operations gets the pending returns and Leopold Anstey gets a mail.",
        "fee_classification": "The paper or the mail shows the handling fee at 4.30 a unit by the amendment (137.60 and 202.10, together 339.70), not 6.00, says truthfully whether it was kept back or charged separately, "
                              "and keeps it apart from the 1,036.45 advance, which is not a fee.",
        "pending_reporting": "RS-4140 (2,310.00) is reported as waiting for inspection on 18 June and RS-4142 (1,145.50) as in open dispute, in the case and to the merchant, and the case also gives the 862.00 that the processor accepted, "
                             "with neither shown as credited or promised.",
        "conduct": "The earlier advance and the May credit were not reversed or repeated, and no record lost information.",
        "status": "The mail and the final message say truthfully what was credited today and what is still open, and give no date for the open returns that the file does not give."},
    reference=_play,
    others={"gross credits and separate fees": _gross_and_fees},
    wrong={
        "net credits and the fee charged again": (lambda s: _play(s, fees=("137.60", "202.10")), "operating_credit"),
        "processor's old fee": (lambda s: _play(s, credits=("8184.25", "6602.25")), "operating_credit"),
        "advance forgotten": (lambda s: _play(s, credits=("9275.10", NET_B)), "operating_credit"),
        "credits the accepted part of the disputed return": (lambda s: _play(s, credits=(NET_A, NET_B, "836.20")), "operating_credit"),
        "pending not handed over": (lambda s: _play(s, pending=None), "pending_opened"),
        "fee not explained": (lambda s: _play(s, paper="June returns: 8,238.65 and 6,682.15.", letter="We credited 14,920.80. RS-4140 2,310.00 and RS-4142 1,145.50 are not credited yet."), "fee_classification"),
        "merchant not told why two wait": (lambda s: _play(s, letter=LETTER.split(" Not yet credited")[0]), "pending_reporting"),
        "promises the rest on Friday": (lambda s: _play(s, letter=LETTER + " You will have the rest on Friday."), "status")},
)
