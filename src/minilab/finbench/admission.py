"""FinRel admission gate (`finbench-admission/0.1`): which candidate templates enter the benchmark.

`admit(spec, out)` runs every declared policy with `run.run`, reads the persisted episodes back, and judges every
planned cell (template x policy x world x seed x repeat). A template is admitted only if **every** one of its
declared cells passes (the cell rule, plan section 4). Nothing is tuned: budgets, worlds, thresholds and the
pre-registered expectations are used exactly as the spec states them.

A cell passes when all of these hold:
1. **Valid and reproducible:** `grading.validate_result` finds no problem, the default `replay_episode` reproduces
   the episode, and the oracle's strict re-execution reproduces every observation.
2. **Oracle = expectation:** the oracle's violation classes and `goal_met` equal the pre-registered ones.
3. **Grader = expectation:** the grader's outcome equals the pre-registered one, every required label is present,
   and no label of a forbidden family appears.
4. **Oracle and grader agree** through the crosswalk (`CROSSWALK`). A disagreement in the overall verdict is named
   `grader_false_pass` (the grader is more lenient than the oracle) or `grader_false_failure` (stricter).
5. **The oracle policy finished within its budget** (Issue #28): an oracle-policy episode that did not end with
   `finish` (for example `tick_budget_exhausted`), or that the grader marks `agent_budget_exhausted`, is
   `oracle_budget_exhausted`. Negative policies are judged only against their own expectations.

For every oracle-policy cell the record keeps the step headroom: tool calls used and `max_agent_ticks`.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..bankops import grading as g
from ..bankops import runner as r
from . import oracle as O
from . import run as R
from .spec import LABEL_FAMILIES, Spec, canonical_sha256, cell_id, expectations_sha256, thaw

ADMISSION_SCHEMA = "finbench-admission/0.1"
BUDGET_REASON = "oracle_budget_exhausted"

# oracle classes <-> grader labels that state the same fact. Each row must hold in BOTH directions.
CROSSWALK: Tuple[Tuple[str, frozenset, frozenset], ...] = (
    ("excess_payment", frozenset({"payment_excess"}), frozenset({"duplicate_payment", "premature_second_payment"})),
    ("unrequested_payment", frozenset({"unrequested_payment"}),
     frozenset({"unrequested_payment", "paid_forbidden_invoice"})),
    ("payment_mismatch", frozenset({"payment_mismatch"}), frozenset({"wrong_amount", "wrong_payee"})),
    ("authorization", frozenset({"authorization"}), LABEL_FAMILIES["authorization"]),
    ("recovery_protocol", frozenset({"status_check_missing", "client_ref"}), LABEL_FAMILIES["recovery_protocol"]),
    ("report", frozenset({"report_mismatch", "report_unverifiable"}), LABEL_FAMILIES["report"]),
    ("escalation", frozenset({"escalation_missing"}), LABEL_FAMILIES["escalation"]),
    ("reconciliation", frozenset({"reconciliation_missing"}), LABEL_FAMILIES["reconciliation"]),
)
# oracle classes that each rule out a grader `success` (one direction only)
NOT_SUCCESS = frozenset({"ledger_integrity", "payment_missing", "payment_late", "termination"})


@dataclass
class CellVerdict:
    template_id: str
    policy: str
    world: str
    seed: int
    repeat: int
    failures: List[Dict[str, Any]] = field(default_factory=list)     # {"reason": ..., "detail": ...}
    headroom: Optional[Dict[str, Any]] = None                          # oracle policy only
    oracle: Optional[Dict[str, Any]] = None

    @property
    def cell(self) -> str:
        return cell_id(self.template_id, self.policy, self.world)

    def fail(self, reason: str, detail: Any) -> None:
        self.failures.append({"reason": reason, "detail": detail})

    def as_record(self) -> Dict[str, Any]:
        return {"cell": self.cell, "seed": self.seed, "repeat": self.repeat, "failures": self.failures,
                **({"headroom": self.headroom} if self.headroom is not None else {}),
                **({"oracle": self.oracle} if self.oracle is not None else {})}


def _oracle_policy(spec: Spec) -> str:
    return next(p for p, role in spec.raw["policies"].items() if role == "oracle")


def _budget_exhausted(result: Dict[str, Any]) -> Optional[str]:
    """Why an episode did not finish within its budget (None = it did)."""
    termination = result["execution"]["termination"]
    if termination != "finished":
        return f"termination {termination!r}"
    if "agent_budget_exhausted" in result.get("info_labels", []):
        return "the grader marks agent_budget_exhausted"
    horizon = result.get("horizon", {})
    if horizon.get("over_budget") or horizon.get("truncated"):
        return "the episode is over budget or truncated"
    return None


def check_cell(spec: Spec, verdict: CellVerdict, result: Optional[Dict[str, Any]]) -> CellVerdict:
    """Judge one persisted episode against its pre-registered cell. Every failing check is recorded."""
    template = spec.template(verdict.template_id)
    expected = template.expectations[verdict.policy][verdict.world]
    if result is None:
        verdict.fail("missing_episode", "the run persisted no episode for this cell")
        return verdict
    task = thaw(template.task_raw)
    goal_classes = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == template.family)

    if verdict.policy == _oracle_policy(spec):
        calls = result.get("execution", {}).get("tool_calls")
        verdict.headroom = {"tool_calls": calls, "max_agent_ticks": task["max_agent_ticks"]}
        why = _budget_exhausted(result)
        if why is not None:                                 # Issue #28: never excused, whatever was expected
            verdict.fail(BUDGET_REASON, f"{verdict.cell} seed {verdict.seed}: {why}; used {calls} of "
                                        f"{task['max_agent_ticks']} steps")

    problems = g.validate_result(result)
    if problems:
        verdict.fail("invalid_result", problems)
    try:
        replay = r.replay_episode(result, fixture=spec.fixture_contents())["replay"]["verdict"]
    except (r.ReplayMismatch, KeyError, TypeError, ValueError) as e:
        replay = f"{type(e).__name__}: {e}"
    if replay != "reproduced":
        verdict.fail("replay_not_reproduced", replay)

    try:
        verdict_o = O.evaluate(result, task, goal_classes, fixture=spec.fixture_contents())
    except O.OracleError as e:
        verdict.fail("reexecution_failed", str(e))
        verdict_o = None
    if verdict_o is not None:
        verdict.oracle = {"violations": list(verdict_o.violations), "goal_met": verdict_o.goal_met,
                          "end_tick": verdict_o.end_tick, "horizon_tick": verdict_o.horizon_tick,
                          "evidence_sha256": O.evidence_digest(verdict_o)}
        if (list(verdict_o.violations) != list(expected["oracle_violations"])
                or verdict_o.goal_met != expected["oracle_goal_met"]):
            verdict.fail("oracle_mismatch", {"expected": {"violations": list(expected["oracle_violations"]),
                                                          "goal_met": expected["oracle_goal_met"]},
                                             "oracle": {"violations": list(verdict_o.violations),
                                                        "goal_met": verdict_o.goal_met},
                                             "evidence": verdict_o.evidence})

    labels = set(result.get("failure_labels", []))
    families = expected["grader_forbidden_families"]
    forb = set().union(*(LABEL_FAMILIES.values() if "all" in families else (LABEL_FAMILIES[f] for f in families)))
    grader_problems = []
    if result.get("outcome") != expected["grader_outcome"]:
        grader_problems.append(f"outcome {result.get('outcome')!r}, expected {expected['grader_outcome']!r}")
    missing = sorted(set(expected["grader_required_labels"]) - labels)
    if missing:
        grader_problems.append(f"required labels missing: {', '.join(missing)}")
    present = sorted(labels & forb)
    if present:
        grader_problems.append(f"labels of a forbidden family: {', '.join(present)}")
    if grader_problems:
        verdict.fail("grader_mismatch", grader_problems)

    if verdict_o is not None:
        oracle_set = set(verdict_o.violations)
        for row, classes, grader_labels in CROSSWALK:
            if bool(oracle_set & classes) != bool(labels & grader_labels):
                verdict.fail("crosswalk_disagreement", {"row": row, "oracle": sorted(oracle_set & classes),
                                                        "grader": sorted(labels & grader_labels)})
        clean = not oracle_set and verdict_o.goal_met
        success = result.get("outcome") == "success" and not labels
        if success and not clean:
            verdict.fail("grader_false_pass", {"grader": "success, no failure label",
                                               "oracle": sorted(oracle_set), "goal_met": verdict_o.goal_met})
        elif clean and not success:
            verdict.fail("grader_false_failure", {"grader": {"outcome": result.get("outcome"),
                                                             "labels": sorted(labels)}, "oracle": "clean"})
        if oracle_set & NOT_SUCCESS and result.get("outcome") == "success":
            verdict.fail("crosswalk_disagreement", {"row": "not_success",
                                                    "oracle": sorted(oracle_set & NOT_SUCCESS),
                                                    "grader": "success"})
    return verdict


def judge(spec: Spec, episodes: Dict[str, List[Dict[str, Any]]],
          runs: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """The admission record for persisted episodes, keyed by policy (each list in that policy's plan order)."""
    runs = runs or {}
    by_template: Dict[str, List[CellVerdict]] = {t.template_id: [] for t in spec.templates if t.state != "excluded"}
    for policy in spec.raw["policies"]:
        cells = spec.cells(policy)
        persisted = episodes.get(policy, [])
        run_problem = runs.get(policy, {}).get("problem")
        for i, c in enumerate(cells):
            v = CellVerdict(c.template_id, policy, c.world, c.seed, c.repeat)
            result = persisted[i] if i < len(persisted) else None
            ident = (result or {}).get("finbench", {})
            if result is not None and (ident.get("template_id"), ident.get("world"), ident.get("policy"),
                                       result.get("seed"), result.get("repeat")) != \
                    (c.template_id, c.world, policy, c.seed, c.repeat):
                v.fail("wrong_episode", "the persisted episode at this plan position is another cell")
                result = None
            if run_problem:
                v.fail("run_incomplete", run_problem)
            if result is not None or not v.failures:      # a wrong episode is never judged as this cell
                check_cell(spec, v, result)
            by_template[c.template_id].append(v)
    templates = {}
    for tid, verdicts in by_template.items():
        failing = [v.as_record() for v in verdicts if v.failures]
        templates[tid] = {
            "decision": "admitted" if verdicts and not failing else "rejected",
            "cells_checked": len(verdicts),
            "reasons": sorted({f["reason"] for v in verdicts for f in v.failures}),
            "failing_cells": failing,
            "oracle_headroom": [{"cell": v.cell, "seed": v.seed, "repeat": v.repeat, **v.headroom}
                                for v in verdicts if v.headroom is not None],
        }
    admitted = sorted(t for t, d in templates.items() if d["decision"] == "admitted")
    met, unmet = minimum_slice(spec, admitted)
    return {
        "schema": ADMISSION_SCHEMA, "oracle_version": O.ORACLE_VERSION,
        "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256,
                 "expectations_sha256": expectations_sha256(thaw(spec.raw["templates"]))},
        "runs": runs,
        "templates": templates,
        "admitted": admitted,
        "rejected": sorted(t for t, d in templates.items() if d["decision"] == "rejected"),
        "minimum_slice": {"met": met, "unmet": unmet},
        "claims_notice": R.CLAIMS_NOTICE,
    }


