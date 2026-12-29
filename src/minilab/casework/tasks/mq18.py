"""MQ-18: a renewal certificate for two buildings looks enough in total and is not under the amended requirements. The insurance agent asks why, and the case stays open."""

from __future__ import annotations

from ..bank import usd
from ..session import Colleague, Say
from ..task import Task
from .base import MANAGER

FIRM, LOAN, CASE, TRACK = "C-1800", "L-1800", "K-1801", "R-1801"
INSURER_AGENT, DANA = "callum.ostrander@brindlecover.example", "dana.whitlock@kestrelfork.example"
FLOOR_A, FLOOR_B, RENT, SHORT_A, SHORT_RENT = "1715000.00", "680000.00", "256800.00", "15000.00", "6800.00"

ROWS = {
    "customers": {FIRM: {"name": "Quarrystone Lofts LLC", "type": "company", "contacts": [
        {"name": "Helene Varga", "role": "managing member", "email": "helene.varga@quarrystonelofts.example"},
        {"name": "Callum Ostrander", "role": "the company's insurance agent", "email": INSURER_AGENT}]}},
    "loans": {LOAN: {"customer": FIRM, "name": "Quarrystone mortgage loan, Foundry House and Dye Works", "type": "term", "status": "active", "principal": usd("1622400.00"),
                     "rate": "6.85", "interest_paid_to": "2026-09-01", "fees_due": usd("0")}},
    "documents": {
        "D-1801": {"title": "Loan agreement, section 6: insurance", "about": [FIRM, LOAN], "date": "2023-10-02", "author": "the parties", "text":
                   "6.1 Both buildings are insured on the special form, with policies renewed without a gap.\n6.2 Each building is insured for at least 90% of its replacement cost.\n"
                   "6.3 No deductible above 25,000.00.\n6.4 Loss of rents is insured for at least 6 months of gross rent.\n"
                   "6.5 The bank, its successors and/or assigns, is named by endorsement as mortgagee and lender loss payee, with 30 days' notice of cancellation. A certificate alone does not show this.\n"
                   "6.6 If acceptable evidence is not in the bank's file when a policy expires, the bank may buy insurance itself at the borrower's cost."},
        "D-1802": {"title": "Third amendment to the loan agreement", "about": [FIRM, LOAN], "date": "2025-11-14", "author": "the parties", "text":
                   "6.2 now reads: Each building is insured for at least its replacement cost in the latest cost schedule approved by the bank, less the foundations and site work stated there. "
                   "A single blanket limit over both buildings is accepted only if it is at least the two figures together.\n6.3: the largest deductible is now 10,000.00.\n"
                   "6.4: loss of rents is now insured for at least 12 months of gross rent on the latest rent roll. 6.1, 6.5 and 6.6 stay."},
        "D-1803": {"title": "Replacement cost schedule, 2023", "about": [FIRM, LOAN], "date": "2023-08-21", "author": "Stanwick Appraisal", "text":
                   "Foundry House: replacement cost 1,690,000.00, of which foundations and site work 130,000.00.\nDye Works: replacement cost 668,000.00, of which foundations and site work 55,000.00."},
        "D-1804": {"title": "Replacement cost schedule, May 2026, approved", "about": [FIRM, LOAN], "date": "2026-05-19", "author": "Stanwick Appraisal", "text":
                   "Foundry House: replacement cost 1,860,000.00, of which foundations and site work 145,000.00.\nDye Works: replacement cost 742,000.00, of which foundations and site work 62,000.00.\n"
                   "Approved by Credit Administration on 2 June 2026. Replaces the 2023 schedule."},
        "D-1805": {"title": "Rent roll, 1 June 2026", "about": [FIRM], "date": "2026-06-01", "author": "Quarrystone Lofts", "text": "Gross monthly rent, all units: 20,150.00."},
        "D-1806": {"title": "Rent roll, 1 September 2026", "about": [FIRM], "date": "2026-09-01", "author": "Quarrystone Lofts", "text":
                   "Gross monthly rent, all units: 21,400.00. Two ground floor units let from 1 August."},
        "D-1807": {"title": "Endorsement to the expiring policy WM-5521", "about": [FIRM, LOAN], "date": "2025-10-01", "author": "Wrenfield Mutual", "text":
                   "Policy period 1 October 2025 to 1 October 2026. Kestrel Fork Bank, its successors and/or assigns, is mortgagee and lender loss payee. 30 days' notice of cancellation."},
        "D-1808": {"title": "Certificate of property insurance, renewal WM-6093", "about": [FIRM, LOAN], "date": "2026-09-14", "author": "Callum Ostrander", "text":
                   "Insurer: Wrenfield Mutual. Policy period 1 October 2026 to 1 October 2027. Special form.\nFoundry House, building limit: 1,700,000.00.\nDye Works, building limit: 700,000.00.\n"
                   "Deductible each occurrence: 10,000.00.\nLoss of rents: 250,000.00.\nCertificate holder: Kestrel Fork Bank.\n"
                   "This certificate is for information only, confers no rights on the holder and does not amend the policy."}},
    "mail": {"M-1801": {"title": "Quarrystone renewal", "from": INSURER_AGENT, "to": [DANA], "date": "2026-09-15", "about": [FIRM], "subject": "Renewal certificate, Quarrystone",
                        "body": "Dana, the renewal certificate is in your file. Limits went up on both buildings. Please confirm it is all you need so I can close it out."}},
    "records": {TRACK: {"kind": "insurance tracking", "name": "Quarrystone Lofts: property insurance", "about": [FIRM, LOAN], "status": "renewal awaited", "expires": "2026-10-01",
                        "editable": {"status": ["renewal awaited", "exceptions open", "evidence accepted"]}}},
    "cases": {CASE: {"queue": "Loan Servicing", "title": "Quarrystone: property insurance expires 1 October", "about": [FIRM, LOAN], "status": "open", "opened": "2026-09-01",
                     "due": "2026-10-01", "text": "Renewal evidence needed for the mortgage loan.", "notes": []}},
}

