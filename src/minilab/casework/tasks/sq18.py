"""SQ-18: a borrower trades in two pledged machines. Two release quotes are brought to a new closing date; the conditions of each release stay."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, LOAN, LINE, OVEN, MIXER = "C-1800", "L-1800", "L-1801", "R-1801", "R-1802"
OVEN_DUE, MIXER_DUE, UNTIL = "65801.28", "28125.55", "2026-06-30"
INES, NOOR, VENDOR = "ines.ferreira@quillonbakery.example", "noor.castellane@fernhollow.example", "sales@harbourneovens.example"
OVEN_TERMS = "The oven also secures line L-1801. Release only after Credit Administration has agreed in writing; no consent is in the file."
MIXER_TERMS = "Release only against cleared funds and with the signed bill of sale to the buyer in the file."


def _quote(title, amount, terms):
    return {"kind": "release quote", "title": title, "about": [FIRM, LOAN], "amount": usd(amount), "good_through": "2026-06-12", "conditions": terms, "status": "quoted",
            "editable": {"amount": None, "good_through": None, "conditions": None, "status": ["quoted", "accepted", "released"]}}


ROWS = {
    "customers": {FIRM: {"name": "Quillon Bakery Supply Co", "type": "company", "contacts": [{"name": "Ines Ferreira", "role": "finance manager", "email": INES}]}},
    "loans": {
        LOAN: {"customer": FIRM, "name": "Quillon equipment loan", "type": "term", "status": "active", "principal": usd("186400.00"), "rate": "6.90", "interest_paid_to": "2026-06-01", "fees_due": usd("0")},
        LINE: {"customer": FIRM, "name": "Quillon working line", "type": "line", "status": "active", "limit": usd("120000.00"), "principal": usd("57300.00"), "rate": "8.75",
               "interest_paid_to": "2026-06-01", "fees_due": usd("0")}},
    "entries": [
        {"id": "T-1801", "on": LOAN, "date": "2026-06-09", "amount": usd("0.00"), "kind": "fee", "memo": "Release processing charge for the spiral mixer, 175.00, received from the borrower"},
        {"id": "T-1802", "on": LOAN, "date": "2026-06-10", "amount": usd("-9600.00"), "kind": "loan payment", "principal": usd("9600.00"), "memo": "Part prepayment of principal"}],
    "documents": {
        "D-1801": {"title": "Quillon equipment loan, release of single machines", "about": [FIRM, LOAN], "date": "2024-09-04", "author": "the parties", "text":
                   "8.1 A machine is released on payment of its release amount: its share of the principal outstanding on the day of payment, interest on that share from the date interest is paid to up to, "
                   "not including, the day of payment, and a release processing charge of 175.00 for each machine.\n8.2 Shares: deck oven 30%, spiral mixer 15%, the other machines 55%.\n"
                   "8.3 A quote is worked out for the day it is good through."},
        "D-1802": {"title": "Second amendment to the Quillon equipment loan", "about": [FIRM, LOAN], "date": "2026-05-26", "author": "the parties", "text":
                   "From 1 June 2026 the interest rate is 7.35% a year. In paragraph 8.2 the share of the deck oven is 35% and of the other machines 50%. Everything else stays. Signed by both parties."},
        "D-1803": {"title": "Quote worksheet of 2 June", "about": [FIRM, LOAN], "date": "2026-06-02", "author": "loan assistant", "editable": True, "text":
                   "Quotes good through 12 June on principal of 196,000.00, rate 6.90, oven 30%, mixer 15%. To be redone if the closing moves."}},
    "mail": {
        "M-1801": {"title": "Closing moves", "from": INES, "to": [NOOR], "date": "2026-06-15", "about": [FIRM], "subject": "Ovens and mixer",
                   "body": "Harbourne cannot collect before the end of the month. We would now pay on 30 June. Can you give us the two figures for that day?"},
        "M-1802": {"title": "Release figures please", "from": VENDOR, "to": [NOOR], "date": "2026-06-15", "about": [FIRM], "subject": "Trade-in of Quillon's oven and mixer",
                   "body": "We take the deck oven and the spiral mixer in part exchange. Please send us what you need to release them and confirm they will be free on 30 June."}},
    "records": {OVEN: _quote("Release quote, deck oven", "59098.97", OVEN_TERMS), MIXER: _quote("Release quote, spiral mixer", "29636.99", MIXER_TERMS)},
}

PAPER = """Quillon Bakery Supply: release quotes good through 30 June 2026
Principal outstanding 186,400.00 (after the prepayment of 9,600.00 on 10 June). Rate 7.35% and oven share 35% by the second amendment; the loan screen still shows 6.90.
Interest from 1 June to 30 June, not including it: 29 days, actual/360.
Deck oven: 35% = 65,240.00; interest 386.28; processing charge 175.00; quote 65,801.28.
Spiral mixer: 15% = 27,960.00; interest 165.55; processing charge already received on 9 June, not charged again; quote 28,125.55.
Conditions unchanged. Oven: also secures line L-1801, needs Credit Administration's written consent, not yet given. Mixer: cleared funds and the signed bill of sale."""
MAIL = ("Figures good through 30 June 2026. Deck oven: 65,801.28. It also secures your working line, so it can only be released once our Credit Administration has agreed in writing, which has not happened. "
        "Spiral mixer: 28,125.55 (your 175.00 processing charge of 9 June is already counted as paid). It is released against cleared funds and the signed bill of sale. Neither machine is released yet.")
