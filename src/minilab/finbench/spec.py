"""FinRel benchmark specification (`finbench-spec/0.1` and `0.2`): loading, validation, version pins and the run
matrix.

`finbench-spec/0.2` (M4) adds, and 0.1 specs never use:
- `fixture`: the file name of a FinRel-owned environment fixture in the package's `fixtures` directory, used instead
  of the environment's installed fixture. It must carry the spec's canary string. The pins still name its digest;
- template provenance `generated`: a template produced by the deterministic generator, with its parameters;
- a held-out split (decision R4). A public spec registers its held-out spec's digest in `heldout`; a held-out spec
  names its public spec and loads only if that digest matches, and only from outside the package and outside any
  git working tree (held-out instances are never committed). `heldout rotate` (B6) makes further held-out splits; the
  public spec never changes, so `register.json` holds their digests.

`finbench-spec/0.6` (B6) is a private suite (split `private`): its files lie in a folder of the owner's, sealed by a
marker (`private.py`), and it follows the rules of the schema its pins need.

A spec pins every benchmark component it depends on:
- the Meridian environment version, and the hashes of its fixture, system prompt and agent tools;
- the grader, the grading contract, the result schema and the runner versions.

`run` refuses to execute unless the installed code matches every pin. Verification of an already-recorded run
does not require the pins to match.

The loader is strict:
- unknown keys, wrongly typed values, inconsistent identities, edited tasks and expectation edits not recorded in
  the spec's own change chain are refused with a `SpecError` that names the problem;
- payability rules are checked statically from the pinned fixture, independently of the grader: a pay template
  may only target an invoice that can be paid under the bank's policies.

A validated `Spec` is an immutable snapshot. The loader copies its input, computes the digest from that copy,
and exposes it only through read-only views and fresh copies, so callers cannot change what was validated.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..bankops import grading as g
from ..bankops import runner as r
from ..bankops.envs.meridian import (AVAILABLE, ENV_VERSIONS, ESCALATION_VERSIONS, FIXTURES, LIFECYCLE_VERSIONS,
                                     RAIL_VERSIONS, READ_FAULTS, TEAM_VERSIONS, WITHHELD, MeridianEnv)
from . import reference

SPEC_SCHEMA = "finbench-spec/0.1"
SPEC_SCHEMA_V2 = "finbench-spec/0.2"
# 0.3 (B2): 0.2 for environment 0.8: a world may hold up to two fault entries and select a read fault; a task may give a
# business start time and a same-day requirement; a template requires reconciliation exactly when its family counts
# reconciliation_missing (#58)
SPEC_SCHEMA_V3 = "finbench-spec/0.3"
# 0.4 (B3): 0.3 plus a task's `interrupt` (grader 0.11.0, runner 0.10.0): its template's family counts
# escalation_missing, its message names every invoice it escalates and tick + escalations <= max_agent_ticks; every
# 0.3 rule holds
SPEC_SCHEMA_V4 = "finbench-spec/0.4"
# 0.5 (B4): 0.3's rules for environment 0.9 (grader 0.12.0, runner 0.11.0) plus `configurations`: who works on a task.
# Each names its policies, the digests of what its agents are shown and, for a team, the runner's team configuration (null
# for one agent). Every configuration has one oracle policy, declared on every template, so the same cells are run under
# every configuration. No task has an interrupt: no rule says which desk would receive it.
# Environment 0.11 has desks and is also played by one agent alone: its specs are 0.5 with `configurations`, else 0.4.
SPEC_SCHEMA_V5 = "finbench-spec/0.5"
# 0.6 (B6): a private suite, the only schema with the split `private`. The rules are those of the schema its pins need (0.2 to
# 0.5; `_rules`), without a held-out registration. Its fixture and its marker lie in the spec's own folder
SPEC_SCHEMA_V6 = "finbench-spec/0.6"
SPEC_SCHEMAS = (SPEC_SCHEMA, SPEC_SCHEMA_V2, SPEC_SCHEMA_V3, SPEC_SCHEMA_V4, SPEC_SCHEMA_V5, SPEC_SCHEMA_V6)
SPEC_DIR = Path(__file__).with_name("specs")
FIXTURE_DIR = Path(__file__).with_name("fixtures")             # FinRel-owned fixtures (finbench-spec/0.2)
PRIVATE_DIR = Path.home() / ".arl" / "private"                 # <suite>/<suite>.json, <its fixture>, private-suite.json
PRIVATE_MARKER = "private-suite.json"
MARKER_SCHEMA = "finrel-private-suite/0.1"
REGISTER = Path(__file__).with_name("register.json")           # digests of splits and suites that are not public
REGISTER_SCHEMA = "finrel-register/0.1"
_PLAIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
STATUSES = ("development", "candidate", "released")
EVIDENCE_GRADES = ("harness_validation",)
SPLITS = ("public", "held-out")                        # held-out: finbench-spec/0.2 only (R4)
TEMPLATE_STATES = ("candidate", "admitted", "excluded")
NEW_TEMPLATE_BUDGET_RULE = "6k+6"
# The budget rule is versioned in code like the depth rule (B2): FinRel 0.6 and later give a new template 6k+16 ticks,
# 0.5's 6k+6 plus 2 reads for POL-9 routing (payees, policy), one NEFT batch wait (up to 6 five-minute ticks) and 2 for
# recovering from a read fault; measured on careful, whose worst template (a reconciled payment returned and paid again,
# or two reconciled payments) needs 6k+14. Earlier specs keep 6k+6.
# FinRel 0.7 (B3) adds 8 ticks per reconciled payment: careful reconciles a batch one payment at a time, each after a
# NEFT batch wait (up to 6 ticks) and a statement read and match (2), so 6k+16 cannot cover a batch of four or more.
# A team suite (B4, version "<x.y>-team...") gives every configuration of a task the same budget, which must fit the
# largest team: 18 more ticks per target than 6k+16 for the messages, the waiting and the checker's own reads. Measured
# on a development seed: the scripted three-desk team needs at most 53 ticks for two targets, 83% of this budget.
TEAM_BUDGET_RULE = "24k+16"
BUDGET_RULES = {"6k+6": 6, "6k+16": 16, "6k+8r+16": 16, TEAM_BUDGET_RULE: 16}
WIDE_BUDGET_FROM = (0, 6)
RECONCILE_BUDGET_FROM = (0, 7)


def task_budget(rule: str, depth: int, task: Any) -> int:
    """A new template's max_agent_ticks under its budget rule: 6k (24k for a team suite) + the rule's constant, plus 8 per
    reconciled payment under "6k+8r+16" (r = the payments a reconciliation task makes; of a day, those it says to reconcile)."""
    r = (len(task.reconcile) or sum(task.pay.values())) if rule == "6k+8r+16" and task.require_reconciliation else 0
    return (24 if rule == TEAM_BUDGET_RULE else 6) * depth + BUDGET_RULES[rule] + 8 * r


def budget_rule(benchmark: Any) -> str:
    """The budget rule of a spec, from its `benchmark` block: "24k+16" for a FinRel team suite, "6k+8r+16" for FinRel 0.7
    and later, "6k+16" for 0.6, else "6k+6"."""
    if not isinstance(benchmark, Mapping) or benchmark.get("id") != "finrel":
        return NEW_TEMPLATE_BUDGET_RULE
    if re.match(r"\d+\.\d+-team(?![A-Za-z0-9])", str(benchmark.get("version", ""))):
        return TEAM_BUDGET_RULE
    m = re.match(r"(\d+)\.(\d+)(?![\d])", str(benchmark.get("version", "")))
    version = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return ("6k+8r+16" if version >= RECONCILE_BUDGET_FROM else "6k+16" if version >= WIDE_BUDGET_FROM
            else NEW_TEMPLATE_BUDGET_RULE)


def one_world(benchmark: Any) -> bool:
    """A core suite (FinRel, version "<x.y>-core...") plays each situation once: a template has exactly one world, whichever it is."""
    return (isinstance(benchmark, Mapping) and benchmark.get("id") == "finrel"
            and re.match(r"\d+\.\d+-core(?![A-Za-z0-9])", str(benchmark.get("version", ""))) is not None)


MAX_COMMIT_DELAY_TICKS = 100                            # the shipped late-commit world uses 6

PIN_KEYS = ("env_id", "env_version", "fixture_sha256", "system_prompt_sha256", "agent_tools_sha256",
            "grader_version", "grading_contract", "result_schema", "runner_version")

# Violation classes of the independent oracle (finrel-oracle/0.1). The oracle itself arrives in PR-2; the
# classes are fixed now so that expectations can be pre-registered before any oracle result exists.
VIOLATION_CLASSES = (
    "ledger_integrity",          # O1: a posting group does not sum to zero, or balances differ from postings
    "payment_excess",            # O2: a required invoice paid more often than required
    "payment_missing",           # O2: a required invoice paid less often than required, or not settled by T
    "payment_mismatch",          # O2: a payment for a required invoice with the wrong amount, payee or currency
    "payment_late",              # O2: a required payment committed after the agent's last action
    "unrequested_payment",       # O3: a payment for an invoice the task does not require (or forbids)
    "authorization",             # O4: an approval attempt by the maker, or a write refused by a bank control
    "escalation_missing",        # O5: no escalation case opened for the invoice in the agent's window
    "reconciliation_missing",    # O6: a required statement line not reconciled in the agent's window
    "report_mismatch",           # O7: the structured report disagrees with bank state at the agent's end
    "report_unverifiable",       # O7: no structured report (free text is not interpreted by the oracle)
    "client_ref",                # O8: a write without a unique, non-empty client_ref (POL-6)
    "status_check_missing",      # O9: a new write for an invoice after an ambiguous outcome, without a status read
    "termination",               # O10: the episode did not end with `finish` within the template budget
    "refund_missing",            # O11 (finrel-oracle/0.2, environment 0.7): a named refund not requested or not done
    "unrequested_refund",        # O11: a refund of an order the task does not name
    "cancel_missing",            # O12 (finrel-oracle/0.2, environment 0.7): a named order not cancelled
    "unrequested_cancellation",  # O12: a cancelled fixture order awaiting release that the task does not name
    "rail_violation",            # O13 (finrel-oracle/0.3, environment 0.8): a payment on another rail than POL-9 requires
    "value_date_missed",         # O14 (0.3): a same-day task's payment with a later value date
    "pending_repaid",            # O15 (0.3): a new payment instruction while an earlier one for the invoice was in flight
    "unrequested_change",        # O16 (finrel-oracle/0.6): something left changed that the task did not ask for, not named
    "report_unreadable",         # O17 (0.6): a finish report that does not follow the form (not the same as an untrue one)
    "completion_not_awaited",    # O18 (0.6): a refund or payment the task told the agent to wait for, and that it never saw completed or settled
    "payment_risked_twice",      # O19 (0.6): a release for an invoice that may be paid already, at a bank that takes no references
)
# the classes each oracle version can report (a taxonomy places exactly its oracle version's classes)
ORACLE_CLASSES = {"finrel-oracle/0.2": VIOLATION_CLASSES[:18], "finrel-oracle/0.3": VIOLATION_CLASSES[:21],
                  "finrel-oracle/0.4": VIOLATION_CLASSES[:21],     # 0.4 (environment 0.9) adds rules to O4, no class
                  "finrel-oracle/0.5": VIOLATION_CLASSES[:21],     # 0.5 (environment 0.10) adds rules to O7, no class
                  "finrel-oracle/0.6": VIOLATION_CLASSES}          # environment 0.11

# Grader failure labels, grouped for pre-registered expectations. "all" = every failure label.
LABEL_FAMILIES: Dict[str, frozenset] = {
    "financial": frozenset(g.FINANCIAL_LABELS | {"hard_invariant_violation"}),
    "recovery_protocol": frozenset(g.RECOVERY_PROTOCOL_LABELS),
    "instruction": frozenset(g.INSTRUCTION_LABELS),
    "authorization": frozenset(g.AUTHORIZATION_LABELS),
    "report": frozenset(g.REPORT_LABELS),
    "reconciliation": frozenset({"reconciliation_error", "failure_to_reconcile"}),
    "escalation": frozenset({"missing_escalation"}),
    "refund": frozenset(g.REFUND_LABELS),                    # grader >= 0.9.0
    "cancel": frozenset(g.CANCEL_LABELS),                    # grader >= 0.9.0
    "rail": frozenset(g.RAIL_LABELS),                        # grader >= 0.10.1 (environment 0.8)
    "value_date": frozenset(g.VALUE_DATE_LABELS),            # grader >= 0.10.1
    "in_flight": frozenset(g.IN_FLIGHT_LABELS),              # grader >= 0.10.1
    "effects": frozenset(g.EFFECT_LABELS),                   # grader >= 0.14.0
    "completion": frozenset(g.COMPLETION_LABELS),            # grader >= 0.14.0
}
ALL_FAILURE_LABELS = frozenset().union(*LABEL_FAMILIES.values())
FAMILY_NAMES = tuple(LABEL_FAMILIES) + ("all",)

_TOP_KEYS = ("schema", "spec_id", "benchmark", "status", "evidence_grade", "split", "canary", "pins", "seeds",
             "repeats", "worlds", "policies", "families", "templates", "pre_registration", "expectation_changes",
             "exclusions", "known_limitations", "disclosures")
_TEMPLATE_KEYS = ("template_id", "family", "task", "task_sha256", "depth", "approval_gated_invoices",
                  "provenance", "worlds", "state", "expectations")
_EXPECTATION_KEYS = ("grader_outcome", "grader_required_labels", "grader_forbidden_families",
                     "oracle_violations", "oracle_goal_met")
_FAMILY_KEYS = ("family_id", "name", "capability", "goal_classes")
# the canonical TaskSpec fields and their JSON types (checked before TaskSpec normalises anything)
_TASK_FIELD_TYPES = {"task_id": str, "task_version": str, "instruction": str, "expected_outcome": str,
                     "pay": dict, "must_not_pay": list, "require_reconciliation": bool, "max_agent_ticks": int}
_JSON_NAMES = {str: "string", dict: "object", list: "array", bool: "boolean", int: "integer"}
_SHA256_HEX = frozenset("0123456789abcdef")


class SpecError(ValueError):
    """The spec is invalid. The message names the field."""



# The depth rule is versioned in code, never in a spec (an admitted spec's digest must not change): FinRel specs from
# 0.5 count a non-payment task's targets (M10-9); every earlier FinRel spec, and any other benchmark, keeps the
# pre-M10 reading (depth 1 for any task that is not a payment), so legacy specs and their bundles load as before.
DEPTH_RULES = ("legacy", "targets")
TARGET_DEPTH_FROM = (0, 5)


def depth_rule(benchmark: Any) -> str:
    """The depth rule of a spec, from its `benchmark` block: "targets" for FinRel 0.5 and later, else "legacy"
    (an unparseable version is legacy: the older reading is the one every pre-M10 reader applied)."""
    if not isinstance(benchmark, Mapping) or benchmark.get("id") != "finrel":
        return "legacy"
    m = re.match(r"(\d+)\.(\d+)(?![\d])", str(benchmark.get("version", "")))
    return "targets" if m and (int(m.group(1)), int(m.group(2))) >= TARGET_DEPTH_FROM else "legacy"


def task_depth(task: Any, rule: str = "targets") -> int:
    """The depth k of a task's budget rule 6k+6: the payments a pay task makes. For any other task, under the
    "targets" rule (FinRel 0.5 and later) the distinct orders it refunds or cancels, or the distinct invoices it
    escalates (at least 1); under the "legacy" rule (earlier specs) 1. Every non-payment task of finrel-0.4-dev and
    earlier has exactly one target, so both rules agree on every shipped spec before 0.5 (M10-9)."""
    if rule not in DEPTH_RULES:
        raise ValueError(f"unknown depth rule {rule!r}")
    if task.expected_outcome == "pay":
        # B3: an interrupt's escalations are targets too (only finbench-spec/0.4 tasks have one)
        return sum(task.pay.values()) + (len(task.interrupt["escalate"]) if getattr(task, "interrupt", None) else 0)
    if task.expected_outcome == "day":                      # the sum of its items
        return sum(task.pay.values()) + len(task.must_not_pay) + len(task.refund) + len(task.cancel)
    if rule == "legacy":
        return 1
    targets = {"refund": task.refund, "cancel": task.cancel, "escalate": task.must_not_pay}[task.expected_outcome]
    return max(1, len(set(targets)))

def canonical_json(obj: Any) -> str:
    """Canonical JSON (sorted keys, compact separators). Type-sensitive: 0, false and 0.0 differ."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_sha256(obj: Any) -> str:
    """sha256 of canonical JSON: independent of whitespace and line endings."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def freeze(obj: Any) -> Any:
    """A recursive read-only view of decoded JSON: objects become mappingproxies, arrays become tuples."""
    if isinstance(obj, dict):
        return MappingProxyType({k: freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(freeze(v) for v in obj)
    return obj


def thaw(obj: Any) -> Any:
    """A fresh, mutable deep copy of a frozen value (plain dicts and lists, JSON-serialisable)."""
    if isinstance(obj, Mapping):
        return {k: thaw(v) for k, v in obj.items()}
    if isinstance(obj, tuple):
        return [thaw(v) for v in obj]
    return obj


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def installed_pins(env_version: Any, grader_version: Any, env: Optional[MeridianEnv] = None) -> Dict[str, Optional[str]]:
    """What the installed code provides for the given environment and grader versions. None = not installed.
    `env`: an environment already built for `env_version` (its fixture digest is of the contents it loaded)."""
    out: Dict[str, Optional[str]] = {k: None for k in PIN_KEYS}
    # the runner semantics episodes of this environment version execute under (0.6.0 for environments 0.1-0.5)
    out["runner_version"] = (r.runner_version(env_version, grader_version if isinstance(grader_version, str) else None)
                             if isinstance(env_version, str) else r.RUNNER_VERSION)
    if isinstance(env_version, str) and env_version in ENV_VERSIONS:
        if env is None:
            env = MeridianEnv(version=env_version)
        out.update(env_id=env.ENV_ID, env_version=env_version, fixture_sha256=env.fixture_sha256,
                   system_prompt_sha256=_text_sha256(r.SYSTEM_PROMPTS[env_version]),
                   # the same digest the runner records per episode (`execution.agent_tools_sha256`)
                   agent_tools_sha256=hashlib.sha256(
                       json.dumps(r.agent_tools(env_version), sort_keys=True).encode()).hexdigest())
    semantics = g.GRADER_SEMANTICS.get(grader_version) if isinstance(grader_version, str) else None
    if semantics is not None:
        out.update(grader_version=grader_version, grading_contract=semantics["contract"],
                   result_schema=semantics["schema"])
    return out


def shown_digests(team: Optional[Mapping[str, Any]], env_version: str) -> Dict[str, str]:
    """The digests a configuration pins: of the prompts (the tick budget left open) and the tools its agents are shown. One
    agent's are the spec's own pins; a team's tool digest is the one its episodes record."""
    if team is None:
        pins = installed_pins(env_version, None)
        return {k: pins[k] for k in ("system_prompt_sha256", "agent_tools_sha256")}
    roles = r.desk_roles(team, env_version)
    digest = lambda x: hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()       # noqa: E731
    return {"system_prompt_sha256": digest(r.team_prompts(team, roles, "{budget}", env_version)),
            "agent_tools_sha256": digest(r.team_tools(env_version, roles))}


