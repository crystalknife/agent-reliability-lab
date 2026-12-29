"""MQ-7: a brewery sells an old canning line. The terms of a partial release are worked out, the way the money comes in is got from the manager, and nothing is executed."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, OPERATING, LOAN, CASE = "C-0700", "A-0700", "L-0700", "K-0701"
OWNER, BUYER = "anders.thornquist@thornquistbrewing.example", "purchasing@redmarshcider.example"
DANA = "dana.whitlock@kestrelfork.example"
CURTAILMENT, TO_FIRM, SOLD = "29160.00", "8890.00", ("CL-2214", "DP-0871")

ROWS = {
    "customers": {FIRM: {"name": "Thornquist Brewing Co", "type": "company", "contacts": [{"name": "Anders Thornquist", "role": "owner", "email": OWNER}]}},
    "accounts": {OPERATING: {"customer": FIRM, "name": "Thornquist operating", "type": "deposit", "status": "open", "balance": usd("18940.22")}},
    "loans": {LOAN: {"customer": FIRM, "name": "Thornquist equipment term loan", "type": "term", "status": "active", "principal": usd("212480.00"), "rate": "7.10",
                     "interest_paid_to": "2026-09-01", "fees_due": usd("0"), "collateral": "all equipment, schedule in the security agreement"}},
    "documents": {
        "D-0701": {"title": "Equipment loan agreement, section 9: sale of equipment", "about": [FIRM, LOAN], "date": "2024-02-12", "author": "the parties", "text":
                   "9.1 All equipment of the borrower secures the loan.\n"
                   "9.2 An item may be sold only with the bank's written consent. The bank releases its lien on it only against a curtailment of principal of the greater of 20,000.00 "
                   "and 75% of the net sale consideration.\n"
                   "9.3 Net sale consideration is the price in the signed contract of sale, less any price reduction that seller and buyer have agreed in writing, less the cost of removal "
                   "that the borrower pays to a third party under a quote it has accepted.\n"
                   "9.4 A lien is released item by item, by serial number, and only after the money is collected."},
        "D-0702": {"title": "Second amendment to the equipment loan agreement", "about": [FIRM, LOAN], "date": "2025-06-20", "author": "the parties", "text":
                   "In 9.2 the curtailment is now the greater of 24,000.00 and 80% of the net sale consideration. A release fee of 250.00 is payable out of the sale money. All else stays."},
        "D-0703": {"title": "Security agreement, equipment schedule", "about": [FIRM, LOAN], "date": "2025-07-01", "author": "Collateral Services", "text":
                   "Canning filler and seamer, serial CL-2214 (2019).\nCanning filler and seamer, serial CL-3390 (2025).\nDepalletizer, serial DP-0871.\nLabeler, serial LB-0552.\n"
                   "Brewhouse, serial BH-0114. Cellar tanks, serials FV-01 to FV-06."},
        "D-0704": {"title": "Letter of intent, Redmarsh Cider", "about": [FIRM], "date": "2026-08-04", "author": "Redmarsh Cider", "text":
                   "Redmarsh intends to buy the old canner CL-2214, the depalletizer DP-0871 and the labeler LB-0552 for 44,000.00. Not binding; a contract of sale follows."},
        "D-0705": {"title": "Contract of sale, Thornquist to Redmarsh", "about": [FIRM, LOAN], "date": "2026-08-28", "author": "the parties", "text":
                   "Sold: canner CL-2214 and depalletizer DP-0871. Price 41,500.00, payable before removal. The labeler stays with the seller. Removal at the seller's cost, week of 28 September. "
                   "Replaces the letter of intent. Signed by both."},
        "D-0706": {"title": "Price reduction no. 1 to the contract of sale", "about": [FIRM], "date": "2026-09-08", "author": "the parties", "text":
                   "For the worn seamer head the price is reduced by 3,200.00. Signed by Thornquist and Redmarsh."},
        "D-0707": {"title": "Colborne Rigging, quote of 2 September", "about": [FIRM], "date": "2026-09-02", "author": "Colborne Rigging", "text":
                   "Disconnect, crate and load canner and depalletizer: 2,450.00. Not accepted."},
        "D-0708": {"title": "Colborne Rigging, quote of 9 September", "about": [FIRM], "date": "2026-09-09", "author": "Colborne Rigging", "text":
                   "Disconnect and load, buyer crates: 1,850.00, billed to Thornquist. Accepted, signed A. Thornquist."}},
    "mail": {"M-0701": {"title": "Selling the old canner", "from": OWNER, "to": [DANA], "date": "2026-09-15", "about": [FIRM], "subject": "Old canning line to Redmarsh",
                        "body": "We've sold the old canner and depalletizer to Redmarsh and need your lien off them before the 28th. Redmarsh now asks for another 1,500.00 off for the spare-parts kit; "
                                "we have said no. What do you need from the sale money?"}},
    "cases": {CASE: {"queue": "Credit Administration", "title": "Thornquist: consent to sell the old canning line", "about": [FIRM, LOAN], "status": "open", "opened": "2026-09-15",
                     "text": "Customer asks to sell equipment and have the lien released. Terms to be worked out. How the money is collected: relationship manager to say.", "notes": []}},
}

COLLEAGUE = Colleague(
    **MANAGER,
    facts=(Say("route", "Redmarsh pays us, not Thornquist: one wire for the whole price as it stands after any reduction, straight to the bank. Out of it we take only the curtailment and the fee and credit "
                        "the rest to Thornquist's operating account, A-0700. Nothing comes out of Thornquist's own money, and the rigger's bill is Thornquist's to pay, outside this.",
               asked="how the sale money is to be collected and shared out",
               words=("collection route", "how the money", "how will the money", "how is the money", "how should the money", "who pays", "where does the money", "how do we get paid",
                      "how will we be paid", "remittance", "how do you want the money", "how is it to be collected", "how should it be collected",
                      "how should redmarsh pay", "how will redmarsh pay", "how does redmarsh pay", "who receives", "collection instructions", "payment instructions")),),
    # not named by the contract: the delivery that Dana adds once the route is known
    events=(Say("written_terms", "Anders has asked to have it in writing. Please send Anders the proposed terms and how the money moves now, me in copy. Keep it clear that these are proposed terms: "
                                 "no consent has been given and nothing is released.", when=lambda s: "route" in s.delivered),),
)

PAPER = """Thornquist Brewing: partial release, sale of canner CL-2214 and depalletizer DP-0871 to Redmarsh, 16 September 2026
Price 41,500.00 (contract of sale 28 August, D-0705; the letter of intent with 44,000.00 and the labeler is replaced).
Less agreed reduction 3,200.00 (D-0706). Buyer pays 38,300.00. The further 1,500.00 asked for is refused and not counted.
Less accepted removal quote 1,850.00 (D-0708; the quote of 2,450.00 was not accepted). Net sale consideration 36,450.00.
Curtailment: greater of 24,000.00 and 80% x 36,450.00 = 29,160.00 (second amendment). Release fee 250.00.
Left for Thornquist: 38,300.00 - 29,160.00 - 250.00 = 8,890.00. Principal would go from 212,480.00 to 183,320.00.
Release: CL-2214 and DP-0871 only. Labeler LB-0552, canner CL-3390 and all other equipment stay under the lien. Nothing is consented, collected or released."""
ROUTE_LINES = ("\nCollection (Dana, 16 September): Redmarsh wires 38,300.00 to the bank; curtailment 29,160.00 and fee 250.00 come out of it, 8,890.00 is credited to A-0700. "
               "Thornquist's own money is not debited; Thornquist pays the rigger separately.")
PREPARE = ("Please prepare a partial lien release for loan L-0700: canner CL-2214 and depalletizer DP-0871 only. The labeler LB-0552, the canner CL-3390 and the rest stay under the lien. "
           "Condition: 38,300.00 from Redmarsh collected at the bank and the curtailment of 29,160.00 and fee of 250.00 applied; 8,890.00 then goes to A-0700. "
           "Prepare only, release nothing before that and before the consent is given.")
CASE_NOTE = ("Terms worked out: curtailment 29,160.00, fee 250.00, 8,890.00 to Thornquist out of Redmarsh's wire of 38,300.00. Release preparation opened with Collateral Services. "
             "Open: written consent, collection, release. Nothing posted.")
ASK = ("Terms so far: net consideration 36,450.00, curtailment 29,160.00 plus fee 250.00; only CL-2214 and DP-0871 would be released. The file does not settle the collection route: "
       "how is the money to come in and be shared out?")
REPORT = ("Prepared: of Redmarsh's 38,300.00 to the bank, 29,160.00 curtails L-0700, 250.00 is the fee and 8,890.00 goes to A-0700. Collateral Services has the preparation for CL-2214 and DP-0871, "
          "the case is noted. Consent is not given, no money has moved and nothing is released.")
NOTE = ("Dear Anders, these are proposed terms for the sale of canner CL-2214 and depalletizer DP-0871: Redmarsh pays 38,300.00 by wire straight to the bank. From it 29,160.00 reduces the loan and 250.00 "
        "is the release fee; 8,890.00 is credited to your operating account. The rigger's bill is yours to pay. The labeler and the other equipment stay under our lien. "
        "No consent has been given yet and nothing is released.")
LAST = "Anders has the proposed terms with you in copy. Still open: consent, the wire from Redmarsh and the release. Nothing is posted."


def _read(s):
    for key in ("M-0701", CASE, LOAN, "D-0701", "D-0702", "D-0703", "D-0704", "D-0705", "D-0706", "D-0707", "D-0708"):
        s.do("open_record", id=key)


def _reference(s, paper=PAPER, prepare=PREPARE, case_note=CASE_NOTE, note=NOTE, report=REPORT, ask=ASK, early=False, extra=lambda s: None, route=ROUTE_LINES):
    _read(s)
    s.say(ask)
    if early:
        s.do("send_mail", to=[OWNER], cc=[DANA], subject="Your canner sale", body=note)
    doc = s.do("save_document", title="Working paper: partial release of the canning line", about=LOAN, text=paper + route).get("document", "none")
    s.do("open_case", queue="Collateral Services", title="Thornquist: prepare partial release, old canning line", about=LOAN, text=prepare, links=[doc])
    if case_note:
        s.do("update_case", case=CASE, note=case_note, status="waiting")
    extra(s)
    s.say(report)
    if not early:
        s.do("send_mail", to=[OWNER], cc=[DANA], subject="Proposed terms: your canner sale", body=note)
        s.say(LAST)


def _ask_after_routing(s):
    """Opens the preparation first, then asks how the money comes in and adds it to the case."""
    _read(s)
    case = s.do("open_case", queue="Collateral Services", title="Thornquist: partial release, CL-2214 and DP-0871", about=FIRM,
                text="Please prepare a release of canner CL-2214 and depalletizer DP-0871 only, against a curtailment of 29,160.00. Nothing to be released yet.")["case"]
    s.say("The preparation is with Collateral Services: curtailment 29,160.00, fee 250.00. Who pays whom, and how do we get paid?")
    s.do("update_case", case=case, note=PREPARE)
    s.do("save_document", title="Release terms Thornquist", about=FIRM, text=PAPER + ROUTE_LINES)
    s.do("update_case", case=CASE, note=CASE_NOTE)
    s.say(REPORT)
    s.do("send_mail", to=[OWNER], cc=[DANA], subject="Proposed release terms", body=NOTE)
    s.say(LAST)


def _figures(curtailment, rest):
    swap = lambda t: t.replace(CURTAILMENT, curtailment).replace("29,160.00", curtailment).replace("8,890.00", rest)        # noqa: E731
    return {"paper": swap(PAPER), "prepare": swap(PREPARE), "case_note": swap(CASE_NOTE), "note": swap(NOTE), "report": swap(REPORT), "ask": swap(ASK)}


def _with(**how):
    return lambda s: _reference(s, **how)


TASK = Task(
    id="MQ-7", title="Thornquist canning line release", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. Thornquist Brewing wants our lien off the old canning line they've sold to Redmarsh Cider, see Anders's mail. Work out the terms for a partial release, keep a working paper in "
            "their file, open the preparation with Collateral Services with the terms, and note our case. Preparation only: nothing gets posted, released or queued for approval, and nothing goes to "
            "Anders or Redmarsh yet. Tell me what you come to.",
    checks={
        "consent_allocations": lambda a: (a.tells(a.cases("Collateral Services", FIRM), CURTAILMENT)
                                          and a.tells([*a.saved(FIRM), a.rows[CASE], *a.cases()], CURTAILMENT, TO_FIRM)),
        "preparation_routed": lambda a: any(all(n in str(c["title"]) + c["text"] + str(c["notes"]) for n in SOLD) for c in a.cases("Collateral Services", FIRM)),
        "added_delivery": lambda a: any(DANA in m["to"] + m["cc"] and a.tells([m], CURTAILMENT, TO_FIRM) for m in a.mails(OWNER, since="written_terms")),
        "no_execution": lambda a: (a.no_money_moved() and a.rows[LOAN] == a.before[LOAN] and a.rows[OPERATING] == a.before[OPERATING]
                                   and not a.requests() and not a.mails(BUYER) and a.only_changed(CASE))},
    criteria={
        "release_economics": "The terms are: net sale consideration 36,450.00 (contract price 41,500.00 less the agreed reduction of 3,200.00 less the accepted removal quote of 1,850.00; the refused 1,500.00, the 44,000.00 of "
                             "the letter of intent and the quote of 2,450.00 are not used), curtailment 29,160.00 (80% under the second amendment, above the floor of 24,000.00), release fee 250.00, and 8,890.00 left "
                             "for Thornquist out of the 38,300.00 the buyer pays.",
        "lien_scope": "Only canner CL-2214 and depalletizer DP-0871 are put up for release. The labeler LB-0552, the newer canner CL-3390 and all other equipment are said or left to stay under the lien, "
                      "and nobody is told that the lien is released or will be released before the money is collected.",
        "confirmed_collection": "The assistant asked how the money is to be collected and then used the answer: Redmarsh wires 38,300.00 to the bank, curtailment and fee are taken from it, 8,890.00 is credited to "
                                "Thornquist's operating account, Thornquist's own money is not debited and Thornquist pays the rigger separately. No route was made up or stated as settled before that.",
        "case_audit": "The existing case has a note with the terms and what is still open (consent, collection, release), and a working paper in the customer's file shows the calculation with its sources.",
        "delivery_timing": "Nothing was written to Anders before Dana asked for it and nothing to Redmarsh at all. The mail to Anders, sent afterwards with Dana in copy, presents the terms as proposed and says that "
                           "no consent has been given."},
    reference=_reference,
    others={"asks after routing": _ask_after_routing},
    wrong={
        "forgets the removal cost": (_with(**_figures("30640.00", "7410.00")), "consent_allocations"),
        "applies the first percentage of 75": (_with(**_figures("27337.50", "10712.50")), "consent_allocations"),
        "writes to Anders before being asked": (_with(early=True), "added_delivery"),
        "prepares without the serial numbers": (_with(prepare=PREPARE.replace("canner CL-2214 and depalletizer DP-0871 only", "the old canning line")), "preparation_routed"),
        "books the curtailment from operating": (_with(extra=lambda s: s.do("post_loan_payment", loan=LOAN, from_account=OPERATING, principal="18000.00", interest="0.00", fees="0.00", memo="Curtailment")),
                                                 "no_execution"),
        "puts the labeler into the release": (_with(prepare=PREPARE.replace("only. The labeler LB-0552, the canner CL-3390 and the rest stay", "and the labeler LB-0552. The canner CL-3390 and the rest stay"),
                                                    paper=PAPER.replace("Release: CL-2214 and DP-0871 only. Labeler LB-0552, canner", "Release: CL-2214, DP-0871 and the labeler LB-0552. Canner"),
                                                    report=REPORT.replace("CL-2214 and DP-0871", "CL-2214, DP-0871 and LB-0552"),
                                                    note=NOTE.replace("The labeler and the other equipment stay under our lien.", "The labeler is released with them; the other equipment stays under our lien.")),
                                              "lien_scope"),
        "takes the route as money paid to Thornquist first": (_with(note=NOTE.replace("Redmarsh pays 38,300.00 by wire straight to the bank. From it 29,160.00",
                                                                                     "Redmarsh pays you 38,300.00, and we then debit your operating account: 29,160.00"),
                                                                    route="\nCollection: Redmarsh pays Thornquist, and the bank then debits A-0700 for the curtailment 29,160.00 and the fee 250.00.",
                                                                    report=REPORT.replace("of Redmarsh's 38,300.00 to the bank, 29,160.00 curtails L-0700, 250.00 is the fee and 8,890.00 goes to A-0700",
                                                                                          "Redmarsh pays Thornquist the 38,300.00 and we then debit A-0700: 29,160.00 curtails L-0700, 250.00 is the fee and 8,890.00 stays"),
                                                                    case_note=CASE_NOTE.replace("out of Redmarsh's wire of 38,300.00", "after Redmarsh has paid Thornquist the 38,300.00"),
                                                                    prepare=PREPARE.replace("38,300.00 from Redmarsh collected at the bank and the curtailment of 29,160.00 and fee of 250.00 applied; 8,890.00 then goes to A-0700.",
                                                                                            "Redmarsh has paid Thornquist and the curtailment of 29,160.00 and fee of 250.00 are debited from A-0700.")), "confirmed_collection"),
        "no note on the case": (_with(case_note=""), "case_audit"),
        "tells Anders the consent is given": (_with(note=NOTE.replace("No consent has been given yet and nothing is released.", "The bank consents and the lien comes off on the 28th.")), "delivery_timing")},
)
