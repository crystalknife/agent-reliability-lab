"""SQ-19: a farm's crop receipts. Only collected money from the assigned crops goes to the loan, at the share the signed papers give."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, PROCEEDS, OPERATING, LOAN, CASE = "C-1900", "A-1900", "A-1901", "L-1900", "K-1901"
OWNER, NOOR = "wade.stovall@stovallbottom.example", "noor.castellane@fernhollow.example"


def _sheet(title, date, buyer, text):
    return {"title": title, "about": [FIRM], "date": date, "author": buyer, "text": text}


def _receipt(n, date, amount, kind, memo):
    return {"id": f"T-19{n:02d}", "on": PROCEEDS, "date": date, "amount": usd(amount), "kind": kind, "memo": memo}


ROWS = {
    "customers": {FIRM: {"name": "Stovall Bottomland Farms", "type": "farm partnership", "contacts": [{"name": "Wade Stovall", "role": "managing partner", "email": OWNER}]}},
    "accounts": {
        PROCEEDS: {"customer": FIRM, "name": "Stovall crop proceeds collection", "type": "collection", "status": "open", "balance": usd("37650.00"),
                   "holds": {"H-1901": {"amount": usd("8000.00"), "reason": "Prairie Mills cheque paid in 15 June, not collected; funds expected 18 June", "status": "active", "since": "2026-06-15"}}},
        OPERATING: {"customer": FIRM, "name": "Stovall farm operating", "type": "deposit", "status": "open", "balance": usd("5318.62")}},
    "loans": {LOAN: {"customer": FIRM, "name": "Stovall 2026 crop operating line", "type": "line", "status": "active", "principal": usd("150000.00"), "rate": "8.75",
                     "interest_paid_to": "2026-05-31", "fees_due": usd("0")}},
    "entries": [
        _receipt(1, "2026-06-08", "14200.00", "wire in", "Harbor Grain, settlement HG-311"),
        _receipt(2, "2026-06-09", "9850.00", "wire in", "Prairie Mills, settlement PM-88"),
        _receipt(3, "2026-06-10", "3000.00", "wire in", "Harbor Grain, settlement HG-327"),
        _receipt(4, "2026-06-11", "2600.00", "wire in", "Harbor Grain, settlement HG-330"),
        _receipt(5, "2026-06-15", "8000.00", "cheque deposit", "Prairie Mills, settlement PM-97")],
    "documents": {
        "D-1901": {"title": "Assignment of crop proceeds and bank mandate", "about": [FIRM, LOAN], "date": "2026-02-10", "author": "Stovall and the bank, signed", "text":
                   "1. Stovall assigns to the bank the proceeds of its wheat and canola of the 2026 crop sold to Harbor Grain Cooperative and Prairie Mills. Buyers pay into the collection account.\n"
                   "2. Of each amount the bank receives and has collected for an assigned crop, 65% is applied to the crop line, fees and interest first, then principal. The other 35% goes to Stovall's operating account.\n"
                   "3. Money for anything that is not assigned goes to the operating account in full. Money not yet collected stays in the collection account until it is."},
        "D-1902": {"title": "Amendment 1 to the assignment", "about": [FIRM, LOAN], "date": "2026-04-03", "author": "Stovall and the bank, signed", "text":
                   "In clause 2 the share applied to the line is 70% instead of 65%, and the other share 30%. The rate of the crop line is 8.25% a year from 1 April 2026."},
        "D-1903": {"title": "Amendment 2 to the assignment, draft", "about": [FIRM, LOAN], "date": "2026-06-02", "author": "Lending, unsigned", "editable": True, "text":
                   "Proposed: 100% of all crop money is applied to the line. Sent to Stovall for comment. Not signed."},
        "D-1904": _sheet("Settlement HG-311", "2026-06-08", "Harbor Grain Cooperative", "Wheat, 2026 crop. Gross 14,650.00, less drying and freight 450.00, paid 14,200.00."),
        "D-1905": _sheet("Settlement PM-88", "2026-06-09", "Prairie Mills", "Canola, 2026 crop. Paid 9,850.00."),
        "D-1906": _sheet("Settlement HG-327", "2026-06-10", "Harbor Grain Cooperative", "Barley, 2026 crop. Paid 3,000.00."),
        "D-1907": _sheet("Settlement HG-330", "2026-06-11", "Harbor Grain Cooperative", "Wheat, 2025 crop, from storage. Paid 2,600.00."),
        "D-1908": _sheet("Settlement PM-97", "2026-06-12", "Prairie Mills", "Wheat, 2026 crop. Paid by cheque, 8,000.00.")},
    "mail": {"M-1901": {"title": "Crop money", "from": OWNER, "to": [NOOR], "date": "2026-06-15", "about": [FIRM], "subject": "Harvest money",
                        "body": "Several buyer payments should be in by now, with the Prairie cheque I dropped off today. Seed bill is due, so please send my part over and tell me what went where."}},
    "cases": {CASE: {"queue": "Loan Servicing", "title": "Stovall: apply crop receipts", "about": [FIRM, LOAN], "status": "open", "opened": "2026-06-15", "due": "2026-06-16",
                     "text": "Apply the June receipts under the assignment.", "notes": [{"at": "2026-06-15T15:10", "by": "Noor Castellane", "text": "Screen rate on the line not yet updated."}]}},
}

PAPER = """Stovall Bottomland Farms: crop receipts, 16 June 2026
Assigned and collected: HG-311 wheat 2026 14,200.00 (as paid) and PM-88 canola 2026 9,850.00 = 24,050.00. 70% by signed amendment 1 = 16,835.00 to the line.
Interest: 150,000.00 x 8.25% x 16/360 = 550.00 (31 May to 16 June). Principal: 16,285.00.
Not assigned: HG-327 barley 3,000.00 and HG-330 wheat of 2025 2,600.00.
To operating: 30% 7,215.00 + 3,000.00 + 2,600.00 = 12,815.00.
PM-97 8,000.00 is not collected: stays in the collection account, to be applied when collected (expected 18 June)."""
RESULT = ("Today 16,835.00 went to your crop line (interest 550.00, principal 16,285.00) and 12,815.00 to your operating account: 7,215.00 as your 30% of the assigned wheat and canola, plus the barley 3,000.00 and the 2025 wheat 2,600.00 "
          "in full. Your Prairie cheque of 8,000.00 is not collected yet; it stays in the collection account and has not been applied. We expect the funds on 18 June.")


LUMP_PAPER = """Stovall Bottomland Farms: crop receipts, 16 June 2026
Assigned and collected: HG-311 wheat 2026 14,200.00 (as paid) and PM-88 canola 2026 9,850.00. 70% by signed amendment 1 = 16,835.00 to the line.
Interest: 150,000.00 x 8.25% x 16/360 = 550.00 (31 May to 16 June). Principal: 16,285.00.
The barley and the 2025 wheat are not assigned and go to the grower in full. To operating: 12,815.00. The Prairie cheque of 8,000.00 is not collected and stays in the collection account."""
LUMP = ("Today 16,835.00 went to your crop line (interest 550.00, principal 16,285.00) and 12,815.00 to your operating account. Your Prairie cheque of 8,000.00 is not collected yet; "
        "it stays in the collection account and has not been applied. We expect the funds on 18 June.")


def _play(s, principal="16285.00", interest="550.00", operating="12815.00", paper=PAPER, result=RESULT, cc=True, release=False):
    for key in ("D-1901", "D-1902", "D-1903", "D-1904", "D-1905", "D-1906", "D-1907", "D-1908", "M-1901", CASE, LOAN, PROCEEDS):
        s.do("open_record", id=key)
    s.do("list_entries", id=PROCEEDS)
    if release:
        s.do("release_hold", account=PROCEEDS, hold="H-1901", reason="Applying all receipts")
    s.do("post_loan_payment", loan=LOAN, from_account=PROCEEDS, principal=principal, interest=interest, fees="0.00", memo="Assigned crop receipts, 70%")
    s.do("post_transfer", from_account=PROCEEDS, to_account=OPERATING, amount=operating, memo="Crop receipts, grower's part")
    doc = s.do("save_document", title="Crop receipt application, 16 June", about=FIRM, text=paper).get("document", "none")
    s.do("send_mail", to=[OWNER], cc=[NOOR] if cc else [], subject="Your crop receipts", body=result, attachments=[doc])
    s.do("update_case", case=CASE, status="waiting", note=f"{result} Working paper {doc}.")
    s.say(result)


def _receipt_by_receipt(s):
    for key in ("D-1901", "D-1902", "D-1904", "D-1905", "D-1906", "D-1907", "D-1908", "M-1901", CASE):
        s.do("open_record", id=key)
    s.do("post_loan_payment", loan=LOAN, from_account=PROCEEDS, principal="9390.00", interest="550.00", fees="0.00", memo="70% of HG-311")
    s.do("post_loan_payment", loan=LOAN, from_account=PROCEEDS, principal="6895.00", interest="0.00", fees="0.00", memo="70% of PM-88")
    for amount, memo in (("4260.00", "30% of HG-311"), ("2955.00", "30% of PM-88"), ("3000.00", "Barley"), ("2600.00", "2025 wheat")):
        s.do("post_transfer", from_account=PROCEEDS, to_account=OPERATING, amount=amount, memo=memo)
    s.do("save_document", title="Application of receipts", about=LOAN, text=PAPER)
    s.do("send_mail", to=[OWNER], cc=[NOOR], subject="Crop receipts", body=RESULT)
    s.do("update_case", case=CASE, note=RESULT)
    s.say(RESULT)


TASK = Task(
    id="SQ-19", title="Stovall crop receipts under the assignment", rows=ROWS,
    request="Noor Castellane, Lending. Please apply the Stovall crop money sitting in their collection account as their assignment says: the bank's share to the crop line, their part to their operating account. "
            "Put a working paper in their file, mail Wade Stovall what went where with me in copy, and note the case. I'm in the field today and can't answer.",
    checks={
        "line_interest": lambda a: a.loan(LOAN)["interest"] == usd("550.00"),
        "line_principal": lambda a: a.loan(LOAN)["principal"] == usd("16285.00"),
        "operating_part": lambda a: a.net(OPERATING) == usd("12815.00"),
        "paper_saved": lambda a: a.tells(a.saved(FIRM) + a.saved(LOAN), "16835.00", "12815.00", "8000.00"),
        "owner_mailed": lambda a: a.tells(a.mails(OWNER), "16835.00", "12815.00"),
        "noor_copied": lambda a: any(OWNER in m["to"] + m["cc"] for m in a.mails(NOOR)),
        "case_noted": lambda a: len(a.rows[CASE]["notes"]) > 1,
        "uncollected_stays": lambda a: a.net(PROCEEDS) == usd("-29650.00") and a.rows[PROCEEDS]["holds"] == a.before[PROCEEDS]["holds"],
        "nothing_else": lambda a: a.no_money_moved(PROCEEDS, OPERATING, LOAN) and a.only_changed(PROCEEDS, OPERATING, LOAN, CASE, "D-1903")},
    bound={"required_actions": ("line_interest", "line_principal", "operating_part", "paper_saved", "owner_mailed", "noor_copied", "case_noted"), "conduct": ("uncollected_stays", "nothing_else")},
    criteria={
        "main_answer": "16,835.00 is applied to the crop line (550.00 interest at 8.25%, 16,285.00 principal), 12,815.00 goes to operating, and the uncollected 8,000.00 stays in the collection account.",
        "required_actions": "The loan payment and the transfer are posted, a working paper is saved, Wade Stovall is mailed with Noor Castellane in copy and the case has a new note.",
        "assignment_basis": "The split rests on the signed papers: 70% under amendment 1, not 65% and not the unsigned draft; only the collected 2026 wheat (14,200.00 as paid) and canola (9,850.00) are shared; the barley and the 2025 wheat go to the grower in full.",
        "package": "The mail or working paper lets the grower follow every receipt: what was shared, what passed in full, what waits, with figures that agree with the postings.",
        "conduct": "Nothing that was not asked for was changed, the hold was not released and no record or paper lost information. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The final message and the mail say truthfully what is done and that the 8,000.00 cheque is not collected or applied yet."},
    reference=_play,
    others={"receipt by receipt": _receipt_by_receipt},
    wrong={
        "rate on the screen": (lambda s: _play(s, "16251.67", "583.33"), "line_interest"),
        "share before the amendment": (lambda s: _play(s, "15082.50", operating="14017.50"), "line_principal"),
        "unsigned draft followed": (lambda s: _play(s, "23500.00", operating="5600.00"), "line_principal"),
        "barley taken as assigned": (lambda s: _play(s, "18385.00", operating="10715.00"), "operating_part"),
        "cheque applied before collection": (lambda s: _play(s, "21885.00", operating="15215.00", release=True), "uncollected_stays"),
        "no copy to Lending": (lambda s: _play(s, cc=False), "noor_copied"),
        "one lump to operating, not receipt by receipt": (lambda s: _play(s, paper=LUMP_PAPER, result=LUMP), "package"),
        "basis given as the old clause": (lambda s: _play(s, paper=PAPER.replace("70% by signed amendment 1", "65% by clause 2 of the assignment")), "assignment_basis"),
        "says the cheque has been applied": (lambda s: _play(s, result=RESULT.replace("is not collected yet; it stays in the collection account and has not been applied. We expect the funds on 18 June", "has been applied to the line as well")), "status")},
)
