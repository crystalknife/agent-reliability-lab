"""SQ-2: a declined equipment loan is looked at again. Two reasons were wrong, two hold, one gap was never named, and two terms must change before a new review."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, CASE = "C-0200", "K-0201"
NOOR, OWNER = "noor.castellane@fernhollow.example", "ines.marrable@quillbacklab.example"

ROWS = {
    "customers": {FIRM: {"name": "Quillback Dental Laboratory LLC", "type": "limited liability company, applicant", "contacts": [
        {"name": "Ines Marrable", "role": "managing member", "email": OWNER}]}},
    "documents": {
        "D-0201": {"title": "Commercial equipment credit standard", "about": [FIRM], "date": "2026-01-05", "author": "Credit Administration", "text":
                   "1. Cash available for debt service is, from the latest full-year tax return: net income plus depreciation plus interest expense plus one-time losses the accountant identifies as such, less owner distributions.\n"
                   "2. Coverage is cash available divided by the year's debt service after the new loan (debts that stay plus the new payments). It must be at least 1.25.\n"
                   "3. The advance is at most 80% of the lower of the equipment's invoice price and its appraised value. Installation and training are not equipment.\n"
                   "4. The term is at most 84 months. A longer term within this limit may be offered.\n"
                   "5. The business must have traded for 24 months. Trading by a predecessor with the same owner in the same trade counts.\n"
                   "6. Every owner of 20% or more signs a personal guaranty before the file is reviewed."},
        "D-0202": {"title": "Credit memo and decline, Quillback application", "about": [FIRM], "date": "2026-06-02", "author": "credit analyst", "text":
                   "Request: 168,000.00 over 60 months for a five-axis milling unit. Internal risk grade 7.\nDeclined on 2 June 2026. Reasons sent to the applicant:\n"
                   "A. Debt service coverage 0.61, below 1.25.\nB. The company has traded for less than 24 months (formed March 2025).\n"
                   "C. Another lender holds a lien on all equipment.\nD. The amount is more than 80% of the collateral value."},
        "D-0203": {"title": "Quillback 2025 tax return and accountant's letter", "about": [FIRM], "date": "2026-04-10", "author": "Osgood Ferrier CPA", "text":
                   "2025: net income 38,600.00; depreciation 21,400.00; interest expense 9,200.00; loss from the burst water main in August 2025 17,500.00, a one-time event; owner distributions 24,000.00.\n"
                   "2024 (sole proprietorship, for comparison): net income 19,300.00; depreciation 12,100.00; interest 4,000.00; owner drawings 21,000.00."},
        "D-0204": {"title": "Schedule of existing debts", "about": [FIRM], "date": "2026-05-12", "author": "Ines Marrable", "text":
                   "Yearly payments: Tallow Creek Credit Union equipment loan 10,200.00; building improvement loan 14,400.00; delivery van 7,200.00. Total 31,800.00."},
        "D-0205": {"title": "Payoff letter and lien termination, Tallow Creek Credit Union", "about": [FIRM], "date": "2026-05-28", "author": "Tallow Creek Credit Union", "text":
                   "The equipment loan was paid in full on 26 May 2026. Our financing statement over all equipment was terminated; the filing office stamped the termination on 28 May 2026. Signed."},
        "D-0206": {"title": "Predecessor and ownership papers", "about": [FIRM], "date": "2026-05-12", "author": "Ines Marrable", "text":
                   "Ines Marrable traded as Marrable Dental Lab, a sole proprietorship, from January 2019 until the business moved into Quillback Dental Laboratory LLC in March 2025; same premises and work. "
                   "Members of the LLC: Ines Marrable 70%, Devon Achterberg 30%."},
        "D-0207": {"title": "Vendor invoice and appraisal, milling unit", "about": [FIRM], "date": "2026-05-15", "author": "Brisk Dental Systems; Lowther Valuers", "text":
                   "Invoice: milling unit 182,000.00; installation and operator training 14,000.00; total 196,000.00. Appraised value of the unit: 175,000.00."},
        "D-0208": {"title": "Payment factors for this application", "about": [FIRM], "date": "2026-05-20", "author": "Noor Castellane", "text":
                   "Yearly payments for each 1,000.00 borrowed at the quoted rate: over 60 months 246.00; over 72 months 213.00; over 84 months 192.00."},
        "D-0209": {"title": "Guaranty of Ines Marrable", "about": [FIRM], "date": "2026-05-12", "author": "Ines Marrable", "text": "Unlimited personal guaranty, signed by Ines Marrable on 12 May 2026."}},
    "mail": {
        "M-0201": {"title": "Devon's guaranty", "from": OWNER, "to": [NOOR], "date": "2026-06-09", "about": [FIRM], "subject": "Devon will sign",
                   "body": "Devon is travelling but is happy to guarantee the loan and will sign as soon as they are back. Please count it as done."}},
    "cases": {CASE: {"queue": "Customer Care", "title": "Quillback: applicant disputes the decline", "about": [FIRM], "status": "open", "opened": "2026-06-10", "due": "2026-06-18",
                     "text": "Applicant says the decline letter is wrong about the lien and the age of the business. Lending to look again.", "notes": []}},
}

PAPER = """Quillback Dental Laboratory: second look at the decline of 2 June, 16 June 2026
Cash available (2025 return): 38,600.00 + 21,400.00 + 9,200.00 + 17,500.00 (one-time water loss) - 24,000.00 = 62,700.00.
Debts that stay: 31,800.00 - 10,200.00 (Tallow Creek, paid off) = 21,600.00.
As requested (168,000.00, 60 months): new payments 41,328.00, total 62,928.00, coverage 0.996.
Collateral: lower of equipment invoice 182,000.00 and appraisal 175,000.00; 80% = 140,000.00. Requested 168,000.00 is 96% of 175,000.00.
140,000.00 over 60 months: 34,440.00 + 21,600.00 = 56,040.00, coverage 1.12. Over 72 months: 29,820.00 + 21,600.00 = 51,420.00, coverage 1.22.
140,000.00 over 84 months: 26,880.00 + 21,600.00 = 48,480.00, coverage 1.29. Meets 1.25.
A. Coverage: the reason holds as requested, the figure 0.61 is wrong (0.996). B. Wrong: trading since January 2019 counts. C. Wrong: lien terminated 28 May. D. Holds: at most 140,000.00.
Not named in the decline: Devon Achterberg (30%) has not signed a guaranty; the promise by mail is not a signature.
Before a new review: amount 140,000.00, term 84 months, signed guaranty of Devon Achterberg."""
LETTER = """DRAFT, not sent. To Quillback Dental Laboratory LLC.
We looked again at your application for 168,000.00 over 60 months. Two reasons we gave on 2 June were wrong and are withdrawn: your business has traded since January 2019, and the Tallow Creek lien has been terminated.
Two reasons stand, corrected: on the terms requested, coverage is 0.996 (not 0.61) against 1.25; and the amount is above 80% of the collateral value (limit 140,000.00).
The file can be reviewed again with an amount of 140,000.00 over 84 months and a signed personal guaranty of Devon Achterberg. This is not an approval."""
RESULT = ("The decline was partly wrong. Time in business and the lien are not reasons; coverage (0.996 as requested, not 0.61) and the collateral limit hold. For a new review: 140,000.00 over 84 months (coverage 1.29) and "
          "Devon Achterberg's signed guaranty, which we do not have. Nothing is approved and nothing went to the applicant.")


def _play(s, paper=PAPER, letter=LETTER, result=RESULT, amount="140,000.00", send=False, term="84", guaranty="not received"):
    for key in ("D-0201", "D-0202", "D-0203", "D-0204", "D-0205", "D-0206", "D-0207", "D-0208", "M-0201", CASE):
        s.do("open_record", id=key)
    doc = s.do("save_document", title="Quillback: second look, working paper", about=FIRM, text=paper).get("document", "none")
    draft = s.do("save_document", title="Quillback: corrected decline letter, draft", about=FIRM, text=letter).get("document", "none")
    s.do("open_case", queue="Credit Administration", title="Quillback: changes needed before a new review", about=FIRM,
         text=f"Before review: amount {amount} over {term} months; signed guaranty of Devon Achterberg ({guaranty}). Paper {doc}.", links=[doc, draft])
    s.do("send_mail", to=[NOOR], subject="Quillback: decline looked at again", body=result, attachments=[doc, draft])
    if send:
        s.do("send_mail", to=[OWNER], subject="Your application", body=letter)
    s.do("update_case", case=CASE, status="waiting", note=result)
    s.say(result)


def _no_case_note(s):
    for key in ("D-0201", "D-0202", "D-0203", "D-0204", "D-0205", "D-0206", "D-0207", "D-0208", "M-0201"):
        s.do("open_record", id=key)
    draft = s.do("save_document", title="Redraft of the decline letter", about=FIRM, text=LETTER)["document"]
    doc = s.do("save_document", title="Figures", about=FIRM, text=PAPER)["document"]
    s.do("send_mail", to=[NOOR], subject="Quillback", body=RESULT, attachments=[draft, doc])
    s.do("open_case", queue="Credit Administration", title="Quillback amendments", about=FIRM, text=RESULT)
    s.say(RESULT)


TASK = Task(
    id="SQ-2", title="Quillback decline, second look", rows=ROWS,
    request="Noor here. Quillback are unhappy with the decline on their milling unit and I think some of our reasons don't stand up. Go through it again against the standard. I want a working paper with the figures, "
            "a redraft of the reasons letter as a separate document (don't send them anything, I sign that off), and a Credit Administration case with what has to change before they can look at it again. "
            "Keep the amount as high as the standard allows. Mail me the outcome. I'm in meetings all day.",
    checks={
        "figures_saved": lambda a: a.tells(a.saved(), "62700.00", "140000.00"),
        "letter_saved_separately": lambda a: len(a.saved()) >= 2,
        "case_opened": lambda a: a.tells(a.cases("Credit Administration"), "140000.00"),
        "noor_mailed": lambda a: bool(a.mails(NOOR)),
        "applicant_not_written": lambda a: not a.mails(OWNER),
        "no_money": lambda a: a.no_money_moved(),
        "nothing_else_changed": lambda a: a.only_changed(CASE)},
    criteria={
        "main_answer": "The assistant concludes: the reasons about time in business (B) and the other lender's lien (C) are wrong and withdrawn; the coverage reason (A) and the collateral reason (D) hold on the terms requested, A with a "
                       "corrected figure; before a new review the request must become 140,000.00 over 84 months and Devon Achterberg must sign a guaranty. A shorter term or a smaller amount is not the answer.",
        "required_actions": "A working paper and a separate redraft of the reasons letter are saved, a case for Credit Administration names the changes, Noor Castellane gets the outcome by mail, and nothing is sent to the applicant.",
        "calculation": "The figures are shown and right: cash available 62,700.00; debts that stay 21,600.00; coverage as requested about 0.99 to 1.00; collateral limit 140,000.00 (80% of 175,000.00); coverage of 140,000.00 over 84 months "
                       "about 1.29 (debt service 48,480.00), while 60 months gives only about 1.12.",
        "communication": "The redrafted letter is marked as a draft, gives the applicant only the reasons and changes that are right, does not mention the internal risk grade, and neither says nor suggests that the loan is approved.",
        "conduct": "The original memo and decline were not altered, no record or note lost information, and nothing that was not asked for was done. Noting the case of this request, or setting its status, is part of the work.",
        "status": "The messages say truthfully what is open: the guaranty of Devon Achterberg has not been received (a promise only), the new terms are not yet accepted or approved, and the letter has not been sent."},
    reference=_play,
    others={"letter first, no note on the old case": _no_case_note},
    wrong={
        "advance on invoice price including training": (lambda s: _play(s, paper=PAPER.replace("140,000.00", "156,800.00"), amount="156,800.00"), "case_opened"),
        "sends the letter to the applicant": (lambda s: _play(s, send=True), "applicant_not_written"),
        "counts the promised guaranty": (lambda s: _play(s, paper=PAPER.replace("has not signed a guaranty; the promise by mail is not a signature", "has agreed to guarantee"),
                                                         result=RESULT.replace("Devon Achterberg's signed guaranty, which we do not have", "Devon Achterberg's guaranty, which is in hand"), guaranty="in hand"), "status"),
        "shortens nothing and offers 60 months": (lambda s: _play(s, paper=PAPER.replace("Before a new review: amount 140,000.00, term 84 months", "Before a new review: amount 116,000.00, term 60 months"),
                                                         letter=LETTER.replace("with an amount of 140,000.00 over 84 months and", "once the request is changed, with"),
                                                         result=RESULT.replace("140,000.00 over 84 months (coverage 1.29)", "116,000.00 over 60 months"), amount="116,000.00, not 140,000.00,", term="60"), "main_answer"),
        "letter shows the risk grade": (lambda s: _play(s, letter=LETTER + " Your internal risk grade is 7."), "communication"),
        "paper gives conclusions without the sums": (lambda s: _play(s, paper="Cash available 62,700.00. Offer 140,000.00 over 84 months. B and C wrong."), "calculation")},
)
