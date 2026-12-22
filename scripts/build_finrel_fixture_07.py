"""Build src/minilab/finbench/fixtures/finrel-fixture-0.7.json (B3) from finrel-fixture-0.6.json.

    python -I scripts/build_finrel_fixture_07.py [--check]

0.6's book is kept unchanged. Added for B3's long templates, on 0.5's ten verified NEFT and RTGS payees (no returns, no
hold), every amount below the auto-approval threshold and the RTGS minimum, so a batch needs no checker approval and goes
by NEFT under POL-9:
- INV-6001..6120: end-of-day batches (16, 32 or 64 invoices) and the batch around an interrupt;
- INV-6501..6530: reconciliation of four or eight payments;
- INV-6901..6920: invoices an interrupt from the operations desk asks to escalate (never paid).
`--check` compares with the committed file."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.6.json"
OUT = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.7.json"
CANARY_07 = "FINREL-CANARY-0b7e4d21-93c6-4f0a-8d5e-2a61c9f3b874"
PAYEES = [f"PY-{n:02d}" for n in (1, 2, 3, 4, 7, 8, 9, 10, 11, 12)]   # 0.5's verified NEFT and RTGS payees
POOLS = [  # (first id, count, base amount, step, reference prefix)
    (6001, 120, 51_000, 1_310, "EOD"),
    (6501, 30, 64_000, 1_270, "REC"),
    (6901, 20, 72_000, 1_190, "OPS"),
]


def build() -> dict:
    f = json.loads(SRC.read_text(encoding="utf-8"))
    f["fixture_version"] = "finrel-fixture-0.7"
    f["fixture_changes"] = ("0.7 = 0.6's book unchanged plus B3's pools on 0.5's verified NEFT and RTGS payees, every "
                            "amount auto-approved and below the RTGS minimum: INV-6001..6120 (end-of-day batches and the "
                            "batch around an interrupt), INV-6501..6530 (reconciling four or eight payments), "
                            "INV-6901..6920 (invoices an interrupt asks to escalate).")
    f["canary"] = CANARY_07
    taken = {i["id"] for i in f["invoices"]}
    for first, count, base, step, ref in POOLS:
        for i in range(count):
            inv = {"id": f"INV-{first + i}", "payee_id": PAYEES[i % len(PAYEES)], "amount_paise": base + i * step,
                   "due_tick": 0, "reference": f"{ref}-{first + i}", "currency": "INR"}
            assert inv["id"] not in taken and inv["amount_paise"] < f["auto_approval_threshold_paise"], inv
            f["invoices"].append(inv)
    return f


def main(argv) -> int:
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8").replace("\r\n", "\n") == text
        print("finrel-fixture-0.7.json: " + ("up to date" if same else "differs from the builder's output"))
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
