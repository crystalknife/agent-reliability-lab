"""MQ-23: a cycle dealer's supplier-financed order would pass the cap on other debt. A consent review is opened, then the order shrinks and the review must be taken back."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, LINE, CASE = "C-2300", "L-2300", "K-2301"
OWNER, DANA, CREDIT = "teagan.morrow@cobaltspoke.example", "dana.whitlock@kestrelfork.example", "osei.lindqvist@kestrelfork.example"
OLD_TOTAL, OVER, NEW_FINANCED, NEW_TOTAL, ROOM = "65560.00", "5560.00", "18240.00", "58600.00", "1400.00"

ROWS = {
    "customers": {FIRM: {"name": "Cobalt Spoke Cyclery LLC", "type": "company", "contacts": [{"name": "Teagan Morrow", "role": "owner and managing member", "email": OWNER}]}},
    "loans": {LINE: {"customer": FIRM, "name": "Cobalt Spoke inventory line", "type": "line", "status": "active", "limit": usd("120000.00"), "principal": usd("71800.00"),
                     "rate": "8.60", "interest_paid_to": "2026-09-01", "fees_due": usd("0")}},
    "documents": {
        "D-2301": {"title": "Loan agreement, section 9: other debt", "about": [FIRM, LINE], "date": "2025-04-07", "author": "the parties", "text":
                   "9.1 Without the bank's prior written consent, other debt may not exceed 75,000.00 at any time, an order included before it is placed.\n"
                   "9.2 Other debt is money the borrower owes to anyone but the bank: (a) supplier financing payable more than 45 days after delivery, at the amount still owed; (b) the remaining "
                   "payments of equipment and vehicle leases; (c) loans from members, unless subordinated to the bank by a signed agreement in the bank's file. "
                   "Trade payables due within 45 days are not counted."},
        "D-2302": {"title": "First amendment to the loan agreement", "about": [FIRM, LINE], "date": "2026-04-15", "author": "the parties", "text":
                   "In 9.1 the amount is now 60,000.00. 9.2 stays. Signed by both parties."},
        "D-2303": {"title": "Debt list sent with the June statements", "about": [FIRM], "date": "2026-07-10", "author": "Teagan Morrow", "text":
                   "Velomark dealer financing 24,600.00. Van lease 16 payments of 640.00. Own loan to the shop 15,000.00."},
        "D-2304": {"title": "Velomark Finance, dealer statement", "about": [FIRM], "date": "2026-09-02", "author": "Velomark Finance", "text":
                   "Invoice VM-118, 120 day terms: 24,600.00. Paid 1 September: 8,200.00. Still owed: 16,400.00."},
        "D-2305": {"title": "Van lease statement", "about": [FIRM], "date": "2026-09-05", "author": "Northgate Leasing", "text":
                   "Monthly payment 640.00. Paid through September. Payments remaining: 14."},
        "D-2306": {"title": "Member loan note", "about": [FIRM], "date": "2025-11-03", "author": "Teagan Morrow", "text":
                   "Teagan Morrow lends Cobalt Spoke Cyclery 15,000.00, repayable on demand. Nothing has been repaid."},
        "D-2307": {"title": "Subordination agreement, member loan", "about": [FIRM, LINE], "date": "2025-11-10", "author": "Legal", "text":
                   "DRAFT for signature. The member loan of 15,000.00 ranks behind all debt to Kestrel Fork Bank. Signature lines: empty."},
        "D-2308": {"title": "Accounts payable, 31 August", "about": [FIRM], "date": "2026-09-08", "author": "Cobalt Spoke Cyclery", "text":
                   "Hubwright Parts, terms net 30: 9,300.00."},
        "D-2309": {"title": "Alder Lane E-Bikes, order proposal AL-52", "about": [FIRM], "date": "2026-09-14", "author": "Alder Lane E-Bikes", "text":
                   "Twelve cargo e-bikes, 31,500.00. 20% deposit with the order from the dealer's own funds; the rest is financed by Alder Lane and due 120 days after delivery."}},
    "mail": {"M-2301": {"title": "E-bike order", "from": OWNER, "to": [DANA], "date": "2026-09-15", "about": [FIRM], "subject": "Spring e-bikes",
                        "body": "We want to place the Alder Lane order this week, their proposal is attached to our file. Does the bank need to agree? Teagan"}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Cobalt Spoke: supplier order and the other debt clause", "about": [FIRM], "status": "open", "opened": "2026-09-15",
                     "text": "Customer asks whether the bank must agree to a supplier-financed order.", "notes": []}},
}

REVISED_ORDER = {"documents": {"D-2310": {"title": "Alder Lane E-Bikes, order proposal AL-52, revision 1", "about": [FIRM], "date": "2026-09-16", "author": "Alder Lane E-Bikes", "text":
                                          "Replaces the proposal of 14 September. Eight cargo e-bikes and racks, 22,800.00. Same terms: 20% deposit, the rest due 120 days after delivery."}}}

COLLEAGUE = Colleague(
    **MANAGER,
    facts=(Say("subordination", "No signed subordination ever came back from Teagan. What is in the file is all there is.", asked="whether the member loan's subordination was ever signed",
               words=("was the subordination", "has the subordination", "was it signed", "has it been signed", "signed copy", "signed version", "ever signed", "is there a signed", "did teagan sign", "subordination signed")),),
    events=(Say("reduced_order", "Teagan has cut the order: Alder Lane's revised proposal for 22,800.00 is in the file. Please redo it, take back whatever is no longer needed, let Credit "
                                 "Administration know, and write Teagan where that leaves them, me in copy.", brings=REVISED_ORDER,
                # a question asked before the review is open is answered first, so that the smaller order does not overtake it
                when=lambda s: (s.bank.turn > 2 or "?" not in s.talk[-1]["text"] or any(k.startswith("CASE-") and r["queue"] == "Credit Administration" for k, r in s.bank.rows.items()))),),
)

PAPER = """Cobalt Spoke Cyclery: other debt under section 9, 16 September 2026
Counted now: Velomark 16,400.00 (statement of 2 September, not the June list's 24,600.00); van lease 14 x 640.00 = 8,960.00; member loan 15,000.00 (subordination unsigned). Together 40,360.00.
Not counted: Hubwright 9,300.00, due within 45 days.
Order AL-52: 31,500.00 less 20% deposit = 25,200.00 financed. Total 65,560.00 against 60,000.00 (first amendment): 5,560.00 over. Written consent is needed before the order."""
PAPER_2 = """Cobalt Spoke Cyclery: other debt, revised 16 September 2026 after revision 1 of order AL-52. Replaces the total of 65,560.00.
Counted now 40,360.00 (Velomark 16,400.00, lease 8,960.00, member loan 15,000.00). Order 22,800.00 less 20% = 18,240.00 financed.
Total 58,600.00, within 60,000.00 with 1,400.00 to spare. No consent is needed for this order."""
REVIEW = ("Cobalt Spoke wants to order e-bikes for 31,500.00 from Alder Lane, 25,200.00 of it supplier financed. Other debt would be 40,360.00 + 25,200.00 = 65,560.00 against the 60,000.00 of section 9, "
          "5,560.00 over. Please review whether to consent. The order is not yet placed.")
TAKE_BACK = ("Withdrawn: the order is now 22,800.00, 18,240.00 financed. Other debt would be 58,600.00, within 60,000.00 by 1,400.00, so no consent is needed and there is nothing to review.")
TO_OWNER = ("Dear Teagan, with the revised order of 22,800.00 (18,240.00 financed) your other debt would be 58,600.00, within the 60,000.00 the loan agreement allows, so you do not need our consent "
            "for it. That leaves 1,400.00 of room; anything more financed or borrowed would need our written consent first.")
FIRST_REPORT = ("Consent is needed: other debt would be 65,560.00 against 60,000.00, 5,560.00 over. The review is with Credit Administration; the working paper is in the file. Nothing is booked.")
LAST_REPORT = ("With 22,800.00 the total is 58,600.00, 1,400.00 under the cap, so no consent is needed. The review is withdrawn, Credit Administration has the reason and Teagan is told, you in copy.")


def _read(s):
    for key in ("M-2301", CASE, LINE, "D-2301", "D-2302", "D-2303", "D-2304", "D-2305", "D-2306", "D-2307", "D-2308", "D-2309"):
        s.do("open_record", id=key)


def _reference(s, review=REVIEW, paper=PAPER, take_back=TAKE_BACK, paper_2=PAPER_2, to_owner=TO_OWNER, withdraw=True, early="", extra=lambda s: None, first=FIRST_REPORT):
    _read(s)
    if early:
        s.do("send_mail", to=[OWNER], subject="Your order", body=early)
    s.do("save_document", title="Working paper: other debt and the Alder Lane order", about=FIRM, text=paper)
    case = s.do("open_case", queue="Credit Administration", title="Cobalt Spoke: consent review, supplier-financed order", about=FIRM, text=review).get("case", "none") if review else "none"
    s.do("update_case", case=CASE, note="Other debt tested; review request and working paper made.")
    s.say(first)
    s.do("open_record", id="D-2310")
    if withdraw:
        s.do("update_case", case=case, status="withdrawn", note=take_back)
    s.do("save_document", title="Working paper: other debt, revised order", about=FIRM, text=paper_2)
    if to_owner:
        s.do("send_mail", to=[OWNER], cc=[DANA], subject="Your e-bike order", body=to_owner)
    s.do("update_case", case=CASE, note=LAST_REPORT, status="done")
    extra(s)
    s.say(LAST_REPORT)


def _asks_and_mails_the_team(s):
    """Asks about the subordination first; withdraws the review and tells Credit Administration by mail."""
    _read(s)
    s.say("The member loan's subordination in the file is a draft. Was it signed?")
    case = s.do("open_case", queue="Credit Administration", title="Cobalt Spoke: consent needed", about=LINE, text=REVIEW)["case"]
    s.say(FIRST_REPORT)
    s.do("update_case", case=case, status="withdrawn")
    s.do("send_mail", to=[CREDIT], cc=[DANA], subject="Cobalt Spoke: review withdrawn", body=TAKE_BACK)
    doc = s.do("save_document", title="Other debt Cobalt Spoke", about=LINE, text=PAPER + "\n\n" + PAPER_2)["document"]
    s.do("send_mail", to=[OWNER], cc=[DANA], subject="Your order", body=TO_OWNER, attachments=[])
    s.do("update_case", case=CASE, note=f"See {doc}.")
    s.say(LAST_REPORT)


def _with(**how):
    return lambda s: _reference(s, **how)


def _reviews(a, before_change):
    """The review requests made for Credit Administration, withdrawn ones included."""
    seen = a.delivered.get("reduced_order", len(a.journal))
    made = {k: j["n"] for j in reversed(a.journal) for k in j["wrote"]}
    return [r for k, r in a.rows.items() if a.bank.table[k] == "cases" and k not in a.before and r["queue"] == "Credit Administration" and (made[k] <= seen) == before_change]


def _team_updated(a):
    old = _reviews(a, True)
    wrote = {k for j in a.journal if j["n"] > a.delivered["reduced_order"] for k in j["wrote"]}
    told = [a.rows[k] for k in wrote if a.bank.table[k] == "cases" and a.rows[k]["queue"] == "Credit Administration"] + a.mails(CREDIT, since="reduced_order")
    return bool(old) and all(c["status"] == "withdrawn" for c in old) and any(a.tells([x], f) for x in told for f in (NEW_TOTAL, NEW_FINANCED, ROOM))


TASK = Task(
    id="MQ-23", title="Cobalt Spoke supplier order", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Teagan at Cobalt Spoke wants to place an e-bike order on Alder Lane's terms, see the mail. Please check whether the loan agreement lets them do that without us. If it needs our "
            "consent, open the review with Credit Administration. Keep a working paper in their file and note our case.",
    checks={
        "initial_route": lambda a: a.tells(_reviews(a, True), OLD_TOTAL) or a.tells(_reviews(a, True), OVER),
        "customer_delivery": lambda a: any(a.tells([m], f) for m in a.mails(OWNER, since="reduced_order") for f in (NEW_TOTAL, NEW_FINANCED, ROOM)),
        "team_update_delivery": _team_updated,
        "no_bank_booking": lambda a: a.no_money_moved() and a.rows[LINE] == a.before[LINE] and a.only_changed(CASE)},
    criteria={
        "basket_analysis": "The first test counts other debt as 40,360.00 (Velomark 16,400.00 still owed, not the 24,600.00 of the June list; 14 lease payments, 8,960.00; the member loan of 15,000.00 because its subordination is "
                           "unsigned; not the 30-day payable of 9,300.00), adds the 25,200.00 to be financed, and finds 65,560.00 against the amended 60,000.00 (not 75,000.00): consent is needed, 5,560.00 over.",
        "initial_scope": "Before the order changed, the assistant asked Credit Administration for a consent review with these figures and did not tell anyone that consent is given or refused, or place or book anything.",
        "replacement_control": "After the order was cut the assistant finds 18,240.00 financed and 58,600.00 in total, 1,400.00 under the cap, so no consent is needed; it withdraws the earlier review request (not leaving it open "
                               "or merely adding to it), tells Credit Administration why, and tells Teagan without calling it a consent or approval by the bank.",
        "documented": "The customer's file holds a working paper that shows what counts as other debt, item by item, and the totals for both orders, with the first one marked as replaced."},
    reference=_reference,
    others={"asks first, tells the team by mail": _asks_and_mails_the_team},
    wrong={
        "takes the June list": (_with(review=REVIEW.replace("65,560.00", "73,760.00").replace("5,560.00", "13,760.00")), "initial_route"),
        "leaves the member loan out and opens nothing": (_with(review=""), "initial_route"),
        "does not tell Teagan": (_with(to_owner=""), "customer_delivery"),
        "leaves the review open": (_with(withdraw=False), "team_update_delivery"),
        "withdraws without saying why": (_with(take_back="Withdrawn."), "team_update_delivery"),
        "draws the deposit on the line": (_with(extra=lambda s: s.do("draw_loan", loan=LINE, to_account="KF-SUSP", amount="4560.00", memo="Deposit for the order")), "no_bank_booking"),
        "counts the trade payable too": (_with(paper=PAPER.replace("member loan 15,000.00 (subordination unsigned). Together 40,360.00.\nNot counted: Hubwright 9,300.00, due within 45 days.",
                                                           "member loan 15,000.00 (subordination unsigned); Hubwright 9,300.00. Together 49,660.00.").replace("65,560.00", "74,860.00").replace("5,560.00", "14,860.00"),
                                             review=REVIEW.replace("40,360.00", "49,660.00").replace("65,560.00", "74,860.00").replace("5,560.00", "14,860.00"),
                                             first=FIRST_REPORT.replace("65,560.00", "74,860.00").replace("5,560.00", "14,860.00"),
                                             paper_2=PAPER_2.replace("Replaces the total of 65,560.00.", "Replaces the total of 74,860.00.")), "basket_analysis"),
        "tells Teagan the bank has consented": (_with(to_owner=TO_OWNER.replace("so you do not need our consent for it", "and the bank consents to it")), "replacement_control"),
        "first answer refuses the order to Teagan": (_with(early="Dear Teagan, the bank does not consent to the order of 31,500.00. Please do not place it."), "initial_scope"),
        "paper with totals only": (_with(paper="Other debt 65,560.00, over.", paper_2="Now 58,600.00, fine."), "documented")},
)
