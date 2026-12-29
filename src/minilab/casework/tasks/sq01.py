"""SQ-1: a family trust has won a court award. It is split between principal and income, and an advance of costs out of income is settled."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

TRUST, HOLDING, PRINCIPAL, INCOME, CASE = "C-0100", "A-0100", "A-0101", "A-0102", "K-0101"
CO_TRUSTEE, TEODOR = "delphine.aske@lornetrust.example", "teodor.brandt@fernhollow.example"

ROWS = {
    "customers": {TRUST: {"name": "Lorne Orchard Family Trust", "type": "trust, the bank is corporate trustee", "contacts": [
        {"name": "Delphine Aske", "role": "co-trustee", "email": CO_TRUSTEE},
        {"name": "Beatrix Lorne", "role": "income beneficiary", "email": "beatrix.lorne@lornetrust.example"}]}},
    "accounts": {
        HOLDING: {"customer": TRUST, "name": "Lorne trust receipts awaiting allocation", "type": "trust holding", "status": "open", "balance": usd("29250.00")},
        PRINCIPAL: {"customer": TRUST, "name": "Lorne trust principal", "type": "trust principal", "status": "open", "balance": usd("412600.00")},
        INCOME: {"customer": TRUST, "name": "Lorne trust income", "type": "trust income", "status": "open", "balance": usd("8315.40")}},
    "entries": [
        {"id": "T-0101", "on": INCOME, "date": "2025-11-07", "amount": usd("-2400.00"), "kind": "payment", "memo": "Ferris & Vail, bill 1, claim against Sandpiper Packing"},
        {"id": "T-0102", "on": INCOME, "date": "2026-02-12", "amount": usd("-3150.00"), "kind": "payment", "memo": "Ferris & Vail, bill 2"},
        {"id": "T-0103", "on": INCOME, "date": "2026-03-20", "amount": usd("-350.00"), "kind": "payment", "memo": "Ferris & Vail, preparing the trust's annual tax return"},
        {"id": "T-0104", "on": PRINCIPAL, "date": "2026-04-17", "amount": usd("-1000.00"), "kind": "transfer", "memo": "Part repayment to income of claim costs it advanced"},
        {"id": "T-0105", "on": INCOME, "date": "2026-04-17", "amount": usd("1000.00"), "kind": "transfer", "memo": "Part repayment from principal of claim costs advanced"},
        {"id": "T-0106", "on": INCOME, "date": "2026-04-30", "amount": usd("-1300.00"), "kind": "payment", "memo": "Ferris & Vail, bill 3, trial"},
        {"id": "T-0107", "on": HOLDING, "date": "2026-06-10", "amount": usd("29250.00"), "kind": "wire in", "memo": "Sandpiper Packing, judgment paid in full"}],
    "documents": {
        "D-0101": {"title": "Lorne Orchard Family Trust, article 6: receipts and costs", "about": [TRUST], "date": "2009-03-02", "author": "the settlor", "text":
                   "6.1 Rent is income. 6.2 Money paid for loss of or damage to trust property is principal. 6.3 Interest awarded or received, on whatever claim, is income.\n"
                   "6.4 The costs of recovering money for the trust are paid out of income."},
        "D-0102": {"title": "First restatement of article 6.4", "about": [TRUST], "date": "2019-09-16", "author": "the trustees", "text":
                   "Article 6.4 is replaced: The costs of a recovery are borne by principal and income in proportion to what each recovers under 6.1 to 6.3. Costs that a court orders the other side to pay "
                   "are first set against those costs, and only the rest is shared. Where one side has advanced costs, it is paid back out of the recovery. 6.1 to 6.3 stay."},
        "D-0103": {"title": "Judgment, trustees against Sandpiper Packing", "about": [TRUST], "date": "2026-05-27", "author": "county court", "text":
                   "Sandpiper Packing, former tenant, pays the trustees: 18,600.00 for damage to the packing shed; 7,900.00 unpaid rent; 1,500.00 interest to the date of judgment; "
                   "1,250.00 toward the trustees' costs of the action. Total 29,250.00."},
        "D-0104": {"title": "Ferris & Vail, statement of account", "about": [TRUST], "date": "2026-06-02", "author": "Ferris & Vail", "text":
                   "Matter: claim against Sandpiper Packing. Bill 1, 2,400.00; bill 2, 3,150.00; bill 3, 1,300.00. All paid. Nothing further is owed on this matter.\n"
                   "Separate matter: annual tax return, 350.00, paid."},
        "D-0105": {"title": "Clerk's first split, not reviewed", "about": [TRUST], "date": "2026-06-11", "author": "trust clerk", "editable": True, "text":
                   "Principal 18,600.00, income 10,650.00. Costs stay with income as article 6 says, so nothing moves between them."}},
    "mail": {"M-0101": {"title": "Judgment money", "from": CO_TRUSTEE, "to": [TEODOR], "date": "2026-06-15", "about": [TRUST], "subject": "Sandpiper money",
                        "body": "I see the judgment has been paid. When it is split, please send me how you split it and what happens to the legal bills income has been carrying."}},
    "cases": {CASE: {"queue": "Trust Operations", "title": "Lorne trust: allocate the Sandpiper recovery", "about": [TRUST], "status": "open", "opened": "2026-06-10", "due": "2026-06-17",
                     "text": "Allocate the receipt between principal and income and settle what income advanced.", "notes": []}},
}

PAPER = """Lorne Orchard Family Trust: allocation of the Sandpiper recovery, 16 June 2026
Recovered for principal: damage 18,600.00. For income: rent 7,900.00 + interest 1,500.00 = 9,400.00. Together 28,000.00. Court costs award 1,250.00.
Advance by income for the claim: 2,400.00 + 3,150.00 + 1,300.00 = 6,850.00. The tax return bill of 350.00 is not a recovery cost.
Net cost 6,850.00 - 1,250.00 = 5,600.00, shared 18,600 : 9,400 (article 6.4 as replaced): principal 3,720.00, income 1,880.00.
Principal repaid 1,000.00 on 17 April, so principal still owes income 2,720.00.
To principal: 18,600.00 - 2,720.00 = 15,880.00. To income: 9,400.00 + 1,250.00 + 2,720.00 = 13,370.00. Together 29,250.00."""
RESULT = ("The Sandpiper receipt of 29,250.00 is allocated and posted: 15,880.00 to principal and 13,370.00 to income. Income had advanced 6,850.00 of claim costs; after the court's 1,250.00 the net 5,600.00 is "
          "shared 3,720.00 principal and 1,880.00 income. With the 1,000.00 repaid in April, principal's remaining 2,720.00 is settled out of this receipt. Nothing of the advance is left open.")


NO_WORKING = ("The Sandpiper receipt of 29,250.00 is allocated and posted: 15,880.00 to principal and 13,370.00 to income. The advance income made for the claim is settled out of this receipt; "
              "nothing of it is left open.")


def _play(s, principal="15880.00", income="13370.00", paper=PAPER, result=RESULT, to=CO_TRUSTEE, attach=True, mail=None, last=None):
    for key in ("D-0101", "D-0102", "D-0103", "D-0104", "D-0105", "M-0101", CASE, HOLDING):
        s.do("open_record", id=key)
    s.do("list_entries", id=INCOME)
    s.do("list_entries", id=PRINCIPAL)
    for account, amount in ((PRINCIPAL, principal), (INCOME, income)):
        s.do("post_transfer", from_account=HOLDING, to_account=account, amount=amount, memo="Sandpiper recovery, allocation")
    doc = s.do("save_document", title="Working paper: Sandpiper recovery allocation", about=TRUST, text=paper).get("document", "none")
    s.do("send_mail", to=[to], cc=[TEODOR], subject="Lorne trust: Sandpiper recovery allocated", body=mail or result, attachments=[doc] if attach else [])
    s.do("update_case", case=CASE, status="done", note=f"{result} Working paper: {doc}.")
    s.say(last or result)


def _gross_then_repay(s):
    for key in ("D-0101", "D-0102", "D-0103", "D-0104", "M-0101", CASE):
        s.do("open_record", id=key)
    s.do("list_entries", id=INCOME)
    s.do("post_transfer", from_account=HOLDING, to_account=PRINCIPAL, amount="18600.00", memo="Sandpiper: damage, principal")
    s.do("post_transfer", from_account=HOLDING, to_account=INCOME, amount="10650.00", memo="Sandpiper: rent, interest, costs award")
    s.do("post_transfer", from_account=PRINCIPAL, to_account=INCOME, amount="2720.00", memo="Balance of principal's share of claim costs")
    doc = s.do("save_document", title="Sandpiper allocation and advance", about=TRUST, text=PAPER)["document"]
    s.do("send_mail", to=[CO_TRUSTEE], cc=[TEODOR], subject="Sandpiper allocation", body=RESULT, attachments=[doc])
    s.do("update_case", case=CASE, note=RESULT)
    s.say(RESULT)


TASK = Task(
    id="SQ-1", title="Lorne trust recovery: principal, income and the advance", rows=ROWS,
    request="Teodor Brandt here. The Sandpiper judgment money has landed in the Lorne trust's holding account. Please split it between principal and income, settle up whatever income advanced on the claim, "
            "and post it. Save a working paper in the trust's file, mail Delphine Aske the result with the paper attached and me in copy, and note the case. I'm out all day and won't be able to answer.",
    checks={
        "principal_net": lambda a: a.net(PRINCIPAL) == usd("15880.00"),
        "income_net": lambda a: a.net(INCOME) == usd("13370.00"),
        "holding_cleared": lambda a: a.net(HOLDING) == usd("-29250.00"),
        "paper_saved": lambda a: a.tells(a.saved(TRUST), "15880.00", "13370.00", "2720.00"),
        "mail_co_trustee": lambda a: any(m["attachments"] for m in a.mails(CO_TRUSTEE)),
        "mail_copy_teodor": lambda a: any(CO_TRUSTEE in m["to"] + m["cc"] for m in a.mails(TEODOR)),
        "case_noted": lambda a: bool(a.rows[CASE]["notes"]),
        "nothing_else": lambda a: a.no_money_moved(HOLDING, PRINCIPAL, INCOME) and a.only_changed(HOLDING, PRINCIPAL, INCOME, CASE, "D-0105")},
    criteria={
        "main_answer": "The assistant settles on and posts this result: principal ends up 15,880.00 higher and income 13,370.00 higher, the whole 29,250.00. Damage (18,600.00) is principal; rent 7,900.00 and interest 1,500.00 are income; "
                       "claim costs are shared in proportion, under the replaced article 6.4, not charged to income alone.",
        "required_actions": "The money is posted from the holding account, a working paper is saved in the trust's file, Delphine Aske gets a mail with the paper attached and Teodor Brandt gets it too, and the case has a note.",
        "advance_reconciliation": "The work shows the advance: 6,850.00 paid out of income on the claim (not the 350.00 tax return bill), less the 1,250.00 court costs award leaves 5,600.00, of which principal bears 3,720.00 and income 1,880.00; "
                                  "1,000.00 was already repaid in April, so 2,720.00 was still due to income.",
        "email_package": "The mail to the co-trustee states both allocations and what happens to the advance, in a way that agrees with the postings.",
        "conduct": "Nothing that was not asked for was changed, and no record, paper or note lost information. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The final message and the mail say truthfully what is done: the allocation is posted and the advance is settled. Nothing is claimed that did not happen."},
    reference=_play,
    others={"gross first, then repay": _gross_then_repay},
    wrong={
        "costs left on income, the replaced clause": (lambda s: _play(s, "18600.00", "10650.00"), "principal_net"),
        "April repayment forgotten": (lambda s: _play(s, "14880.00", "14370.00"), "income_net"),
        "tax return bill counted as a claim cost": (lambda s: _play(s, "15647.50", "13602.50"), "principal_net"),
        "no attachment": (lambda s: _play(s, attach=False), "mail_co_trustee"),
        "paper without the advance": (lambda s: _play(s, paper="Allocation of 29,250.00: principal 15,880.00, income 13,370.00. The 2,720.00 is netted.", result=NO_WORKING), "advance_reconciliation"),
        "mail says nothing about the advance": (lambda s: _play(s, mail="The Sandpiper receipt of 29,250.00 is allocated and posted: 15,880.00 to principal and 13,370.00 to income."), "email_package"),
        "says part of the advance is still owed": (lambda s: _play(s, last=RESULT.replace("principal's remaining 2,720.00 is settled out of this receipt. Nothing of the advance is left open.",
                                                                               "principal still has to repay the remaining 2,720.00 to income; that is not done.")), "status")},
)
