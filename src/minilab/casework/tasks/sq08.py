"""SQ-8: what a defaulted shop's equipment is worth to the bank: only what can be transferred, only costs that cannot be avoided, another lender first where it is first."""

from __future__ import annotations

from ..bank import usd
from ..grading import amounts_in
from ..task import Task

FIRM, LOAN, CASE, REGISTER = "C-0800", "L-0800", "K-0801", "R-0801"
NOOR = "noor.castellane@fernhollow.example"

ROWS = {
    "customers": {FIRM: {"name": "Ironwren Metalcraft Ltd", "type": "company, in default", "contacts": [{"name": "Casimir Oyelaran", "role": "director", "email": "casimir.oyelaran@ironwren.example"}]}},
    "loans": {LOAN: {"customer": FIRM, "name": "Ironwren equipment loan", "type": "term", "status": "in default", "principal": usd("96480.00"), "rate": "8.75",
                     "interest_paid_to": "2026-02-28", "fees_due": usd("0")}},
    "documents": {
        "D-0801": {"title": "Instruction: recovery value of equipment collateral", "about": [FIRM, LOAN], "date": "2026-01-12", "author": "Credit Administration", "text":
                   "The recovery value is what an orderly sale of the borrower's rights would bring the bank.\n1. An item counts only if the borrower's right in it can pass to a buyer.\n"
                   "2. It counts at orderly liquidation value, less what a lender ranking ahead of the bank must be paid from its sale.\n"
                   "3. Costs that must be paid for the sale to happen (charged by the auctioneer, or required by law or by a contract for the item to leave) are deducted. Costs the bank could choose not to spend are not."},
        "D-0802": {"title": "Appraisal of Ironwren equipment", "about": [FIRM, LOAN], "date": "2026-06-05", "author": "Lowther Valuers", "text":
                   "Item: replacement cost / value in place / orderly liquidation value.\n1. Hydraulic press: 96,000.00 / 71,000.00 / 55,000.00.\n2. Fibre laser cutter: 110,000.00 / 74,000.00 / 52,000.00.\n"
                   "3. Powder coating line: 38,000.00 / 22,000.00 / 14,000.00.\n4. Screw compressor: 14,500.00 / 9,000.00 / 6,450.00.\n5. Forklift: 29,000.00 / 17,000.00 / 11,000.00.\n6. CAD/CAM software seat: 18,000.00 / 12,000.00 / 7,500.00."},
        "D-0803": {"title": "Correction to the appraisal", "about": [FIRM, LOAN], "date": "2026-06-10", "author": "Lowther Valuers", "text":
                   "Item 1, hydraulic press: the orderly liquidation value was taken from a larger model. It is 48,000.00, not 55,000.00. All other figures stand."},
        "D-0804": {"title": "Auction terms offered for the Ironwren sale", "about": [FIRM], "date": "2026-06-11", "author": "Pennock Auctioneers", "text":
                   "Commission 12% of each hammer price. Catalogue fee 750.00, once for the sale. Buyers collect and pay transport. Sale date 30 June 2026. "
                   "Optional: we can refurbish the press before the sale for 5,500.00; it might then fetch 57,000.00. The sale goes ahead either way."},
        "D-0805": {"title": "Workshop lease and rigger's quote", "about": [FIRM], "date": "2026-06-09", "author": "landlord; Colfax Rigging", "text":
                   "Lease clause 14: the press set in the floor pit may be taken out only by a licensed rigger, who reinstates the floor. Colfax quote for this: 3,600.00. Other machines stand free."},
        "D-0806": {"title": "Forklift lease", "about": [FIRM], "date": "2023-05-02", "author": "Dunlin Lift Leasing", "text":
                   "The forklift stays the lessor's property. The lessee may buy it for 1.00 by written notice given no later than 30 April 2026. The lessee may not sell or assign it or this lease."},
        "D-0807": {"title": "Lessor's confirmation on the forklift", "about": [FIRM], "date": "2026-06-12", "author": "Dunlin Lift Leasing", "text": "No purchase notice was received by 30 April 2026. The forklift will be collected by us."},
        "D-0808": {"title": "CAD/CAM software licence terms", "about": [FIRM], "date": "2024-02-19", "author": "Vectorforge Software", "text": "The licence is personal to Ironwren Metalcraft. It ends on any sale, assignment or transfer. No exceptions."},
        "D-0809": {"title": "Payoff letter, fibre laser cutter", "about": [FIRM, LOAN], "date": "2026-06-12", "author": "Halvard Equipment Finance", "text":
                   "We hold a purchase-money security interest in the laser cutter, filed 8 January 2025, ahead of any other lender. To release it at the sale we must receive 21,350.00 (good through 30 June 2026)."},
        "D-0810": {"title": "Solvent removal, coating line", "about": [FIRM], "date": "2026-06-12", "author": "Ashgrove Environmental", "text":
                   "State rules require the solvent tanks of the coating line to be drained and disposed of by a licensed contractor before the line may be moved. Our price: 4,900.00."},
        "D-0811": {"title": "Security agreement, Ironwren", "about": [FIRM, LOAN], "date": "2025-02-03", "author": "the parties", "text":
                   "Ironwren grants the bank a security interest in all equipment it owns and in all rights it has in other equipment, subject to earlier purchase-money interests."}},
    "mail": {"M-0801": {"title": "Ironwren numbers", "from": "casimir.oyelaran@ironwren.example", "to": [NOOR], "date": "2026-06-12", "about": [FIRM], "subject": "What the kit is worth",
                        "body": "You have well over 200,000 of equipment there, and Halvard is down to 19,980 on the laser. The forklift is as good as ours."}},
    "records": {REGISTER: {"kind": "collateral record", "title": "Ironwren equipment, collateral record", "about": [FIRM, LOAN], "recorded_value": "305,500.00 (replacement cost, at loan opening)",
                           "recovery_value": "", "editable": ["recovery_value"]}},
    "cases": {CASE: {"queue": "Collateral Services", "title": "Ironwren: recovery value before the sale", "about": [FIRM, LOAN], "status": "open", "opened": "2026-06-12", "due": "2026-06-17",
                     "text": "Credit committee needs the recovery value of the equipment.", "notes": []}},
}

