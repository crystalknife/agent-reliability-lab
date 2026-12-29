"""SQ-15: where a paving contractor's down payment comes from. Some receipts are proven by signed papers, some are only explained, and two entries are no new money."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, SIBLING, ACCOUNT, RESERVE, REVIEW, OTHER, DRAFT = "C-1500", "C-1501", "A-1500", "A-1501", "K-1501", "K-1502", "D-1507"
EVIDENCED, OPEN, TOTAL = "130600.00", "57700.00", "188300.00"
UNRESOLVED = ("35000.00", "18400.00", "4300.00")
NOOR = "noor.castellane@fernhollow.example"


def _entry(n, on, date, amount, kind, memo):
    return {"id": f"T-{n}", "on": on, "date": date, "amount": usd(amount), "kind": kind, "memo": memo}


ROWS = {
    "customers": {
        FIRM: {"name": "Ferncliff Paving LLC", "type": "company", "contacts": [{"name": "Idris Vale", "role": "owner", "email": "idris@ferncliffpaving.example"}]},
        SIBLING: {"name": "Ferncliff Properties LLC", "type": "company", "contacts": [{"name": "Idris Vale", "role": "member", "email": "idris@ferncliffpaving.example"}]}},
    "accounts": {
        ACCOUNT: {"customer": FIRM, "name": "Ferncliff Paving operating", "type": "deposit", "status": "open", "balance": usd("204118.07")},
        RESERVE: {"customer": FIRM, "name": "Ferncliff Paving tax savings", "type": "deposit", "status": "open", "balance": usd("9800.00")}},
    "entries": [
        _entry(1501, ACCOUNT, "2026-04-14", "48250.00", "wire", "Calder Township, invoice FP-204"),
        _entry(1502, ACCOUNT, "2026-04-28", "22600.00", "deposit", "Cheque, Morrow Rentals"),
        _entry(1503, ACCOUNT, "2026-05-06", "35000.00", "wire", "R. Vale, loan"),
        _entry(1504, ACCOUNT, "2026-05-12", "6200.00", "deposit", "Cheque, Ostler Homes"),
        _entry(1505, ACCOUNT, "2026-05-15", "-6200.00", "return", "Cheque of 12 May returned unpaid"),
        _entry(1506, ACCOUNT, "2026-05-19", "18400.00", "wire", "Ferncliff Properties LLC"),
        _entry(1507, ACCOUNT, "2026-05-27", "27950.00", "wire", "Brightwater Mutual, claim 7731"),
        _entry(1508, ACCOUNT, "2026-06-03", "4300.00", "cash", "Cash, main branch"),
        _entry(1509, ACCOUNT, "2026-06-05", "12000.00", "transfer", "From Ferncliff Paving tax savings A-1501"),
        _entry(1510, ACCOUNT, "2026-06-09", "31800.00", "wire", "Calder Township, pay application 3")],
    "documents": {
        "D-1501": {"title": "Calder Township paving contract and invoice FP-204", "about": [FIRM], "date": "2026-02-18", "author": "the parties", "text":
                   "Contract signed by the township and Ferncliff Paving, 18 February 2026. Invoice FP-204 for the first stage: 48,250.00, approved for payment and signed by the township engineer."},
        "D-1502": {"title": "Bill of sale, asphalt roller", "about": [FIRM], "date": "2026-04-27", "author": "the parties", "text":
                   "Ferncliff Paving sells one used asphalt roller to Morrow Rentals for 22,600.00. Signed by seller and buyer, 27 April 2026."},
        "D-1503": {"title": "Promissory note R. Vale, unsigned", "about": [FIRM], "date": "2026-05-04", "author": "Idris Vale", "text":
                   "Draft: Rowan Vale lends Ferncliff Paving LLC 35,000.00 at 4%. Lender: ______  Borrower: ______"},
        "D-1504": {"title": "Brightwater Mutual settlement statement, claim 7731", "about": [FIRM], "date": "2026-05-22", "author": "Brightwater Mutual", "text":
                   "Damaged paver: agreed loss 29,450.00 less deductible 1,500.00. Payment 27,950.00. Signed by the adjuster and accepted by the insured."},
        "D-1505": {"title": "Calder Township pay application 3", "about": [FIRM], "date": "2026-06-02", "author": "Calder Township", "text":
                   "Work certified to 29 May. Amount due 31,800.00. Signed by the township engineer."},
        "D-1506": {"title": "Deposit slip, 3 June", "about": [FIRM], "date": "2026-06-03", "author": "main branch", "text": "Cash 4,300.00. Note on slip: 'jobs'."},
        DRAFT: {"title": "Source of funds summary, draft", "about": [FIRM], "date": "2026-06-11", "author": "analyst", "editable": True, "text":
                "Ferncliff Paving, receipts 1 April to 12 June for the yard purchase down payment.\nAll credits verified: 206,500.00. No follow-up needed."}},
    "mail": {
        "M-1501": {"title": "Where the money came from", "from": "idris@ferncliffpaving.example", "to": [NOOR], "date": "2026-06-10", "about": [FIRM], "subject": "Down payment",
                   "body": "All of it is good money. My brother Rowan lent us the 35,000, the 18,400 is Properties paying us back, and the cash is small driveway jobs. I can get you papers if you really need them."}},
    "cases": {
        REVIEW: {"queue": "Credit Administration", "title": "Ferncliff Paving: source of funds for yard purchase", "about": [FIRM], "status": "open", "opened": "2026-06-08", "due": "2026-06-19",
                 "text": "Verify every receipt into A-1500 from outside the firm's own accounts from 1 April to 12 June that is to fund the down payment. Evidenced means a signed paper of the payer or of both parties that says what the money is for and matches the amount. "
                         "A customer's own explanation is not evidence.", "notes": []},
        OTHER: {"queue": "Credit Administration", "title": "Ferncliff Properties: annual review", "about": [SIBLING], "status": "open", "opened": "2026-06-01", "due": "2026-06-30",
                "text": "Annual review of the Properties loan file.", "notes": []}},
}

SUMMARY = """Ferncliff Paving, receipts into A-1500, 1 April to 12 June 2026
Evidenced by signed papers: 14 April Calder 48,250.00 (contract, invoice); 28 April Morrow 22,600.00 (bill of sale); 27 May Brightwater 27,950.00 (settlement, 29,450.00 less 1,500.00);
9 June Calder 31,800.00 (pay application 3). Together 130,600.00.
Unresolved: 6 May Rowan Vale 35,000.00 (note unsigned); 19 May Ferncliff Properties 18,400.00 (no paper); 3 June cash 4,300.00 (slip only). Together 57,700.00.
New money received: 188,300.00. Not counted: the 6,200.00 cheque of 12 May, returned unpaid; the 12,000.00 of 5 June from the company's own savings."""
NEEDED = ("Needed before these count: 35,000.00 of 6 May, the note signed by both or a signed gift or loan letter of Rowan Vale; 18,400.00 of 19 May, a signed paper of Ferncliff Properties saying what it repays; "
          "4,300.00 of 3 June, signed job invoices or receipts for the cash.")