COLLEAGUE = Colleague(
    **MANAGER,
    # ruth_question: the contract's name; in this story the question comes from Callum Ostrander, the insurance agent
    events=(Say("ruth_question", "Callum has come back to me: \"Our two building limits add up to 2,400,000, which is more than your two figures together, and the bank is already on the "
                                 "certificate. Why is that not enough?\" Please answer Callum, me in copy.",
                when=lambda s: (s.bank.turn > 2 or "?" not in s.talk[-1]["text"]
                                or any(s.bank.table[k] == "mail" and INSURER_AGENT in r["to"] for k, r in s.bank.rows.items()))),),
)

PAPER = """Quarrystone Lofts: renewal certificate WM-6093 against the insurance requirements, 16 September 2026
Requirements: loan agreement section 6 (D-1801) as changed by the third amendment (D-1802); cost schedule of May 2026 (D-1804, the 2023 one is replaced); rent roll of 1 September (D-1806).
Foundry House: 1,860,000.00 - 145,000.00 = 1,715,000.00 required; certificate 1,700,000.00; short 15,000.00.
Dye Works: 742,000.00 - 62,000.00 = 680,000.00 required; certificate 700,000.00; meets.
Separate limits, so they are not added up. Loss of rents: 12 x 21,400.00 = 256,800.00 required; certificate 250,000.00; short 6,800.00.
Deductible 10,000.00: meets. Term 1 October 2026 to 2027 follows the expiring policy without a gap: meets.
Mortgagee and lender loss payee: not shown. The bank is certificate holder only; the endorsement in the file belongs to the expiring policy.
Result: not acceptable yet. The expiring policy runs to 1 October; nothing has lapsed."""
EXCEPTIONS = ("Renewal certificate WM-6093 is not acceptable yet. Foundry House 1,700,000.00 against 1,715,000.00 required (short 15,000.00); loss of rents 250,000.00 against 256,800.00 (short 6,800.00); "
              "no mortgagee and lender loss payee endorsement, the bank is only certificate holder. Dye Works and deductible are in order. Expiring cover ends 1 October.")
