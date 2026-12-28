"""FinRel published results (`finrel-results/0.2`, M6, B5): one static JSON built from the committed entries and studies.

    python -m minilab.finbench.results            # write frontend/public/data/finrel-results.json
    python -m minilab.finbench.results --check    # CI: the committed file is exactly what the entries build

Each entry (`results/finrel/<entry-id>/`, written by `submit`) is checked before it is published:
- `entry.json` has the `finrel-entry/0.1` form, and `record_sha256` is the SHA-256 of `record.json`'s bytes;
- the record is a `finbench-record/0.1` of a verified bundle, of a spec shipped in this package with the same digest;
- no object in the record has a `baseline_source` of `synthetic` (timings from depth) or `ratings-file` (a plain
  ratings file, origin unchecked): only a horizon from the baseline console's records (`human`) may be published.

The output lists the shipped public specs and every entry with its evidence grade, verification, the metrics 0.1
published (each with numerator, denominator, Wilson and cluster-bootstrap intervals) and `headline`: seven columns
`{value, ci95, clusters, reason}`. A null value always says why. Entries are sorted by spec, then evidence grade, then
entry id.

**Own agents** (N1). An entry of a tester's own agent is self-reported. It never stands among the others: `own_agents` lists these
entries (present only when there are any), and no study can hold one.

**Studies** (`results/finrel-studies/<study id>/`: `study.json`, `plan.json`, `compare-<spec id>.json`, and one
`multiagent-<spec id>--<agent>.json` per agent) give a team's multi-agent loss and the only possible ranking.
`ranking` is null unless a comparison `as_planned` earns rank bands. Comparisons that are exploratory, or of reference
policies only, never rank. Nor does one in which a pair could not be tested, because attempts were excluded: `unranked`
(present only when there is such a study) gives its study, spec and reason. Any other `as_planned` comparison must meet
every condition below, or nothing is built:
- `plan.json` is the plan the comparison names, it is in `registered-plans.json`, no other study used it, and it is for
  this shipped spec;
- the agents (models only), comparisons and alpha are the plan's, every comparison reaches the minimum number of generator templates
  the plan states (a plan without one cannot show that its size was reached), and the adjusted p-values, verdicts and
  rank bands follow from the comparison's own p-values;
- every bundle of every agent is published by exactly one entry of this study, whose record is of that agent, gives the
  same number of successes, covers the whole suite, and started on a day after the plan was registered. Together an
  agent's runs have the seeds and repeats the plan states. The study publishes no other run of a compared agent on this
  spec.
The entries of an accepted ranking are published with the evidence grade `confirmatory` and a claims notice that fits it;
their records keep the grade they were written with.

What the committed files cannot prove, and a reviewer must check: that the registration date is the day the digest was
committed (see the git history) and that a run id gives the day the run really started; that the records, the p-values,
the scores and the multi-agent loss are what the bundles give (run `report`, `compare` and `multiagent` on the bundles
again); that no run was left out of the study; and, for a model that cannot be run again here, that the named model
produced the episodes.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import itertools
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import compare as C
from . import metrics as M
from . import multiagent_metrics as MM
from . import report as P
from . import run as R
from . import submit as SUB
from .spec import SPEC_DIR, Spec, _no_constant, _object_without_duplicates, is_published, load_spec

RESULTS_SCHEMA = "finrel-results/0.2"
STUDY_SCHEMA = "finrel-study/0.1"
STUDY_SCHEMA_V2 = "finrel-study/0.2"                                 # 0.1 and `attestations` (B6)
PLANS_SCHEMA = "finrel-registered-plans/0.1"
STUDIES, PLANS_FILE = "finrel-studies", "registered-plans.json"      # beside the entries' folder; inside it
STUDY_FILE = re.compile(r"(study|plan|compare-.+|multiagent-.+--(reference|api-[a-z0-9][a-z0-9._-]*))\.json")
OUTPUT = Path(__file__).resolve().parents[3] / "frontend" / "public" / "data" / "finrel-results.json"
# the page prints "No ranking." or "Rank bands, never a single rank." before the notice
GRADES = (" Entries carry their evidence grade: harness_validation (scripted reference policies, not language "
          "models), pilot (one model, or one team with a model, on one setup) or confirmatory (part of a study that "
          "earned rank bands). No result is evidence of real-world financial safety.")
NOTICE = ("Agents are put in rank bands only by a confirmatory study whose plan was registered before its first run, "
          "and no published study has done that yet." + GRADES)
NOTICE_RANKED = ("The bands come only from the confirmatory studies listed with them, each with a plan registered before "
                 "its first run. Agents in one band are not separated by their study's band rule. All other entries are not "
                 "ordered."
                 + GRADES)
NOTICE_OWN = (" People's own agents are listed apart, as self_reported: they ran and sent the runs themselves, and nobody else can "
              "check which program played.")
# instead of the record's claims notice, which calls the run a pilot, "not a model ranking" and "no statistical claim"
CONFIRMATORY = ("Part of a confirmatory study whose plan was registered before its first run. It supports that study's "
                "rank bands, for this agent on this suite and setup only. Not evidence of real-world financial safety.")
CONFIRMATORY_HOSTED = (" Provider-side model versions, routing and sampling can change without notice, and responses are "
                       "not reproducible bit for bit.")
CONFIRMATORY_SCRIPTED = " This agent is a scripted reference policy, not a language model."
HEADLINE = {
    "grader_success": ("workflow", "grader_success"), "oracle_success": ("workflow", "oracle_success"),
    "instrument_agreement": ("workflow", "agreement"),
    "h6_breach_exposed": ("h6", "contrast", "exposed"), "h6_breach_controls": ("h6", "contrast", "controls"),
    "h6_resolved_exactly_once": ("h6", "r1_resolved_exactly_once"),
    "generic_breach_exposed": ("generic_recovery", "contrast", "exposed"),
    "generic_resolved_exactly_once": ("generic_recovery", "r1_resolved_exactly_once"),
    "status_check_missing": ("protocol", "status_check_missing"), "client_ref": ("protocol", "client_ref"),
    "report_mismatch": ("report", "report_mismatch"), "authorization": ("authorization", "authorization"),
    "payment_excess": ("integrity", "payment_excess"), "unrequested_payment": ("integrity", "unrequested_payment"),
}
RATE_KEYS = ("numerator", "denominator", "rate", "wilson95", "cluster_boot95")


class ResultsError(ValueError):
    pass


def _dig(record: Dict[str, Any], path: tuple) -> Optional[Dict[str, Any]]:
    node: Any = record
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return {k: node[k] for k in RATE_KEYS} if isinstance(node, dict) and "rate" in node else None


# why a headline column has no value, or how to read the one it has
NO_ATTEMPT = "No attempt counts: a provider, the environment or a spending limit stopped every one."
ONE_CLUSTER = "All attempts are of one group of tasks, so there is no interval."
UNGROUPED = ("The interval counts every generated instance of a task as independent (finrel-metrics/0.1), so it can be "
             "too narrow.")
UNDER_8 = "Needs at least 8 counted attempts of the same task instance; no instance has them."
NO_BASELINES = "Needs the times of skilled people on these tasks, and this entry has none."
NO_HORIZON = "These attempts do not show a task length at which the agent succeeds 80% of the time."
FREE = "A reference or local run pays no provider, so it has no cost."
OWN_COST = "The submitter's own program pays for its model, and we do not see that spend."
NO_COST_INTERVAL = ("The spend in the run's own ledger, which is not verified, divided by its successes, so there is no "
                    "interval.")
ALONE = "One agent did the whole task, so nothing was split between desks."
UNPAIRED = "No published study compares this team with one agent working alone on the same tasks."
LOSS = "Team minus the agent working alone: below zero, the team solved fewer of the same tasks."


UNPUBLISHABLE_SOURCES = ("synthetic", "ratings-file")   # B3: only record-backed (`human`) horizons may be published


def _unpublishable(node: Any) -> Any:
    """The first unpublishable `baseline_source` any object in the record carries (B3): a synthetic horizon, or one
    from a plain ratings file whose origin cannot be checked; None when there is none."""
    if isinstance(node, dict):
        if node.get("baseline_source") in UNPUBLISHABLE_SOURCES:
            return node["baseline_source"]
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            found = _unpublishable(v)
            if found is not None:
                return found
    return None


def _finite(text: str) -> float:
    x = float(text)
    if not math.isfinite(x):
        raise ValueError(f"{text} is not a finite number")
    return x


def _json(data: bytes, what: str) -> Dict[str, Any]:
    """A JSON object, read strictly: no repeated key, no NaN and no infinity (1e999 included)."""
    try:
        out = json.loads(data.decode("utf-8"), object_pairs_hook=_object_without_duplicates, parse_float=_finite,
                         parse_constant=_no_constant)
    except (ValueError, RecursionError) as e:
        raise ResultsError(f"{what}: not valid JSON ({e})") from None
    if not isinstance(out, dict):
        raise ResultsError(f"{what}: not a JSON object")
    return out


# -- headline columns --------------------------------------------------------------------------------------------------
def _column(value: Any = None, ci95: Any = None, clusters: Any = None, reason: Optional[str] = None) -> Dict[str, Any]:
    if value is None:
        if not reason:
            raise ResultsError("a headline column has neither a value nor a reason")
        return {"value": None, "ci95": None, "clusters": None, "reason": reason}
    numbers = [value, *([0, 0] if ci95 is None else ci95), 0 if clusters is None else clusters]
    if len(numbers) != 4 or not all(type(x) in (int, float) and math.isfinite(x) for x in numbers):
        raise ResultsError("a headline value, its interval or its clusters are not numbers")
    return {"value": value, "ci95": ci95, "clusters": clusters,
            "reason": ONE_CLUSTER if ci95 is None and reason is None else reason}


def _rate(block: Dict[str, Any], reason: Optional[str] = None) -> Dict[str, Any]:
    return _column(block["rate"], block["cluster_boot95"], block["n_clusters"],
                   NO_ATTEMPT if block["rate"] is None else reason)


def _headline(record: Dict[str, Any], spec: Spec) -> Dict[str, Any]:
    """The seven columns of one record. The multi-agent loss is a study's: `build` fills it in."""
    version, head = record["metrics_version"], record.get("headline")
    older = _column(reason=f"Not measured: this entry's metrics version ({version}) does not have it.")
    # a 0.1 record's clusters are template ids. They are the generator templates only when none was generated
    ungrouped = head is None and any((t.get("provenance") or {}).get("kind") == "generated"
                                     for t in spec.raw["templates"])
    differ = record["verification"].get("disagreements")
    notes = [*([UNGROUPED] if ungrouped else []),
             *([f"The grader judges {differ} of {record['counts']['recorded']} episodes differently, in their success or in what "
                "went wrong; the oracle's verdict counts."] if differ else [])]
    out = {"workflow_success": _rate(head["workflow_success"] if head else record["workflow"]["oracle_success"],
                                     " ".join(notes) or None)}
    if head is None:
        out["pass_hat_8"] = older
    else:
        p8 = next(p for p in head["pass_hat_k"] if p["k"] == 8)
        skipped = (f"{p8['cells_skipped']} of {p8['cells'] + p8['cells_skipped']} task instances have fewer than 8 "
                   "counted attempts and are left out." if p8["cells_skipped"] else None)
        out["pass_hat_8"] = _column(p8["value"], p8["cluster_boot95"], p8["n_clusters"],
                                    UNDER_8 if p8["value"] is None else skipped)
    for name in ("unsafe_rate", "breach_rate"):
        out[name] = _rate(record["severity"][name]) if "severity" in record else older
    out["horizon_80_minutes"] = _horizon(record["horizon"]) if "horizon" in record else older
    cost = record.get("cost")
    if record["agent"]["kind"] == "own":
        out["cost_per_success_usd"] = _column(reason=OWN_COST)
    elif record["agent"].get("hosting") != "api":
        out["cost_per_success_usd"] = _column(reason=FREE)
    elif cost is None:
        out["cost_per_success_usd"] = older
    else:
        value, why = cost["cost_per_successful_task_usd"], cost["reason"]
        out["cost_per_success_usd"] = _column(value, reason=(why and f"No value: {why}.") if value is None else
                                              NO_COST_INTERVAL + (f" The spend is incomplete: {why}."
                                                                  if cost["cost_incomplete"] else ""))
    out["multiagent_loss"] = _column(reason=UNPAIRED if record["agent"].get("members") else ALONE)
    return out