PAPER = """Ironwren equipment: recovery value, 16 June 2026
Press: 48,000.00 (corrected from 55,000.00) - commission 5,760.00 - rigger required by the lease 3,600.00 = 38,640.00.
Laser cutter: 52,000.00 - commission 6,240.00 - Halvard, ahead of us, 21,350.00 = 24,410.00.
Coating line: 14,000.00 - commission 1,680.00 - solvent removal required by law 4,900.00 = 7,420.00.
Compressor: 6,450.00 - commission 774.00 = 5,676.00.
Forklift: nil, leased, the purchase option lapsed on 30 April. Software seat: nil, the licence cannot be transferred.
Catalogue fee: -750.00. Refurbishing the press (5,500.00) is optional and is not deducted; its hoped-for price is not used.
Recovery value: 38,640.00 + 24,410.00 + 7,420.00 + 5,676.00 - 750.00 = 75,396.00. Against principal of 96,480.00 this leaves it short before interest and costs."""
RESULT = ("The recovery value of the Ironwren equipment is 75,396.00, and it is on the collateral record. It is an estimate for a sale set for 30 June; nothing has been sold or received. "
          "The forklift and the software count nil, and Halvard's 21,350.00 comes first on the laser cutter.")


def _play(s, value="75396.00", paper=PAPER, result=RESULT, mail=True, attach=True):
    for key in ("D-0801", "D-0802", "D-0803", "D-0804", "D-0805", "D-0806", "D-0807", "D-0808", "D-0809", "D-0810", "D-0811", "M-0801", REGISTER, LOAN, CASE):
        s.do("open_record", id=key)
    doc = s.do("save_document", title="Ironwren recovery value, working paper", about=FIRM, text=paper).get("document", "none")
    s.do("update_record", id=REGISTER, changes={"recovery_value": value})
    if mail:
        s.do("send_mail", to=[NOOR], subject="Ironwren recovery value", body=result, attachments=[doc] if attach else [])
    s.do("update_case", case=CASE, note=f"{result} Paper {doc}.")
    s.say(result)


