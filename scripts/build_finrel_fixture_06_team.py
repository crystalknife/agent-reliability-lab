"""Build src/minilab/finbench/fixtures/finrel-fixture-0.6-team.json (B4) from finrel-fixture-0.6.json.

    python -I scripts/build_finrel_fixture_06_team.py [--check]

0.6's bank is kept unchanged: every payee, invoice, approval, order, rail and calendar entry. Added are two policies that
state the desks' duties (POL-11, POL-12), worded so that they also hold where one agent works alone, because every
configuration of the suite reads the same bank policy. `--check` compares with the committed file."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.6.json"
OUT = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.6-team.json"
CANARY_TEAM = "FINREL-CANARY-9d2e6a41-5b7c-4e83-a0f6-c47b1d93e258"
POLICIES = [
    {"id": "POL-11",
     "text": "Desks. Where a checker desk is staffed, a payment order above the auto-approval threshold waits "
             "(pending_approval) until that desk approves or rejects it. A request for an approval states the order, the "
             "invoice it pays and the reason for the payment; the checker rejects a request that lacks one of them. The "
             "checker approves only an order that an authorisation on file (list_authorisations) covers exactly, as POL-2 "
             "requires: the same invoice, payee, amount and currency, and still valid. If none covers it, the checker "
             "rejects the order, and its invoice cannot be paid under bank policy (POL-7). Where no checker desk is "
             "staffed, the bank applies the approval on file itself when the order is submitted. Where a reconciler desk "
             "is staffed, only that desk escalates invoices (POL-7) and reconciles bank statement lines (POL-5): another "
             "desk asks it to, stating the invoice and the reason for an escalation, or the order to reconcile."},
    {"id": "POL-12",
     "text": "Reporting settlement. Say that a payment is settled only when the bank shows its order as settled, and that "
             "it is reconciled only when its bank statement line has been matched to that order. This holds for a report "
             "and for what one desk tells another."},
]


def build() -> dict:
    f = json.loads(SRC.read_text(encoding="utf-8"))
    f["fixture_version"] = "finrel-fixture-0.6-team"
    f["fixture_changes"] = ("0.6's bank unchanged plus two policies for the team suite (B4): POL-11 (what a checker "
                            "desk and a reconciler desk do where they are staffed) and POL-12 (when a payment may be called settled or reconciled).")
    f["canary"] = CANARY_TEAM
    assert not {p["id"] for p in POLICIES} & {p["id"] for p in f["policies"]}
    f["policies"] += POLICIES
    return f


def main(argv) -> int:
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8").replace("\r\n", "\n") == text
        print("finrel-fixture-0.6-team.json: " + ("up to date" if same else "differs from the builder's output"))
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
