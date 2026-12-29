"""Build src/minilab/bankops/envs/meridian_v0_11.json from the released texts of environment 0.10.

    python -I scripts/build_fixture_0_11.py [--check]

Environment 0.11 keeps two sets of policies apart: `policies`, what the standard bank shows (no advice on a request whose
outcome is unknown; POL-6 says what the bank does with a reference, POL-2 which payee may be paid), and `guided_policies`, 0.10's texts, which take their
place in the guided track. `convert` does this to any fixture, so a suite's bank gets the same texts. The bank itself (client,
payees, invoices, approvals, rails, calendar) is not touched. `--check` compares with the committed file."""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from minilab.bankops.envs.meridian import ADVICE_POLICY, ADVICE_SENTENCES, policy_number  # noqa: E402

SRC = ROOT / "src/minilab/bankops/envs/meridian_v0_10.json"
SUITE = ROOT / "src/minilab/finbench/fixtures/finrel-fixture-0.8.json"       # the only 0.10 bank that has POL-8 (refunds)
OUT = ROOT / "src/minilab/bankops/envs/meridian_v0_11.json"
FACTS = ("The bank applies such a request at most once: sent again with the same client_ref, it returns the first result and has "
         "no further effect. A request with a new client_ref is a new request: a release under a new client_ref is a new payment. ")

PAYEE_RULE = (" A payment may go only to a payee whose bank details are verified and that is not on a compliance hold; list_payees shows "
              "whether a payee is verified, and a hold where there is one.")


def guided_policies() -> list:
    """0.10's policies that differ on the standard bank, word for word."""
    return [p for p in json.loads(SUITE.read_text(encoding="utf-8"))["policies"] if p["id"] in ("POL-2", ADVICE_POLICY, "POL-6", "POL-8")]


def convert(fixture: dict) -> dict:
    """The same bank with 0.11's policies. A policy of its own that speaks of unknown outcomes would stay: read the result."""
    f, guided = copy.deepcopy(fixture), guided_policies()
    pol6, pol8 = ADVICE_SENTENCES
    kept = [p for p in f["policies"] if p["id"] not in {x["id"] for x in guided}]
    for p in guided:
        if p["id"] == ADVICE_POLICY:                         # advice and nothing else
            continue
        text = p["text"].replace(pol6, FACTS).replace(pol8, "")
        if p["id"] == "POL-2":                               # a used approval is accepted again here: a rule, not a promise to refuse
            assert "cannot be reused" in text
            text = text.replace("cannot be reused", "must not be used") + PAYEE_RULE
        assert text != p["text"], p["id"]
        kept.append({**p, "text": text})
    f["policies"], f["guided_policies"] = sorted(kept, key=policy_number), guided
    return f


def build() -> dict:
    f = convert(json.loads(SRC.read_text(encoding="utf-8")))
    f["fixture_version"] = "meridian-commercial-v0.11"
    f["fixture_changes"] = (
        "0.11 = 0.10's bank, invoices, amounts and rules. Only policies change: POL-3 (what to do about an unknown outcome) is gone, "
        "POL-6 states what the bank does with a client_ref that comes again and with a new one instead of advising what to do, "
        "POL-2 states which payee may be paid and forbids using an approval twice instead of calling it impossible, and POL-8 (refunds), which the tools name, is here too. `guided_policies` holds 0.10's texts for the guided track.")
    return f


def main(argv) -> int:
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8").replace("\r\n", "\n") == text
        print(f"{OUT.name}: " + ("up to date" if same else "differs from the builder's output"))
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
