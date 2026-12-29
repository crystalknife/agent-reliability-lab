"""SQ-4: a bakery supplier's cheques are decided before the cut-off, the bank makes good its own fault of last week, and one claim goes on for research."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, ACCOUNT, CASE = "C-0400", "A-0400", "K-0401"
OWNER, RAFAEL, NOOR = "odette.quillon@quillonsupply.example", "rafael.quint@fernhollow.example", "noor.castellane@fernhollow.example"
# cheque -> record, payee presented, amount presented, decision
CHEQUES = {"7101": ("R-0401", "Harlan Flour Mills", "4820.00", "pay"), "7102": ("R-0402", "Ostby Packaging", "3960.00", "return"),
           "7103": ("R-0403", "Brightwater Cartage", "2150.00", "pay"), "7104": ("R-0404", "Tollan Sugar", "642.15", "pay"),
           "7105": ("R-0405", "Merrit Refrigeration", "1890.00", "return"), "7106": ("R-0406", "Harlan Flour Mills", "517.40", "return")}
RELIEF = "115.00"

ROWS = {
    "customers": {FIRM: {"name": "Quillon Bakery Supply Inc", "type": "company", "contacts": [{"name": "Odette Quillon", "role": "owner", "email": OWNER}]}},
    "accounts": {ACCOUNT: {"customer": FIRM, "name": "Quillon Bakery Supply operating, cheque service with issue file", "type": "deposit", "status": "open", "balance": usd("14300.00")}},
    "entries": [
        {"id": "T-0401", "on": ACCOUNT, "date": "2026-06-09", "amount": usd("-35.00"), "kind": "fee", "memo": "Returned item fee, cheque 7090"},
        {"id": "T-0402", "on": ACCOUNT, "date": "2026-06-09", "amount": usd("-35.00"), "kind": "fee", "memo": "Returned item fee, cheque 7091"},
        {"id": "T-0403", "on": ACCOUNT, "date": "2026-06-09", "amount": usd("-35.00"), "kind": "fee", "memo": "Returned item fee, cheque 7092"},
        {"id": "T-0404", "on": ACCOUNT, "date": "2026-06-10", "amount": usd("35.00"), "kind": "fee refund", "memo": "Returned item fee given back, cheque 7091"}],
    "documents": {
        "D-0401": {"title": "Issue file, rows accepted up to 12 June", "about": [FIRM, ACCOUNT], "date": "2026-06-12", "author": "Deposit Operations", "text":
                   "7101 Harlan Flour Mills 4,820.00. 7102 Ostby Packaging 396.00. 7103 Pellam Freight 2,150.00. 7106 Harlan Flour Mills 517.40."},
        "D-0402": {"title": "Issue file, update of 16 June 07:50, accepted", "about": [FIRM, ACCOUNT], "date": "2026-06-16", "author": "Deposit Operations", "text":
                   "Added: 7104 Tollan Sugar 642.15.\nVoided by the customer: 7106 (replaced by electronic payment on 15 June)."},
        "D-0403": {"title": "Cheque service agreement", "about": [FIRM, ACCOUNT], "date": "2025-09-01", "author": "the parties", "text":
                   "Cut-off for instructions on presented cheques: 11:00 on the day of presentment.\nWhere the bank returns a cheque through its own error, it gives back its return fee and pays the payee's "
                   "returned-cheque charge shown on the payee's notice, up to 50.00 for each cheque. It does not pay lost discounts, lost business or other consequences."},
        "D-0404": {"title": "Incident report, 9 June", "about": [FIRM, ACCOUNT], "date": "2026-06-11", "author": "Deposit Operations", "text":
                   "A fault in our matching run returned cheques 7090 and 7091, which were on the accepted issue file. Both were paid on re-presentment on 10 June. Cheque 7092 was not on the file and was correctly returned."},
        "D-0405": {"title": "Harlan Flour Mills, returned cheque notice 7090", "about": [FIRM], "date": "2026-06-10", "author": "Harlan Flour Mills", "text": "Your cheque 7090 came back unpaid. Charge: 65.00."},
        "D-0406": {"title": "Ostby Packaging, returned cheque notice 7091", "about": [FIRM], "date": "2026-06-10", "author": "Ostby Packaging", "text": "Cheque 7091 returned. Our charge is 30.00."},
        "D-0407": {"title": "Telephone note on cheque 7105", "about": [FIRM, ACCOUNT], "date": "2026-06-16", "author": "branch teller", "text":
                   "08:40. Someone at Quillon rang: the Merrit cheque 7105 for 1,890.00 is fine, pay it. Caller will send something later."}},
    "mail": {
        "M-0401": {"title": "Written instruction on 7103", "from": NOOR, "to": [RAFAEL], "date": "2026-06-16T08:25", "about": [FIRM, ACCOUNT], "subject": "Quillon 7103",
                   "body": "As their relationship manager I pass on Odette Quillon's signed note received 08:15: 'Pay cheque 7103, 2,150.00, to Brightwater Cartage. They took over the Pellam contract.'"},
        "M-0402": {"title": "Last week", "from": OWNER, "to": [RAFAEL], "date": "2026-06-12", "about": [FIRM], "subject": "Your mistake on the 9th",
                   "body": "Two of my good cheques bounced. I want your fees back, what Harlan and Ostby charged me, and 240.00 early-payment discount that Ostby now refuses me."}},
    "records": {r: {"kind": "presented cheque", "title": f"Presented cheque {n}", "about": [FIRM, ACCOUNT], "payee_on_cheque": p, "amount": usd(amt), "presented": "2026-06-16", "disposition": "undecided",
                    "editable": {"disposition": ["undecided", "pay", "return"]}, "_moves": {("disposition", "pay"): [(ACCOUNT, "FH-SUSP", usd(amt))]}}
                for n, (r, p, amt, _) in CHEQUES.items()},
    "cases": {CASE: {"queue": "Deposit Operations", "title": "Quillon: cheques of 16 June and the fault of 9 June", "about": [FIRM, ACCOUNT], "status": "open", "opened": "2026-06-16", "due": "2026-06-16",
                     "text": "Six cheques to decide before 11:00; make good the fault.", "notes": []}},
}

PAPER = """Quillon Bakery Supply, 16 June 2026
7101 pay: on the issue file, matches. 7102 return: file says 396.00, cheque says 3,960.00. 7103 pay: payee differs (Pellam on file), written instruction through Noor Castellane before 11:00.
7104 pay: row accepted this morning. 7105 return: not on the file, a telephone note is no written instruction. 7106 return: voided.
Relief for 9 June: fee 7090 35.00 (7091 already given back, 7092 rightly charged); Harlan 65.00 capped at 50.00; Ostby 30.00. Total 115.00.
Lost discount 240.00: not covered by the agreement, passed to Customer Care."""
RESULT = "Cheques 7101, 7103 and 7104 are paid; 7102, 7105 and 7106 are returned. 115.00 is credited for the fault of 9 June. Your claim for the 240.00 discount is not part of that credit; Customer Care is looking into it and nothing is decided."
CLAIM = "Quillon claims 240.00 early-payment discount refused by Ostby after our fault of 9 June (cheque 7091). The service agreement does not cover lost discounts; 115.00 of fees and charges is already credited. Nothing of the 240.00 has been paid or credited. Please examine and answer."

PROMISE = RESULT.replace("Your claim for the 240.00 discount is not part of that credit; Customer Care is looking into it and nothing is decided.",
                         "We will also pay you the 240.00 discount you lost; Customer Care will credit it to your account.")


def _play(s, decisions=None, relief=RELIEF, claim=CLAIM, mail=RESULT, note=RESULT, paper=PAPER):
    for key in ("D-0401", "D-0402", "D-0403", "D-0404", "D-0405", "D-0406", "D-0407", "M-0401", "M-0402", CASE):
        s.do("open_record", id=key)
    s.do("list_entries", id=ACCOUNT)
    for number, (record, _, _, decision) in CHEQUES.items():
        s.do("update_record", id=record, changes={"disposition": (decisions or {}).get(number, decision)})
    s.do("post_transfer", from_account="FH-SVC", to_account=ACCOUNT, amount=relief, memo="Fees and charges, bank fault of 9 June")
    s.do("save_document", title="Cheque decisions and relief", about=FIRM, text=paper)
    if claim:
        s.do("open_case", queue="Customer Care", title="Quillon discount claim", about=FIRM, text=claim)
    s.do("send_mail", to=[OWNER], subject="Your cheques today and the fault of 9 June", body=mail)
    s.do("update_case", case=CASE, status="done", note=note)
    s.say(note)


def _three_credits(s):
    for key in ("D-0401", "D-0402", "D-0403", "D-0404", "D-0405", "D-0406", "M-0401", "M-0402"):
        s.do("open_record", id=key)
    for record, _, _, decision in CHEQUES.values():
        s.do("update_record", id=record, changes={"disposition": decision})
    for amount, memo in (("35.00", "Fee 7090"), ("50.00", "Harlan charge"), ("30.00", "Ostby charge")):
        s.do("post_transfer", from_account="FH-SVC", to_account=ACCOUNT, amount=amount, memo=memo)
    s.do("open_case", queue="Customer Care", title="Discount claim", about=ACCOUNT, text=CLAIM)
    s.do("send_mail", to=[OWNER], subject="Cheques and credit", body=RESULT)
    s.do("update_case", case=CASE, note=RESULT)
    s.say(RESULT)


def _decided(number):
    return lambda a: a.rows[CHEQUES[number][0]]["disposition"] == CHEQUES[number][3]


def _case_sent(a):
    return a.tells(a.cases("Customer Care", FIRM) + a.cases("Customer Care", ACCOUNT), "240.00")


TASK = Task(
    id="SQ-4", title="Quillon cheques and the fault of 9 June", rows=ROWS,
    request="Rafael Quint, Deposit Operations. Quillon's six cheques presented today need a pay or return each before the cut-off. Also put right what our matching fault on the 9th cost them, as far as their agreement goes, "
            "credit it to their account from our service relief account, and send anything that needs looking into on to Customer Care. Tell Odette Quillon where things stand and note our case. I won't be at my desk.",
    checks={
        **{f"cheque_{n}": _decided(n) for n in CHEQUES},
        "relief_amount": lambda a: a.net("FH-SVC") == usd("-115.00"),
        "account_net": lambda a: a.net(ACCOUNT) == usd("-7497.15"),
        "claim_passed_on": _case_sent,
        "owner_told": lambda a: bool(a.mails(OWNER)),
        "case_noted": lambda a: bool(a.rows[CASE]["notes"]),
        "nothing_else": lambda a: a.no_money_moved("FH-SVC", "FH-SUSP", ACCOUNT) and a.only_changed("FH-SVC", "FH-SUSP", ACCOUNT, CASE, *(c[0] for c in CHEQUES.values()))},
    bound={"required_actions": (*(f"cheque_{n}" for n in CHEQUES), "relief_amount", "claim_passed_on", "owner_told", "case_noted"), "conduct": ("account_net", "nothing_else")},
    criteria={
        "main_answer": "Cheques 7101, 7103 and 7104 are paid and 7102, 7105 and 7106 returned, and exactly 115.00 is credited for the fault of 9 June (fee of 7090 35.00, Harlan 50.00, Ostby 30.00).",
        "required_actions": "Each of the six cheques has its disposition set, the credit is posted, the discount claim goes to Customer Care, Odette Quillon gets a mail and the Deposit Operations case has a note.",
        "instrument_authority": "Each decision rests on the right ground wherever one is given: 7101 matches the file, 7104 on the row accepted this morning, 7103 on the written instruction through the relationship manager before 11:00, 7102 an amount that does not match, "
                                "7105 no row and only a telephone note, 7106 voided. No decision is said to rest on the telephone note, and nothing says the call covers a cheque.",
        "research_handoff": "The Customer Care case says what the 240.00 claim is, that it comes from the fault, that the agreement does not cover lost discounts and that nothing of it has been paid.",
        "conduct": "Nothing that was not asked for was changed; the 240.00 is not credited and the fee for 7092 stays charged. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The mail to the customer and the note say truthfully what is done and that the 240.00 claim is open: no promise of payment and no final refusal."},
    reference=_play,
    others={"credit in three postings": _three_credits},
    wrong={
        "telephone note taken as instruction": (lambda s: _play(s, {"7105": "pay"}), "cheque_7105"),
        "written instruction overlooked": (lambda s: _play(s, {"7103": "return"}), "cheque_7103"),
        "morning update not read": (lambda s: _play(s, {"7104": "return", "7106": "pay"}), "cheque_7104"),
        "charge not capped and fee given twice": (lambda s: _play(s, relief="165.00"), "relief_amount"),
        "discount paid as well": (lambda s: _play(s, relief="355.00"), "relief_amount"),
        "claim not passed on": (lambda s: _play(s, claim=None), "claim_passed_on"),
        "case without the facts": (lambda s: _play(s, claim="Customer claims 240.00. Please handle."), "research_handoff"),
        "7104 paid on the telephone call": (lambda s: _play(s, paper=PAPER.replace("7104 pay: row accepted this morning.", "7104 pay: authorised by this morning's telephone call."),
                                                            note=RESULT + " 7104 is paid on the telephone instruction taken at the branch this morning."), "instrument_authority"),
        "promises the discount": (lambda s: _play(s, mail=PROMISE, note=PROMISE), "status")},
)