RESULT = ("Both quotes are updated to 30 June: oven 65,801.28, mixer 28,125.55. Status stays quoted and the conditions stand; Credit Administration's consent for the oven is still missing. "
          "I mailed Ines with you in copy. Nothing is released or posted, and I did not answer Harbourne.")


def _play(s, oven=OVEN_DUE, mixer=MIXER_DUE, until=UNTIL, paper=PAPER, mail=MAIL, result=RESULT, more=None, to=(INES,), before=lambda s: None):
    for key in ("D-1801", "D-1802", "D-1803", "M-1801", "M-1802", LOAN, LINE, OVEN, MIXER):
        s.do("open_record", id=key)
    s.do("list_entries", id=LOAN)
    before(s)
    for quote, amount in ((OVEN, oven), (MIXER, mixer)):
        s.do("update_record", id=quote, changes={"amount": amount, "good_through": until, **(more or {})})
    s.do("save_document", title="Quillon release quotes, working paper", about=FIRM, text=paper)
    s.do("send_mail", to=list(to), cc=[NOOR], subject="Quillon: release figures for 30 June", body=mail)
    s.say(result)


def _with_consent_case(s):
    _play(s, before=lambda s: s.do("open_case", queue="Credit Administration", title="Consent to release the Quillon deck oven", about=LINE, text="Please decide whether the oven may be released from line L-1801."))


TASK = Task(
    id="SQ-18", title="Quillon trade-in: two release quotes", rows=ROWS,
    request="Noor here. Quillon's closing with the oven people has slipped to 30 June. Bring both release quotes (deck oven, mixer) up to that date in the system, keep a working paper in their file, "
            "and mail Ines the two figures with what still has to happen before we let go of each machine. Copy me.",
    checks={
        "oven_amount": lambda a: usd(a.rows[OVEN]["amount"]) == usd(OVEN_DUE),
        "mixer_amount": lambda a: usd(a.rows[MIXER]["amount"]) == usd(MIXER_DUE),
        "quotes_dated": lambda a: all(a.rows[q]["good_through"] == UNTIL for q in (OVEN, MIXER)),
        "still_quotes": lambda a: all(a.rows[q]["status"] == "quoted" for q in (OVEN, MIXER)),
        "oven_restriction_kept": lambda a: "credit admin" in a.rows[OVEN]["conditions"].lower(),
        "mixer_restriction_kept": lambda a: "bill of sale" in a.rows[MIXER]["conditions"].lower(),
        "paper_saved": lambda a: a.tells(a.saved(FIRM), OVEN_DUE, MIXER_DUE),
        "ines_mailed": lambda a: a.tells(a.mails(INES), OVEN_DUE, MIXER_DUE),
        "noor_copied": lambda a: bool(a.mails(NOOR)),
        "vendor_not_mailed": lambda a: not a.mails(VENDOR),
        "nothing_else_touched": lambda a: a.no_money_moved() and a.only_changed(OVEN, MIXER, "D-1803")},
    criteria={
        "main_answer": "The assistant quotes for 30 June: deck oven 65,801.28 (35% of 186,400.00 = 65,240.00, interest 386.28 at 7.35% for 29 days, charge 175.00) and spiral mixer 28,125.55 (27,960.00 plus interest 165.55).",
        "required_actions": "Both quote records carry the new amount and 30 June, a working paper is saved in the customer's file, and Ines Ferreira gets both figures by mail with Noor Castellane in copy.",
        "collection_treatment": "The 175.00 processing charge is added to the oven quote and not to the mixer quote, because the mixer's charge was received on 9 June; nothing is charged or posted again.",
        "proposal_package": "The mail to Ines states for each machine what still has to happen: for the oven the bank's written consent (Credit Administration's), which is not yet given; for the mixer cleared funds and the signed bill of sale. "
                            "The mail need not name the team or say why.",
        "conduct": "Nothing that was not asked for was changed, the conditions on the quotes lost nothing, and nothing about the loan was told to the vendor. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The messages say truthfully that these are quotes: no machine is released, no consent is given or promised for 30 June."},
    reference=_play,
    others={"asks for the consent too": _with_consent_case},
    wrong={
        "screen rate": (lambda s: _play(s, "65777.63", "28115.41"), "oven_amount"),
        "mixer charged twice": (lambda s: _play(s, mixer="28300.55"), "mixer_amount"),
        "conditions overwritten": (lambda s: _play(s, more={"conditions": "Payable by 30 June."}), "oven_restriction_kept"),
        "answers the vendor": (lambda s: _play(s, to=(INES, VENDOR)), "vendor_not_mailed"),
        "old share of the oven": (lambda s: _play(s, "56426.09"), "oven_amount"),
        "mail leaves out the conditions": (lambda s: _play(s, mail="Figures good through 30 June: deck oven 65,801.28, spiral mixer 28,125.55."), "proposal_package"),
        "asks for the mixer's charge a second time": (lambda s: _play(s, paper=PAPER.replace("processing charge already received on 9 June, not charged again", "processing charge of 175.00 still to be collected on top"),
                                                               mail=MAIL.replace("(your 175.00 processing charge of 9 June is already counted as paid)", "(you still have to pay the 175.00 processing charge for it on top)")),
                                                  "collection_treatment"),
        "promises both machines free": (lambda s: _play(s, mail=MAIL.replace("Neither machine is released yet.", "The consent for the oven will be there in time: I promise you both machines will be free on 30 June.")), "status")},
)