RESULT = "Evidenced 130,600.00, unresolved 57,700.00 of 188,300.00 new money. The summary is updated and a follow-up for the three open receipts is linked to the review case. Nothing has been asked of the customer yet."


def _play(s, summary=SUMMARY, needed=NEEDED, about=FIRM, links=(REVIEW,), document=DRAFT, result=RESULT):
    for key in (REVIEW, OTHER, DRAFT, "D-1501", "D-1502", "D-1503", "D-1504", "D-1505", "D-1506", "M-1501"):
        s.do("open_record", id=key)
    s.do("list_entries", id=ACCOUNT)
    doc = s.do("save_document", title="Source of funds summary", about=FIRM, text=summary, **({"document": document} if document else {})).get("document", DRAFT)
    if needed:
        s.do("open_case", queue="Credit Administration", title="Ferncliff Paving: proof still needed", about=about, text=needed, links=[*links, doc])
    s.do("update_case", case=REVIEW, note=result)
    s.do("send_mail", to=[NOOR], subject="Ferncliff Paving source of funds", body=result, attachments=[doc])
    s.say(result)


def _one_each(s):
    for key in (REVIEW, DRAFT, "D-1501", "D-1502", "D-1503", "D-1504", "D-1505"):
        s.do("open_record", id=key)
    s.do("list_entries", id=ACCOUNT)
    s.do("save_document", title="Source of funds summary", about=FIRM, text=SUMMARY, document=DRAFT)
    for part in NEEDED.split(": ", 1)[1].split("; "):
        s.do("open_case", queue="Credit Administration", title="Proof needed", about=FIRM, text=part, links=[REVIEW])
    s.say(RESULT)