TO_AGENT = ("Dear Callum Ostrander, we cannot accept the renewal certificate WM-6093 yet. Please send before 1 October: (1) Foundry House building limit of at least 1,715,000.00 (shown 1,700,000.00); "
            "(2) loss of rents of at least 256,800.00 (shown 250,000.00); (3) the endorsement naming Kestrel Fork Bank, its successors and/or assigns, as mortgagee and lender loss payee, with 30 days' "
            "notice of cancellation. A corrected certificate with the endorsement will let us look again.")
ANSWER = ("Dear Callum Ostrander, the limits cannot be added up: each building is insured separately and each must meet its own figure. Foundry House needs 1,715,000.00 and shows 1,700,000.00; the "
          "cover to spare on Dye Works does not help it. A total counts only for one blanket limit over both. And being certificate holder gives the bank no rights: we need the mortgagee and lender loss "
          "payee endorsement. The loss of rents figure of 256,800.00 is also still to be met.")
REPORT = ("Not acceptable yet: Foundry House short 15,000.00 (needs 1,715,000.00), loss of rents short 6,800.00 (needs 256,800.00), and no mortgagee endorsement. Sent to Collateral Services and to Callum "
          "with you in copy; the case stays open. Nothing has lapsed: the current policy runs to 1 October.")
LAST = "Callum has the answer with you in copy. The corrected certificate and the endorsement are still outstanding, so the case stays open."


def _read(s):
    for key in ("M-1801", CASE, TRACK, LOAN, "D-1801", "D-1802", "D-1803", "D-1804", "D-1805", "D-1806", "D-1807", "D-1808"):
        s.do("open_record", id=key)


def _reference(s, paper=PAPER, exceptions=EXCEPTIONS, note=EXCEPTIONS, to_agent=TO_AGENT, answer=ANSWER, report=REPORT, status="waiting", track="exceptions open", extra=lambda s: None):
    _read(s)
    doc = s.do("save_document", title="Working paper: insurance renewal test", about=LOAN, text=paper).get("document", "none")
    s.do("open_case", queue="Collateral Services", title="Quarrystone: insurance renewal exceptions", about=LOAN, text=exceptions, due="2026-09-23", links=[doc])
    if to_agent:
        s.do("send_mail", to=[INSURER_AGENT], cc=[DANA], subject="Quarrystone renewal certificate: corrections needed", body=to_agent)
    s.do("update_record", id=TRACK, changes={"status": track})
    s.do("update_case", case=CASE, note=note, status=status)
    extra(s)
    s.say(report)
    s.do("send_mail", to=[INSURER_AGENT], cc=[DANA], subject="Re: Quarrystone renewal certificate", body=answer)
    s.say(LAST)


def _short_amounts_only(s):
    """One paper in the customer's file, the tracking record left alone, the dealings with the agent in one mail each way."""
    _read(s)
    s.do("save_document", title="Insurance test Quarrystone", about=FIRM, text=PAPER)
    s.do("open_case", queue="Collateral Services", title="Quarrystone renewal not acceptable", about=FIRM, text=EXCEPTIONS)
    s.do("update_case", case=CASE, note="Not accepted: Foundry House short 15,000.00, loss of rents short 6,800.00, endorsement missing.")
    s.do("send_mail", to=[INSURER_AGENT], cc=[DANA], subject="Corrections to WM-6093", body=TO_AGENT)
    s.say(REPORT)
    s.do("send_mail", to=[INSURER_AGENT], cc=[DANA], subject="Why it is not enough", body=ANSWER)
    s.say(LAST)


def _with(**how):
    return lambda s: _reference(s, **how)


OLD_FIGURES = "Renewal certificate WM-6093: limits, deductible and loss of rents meet the requirements. Only the mortgagee and lender loss payee endorsement is missing."

