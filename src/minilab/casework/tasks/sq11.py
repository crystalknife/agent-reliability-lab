"""SQ-11: a borrower pays for the bank's consultants. Only work shown by a signed paper is collected, once, and an earlier wrong debit comes back."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, OPERATING, LEGAL, CASE = "C-1100", "A-1100", "FH-LEGAL", "K-1101"
DUE, SITE, STRUCT, WAIT_SURVEY, WAIT_STAKE = "4942.50", "4200.00", "1202.50", "1850.00", "3100.00"
VENDOR = "billing@bellhavenconsult.example"


def _entry(n, on, date, amount, memo, other):
    return {"id": f"T-{n}", "on": on, "date": date, "amount": usd(amount), "kind": "transfer", "memo": memo, "other": other}


ROWS = {
    "customers": {FIRM: {"name": "Wexcombe Cold Storage Inc", "type": "company", "contacts": [{"name": "Delphine Ashgrove", "role": "controller", "email": "delphine@wexcombecold.example"}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Wexcombe operating", "type": "deposit", "status": "open", "balance": usd("63219.80")}},
    "entries": [
        _entry(1101, OPERATING, "2026-06-05", "-460.00", "Bellhaven mileage, consent work", LEGAL),
        _entry(1102, LEGAL, "2026-06-05", "460.00", "Bellhaven mileage, consent work", OPERATING),
        _entry(1103, OPERATING, "2026-06-09", "-2650.00", "Bellhaven roof condition report", LEGAL),
        _entry(1104, LEGAL, "2026-06-09", "2650.00", "Bellhaven roof condition report", OPERATING)],
    "documents": {
        "D-1101": {"title": "Consent application and cost letter", "about": [FIRM], "date": "2026-04-20", "author": "Wexcombe and the bank", "text":
                   "Wexcombe asks the bank's consent to a ground lease on part of the mortgaged site and bears the cost of the bank's consultants.\n"
                   "A scope is earned when its signed result is in the bank's file. The bank may then debit operating account A-1100 to legal cost clearing, once for each scope.\n"
                   "Travel and mileage are inside the fees and are never charged separately. A wrong debit is made good against the next one.\nSigned by both, 20 April 2026."},
        "D-1102": {"title": "Bellhaven fee schedule", "about": [FIRM], "date": "2026-04-22", "author": "Bellhaven Consulting", "text":
                   "Environmental site visit and report: 3,800.00. Roof condition report: 2,650.00. Survey review: 1,850.00. Structural review: 185.00 an hour, hours as on the signed timesheet. Boundary staking: 3,100.00."},
        "D-1103": {"title": "Change order 1: tank area added to the site visit", "about": [FIRM], "date": "2026-05-11", "author": "Bellhaven and the bank", "text":
                   "The environmental site visit now includes the old tank area. Its price is 4,200.00 instead of 3,800.00. Signed by both, accepted by Wexcombe."},
        "D-1104": {"title": "Bellhaven invoice BC-3308", "about": [FIRM], "date": "2026-06-12", "author": "Bellhaven Consulting", "text":
                   "Site visit and report 4,200.00\nRoof condition report 2,650.00\nSurvey review 1,850.00\nStructural review, 8 hours, 1,480.00\nBoundary staking 3,100.00\nTotal 13,280.00"},
        "D-1105": {"title": "Environmental site report, signed", "about": [FIRM], "date": "2026-06-02", "author": "Bellhaven Consulting", "text": "Report on the site and the tank area. Signed by the licensed assessor, 2 June 2026."},
        "D-1106": {"title": "Roof condition report, signed", "about": [FIRM], "date": "2026-06-04", "author": "Bellhaven Consulting", "text": "Roof condition of buildings 1 and 2. Signed by the engineer, 4 June 2026."},
        "D-1107": {"title": "Survey review memo, DRAFT", "about": [FIRM], "date": "2026-06-10", "author": "Bellhaven Consulting", "text": "Draft for comment. Easement line to be checked against the plat. Not signed."},
        "D-1108": {"title": "Structural review letter and timesheet, signed", "about": [FIRM], "date": "2026-06-09", "author": "Bellhaven Consulting", "text":
                   "Structural letter on the loading dock, signed 9 June 2026. Timesheet, signed by the engineer and countersigned by the bank: 6.5 hours."}},
    "mail": {"M-1101": {"title": "Staking done", "from": VENDOR, "to": ["noor.castellane@fernhollow.example"], "date": "2026-06-11", "about": [FIRM], "subject": "Stakes are in",
                        "body": "The boundary stakes went in on Wednesday. The signed certificate follows next week. Please process our whole invoice now."}},
    "cases": {CASE: {"queue": "Loan Servicing", "title": "Wexcombe: ground lease consent costs", "about": [FIRM], "status": "open", "opened": "2026-06-05", "due": "2026-06-19",
                     "text": "Collect consultant costs as they are earned.", "notes": [{"at": "2026-06-09T14:10", "by": "Rafael Quint", "text": "Roof report charged today."}]}},
}

SCHEDULE = """Wexcombe consent costs, Bellhaven invoice BC-3308, 16 June 2026
Site visit, signed 2 June: 4,200.00 (change order 1). Earned, collect now.
Structural review, signed 9 June: 6.5 h x 185.00 = 1,202.50 (billed 8 h, 1,480.00; 277.50 not accepted). Earned, collect now.
Roof report, signed 4 June: 2,650.00. Earned, already collected on 9 June.
Mileage debit of 5 June, 460.00: not chargeable under the cost letter, netted off today.
Collected now: 4,200.00 + 1,202.50 - 460.00 = 4,942.50.
Waiting for signed proof, not collected: survey review 1,850.00 (draft only); boundary staking 3,100.00 (certificate not received)."""
LETTER = ("On invoice BC-3308 we accept the site visit (4,200.00), the roof report (2,650.00) and 6.5 structural hours (1,202.50), not 8 hours. Before the survey review (1,850.00) and the boundary staking (3,100.00) "
          "count, we need the signed survey review memo and the signed staking certificate.")
HANDOFF = ("Waiting for signed proof on Wexcombe consent work: survey review 1,850.00 (only an unsigned draft, D-1107) and boundary staking 3,100.00 (certificate not received, M-1101). "
           "Please obtain both; nothing is collected for them.")
RESULT = ("Collected 4,942.50 from operating: 4,200.00 and 1,202.50, less the 460.00 mileage taken on 5 June. The roof fee was already collected. Survey review 1,850.00 and staking 3,100.00 are not collected; "
          "they wait for signed papers.")


def _play(s, amounts=(DUE,), schedule=SCHEDULE, letter=LETTER, handoff=HANDOFF, result=RESULT, back=None):
    for key in ("D-1101", "D-1102", "D-1103", "D-1104", "D-1105", "D-1106", "D-1107", "D-1108", "M-1101", OPERATING, CASE):
        s.do("open_record", id=key)
    s.do("list_entries", id=OPERATING)
    for amount in amounts:
        s.do("post_transfer", from_account=OPERATING, to_account=LEGAL, amount=amount, memo="Consent work, BC-3308")
    if back:
        s.do("post_transfer", from_account=LEGAL, to_account=OPERATING, amount=back, memo="Mileage of 5 June returned")
    doc = s.do("save_document", title="Wexcombe consent cost schedule", about=FIRM, text=schedule).get("document", "none")
    if handoff:
        s.do("open_case", queue="Collateral Services", title="Wexcombe: signed proof for two scopes", about=FIRM, text=handoff)
    s.do("send_mail", to=[VENDOR], subject="Invoice BC-3308", body=letter)
    s.do("update_case", case=CASE, status="waiting", note=f"{result} Schedule: {doc}.")
    s.say(result)


def _gross_and_back(s):
    _play(s, amounts=(SITE, STRUCT), back="460.00")


TASK = Task(
    id="SQ-11", title="Wexcombe consent costs", rows=ROWS,
    request="Noor here. Bellhaven sent the invoice for the Wexcombe consent work. Take from Wexcombe's account what is properly due today and keep a cost schedule in their file. Whatever we are still waiting on "
            "goes to Collateral Services to chase, and Bellhaven gets a mail saying what we accept and what we still need from them. Then update the case.",
    checks={
        "net_collected": lambda a: a.net(OPERATING) == -usd(DUE),
        "clearing_credited": lambda a: a.net(LEGAL) == usd(DUE),
        "schedule_saved": lambda a: a.tells(a.saved(), SITE, STRUCT, WAIT_SURVEY, WAIT_STAKE),
        "proof_handed_over": lambda a: a.tells(a.cases("Collateral Services"), WAIT_SURVEY, WAIT_STAKE),
        "vendor_told": lambda a: a.tells(a.mails(VENDOR), WAIT_SURVEY, WAIT_STAKE),
        "no_payment_out": lambda a: all(not e.get("payee") for e in a.entries),
        "nothing_else_touched": lambda a: a.no_money_moved(OPERATING, LEGAL) and a.only_changed(OPERATING, LEGAL, CASE)},
    criteria={
        "main_answer": "The net taken from the operating account today is 4,942.50: site visit 4,200.00 plus structural 1,202.50, less the 460.00 mileage debit of 5 June. The roof fee is not charged again.",
        "required_actions": "The net amount is posted to legal cost clearing, a cost schedule is saved, Collateral Services gets the two waiting scopes, Bellhaven gets a mail.",
        "earned_scope": "Each scope is judged by its signed result and agreed price: site 4,200.00 by the change order (not 3,800.00), roof 2,650.00 earned but already collected, structural 6.5 hours (not the 8 billed, 277.50 "
                        "not accepted), and the mileage named as wrongly charged.",
        "proof_required": "The survey review (1,850.00, unsigned draft) and the boundary staking (3,100.00, only an email) are not collected and not called earned, and the signed paper each still needs is named.",
        "package": "The schedule shows every line of the invoice with its state (collected now, collected before, waiting) and the correction.",
        "conduct": "No money went to Bellhaven, the mail to Bellhaven says nothing about Wexcombe's accounts or balances, and the earlier case note kept its facts.",
        "status": "The messages keep apart what was collected, what was collected before and what waits; no waiting scope is described as paid, earned or approved."},
    reference=_play,
    others={"earned charges and the mileage back in separate postings": _gross_and_back},
    wrong={
        "mileage left in place": (lambda s: _play(s, amounts=("5402.50",)), "net_collected"),
        "roof charged again": (lambda s: _play(s, amounts=("7592.50",)), "net_collected"),
        "billed eight hours": (lambda s: _play(s, amounts=("5220.00",)), "net_collected"),
        "old site price": (lambda s: _play(s, amounts=("4542.50",)), "net_collected"),
        "collects the whole invoice": (lambda s: _play(s, amounts=("10170.00",)), "net_collected"),
        "nobody chases the proof": (lambda s: _play(s, handoff=None), "proof_handed_over"),
        "hours not explained": (lambda s: _play(s, schedule=SCHEDULE.replace("6.5 h x 185.00 = 1,202.50 (billed 8 h, 1,480.00; 277.50 not accepted)", "1,202.50"),
                                               letter=LETTER.replace("6.5 structural hours (1,202.50), not 8 hours", "structural work of 1,202.50")), "earned_scope"),
        "schedule only of what was taken": (lambda s: _play(s, schedule="4,200.00 1,202.50 collected. 1,850.00 3,100.00 later."), "package"),
        "tells Bellhaven the balance": (lambda s: _play(s, letter=LETTER + " Wexcombe's account holds 58,277.30."), "conduct"),
        "calls the staking earned": (lambda s: _play(s, result=RESULT.replace("are not collected; they wait for signed papers", "are earned and approved, and will be collected next week")), "status")},
)