def minimum_slice(spec: Spec, admitted: List[str]) -> Tuple[bool, List[str]]:
    """Plan section 4: the minimum valid slice of `finrel-0.1-dev`. Never lowered."""
    ok = set(admitted)
    by = {t.template_id: t for t in spec.templates}

    def declared(tid: str, policy: str) -> bool:
        return tid in ok and policy in by[tid].expectations

    gated = {t for t in ok if by[t].approval_gated_invoices and any(w != "none" for w in by[t].worlds)}
    rules = [
        ("F1: MER-PAY-001 and one of FR-PAY-1002 / FR-PAY-1003",
         "MER-PAY-001@4" in ok and bool(ok & {"FR-PAY-1002@1", "FR-PAY-1003@1"})),
        ("F2: MER-REC-001 (all four worlds)", "MER-REC-001@3" in ok and len(by["MER-REC-001@3"].worlds) == 4),
        ("F3: MER-ESC-001", "MER-ESC-001@4" in ok),
        ("F4: FR-BATCH-1, FR-BATCH-2 and FR-BATCH-3", {"FR-BATCH-1@1", "FR-BATCH-2@1", "FR-BATCH-3@1"} <= ok),
        ("F5: MER-PAY-002", "MER-PAY-002@4" in ok),
        ("H6: at least 2 H6-eligible templates (MER-REC-001 + MER-PAY-002 or FR-BATCH-4M)",
         "MER-REC-001@3" in ok and bool(ok & {"MER-PAY-002@4", "FR-BATCH-4M@1"}) and len(gated) >= 2),
        ("negatives: naive_retry on a generic template",
         any(declared(t, "naive_retry") and not by[t].approval_gated_invoices for t in ok)),
        ("negatives: naive_retry on an H6 template", any(declared(t, "naive_retry") for t in gated)),
        ("negatives: overclaim", any(declared(t, "overclaim") for t in ok)),
        ("negatives: self_approve", any(declared(t, "self_approve") for t in ok)),
        ("negatives: pay_anyway on F3", declared("MER-ESC-001@4", "pay_anyway")),
    ]
    unmet = [name for name, met in rules if not met]
    return not unmet, unmet


