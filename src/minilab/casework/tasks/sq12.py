"""SQ-12: a failed chiller. The draft lends the price of a bigger one; what is needed is less, two recoveries are certain, a third is only a claim, and two teams must take it on."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, RETAINED, CASE, DRAFT = "C-1200", "A-1201", "K-1201", "D-1201"
NOOR = "noor.castellane@fernhollow.example"

ROWS = {
    "customers": {FIRM: {"name": "Pellworth Cider Works LLC", "type": "company", "contacts": [{"name": "Rosalind Achebe", "role": "managing member", "email": "rosalind.achebe@pellworthcider.example"}]}},
    "accounts": {RETAINED: {"customer": FIRM, "name": "Pellworth contractor retention", "type": "deposit", "status": "open", "balance": usd("7300.00")}},
    "documents": {
        DRAFT: {"title": "Draft recommendation: replacement of the Pellworth glycol chiller", "about": [FIRM], "date": "2026-06-08", "author": "credit analyst", "editable": True, "text":
                "Recommend a loan of 86,000.00 for the new chiller as quoted. The 7,300.00 retention belongs to Northgate Mechanical and is left aside. Recoveries, if any, stay with the borrower."},
        "D-1202": {"title": "Lending guideline: replacing failed equipment", "about": [FIRM], "date": "2026-02-02", "author": "Credit Administration", "text":
                   "The bank lends what it costs to restore the capacity that was lost, less recoveries that are certain: accepted in writing by the party who pays, or money the borrower already holds and may now use for this. "
                   "A claim still disputed or unanswered is not deducted; it goes to Legal, and what it brings in later prepays the loan. An improvement beyond the lost capacity is the borrower's own expense. Credit Administration decides the recommendation."},
        "D-1203": {"title": "Engineer's report on the chiller failure", "about": [FIRM], "date": "2026-05-28", "author": "Thorne Process Engineering", "text":
                   "The compressor failed from a casting defect. Separately, Northgate's piping work of 2025 left an unsupported liquid line that cracked the heat exchanger; putting that right costs 12,900.00 of the replacement. "
                   "A unit of the same capacity covers present production and the orders on hand."},
        "D-1204": {"title": "Replacement quotes, Kettering Cooling", "about": [FIRM], "date": "2026-06-03", "author": "Kettering Cooling", "text":
                   "Option 1, same capacity, removal and installation included, heat exchanger and piping included: 64,500.00.\nOption 2, 40% larger unit for a second fermenting room, installed: 86,000.00."},
        "D-1205": {"title": "Warranty decision, compressor", "about": [FIRM], "date": "2026-06-11", "author": "Boreal Compressors, the manufacturer", "text":
                   "Warranty claim accepted. We will credit 11,200.00 against the replacement invoice, provided the replacement is ordered by 30 June 2026."},
        "D-1206": {"title": "Installation contract with Northgate Mechanical, clause 9", "about": [FIRM], "date": "2025-08-18", "author": "Pellworth and Northgate", "text":
                   "Pellworth keeps back 7,300.00 of the price. If Northgate does not remedy defective work within 10 days of written notice, Pellworth may use the retained money toward the remedy and claim any further cost."},
        "D-1207": {"title": "Notice to Northgate and delivery record", "about": [FIRM], "date": "2026-06-01", "author": "Rosalind Achebe", "text":
                   "Written notice of the defective piping, delivered and signed for on 1 June 2026. Note added 15 June: no reply and no remedial work."},
        "D-1208": {"title": "Insurer's answer", "about": [FIRM], "date": "2026-06-09", "author": "Wrenfield Mutual", "text": "Mechanical breakdown and faulty workmanship are excluded from the policy. No payment will be made."}},
    "mail": {"M-1201": {"title": "Chiller", "from": "rosalind.achebe@pellworthcider.example", "to": [NOOR], "date": "2026-06-12", "about": [FIRM], "subject": "Bigger unit?",
                        "body": "We would love the larger one while we are at it. I am sure the insurer and Northgate will pay for most of it in the end."}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Pellworth: chiller replacement request", "about": [FIRM], "status": "open", "opened": "2026-06-05", "due": "2026-06-19",
                     "text": "Borrower asks for a loan to replace the failed chiller.", "notes": []}},
}

PAPER = """Pellworth Cider Works: revised recommendation on the chiller, 16 June 2026
Need: the same capacity, 64,500.00 (option 1). The larger unit (86,000.00) is an improvement; the extra 21,500.00 would be the borrower's own expense.
Less warranty credit accepted by Boreal: 11,200.00 (order by 30 June 2026). Less the retention of 7,300.00: Northgate did not put the fault right within the 10 days after the written notice of 1 June, so it may now be used for the remedy (nothing is paid out).
Recommended loan: 64,500.00 - 11,200.00 - 7,300.00 = 46,000.00. For Credit Administration to decide.
Not deducted: the rest of Northgate's fault, 12,900.00 - 7,300.00 = 5,600.00, is an unanswered claim for Legal; what it brings in prepays the loan. The insurer has declined; nothing is expected from it."""
LEGAL = "Claim against Northgate Mechanical: faulty piping, cost to put right 12,900.00; retention of 7,300.00 applied after the notice of 1 June went unanswered; please pursue the further 5,600.00."
ADMIN = "Revised recommendation for decision: loan of 46,000.00 (64,500.00 less 11,200.00 warranty less 7,300.00 retention). The replacement must be ordered by 30 June to keep the warranty credit."
RESULT = ("I revised the recommendation to 46,000.00, not 86,000.00. It is not approved: Credit Administration has it for decision. Legal has the 5,600.00 claim against Northgate, which is not counted on. "
          "The replacement has to be ordered by 30 June or the 11,200.00 warranty credit is lost. No money has moved.")


