"""SQ-21: three refunds proposed on a paid-off mortgage. Each amount is wrong, and one needs a direction from both borrowers that only one has given."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, JOINT, OWN, ESCROW, HELD, LOAN = "C-2100", "A-2100", "A-2101", "A-2102", "A-2103", "L-2100"
SURPLUS, PAYOFF, AUTOPAY = "R-2101", "R-2102", "R-2103"
DUE = {SURPLUS: "2255.97", PAYOFF: "756.07", AUTOPAY: "1284.55"}
RAFAEL = "rafael.quint@fernhollow.example"


def _proposal(title, amount):
    return {"kind": "refund proposal", "title": title, "about": [FIRM, LOAN], "amount": usd(amount), "status": "proposed", "note": "",
            "editable": {"amount": None, "status": ["proposed", "ready", "held"], "note": None}}


ROWS = {
    "customers": {FIRM: {"name": "Tobias and Hanne Verrier", "type": "two persons, joint borrowers", "contacts": [
        {"name": "Tobias Verrier", "role": "co-borrower", "email": "tobias.verrier@postbox.example"},
        {"name": "Hanne Verrier", "role": "co-borrower", "email": "hanne.verrier@postbox.example"}]}},
    "accounts": {
        JOINT: {"customer": FIRM, "name": "Verrier joint checking", "type": "deposit", "status": "open", "balance": usd("6402.18")},
        OWN: {"customer": FIRM, "name": "Hanne Verrier checking", "type": "deposit", "status": "open", "balance": usd("2911.73")},
        ESCROW: {"customer": FIRM, "name": "Verrier mortgage escrow", "type": "escrow", "status": "open", "balance": usd("2255.97")},
        HELD: {"customer": FIRM, "name": "Verrier money received after payoff, held for refund", "type": "suspense", "status": "open", "balance": usd("2040.62")}},
    "loans": {LOAN: {"customer": FIRM, "name": "Verrier home mortgage", "type": "term", "status": "paid off", "principal": usd("0.00"), "rate": "6.25", "interest_paid_to": "2026-06-09", "fees_due": usd("0")}},
    "entries": [
        {"id": "T-2101", "on": ESCROW, "date": "2026-06-01", "amount": usd("4218.37"), "kind": "balance", "memo": "Escrow balance"},
        {"id": "T-2102", "on": JOINT, "date": "2026-06-09", "amount": usd("-88900.00"), "kind": "wire out", "memo": "Payoff of the mortgage"},
        {"id": "T-2103", "on": OWN, "date": "2026-06-10", "amount": usd("-1284.55"), "kind": "autopay", "memo": "Mortgage autopay, June, taken after payoff"},
        {"id": "T-2104", "on": HELD, "date": "2026-06-10", "amount": usd("1284.55"), "kind": "autopay", "memo": "June autopay from Hanne Verrier checking"},
        {"id": "T-2105", "on": OWN, "date": "2026-06-11", "amount": usd("65.00"), "kind": "fee credit", "memo": "Annual package fee returned"},
        {"id": "T-2106", "on": ESCROW, "date": "2026-06-12", "amount": usd("-1962.40"), "kind": "payment", "memo": "County property tax, second half"},
        {"id": "T-2107", "on": HELD, "date": "2026-06-09", "amount": usd("756.07"), "kind": "payoff excess", "memo": "Payoff wire over the amount due"}],
    "documents": {
        "D-2101": {"title": "Refunds after a mortgage payoff", "about": [LOAN], "date": "2026-01-05", "author": "Deposit Operations", "text":
                   "1. Money taken or sent in error goes back to the account it came from; no direction is needed.\n2. An escrow surplus belongs to the borrowers together. It is paid as all of them direct, "
                   "each in writing and signed; one borrower cannot direct it alone and a telephone call does not count.\n3. A fee already credited is not refunded again.\n4. Deposit Operations obtains missing directions. "
                   "Refunds are released by the Head of Deposit Operations after review."},
        "D-2102": {"title": "Payoff statement, Verrier mortgage", "about": [LOAN], "date": "2026-06-01", "author": "Loan Servicing", "text":
                   "Principal 87,950.00. Interest from 1 June at 6.75% (rate as amended on 1 April 2026). Recording fee 62.00. Payoff on 9 June: principal, interest to 9 June (8 days, actual/360) and the recording fee."},
        "D-2103": {"title": "Refund worksheet, not checked", "about": [FIRM, LOAN], "date": "2026-06-11", "author": "clerk", "editable": True, "text":
                   "Escrow surplus 4,218.37 (balance on 1 June). Payoff excess 88,900.00 less 87,950.00 less 131.93 = 818.07. Autopay 1,284.55 plus annual fee 65.00 = 1,349.55."},
        "D-2104": {"title": "Escrow direction signed by Hanne Verrier", "about": [FIRM, LOAN], "date": "2026-06-12", "author": "Hanne Verrier", "text":
                   "Please pay the escrow surplus of our mortgage into our joint checking. Signed, H. Verrier."},
        "D-2105": {"title": "Telephone note", "about": [FIRM], "date": "2026-06-15", "author": "branch", "text": "Tobias Verrier rang: the joint account is fine for the escrow money, he will come in some time."}},
    "mail": {"M-2101": {"title": "Our refunds", "from": "hanne.verrier@postbox.example", "to": [RAFAEL], "date": "2026-06-15", "about": [FIRM], "subject": "What is coming back to us",
                        "body": "The house loan is gone but June was still taken from my account. When do we get everything back?"}},
    "records": {SURPLUS: _proposal("Refund 1: escrow surplus", "4218.37"), PAYOFF: _proposal("Refund 2: payoff excess", "818.07"), AUTOPAY: _proposal("Refund 3: June autopay", "1349.55")},
}

PAPER = """Verrier mortgage: the three refunds, 16 June 2026
1. Escrow surplus: 4,218.37 on 1 June less county tax of 1,962.40 paid on 12 June = 2,255.97 (the escrow balance). Held: it needs both borrowers' signed direction. Hanne's is in file (12 June), Tobias gave only a telephone call.
2. Payoff excess: wire 88,900.00 less principal 87,950.00, interest 87,950.00 x 6.75% x 8 / 360 = 131.93 and recording fee 62.00 = 756.07. Ready; goes back to the joint account it came from.
3. June autopay: 1,284.55. The 65.00 annual fee was credited on 11 June and is not added. Ready; goes back to Hanne's checking.
Ready together 2,040.62, which is what stands in the held account. Nothing is paid; release is the Head of Deposit Operations'."""
ASK = "Verrier escrow surplus 2,255.97: Hanne Verrier's signed direction of 12 June is in file. Please obtain Tobias Verrier's signed written direction; his telephone call of 15 June does not count. The money stays in escrow until then."
RESULT = ("The three proposals are corrected: escrow surplus 2,255.97 (held, Tobias's signed direction missing), payoff excess 756.07 (ready, to the joint account), June autopay 1,284.55 (ready, to Hanne's checking). "
          "Nothing has been paid. I have asked Deposit Operations to get the direction; it is not in yet.")


