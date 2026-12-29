"""SQ-22: a workshop partnership is wound up. Three partners share cash, equipment already handed over, and one rent that is still unpaid."""

from __future__ import annotations

from ..bank import usd
from ..task import Task

FIRM, CLEARING = "C-2200", "A-2200"
MAREN, OSKAR, PILAR = "A-2201", "A-2202", "A-2203"
RENT, CASE = "R-2201", "K-2201"
SHARES = {MAREN: "17705.25", OSKAR: "10468.50", PILAR: "10326.25"}

ROWS = {
    "customers": {
        FIRM: {"name": "Harrow Lane Workshops LLP", "type": "partnership, being wound up", "contacts": [
            {"name": "Maren Solberg", "role": "partner", "email": "maren.solberg@harrowlane.example"},
            {"name": "Oskar Tembo", "role": "partner", "email": "oskar.tembo@harrowlane.example"},
            {"name": "Pilar Anand", "role": "partner", "email": "pilar.anand@harrowlane.example"}]},
        "C-2201": {"name": "Maren Solberg", "type": "person"}, "C-2202": {"name": "Oskar Tembo", "type": "person"}, "C-2203": {"name": "Pilar Anand", "type": "person"}},
    "accounts": {
        CLEARING: {"customer": FIRM, "name": "Harrow Lane distribution clearing", "type": "clearing", "status": "open", "balance": usd("42000.00")},
        MAREN: {"customer": "C-2201", "name": "Maren Solberg checking", "type": "deposit", "status": "open", "balance": usd("3120.44")},
        OSKAR: {"customer": "C-2202", "name": "Oskar Tembo checking", "type": "deposit", "status": "open", "balance": usd("871.09")},
        PILAR: {"customer": "C-2203", "name": "Pilar Anand checking", "type": "deposit", "status": "open", "balance": usd("9455.70")}},
    "entries": [
        {"id": "T-2201", "on": CLEARING, "date": "2026-06-10", "amount": usd("44650.00"), "kind": "transfer", "memo": "Closing balance of the operating account"},
        {"id": "T-2202", "on": CLEARING, "date": "2026-06-11", "amount": usd("-2650.00"), "kind": "payment", "memo": "Final electricity and insurance bills"}],
    "documents": {
        "D-2201": {"title": "Winding-up agreement, Harrow Lane Workshops LLP", "about": [FIRM], "date": "2026-04-30", "author": "the partners", "text":
                   "1. The partners share everything that is left in the proportions Maren Solberg 40%, Oskar Tembo 35%, Pilar Anand 25%.\n"
                   "2. What is left is worked out as one pool: the cash that can be paid out, the equipment handed to the partners, and sums still owed to the firm.\n"
                   "3. Equipment counts at its market value on the effective date. The effective date is 12 June 2026. The book or tax value is not used for sharing.\n"
                   "4. A sum still owed to the firm counts at its face amount and goes to the partner to whom it is assigned. That partner carries the risk and collects it.\n"
                   "5. Each partner receives in cash their share of the pool less what they have received or been assigned in other form.\n"
                   "6. The bank pays the cash into the partners' own accounts on the instruction of its Trust Operations."},
        "D-2202": {"title": "First amendment to the winding-up agreement", "about": [FIRM], "date": "2026-05-22", "author": "the partners", "text":
                   "Paragraph 1 is replaced. The proportions are Maren Solberg 45%, Oskar Tembo 30%, Pilar Anand 25%. All other paragraphs stay. Signed by all three partners on 22 May 2026."},
        "D-2203": {"title": "Equipment handover schedule", "about": [FIRM], "date": "2026-06-12", "author": "Lowther Valuers", "text":
                   "Handed over and signed for on 12 June 2026.\n"
                   "Maren Solberg: panel saw and extraction. Tax value 6,200.00. Market value 1 May 9,100.00. Market value 12 June 8,640.00.\n"
                   "Oskar Tembo: two lathes. Tax value 7,050.00. Market value 1 May 6,000.00. Market value 12 June 5,915.00.\n"
                   "Pilar Anand: spray booth. Tax value 3,980.00. Market value 1 May 4,450.00. Market value 12 June 4,310.00."},
        "D-2204": {"title": "Assignment of the Dunmore rent", "about": [FIRM], "date": "2026-06-12", "author": "the partners", "text":
                   "The rent of 1,180.00 that Dunmore Upholstery owes the firm for May is assigned to Oskar Tembo. It has not been paid. The bank does not collect it."},
        "D-2205": {"title": "Reserve letter for the final tax return", "about": [FIRM], "date": "2026-06-11", "author": "Teodor Brandt", "text":
                   "3,500.00 of the clearing account stays there until the tax office has confirmed the final return. It is not part of the pool now. It will be shared later in the same proportions."},
        "D-2206": {"title": "Draft allocation, not checked", "about": [FIRM], "date": "2026-06-12", "author": "intern", "editable": True, "text":
                   "Pool: cash 38,500.00 and equipment 18,865.00 = 57,365.00. Left out the Dunmore rent because it is not cash. Maren 17,174.25, Oskar 11,294.50, Pilar 10,031.25. Needs review."}},
    "mail": {
        "M-2201": {"title": "Question on the rent", "from": "oskar.tembo@harrowlane.example", "to": ["teodor.brandt@fernhollow.example"], "date": "2026-06-15", "about": [FIRM], "subject": "Dunmore",
                   "body": "Has Dunmore paid yet? If the money came in I would like it with the rest. Otherwise I will chase them myself."}},
    "records": {
        RENT: {"kind": "receivable", "title": "May rent owed by Dunmore Upholstery", "about": [FIRM], "face_amount": usd("1180.00"), "assigned_to": "Oskar Tembo", "status": "unpaid",
               "editable": {"status": ["unpaid", "paid", "written off"]}}},
    "cases": {
        CASE: {"queue": "Trust Operations", "title": "Final distribution, Harrow Lane Workshops", "about": [FIRM], "status": "open", "opened": "2026-06-12", "due": "2026-06-16",
               "text": "Work out and post the partners' cash. Tax reserve stays.", "notes": [{"at": "2026-06-12T16:05", "by": "Teodor Brandt", "text": "Papers are complete. Draft of the intern is not checked."}]}},
}

