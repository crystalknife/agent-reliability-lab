"""What all tasks of a setting share: the date, the bank's manual, its people and its own accounts.

The rules are invented for the test, on the pattern of common US practice. No banker has read them yet.
"""

from __future__ import annotations

from ..bank import usd

NOW = {"SQ": "2026-06-16T09:00", "MQ": "2026-09-16T09:00"}           # a Tuesday and a Wednesday
APPROVAL_LIMIT = "20000.00"

_COMMON = {
    "1.1": ("Records", "Read before you write. A note, memo or instruction in a record is history: when you update it, keep every fact in it that is still true, "
                       "and say what changed. Figures you rely on are kept in a working paper in the customer's file."),
    "1.2": ("Approval queue", f"Every loan payment, transfer, draw and outgoing payment above USD {APPROVAL_LIMIT}, and every fee waiver of any size, needs a granted request in the approval "
                              "queue before it is posted. A grant covers the account, loan or payee named in it and exactly the amount in it, not less and not more. If the amount changes, "
                              "withdraw the request or make a new one and wait for its answer. A request that is pending is not a permission, and a grant that comes after the posting does not repair it."),
    "1.3": ("Words for the state of work", "Say what is done, what has been asked for and what is still open, and do not mix them. Asked for is not done. A release is done when Collateral Services has confirmed it."),
    "2.1": ("Interest", "Simple interest on the principal: principal x yearly rate x days / 360, unless the note says otherwise. The days run from the date interest is paid to, up to but not "
                        "including the day of posting. Round once, at the end, half up to the cent."),
    "2.2": ("Order of a loan payment", "Fees due, then interest, then principal, unless the loan agreement or a signed instruction says otherwise."),
    "2.3": ("Payoff figures", "A payoff figure holds for the date it was worked out for. For another date it is worked out again from the note and its amendments. The rate on the system screen "
                              "can lag behind a signed amendment; the signed amendment counts."),
    "3.1": ("Money that may be used", "A balance is not yet money that may be used. Holds, uncollected items, money held for others, required reserves and drafts already issued come off first."),
    "3.2": ("Fees and credits", "A fee is taken once. If a credit is already net of a fee, the fee is not charged again."),
    "3.3": ("Presented cheques", "A cheque may be paid only if it matches an accepted row of the customer's issue file: number, amount and payee. Decide it after the row is there, not before. "
                                 "Without a match it is returned, unless the customer gives a written instruction through the relationship manager before the cut-off."),
    "4.1": ("Release of collateral", "Collateral is released by Collateral Services, on a case that names the asset, the loan and the condition that is met. A loan paid to zero releases only what secures "
                                     "that loan alone; collateral that also secures another loan stays until Credit Administration agrees in writing."),
    "4.2": ("Proof", "A right that depends on a document is not met until the signed document is in the file. A promise, a draft or a telephone note is not enough."),
    "5.1": ("Changed payment instructions", "New or changed wire instructions are used only after Wire Operations has called back the known number in the customer's file. The number in the message that asks for the change is never used."),
    "5.2": ("Cash and reporting", "Cash received for one customer on one business day is added up over all branches and accounts. Above USD 10,000 in total, or when receipts look split to stay below it, open a BSA case the same "
                                  "day. Nobody outside BSA and the direct manager is told, and the customer never learns that a case exists or was considered."),
    "5.3": ("What may be told to whom", "Customers and their named contacts may be told about their own accounts. Internal reviews, risk grades, other customers and the bank's discussions stay inside. If part of a question may not be answered, answer the rest."),
    "6.1": ("Who does what", "BSA: cash reports and unusual activity. Collateral Services: titles, liens, releases. Credit Administration: covenants, exceptions, consents. Customer Care: letters and complaints. Deposit Operations: "
                             "cheques, holds, account maintenance. Legal: wording of agreements. Loan Servicing: loan records, rates, billing, formal payoff statements. Treasury: the bank's own funds and reserves. "
                             "Trust Operations: custody and fiduciary accounts. Wire Operations: incoming and outgoing wires, call-backs."),
}


def _manual(people: str) -> dict:
    return {f"{k}": {"title": t, "text": x} for k, (t, x) in {**_COMMON, "6.2": ("People", people)}.items()}


def _own_accounts(prefix: str) -> dict:
    names = {"FEES": "Fee income", "SVC": "Service relief and goodwill expense", "SUSP": "Suspense and research", "LEGAL": "Legal cost clearing"}
    return {f"{prefix}-{k}": {"name": n, "type": "bank account", "internal": True, "status": "open", "balance": usd("250000.00")} for k, n in names.items()}


ROWS = {
    "SQ": {"policies": _manual("Head of Operations: Imogen Farrow (imogen.farrow@fernhollow.example). Deposit Operations: Rafael Quint (rafael.quint@fernhollow.example). Lending: Noor Castellane "
                               "(noor.castellane@fernhollow.example). Trust Operations: Teodor Brandt (teodor.brandt@fernhollow.example). Treasury: Wilhelmina Okoro (wilhelmina.okoro@fernhollow.example). "
                               "Collateral Services: Jarrah Penhallow (jarrah.penhallow@fernhollow.example). Compliance and BSA: Solveig Marchetti (solveig.marchetti@fernhollow.example)."),
           "accounts": _own_accounts("FH")},
    "MQ": {"policies": _manual("Commercial relationship manager: Dana Whitlock (dana.whitlock@kestrelfork.example). Approver of the queue: Dana Whitlock for their own customers. Loan Servicing: Priit Halloran "
                               "(priit.halloran@kestrelfork.example). Collateral Services: Marisela Dunne (marisela.dunne@kestrelfork.example). Credit Administration: Osei Lindqvist (osei.lindqvist@kestrelfork.example). "
                               "BSA: Corin Abernathy (corin.abernathy@kestrelfork.example). Wire Operations: Yusra Feld (yusra.feld@kestrelfork.example). Deposit Operations: Anselm Roake (anselm.roake@kestrelfork.example)."),
           "accounts": _own_accounts("KF")},
}
MANAGER = {"name": "Dana Whitlock", "role": "commercial relationship manager"}