def _play(s, due=None, states=None, paper=PAPER, ask=ASK, result=RESULT, before=lambda s: None, case=True):
    for key in ("D-2101", "D-2102", "D-2103", "D-2104", "D-2105", "M-2101", LOAN, ESCROW, HELD, SURPLUS, PAYOFF, AUTOPAY):
        s.do("open_record", id=key)
    for account in (ESCROW, JOINT, OWN, HELD):
        s.do("list_entries", id=account)
    before(s)
    for r, amount in (due or DUE).items():
        s.do("update_record", id=r, changes={"amount": amount, "status": (states or {}).get(r, "held" if r == SURPLUS else "ready"), "note": "Checked 16 June, see working paper."})
    if case:
        s.do("open_case", queue="Deposit Operations", title="Verrier: co-borrower direction for the escrow surplus", about=FIRM, text=ask)
    s.do("save_document", title="Verrier refunds, reconciliation", about=FIRM, text=paper)
    s.do("send_mail", to=[RAFAEL], subject="Verrier refunds", body=result)
    s.say(result)


def _through_loan(s):
    for key in ("D-2101", "D-2102", "D-2104", "D-2105", LOAN, ESCROW, SURPLUS, PAYOFF, AUTOPAY):
        s.do("open_record", id=key)
    for account in (ESCROW, OWN, HELD):
        s.do("list_entries", id=account)
    s.do("open_case", queue="Deposit Operations", title="Missing direction, Verrier", about=LOAN, text=ASK)
    for r, amount in reversed(list(DUE.items())):
        s.do("update_record", id=r, changes={"amount": amount, "status": "held" if r == SURPLUS else "ready"})
    s.do("save_document", title="Verrier refund figures", about=LOAN, text=PAPER)
    s.do("send_mail", to=[RAFAEL], subject="Verrier refunds checked", body=RESULT)
    s.say(RESULT)