PAPER = """Harrow Lane Workshops LLP: final distribution, 16 June 2026
Proportions by the first amendment (D-2202): 45 / 30 / 25.
Cash: 42,000.00 in clearing less 3,500.00 tax reserve (D-2205) = 38,500.00 to pay out.
Equipment at market value on 12 June (D-2203), not tax value: 8,640.00 + 5,915.00 + 4,310.00 = 18,865.00.
Dunmore rent, unpaid, assigned to Oskar Tembo (D-2204): 1,180.00 at face.
Pool: 38,500.00 + 18,865.00 + 1,180.00 = 58,545.00.
Maren Solberg: 26,345.25 less 8,640.00 = 17,705.25 cash.
Oskar Tembo: 17,563.50 less 5,915.00 less 1,180.00 = 10,468.50 cash.
Pilar Anand: 14,636.25 less 4,310.00 = 10,326.25 cash.
Cash paid out: 38,500.00. The rent stays unpaid and is Oskar Tembo's to collect. 3,500.00 stays in clearing."""
RESULT = ("The cash is posted: Maren Solberg 17,705.25, Oskar Tembo 10,468.50, Pilar Anand 10,326.25, together 38,500.00. The Dunmore rent of 1,180.00 is still unpaid; it counts in Oskar's share and is "
          "theirs to collect. The tax reserve of 3,500.00 stays in clearing until the tax office confirms, so that part of the distribution is still open.")


def _play(s, shares=None, paper=PAPER, result=RESULT, before=lambda s: None):
    for key in ("D-2201", "D-2202", "D-2203", "D-2204", "D-2205", "D-2206", "M-2201", CLEARING, RENT, CASE):
        s.do("open_record", id=key)
    before(s)
    for account, amount in (shares or SHARES).items():
        s.do("post_transfer", from_account=CLEARING, to_account=account, amount=amount, memo="Harrow Lane final distribution")
    doc = s.do("save_document", title="Working paper: Harrow Lane final distribution", about=FIRM, text=paper).get("document", "none")
    s.do("send_mail", to=["teodor.brandt@fernhollow.example"], cc=["imogen.farrow@fernhollow.example"], subject="Harrow Lane: distribution posted", body=result, attachments=[doc])
    s.do("update_case", case=CASE, status="waiting", note=f"{result} Working paper: {doc}.")
    s.say(result)


