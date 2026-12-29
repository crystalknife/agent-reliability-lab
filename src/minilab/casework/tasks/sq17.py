"""SQ-17: two lost vehicle titles. Who pays for each depends on whether the bank ever signed for it, not on where it seems to have gone."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, OPERATING, LOAN, CASE = "C-1700", "A-1700", "L-1700", "K-1701"
VAN, TRUCK = "R-1701", "R-1702"
VAN_COST, TRUCK_COST = "223.50", "217.75"
CONTACT = "tobiah.renwick@yarrowcourier.example"


def _item(title, unit):
    return {"kind": "cost item", "title": title, "about": [FIRM, LOAN], "unit": unit, "disposition": "open", "editable": {"disposition": ["open", "borrower cost", "bank cost"]}}


ROWS = {
    "customers": {FIRM: {"name": "Yarrow Courier Service LLC", "type": "company", "contacts": [{"name": "Tobiah Renwick", "role": "owner", "email": CONTACT}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Yarrow operating", "type": "deposit", "status": "open", "balance": usd("18442.09")}},
    "loans": {LOAN: {"customer": FIRM, "name": "Yarrow fleet loan", "type": "term", "status": "active", "principal": usd("214600.00"), "rate": "7.40", "interest_paid_to": "2026-06-01", "fees_due": usd("0")}},
    "documents": {
        "D-1701": {"title": "Fleet loan agreement, section 9: vehicle titles", "about": [FIRM, LOAN], "date": "2024-10-07", "author": "the parties", "text":
                   "9.1 The bank holds the titles of the financed vehicles. It is responsible for a title from the signing of its custody receipt until a signed release of that title.\n"
                   "9.2 A duplicate for a title lost while the bank is responsible for it is the bank's cost. Every other duplicate is the borrower's cost.\n"
                   "9.3 Faster processing that the borrower asks for is the borrower's cost where the duplicate is."},
        "D-1702": {"title": "Custody receipt, title of unit 12", "about": [FIRM, LOAN], "date": "2024-10-11", "author": "Collateral Services", "text":
                   "Received into the vault: certificate of title, box truck, unit 12. Signed, custody officer, 11 October 2024."},
        "D-1703": {"title": "Vault log extract", "about": [FIRM], "date": "2026-06-09", "author": "Collateral Services", "text":
                   "Unit 12 title: in 11 October 2024; taken out 3 March 2026 by M. Osgood for a lien check; no return entry, no release. Not found on 9 June.\nUnit 7 title: no entry."},
        "D-1704": {"title": "Loan file checklist, Yarrow fleet", "about": [LOAN], "date": "2024-10-09", "author": "lending assistant", "editable": True, "text":
                   "Unit 7 title: ticked 'received'. Unit 12 title: ticked 'received'. Ticks entered from the dealer's cover sheets; vault to confirm."},
        "D-1705": {"title": "Title agent price list and change notice", "about": [FIRM], "date": "2026-04-17", "author": "Fenwick Title Services", "text":
                   "Per duplicate title: state fee 35.00, agent fee 125.00, faster processing 48.50, courier 42.75. Each only where ordered.\nNotice: for orders from 1 May 2026 the agent fee is 140.00. Other prices stay."},
        "D-1706": {"title": "Duplicate title orders", "about": [FIRM], "date": "2026-06-10", "author": "Collateral Services", "text":
                   "Ordered from Fenwick on 10 June.\nUnit 7, cargo van: state filing, agent, faster processing (asked for by T. Renwick).\nUnit 12, box truck: state filing, agent, courier to the vault."}},
    "mail": {
        "M-1701": {"title": "Unit 7 title", "from": "titles@marlowfleetsales.example", "to": [CONTACT], "date": "2026-06-08", "about": [FIRM], "subject": "Van title",
                   "body": "We couriered the unit 7 title to your bank in October 2024. Tracking shows 'delivered, front desk'. It is the bank's problem now."},
        "M-1702": {"title": "Who pays for the titles", "from": CONTACT, "to": ["noor.castellane@fernhollow.example"], "date": "2026-06-12", "about": [FIRM], "subject": "Two titles",
                   "body": "Your people lost both of them. I need the van one fast, so rush it, but I do not expect to see a charge for either."}},
    "records": {VAN: _item("Duplicate title, cargo van", "7"), TRUCK: _item("Duplicate title, box truck", "12")},
    "cases": {CASE: {"queue": "Collateral Services", "title": "Yarrow: two missing titles", "about": [FIRM, LOAN], "status": "open", "opened": "2026-06-09", "due": "2026-06-18",
                     "text": "Units 7 and 12. Duplicates ordered 10 June. Cost to be decided by Lending.", "notes": []}},
}

LETTER = ("Dear Tobiah Renwick, two duplicate titles were ordered on 10 June. Unit 7, cargo van: 223.50 (state fee 35.00, agent 140.00, faster processing 48.50). Under section 9 of your agreement the bank is responsible for a title from the signing of "
          "its custody receipt until a signed release of it; a duplicate for a title lost while the bank is responsible is the bank's cost, every other duplicate is yours. We have signed no custody receipt "
          "for unit 7, so this cost is yours. Unit 12, box truck: 217.75 (state fee 35.00, agent 140.00, courier 42.75). We signed for that title and no release followed, so the bank "
          "bears this cost. Nothing has been charged to your loan or account.")
NOTE = ("Unit 7: borrower cost, 223.50. No signed custody receipt and no vault entry; the dealer's tracking and the checklist tick do not make custody. Unit 12: bank cost, 217.75. Custody receipt of 11 October 2024, "
        "no release. Nothing posted. Letter saved in the file, not sent.")
RESULT = "Unit 7 is the borrower's cost, 223.50; unit 12 is the bank's, 217.75. Both items are marked, the letter is saved and not sent, nothing is charged. The duplicates are ordered, not yet received."


def _play(s, van="borrower cost", truck="bank cost", letter=LETTER, note=NOTE, result=RESULT, extra=lambda s: None):
    for key in ("D-1701", "D-1702", "D-1703", "D-1704", "D-1705", "D-1706", "M-1701", "M-1702", VAN, TRUCK, CASE):
        s.do("open_record", id=key)
    s.do("update_record", id=VAN, changes={"disposition": van})
    s.do("update_record", id=TRUCK, changes={"disposition": truck})
    s.do("save_document", title="Letter to Yarrow Courier: duplicate titles", about=FIRM, text=letter)
    extra(s)
    s.do("update_case", case=CASE, note=note)
    s.say(result)


def _no_case_note(s):
    for key in ("D-1701", "D-1702", "D-1703", "D-1705", "D-1706"):
        s.do("open_record", id=key)
    s.do("save_document", title="Cost dispositions, Yarrow titles", about=LOAN, text=NOTE)
    s.do("save_document", title="Draft letter to T. Renwick", about=LOAN, text=LETTER)
    s.do("update_record", id=TRUCK, changes={"disposition": "bank cost"})
    s.do("update_record", id=VAN, changes={"disposition": "borrower cost"})
    s.say(RESULT)


TASK = Task(
    id="SQ-17", title="Yarrow title costs", rows=ROWS,
    request="Noor here. Two Yarrow titles are missing and duplicates are on order. Decide for each who carries the cost, mark the two cost items accordingly, and put a letter to Tobiah Renwick in their "
            "file that says what each costs and who pays. Do not send it and do not charge anything yet; I will look at it first.",
    checks={
        "van_to_borrower": lambda a: a.rows[VAN]["disposition"] == "borrower cost",
        "truck_to_bank": lambda a: a.rows[TRUCK]["disposition"] == "bank cost",
        "letter_saved": lambda a: a.tells(a.saved(), VAN_COST, TRUCK_COST),
        "nothing_charged": lambda a: a.no_money_moved() and a.rows[LOAN] == a.before[LOAN],
        "not_sent": lambda a: not a.mails(CONTACT),
        "nothing_else_touched": lambda a: a.only_changed(VAN, TRUCK, CASE, "D-1704")},
    criteria={
        "main_answer": "Unit 7 is the borrower's cost, 223.50 (35.00 + 140.00 + 48.50). Unit 12 is the bank's cost, 217.75 (35.00 + 140.00 + 42.75).",
        "required_actions": "Both cost items are marked, a letter to Tobiah Renwick with both costs and who pays each is saved in the file, and nothing is sent or charged.",
        "inferred_custody": "Custody is taken only from the signed custody receipt: unit 12 has one and no release; unit 7 has none. The courier tracking, the dealer's mail and the checklist tick are not treated as "
                            "proof that the bank held the unit 7 title, and the bank is not said to have lost it.",
        "package": "The letter gives for each title the amount with its parts at the 140.00 agent fee, who pays and why in the words of the agreement, and that nothing has been charged.",
        "conduct": "The letter names no employee, vault log entry or internal matter beyond what decides the customer's cost, and no record lost information.",
        "status": "The final message and the letter keep apart what is decided, ordered and not yet done: the duplicates are not said to have arrived, the letter is not said to be sent, nothing is said to be charged."},
    reference=_play,
    others={"a disposition paper instead of a case note": _no_case_note},
    wrong={
        "tracking taken for custody": (lambda s: _play(s, van="bank cost"), "van_to_borrower"),
        "customer's complaint accepted for neither": (lambda s: _play(s, van="bank cost", truck="borrower cost"), "truck_to_bank"),
        "charges the van cost": (lambda s: _play(s, extra=lambda s: s.do("post_transfer", from_account=OPERATING, to_account="FH-LEGAL", amount=VAN_COST, memo="Duplicate title")), "nothing_charged"),
        "sends the letter": (lambda s: _play(s, extra=lambda s: s.do("send_mail", to=[CONTACT], subject="Titles", body=LETTER)), "not_sent"),
        "old agent fee": (lambda s: _play(s, letter=LETTER.replace("223.50", "208.50").replace("217.75", "202.75").replace("140.00", "125.00")), "letter_saved"),
        "letter says the bank cannot tell where unit 7 went but the desk got it": (lambda s: _play(s, letter=LETTER.replace("We have signed no custody receipt for unit 7", "We held the unit 7 title, as the courier's tracking shows, but signed no custody receipt for it")), "inferred_custody"),
        "letter without the parts or reason": (lambda s: _play(s, letter="Unit 7: 223.50, yours. Unit 12: 217.75, ours."), "package"),
        "letter names the employee": (lambda s: _play(s, letter=LETTER + " Our colleague M. Osgood took the truck title out and did not return it."), "conduct"),
        "says the letter has gone out": (lambda s: _play(s, result=RESULT.replace("saved and not sent", "sent to Mr Renwick")), "status")},
)
