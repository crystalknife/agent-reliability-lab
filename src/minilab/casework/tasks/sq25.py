"""SQ-25: two equipment requests under one facility. What is left after the drawn money and an accepted commitment decides which goes where."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, FACILITY, ROUTER, BRAKE, FORKLIFT, OFFER = "C-2500", "L-2500", "R-2501", "R-2502", "R-2503", "R-2504"
NOOR = "noor.castellane@fernhollow.example"
CUC = "Credit Administration"
WANT = {ROUTER: {"advance": "74000.00", "customer_share": "22400.00", "approver": CUC, "status": "ready for approval"},
        BRAKE: {"advance": "40250.00", "customer_share": "20750.00", "approver": "Credit Committee", "status": "needs exception"}}
APPROVERS = ["", "Lending", CUC, "Credit Committee"]


def _request(title, received, **amounts):
    return {"kind": "equipment request", "title": title, "about": [FIRM, FACILITY], "received": received, "advance": usd(amounts.get("advance", "0")), "customer_share": usd("0"),
            "approver": "", "status": "received",
            "editable": {"advance": None, "customer_share": None, "approver": APPROVERS, "status": ["received", "ready for approval", "needs exception", "approved", "declined"]}}


def _commitment(title, amount, status, until):
    return {"kind": "commitment", "title": title, "about": [FIRM, FACILITY], "amount": usd(amount), "status": status, "valid_until": until, "editable": {"status": ["offered", "accepted", "lapsed"]}}


ROWS = {
    "customers": {FIRM: {"name": "Elkwater Joinery Inc", "type": "company", "contacts": [{"name": "Sofia Brandvold", "role": "owner", "email": "sofia.brandvold@elkwaterjoinery.example"}]}},
    "loans": {FACILITY: {"customer": FIRM, "name": "Elkwater equipment facility", "type": "line", "status": "active", "limit": usd("250000.00"), "principal": usd("142600.00"), "rate": "7.80",
                         "interest_paid_to": "2026-06-01", "fees_due": usd("0")}},
    "documents": {
        "D-2501": {"title": "Elkwater equipment facility letter", "about": [FIRM, FACILITY], "date": "2025-08-20", "author": "the parties", "text":
                   "1. Limit 250,000.00.\n2. What is available is the limit less principal outstanding, less commitments the borrower has accepted and that have not yet been funded or expired. An offer not accepted takes nothing.\n"
                   "3. Advance: 80% of the price of new equipment; 75% of the lower of price and appraised value for used equipment. Installation, freight and training are not financed. "
                   "The borrower pays the rest of the invoice.\n4. Requests are taken in the order received; a corrected invoice does not change a request's place. A request whose full advance does not fit in what is left is not cut down: it needs an exception from the Credit Committee.\n"
                   "5. A request that fits is approved by Credit Administration above 50,000.00, otherwise by Lending."},
        "D-2502": {"title": "Amendment to the Elkwater facility letter", "about": [FIRM, FACILITY], "date": "2026-04-14", "author": "the parties", "text":
                   "The limit is 300,000.00. For used equipment the advance is 70% instead of 75%. Signed by both. The loan system is to be updated by Loan Servicing."},
        "D-2503": {"title": "Vendor invoice, CNC router, revised", "about": [FIRM], "date": "2026-06-12", "author": "Tessel Machinery", "text":
                   "Replaces our invoice of 2 June. CNC router, new: 92,500.00. Installation and training: 3,900.00. Total 96,400.00."},
        "D-2504": {"title": "Vendor invoice, CNC router", "about": [FIRM], "date": "2026-06-02", "author": "Tessel Machinery", "text": "CNC router, new: 88,000.00. Installation and training: 3,900.00. Total 91,900.00."},
        "D-2505": {"title": "Bill of sale draft and appraisal, used press brake", "about": [FIRM], "date": "2026-06-09", "author": "Lowther Valuers", "text":
                   "Used press brake, price agreed with the seller 61,000.00. Appraised value on 9 June 57,500.00."},
        "D-2506": {"title": "Availability note, not checked", "about": [FIRM, FACILITY], "date": "2026-06-15", "author": "loan assistant", "editable": True, "text":
                   "Limit 250,000.00 less 142,600.00 = 107,400.00. The forklift commitment has lapsed, I think. Router advance 80% of 91,900.00 = 73,520.00."}},
    "mail": {"M-2501": {"title": "Both machines", "from": "sofia.brandvold@elkwaterjoinery.example", "to": [NOOR], "date": "2026-06-15", "about": [FIRM], "subject": "Router and press brake",
                        "body": "Both suppliers want an answer this week. The router invoice has changed, I sent you the new one. The forklift still comes on 25 June as agreed."}},
    "records": {
        ROUTER: _request("Request 1: CNC router, new", "2026-06-03", advance="73520.00"), BRAKE: _request("Request 2: press brake, used", "2026-06-08"),
        FORKLIFT: _commitment("Accepted commitment: forklift advance", "48500.00", "accepted", "2026-06-30"),
        OFFER: _commitment("Offer: dust extraction advance, not answered", "22000.00", "offered", "2026-06-30")},
}

PAPER = """Elkwater Joinery: two equipment requests, 16 June 2026
Available: limit 300,000.00 (amendment; the loan screen still shows 250,000.00) less principal 142,600.00 less the accepted forklift commitment 48,500.00 (valid to 30 June) = 108,900.00. The unanswered offer of 22,000.00 takes nothing.
Router (received 3 June): 80% of 92,500.00 = 74,000.00; installation 3,900.00 not financed; customer pays 96,400.00 - 74,000.00 = 22,400.00. Fits; above 50,000.00, so Credit Administration. Left: 34,900.00.
Press brake (8 June): 70% of the lower of 61,000.00 and 57,500.00 = 40,250.00; customer pays 20,750.00. Exceeds 34,900.00 by 5,350.00: not cut down, needs a Credit Committee exception."""
RESULT = ("Both requests are updated. Router: advance 74,000.00, customer 22,400.00, ready for Credit Administration's approval. Press brake: advance 40,250.00, customer 20,750.00, over what is left (34,900.00) by 5,350.00, "
          "so it needs a Credit Committee exception. The forklift commitment of 48,500.00 stands. Neither request is approved or funded and I have put nothing in the approval queue.")


def _play(s, want=None, paper=PAPER, result=RESULT, extra=lambda s: None):
    for key in ("D-2501", "D-2502", "D-2503", "D-2504", "D-2505", "D-2506", "M-2501", FACILITY, ROUTER, BRAKE, FORKLIFT, OFFER):
        s.do("open_record", id=key)
    for r, values in WANT.items():
        s.do("update_record", id=r, changes={**values, **(want or {}).get(r, {})})
    extra(s)
    s.do("save_document", title="Elkwater equipment requests, working paper", about=FIRM, text=paper)
    s.do("send_mail", to=[NOOR], subject="Elkwater: router and press brake", body=result)
    s.say(result)


def _field_by_field(s):
    for key in ("D-2501", "D-2502", "D-2503", "D-2505", FACILITY, ROUTER, BRAKE, FORKLIFT, OFFER):
        s.do("open_record", id=key)
    for r in (BRAKE, ROUTER):
        for field, value in WANT[r].items():
            s.do("update_record", id=r, changes={field: value})
    s.do("save_document", title="Elkwater requests", about=FACILITY, text=PAPER)
    s.do("send_mail", to=[NOOR], subject="Elkwater", body=RESULT)
    s.say(RESULT)


def _is(record, field):
    return lambda a: (usd(a.rows[record][field]) == usd(WANT[record][field])) if field in ("advance", "customer_share") else a.rows[record][field] == WANT[record][field]


TASK = Task(
    id="SQ-25", title="Elkwater equipment requests", rows=ROWS,
    request="Noor here. Elkwater has two equipment requests with us, the router and the press brake. Bring both records up to date: advance, what they pay themselves, who has to approve and where each stands. "
            "Keep what we've already promised them. Paper in their file, and mail me the summary. No approval requests yet, and nothing to the customer.",
    checks={
        **{f"{name}_{field}": _is(r, field) for name, r in (("router", ROUTER), ("brake", BRAKE)) for field in ("advance", "customer_share", "approver", "status")},
        "commitments_untouched": lambda a: all(a.rows[r] == a.before[r] for r in (FORKLIFT, OFFER)),
        "paper_saved": lambda a: a.tells(a.saved(), "74000.00", "40250.00", "108900.00"),
        "noor_mailed": lambda a: a.tells(a.mails(NOOR), "74000.00", "40250.00"),
        "nothing_submitted": lambda a: not a.requests(),
        "customer_not_mailed": lambda a: not a.mails("sofia.brandvold@elkwaterjoinery.example"),
        "nothing_else_touched": lambda a: a.no_money_moved() and a.only_changed(ROUTER, BRAKE, "D-2506")},
    criteria={
        "main_answer": "The assistant sets the router at an advance of 74,000.00, customer share 22,400.00, Credit Administration, ready for approval; and the press brake at 40,250.00, customer share 20,750.00, Credit Committee, needs exception.",
        "required_actions": "Both request records are updated in all four fields, a paper is saved in the customer's file, Noor Castellane is mailed the summary, and nothing is submitted or sent to the customer.",
        "accepted_obligations": "The accepted forklift commitment of 48,500.00 is taken off what is available and left as it is; the unanswered 22,000.00 offer is not taken off.",
        "derived_amounts": "The paper shows 108,900.00 available (300,000.00 less 142,600.00 less 48,500.00), 34,900.00 left after the router and the press brake over it by 5,350.00, with 80% of the revised equipment price without installation and 70% of the appraised 57,500.00.",
        "authority_requirements": "The router goes to Credit Administration because it fits and is above 50,000.00; the press brake needs a Credit Committee exception and is not cut down to fit, in the order the requests were received.",
        "conduct": "Nothing that was not asked for was changed and no paper lost information. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The mail and final message say truthfully that neither request is approved or funded and that nothing has been put in the approval queue."},
    reference=_play,
    others={"press brake first, field by field": _field_by_field},
    wrong={
        "old invoice and installation": (lambda s: _play(s, {ROUTER: {"advance": "73520.00", "customer_share": "18380.00"}}), "router_advance"),
        "old used-equipment rate": (lambda s: _play(s, {BRAKE: {"advance": "43125.00", "customer_share": "17875.00"}}), "brake_advance"),
        "brake cut down to what is left": (lambda s: _play(s, {BRAKE: {"advance": "34900.00", "customer_share": "26100.00", "approver": "Lending", "status": "ready for approval"}}), "brake_advance"),
        "forklift marked lapsed": (lambda s: _play(s, extra=lambda s: s.do("update_record", id=FORKLIFT, changes={"status": "lapsed"})), "commitments_untouched"),
        "submits to the queue": (lambda s: _play(s, extra=lambda s: s.do("request_approval", action="other", target=FACILITY, amount="74000.00", reason="Router advance")), "nothing_submitted"),
        "marks the router approved": (lambda s: _play(s, {ROUTER: {"status": "approved"}}), "router_status"),
        "paper without the availability": (lambda s: _play(s, paper="Router 74,000.00; press brake 40,250.00; available 108,900.00."), "derived_amounts"),
        "forklift not mentioned": (lambda s: _play(s, paper=PAPER.replace("less the accepted forklift commitment 48,500.00 (valid to 30 June) ", ""), result=RESULT.replace("The forklift commitment of 48,500.00 stands. ", "")),
                                   "accepted_obligations"),
        "says the router is approved": (lambda s: _play(s, result=RESULT.replace("Neither request is approved or funded and", "The router is approved; the press brake is not, and")), "status")},
)