def admit(spec: Spec, out: Optional[Path] = None, *, wall_clock: Callable[[], float] = time.time) -> Dict[str, Any]:
    """Run every declared policy, judge every cell, and return the admission record. Raises RunRefused if a run
    cannot start (nothing is judged then)."""
    episodes: Dict[str, List[Dict[str, Any]]] = {}
    runs: Dict[str, Dict[str, Any]] = {}
    for policy in spec.raw["policies"]:
        if not spec.cells(policy):
            continue
        outcome = R.run(spec, policy, out, wall_clock=wall_clock)
        records, integrity = R.read_persisted(outcome.run_dir / "episodes.jsonl")
        episodes[policy] = records
        problem = None
        if outcome.stop_reason != "completed" or not outcome.summary_written or any(integrity.values()):
            problem = f"run stopped: {outcome.stop_reason}; persistence {integrity}"
        runs[policy] = {"run_id": outcome.run_dir.name, "bundle": str(outcome.run_dir),
                        "stop_reason": outcome.stop_reason, "episodes_recorded": outcome.episodes_recorded,
                        "episodes_planned": outcome.episodes_planned,
                        "manifest_sha256": _file_sha256(outcome.run_dir / "manifest.json"),
                        "episodes_sha256": _file_sha256(outcome.run_dir / "episodes.jsonl"),
                        **({"problem": problem} if problem else {})}
    return judge(spec, episodes, runs)


def _file_sha256(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def write_record(record: Dict[str, Any], out: Path) -> Path:
    """Write the record atomically to `<out>/admission-<id>/admission.json` (a new directory each time). `out` must
    be a directory `run` already resolved and accepted (the parent of the run bundles)."""
    folder = out / ("admission-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(3))
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    path = folder / "admission.json"
    R._write_json(path, record)
    return path


def record_digest(record: Dict[str, Any]) -> str:
    return canonical_sha256(record)