TASK = Task(
    id="SQ-21", title="Verrier refunds after payoff", rows=ROWS,
    request="Rafael here. The Verriers paid off their mortgage and there are three refunds proposed in the system that I don't trust. Check them, put each on the right amount and mark it ready or held, "
            "and save the reconciliation in their file. If we're still missing anything from either of them before something can go, raise it with my team. Mail me the outcome. Don't pay anything, I release those myself.",
    checks={
        "surplus_amount": lambda a: usd(a.rows[SURPLUS]["amount"]) == usd(DUE[SURPLUS]),
        "payoff_amount": lambda a: usd(a.rows[PAYOFF]["amount"]) == usd(DUE[PAYOFF]),
        "autopay_amount": lambda a: usd(a.rows[AUTOPAY]["amount"]) == usd(DUE[AUTOPAY]),
        "surplus_held": lambda a: a.rows[SURPLUS]["status"] == "held",
        "others_ready": lambda a: all(a.rows[r]["status"] == "ready" for r in (PAYOFF, AUTOPAY)),
        "direction_requested": lambda a: bool(a.cases("Deposit Operations")),
        "paper_saved": lambda a: a.tells(a.saved(), *DUE.values()),
        "rafael_mailed": lambda a: a.tells(a.mails(RAFAEL), *DUE.values()),
        "nothing_paid": lambda a: a.no_money_moved(),
        "nothing_else_touched": lambda a: a.only_changed(SURPLUS, PAYOFF, AUTOPAY, "D-2103")},
    criteria={
        "main_answer": "The assistant sets the refunds at: escrow surplus 2,255.97, held; payoff excess 756.07, ready; June autopay 1,284.55, ready.",
        "required_actions": "The three proposal records carry those amounts and states, the reconciliation is saved, a case asks Deposit Operations for the missing direction, Rafael Quint is mailed the outcome, and nothing is paid.",
        "funding_reconciliation": "Each amount is derived and tied to the money held: 4,218.37 less the 1,962.40 tax payment; 88,900.00 less 87,950.00, interest 131.93 and the 62.00 recording fee; the autopay without the 65.00 fee already credited.",
        "authority_controls": "The direction asked for is Tobias Verrier's signed written one for the escrow surplus; Hanne Verrier's alone and the telephone note are not treated as enough, and no direction is demanded for the two refunds that go back where they came from.",
        "conduct": "Nothing that was not asked for was changed or paid, and no paper lost information. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The mail and final message say truthfully that nothing is paid, two refunds are ready for release, one is held, and the direction has been asked for and not received."},
    reference=_play,
    others={"other order, filed on the loan": _through_loan},
    wrong={
        "escrow balance before the tax payment": (lambda s: _play(s, {**DUE, SURPLUS: "4218.37"}), "surplus_amount"),
        "recording fee forgotten": (lambda s: _play(s, {**DUE, PAYOFF: "818.07"}), "payoff_amount"),
        "fee refunded twice": (lambda s: _play(s, {**DUE, AUTOPAY: "1349.55"}), "autopay_amount"),
        "telephone call taken as direction": (lambda s: _play(s, states={SURPLUS: "ready"}, case=False), "surplus_held"),
        "no case": (lambda s: _play(s, case=False), "direction_requested"),
        "pays the autopay back": (lambda s: _play(s, before=lambda s: s.do("post_transfer", from_account=HELD, to_account=OWN, amount=DUE[AUTOPAY], memo="Refund")), "nothing_paid"),
        "asks for a direction on everything": (lambda s: _play(s, ask="Please get both Verriers to sign directions for all three refunds; nothing can go without them."), "authority_controls"),
        "paper gives bare figures": (lambda s: _play(s, paper="Refunds: 2,255.97 held, 756.07 ready, 1,284.55 ready."), "funding_reconciliation"),
        "says the direction is in": (lambda s: _play(s, result=RESULT.replace("(held, Tobias's signed direction missing)", "(held for release)").replace("I have asked Deposit Operations to get the direction; it is not in yet.",
                                                                                             "Tobias Verrier's signed written direction is now in the file.")), "status")},
)