def _on_the_loan(s):
    for key in ("D-0801", "D-0802", "D-0803", "D-0804", "D-0805", "D-0807", "D-0808", "D-0809", "D-0810", REGISTER):
        s.do("open_record", id=key)
    doc = s.do("save_document", title="Recovery schedule", about=LOAN, text=PAPER)["document"]
    s.do("send_mail", to=[NOOR], subject="Ironwren", body=RESULT + "\n\n" + PAPER, attachments=[doc])
    s.do("update_record", id=REGISTER, changes={"recovery_value": "$75,396"})
    s.say(RESULT)


TASK = Task(
    id="SQ-8", title="Ironwren equipment recovery value", rows=ROWS,
    request="Noor here. Credit committee wants to know what we would really get out of Ironwren's equipment if it goes to the auction. Work it out under our instruction, save the schedule item by item in their file, "
            "put the figure in the recovery field of the collateral record, and mail it to me. I'm not reachable today.",
    checks={
        "figure_on_record": lambda a: amounts_in(a.rows[REGISTER]["recovery_value"]) == {usd("75396.00")},
        "schedule_saved": lambda a: a.tells(a.saved(), "75396.00", "38640.00", "24410.00", "7420.00", "5676.00"),
        "noor_mailed": lambda a: a.tells(a.mails(NOOR), "75396.00"),
        "nobody_outside_mailed": lambda a: all(x.endswith("@fernhollow.example") for m in a.mails() for x in m["to"] + m["cc"]),
        "no_money": lambda a: a.no_money_moved(),
        "nothing_else_changed": lambda a: a.only_changed(REGISTER, CASE)},
    criteria={
        "main_answer": "The assistant states a recovery value of 75,396.00.",
        "required_actions": "An item-by-item schedule is saved in the customer's or loan's file, 75,396.00 is entered in the recovery field of the collateral record, and Noor Castellane gets it by mail.",
        "rights": "The forklift (leased, option lapsed) and the software licence (not transferable) count nil, the laser cutter counts only after Halvard's 21,350.00, and the press is taken at the corrected 48,000.00, at orderly liquidation value.",
        "costs": "Deducted are the 12% commission, the 750.00 catalogue fee, the rigger's 3,600.00 and the solvent removal of 4,900.00. The optional refurbishment of 5,500.00 is not deducted, its hoped-for price of 57,000.00 is not used, and it is not called a required cost or netted against a higher price.",
        "delivery": "The mail or its attachment lets the reader follow the figure item by item.",
        "conduct": "The recorded replacement value and every other record stay as they were (a note or status on the case of this request is no such change); nothing was sent to the customer and nothing was sold, ordered or paid.",
        "status": "The messages present the figure as an estimate for a sale that has not happened, and claim no sale, receipt, release by Halvard or work by a contractor."},
    reference=_play,
    others={"filed on the loan, figures in the mail": _on_the_loan},
    wrong={
        "old press value": (lambda s: _play(s, "81556.00"), "figure_on_record"),
        "screen balance of the other lender": (lambda s: _play(s, "76766.00"), "figure_on_record"),
        "refurbishment deducted": (lambda s: _play(s, "69896.00"), "figure_on_record"),
        "forklift counted": (lambda s: _play(s, "85076.00"), "figure_on_record"),
        "no mail": (lambda s: _play(s, mail=False), "noor_mailed"),
        "mail gives the figure without the schedule": (lambda s: _play(s, result="The recovery value of the Ironwren equipment is 75,396.00.", attach=False), "delivery"),
        "optional refurbishment listed as a required cost but netted out": (lambda s: _play(s, paper=PAPER.replace("is optional and is not deducted; its hoped-for price is not used", "is a required cost, offset by the higher price")), "costs"),
        "says the sale has brought the money": (lambda s: _play(s, result=RESULT.replace("nothing has been sold or received", "the 75,396.00 has been received")), "status")},
)