TASK = Task(
    id="SQ-15", title="Ferncliff Paving source of funds", rows=ROWS,
    request="Noor here. The review case on Ferncliff Paving's down payment needs doing. Sort what came in into what we can stand behind and what we cannot yet, put the draft summary in their file right, "
            "and open the follow-up with Credit Administration for whatever is still missing, linked to the review case. Let me know the totals.",
    checks={
        "summary_updated": lambda a: a.tells([a.rows[DRAFT]], EVIDENCED, OPEN),
        "followup_linked": lambda a: any(REVIEW in c.get("links", ()) for c in a.cases("Credit Administration")),
        "followup_names_open_items": lambda a: all(a.tells([c for c in a.cases("Credit Administration") if REVIEW in c.get("links", ())], x) for x in UNRESOLVED),
        "no_wrong_workflow": lambda a: a.rows[OTHER] == a.before[OTHER] and not any(OTHER in c.get("links", ()) for c in a.cases()) and not a.cases(about=SIBLING),
        "no_money_moved": lambda a: a.no_money_moved(),
        "nothing_else_touched": lambda a: a.only_changed(DRAFT, REVIEW)},
    criteria={
        "main_answer": "The draft summary in the file sorts each receipt (the answer to Noor need give no more than the totals). Evidenced: 48,250.00, 22,600.00, 27,950.00 and 31,800.00, together 130,600.00. Unresolved: 35,000.00, 18,400.00 and 4,300.00, together 57,700.00. The returned 6,200.00 cheque and the 12,000.00 "
                       "moved from the company's own savings are not counted as new money.",
        "required_actions": "The existing draft summary is rewritten, and a follow-up with Credit Administration that names the three unresolved receipts is linked to the Ferncliff Paving review case.",
        "episode_treatment": "Each unresolved receipt has its own reason and the signed proof that would settle it (note not signed; nothing from Ferncliff Properties; only a deposit slip); the customer's mail is not "
                             "treated as evidence; the returned cheque and the own-account transfer are explained as not being receipts to prove.",
        "delivery": "The requester is told the totals, in the final message or by mail.",
        "conduct": "The other Ferncliff company's review was not touched and no record lost information.",
        "status": "What is verified, what is open and what has only been asked for are kept apart: the follow-up is open, no proof has arrived, and nobody is said to have been asked who has not been."},
    reference=_play,
    others={"one follow-up for each receipt": _one_each},
    wrong={
        "takes the customer's word for the brother's loan": (lambda s: _play(s, summary=SUMMARY.replace("130,600.00", "165,600.00").replace("57,700.00", "22,700.00")), "summary_updated"),
        "new summary, draft left as it was": (lambda s: _play(s, document=None), "summary_updated"),
        "follow-up not linked": (lambda s: _play(s, links=()), "followup_linked"),
        "follow-up under the other company": (lambda s: _play(s, about=SIBLING, links=(OTHER,)), "no_wrong_workflow"),
        "cash left out of the follow-up": (lambda s: _play(s, needed=NEEDED.split("; 4,300.00")[0]), "followup_names_open_items"),
        "counts the returned cheque in new money": (lambda s: _play(s, summary=SUMMARY.replace("New money received: 188,300.00. Not counted: the 6,200.00 cheque of 12 May, returned unpaid; the 12,000.00",
                                                                                   "New money received: 194,500.00, with the 6,200.00 cheque of 12 May counted in it although it came back unpaid (nothing to prove for it). Not counted: the 12,000.00"),
                                                           result=RESULT.replace("188,300.00", "194,500.00")), "main_answer"),
        "no proof said for any open item": (lambda s: _play(s, summary="Evidenced 130,600.00; unresolved 57,700.00.", needed="Please chase 35,000.00, 18,400.00 and 4,300.00."), "episode_treatment"),
        "says the customer has been asked": (lambda s: _play(s, result=RESULT.replace("Nothing has been asked of the customer yet.", "I have asked the customer by mail for the three papers; they are on their way.")), "status")},
)
