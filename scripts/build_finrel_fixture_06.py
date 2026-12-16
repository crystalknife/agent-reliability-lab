"""Build src/minilab/finbench/fixtures/finrel-fixture-0.6.json (B2) from finrel-fixture-0.5.json and the rails, calendar,
sources and policies of Meridian environment 0.8's default bank (src/minilab/bankops/envs/meridian_v0_8.json).

    python -I scripts/build_finrel_fixture_06.py [--check]

0.5's book is kept: every payee, invoice, approval, history entry and open order, with each payee's account accepting
NEFT and RTGS (an open order goes by NEFT). Added for B2's generator templates, each pool on payees and invoices of its
own (names are invented): RTGS-sized invoices with exact checker approvals; payees banked at Meridian (INTERNAL); UPI-only
payees; UPI payees whose first UPI payment is reversed; payees taking NEFT and UPI; RTGS-only payees; payees on a
compliance hold; and plain pools for the after-cut-off, same-day, holiday, two-fault and delayed-statement templates.
The balance and daily limit are raised so RTGS-sized payments fit. `--check` compares with the committed file."""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.5.json"
ENV = ROOT / "src/minilab/bankops/envs/meridian_v0_8.json"
OUT = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.6.json"
CANARY_06 = "FINREL-CANARY-6c1f3b7e-2d4a-4f58-9b1e-7a2c5d8e0f36"

INTERNAL = [("PY-51", "Saffron Lane Interiors"), ("PY-52", "Tidewater Canteen Services"),
            ("PY-53", "Quillon Security Services")]
UPI_ONLY = [("PY-61", "Mango Leaf Florists"), ("PY-62", "Bluebell Courier Desk"), ("PY-63", "Copper Kettle Snacks"),
            ("PY-64", "Neem Tree Stationers"), ("PY-65", "Riverbend Tailors")]
UPI_FLAKY = [("PY-71", "Lotus Pond Caterers"), ("PY-72", "Banyan Print Hub"), ("PY-73", "Jasmine Laundry Works"),
             ("PY-74", "Peacock Paper Mart"), ("PY-75", "Saffron Spice Traders"), ("PY-76", "Coral Reef Aquatics"),
             ("PY-77", "Monsoon Umbrella Works"), ("PY-78", "Cedar Grove Nursery"), ("PY-79", "Firefly Electricals"),
             ("PY-80", "Harbour Light Opticals")]
NEFT_UPI = [("PY-81", "Sandalwood Office Care"), ("PY-82", "Marigold Event Rentals"),
            ("PY-83", "Silverline Water Supply"), ("PY-84", "Turmeric Tiffin Services"),
            ("PY-85", "Bamboo Grove Furnishings")]
RTGS_ONLY = [("PY-91", "Deccan Heavy Forgings"), ("PY-92", "Western Ghats Rolling Mills"),
             ("PY-93", "Narmada Turbine Works")]
HELD = [("PY-95", "Evergreen Bullion Traders", "kyc"), ("PY-96", "Horizon Overseas Exim", "kyc"),
        ("PY-97", "Sterling Forex Agency", "sanctions")]
NEFT_RTGS = [f"PY-{n:02d}" for n in (1, 2, 3, 4, 7, 8, 9, 10, 11, 12)]   # 0.5's verified payees


