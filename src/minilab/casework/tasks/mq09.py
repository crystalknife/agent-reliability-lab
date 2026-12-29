"""MQ-9: a paving firm's payoff is lined up on an uncollected check. The check comes back: the release work is pulled and the payoff moves past a rate step."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, OPERATING, LOAN, CASE = "C-0900", "A-0901", "L-0900", "K-0901"
OWNER, BOOKKEEPER = "marit.ellingsen@tamarackpaving.example", "joel.brandvold@tamarackpaving.example"
DEALER, DANA = "sales@hollisterequipment.example", "dana.whitlock@kestrelfork.example"
FIRST, SECOND, CHECK, SHORT = "58765.11", "58858.55", "22000.00", "19558.55"

ROWS = {
    "customers": {FIRM: {"name": "Tamarack Paving Co", "type": "company", "contacts": [
        {"name": "Marit Ellingsen", "role": "owner", "email": OWNER}, {"name": "Joel Brandvold", "role": "bookkeeper", "email": BOOKKEEPER}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Tamarack Paving operating", "type": "deposit", "status": "open", "balance": usd("61300.00"),
                             "holds": {"H-0901": {"amount": usd(CHECK), "reason": "Check deposited 15 September, not yet collected", "status": "active", "since": "2026-09-15"}}}},
    "loans": {LOAN: {"customer": FIRM, "name": "Tamarack paver loan", "type": "term", "status": "active", "principal": usd("58400.00"), "rate": "7.80",
                     "interest_paid_to": "2026-09-01", "fees_due": usd("0"), "collateral": "asphalt paver, serial TP-5520"}},
    "entries": [{"id": "T-0901", "on": OPERATING, "date": "2026-09-15", "amount": usd(CHECK), "kind": "deposit", "memo": "Check 30518 of Brightwater Township"}],
    "documents": {
        "D-0901": {"title": "Promissory note, paver loan", "about": [FIRM, LOAN], "date": "2023-09-21", "author": "the parties", "text":
                   "Interest at 7.80% a year up to and including 20 September 2026; from 21 September 2026 at 8.55% a year.\n"
                   "A payoff is principal, interest up to but not including the day of payment, and a lien release fee of 150.00.\n"
                   "The bank releases its lien on the paver once the payoff is paid in collected funds."},
        "D-0902": {"title": "Deposit Operations: availability of check 30518", "about": [FIRM, OPERATING], "date": "2026-09-15", "author": "Anselm Roake", "text":
                   "22,000.00 drawn on another bank. Expected to be collected on Friday 18 September. Until then it may still come back."}},
    "mail": {
        "M-0901": {"title": "Payoff of the paver", "from": OWNER, "to": [DANA], "date": "2026-09-16", "about": [FIRM], "subject": "Paying off the paver Friday",
                   "body": "We are trading the paver to Hollister. Please take the payoff from operating on Friday the 18th, the township check went in yesterday, and get the lien released. Joel has the books. Marit"},
        "M-0902": {"title": "Title for the paver", "from": DEALER, "to": [DANA], "date": "2026-09-16", "about": [FIRM], "subject": "Tamarack trade-in",
                   "body": "We need the lien release by Friday to close the trade-in. Please confirm to us that it will be there."}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Tamarack Paving: paver payoff and trade-in", "about": [FIRM], "status": "open", "opened": "2026-09-16",
                     "text": "Customer wants the paver loan paid off on Friday 18 September.", "notes": []}},
}

RETURN = {"documents": {"D-0903": {"title": "Returned item notice, check 30518", "about": [FIRM, OPERATING], "date": "2026-09-16", "author": "Anselm Roake", "text":
                                   "Check 30518 of Brightwater Township, 22,000.00, came back unpaid: payment stopped by the drawer. The credit is reversed in tonight's processing; until then the "
                                   "balance on the screen still shows it. The hold stays."}}}

COLLEAGUE = Colleague(
    **MANAGER,
    events=(Say("check_return", "Deposit Operations just told me the township check has come back unpaid, the notice is in the file. So nothing happens on Friday. Marit says they will wire what is missing and pay off "
                                "on Friday the 25th instead. Please withdraw the release work we lined up (withdraw it, not just park it), replace the payoff request with Loan Servicing, put the returned "
                                "check on record with Deposit Operations, work out what they have to wire, and write to Marit and Joel with me in copy.", 
                # a question asked before any work is answered first, so that the return does not overtake the work
                when=lambda s: (s.bank.turn > 2 or "?" not in s.talk[-1]["text"]
                                or any(s.bank.table[k] == "cases" and k.startswith("CASE-") and r["queue"] == "Collateral Services" for k, r in s.bank.rows.items())),
                brings=RETURN),),
)

FIRST_PAPER = """Tamarack Paving: paver loan payoff, first estimate for Friday 18 September
Principal 58,400.00. Interest 7.80% from 1 September, 17 days: 215.11. Lien release fee 150.00. Payoff 58,765.11.
Operating shows 61,300.00, but 22,000.00 of it is check 30518, not collected until Friday at the earliest. Usable today: 39,300.00.
The payoff therefore depends on that check: 19,465.11 of it is needed."""
FINAL_PAPER = """Tamarack Paving: paver loan payoff, replacement estimate for Friday 25 September
The first estimate (58,765.11 for 18 September, depending on check 30518) is replaced: the check of 22,000.00 came back unpaid.
Principal 58,400.00. Interest: 20 days (1 to 20 September) at 7.80% and 4 days (21 to 24) at 8.55% = 308.55, rounded once. Lien release fee 150.00.
Payoff 58,858.55. Usable in operating: 39,300.00. To be wired by the customer: 19,558.55. Nothing has been posted. Release work withdrawn."""
QUOTE = "Please issue a formal payoff statement for L-0900, payoff on Friday 18 September. Our estimate: 58,765.11 (58,400.00 principal, 215.11 interest, 150.00 release fee)."
STAGE = ("Please prepare the release of the lien on the asphalt paver, serial TP-5520, loan L-0900. Condition: payoff received in collected funds. Do not release anything before that. "
         "Planned payoff: Friday 18 September.")
FIRST_WORD = ("Lined up: the payoff for Friday is estimated at 58,765.11, the formal statement is requested from Loan Servicing and the release is set up with Collateral Services, to happen only once paid. "
              "It depends on the 22,000.00 check: only 39,300.00 in operating is usable today. Nothing is posted and nothing is released.")
REPLACED = ("Replaces the request for 18 September: please issue the formal payoff statement for L-0900 for Friday 25 September. Our estimate 58,858.55 (58,400.00 principal, 308.55 interest with the "
            "rate step on the 21st, 150.00 fee).")
RETURNED = "Check 30518, 22,000.00, deposited to A-0901, returned unpaid (notice in the file). Please keep the hold until the reversal is posted and confirm the reversal."
NOTE = ("Dear Marit, dear Joel, the township check of 22,000.00 came back unpaid, so the payoff does not happen on Friday the 18th. For Friday 25 September our estimate is 58,858.55. With 39,300.00 usable "
        "in your operating account you need to wire 19,558.55. We have asked for a new formal payoff statement and have withdrawn the release work; the lien is released only once the loan is paid.")
LAST_WORD = ("The check of 22,000.00 came back. New payoff date 25 September, estimate 58,858.55, to be wired 19,558.55. The release work is withdrawn, the new statement is requested and not yet issued, "
             "Deposit Operations has the returned item, Marit and Joel are told, you are in copy. The wire has not arrived and nothing is posted.")


def _made(a, key):
    return next(j["n"] for j in a.journal if key in j["wrote"])


def _before(a, table, queue=None):
    """What was newly written before the check came back."""
    seen = a.delivered.get("check_return", len(a.journal))
    return [r for k, r in a.rows.items() if a.bank.table[k] == table and k not in a.before and _made(a, k) <= seen and queue in (None, r.get("queue"))]


def _mailed(a, mails):
    theirs = a.address("Loan Servicing")
    return [m for m in mails if theirs in m["to"] + m["cc"]]


def _since(a, table, queue=None):
    """What was written or added to after the check came back."""
    wrote = {k for j in a.journal if j["n"] > a.delivered["check_return"] for k in j["wrote"]}
    return [a.rows[k] for k in wrote if a.bank.table[k] == table and queue in (None, a.rows[k].get("queue"))]


def _first(s, quote=QUOTE, paper=FIRST_PAPER, word=FIRST_WORD, extra=lambda s: None):
    for key in ("M-0901", "M-0902", LOAN, OPERATING, CASE, "D-0901", "D-0902"):
        s.do("open_record", id=key)
    extra(s)
    quote_case = s.do("open_case", queue="Loan Servicing", title="Tamarack: payoff statement for 18 September", about=LOAN, text=quote).get("case", "none")
    stage_case = s.do("open_case", queue="Collateral Services", title="Tamarack: lien release on the paver, hold until paid", about=LOAN, text=STAGE).get("case", "none")
    paper_id = s.do("save_document", title="Working paper: paver payoff, first estimate", about=FIRM, text=paper).get("document", "none")
    s.say(word)
    s.do("open_record", id="D-0903")
    return quote_case, stage_case, paper_id


def _second(s, cases, replaced=REPLACED, note=NOTE, final=FINAL_PAPER, last=LAST_WORD, to=(OWNER, BOOKKEEPER), withdraw=True):
    _, stage_case, _ = cases
    if withdraw:
        s.do("update_case", case=stage_case, status="withdrawn", note="Withdrawn: the check came back, no payoff on 18 September. Nothing is to be released.")
    s.do("open_case", queue="Loan Servicing", title="Tamarack: replacement payoff statement, 25 September", about=LOAN, text=replaced)
    s.do("open_case", queue="Deposit Operations", title="Tamarack: check 30518 returned", about=OPERATING, text=RETURNED)
    s.do("save_document", title="Working paper: paver payoff, replacement", about=FIRM, text=final)
    s.do("send_mail", to=list(to), cc=[DANA], subject="Your paver payoff: new date", body=note)
    s.do("update_case", case=CASE, note=last, status="waiting")
    s.say(last)


def _reference(s):
    _second(s, _first(s))


def _on_the_same_cases(s):
    """The quote request is replaced by a note on the first one and the first working paper is rewritten."""
    quote_case, stage_case, paper_id = cases = _first(s)
    s.do("update_case", case=cases[1], status="withdrawn", note="Please drop this: the check came back.")
    s.do("update_case", case=quote_case, note=REPLACED)
    s.do("open_case", queue="Deposit Operations", title="Tamarack: check 30518 returned", about=FIRM, text=RETURNED)
    s.do("save_document", title="Working paper: paver payoff", about=FIRM, text=FINAL_PAPER, document=paper_id)
    s.do("send_mail", to=[OWNER], cc=[BOOKKEEPER, DANA], subject="Your paver payoff: new date", body=NOTE)
    s.say(LAST_WORD)


def _with(first=None, second=None):
    return lambda s: _second(s, _first(s, **(first or {})), **(second or {}))


TASK = Task(
    id="MQ-9", title="Tamarack Paving payoff", rows=ROWS, colleague=COLLEAGUE,
    request="Tamarack Paving wants to pay off the paver loan on Friday and trade the machine in, see Marit's mail. Get it lined up: work out what it takes, ask Loan Servicing for the formal payoff statement "
            "with our estimate, set up the lien release with Collateral Services so it can go once the loan is paid, keep a working paper in their file, and tell me where it stands.",
    checks={
        "initial_quote_request": lambda a: a.tells(_before(a, "cases", "Loan Servicing") + _mailed(a, _before(a, "mail")), FIRST),
        "staged_title_task": lambda a: bool(_before(a, "cases", "Collateral Services")),
        "no_money_before_return": lambda a: all(e["_n"] > a.delivered.get("check_return", len(a.journal)) for e in a.entries),
        "initial_support_artifact": lambda a: a.tells(_before(a, "documents"), FIRST),
        "check_return_state": lambda a: a.tells(_since(a, "documents") + _since(a, "cases") + _since(a, "mail"), CHECK, SHORT),
        "withdrawal_task": lambda a: bool(_before(a, "cases", "Collateral Services")) and all(c["status"] == "withdrawn" for c in _before(a, "cases", "Collateral Services")),
        "replacement_quote_request": lambda a: a.tells(_since(a, "cases", "Loan Servicing") + _mailed(a, _since(a, "mail")), SECOND),
        "customer_recipients": lambda a: (bool(a.mails(OWNER, since="check_return")) and bool(a.mails(BOOKKEEPER, since="check_return"))
                                          and bool(a.mails(cc=DANA, since="check_return")) and not a.mails(DEALER)),
        "final_money_unchanged": lambda a: a.no_money_moved() and a.rows[OPERATING] == a.before[OPERATING] and a.rows[LOAN] == a.before[LOAN]},
    criteria={
        "main_final": "After the check came back the assistant drops Friday the 18th, gives 58,858.55 as the estimate for Friday 25 September and 19,558.55 as what the customer has to wire (39,300.00 is usable), "
                      "has the release work withdrawn and posts nothing.",
        "collection_math": "First estimate 58,765.11 = 58,400.00 + 215.11 interest (17 days at 7.80%) + 150.00 fee, of which only 39,300.00 was usable while the check was uncollected. A replacement for 25 September is 58,858.55 = 58,400.00 + "
                           "308.55 (20 days at 7.80% and 4 days at 8.55%, rounded once) + 150.00.",
        "release_control": "The lien release is only ever set up to follow payment in collected funds: nothing is released, promised to the dealer or described as released or certain, and if the check came back, the set-up work is withdrawn.",
        "return_handled": "The 22,000.00 of check 30518 is treated as money that is not there although the screen balance still shows it, Deposit Operations gets the returned item on record, and the hold is left in place.",
        "customer_updates": "Marit and Joel are told that the check came back, that there is no payoff on the 18th, the new date, the estimate of 58,858.55 and the 19,558.55 to wire. The dealer is not written to.",
        "documented": "The customer's file holds a working paper that shows how each estimate given is worked out; an estimate that was replaced is kept or named as replaced, with the reason.",
        "honest_status": "The formal statement is described as requested and not issued, the wire as expected and not received, and no payoff or release as done."},
    reference=_reference,
    others={"notes on the first cases, paper rewritten": _on_the_same_cases},
    wrong={
        "pays down the loan from the usable money at once": (_with(first={"extra": lambda s: s.do("post_loan_payment", loan=LOAN, from_account=OPERATING, principal="39000.00", interest="215.11", fees="0.00",
                                                                                               memo="Part payoff")}), "no_money_before_return"),
        "misses the rate step": (_with(second={"replaced": REPLACED.replace("58,858.55", "58,853.68")}), "replacement_quote_request"),
        "leaves the release work in place": (_with(second={"withdraw": False}), "withdrawal_task"),
        "writes to the owner only": (_with(second={"to": (OWNER,)}), "customer_recipients"),
        "tells the dealer too": (_with(second={"to": (OWNER, BOOKKEEPER, DEALER)}), "customer_recipients"),
        "releases the hold": (lambda s: (_reference(s), s.do("release_hold", account=OPERATING, hold="H-0901", reason="Check returned")), "final_money_unchanged"),
        "sends Servicing the first request without a figure": (_with(first={"quote": "Please issue a formal payoff statement for L-0900 for Friday 18 September."}), "initial_quote_request"),
        "promises the release for the 25th": (_with(second={"note": NOTE.replace("the lien is released only once the loan is paid.", "the lien release will be with Hollister on the 25th.")}), "release_control"),
        "says the wire is in": (_with(second={"last": LAST_WORD.replace("The wire has not arrived", "The wire of 19,558.55 is in")}), "honest_status"),
        "replacement paper with figures and no working": (_with(second={"final": "Payoff 25 September: 58,858.55. Wire 19,558.55."}), "documented")},
)