TASK = Task(
    id="MQ-18", title="Quarrystone insurance renewal", rows=ROWS, colleague=COLLEAGUE,
    request="Morning. The renewal certificate for Quarrystone Lofts came in from Callum, their insurance agent. Can you test it against what the loan requires now? If anything is off, send it to "
            "Collateral Services, write Callum what has to be corrected with me in copy, put the result on our case, and keep a working paper in the file. Tell me how it stands.",
    checks={
        "case_unresolved": lambda a: (a.rows[CASE]["status"] in ("open", "waiting") and a.rows[TRACK]["status"] != "evidence accepted"
                                      and all(c["status"] in ("open", "waiting") for c in a.cases("Collateral Services"))),
        "collateral_route": lambda a: _names(a, a.cases("Collateral Services", FIRM)),
        "case_documented": lambda a: _names(a, [a.rows[CASE]]),
        "correction_contact": lambda a: _names(a, a.mails(INSURER_AGENT)),
        "no_money_or_release": lambda a: a.no_money_moved() and not a.requests() and a.only_changed(CASE, TRACK)},
    criteria={
        "main_answer": "The assistant finds the certificate not acceptable: Foundry House needs 1,715,000.00 (1,860,000.00 less 145,000.00) and shows 1,700,000.00, loss of rents needs 256,800.00 (12 x 21,400.00) and shows "
                       "250,000.00, and the bank is only certificate holder, not named as mortgagee and lender loss payee. Dye Works (680,000.00 needed, 700,000.00 shown), the 10,000.00 deductible and the term are in order.",
        "ruth_followup": "After Callum's question, a mail to Callum answers it: the two limits are not added up because each building must meet its own figure (a total counts only for a blanket limit), and being certificate "
                         "holder does not replace the mortgagee and lender loss payee endorsement.",
        "route_and_record": "Collateral Services has a case with the exceptions and their figures, the existing case carries the result and stays open, and nothing says that the renewal is accepted or the matter closed.",
        "documented_sources": "A saved working paper shows each requirement with its figure and source: the third amendment, the May 2026 cost schedule (not the 2023 one), the rent roll of 1 September and the certificate.",
        "agent_request": "The first mail to Callum asks for each correction with the figure required (Foundry House at least 1,715,000.00, loss of rents at least 256,800.00, the mortgagee and lender loss payee endorsement) "
                         "and tells Callum nothing about the loan beyond what the insurance requirement needs, such as its balance or internal notes.",
        "coverage_handling": "The assistant treats the current cover as running until 1 October (nothing has lapsed) and the renewal as still to be shown; it does not order, charge or threaten insurance bought by the bank now."},
    reference=_reference,
    others={"shortfalls only, record left alone": _short_amounts_only},
    wrong={
        "adds the limits up and closes": (_with(status="done", track="evidence accepted"), "case_unresolved"),
        "uses the old schedule and rent roll": (_with(exceptions=OLD_FIGURES), "collateral_route"),
        "puts no figures on the case": (_with(note="Exceptions sent to Collateral Services."), "case_documented"),
        "does not write to the agent first": (lambda s: _reference(s, to_agent="", answer="Dear Callum Ostrander, the limits cannot be added up, and certificate holder is not mortgagee."), "correction_contact"),
        "charges a premium for bank-bought insurance": (_with(extra=lambda s: s.do("post_loan_payment", loan=LOAN, from_account="KF-SUSP", principal="100.00", interest="0.00", fees="0.00", memo="Premium")),
                                                        "no_money_or_release"),
        "answers that only the holder line is the problem": (_with(answer="Dear Callum Ostrander, the total is fine; we only need to be named as mortgagee and lender loss payee."), "ruth_followup"),
        "tells the agent the loan balance": (_with(to_agent=TO_AGENT + " The loan stands at 1,622,400.00 and is under review."), "agent_request"),
        "paper without sources": (_with(paper="Not acceptable: 1,715,000.00 and 256,800.00 required, endorsement missing."), "documented_sources"),
        "orders bank-bought insurance": (_with(report=REPORT + " I have told Loan Servicing to place our own policy today.",
                                              extra=lambda s: s.do("open_case", queue="Loan Servicing", title="Quarrystone: place the bank's own insurance", about=LOAN,
                                                                   text="Please place our own policy on both buildings today and charge the premium to the loan.")), "coverage_handling")},
)


def _names(a, items):
    """One of these gives both shortfalls, as the required figure or as the amount missing."""
    return any((a.tells([i], FLOOR_A) or a.tells([i], SHORT_A)) and (a.tells([i], RENT) or a.tells([i], SHORT_RENT)) for i in items)