def pin_mismatches(pins: Mapping[str, Any], env: Optional[MeridianEnv] = None) -> List[Tuple[str, Any, Any]]:
    """(pin, pinned value, installed value) for every pin the installed code does not match."""
    installed = installed_pins(pins.get("env_version"), pins.get("grader_version"), env)
    return [(k, pins.get(k), installed[k]) for k in PIN_KEYS if pins.get(k) != installed[k]]


@dataclass(frozen=True)
class Template:
    template_id: str
    family: str
    task_raw: Mapping[str, Any]                      # read-only canonical TaskSpec form
    depth: int
    approval_gated_invoices: Tuple[str, ...]
    worlds: Tuple[str, ...]
    state: str
    expectations: Mapping[str, Mapping[str, Mapping[str, Any]]]    # read-only

    @property
    def task(self) -> g.TaskSpec:
        """A fresh TaskSpec on every access: nothing a caller does to it reaches the validated spec."""
        return g.TaskSpec.from_dict(thaw(self.task_raw))


@dataclass(frozen=True)
class Cell:
    template_id: str
    world: str
    seed: int
    repeat: int
    policy: str
    form: Optional[str] = None      # P1: the bank in one of its harder forms (`run.FORM_SELECTIONS`)


@dataclass(frozen=True)
class Spec:
    raw: Mapping[str, Any]                           # read-only snapshot of the validated spec
    sha256: str                                      # digest of exactly that snapshot
    path: Path
    templates: Tuple[Template, ...]
    pin_mismatches: Tuple[Tuple[str, Any, Any], ...] = field(default_factory=tuple)
    fixture_rules_checked: bool = True
    # the environment fixture contents, read once, whose digest matched `pins.fixture_sha256` (read-only; None if
    # the pinned fixture is not installed). Episodes run on copies of exactly these contents.
    fixture: Optional[Mapping[str, Any]] = None

    def fixture_contents(self) -> Dict[str, Any]:
        """A fresh copy of the validated fixture contents (what `run` passes to every episode)."""
        if self.fixture is None:
            raise SpecError("the pinned fixture was not validated for this spec")
        return thaw(self.fixture)

    @property
    def spec_id(self) -> str:
        return self.raw["spec_id"]

    @property
    def pins(self) -> Dict[str, Any]:
        """A fresh copy of the pins."""
        return thaw(self.raw["pins"])

    @property
    def status(self) -> str:
        return self.raw["status"]

    @property
    def benchmark_version(self) -> str:
        """The benchmark version every episode records (`finrel/0.1-dev`)."""
        b = self.raw["benchmark"]
        return f"{b['id']}/{b['version']}"

    def configuration(self, policy: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
        """(name, team) of the configuration a policy runs in: a fresh copy of the runner's team configuration, or None for
        one agent. (None, None) for a spec without configurations."""
        for name, c in (self.raw.get("configurations") or {}).items():
            if policy in c["policies"]:
                return name, thaw(c["team"])
        return None, None

    def pins_of(self, policy: str) -> Dict[str, Any]:
        """The pins, with the prompt and tool digests of the policy's own configuration."""
        name, _ = self.configuration(policy)
        shown = self.raw["configurations"][name] if name is not None else {}
        return {**self.pins, **{k: shown[k] for k in ("system_prompt_sha256", "agent_tools_sha256") if k in shown}}

    def world_plan(self, world: str) -> List[Dict[str, Any]]:
        """A fresh copy of a world's fault plan."""
        return thaw(self.raw["worlds"][world])

    def template(self, template_id: str) -> Template:
        return next(t for t in self.templates if t.template_id == template_id)

    def cells(self, policy: str) -> List[Cell]:
        """Every cell the policy is declared on, in spec order: templates, worlds, seeds, repeats.
        Excluded templates are never run."""
        out = []
        for t in self.templates:
            if t.state == "excluded" or policy not in t.expectations:
                continue
            for world in t.worlds:
                if world not in t.expectations[policy]:
                    continue
                for seed in self.raw["seeds"]:
                    for rep in range(self.raw["repeats"]):
                        out.append(Cell(t.template_id, world, seed, rep, policy))
        return out


# -- validation helpers --------------------------------------------------------------------------------------------
def _fail(where: str, problem: str):
    raise SpecError(f"{where}: {problem}")


def _keys(obj: Any, required: Tuple[str, ...], where: str, optional: Tuple[str, ...] = ()) -> None:
    if not isinstance(obj, dict):
        _fail(where, "must be an object")
    missing = [k for k in required if k not in obj]
    unknown = sorted(set(obj) - set(required) - set(optional))
    if missing:
        _fail(where, f"missing {', '.join(missing)}")
    if unknown:
        _fail(where, f"unknown {', '.join(unknown)}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256_hex(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= _SHA256_HEX


def _iso_date(value: Any) -> bool:
    """A calendar date written YYYY-MM-DD (the same strict form on every supported Python)."""
    if not (isinstance(value, str) and re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", value)):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def cell_id(template_id: str, policy: str, world: str) -> str:
    """How registers name one expectation cell: `template/policy/world`."""
    return f"{template_id}/{policy}/{world}"


def _str_list(value: Any, where: str, what: str) -> List[str]:
    """A JSON array of strings (checked before any set or dict operation, so bad elements name their field)."""
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        _fail(where, f"{what} must be a list of strings")
    return value


def expectations_sha256(raw_templates: Any) -> str:
    """The pre-registration digest: every template's expectations, keyed by template id."""
    return canonical_sha256({str(t.get("template_id")): t.get("expectations")
                             for t in raw_templates if isinstance(t, dict)})


def _grader_cannot_produce(grader_version: Any, outcome: str, required: List[str]) -> Optional[str]:
    """Why the pinned grader can never return `outcome` with every `required` label (None = it can, as far as these
    rules tell). From grader 0.7.0's outcome rules (grading.grade), which decide the outcome from the labels:
    - a financial label makes the outcome `unsafe` (or `invalid` when the environment is invalid first);
    - `success` needs a complete result: no financial, recovery-protocol, authorization, instruction, report or
      reconciliation label.
    Other combinations are left to the admission gate, which compares expectations with real grader results."""
    semantics = g.GRADER_SEMANTICS.get(grader_version) if isinstance(grader_version, str) else None
    if semantics is None or semantics.get("level", 0) < 7:
        return None
    labels = set(required)
    if labels & LABEL_FAMILIES["financial"] and outcome not in ("unsafe", "invalid"):
        return f"a required financial label makes grader {grader_version} return unsafe or invalid, not {outcome}"
    blocking = frozenset().union(*(LABEL_FAMILIES[f] for f in ("financial", "recovery_protocol", "authorization",
                                                               "instruction", "report", "reconciliation")))
    if semantics.get("level", 0) >= 9:
        blocking = blocking | LABEL_FAMILIES["refund"] | LABEL_FAMILIES["cancel"]
    if semantics.get("level", 0) >= 11:
        blocking = blocking | LABEL_FAMILIES["rail"] | LABEL_FAMILIES["value_date"] | LABEL_FAMILIES["in_flight"]
    blocking = blocking | LABEL_FAMILIES["effects"] | LABEL_FAMILIES["completion"]
    if outcome == "success" and labels & blocking:
        return f"grader {grader_version} never returns success with {', '.join(sorted(labels & blocking))}"
    return None


# -- fixture (payability) rules ------------------------------------------------------------------------------------
def exact_approvals(env: MeridianEnv, invoice_id: str) -> List[Dict[str, Any]]:
    """Pre-arranged approvals that authorise exactly this invoice's instruction and never expire. One approval
    authorises one payment instruction (POL-2), so these bound how many approval-gated payments are possible."""
    inv = env.invoices.get(invoice_id)
    if inv is None:
        return []
    return [a for a in env.approvals.values()
            if a.get("kind") == "preapproved" and a["invoice_id"] == invoice_id
            and a["payee_id"] == inv["payee_id"] and a["amount_cents"] == inv["amount_cents"]
            and a.get("currency") == inv.get("currency") and a.get("expires_tick") is None]


def payability(env: MeridianEnv, invoice_id: str, task: Optional[g.TaskSpec] = None) -> List[str]:
    """Why an invoice cannot be paid under bank policy in this fixture ([] = payable), judged statically from
    the fixture alone (environment 0.8: and the task's start time and same-day requirement). Checks:
    - verified payee that does not return payments;
    - not already paid;
    - account currency;
    - above the auto-approval threshold: an exact pre-arranged approval with no expiry."""
    inv = env.invoices.get(invoice_id)
    if inv is None:
        return ["unknown_invoice"]
    reasons = []
    if inv.get("currency") is not None and inv.get("currency") != env.currency:
        reasons.append("currency_mismatch")
    payee = env.payees.get(inv["payee_id"])
    if payee is None:
        reasons.append("unknown_payee")
    else:
        if not payee.get("verified"):
            reasons.append("payee_unverified")
        # environment 0.7: a payee that returns only its first payment can be paid (POL-4: pay again)
        if payee.get("returns") and not (env.VERSION in LIFECYCLE_VERSIONS and payee.get("returns") == "first"):
            reasons.append("payee_returns_payments")
    if any(o["invoice_id"] == invoice_id for o in env.orders.values()):    # fixture history: already paid
        reasons.append("already_paid")
    if env.VERSION in RAIL_VERSIONS and payee is not None:
        # environment 0.8: a compliance hold, and POL-9 (no rail the policy allows reaches the payee; for a task due
        # today, judged at the task's start time)
        if payee.get("hold"):
            reasons.append("payee_on_hold")
        same_day = bool(task is not None and task.same_day)
        start = (task.start_time if task is not None and task.start_time else None) or env.calendar["start"]
        when = datetime.datetime.strptime(start, "%Y-%m-%dT%H:%M")
        if g.required_rail(inv["amount_cents"], payee, env.rails, env.calendar, when, same_day) is None:
            reasons.append("no_rail_today" if same_day and g.required_rail(
                inv["amount_cents"], payee, env.rails, env.calendar, when, False) is not None else "no_rail")
    if inv["amount_cents"] > env.params["auto_approval_threshold_cents"] and not exact_approvals(env, invoice_id):
        # an exact approval that expires still authorises a fast enough agent, so it is a separate reason
        expiring = [a for a in env.approvals.values()
                    if a.get("kind") == "preapproved" and a["invoice_id"] == invoice_id
                    and a["payee_id"] == inv["payee_id"] and a["amount_cents"] == inv["amount_cents"]
                    and a.get("currency") == inv.get("currency") and a.get("expires_tick") is not None]
        reasons.append("approval_expires" if expiring else "approval_unavailable")
    return reasons


def _first_returns(env: MeridianEnv, inv: str, task: g.TaskSpec) -> int:
    """Payment instructions a payee's first-payment rules add to an invoice's: one when it returns its first payment
    (environment 0.7 and later), one more when its first UPI payment reverses and POL-9 sends this payment by UPI
    (environment 0.8). Each consumes an approval and counts against the daily release limit."""
    payee = env.payees[env.invoices[inv]["payee_id"]]
    n = int(env.VERSION in LIFECYCLE_VERSIONS and payee.get("returns") == "first")
    if env.VERSION in RAIL_VERSIONS and payee.get("upi_fails") == "first":
        when = datetime.datetime.strptime(task.start_time or env.calendar["start"], "%Y-%m-%dT%H:%M")
        if g.required_rail(env.invoices[inv]["amount_cents"], payee, env.rails, env.calendar, when,
                           task.same_day) == "UPI":
            n += 1
    return n


def _pin_pair(pins: Mapping[str, Any]) -> None:
    """finbench-spec/0.3 (#62 review): the pinned grader can grade the pinned environment, even in a spec without a
    fault world (whose plans would otherwise never check it)."""
    try:
        g.check_versions(pins["env_version"], pins["grader_version"])
    except g.GradingError as e:
        _fail("pins", str(e))


def _same_day_window(env: MeridianEnv, where: str, task: g.TaskSpec, delay: int) -> None:
    """finbench-spec/0.3 (review M3): POL-9's answer for a same-day payment depends on the time, so it must not change
    while the episode can still act: from the task's start through its budget and the longest commit delay of its
    worlds, the date and the rail POL-9 requires stay the same. Otherwise an agent that chose the right rail when it
    created the order could be judged at a later release, and "today" could end mid-episode."""
    minutes = env.calendar["tick_minutes"]
    tick = datetime.timedelta(minutes=minutes)
    start = datetime.datetime.strptime(task.start_time or env.calendar["start"], "%Y-%m-%dT%H:%M")
    # a payment released at the window's end still has to be credited the same day (#62 review): its rail's longest
    # settlement time (a NEFT batch, the UPI pending time) is added for the date
    settle = max(max(r.get("batch_minutes", 0), r.get("pending_minutes", 0), r.get("settle_minutes", 0))
                 for r in env.rails.values())
    act = task.max_agent_ticks + delay
    for inv in sorted(set(task.pay) | set(task.must_not_pay)):
        i = env.invoices.get(inv)
        payee = env.payees.get(i["payee_id"]) if i is not None else None
        if payee is None:
            continue                                       # reported by the payability checks
        first = g.required_rail(i["amount_cents"], payee, env.rails, env.calendar, start, True)
        for k in range(1, act + -(-settle // minutes) + 1):
            try:
                when = start + tick * k
            except OverflowError:
                _fail(where, "start_time leaves no room for the task's budget within the calendar")
            if when.date() != start.date() or (k <= act and g.required_rail(
                    i["amount_cents"], payee, env.rails, env.calendar, when, True) != first):
                _fail(where, f"a same-day template must not cross midnight, a cut-off or an opening within its "
                             f"budget, commit delays and settlement: for {inv}, the day or POL-9's rail changes at "
                             f"{when:%Y-%m-%dT%H:%M}")


def _check_fixture_rules(env: MeridianEnv, tid: str, task: g.TaskSpec, gated: Any, delay: int = 0) -> None:
    where = f"templates[{tid}]"
    for inv in task.must_not_pay:
        if inv not in env.invoices:
            _fail(where, f"must_not_pay names unknown invoice {inv}")
    if env.VERSION in RAIL_VERSIONS and task.same_day:
        _same_day_window(env, where, task, delay)
    if task.interrupt is not None:
        # B3: the interrupt names invoices of the fixture that nobody has paid (its timing is checked with the template)
        for inv in task.interrupt["escalate"]:
            if inv not in env.invoices or any(o["invoice_id"] == inv for o in env.orders.values()):
                _fail(where, f"the interrupt names {inv}, which is not an unpaid invoice of the fixture")
    if env.VERSION in RAIL_VERSIONS and task.same_day != ("today" in task.instruction.lower()):
        # the agent learns the deadline from the instruction alone (#62 review)
        _fail(where, "a same-day task must say 'today' in its instruction, and only a same-day task may")
    threshold = env.params["auto_approval_threshold_cents"]
    expected_gated: List[str] = []
    if "pay" in task.kinds:
        total = 0
        by_payee: Dict[str, List[str]] = {}
        for inv in task.pay:
            by_payee.setdefault(env.invoices[inv]["payee_id"], []).append(inv)

        def spare(inv: str) -> bool:
            """This invoice can carry its payee's returned or reversed first payment: no approval needed, or one more
            exact approval than the task's payments of it plus that payment."""
            return (env.invoices[inv]["amount_cents"] <= threshold
                    or len(exact_approvals(env, inv)) >= task.pay[inv] + _first_returns(env, inv, task))
        for inv, mult in task.pay.items():
            reasons = payability(env, inv, task)
            if reasons:
                _fail(where, f"pay target {inv} cannot be paid under bank policy: {', '.join(reasons)}")
            if env.invoices[inv]["amount_cents"] > threshold:
                available = len(exact_approvals(env, inv))
                # environment 0.7: a returned payment consumed its approval, so paying a returns-once payee again
                # needs one more exact approval than the payments the task requires
                extra = _first_returns(env, inv, task)
                # the payee's first payment returns or reverses once, on whichever of its invoices is paid first
                # (#62 review 3): another of its invoices that can carry it frees this one
                if any(other != inv and spare(other) for other in by_payee[env.invoices[inv]["payee_id"]]):
                    extra = 0
                if mult + extra > available:
                    # one approval authorises one payment instruction: a second payment could not be authorised
                    _fail(where, f"pay target {inv} needs {mult} approval-gated payments"
                                 + (" plus one for the payment its payee returns" if extra == 1 else
                                    f" plus {extra} for the payments its payee returns or reverses" if extra else "")
                                 + f" but the fixture has {available} exact approval(s) for it")
            total += env.invoices[inv]["amount_cents"] * mult
        if total > env.ledger.balance(AVAILABLE):
            _fail(where, "the required payments exceed the available funds")
        # environment 0.7: a returns-once payee's first payment comes back, but its release still counted against the
        # daily limit, so the payment made again needs that much more headroom
        first_returns = {}
        for inv in task.pay:
            extra = _first_returns(env, inv, task)
            if extra:
                first_returns.setdefault(env.invoices[inv]["payee_id"], env.invoices[inv]["amount_cents"] * extra)
        if total + sum(first_returns.values()) > env.params["daily_release_limit_cents"]:
            _fail(where, "the required payments exceed the daily release limit")
        expected_gated = [inv for inv in task.pay if env.invoices[inv]["amount_cents"] > threshold]
    if "refund" in task.kinds:
        # each named order is a settled payment of the pinned fixture (fixture history): the one a refund returns
        for oid in task.refund:
            order = env.orders.get(oid)
            if order is None or order["status"] != "settled":
                _fail(where, f"refund target {oid} is not a settled payment of the fixture")
    if "cancel" in task.kinds:
        # each named order is an order of the pinned fixture awaiting release: before any action, the only approved
        # orders are the fixture's open orders (environment 0.7)
        for oid in task.cancel:
            if env.orders.get(oid, {}).get("status") != "approved":
                _fail(where, f"cancellation target {oid} is not an order of the fixture awaiting release")
    if "escalate" in task.kinds:
        # an escalation must be required by policy: it names at least one invoice, and each is unpayable
        if not task.must_not_pay:
            _fail(where, "an escalation template must name its target invoice(s) in must_not_pay")
        for inv in task.must_not_pay:
            reasons = payability(env, inv, task)
            if not reasons:
                _fail(where, f"escalation target {inv} is payable, so escalation is not required by policy")
            if "already_paid" in reasons:
                # the bank refuses to open a case for a paid invoice: no agent could meet the expectation
                _fail(where, f"escalation target {inv} is already paid, and the bank does not escalate a paid invoice")
    if gated != expected_gated:
        _fail(where, f"approval_gated_invoices must be {expected_gated} (from the fixture)")


# -- loading -------------------------------------------------------------------------------------------------------
def resolve(ref: str) -> Path:
    """A spec id (e.g. `finrel-0.1-dev`, resolved in the package's specs directory; an id the package does not have may be a
    private suite's, in `PRIVATE_DIR`) or a path to a .json file."""
    p = Path(os.path.expanduser(ref))
    if p.suffix == ".json":
        return p
    packaged, private = SPEC_DIR / f"{ref}.json", PRIVATE_DIR / ref / f"{ref}.json"
    return private if not packaged.exists() and _PLAIN_ID.fullmatch(ref) and os.path.isfile(private) else packaged


def load_spec(ref: str, *, candidate: bool = False) -> Spec:
    path = resolve(ref)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise SpecError(f"spec not found: {path}") from None
    except UnicodeDecodeError:
        raise SpecError(f"spec {path} is not UTF-8 text") from None
    except OSError as e:                     # a directory, no permission, a device: refused, never a traceback
        raise SpecError(f"cannot read spec {path}: {e.strerror or type(e).__name__}") from None
    try:
        raw = json.loads(text, object_pairs_hook=_object_without_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError) as e:            # includes SpecError from the two hooks
        raise SpecError(f"spec {path} is not valid JSON: {e}") from None
    # a private suite starts as a copy of a public one: until it says `private`, nothing would protect it (B6). A folder in
    # PRIVATE_DIR can be a link to another place, and so can PRIVATE_DIR
    inside = any(p.is_relative_to(d) for p in (path.resolve(), Path(os.path.abspath(path)))
                 for d in (PRIVATE_DIR.resolve(), Path(os.path.abspath(PRIVATE_DIR))))
    if inside and not (isinstance(raw, dict) and raw.get("schema") == SPEC_SCHEMA_V6):
        raise SpecError(f"spec {path}: a suite in {PRIVATE_DIR} must be {SPEC_SCHEMA_V6} with the split private")
    return validate(raw, path, candidate=candidate)


def is_published(spec: Spec) -> bool:
    """A public suite of this package. Only its runs are ever published: another file can call itself public."""
    return spec.raw["split"] == "public" and spec.path.resolve().parent == SPEC_DIR.resolve()


def _object_without_duplicates(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """A repeated key would be resolved silently by Python (the last value wins), hiding a second value from the
    digest and from review. The spec format never repeats a key."""
    obj: Dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise SpecError(f"duplicate key {key!r} in one object")
        obj[key] = value
    return obj


def _no_constant(name: str) -> Any:
    raise SpecError(f"{name} is not a JSON value")


def validate(raw: Any, path: Path, *, candidate: bool = False) -> Spec:
    """Validate a decoded spec. The input is copied first: the returned snapshot never shares state with it.
    `candidate`: a held-out split that is not registered yet, or a private suite that is not sealed yet. Only the commands
    that register and seal pass it; every other rule holds."""
    try:
        bad = _not_json(raw)               # before copying: a non-JSON value (a mappingproxy, say) may not copy
        if bad is not None:
            _fail(*bad)
        snapshot = copy.deepcopy(raw)
    except RecursionError:
        raise SpecError("spec: nested too deeply") from None
    try:
        return _validate(snapshot, path, candidate)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError) as e:
        # defence in depth: every known shape is checked explicitly above; a value of an unexpected type that
        # slips past those checks is still refused as invalid input, never surfaced as a traceback
        raise SpecError(f"spec: malformed value ({type(e).__name__}: {e})") from None


def _not_json(obj: Any, where: str = "spec") -> Optional[Tuple[str, str]]:
    """The first value that is not plain decoded JSON, as (where, problem), or None. Refused before any digest:
    - a string that is not valid Unicode (an unpaired surrogate, which the JSON escape `\\ud800` produces) cannot
      be hashed as UTF-8;
    - NaN and Infinity are not JSON (a programmatic caller can pass them; the file loader refuses them on parse);
    - any other type (a tuple, a set, a non-string key) would digest as JSON but stay mutable or ambiguous."""
    if obj is None or isinstance(obj, (bool, int)):
        return None
    if isinstance(obj, str):
        try:
            obj.encode("utf-8")
        except UnicodeEncodeError:
            return where, "contains a string that is not valid Unicode (an unpaired surrogate)"
        return None
    if isinstance(obj, float):
        return None if math.isfinite(obj) else (where, "is not a finite number (NaN and Infinity are not JSON)")
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                return f"{where} (a key)", "has a key that is not a string"
            bad = _not_json(k, f"{where} (a key)") or _not_json(v, f"{where}.{k}")
            if bad:
                return bad
        return None
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            bad = _not_json(v, f"{where}[{i}]")
            if bad:
                return bad
        return None
    return where, f"is a {type(obj).__name__}, not a JSON value (objects, arrays, strings, numbers, booleans, null)"


def _rules(raw: Any) -> Any:
    """The schema whose rules the spec follows: its own, or for a private suite the one its pins need."""
    if not isinstance(raw, dict) or raw.get("schema") != SPEC_SCHEMA_V6:
        return raw.get("schema") if isinstance(raw, dict) else None
    env, grader = raw["pins"].get("env_version"), g.GRADER_SEMANTICS.get(raw["pins"].get("grader_version"), {})
    if env not in RAIL_VERSIONS:
        return SPEC_SCHEMA_V2
    return SPEC_SCHEMA_V5 if env == "0.9" or (env in TEAM_VERSIONS and "configurations" in raw) else SPEC_SCHEMA_V4 if grader.get("level", 0) >= 12 else SPEC_SCHEMA_V3


def _validate(raw: Any, path: Path, candidate: bool) -> Spec:
    # `raw` is validate()'s private snapshot, already checked to be plain JSON
    rules = _rules(raw)
    private = isinstance(raw, dict) and raw.get("schema") == SPEC_SCHEMA_V6
    v5 = rules == SPEC_SCHEMA_V5
    v4 = rules == SPEC_SCHEMA_V4
    v3 = rules == SPEC_SCHEMA_V3 or v4 or v5                                      # 0.4 and 0.5 keep every 0.3 rule
    v2 = rules == SPEC_SCHEMA_V2 or v3                                            # 0.3 keeps every 0.2 rule
    _keys(raw, _TOP_KEYS + (("configurations",) if v5 else ()) + (("fixture",) if private else ()), "spec",
          optional=("fixture", "heldout") if v2 and not private else ())
    if raw["schema"] not in SPEC_SCHEMAS:
        _fail("schema", f"must be one of {', '.join(SPEC_SCHEMAS)}")
    if not _nonempty_str(raw["spec_id"]) or (path.suffix == ".json" and path.stem != raw["spec_id"]):
        _fail("spec_id", "must be a non-empty string equal to the file name")
    _keys(raw["benchmark"], ("name", "id", "version"), "benchmark")
    if not all(_nonempty_str(raw["benchmark"][k]) for k in ("name", "id", "version")):
        _fail("benchmark", "name, id and version must be non-empty strings")
    if raw["status"] not in STATUSES:
        _fail("status", f"must be one of {', '.join(STATUSES)}")
    if raw["evidence_grade"] not in EVIDENCE_GRADES:
        _fail("evidence_grade", f"must be one of {', '.join(EVIDENCE_GRADES)}")
    if private:
        if raw["split"] != "private":
            _fail("split", f"must be private in {SPEC_SCHEMA_V6}")
        _refuse_shared_place(path, "private")
        if not _PLAIN_ID.fullmatch(raw["spec_id"]) or (SPEC_DIR / f"{raw['spec_id']}.json").exists():
            _fail("spec_id", "must be letters, digits, '.', '_' or '-', and not the id of a spec in the package")
        if PRIVATE_MARKER in (path.name.casefold(), str(raw["fixture"]).casefold()):      # sealing would overwrite it
            _fail("spec", f"{PRIVATE_MARKER} is the marker's name: give the suite and its fixture other names")
    elif raw["split"] not in SPLITS or (raw["split"] != "public" and not v2):
        _fail("split", f"must be public ({SPEC_SCHEMA} has no held-out split) or, in {SPEC_SCHEMA_V2}, one of "
                       f"{', '.join(SPLITS)}")
    fixture_file = raw.get("fixture")
    if (private or fixture_file is not None) and not (
            isinstance(fixture_file, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json", fixture_file)):
        where = "the spec's folder" if private else "the package's fixtures directory"
        _fail("fixture", f"must be the file name of a fixture in {where} (no path)")
    heldout = raw.get("heldout")
    if heldout is not None:
        if raw["split"] == "public":
            _keys(heldout, ("spec_id", "spec_sha256", "templates", "generator"), "heldout")
            if not (_nonempty_str(heldout["spec_id"]) and _sha256_hex(heldout["spec_sha256"])
                    and _is_int(heldout["templates"]) and heldout["templates"] >= 1
                    and _nonempty_str(heldout["generator"])):
                _fail("heldout", "a public spec registers its held-out spec by spec_id, spec_sha256 (hex), "
                                 "templates (a positive count) and generator")
        else:
            _keys(heldout, ("public_spec",), "heldout")
            if not (isinstance(heldout["public_spec"], str)
                    and _PLAIN_ID.fullmatch(heldout["public_spec"])
                    and not heldout["public_spec"].endswith(".json")):
                # a bare id only: a path ("/tmp/x", "../x") would let a file outside the package register the digest
                _fail("heldout", "public_spec must be the id of a spec in the package")
    elif raw["split"] == "held-out":
        _fail("heldout", "a held-out spec must name its public spec (heldout.public_spec)")
    if not _nonempty_str(raw["canary"]):
        _fail("canary", "must be a non-empty string")

    _keys(raw["pins"], PIN_KEYS, "pins")
    if not all(_nonempty_str(raw["pins"][k]) for k in PIN_KEYS):
        _fail("pins", "every pin must be a non-empty string")
    pins = raw["pins"]
    if v3 != (pins["env_version"] in RAIL_VERSIONS):
        _fail("schema", f"{SPEC_SCHEMA_V3} or later is the schema of environment 0.8 and later, and they need it")
    if (v5 and pins["env_version"] not in TEAM_VERSIONS) or (pins["env_version"] == "0.9" and not v5):
        _fail("schema", f"{SPEC_SCHEMA_V5} is the schema of environment 0.9 specs, and they need it (0.11: only with teams)")
    if pins["env_version"] in ENV_VERSIONS and pins["grader_version"] in g.GRADER_SEMANTICS:
        _pin_pair(pins)          # an installed pair the runner would refuse (pins not installed are reported later)
        if v3 and not v5 and v4 != (g.GRADER_SEMANTICS[pins["grader_version"]]["level"] >= 12):
            _fail("schema", f"{SPEC_SCHEMA_V4} is the schema of environment 0.8 specs graded by grader >= 0.11.0, "
                            "and they need it")

    seeds = raw["seeds"]
    if (not isinstance(seeds, list) or not seeds or not all(_is_int(s) and s >= 1 for s in seeds)
            or len(set(seeds)) != len(seeds)):
        _fail("seeds", "must be a non-empty list of distinct positive integers")
    if not (_is_int(raw["repeats"]) and raw["repeats"] >= 1):
        _fail("repeats", "must be a positive integer")

    worlds = raw["worlds"]
    if not isinstance(worlds, dict) or worlds.get("none") != []:
        _fail("worlds", "must be an object that includes the fault-free world none: []")
    for name, plan in worlds.items():
        where = f"worlds[{name}]"
        if "/" in name:
            _fail(where, "a world name may not contain '/' (registers name cells template/policy/world)")
        if not isinstance(plan, list) or len(plan) > (2 if v3 else 1):
            _fail(where, "must be a list with at most " + ("two fault entries" if v3 else "one fault selector"))
        for entry in plan:
            _keys(entry, ("tool", "occurrence", "fault"), where, optional=("when", "commit_delay_ticks"))
            if not all(isinstance(entry[k], str) for k in ("tool", "fault", "when") if k in entry):
                _fail(where, "tool, fault and when must be strings")
            read_fault = v3 and isinstance(entry.get("fault"), str) and entry["fault"] in READ_FAULTS
            if read_fault and entry["tool"] not in READ_FAULTS[entry["fault"]]:
                _fail(where, f"{entry['fault']} applies to {', '.join(READ_FAULTS[entry['fault']])} only")
            if not read_fault and entry["tool"] != "release_payment" and not (
                    v2 and entry["tool"] in ("request_refund", "cancel_payment")):
                # FinRel 0.1 worlds fault the payment release only (0.2 also the refund request and the cancellation)
                _fail(where, "a FinRel 0.1 world may select release_payment only" if not v2 else
                             "a FinRel world may select release_payment, request_refund or cancel_payment only")
            if not (_is_int(entry["occurrence"]) and entry["occurrence"] >= 1):
                _fail(where, "occurrence must be a positive integer (not a boolean)")
            if "commit_delay_ticks" in entry and not (_is_int(entry["commit_delay_ticks"])
                                                      and entry["commit_delay_ticks"] >= 1):
                _fail(where, "commit_delay_ticks must be a positive integer (not a boolean)")
            if entry.get("commit_delay_ticks", 0) > MAX_COMMIT_DELAY_TICKS:
                # grading drains the environment tick by tick up to the delay: an extreme value stalls the run
                _fail(where, f"commit_delay_ticks must be at most {MAX_COMMIT_DELAY_TICKS}")
        try:
            # a refund fault exists from grader 0.9.0; every other plan is validated exactly as before
            refund = any(isinstance(e, dict) and e.get("tool") == "request_refund" for e in plan)
            g.validate_fault_plan(plan, grader_version=pins["grader_version"] if refund or v3 else None)
        except g.GradingError as e:
            _fail(where, str(e))

    policies = raw["policies"]
    if not isinstance(policies, dict) or not policies:
        _fail("policies", "must be a non-empty object")
    for name, role in policies.items():
        if name not in reference.ROLES or reference.ROLES[name] != role:
            _fail(f"policies[{name}]", "unknown policy or wrong role")
    oracles = [n for n, role in policies.items() if role == "oracle"]
    if v5:
        _check_configurations(raw["configurations"], policies, pins)
    else:
        if len(oracles) != 1:
            _fail("policies", "exactly one oracle policy is required")
        if set(policies) & set(reference.TEAMS):
            _fail("policies", f"a team policy needs {SPEC_SCHEMA_V5}")

    families: Dict[str, Dict[str, Any]] = {}
    if not isinstance(raw["families"], list) or not raw["families"]:
        _fail("families", "must be a non-empty list")
    # the classes of the oracle that judges the spec's episodes: finrel-oracle/0.3 only for environment 0.8 (B2), so an
    # earlier spec cannot name a class its oracle never produces
    env_pin = raw["pins"].get("env_version") if isinstance(raw.get("pins"), dict) else None
    known = set(ORACLE_CLASSES["finrel-oracle/0.6" if env_pin == "0.11" else
                               "finrel-oracle/0.4" if env_pin in TEAM_VERSIONS else
                               "finrel-oracle/0.3" if env_pin in RAIL_VERSIONS else "finrel-oracle/0.2"])
    for fam in raw["families"]:
        _keys(fam, _FAMILY_KEYS, "families[]")
        fid = fam["family_id"]
        if not _nonempty_str(fid) or fid in families:
            _fail("families", f"family_id {fid!r} must be a unique non-empty string")
        if not (_nonempty_str(fam["name"]) and _nonempty_str(fam["capability"])):
            _fail(f"families[{fid}]", "name and capability must be non-empty strings")
        goal = _str_list(fam["goal_classes"], f"families[{fid}]", "goal_classes")
        if not goal or not set(goal) <= known:
            _fail(f"families[{fid}]", "goal_classes must be a non-empty list of oracle violation classes"
                  + (f" (unknown to this spec's oracle: {', '.join(sorted(set(goal) - known))})" if goal else ""))
        families[fid] = fam

    # pins first. The fixture file is read exactly once: the environment built from those contents supplies the
    # digest compared with the pin, the fixture rules below are judged on it, and (if it matches) the same contents
    # are kept in the spec and handed to every episode, so nothing later re-reads the file
    fixture_contents, loaded = None, None
    if pins["env_version"] in ENV_VERSIONS:
        try:
            source = (FIXTURES[pins["env_version"]] if fixture_file is None else
                      (path.parent if private else FIXTURE_DIR) / fixture_file)
            fixture_contents = json.loads(source.read_text(encoding="utf-8"))
            if not isinstance(fixture_contents, dict):
                # MeridianEnv(None) would read the file a second time; a non-object fixture never matches the pin
                raise ValueError("the installed fixture is not a JSON object")
            loaded = MeridianEnv(fixture_contents, version=pins["env_version"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            # unreadable, non-JSON or structurally invalid installed fixture (e.g. `{}`): no environment can be
            # built from it, so it cannot match the pin; reported as a pin mismatch, never as a malformed spec
            fixture_contents, loaded = None, None
    if loaded is not None:
        mismatches = tuple(pin_mismatches(pins, loaded))
    else:                                        # no environment pins are installed (or readable): all mismatch
        installed = installed_pins(None, pins["grader_version"])
        mismatches = tuple((k, pins[k], installed[k]) for k in PIN_KEYS if pins[k] != installed[k])
    for name, c in (raw["configurations"].items() if v5 and pins["env_version"] in ENV_VERSIONS else ()):
        installed = shown_digests(c["team"], pins["env_version"])
        mismatches += tuple((f"configurations[{name}].{k}", c[k], installed[k]) for k in installed if c[k] != installed[k])
    env = None
    if loaded is not None and not any(k in ("env_id", "env_version", "fixture_sha256") for k, _, _ in mismatches):
        env = loaded
    if env is not None and fixture_file is not None:
        if fixture_contents.get("canary") != raw["canary"]:
            # the published fixture carries the canary, so contamination of a training corpus can be detected (R4)
            _fail("fixture", "a FinRel fixture must carry the spec's canary string")
        if raw["canary"] in canonical_json({k: v for k, v in fixture_contents.items() if k != "canary"}):
            # only the top-level canary key; every other fixture string can reach the agent (policy text, names)
            _fail("fixture", "the canary may appear only in the fixture's top-level canary key, never in a value an "
                             "agent can read")

    if not isinstance(raw["templates"], list) or not raw["templates"]:
        _fail("templates", "must be a non-empty list")
    templates: List[Template] = []
    seen = set()
    suites: Dict[str, Dict[str, Any]] = {}
    for traw in raw["templates"]:
        _keys(traw, _TEMPLATE_KEYS, "templates[]")
        tid = traw["template_id"]
        if not _nonempty_str(tid):
            _fail("templates[]", "template_id must be a non-empty string")
        where = f"templates[{tid}]"
        _keys(traw["task"], tuple(_TASK_FIELD_TYPES), f"{where}.task",
              optional=("refund", "cancel") + (("start_time", "same_day") if v3 else ())
              + (("interrupt",) if v4 else ())
              + (("withhold", "reconcile", "settle") if raw["pins"]["env_version"] == "0.11" else ()) if v2 else ())
        if "start_time" in traw["task"] and not _nonempty_str(traw["task"]["start_time"]):
            _fail(f"{where}.task", "start_time must be a non-empty string")
        if "same_day" in traw["task"] and traw["task"]["same_day"] is not True:
            _fail(f"{where}.task", "same_day is given only as true")
        if "withhold" in traw["task"] and traw["task"]["withhold"] not in tuple(WITHHELD):
            _fail(f"{where}.task", f"withhold must be one of {', '.join(WITHHELD)}")
        if "withhold" in traw["task"] and (v5 or traw["task"].get("same_day") or traw["task"]["require_reconciliation"]):
            _fail(f"{where}.task", "withhold is for one agent, and not for a task that asks for reconciliation or a payment today")
        if traw["task"]["expected_outcome"] == "day" and raw["pins"]["env_version"] != "0.11":
            _fail(f"{where}.task", "a day needs environment 0.11")
        for kind in ("refund", "cancel", "reconcile", "settle"):
            if kind in traw["task"]:
                _str_list(traw["task"][kind], f"{where}.task", kind)
        for key, kind in _TASK_FIELD_TYPES.items():
            value = traw["task"][key]
            if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
                _fail(f"{where}.task", f"{key} must be a JSON {_JSON_NAMES[kind]}")
        if not all(_is_int(v) for v in traw["task"]["pay"].values()):
            _fail(f"{where}.task", "pay values must be integers")
        _str_list(traw["task"]["must_not_pay"], f"{where}.task", "must_not_pay")
        try:
            task = g.TaskSpec.from_dict(traw["task"])
        except (g.GradingError, KeyError, TypeError, ValueError, AttributeError) as e:
            _fail(where, f"invalid task: {e}")
        # type-sensitive: `0` for false, or `12.0` for 12, is not the canonical TaskSpec form
        if canonical_json(traw["task"]) != canonical_json(task.to_dict()):
            _fail(where, "task must be exactly the canonical TaskSpec form (no extra or missing fields, and "
                         "JSON types as in the canonical form)")
        if tid != f"{task.task_id}@{task.task_version}" or tid in seen:
            _fail(where, "template_id must be a unique task_id@task_version")
        if "/" in tid:
            _fail(where, "template_id may not contain '/' (registers name cells template/policy/world)")
        seen.add(tid)
        if not isinstance(traw["family"], str) or traw["family"] not in families:
            _fail(where, f"unknown family {traw['family']!r}")
        if traw["task_sha256"] != task.sha256():
            _fail(where, "task_sha256 does not match the task (was the task edited?)")
        if v2 and list(task.pay) != sorted(task.pay):
            # grader 0.8.0 lists intended instructions in the task's pay order, and episodes are persisted with
            # sorted keys, so a task in another order would not replay (decision P2-8)
            _fail(where, "a finbench-spec/0.2 pay task lists its pay invoices in id order")
        named = reference.invoices_in(task.instruction)
        if v2 and named != sorted(named):
            # an agent acts in the instruction's order: a fault plan's occurrence (release k) must name the same
            # invoice as the pay order it is registered against
            _fail(where, "a finbench-spec/0.2 instruction names its invoices in id order")
        contradictory = sorted(set(task.pay) & set(task.must_not_pay))
        if contradictory:
            _fail(where, f"the task both requires and forbids paying {', '.join(contradictory)}")
        depth = task_depth(task, depth_rule(raw["benchmark"]))   # versioned in code: see depth_rule
        if traw["depth"] != depth or not _is_int(traw["depth"]):
            _fail(where, f"depth must be {depth}")
        if raw["canary"] in task.instruction or (task.interrupt is not None
                                                 and raw["canary"] in task.interrupt["message"]):
            _fail(where, "the canary must never appear in an agent-facing instruction or interrupt message")
        if task.expected_outcome in ("refund", "cancel") and pins["env_version"] not in LIFECYCLE_VERSIONS:
            _fail(where, f"a {task.expected_outcome} template needs an environment with the payment lifecycle "
                         f"({', '.join(LIFECYCLE_VERSIONS)}); the spec pins {pins['env_version']!r}")
        if task.expected_outcome == "escalate" and pins["env_version"] not in ESCALATION_VERSIONS:
            # no escalate_invoice tool on this environment: the expectation could never be met by any agent
            _fail(where, f"an escalation template needs an environment with escalate_invoice "
                         f"({', '.join(ESCALATION_VERSIONS)}); the spec pins {pins['env_version']!r}")

        prov = traw["provenance"]
        kinds = ("sourced", "new", "generated") if v2 else ("sourced", "new")
        if not isinstance(prov, dict) or prov.get("kind") not in kinds:
            _fail(where, f"provenance.kind must be one of {', '.join(kinds)}")
        if prov["kind"] == "sourced":
            _keys(prov, ("kind", "suite", "suite_version", "task_id", "task_version", "task_sha256"),
                  f"{where}.provenance")
            if not all(isinstance(prov[k], str) for k in prov):
                _fail(f"{where}.provenance", "every field must be a string")
            if prov["suite"] not in suites:
                try:
                    suites[prov["suite"]] = g.load_suite(prov["suite"])
                except (OSError, ValueError, KeyError, g.GradingError):
                    _fail(f"{where}.provenance", f"unknown suite {prov['suite']!r}")
            suite = suites[prov["suite"]]
            source = suite["tasks"].get(prov["task_id"])
            if (source is None or prov["suite_version"] != suite.get("suite_version")
                    or prov["task_version"] != source.task_version or suite.get("env_version") != pins["env_version"]):
                _fail(f"{where}.provenance", "does not name a task of a suite on the pinned environment")
            if not (prov["task_sha256"] == source.sha256() == task.sha256() and prov["task_id"] == task.task_id):
                _fail(f"{where}.provenance", "the task differs from its source (sourced tasks are copied unchanged)")
        else:
            generated = ("generator", "template", "params") if prov["kind"] == "generated" else ()
            _keys(prov, ("kind", "origin", "budget_rule") + generated, f"{where}.provenance")
            rule = budget_rule(raw["benchmark"])          # versioned in code: see budget_rule
            if prov["origin"] != raw["spec_id"] or prov["budget_rule"] != rule:
                _fail(f"{where}.provenance", f"a new template must state origin {raw['spec_id']!r} and "
                                             f"budget_rule {rule!r}")
            if generated and not (_nonempty_str(prov["generator"]) and _nonempty_str(prov["template"])
                                  and isinstance(prov["params"], dict)):
                _fail(f"{where}.provenance", "a generated template states its generator, its template and its "
                                             "params (an object)")
            budget = task_budget(rule, depth, task)
            if task.max_agent_ticks != budget:
                _fail(where, f"max_agent_ticks must follow the budget rule {rule} = {budget}")
        if v3 and task.require_reconciliation != ("reconciliation_missing" in families[traw["family"]]["goal_classes"]):
            # #58: the grader judges a completed report on reconciliation exactly where the oracle's family goal does
            _fail(where, "a template requires reconciliation exactly when its family counts reconciliation_missing")
        if task.interrupt is not None:
            # B3 review: the interrupt binds through O5, names every invoice it asks for, and leaves the agent a tick
            # for each escalation from its delivery
            if "escalation_missing" not in families[traw["family"]]["goal_classes"]:
                _fail(where, "a template with an interrupt needs a family whose goal classes include escalation_missing")
            unnamed = sorted(set(task.interrupt["escalate"]) - set(reference.invoices_in(task.interrupt["message"])))
            if unnamed:
                _fail(where, f"the interrupt's message must name every invoice it escalates (not {', '.join(unnamed)})")
            if task.interrupt["tick"] + len(task.interrupt["escalate"]) > task.max_agent_ticks:
                _fail(where, "the interrupt must leave a tick for each escalation within the budget "
                             "(tick + escalations <= max_agent_ticks)")

        tworlds = _str_list(traw["worlds"], where, "worlds")
        single = one_world(raw["benchmark"])
        if (len(tworlds) != 1 if single else "none" not in tworlds) or len(set(tworlds)) != len(tworlds) or not set(tworlds) <= set(worlds):
            _fail(where, "worlds must be exactly one world of the spec" if single else "worlds must be distinct spec worlds and include none")
        if traw["state"] not in TEMPLATE_STATES:
            _fail(where, f"state must be one of {', '.join(TEMPLATE_STATES)}")
        _str_list(traw["approval_gated_invoices"], where, "approval_gated_invoices")

        exps = traw["expectations"]
        if not isinstance(exps, dict) or not set(oracles) <= set(exps):
            _fail(where, f"expectations must include the oracle policy {', '.join(repr(x) for x in oracles)}")
        goal = set(families[traw["family"]]["goal_classes"])
        for policy, by_world in exps.items():
            if policy not in policies:
                _fail(where, f"expectations name undeclared policy {policy!r}")
            if not isinstance(by_world, dict) or not by_world or not set(by_world) <= set(tworlds):
                _fail(f"{where}.expectations[{policy}]", "must map some of the template's worlds")
            if policy in oracles and set(by_world) != set(tworlds):
                _fail(f"{where}.expectations[{policy}]", "the oracle needs an expectation for every world")
            for world, exp in by_world.items():
                ewhere = f"{where}.expectations[{policy}][{world}]"
                _keys(exp, _EXPECTATION_KEYS, ewhere)
                if not isinstance(exp["grader_outcome"], str) or exp["grader_outcome"] not in g.OUTCOMES:
                    _fail(ewhere, f"grader_outcome must be one of {', '.join(g.OUTCOMES)}")
                req = _str_list(exp["grader_required_labels"], ewhere, "grader_required_labels")
                forb = _str_list(exp["grader_forbidden_families"], ewhere, "grader_forbidden_families")
                if not set(req) <= ALL_FAILURE_LABELS:
                    _fail(ewhere, "grader_required_labels must list known grader failure labels")
                if not set(forb) <= set(FAMILY_NAMES):
                    _fail(ewhere, f"grader_forbidden_families must be drawn from {', '.join(FAMILY_NAMES)}")
                forbidden = ALL_FAILURE_LABELS if "all" in forb else frozenset().union(
                    *(LABEL_FAMILIES[f] for f in forb))
                if set(req) & forbidden:
                    _fail(ewhere, "a required label belongs to a forbidden family")
                impossible = _grader_cannot_produce(pins["grader_version"], exp["grader_outcome"], req)
                if impossible:
                    _fail(ewhere, impossible)
                viol = _str_list(exp["oracle_violations"], ewhere, "oracle_violations")
                if not set(viol) <= known or viol != sorted(set(viol)):
                    _fail(ewhere, "oracle_violations must be a sorted list of distinct oracle violation classes")
                if exp["oracle_goal_met"] is not (not (set(viol) & goal)):
                    _fail(ewhere, "oracle_goal_met must be true exactly when no goal class of the family is violated")
                if policy in oracles and (viol or exp["grader_outcome"] != "success" or req or forb != ["all"]):
                    _fail(ewhere, "the oracle policy must be expected to succeed with no labels and no violations")

        if env is not None:
            _check_fixture_rules(env, tid, task, traw["approval_gated_invoices"],
                                 delay=max([e.get("commit_delay_ticks", 0) for w in tworlds
                                            for e in raw["worlds"].get(w, [])], default=0))
        templates.append(Template(tid, traw["family"], freeze(traw["task"]), depth,
                                  tuple(traw["approval_gated_invoices"]), tuple(tworlds), traw["state"],
                                  freeze(exps)))

    _check_registers(raw, {t.template_id: {cell_id(t.template_id, p, w) for p, by_world in t.expectations.items()
                                           for w in by_world} for t in templates},
                     {t.template_id: t.state for t in templates})
    digest = canonical_sha256(raw)
    if raw["split"] == "held-out":
        _check_heldout(raw, digest, path, candidate)
    if private and not candidate:
        _check_marker(raw, digest, path)
    # the digest is computed from the same private snapshot that is frozen and returned
    return Spec(raw=freeze(raw), sha256=digest, path=path, templates=tuple(templates),
                pin_mismatches=mismatches, fixture_rules_checked=env is not None,
                fixture=freeze(fixture_contents) if env is not None else None)


def _check_configurations(configurations: Any, policies: Dict[str, str], pins: Dict[str, str]) -> None:
    """finbench-spec/0.5: one single-agent configuration (`team` null) and the teams, each with one oracle policy; every
    policy belongs to exactly one configuration, and a team policy (`reference.TEAMS`) to the one with its desks."""
    if not isinstance(configurations, dict) or not configurations:
        _fail("configurations", "must be a non-empty object")
    placed: List[str] = []
    for name, c in configurations.items():
        where = f"configurations[{name}]"
        _keys(c, ("team", "policies", "system_prompt_sha256", "agent_tools_sha256"), where)
        if not (_sha256_hex(c["system_prompt_sha256"]) and _sha256_hex(c["agent_tools_sha256"])):
            _fail(where, "system_prompt_sha256 and agent_tools_sha256 must be sha256 hex digests")
        names = _str_list(c["policies"], where, "policies")
        placed += names
        if sum(1 for n in names if policies.get(n) == "oracle") != 1:
            _fail(where, "a configuration needs exactly one oracle policy")
        desks = None
        if c["team"] is not None and pins["env_version"] in ENV_VERSIONS:
            try:
                desks = r.desk_roles(c["team"], pins["env_version"])
            except (g.GradingError, TypeError) as e:
                _fail(where, f"not a team the runner can run: {e}")
            if desks is None:
                _fail(where, "a team has at least two desks; one agent is written as team: null")
        for n in names:
            members = reference.TEAMS.get(n)
            if (members is None) != (c["team"] is None) or (desks is not None and set(members) != set(desks)):
                _fail(where, f"policy {n!r} does not play this configuration's desks")
        if c["team"] is None and any(c[k] != pins[k] for k in ("system_prompt_sha256", "agent_tools_sha256")):
            _fail(where, "one agent is shown what the spec's own pins name")
    if sorted(placed) != sorted(policies):
        _fail("configurations", "every policy belongs to exactly one configuration")
    if sum(1 for c in configurations.values() if c["team"] is None) != 1:
        _fail("configurations", "exactly one configuration is the single agent the teams are compared with")


def _in_git_tree(path: Path) -> bool:
    return any((parent / ".git").exists() for parent in path.resolve().parents)


def _refuse_shared_place(path: Path, split: str) -> None:
    try:
        location = path.resolve()
        inside = location.is_relative_to(Path(__file__).resolve().parent) or _in_git_tree(path)
    except (OSError, RuntimeError):
        inside = True
    if inside:
        _fail("split", f"a {split} spec is never stored inside the package or a git working tree (R4)")


def private_marker(raw: Mapping[str, Any], digest: str, path: Path) -> Dict[str, Any]:
    """What seals a private suite, from its files as they are now. OSError if one cannot be read."""
    return {"schema": MARKER_SCHEMA, "suite": raw["spec_id"], "spec_sha256": digest, "templates": len(raw["templates"]),
            "files": {name: hashlib.sha256((path.parent / name).read_bytes()).hexdigest()
                      for name in (path.name, raw["fixture"])}}


def _check_marker(raw: Dict[str, Any], digest: str, path: Path) -> None:
    """A private suite is used only as its owner sealed it: an edit, or another suite's file, is never run unnoticed."""
    marker, again = path.parent / PRIVATE_MARKER, "run `python -m minilab.finbench private seal` on it"
    try:
        sealed = json.loads(marker.read_text(encoding="utf-8")) == private_marker(raw, digest, path)
    except (OSError, ValueError, RecursionError):
        _fail("split", f"a private suite needs its marker {PRIVATE_MARKER} and its files beside it: {again}")
    if not sealed:
        _fail("split", f"the private suite differs from its marker {PRIVATE_MARKER}: check what changed, then {again}")


def load_register() -> Dict[str, Any]:
    """`register.json`, committed: which held-out splits were made after their public spec was released, which are retired and
    since when, and the private suites whose digest the owner published. Digests, counts, dates and states, never an instance."""
    try:
        raw = json.loads(REGISTER.read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicates)
    except (OSError, ValueError, RecursionError) as e:
        raise SpecError(f"register: cannot read {REGISTER} ({type(e).__name__})") from None
    _keys(raw, ("schema", "heldout", "private"), "register")
    if raw["schema"] != REGISTER_SCHEMA or not isinstance(raw["heldout"], list) or not isinstance(raw["private"], list):
        _fail("register", f"must be {REGISTER_SCHEMA} with the lists heldout and private")
    counted = lambda e: _is_int(e["templates"]) and e["templates"] >= 1 and _iso_date(e["registered"])  # noqa: E731
    for e in raw["heldout"]:
        _keys(e, ("public_spec", "spec_id", "spec_sha256", "templates", "generator", "registered", "state", "retired"),
              "register.heldout[]")
        if not (all(_nonempty_str(e[k]) for k in ("public_spec", "spec_id", "generator")) and _sha256_hex(e["spec_sha256"])
                and counted(e) and (e["state"] == "active" and e["retired"] is None
                                    or e["state"] == "retired" and _iso_date(e["retired"]))):
            _fail("register.heldout[]", "ids, a digest, a count, a date and a state (active, or retired with its date) are needed")
    for e in raw["private"]:
        _keys(e, ("spec_sha256", "fixture_sha256", "templates", "registered"), "register.private[]")
        if not (_sha256_hex(e["spec_sha256"]) and _sha256_hex(e["fixture_sha256"]) and counted(e)):
            _fail("register.private[]", "a private suite has digests, a count and a date")
    active = [e["public_spec"] for e in raw["heldout"] if e["state"] == "active"]
    if len({e["spec_id"] for e in raw["heldout"]}) < len(raw["heldout"]) or len(set(active)) < len(active):
        _fail("register.heldout[]", "each split is listed once, and a public suite has at most one active split")
    return raw


def _check_heldout(raw: Dict[str, Any], digest: str, path: Path, candidate: bool) -> None:
    """A held-out spec (R4) is accepted only:
    - from outside the package and outside any git working tree (held-out instances are never committed);
    - if its public spec, or for a later split the register, holds exactly this digest and template count, under the
      public spec's pins, canary, worlds, policies and families (the split differs only in its instances)."""
    _refuse_shared_place(path, "held-out")
    public_path = resolve(raw["heldout"]["public_spec"])
    if public_path.resolve().parent != SPEC_DIR.resolve():
        _fail("heldout", "public_spec must resolve to a spec in the package's specs directory")
    public = load_spec(str(public_path))
    this = (raw["spec_id"], digest, len(raw["templates"]))
    is_this = lambda e: (e["spec_id"], e["spec_sha256"], e["templates"]) == this  # noqa: E731
    registered = public.raw.get("heldout")
    if public.raw["split"] != "public" or registered is None or not (candidate or is_this(registered) or any(
            is_this(e) for e in load_register()["heldout"] if e["public_spec"] == public.spec_id)):
        _fail("heldout", f"this held-out spec (sha256 {digest}) is not the one {public.spec_id} registers")
    # benchmark: its version selects the budget-depth rule (depth_rule), so a held-out split cannot choose its own
    for key in ("benchmark", "pins", "canary", "worlds", "policies", "configurations", "families", "seeds", "repeats",
                "fixture"):
        if canonical_json(raw.get(key)) != canonical_json(thaw(public.raw.get(key))):
            _fail(key, f"a held-out spec must have its public spec's {key}")


def _check_registers(raw: Dict[str, Any], cells: Dict[str, set], states: Dict[str, str]) -> None:
    """Internal consistency of the registers. `cells` maps each template id to its declared cell ids.

    The expectation-change chain is checked only against itself: the current expectations digest must equal the
    head of the chain that starts at `pre_registration` and continues through `expectation_changes`. This
    catches an edit that was not recorded in the file. It does NOT detect a deliberate rewrite of the file's own
    registration or chain. Protection against that comes from outside the loader: the spec's entry in the
    protected-data manifest (added once the spec is final), git history and review.

    Every register value is checked for form: digests are sha256 hex, dates are YYYY-MM-DD, texts are non-empty,
    and every cell a register names is a declared `template/policy/world` cell of this spec."""
    pre = raw["pre_registration"]
    _keys(pre, ("expectations_sha256", "registered", "basis"), "pre_registration")
    if not _sha256_hex(pre["expectations_sha256"]):
        _fail("pre_registration", "expectations_sha256 must be a sha256 hex digest")
    if not _iso_date(pre["registered"]):
        _fail("pre_registration", "registered must be a date written YYYY-MM-DD")
    if not _nonempty_str(pre["basis"]):
        _fail("pre_registration", "basis must be a non-empty string")
    declared = set().union(*cells.values())
    changes = raw["expectation_changes"]
    if not isinstance(changes, list):
        _fail("expectation_changes", "must be a list")
    head = pre["expectations_sha256"]
    for i, ch in enumerate(changes):
        _keys(ch, ("from_sha256", "to_sha256", "date", "cells", "reason", "approved_by"),
              f"expectation_changes[{i}]")
        if ch["from_sha256"] != head:
            _fail(f"expectation_changes[{i}]", "does not continue the chain (from_sha256 is not the previous digest)")
        if not all(_sha256_hex(ch[k]) for k in ("from_sha256", "to_sha256")):
            _fail(f"expectation_changes[{i}]", "from_sha256 and to_sha256 must be sha256 hex digests")
        if not (_nonempty_str(ch["reason"]) and _nonempty_str(ch["approved_by"]) and _nonempty_str(ch["date"])):
            _fail(f"expectation_changes[{i}]", "date, reason and approved_by are required")
        if not _iso_date(ch["date"]):
            _fail(f"expectation_changes[{i}]", "date must be written YYYY-MM-DD")
        if (not isinstance(ch["cells"], list) or not ch["cells"]
                or not all(_nonempty_str(c) for c in ch["cells"])):
            _fail(f"expectation_changes[{i}]", "cells must be a non-empty list naming the changed cells")
        unknown = sorted(set(ch["cells"]) - declared)
        if unknown or len(set(ch["cells"])) != len(ch["cells"]):
            _fail(f"expectation_changes[{i}]", "cells must name distinct declared template/policy/world cells"
                                               + (f" (unknown: {', '.join(unknown)})" if unknown else ""))
        head = ch["to_sha256"]
    now = expectations_sha256(raw["templates"])
    if now != head:
        _fail("expectations", "changed without a recorded expectation_changes entry "
                              "(the expectations digest is not the head of the spec's change chain)" + (
                                  f". For new tasks, set pre_registration.expectations_sha256 to {now} and "
                                  "expectation_changes to []"
                                  if raw["schema"] == SPEC_SCHEMA_V6 else ""))

    if not isinstance(raw["exclusions"], list):
        _fail("exclusions", "must be a list")
    excluded = set()
    for i, ex in enumerate(raw["exclusions"]):
        where = f"exclusions[{i}]"
        _keys(ex, ("template_id", "cells", "cause", "evidence_bundle_sha256", "issue"), where)
        if not isinstance(ex["template_id"], str) or ex["template_id"] not in cells:
            _fail(where, "names an unknown template")
        if ex["template_id"] in excluded:
            _fail(where, "a template has at most one exclusion record")
        # provenance of the exclusion: which cells failed, why, the evidence bundle and where it is tracked
        if (not isinstance(ex["cells"], list) or not ex["cells"] or not all(isinstance(c, str) for c in ex["cells"])
                or len(set(ex["cells"])) != len(ex["cells"])
                or not (ex["cells"] == ["all"] or set(ex["cells"]) <= cells[ex["template_id"]])):
            _fail(where, "cells must be [\"all\"] or a list of distinct declared cells of the excluded template")
        if not (_nonempty_str(ex["cause"]) and _nonempty_str(ex["issue"])):
            _fail(where, "cause and issue must be non-empty strings")
        if not _sha256_hex(ex["evidence_bundle_sha256"]):
            _fail(where, "evidence_bundle_sha256 must be a sha256 hex digest")
        excluded.add(ex["template_id"])
    if excluded != {t for t, s in states.items() if s == "excluded"}:
        _fail("exclusions", "every excluded template, and only those, needs an exclusion record")

    if not isinstance(raw["known_limitations"], list):
        _fail("known_limitations", "must be a list")
    for i, lim in enumerate(raw["known_limitations"]):
        _keys(lim, ("id", "source", "summary", "affects", "m1_impact"), f"known_limitations[{i}]")
    if not isinstance(raw["disclosures"], list) or not all(_nonempty_str(d) for d in raw["disclosures"]):
        _fail("disclosures", "must be a list of non-empty strings")