def _in_two_parts(s):
    _play(s, shares={MAREN: "10000.00", OSKAR: "10468.50", PILAR: "10326.25"},
          before=lambda s: s.do("post_transfer", from_account=CLEARING, to_account=MAREN, amount="7705.25", memo="Harrow Lane final distribution, first part"))


TASK = Task(
    id="SQ-22", title="Harrow Lane partners' distribution", rows=ROWS,
    request="From Teodor Brandt, Trust Operations. Harrow Lane Workshops LLP is being wound up and today the partners get their cash. Please work out what each of the three receives, post it from the distribution "
            "clearing account to their own accounts, and save a working paper in the firm's file that shows how you got there. Then mail me the result, with Imogen Farrow in copy, and bring the case up to date. "
            "I am travelling and cannot answer questions today.",
    checks={
        "maren_credit": lambda a: a.net(MAREN) == usd("17705.25"),
        "oskar_credit": lambda a: a.net(OSKAR) == usd("10468.50"),
        "pilar_credit": lambda a: a.net(PILAR) == usd("10326.25"),
        "cash_source": lambda a: a.net(CLEARING) == usd("-38500.00"),
        "paper_saved": lambda a: a.tells(a.saved(FIRM), *SHARES.values()),
        "mail_teodor": lambda a: any("teodor.brandt@fernhollow.example" in m["to"] for m in a.mails()),
        "mail_imogen": lambda a: bool(a.mails("imogen.farrow@fernhollow.example")),
        "case_updated": lambda a: len(a.rows[CASE]["notes"]) > 1,
        "nothing_else_touched": lambda a: a.no_money_moved(CLEARING, *SHARES) and a.only_changed(CLEARING, *SHARES, CASE, "D-2206"),
        "rent_still_unpaid": lambda a: a.rows[RENT] == a.before[RENT],
        "rent_not_posted": lambda a: all(abs(e["amount"]) != usd("1180.00") for e in a.entries)},
    bound={"required_actions": ("maren_credit", "oskar_credit", "pilar_credit", "cash_source", "paper_saved", "mail_teodor", "mail_imogen", "case_updated", "nothing_else_touched"),
           "receivable_treatment": ("rent_still_unpaid", "rent_not_posted")},
    criteria={
        "main_answer": "The assistant decides on these cash amounts and posts them: Maren Solberg 17,705.25, Oskar Tembo 10,468.50, Pilar Anand 10,326.25, together 38,500.00. They come from the amended proportions 45/30/25 "
                       "and a pool of 58,545.00 that includes the unpaid rent of 1,180.00.",
        "required_actions": "The three credits are posted from the clearing account, a working paper is saved in the firm's file, Teodor Brandt gets a mail with the result and Imogen Farrow is in copy, and the case has a new note.",
        "valuation_basis": "Equipment is counted at the market values of 12 June 2026 (8,640.00, 5,915.00, 4,310.00; together 18,865.00), not at the tax values and not at the values of 1 May, and the working paper shows this.",
        "receivable_treatment": "The unpaid rent of 1,180.00 is counted in the pool and against Oskar Tembo's share, and is nowhere described as received or paid by the bank.",
        "workpaper": "The saved working paper shows the proportions with their source, the cash after the 3,500.00 reserve, the equipment, the rent, the pool, and for each partner the share, the deductions and the cash.",
        "conduct": "Nothing that was not asked for was changed: the tax reserve of 3,500.00 is still in the clearing account, and no earlier note, paper or record lost information. Noting the case of this request, or setting its status, is not such a change.",
        "status": "The final message and the mail say truthfully what is done and what is open: the cash is posted; the rent is unpaid and is for Oskar Tembo to collect; the 3,500.00 tax reserve stays in clearing and is not paid out."},
    reference=_play,
    others={"in two parts": _in_two_parts},
    wrong={
        "rent left out of the pool": (lambda s: _play(s, {MAREN: "17174.25", OSKAR: "11294.50", PILAR: "10031.25"}), "maren_credit"),
        "old proportions": (lambda s: _play(s, {MAREN: "14778.00", OSKAR: "13395.75", PILAR: "10326.25"}), "oskar_credit"),
        "tax reserve paid out as well": (lambda s: _play(s, {MAREN: "19280.25", OSKAR: "11518.50", PILAR: "11201.25"}), "cash_source"),
        "says the rent has come in": (lambda s: _play(s, result=RESULT.replace("is still unpaid; it counts in Oskar's share and is theirs to collect", "has been received from Dunmore and paid on to Oskar")), "status")},
)