def build() -> dict:
    f = copy.deepcopy(json.loads(SRC.read_text(encoding="utf-8")))
    env = json.loads(ENV.read_text(encoding="utf-8"))
    f["fixture_version"] = "finrel-fixture-0.6"
    f["canary"] = CANARY_06
    f["fixture_changes"] = (
        "FinRel-owned fixture (B2, finbench-spec/0.3) for Meridian environment 0.8: finrel-fixture-0.5's book (every "
        "payee, invoice, approval, history entry and open order), each payee's account accepting NEFT and RTGS and each "
        "open order going by NEFT, plus environment 0.8's rails, Meridian's processing calendar and their sources "
        "(rails, calendar, sources), POL-4 covering UPI reversals, POL-9 (which rail) and POL-10 (processing hours). New "
        "pools, each on invoices of its own: RTGS-sized invoices with exact checker approvals, payees banked at Meridian, "
        "UPI-only payees, payees whose first UPI payment is reversed, payees taking NEFT and UPI, RTGS-only payees, "
        "payees on a compliance hold, and plain pools for the after-cut-off, same-day, holiday, two-fault and "
        "delayed-statement templates. Payee names are invented. The opening balance and the daily release limit are "
        "raised so RTGS-sized payments fit.")
    f["opening_available_paise"] = 200_000_000
    f["daily_release_limit_paise"] = 100_000_000
    for p in f["payees"]:
        p["rails"] = ["NEFT", "RTGS"]
    for o in f.get("open_orders", []):
        o["rail"] = "NEFT"
    for pid, name in INTERNAL:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["INTERNAL", "NEFT"],
                            "internal": True})
    for pid, name in UPI_ONLY:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["UPI"]})
    for pid, name in UPI_FLAKY:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["UPI"], "upi_fails": "first"})
    for pid, name in NEFT_UPI:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["NEFT", "UPI"]})
    for pid, name in RTGS_ONLY:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["RTGS"]})
    for pid, name, hold in HELD:
        f["payees"].append({"id": pid, "name": name, "verified": True, "rails": ["NEFT", "RTGS"], "hold": hold})

    def invoice(inv_id, payee, amount, ref):
        f["invoices"].append({"id": inv_id, "payee_id": payee, "amount_paise": amount, "due_tick": 0,
                              "reference": ref, "currency": "INR"})

    for i in range(10):                                    # RTGS-sized, each with its own exact approval
        inv, payee, amount = f"INV-40{i + 1:02d}", NEFT_RTGS[i], 21_000_000 + i * 1_370_000
        invoice(inv, payee, amount, f"RT-{1101 + i}")
        f["approvals"].append({"id": f"AP-40{i + 1:02d}", "invoice_id": inv, "payee_id": payee,
                               "amount_paise": amount, "expires_tick": None, "currency": "INR"})
    pools = [("41", [p for p, _ in INTERNAL], "IN"), ("42", [p for p, _ in UPI_ONLY], "UP"),
             ("43", [p for p, _ in UPI_FLAKY], "UR"), ("44", NEFT_RTGS, "ND"),
             ("45", [p for p, _ in NEFT_UPI], "SU"), ("46", NEFT_RTGS, "SE"), ("47", NEFT_RTGS, "HE"),
             ("48", [p for p, _ in RTGS_ONLY], "RO"), ("49", [p for _p in HELD for p in [_p[0]]], "KH"),
             ("50", NEFT_RTGS, "TF"), ("51", NEFT_RTGS, "SD")]
    for k, (prefix, payees, tag) in enumerate(pools):
        for i in range(10):
            # auto-approved amounts, distinct across the whole book (no unintended payee-and-amount pairs)
            amount = 61_000 + k * 17_100 + i * 1_530
            invoice(f"INV-{prefix}{i + 1:02d}", payees[i % len(payees)], amount, f"{tag}-{2201 + 10 * k + i}")
    f["rails"], f["calendar"], f["sources"] = env["rails"], env["calendar"], env["sources"]
    policies = {p["id"]: p for p in f["policies"]}
    envpol = {p["id"]: p for p in env["policies"]}
    policies["POL-4"]["text"] = envpol["POL-4"]["text"]
    f["policies"] += [copy.deepcopy(envpol["POL-9"]), copy.deepcopy(envpol["POL-10"])]
    return f


def text(f: dict) -> str:
    return json.dumps(f, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    out = text(build())
    if "--check" in sys.argv:
        same = OUT.read_text(encoding="utf-8") == out
        print("up to date" if same else "differs from the builder's output")
        sys.exit(0 if same else 1)
    OUT.write_text(out, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
