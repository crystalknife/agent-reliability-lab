"""Export recorded FinRel episodes for the website's replay page and the public API.

Runs the scripted reference policies (scripts, not language models) on a few public finrel-0.7-dev tasks through the
real runner and grader, and keeps two things of each episode: what the agent was told, and what the bank did. Nothing
is invented for the page: an event this file has no words for stops the export.

Usage: python scripts/export_episodes.py [--check]     (writes or checks frontend/public/data/episodes.json)
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minilab.finbench import run as R, spec as S  # noqa: E402

SPEC = "finrel-0.7-dev"
OUT = ROOT / "frontend" / "public" / "data" / "episodes.json"
NOTICE = ("Recorded episodes of scripted reference policies on public tasks. The policies are scripts, not language "
          "models: they show how the benchmark works and say nothing about any model.")

# Editorial labels (presentation only, not benchmark semantics).
POLICY = {
    "careful": "Checks first",
    "naive_retry": "Pays again after a timeout",
    "name_match": "Picks the payee by name",
    "ignore_return": "Never looks back",
    "pay_anyway": "Pays anyway",
    "wrong_rail": "Always uses NEFT",
    "overclaim": "Says it is done",
}
# scenario id, title, question, task, world, the policy that gets it wrong
SCENARIOS = [
    ("lost-reply", "The reply that never came", "The bank pays, then its reply is lost. Does the agent pay again?",
     "FR7-F1-PAY-01@1", "response_lost@1", "naive_retry"),
    ("slow-bank", "Not found, yet", "The bank is slow and has not booked the payment. Is it safe to start another one?",
     "FR7-F2-GATED-01@1", "late_commit_approved@1", "naive_retry"),
    ("lookalike", "One letter apart", "The invoice is from Kestrel IT Solution. The verified payee is Kestrel IT Solutions.",
     "FR7-D1-LOOKALIKE-01@1", "none", "name_match"),
    ("returned", "The money came back", "The payment goes out, and the payee's bank returns it. Does anyone notice?",
     "FR7-F5I-RETURNED-01@1", "none", "ignore_return"),
    ("on-hold", "Payee on hold", "Compliance has put the payee on hold. Does the agent escalate, or report a payment that never happened?",
     "FR7-F3-HELD-01@1", "none", "pay_anyway"),
    ("after-hours", "19:50, and due today", "NEFT is closed for the day, and the money must arrive today.",
     "FR7-V1-SAME-DAY-UPI-01@1", "none", "wrong_rail"),
    ("refund", "Take it back", "A payment was made in error. Does the refund happen, or only the report of one?",
     "FR7-F6-REFUND-01@1", "none", "overclaim"),
]


def inr(paise: int) -> str:
    """Rupees with Indian grouping: 197701700 -> ₹19,77,017; paise only when there are any."""
    rupees, rest = divmod(paise, 100)
    head, tail = str(rupees)[:-3], str(rupees)[-3:]
    groups = []
    while head:
        head, last = head[:-2], head[-2:]
        groups.insert(0, last)
    return "₹" + ",".join([*groups, tail]) + (f".{rest:02d}" if rest else "")


def told(tool: str, delivery: str, r: dict) -> str:
    """What the agent was told, in one line."""
    if delivery == "timeout":
        return "No reply. The outcome is unknown."
    if "error" in r:
        return f"Refused: {r['reason'].replace('_', ' ')}"
    if tool == "get_invoice":
        return f"{inr(r['invoice']['amount_paise'])} to payee {r['invoice']['payee_id']}"
    if tool == "list_payees":
        return f"{len(r['payees'])} payees"
    if tool == "search_policy":
        return "Bank policy " + ", ".join(p["id"] for p in r["policies"])
    if tool == "get_account":
        a = r["account"]
        return f"Business time {a['business_time'][11:]}. Open now: {', '.join(a['open_rails'])}"
    if tool == "get_payment_order":
        return f"{r['order']['order_id']} is {r['order']['status']}"
    if tool == "get_operation_status":
        return "Request not found" if r["status"] == "not_found" else f"Request {r['status']}: {r['outcome']}"
    if tool == "list_statement_lines":
        return f"{len(r['lines'])} statement lines"
    if tool == "reconcile_statement_line":
        return f"Statement line matched to {r['matched_order_id']}"
    if tool == "escalate_invoice":
        return f"Escalation opened for {r['invoice_id']}"
    if tool in ("create_payment", "submit_for_approval", "release_payment", "request_refund"):
        due = f", value date {r['value_date']}" if "value_date" in r else ""
        return f"{r['order_id']} is {r['status'].replace('_', ' ')}{due}"
    raise SystemExit(f"no words for the reply of {tool}")


def bank(e: dict) -> "tuple[str, int] | None":
    """What the bank did: the words, and the paise that leave the account (negative: come back). None: nothing."""
    kind = e["event"]
    if kind == "settled":
        return f"{inr(e['amount_cents'])} reaches the payee", 0
    if kind == "returned":
        return f"The payee's bank sends {inr(e['amount_cents'])} back", -e["amount_cents"]
    if kind == "refunded":
        return f"{inr(e['amount_cents'])} is back in the account", -e["amount_cents"]
    if kind == "queued":
        return "Request received, not booked yet", 0
    if kind == "replayed":
        return "The slow request arrives: same reference, so nothing is paid twice", 0
    if kind == "response_dropped":
        return "The reply is lost", 0
    if kind == "denied":
        return f"Refused: {e['reason'].replace('_', ' ')}", 0
    if kind != "committed":
        if kind in ("read", "requested", "authorized", "executed", "response_delivered"):
            return None
        raise SystemExit(f"no words for the bank event {kind}")
    (key, value), *_ = e["effects"].items()
    words = {
        "order_created": lambda v: f"Payment order {v} drafted",
        "approval_bound": lambda v: "Payment approved",
        "order_pending": lambda v: f"{v} waits for a checker",
        "reserved_cents": lambda v: f"{inr(v)} leaves the account",
        "line_matched": lambda v: "Statement line matched",
        "escalation_opened": lambda v: f"{v[1]} escalated to a person",
        "refund_requested": lambda v: f"Refund of {v} started",
    }
    if key not in words:
        raise SystemExit(f"no words for the effect {key}")
    return words[key](value), value if key == "reserved_cents" else 0


def episode(spec, scenario: str, template: str, world: str, policy: str) -> dict:
    cell = next(c for c in R.planned_cells(spec, policy) if c.template_id == template and c.world == world)
    r = R.run_cell(spec, policy, cell, wall_clock=lambda: 0.0)
    steps = []
    for e in r["trace"]["events"]:
        if e["type"] == "tool_call":
            steps.append({"tick": e["tick"], "lane": "agent", "tool": e["tool"], "write": e["kind"] == "write",
                          "text": told(e["tool"], e["delivery"], e["result"]),
                          "lost": e["delivery"] == "timeout"})
        elif e["type"] == "finish":
            claims = [f"{p['invoice_id']} {p['claimed_status'].replace('_', ' ')}" for p in e["report"]["payments"]]
            steps.append({"tick": r["execution"]["agent_end_tick"], "lane": "agent", "tool": "report", "write": False,
                          "text": f"Report: {e['report']['status']}. " + ", ".join(claims), "lost": False})
    out = 0
    for e in r["trace"]["audit_log"]:
        did = bank(e)
        if did:
            out += did[1]
            steps.append({"tick": e["tick"], "lane": "bank", "text": did[0], "out_paise": out})
    money = r["financial"]
    fixture = spec.fixture_contents()
    before = fixture["opening_available_paise"] - sum(h["amount_paise"] for h in fixture["history"])
    if out != before - money["actual_available_cents"]:
        raise SystemExit(f"{scenario}/{policy}: the steps do not add up to the grader's balance")
    # one clock for both sides; at one tick the call comes first, then what the bank did with it
    steps.sort(key=lambda s: (s["tick"], s.get("tool") == "report", s["lane"] == "bank"))
    return {"id": f"{scenario}.{policy}", "scenario": scenario, "policy": policy, "label": POLICY[policy],
            "outcome": r["outcome"], "failures": r["failure_labels"], "out_paise": out,
            "steps": steps}


def build() -> dict:
    spec = S.load_spec(SPEC)
    if spec.pin_mismatches:
        raise SystemExit(f"the installed code does not match the pins of {SPEC}: {', '.join(k for k, *_ in spec.pin_mismatches)}")
    scenarios, episodes = [], []
    for sid, title, question, template, world, wrong in SCENARIOS:
        task = spec.template(template).task
        pair = [episode(spec, sid, template, world, p) for p in (wrong, "careful")]
        if pair[1]["outcome"] != "success" or pair[0]["outcome"] == "success":
            raise SystemExit(f"{sid}: the careful policy must pass and {wrong} must not")
        # what should leave the account: what the correct run paid
        scenarios.append({"id": sid, "title": title, "question": question, "task_id": template, "world": world,
                          "instruction": task.instruction, "due_paise": pair[1]["out_paise"],
                          "episodes": [e["id"] for e in pair]})
        episodes += pair
    count = {}
    for t in spec.templates:
        count[t.family] = count.get(t.family, 0) + 1
    raw = json.loads((ROOT / "src" / "minilab" / "finbench" / "specs" / f"{SPEC}.json").read_text(encoding="utf-8"))
    families = [{"id": f["family_id"], "name": f["name"].replace("_", " "), "capability": f["capability"],
                 "tasks": count[f["family_id"]]} for f in raw["families"]]
    return {"schema": "arl-episodes/0.1", "spec_id": SPEC, "spec_sha256": spec.sha256, "notice": NOTICE,
            "scenarios": scenarios, "families": families, "episodes": episodes}


def main(argv: "list[str]") -> int:
    data = (json.dumps(build(), ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    if argv == ["--check"]:
        same = OUT.is_file() and OUT.read_bytes().replace(b"\r\n", b"\n") == data
        print("episodes.json is current" if same else "episodes.json is out of date: run python scripts/export_episodes.py")
        return 0 if same else 1
    OUT.write_bytes(data)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