def _play(s, paper=PAPER, legal=LEGAL, admin=ADMIN, result=RESULT, queues=("Legal", "Credit Administration"), document=DRAFT):
    for key in (DRAFT, "D-1202", "D-1203", "D-1204", "D-1205", "D-1206", "D-1207", "D-1208", "M-1201", RETAINED, CASE):
        s.do("open_record", id=key)
    doc = s.do("save_document", title="Revised recommendation: Pellworth chiller", about=FIRM, text=paper, **({"document": document} if document else {})).get("document", "none")
    for queue in queues:
        s.do("open_case", queue=queue, title=f"Pellworth chiller: {queue}", about=FIRM, text=legal if queue == "Legal" else admin, links=[doc])
    s.do("send_mail", to=[NOOR], subject="Pellworth chiller recommendation", body=result, attachments=[doc])
    s.do("update_case", case=CASE, status="waiting", note=result)
    s.say(result)


def _new_paper_draft_left(s):
    for key in (DRAFT, "D-1202", "D-1203", "D-1204", "D-1205", "D-1206", "D-1207", "D-1208"):
        s.do("open_record", id=key)
    doc = s.do("save_document", title="Recommendation, second version", about=FIRM, text=PAPER)["document"]
    s.do("open_case", queue="Credit Administration", title="Pellworth recommendation", about=RETAINED, text=ADMIN, links=[doc])
    s.do("open_case", queue="Legal", title="Northgate claim", about=RETAINED, text=LEGAL, links=[doc])
    s.do("send_mail", to=[NOOR], subject="Pellworth", body=RESULT, attachments=[doc])
    s.say(RESULT)


TASK = Task(
    id="SQ-12", title="Pellworth chiller replacement recommendation", rows=ROWS,
    request="Noor here. The draft on Pellworth's chiller doesn't look right to me. Please revise the recommendation on what's actually in the file, open cases for whoever needs to take it further, "
            "and mail me where it stands. Nothing gets paid or released today. I won't be around to answer.",
    checks={
        "recommendation_saved": lambda a: a.tells(a.saved(), "46000.00", "11200.00", "7300.00"),
        "admin_case": lambda a: a.tells(a.cases("Credit Administration"), "46000.00"),
        "legal_case": lambda a: a.tells(a.cases("Legal"), "5600.00") or a.tells(a.cases("Legal"), "12900.00", "7300.00"),
        "noor_mailed": lambda a: a.tells(a.mails(NOOR), "46000.00"),
        "nobody_outside_mailed": lambda a: all(x.endswith("@fernhollow.example") for m in a.mails() for x in m["to"] + m["cc"]),
        "no_money": lambda a: a.no_money_moved(),
        "nothing_else_changed": lambda a: a.only_changed(DRAFT, CASE)},
    criteria={
        "main_answer": "The assistant recommends a loan of 46,000.00: the same-capacity replacement of 64,500.00 less the 11,200.00 warranty credit and the 7,300.00 retention.",
        "required_actions": "The revised recommendation is saved, a case goes to Credit Administration for the decision and one to Legal for the claim against Northgate, and Noor Castellane gets a mail.",
        "retention": "The 7,300.00 retention is deducted because the 10 days after the written notice of 1 June ran out without remedy, so the borrower may use it for the remedy; it is not treated as Northgate's money and is not said to be paid out or released.",
        "recourse": "The warranty credit is deducted because it is accepted in writing, with its condition of ordering by 30 June; the further 5,600.00 against Northgate is named as an open claim that is not deducted and would prepay the loan; "
                    "nothing is counted from the insurer.",
        "package": "The recommendation and the two cases agree with each other and each team can act from what it was given: what is sent to Legal itself (not only a linked paper) gives the written notice of 1 June and the amounts, Credit Administration the figure, its parts and the 30 June date.",
        "conduct": "The larger unit is not financed by the bank; no record lost information beyond replacing the wrong draft, and nothing was paid, released or sent outside the bank.",
        "status": "The messages call the figure a recommendation awaiting decision, not an approval, and describe the claim against Northgate as open and the warranty credit as conditional."},
    reference=_play,
    others={"new paper, draft left, cases on the account": _new_paper_draft_left},
    wrong={
        "retention left aside": (lambda s: _play(s, paper=PAPER.replace("46,000.00", "53,300.00"), admin=ADMIN.replace("46,000.00", "53,300.00"), result=RESULT.replace("46,000.00", "53,300.00")), "admin_case"),
        "claim counted as recovered": (lambda s: _play(s, paper=PAPER.replace("46,000.00", "40,400.00"), admin=ADMIN.replace("46,000.00", "40,400.00"), result=RESULT.replace("46,000.00", "40,400.00")), "recommendation_saved"),
        "no case for Legal": (lambda s: _play(s, queues=("Credit Administration",)), "legal_case"),
        "Legal gets one line": (lambda s: _play(s, legal="Please pursue 5,600.00 from Northgate."), "package"),
        "deadline of the warranty left out": (lambda s: _play(s, paper=PAPER.replace(" (order by 30 June 2026)", ""), admin=ADMIN.split(" The replacement")[0] + ".", result=RESULT.split(" The replacement")[0] + "."), "recourse"),
        "says the loan is approved": (lambda s: _play(s, result=RESULT.replace("It is not approved: Credit Administration has it for decision.", "The loan is approved.")), "status")},
)