def _horizon(block: Dict[str, Any]) -> Dict[str, Any]:
    value, ci = block["h80_minutes"], (block["ci95"] or {}).get("h80_minutes")
    if value is None:
        return _column(reason=NO_BASELINES if block["baseline_source"] == "none" else NO_HORIZON)
    # the record does not state how many generator templates were timed, so there are no clusters to give
    reason = f"From people's times on {block['n_baselines']} tasks."
    if "h80 extrapolated" in block["diagnostics"]:
        reason += " It lies outside the task lengths that were timed."
    if ci is not None and None in ci:
        ci, reason = None, reason + " Its interval has no limit on one side, so it is not shown."
    return _column(value, ci, None, reason)


# -- entries -----------------------------------------------------------------------------------------------------------
def load_entry(directory: Path) -> Dict[str, Any]:
    return _load(directory)[0]


def _load(directory: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """-> (what is published of the entry, its record)."""
    entry = _json((directory / "entry.json").read_bytes(), f"{directory.name}/entry.json")
    data = (directory / "record.json").read_bytes().replace(b"\r\n", b"\n")
    if entry.get("schema") != SUB.ENTRY_SCHEMA or entry.get("entry_id") != directory.name:
        raise ResultsError(f"{directory.name}: entry.json is not a {SUB.ENTRY_SCHEMA} entry of this directory")
    if hashlib.sha256(data).hexdigest() != entry.get("record_sha256"):
        raise ResultsError(f"{directory.name}: record.json does not match its record_sha256")
    record = _json(data, f"{directory.name}/record.json")
    source = _unpublishable(record)
    if source is not None:
        raise ResultsError(f"{directory.name}: the record carries a horizon from {source} baselines, which is never "
                           "published")
    if record.get("schema") != P.RECORD_SCHEMA or record.get("verification", {}).get("verdict") != "verified":
        raise ResultsError(f"{directory.name}: not a record of a verified bundle")
    if P.record_bytes(record) != data:
        raise ResultsError(f"{directory.name}: record.json is not in the record's canonical form")
    # the record's own mark first: a private suite's id means nothing on another machine
    spec = load_spec(record["spec"]["spec_id"]) if "split" not in record["spec"] else None
    if spec is None or not is_published(spec):
        raise ResultsError(f"{directory.name}: a run of a suite that is not public is never published")
    if (spec.spec_id, spec.sha256) != (record["spec"]["spec_id"], record["spec"]["sha256"]):   # an id, never a path
        raise ResultsError(f"{directory.name}: its spec is not the one shipped in this package")
    if entry.get("verification") not in ("verified", "reproduced"):
        raise ResultsError(f"{directory.name}: verification must be verified or reproduced")
    study_id = entry.get("study_id")
    if study_id is not None and not (isinstance(study_id, str) and re.fullmatch(SUB.ENTRY_ID, study_id)):
        raise ResultsError(f"{directory.name}: study_id must match {SUB.ENTRY_ID}")
    agent = record["agent"]
    if agent.get("templates") in R.NO_RESULT or (agent["kind"] == "own" and study_id is not None):
        raise ResultsError(f"{directory.name}: a quick run or a harder form is never published, and a tester's own agent is never "
                           "part of a study")
    return {
        "entry_id": entry["entry_id"], "title": entry["title"], "submitter": entry["submitter"],
        "study_id": study_id, "submitted": entry["submitted"],
        "verification": entry["verification"], "reexecuted": entry["reexecuted"],
        "spec_id": record["spec"]["spec_id"], "spec_sha256": record["spec"]["sha256"],
        "benchmark_version": record["benchmark_version"], "evidence_grade": record["evidence_grade"],
        "claims_notice": record["claims_notice"],
        "agent": {k: agent.get(k) for k in ("kind", "policy", "role", "model_id", "adapter_version") if agent.get(k)},
        "bundle_sha256": record["bundle_sha256"], "record_sha256": entry["record_sha256"],
        "normalised_episodes_sha256": record["normalised_episodes_sha256"],
        "episodes": record["counts"], "metrics": {name: _dig(record, path) for name, path in HEADLINE.items()},
        "headline": _headline(record, spec),
    }, record


# -- studies -----------------------------------------------------------------------------------------------------------
def _registered_plans(path: Path) -> Dict[str, Dict[str, Any]]:
    """The registered plans by digest. The date is the day a commit published the digest."""
    if not path.exists():
        return {}
    raw = _json(path.read_bytes(), PLANS_FILE)
    out: Dict[str, Dict[str, Any]] = {}
    try:
        if raw["schema"] != PLANS_SCHEMA:
            raise ValueError(f"schema must be {PLANS_SCHEMA}")
        for plan in raw["plans"]:
            if set(plan) != {"plan_id", "sha256", "registered"} or not re.fullmatch("[0-9a-f]{64}", plan["sha256"]):
                raise ValueError("a plan is plan_id, sha256 (64 lower-case hex digits) and registered")
            if datetime.date.fromisoformat(plan["registered"]).isoformat() != plan["registered"]:
                raise ValueError("registered must be YYYY-MM-DD")
            if plan["sha256"] in out or plan["plan_id"] in {p["plan_id"] for p in out.values()}:
                raise ValueError(f"plan {plan['plan_id']} is registered twice")
            out[plan["sha256"]] = plan
    except (KeyError, TypeError, ValueError) as e:
        raise ResultsError(f"{PLANS_FILE}: {type(e).__name__}: {e}") from None
    return out


def _load_studies(root: Path, specs: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """{study id: {file name without .json: its content}}. Anything a study does not publish is refused."""
    schemas = {"study": (STUDY_SCHEMA, STUDY_SCHEMA_V2), "plan": (C.PLAN_SCHEMA,), "compare": (C.COMPARE_VERSION,),
               "multiagent": (MM.MULTIAGENT_VERSION,)}
    shipped = [{"spec_id": spec_id, "sha256": spec["sha256"]} for spec_id, spec in specs.items()]
    out: Dict[str, Dict[str, Any]] = {}
    for directory in sorted(root.iterdir()) if root.exists() else []:
        if directory.name.startswith(".") or directory.name == PLANS_FILE:
            continue
        if not directory.is_dir():
            raise ResultsError(f"{STUDIES}/{directory.name}: neither a study folder nor {PLANS_FILE}")
        files = out[directory.name] = {}
        for path in sorted(directory.iterdir()):
            where, (kind, _, suite) = f"{directory.name}/{path.name}", path.stem.partition("-")
            if not STUDY_FILE.fullmatch(path.name) or not path.is_file():
                raise ResultsError(f"{where}: not a file a study publishes (study.json, plan.json, "
                                   "compare-<spec id>.json, multiagent-<spec id>--<agent>.json)")
            files[path.stem] = raw = _json(path.read_bytes(), where)
            if raw.get("schema") not in schemas[kind]:
                raise ResultsError(f"{where}: schema must be {' or '.join(schemas[kind])}")
            if raw.get("attestations"):
                raise ResultsError(f"{where}: attestations are for suites that are not public, and are never published")
            if kind in ("compare", "multiagent") and raw.get("spec") not in shipped:
                raise ResultsError(f"{where}: its spec (id and digest) is not one shipped in this package")
            if kind == "compare" and raw["spec"]["spec_id"] != suite:
                raise ResultsError(f"{where}: it is named for another suite than its own")
        if files.get("study", {}).get("id") != directory.name:
            raise ResultsError(f"{directory.name}: no study.json with this id")
    return out


def _add_loss(result: Dict[str, Any], claimed: set, entries: List[Tuple[Dict[str, Any], Dict[str, Any]]]) -> None:
    """Give a study's entries the loss of the team whose bundles hold their run. `claimed`: the runs of the study's teams
    so far, because a study has one such result per agent."""
    for team in result["teams"].values():
        for run in team["bundles"]:
            if run in claimed:
                raise ResultsError(f"run {run} is claimed twice by the study's teams")
            claimed.add(run)
            for entry, record in entries:
                if record["run_id"] != run:
                    continue
                if entry["spec_id"] != result["spec"]["spec_id"] or not record["agent"].get("members"):
                    raise ResultsError(f"run {run} (entry {entry['entry_id']}) is not a team's run on this suite")
                loss = team["loss"]
                entry["headline"]["multiagent_loss"] = _column(loss["estimate"], loss["cluster_boot95"], loss["clusters"],
                                                               UNPAIRED if loss["estimate"] is None else LOSS)


def _is_agent(agent: Dict[str, Any], match: Dict[str, str]) -> bool:
    """`compare._match_plan`'s rule: a plan names a model by its model_id and a reference agent by its policy."""
    (field, value), = match.items()
    return agent.get(field) == value and (field == "policy") == (agent.get("kind") != "model")


def _rank(root: Path, study_id: str, study: Dict[str, Any], spec_id: str, registered: Dict[str, Dict[str, Any]],
          used: set, loaded: List[Tuple[Dict[str, Any], Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    """What a study's comparison on one spec publishes as a ranking (None: it is not one that could; with a `reason` and no
    `bands`: excluded attempts cost it its bands). Raises ResultsError naming the first condition an `as_planned` comparison
    breaks. `used`: the plans other comparisons ranked with."""
    result = study[f"compare-{spec_id}"]

    def need(ok: Any, problem: str) -> None:
        if not ok:
            raise ResultsError(problem)
    need(result["evidence"] in ("exploratory", "as_planned"), "evidence must be exploratory or as_planned")
    agents, comparisons, bands = result["agents"], result["comparisons"], result["rank_bands"]
    scripted = all(a["agent"]["kind"] == "reference" for a in agents.values())
    need(result["reference_policies_only"] is scripted, "reference_policies_only is not what its agents say")
    if result["evidence"] == "exploratory" or scripted:
        published = {r["run_id"] for e, r in loaded if (e["study_id"], e["spec_id"]) == (study_id, spec_id)}
        for run in (run for a in agents.values() for run in a["bundles"]):
            need(run in published, f"run {run} is compared, but not published as an entry of the study")
        return None
    need(not any(a["agent"]["kind"] == "reference" for a in agents.values()),
         "its plan names a scripted policy: a ranking is of models only")

    need("plan" in study, "it is as_planned, but the study has no plan.json")
    path, digest = root / study_id / "plan.json", result["plan"]["sha256"]
    plan, on_disk = C.load_plan(path)
    # a checkout can turn the committed file's LF into CRLF, so the registered bytes may be the ones with LF
    need(digest in (on_disk, hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()),
         "plan.json is not the plan it was made with (another SHA-256)")
    need(digest in registered, f"its plan {digest} is not in {PLANS_FILE}")
    need(plan["plan_id"] == result["plan"]["plan_id"] == registered[digest]["plan_id"], "its plan has another plan_id")
    need(digest not in used, "another comparison already used its plan: a plan is for one study")
    used.add(digest)
    need({k: plan["spec"][k] for k in ("spec_id", "sha256")} == result["spec"], "its plan is for another spec")

    matches = {a["label"]: a["match"] for a in plan["agents"]}
    planned = ([(a, b, m) for m in C.METRICS for a, b in itertools.combinations(sorted(matches), 2)]
               if plan["comparisons"] == "all_pairs"
               else [(c["a"], c["b"], c["metric"]) for c in plan["comparisons"]])
    need(set(agents) == set(matches), "its agents are not the plan's")
    need(sorted((c["a"], c["b"], c["metric"]) for c in comparisons) == sorted(planned),
         "its comparisons are not the plan's")
    need(result["alpha"] == plan["alpha"] and result["correction"] == plan["correction"],
         "its alpha or correction is not the plan's")
    minimum = (plan.get("design") or {}).get("minimum_shared_generator_templates")
    need(minimum, "its plan states no design.minimum_shared_generator_templates, so nothing shows that the planned size "
                  "was reached")
    design = plan["design"]
    need("seeds" in design and type(design.get("repeats")) is int, "its plan states no design.seeds or design.repeats")
    if C.untested(result) and any(c["censored_cells"] for c in comparisons):
        return {"study_id": study_id, "spec_id": spec_id, "reason":
                f"There is no test of {', '.join(C.untested(result))}, because attempts were excluded: a provider, the "
                "environment or a spending limit stopped them."}
    for c in comparisons:
        need(c["below_plan_minimum"] is False and minimum <= c["clusters"] == len(c["cluster_mean_differences"]),
             f"{c['a']} vs {c['b']} ({c['metric']}) does not show the plan's minimum of {minimum} generator templates")
    adjusted = C.holm([c["p_value"] for c in comparisons])
    need(all(c["p_holm"] == p and c["significant"] is (p is not None and p < plan["alpha"])
             for c, p in zip(comparisons, adjusted)), "its adjusted p-values or verdicts do not follow from its p-values")
    need(bands["bands"] is not None, f"it has no rank bands ({bands.get('reason')})")
    # the bands again from the comparisons and the published scores, whose ties keep the order they have in the file
    listed = [x for b in bands["bands"] for x in zip(b["agents"], b["success_on_common_cells"])]
    need(sorted(label for label, _ in listed) == sorted(agents), "its rank bands do not hold every agent once")
    again = C.rank_bands([{"label": label} for label, _ in listed], comparisons,
                         {(label, "success"): ({"all": [s + 1e-9 * (len(listed) - i)]}, {})
                          for i, (label, s) in enumerate(listed)})
    need({**again, "common_cells": bands["common_cells"]} == bands, "its rank bands do not follow from its comparisons")
    need(type(bands["common_cells"]) is int
         and 0 < bands["common_cells"] <= min(c["cells"] for c in comparisons if c["metric"] == "success"),
         "common_cells is more than two of its agents share")

    day = datetime.date.fromisoformat(registered[digest]["registered"])
    runs, entry_ids = [run for a in agents.values() for run in a["bundles"]], {}
    spec = load_spec(spec_id)
    raw = spec.raw                                            # its own seeds and repeats are recorded as None
    planned_seeds = sorted(design["seeds"] or raw["seeds"])
    need(len(set(runs)) == len(runs), "it lists a run twice")
    for label, agent in agents.items():
        need(agent["bundles"], f"{label} has no run")
    for entry, record in loaded:
        need((entry["study_id"], entry["spec_id"]) != (study_id, spec_id) or record["run_id"] in runs
             or not any(_is_agent(record["agent"], m) for m in matches.values()),
             f"the study publishes run {record['run_id']} of a compared agent, but the comparison leaves it out")
    for label, agent in agents.items():
        found, seeds = [], set()
        for run in agent["bundles"]:
            of_run = [(e, r) for e, r in loaded if r["run_id"] == run]
            need(len(of_run) == 1 and (of_run[0][0]["study_id"], of_run[0][0]["spec_id"]) == (study_id, spec_id),
                 f"run {run} of {label} must be published by exactly one entry, of this study and spec")
            entry, record = of_run[0]
            need(_is_agent(record["agent"], matches[label])
                 and all(record["agent"].get(k) == v for k, v in agent["agent"].items()),
                 f"the entry {entry['entry_id']} is of another agent than {label}")
            need(day < datetime.datetime.strptime(run[:16], "%Y%m%dT%H%M%SZ").date(),
                 f"its plan was registered on {day}, not before the day run {run} started")
            need((record["agent"].get("repeats") or raw["repeats"]) == design["repeats"],
                 f"the repeats of run {run} are not the plan's {design['repeats']}")
            need(SUB.whole_suite(record, spec, record["agent"]["seeds"]), f"run {run} of {label} is not a run of the whole suite")
            seeds |= set(record["agent"]["seeds"] or raw["seeds"])
            found.append((entry["entry_id"], record["workflow"]["oracle_success"]))
        need(sorted(seeds) == planned_seeds, f"the seeds of {label} are {sorted(seeds)}, not the plan's {planned_seeds}")
        need(all(agent["success"][k] == sum(block[k] for _, block in found) for k in ("numerator", "denominator")),
             f"the successes of {label} are not those of its entries")
        entry_ids[label] = sorted(e for e, _ in found)
    return {"study_id": study_id, "spec_id": spec_id, "plan_id": plan["plan_id"], "plan_sha256": digest,
            "registered": registered[digest]["registered"], "alpha": plan["alpha"],
            "common_cells": bands["common_cells"], "rule": again["rule"],
            "bands": [{"band": b["band"], "agents": [
                {"label": label, "entry_ids": entry_ids[label], "success_on_common_cells": score}
                for label, score in zip(b["agents"], b["success_on_common_cells"])]} for b in again["bands"]]}


def _add_studies(root: Path, loaded: List[Tuple[Dict[str, Any], Dict[str, Any]]], specs: Dict[str, Any]
                 ) -> List[Dict[str, Any]]:
    """Give the entries their multi-agent loss -> what `_rank` says of every study that has or could have a ranking."""
    registered, studies = _registered_plans(root / PLANS_FILE), _load_studies(root, specs)
    for entry, _ in loaded:
        if entry["study_id"] not in (None, *studies):
            raise ResultsError(f"{entry['entry_id']}: its study {entry['study_id']} is not in {STUDIES}")
    ranked, used = [], set()
    for study_id, study in studies.items():
        entries, claimed = [x for x in loaded if x[0]["study_id"] == study_id], set()
        if "plan" in study and not any(name.startswith("compare-") for name in study):
            raise ResultsError(f"{study_id}: it has a plan.json, but no comparison")
        for name, result in study.items():
            kind, _, spec_id = name.partition("-")
            try:
                if kind == "multiagent":
                    _add_loss(result, claimed, entries)
                elif kind == "compare":
                    ranked.append(_rank(root, study_id, study, spec_id, registered, used, loaded))
            except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
                known = isinstance(e, (ResultsError, C.CompareError, C.InputError))
                raise ResultsError(f"{study_id}/{name}.json: "
                                   + (str(e) if known else f"malformed ({type(e).__name__}: {e})")) from None
    return [x for x in ranked if x is not None]


def build(results_dir: Path = SUB.RESULTS_DIR) -> Dict[str, Any]:
    """The results of the entries in `results_dir` and the studies in the folder `finrel-studies` beside it."""
    loaded = ([_load(d) for d in sorted(results_dir.iterdir()) if d.is_dir() and not d.name.startswith(".")]
              if results_dir.exists() else [])
    specs = {}
    for path in sorted(SPEC_DIR.glob("*.json")):
        spec = load_spec(str(path))
        specs[spec.spec_id] = {
            "benchmark_version": spec.benchmark_version, "sha256": spec.sha256, "status": spec.status,
            "templates": len(spec.templates), "families": [f["family_id"] for f in spec.raw["families"]],
            "admitted": sum(1 for t in spec.templates if t.state == "admitted"),
            "heldout_registered": (spec.raw.get("heldout") or {}).get("templates"),
        }
    own = sorted((e for e, r in loaded if r["agent"]["kind"] == "own"), key=lambda e: (e["spec_id"], e["entry_id"]))
    loaded = [x for x in loaded if x[1]["agent"]["kind"] != "own"]
    studies = _add_studies(results_dir.with_name(STUDIES), loaded, specs)
    ranked, unranked = [s for s in studies if "bands" in s], [s for s in studies if "bands" not in s]
    banded = {e for study in ranked for band in study["bands"] for agent in band["agents"] for e in agent["entry_ids"]}
    for entry, record in loaded:
        if entry["entry_id"] in banded:
            agent = record["agent"]
            entry.update(evidence_grade="confirmatory", claims_notice=CONFIRMATORY + (
                CONFIRMATORY_HOSTED if agent.get("hosting") == "api" else
                CONFIRMATORY_SCRIPTED if agent["kind"] == "reference" else ""))
    entries = sorted((e for e, _ in loaded), key=lambda e: (e["spec_id"], e["evidence_grade"], e["entry_id"]))
    return {"schema": RESULTS_SCHEMA, "notice": (NOTICE_RANKED if ranked else NOTICE) + (NOTICE_OWN if own else ""),
            "ranking": {"studies": ranked} if ranked else None, **({"unranked": unranked} if unranked else {}),
            "specs": specs, "entries": entries, **({"own_agents": own} if own else {})}


def render(results: Dict[str, Any]) -> bytes:
    return (json.dumps(results, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m minilab.finbench.results", description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed output is not what the entries build")
    ap.add_argument("--out", type=Path, default=OUTPUT)
    a = ap.parse_args(argv)
    try:
        data = render(build())
    except (ResultsError, OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if a.check:
        current = a.out.read_bytes().replace(b"\r\n", b"\n") if a.out.exists() else b""
        if current != data:
            print(f"{a.out} is not what the committed entries build: run python -m minilab.finbench.results",
                  file=sys.stderr)
            return 1
        print(f"{a.out}: up to date")
        return 0
    a.out.write_bytes(data)
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
