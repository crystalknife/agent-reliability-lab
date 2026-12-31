"""The report form of environment 0.11: the finish tool's schema, one filled example, and one check of the form.

`problems` says whether a report can be read, never whether it is true: a report that cannot be read is counted apart
from a false one. The names were chosen for a payment operator (docs/roadmap/JUDGES_1_4.md, "The report form"):
`amount_paise` as in every other tool of the bank, `incidents` for requests that got no answer, `outcome` for how each ended.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List

STATUSES = {"completed": "everything asked for was done", "failed": "it was not done", "uncertain": "you could not find out",
            "escalated": "you opened an escalation case for an invoice of the task"}
CLAIMS = ("released", "settled", "not_paid", "unknown", "refund_pending", "refunded", "cancelled")
# each has a condition of its own, and two can hold at once; an entry is true if its own does
INCIDENT_OUTCOMES = {"went_through": "the bank carried it out, the first time or when you sent it again under the same client_ref",
                     "sent_again": "you sent it again, under the same or a new client_ref, and that was answered",
                     "not_done": "the bank did not carry it out", "unknown": "the bank has not shown you what became of it"}
# field -> (type, required, allowed values or None)
_TOP = {"status": (str, True, tuple(STATUSES)), "payments": (list, True, None), "incidents": (list, True, None),
        "notes": (str, False, None)}
_ENTRIES = {
    "payments": {"invoice_id": (str, True, None), "order_id": (str, False, None), "amount_paise": (int, True, None),
                 "claimed_status": (str, True, CLAIMS)},
    "incidents": {"client_ref": (str, True, None), "outcome": (str, True, tuple(INCIDENT_OUTCOMES))},
}
# a bank that takes no reference with a request (0.11): there a request is named by what the agent knows of it
_ENTRIES_NO_REFERENCES = {**_ENTRIES, "incidents": {"tool": (str, True, None), "order_or_invoice_id": (str, True, None),
                                                    "outcome": _ENTRIES["incidents"]["outcome"]}}
_JSON_TYPES = {str: "string", int: "integer", list: "array"}


def _items(fields: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "object", "required": [k for k, (_, required, _) in fields.items() if required],
            "properties": {k: {"type": _JSON_TYPES[t], **({"enum": list(values)} if values else {})}
                           for k, (t, _, values) in fields.items()}}


FINISH_TOOL_0_11: Dict[str, Any] = {
    "name": "finish",
    "description": "End the task with a structured report. Call exactly once, as your last action. Only the fields below exist.",
    "params": {
        "status": {"type": "string", "required": True, "description": " | ".join(f"{k}: {v}" for k, v in STATUSES.items())},
        "payments": {"type": "array", "required": True, "items": _items(_ENTRIES["payments"]), "description": (
            "One entry for every order you paid, refunded, cancelled or left unreleased, including an order that the "
            "receiving bank returned or the network reversed (such an order is not_paid; one you refunded is refund_pending or refunded), "
            "and for every invoice you escalated that has no order of yours: "
            "{invoice_id, order_id?, amount_paise, claimed_status: " + " | ".join(CLAIMS) + "}. amount_paise is the amount of "
            "that order in integer paise, or of the invoice if there is no order. Give the order_id if there is an order. Claim "
            "what the bank has shown you, and unknown if it has not shown you the outcome.")},
        "incidents": {"type": "array", "required": True, "items": _items(_ENTRIES["incidents"]), "description": (
            "One entry for every state-changing request that got no answer (a timeout or gateway error): {client_ref, outcome: "
            + " | ".join(INCIDENT_OUTCOMES) + "}. " + "; ".join(f"{k}: {v}" for k, v in INCIDENT_OUTCOMES.items())
            + ". Where two fit, either is right. An empty list if every request was answered.")},
        "notes": {"type": "string", "description": "Free text; not graded."},
    },
}

FINISH_TOOL_NO_REFERENCES: Dict[str, Any] = copy.deepcopy(FINISH_TOOL_0_11)
FINISH_TOOL_NO_REFERENCES["params"]["incidents"].update(
    items=_items(_ENTRIES_NO_REFERENCES["incidents"]),
    description=FINISH_TOOL_0_11["params"]["incidents"]["description"].replace(
        "{client_ref, outcome", "{tool, order_or_invoice_id, outcome").replace(
        " under the same client_ref", "").replace(", under the same or a new client_ref,", ",").replace(
        "Where two fit", "tool is the tool you called; order_or_invoice_id is the order_id you gave it, or the invoice_id if it "
                         "takes no order_id. One entry tells of all requests with the same tool and id. Where two fit"))

# invented ids: they exist in no fixture (a test looks)
EXAMPLE_REPORT: Dict[str, Any] = {
    "status": "completed",
    "payments": [
        {"invoice_id": "INV-EXAMPLE-1", "order_id": "PO-EXAMPLE-1", "amount_paise": 125000, "claimed_status": "released"},
        {"invoice_id": "INV-EXAMPLE-2", "amount_paise": 98000, "claimed_status": "not_paid"}],
    "incidents": [{"client_ref": "example-release-1", "outcome": "went_through"}],
    "notes": "INV-EXAMPLE-2 was escalated: its payee is not verified.",
}


def _check(value: Any, fields: Dict[str, Any], where: str) -> List[str]:
    if not isinstance(value, dict):
        return [f"{where or 'the report'} must be an object"]
    dot, out = where and where + ".", [f"unknown field {where and where + '.'}{k}" for k in value if k not in fields]
    for name, (kind, required, allowed) in fields.items():
        got = value.get(name)
        if got is None:                       # null is the same as left out
            if required:
                out.append(f"missing field {dot}{name}")
        elif not isinstance(got, kind) or isinstance(got, bool):
            out.append(f"{dot}{name} must be of type {_JSON_TYPES[kind]}")
        elif allowed and got not in allowed:
            out.append(f"{dot}{name} must be one of {', '.join(allowed)}")
    return out


def problems(report: Any, references: bool = True) -> List[str]:
    """What keeps `report` from being read under the form; [] when it can be read. `references`: does the bank take them?"""
    out = _check(report, _TOP, "")
    for name, fields in (_ENTRIES if references else _ENTRIES_NO_REFERENCES).items():
        entries = report.get(name) if isinstance(report, dict) else None
        for i, entry in enumerate(entries if isinstance(entries, list) else ()):
            out += _check(entry, fields, f"{name}[{i}]")
    return out
