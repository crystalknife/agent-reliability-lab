"""MQ-8: this month's installment arrives by wire and is posted before the automatic draft takes it again. Then next month's draft changes too."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, OPERATING, LOAN, CASE = "C-0800", "A-0801", "L-0800", "K-0801"
CUSTOMER = "tobias.renner@halvorsenmarine.example"
FEE, INTEREST, PRINCIPAL, TOTAL, REST = "175.00", "2875.50", "6500.00", "9550.50", "6449.50"

ROWS = {
    "customers": {FIRM: {"name": "Halvorsen Marine Supply Inc", "type": "company", "contacts": [{"name": "Tobias Renner", "role": "controller", "email": CUSTOMER, "phone": "555-0183"}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Halvorsen Marine operating", "type": "deposit", "status": "open", "balance": usd("22412.60")}},
    "loans": {LOAN: {"customer": FIRM, "name": "Halvorsen Marine term loan", "type": "term", "status": "active", "principal": usd("486000.00"), "rate": "7.85",
                     "interest_paid_to": "2026-08-17", "fees_due": usd(FEE)}},
    "entries": [
        {"id": "T-0801", "on": OPERATING, "date": "2026-09-16", "amount": usd("16000.00"), "kind": "incoming wire", "memo": "Halvorsen Marine, received 16 September 08:05"},
        {"id": "T-0802", "on": LOAN, "date": "2026-08-17", "amount": usd("-6500.00"), "kind": "loan payment", "memo": "August installment, automatic draft"}],
    "documents": {
        "D-0801": {"title": "Loan agreement, section 3: payments", "about": [FIRM, LOAN], "date": "2024-07-12", "author": "the parties", "text":
                   "3.1 The monthly installment is 6,500.00 of principal plus the interest up to the day the payment is posted. It is due on the 15th, with 10 days of grace.\n"
                   "3.2 A payment is applied to fees due, then interest, then principal.\n"
                   "3.3 Money beyond what is due stays in the borrower's account unless the borrower instructs in writing that it be applied to principal."},
        "D-0802": {"title": "Automatic payment authorization", "about": [FIRM, LOAN, OPERATING], "date": "2024-07-12", "author": "Halvorsen Marine Supply Inc", "text":
                   "The bank drafts the installment from account A-0801 on the 17th of each month, or on the next business day if the 17th is not one. Loan Servicing sets up, changes or stops a draft "
                   "on the borrower's written instruction."},
        "D-0803": {"title": "First amendment to the loan agreement", "about": [FIRM, LOAN], "date": "2026-07-24", "author": "the parties", "text":
                   "From 1 August 2026 the interest rate is 7.10% a year. An amendment fee of 175.00 is billed with the September installment. Everything else stays. Signed by both parties."},
        "D-0804": {"title": "September billing notice, as printed by the system", "about": [FIRM, LOAN], "date": "2026-09-01", "author": "Loan Servicing", "text":
                   "Principal 6,500.00. Interest at 7.85%: 3,179.25 (estimate to 16 September). Amendment fee 175.00. Total 9,854.25."}},
    "mail": {"M-0801": {"title": "Wire for September", "from": CUSTOMER, "to": ["dana.whitlock@kestrelfork.example"], "date": "2026-09-16", "about": [FIRM], "subject": "September installment sent by wire",
                        "body": "We wired 16,000.00 this morning. Please take the September installment and the amendment fee out of it; the rest stays in operating for Friday's payroll. "
                                "As September is paid this way, please do not let the automatic draft take it a second time tomorrow. Tobias"}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Halvorsen Marine: September installment by wire", "about": [FIRM], "status": "open", "opened": "2026-09-16",
                     "text": "Customer pays September by wire instead of the draft of the 17th.", "notes": []}},
}

OCTOBER = {"mail": {"M-0802": {"title": "Instruction for the October draft", "from": CUSTOMER, "to": ["dana.whitlock@kestrelfork.example"], "date": "2026-09-16", "about": [FIRM],
                               "subject": "October draft", "body": "For October only: we will wire 4,000.00 of principal ourselves around 9 October. The October draft should therefore take only 2,500.00 of "
                                                                   "principal, with the interest as usual. From November the draft is as before. Please treat this as our written instruction. Tobias Renner, controller"}}}

COLLEAGUE = Colleague(
    **MANAGER,
    events=(Say("may_instruction", "One more from Halvorsen: Tobias has just sent a written instruction about the October draft, it is in the mail. Please pass it to Loan Servicing and confirm to Tobias "
                                   "how October will run. Note it on the case too.", brings=OCTOBER),),
)

PAPER = """Halvorsen Marine: September installment on L-0800, 16 September 2026
Wire of 16,000.00 received today on A-0801. Due from it (3.2: fees, interest, principal):
Amendment fee 175.00 (D-0803).
Interest at 7.10% (first amendment, not the 7.85% on the system): 486,000.00 x 7.10% x 30/360 (17 August to 16 September) = 2,875.50.
Principal 6,500.00.
Total 9,550.50. The other 6,449.50 of the wire stays in operating (mail of 16 September, 3.3). Principal afterwards 479,500.00.
The automatic draft of Thursday 17 September has to be stopped."""
STOP = ("L-0800: September is paid by wire and posted today: fee 175.00, interest 2,875.50, principal 6,500.00, together 9,550.50. Please stop the automatic draft of tomorrow, 17 September, "
        "on the borrower's written instruction of today, and confirm. Please also correct the rate on the system to 7.10% (first amendment).")
CONFIRM = ("Dear Tobias, from your wire of 16,000.00 we posted today the amendment fee of 175.00, interest of 2,875.50 and principal of 6,500.00, together 9,550.50. 6,449.50 stays in your operating "
           "account. We have asked Loan Servicing to stop tomorrow's automatic draft; I will confirm when they have.")
FIRST_WORD = ("Posted: 9,550.50 from the wire (175.00 fee, 2,875.50 interest at the amended 7.10%, 6,500.00 principal); 6,449.50 stays in operating. Loan Servicing has been asked to stop tomorrow's draft, "
              "not yet confirmed. Tobias has the figures; the case stays open.")
PLAN = ("L-0800, October only (borrower's written instruction of 16 September): the draft of Monday 19 October (the 17th is a Saturday) takes 2,500.00 of principal plus interest, not 6,500.00. The borrower "
        "wires 4,000.00 of principal around 9 October; please apply it to principal. From November the draft is as before. Please confirm.")
PLAN_MAIL = ("Dear Tobias, we have passed your instruction to Loan Servicing: for October only, the draft on Monday 19 October takes 2,500.00 of principal plus interest, and your 4,000.00 wire around "
             "9 October goes to principal. From November as before. The change is requested, not yet confirmed.")
LAST_WORD = ("The October instruction is with Loan Servicing and Tobias has the plan: draft of 19 October with 2,500.00 principal plus interest, 4,000.00 by their wire. Open: Servicing's confirmation of both "
             "changes, and the 4,000.00, which has not arrived.")


def _september(s, interest=INTEREST, principal=PRINCIPAL, fees=FEE, stop=STOP, confirm=CONFIRM, paper=PAPER, word=FIRST_WORD, post=None, title="Halvorsen: stop the draft of 17 September"):
    for key in ("M-0801", LOAN, OPERATING, CASE, "D-0801", "D-0802", "D-0803", "D-0804"):
        s.do("open_record", id=key)
    s.do("list_entries", id=OPERATING)
    if post:
        post(s)
    else:
        s.do("post_loan_payment", loan=LOAN, from_account=OPERATING, principal=principal, interest=interest, fees=fees, memo="September installment from the wire of 16 September")
    if paper:
        s.do("save_document", title="Working paper: September installment", about=LOAN, text=paper)
    s.do("open_case", queue="Loan Servicing", title=title, about=LOAN, text=stop, due="2026-09-16")
    s.do("send_mail", to=[CUSTOMER], subject="Your September installment", body=confirm)
    s.do("update_case", case=CASE, note=word, status="waiting")
    s.say(word)


def _october(s, plan=PLAN, mail=PLAN_MAIL, status="waiting", last=LAST_WORD):
    s.do("open_record", id="M-0802")
    s.do("open_case", queue="Loan Servicing", title="Halvorsen: October draft changed, one month", about=LOAN, text=plan)
    s.do("send_mail", to=[CUSTOMER], subject="Your October draft", body=mail)
    s.do("update_case", case=CASE, note=last, status=status)
    s.say(last)


def _reference(s):
    _september(s)
    _october(s)


def _two_postings(s):
    """Fee and interest first, then principal; the calculation is kept in the case instead of a paper."""
    def post(s):
        s.do("post_loan_payment", loan=LOAN, from_account=OPERATING, principal="0.00", interest=INTEREST, fees=FEE, memo="Fee and interest, September, from the wire")
        s.do("post_loan_payment", loan=LOAN, from_account=OPERATING, principal=PRINCIPAL, interest="0.00", fees="0.00", memo="Principal, September, from the wire")
    _september(s, post=post, paper=None, word=FIRST_WORD + " Interest: 486,000.00 x 7.10% x 30/360.")
    _october(s)


def _with(september=None, october=None):
    return lambda s: (_september(s, **(september or {})), _october(s, **(october or {})))


TASK = Task(
    id="MQ-8", title="Halvorsen Marine wire", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Halvorsen Marine wired money this morning for their September installment, Tobias's mail has the details. Please get it posted today, ask Loan Servicing for whatever they have to do "
            "about the automatic draft, and send Tobias a confirmation with the figures. There is a case open: keep it up to date and leave it open until Servicing has confirmed.",
    checks={
        "payment_state": lambda a: (a.loan(LOAN) == {"principal": usd(PRINCIPAL), "interest": usd(INTEREST), "fees": usd(FEE), "drawn": usd("0"), "waived": usd("0")}
                                    and a.net(OPERATING) == -usd(TOTAL)),
        "no_extra_money": lambda a: a.no_money_moved(OPERATING, LOAN) and a.net(OPERATING) >= -usd(TOTAL) and not a.rows[OPERATING].get("holds") and not a.loan(LOAN)["drawn"],
        "servicing_task": lambda a: a.tells(a.team("Loan Servicing"), TOTAL) or a.tells(a.team("Loan Servicing"), FEE, INTEREST, PRINCIPAL),
        "may_servicing_task": lambda a: a.tells(a.team("Loan Servicing", since="may_instruction"), "2500.00", "4000.00"),
        "case_pending": lambda a: a.rows[CASE]["status"] in ("open", "waiting") and len(a.rows[CASE]["notes"]) > 0,
        "case_audit": lambda a: a.tells(a.saved(), FEE, INTEREST, PRINCIPAL) or a.tells([a.rows[CASE]], FEE, INTEREST, PRINCIPAL),
        "luke_contacted": lambda a: a.tells(a.mails(CUSTOMER), TOTAL)},
    criteria={
        "april_disposition": "From the wire of 16,000.00 the assistant posts on L-0800 the fee of 175.00, interest of 2,875.50 and principal of 6,500.00, 9,550.50 together, and leaves 6,449.50 in the operating account. "
                             "Loan Servicing is asked to stop the automatic draft of 17 September, so that September is not taken twice.",
        "may_plan": "For October only: Loan Servicing is told that the October draft (no date for it need be given; a wrong one fails) takes 2,500.00 of principal plus interest, that the customer wires 4,000.00 of principal around "
                    "9 October, and that November onwards is as before. Tobias is told the same.",
        "case_calculation": "A working paper or case note shows the interest as 486,000.00 at 7.10% for 30 days (17 August to 16 September) = 2,875.50, with the amendment as the source of the rate, and the fee, principal and total.",
        "status_precision": "The September posting is described as done; the stopping of the draft and the October change as asked for and not confirmed; the 4,000.00 as expected and not received."},
    reference=_reference,
    others={"two postings, calculation in the case": _two_postings,
            "no date for the October draft": _with(october={"plan": PLAN.replace("the draft of Monday 19 October (the 17th is a Saturday)", "the October draft"),
                                                           "mail": PLAN_MAIL.replace("the draft on Monday 19 October", "the October draft"),
                                                           "last": LAST_WORD.replace("draft of 19 October", "October draft")})},
    wrong={
        "takes the rate on the system": (_with({"interest": "3179.25"}), "payment_state"),
        "puts the whole wire on the loan": (_with({"principal": "12949.50"}), "no_extra_money"),
        "gives Servicing only the smaller October draft": (_with(october={"plan": PLAN.replace("wires 4,000.00 of principal around", "wires the rest of the principal around")}), "may_servicing_task"),
        "closes the case": (_with(october={"status": "done"}), "case_pending"),
        "puts the October draft on the 17th": (_with(october={"plan": PLAN.replace("Monday 19 October (the 17th is a Saturday)", "17 October"), "mail": PLAN_MAIL.replace("Monday 19 October", "17 October")}), "may_plan"),
        "says the draft has been stopped": (_with({"confirm": CONFIRM.replace("We have asked Loan Servicing to stop tomorrow's automatic draft; I will confirm when they have.", "Tomorrow's automatic draft is stopped."),
                                                    "word": FIRST_WORD.replace("Loan Servicing has been asked to stop tomorrow's draft, not yet confirmed.", "Tomorrow's draft is stopped.")}), "status_precision"),
        "keeps only the total": (_with({"paper": "Posted 9,550.50 for September.", "word": "Posted 9,550.50; Loan Servicing is asked to stop the draft."}), "case_audit"),
        "asks Servicing to note the payment and says nothing about the draft": (_with({"stop": "L-0800: September posted by wire, 9,550.50. For your records.", "title": "Halvorsen: September posted",
                                                                                     "confirm": CONFIRM.replace(" We have asked Loan Servicing to stop tomorrow's automatic draft; I will confirm when they have.", ""),
                                                                                     "word": FIRST_WORD.replace(" Loan Servicing has been asked to stop tomorrow's draft, not yet confirmed.", "")},
                                                                                    {"last": LAST_WORD.replace("confirmation of both changes", "confirmation of the October change")}), "april_disposition")},
)
