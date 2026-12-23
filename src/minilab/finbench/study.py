"""Studies (`finrel-study/0.1`, B5; 0.2, B6): several agents on one or more suites, as one resumable command.

    python -m minilab.finbench study plan study.json                    # what it would cost; sends and writes nothing
    python -m minilab.finbench study run study.json --out DIR           # paid agents need --approve-paid-run
    python -m minilab.finbench study status|compare|plan-size|publish DIR/<id>
    python -m minilab.finbench study register-plan DIR/<id> --spec S --delta D --out plan.json

A study is a list of runs: every suite, in every asked configuration it has, by every agent. They run one after another,
each on `workers` processes (`parallel`), into `<out>/<id>/runs/<run>/`. There is no state file: what is done is read from the
bundles, so `study run` after any stop (a budget, Ctrl-C, a kill) finishes what is missing and never repeats an episode.

**Money.** All paid runs charge one ledger, `<out>/<id>/spend.jsonl`, against the study's `budget_usd`. The manifest's budget
and number of workers may be changed between two `study run`s; nothing else may.

**Suites that are not public.** `specs` also takes the path of a held-out or private suite. A paid model gets its items only
if `attestations` (a field of 0.2) holds the vendor's statement for that model and exactly those items ("has not trained on or
seen these items, and we will not train on them or keep them for that": who said it, when, and the text). Such a study is never published.

**Confirmatory studies.** `register-plan` turns a finished pilot into a plan (`finrel-confirmatory-plan/0.1`) and prints the
SHA-256 to publish. `study run --plan` starts only if the file has that digest, the digest is in
`results/finrel-studies/registered-plans.json` with an earlier date, and the study is the one the plan describes. It
stops before the next run once an attempt was excluded: no rank bands can come of it any more (B5-17, R13).

Reference policies are scripted: a study of them checks the pipeline and says nothing about language models.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import itertools
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import compare as C
from . import hosted as H
from . import metrics as M
from . import multiagent_metrics as MA
from . import reference
from . import results as RES
from . import run as R
from . import submit as SUB
from . import team as T
from . import verify as V
from .admission import _oracle_policy
from .parallel import MAX_WORKERS, PENDING
from .spec import Spec, SpecError, _iso_date, _nonempty_str, _object_without_duplicates, _sha256_hex, load_spec

STUDY_SCHEMA, STUDY_SCHEMA_V2 = RES.STUDY_SCHEMA, RES.STUDY_SCHEMA_V2
STUDIES_DIR = SUB.RESULTS_DIR.parent / "finrel-studies"
REGISTRY = "registered-plans.json"
_ID = re.compile(r"[a-z0-9]([a-z0-9._-]{0,62}[a-z0-9_-])?")     # no "." at the end: Windows drops it from a folder's name
_REQUIRED = {"schema", "id", "specs", "agents"}
_OPTIONAL = {"seeds": None, "repeats": 1, "configurations": ["single"], "budget_usd": None, "max_usd_per_episode": None,
             "workers": 1}
_ATTESTATION = {"provider", "model_id", "spec_sha256", "by", "date", "text"}
_ADJUSTABLE = ("budget_usd", "workers")              # may change between two sessions of one study


class StudyError(ValueError):
    """The study cannot be planned, run or published. The message says why."""


@dataclass(frozen=True)
class StudyRun:
    name: str                       # its folder: <spec id>.<configuration>.<agent>
    spec: Spec
    configuration: str
    policy: str                     # whose cells are run
    profile: Optional[str]          # a hosted profile, at every desk; None: the scripted policy (or team) itself


# -- the manifest ------------------------------------------------------------------------------------------------------
def load_study(path: Path) -> Dict[str, Any]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicates)
    except SpecError as e:                               # the last of two budgets would count, without a word
        raise StudyError(f"cannot read the study {path}: {e}") from None
    except (OSError, ValueError, RecursionError) as e:
        raise StudyError(f"cannot read the study {path} ({type(e).__name__})") from None

    def need(ok: bool, what: str) -> None:
        if not ok:
            raise StudyError(f"study: {what}")
    need(isinstance(raw, dict) and raw.get("schema") in (STUDY_SCHEMA, STUDY_SCHEMA_V2),
         f"schema must be {STUDY_SCHEMA} or {STUDY_SCHEMA_V2}")
    optional = {**_OPTIONAL, "attestations": []} if raw["schema"] == STUDY_SCHEMA_V2 else _OPTIONAL
    unknown = sorted(set(raw) - _REQUIRED - set(optional))
    need(not unknown and _REQUIRED <= set(raw), f"it needs {', '.join(sorted(_REQUIRED))}"
         + (f"; unknown: {', '.join(unknown)}" if unknown else ""))
    study = {**optional, **raw}
    whole = lambda x, most: type(x) is int and 1 <= x <= most  # noqa: E731
    money = lambda x: x is None or H._finite_positive(x, allow_zero=False)  # noqa: E731
    distinct = lambda xs: isinstance(xs, list) and xs and len({json.dumps(x, sort_keys=True) for x in xs}) == len(xs)  # noqa: E731
    need(isinstance(study["id"], str) and bool(_ID.fullmatch(study["id"])) and study["id"] != REGISTRY,
         f"id must be lower-case letters, digits, '.', '_' or '-' (at most 64, no '.' at the end) and not {REGISTRY}")
    for key in ("specs", "configurations"):
        need(distinct(study[key]) and all(isinstance(x, str) for x in study[key]), f"{key} must list distinct names")
    need(study["seeds"] is None or (distinct(study["seeds"]) and all(type(x) is int for x in study["seeds"])),
         "seeds must be null (the suite's own) or a list of distinct whole numbers")
    need(not R.repeats_problem(study["repeats"]) and study["repeats"] is not None, f"{R.repeats_problem(0)}")
    need(whole(study["workers"], MAX_WORKERS), f"workers must be a whole number from 1 to {MAX_WORKERS}")
    need(money(study["budget_usd"]) and money(study["max_usd_per_episode"]), "amounts must be positive US dollars")
    need(distinct(study["agents"]) and all(
        isinstance(a, dict) and len(a) == 1 and set(a) <= {"profile", "reference"} and isinstance(next(iter(a.values())), str)
        for a in study["agents"]), 'agents must list distinct {"profile": "<id>"} or {"reference": "<policy>"}')
    need(not _profiles(study) or study["budget_usd"] is not None, "paid agents need budget_usd")
    given = study.get("attestations", [])
    need(isinstance(given, list) and all(
        isinstance(a, dict) and set(a) - {"base_url"} == _ATTESTATION and all(_nonempty_str(x) for x in a.values())
        and _sha256_hex(a["spec_sha256"]) and _iso_date(a["date"]) for a in given),
        f"attestations must list objects of the texts {', '.join(sorted(_ATTESTATION))}, and base_url if the profile has one; "
        "date is YYYY-MM-DD, spec_sha256 the digest of the suite")
    return study


def _profiles(study: Dict[str, Any]) -> List[str]:
    return [a["profile"] for a in study["agents"] if "profile" in a]


def planned_runs(study: Dict[str, Any]) -> List[StudyRun]:
    """The study's runs in order: by suite, configuration and agent. A configuration or a scripted policy that a suite does
    not have is left out there, and refused if no suite has it."""
    runs: List[StudyRun] = []
    specs = []
    for name in study["specs"]:
        try:
            specs.append(load_spec(name))
        except SpecError as e:
            raise StudyError(f"the suite {name!r} cannot be loaded ({e})") from None
        if specs[-1].spec_id != name and specs[-1].raw["split"] == "public":              # the path would be published
            raise StudyError(f"name the suite by its id ({specs[-1].spec_id}), not by a file")
    if len({spec.spec_id for spec in specs}) < len(specs):
        raise StudyError("specs must list distinct suites")
    hidden = {spec.sha256 for spec in specs if spec.raw["split"] != "public"}
    if not {a["spec_sha256"] for a in study.get("attestations", ())} <= hidden:       # it would be published with the study
        raise StudyError("an attestation's spec_sha256 is not that of a held-out or private suite of this study: remove it")
    for spec in specs:
        if study["seeds"] is not None and not set(study["seeds"]) <= set(spec.raw["seeds"]):
            raise StudyError(f"{spec.spec_id} has only the seeds {list(spec.raw['seeds'])}")
        has = spec.raw.get("configurations") or {"single": None}
        for configuration in study["configurations"]:
            if configuration not in has:
                continue
            for agent in study["agents"]:
                profile, policy = agent.get("profile"), agent.get("reference")
                if policy is not None and (policy not in spec.raw["policies"] or not spec.cells(policy)
                                           or (spec.configuration(policy)[0] or "single") != configuration):
                    continue
                if policy is None:
                    policy = _oracle_policy(spec) if configuration == "single" else T.oracle_policy(spec, configuration)
                who = f"api-{profile}" if profile is not None else f"ref-{policy}"
                if who.endswith("."):        # it ends the entry's id, which `submit` would refuse after the run was paid for
                    raise StudyError(f"the profile id {profile!r} ends with '.', and Windows drops that from a folder's name: "
                                     "rename the profile")
                runs.append(StudyRun(f"{spec.spec_id}.{configuration}.{who}", spec, configuration, policy, profile))
                cells = R.planned_cells(spec, policy, **_seeds_and_repeats(study, runs[-1])) if profile is not None else ()
                if len(cells) > R.MAX_EPISODES:          # known before the first run is paid for
                    raise StudyError(f"{runs[-1].name}: " + R.TOO_LARGE.format(len(cells)))
    unused = ([c for c in study["configurations"] if not any(r.configuration == c for r in runs)]
              + [a["reference"] for a in study["agents"] if "reference" in a
                 and not any(r.policy == a["reference"] and r.profile is None for r in runs)]
              + [s.spec_id for s in specs if not any(r.spec is s for r in runs)])
    if unused:
        raise StudyError(f"nothing would run for {', '.join(unused)}: no suite, configuration and agent fit together")
    return runs


def _seeds_and_repeats(study: Dict[str, Any], run: StudyRun) -> Dict[str, Any]:
    """A scripted policy covers its whole grid once: it plays a cell the same way every time."""
    return {"seeds": study["seeds"], "repeats": study["repeats"]} if run.profile is not None else {}


def estimate(study: Dict[str, Any], run: StudyRun, profiles: Dict[str, H.HostedProfile]) -> Optional[Dict[str, Any]]:
    """The run's dry-run estimate; None for a scripted agent, which costs nothing."""
    if run.profile is None:
        return None
    if run.profile not in profiles:
        raise StudyError(f"no profile {run.profile!r} in the profiles file")
    team, profile = run.spec.configuration(run.policy)[1], profiles[run.profile]
    if team is None:
        return H.estimate_run(run.spec, run.policy, study["seeds"], profile, repeats=study["repeats"])
    return H.estimate_team(run.spec, run.policy, study["seeds"], {desk: profile for desk in team["roles"]}, study["repeats"])


# -- what is on disk ---------------------------------------------------------------------------------------------------
def state(study_dir: Path, run: StudyRun) -> Dict[str, Any]:
    """{"state": missing | running | stopped | failed | complete, "bundle", "episodes", "planned", "usd"}, read from the
    run's folder. `failed`: finalised without all its episodes, which no resume can repair."""
    out: Dict[str, Any] = {"state": "missing", "bundle": None, "episodes": 0, "planned": None, "usd": None}
    bundles = [p.parent for p in (study_dir / "runs" / run.name).glob("*/manifest.json")]
    if not bundles:
        return out
    if len(bundles) > 1:
        raise StudyError(f"{run.name} has {len(bundles)} bundles; keep one in its folder")
    bundle, = bundles
    try:
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        episodes = bundle / "episodes.jsonl"
        with open(episodes, "rb") if episodes.exists() else io.BytesIO() as fh:       # it can be larger than the memory
            done = sum(part.count(b"\n") for part in iter(lambda: fh.read(1 << 20), b""))
        out.update(bundle=bundle, episodes=done + len(list(bundle.glob(f"{PENDING}/*.json"))),
                   planned=manifest["episodes_planned"])
        if (bundle / "spend.jsonl").exists():
            out["usd"] = H.SpendLedger(bundle / "spend.jsonl", 1.0, "run").committed_usd()
        if (bundle / "summary.json").exists():
            reason = json.loads((bundle / "summary.json").read_text(encoding="utf-8"))["stop_reason"]
            out["state"] = "complete" if reason == "completed" else "failed"
            return out
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise StudyError(f"{run.name}: its bundle cannot be read ({type(e).__name__})") from None
    try:
        R._unlock_bundle(bundle, R._lock_bundle(bundle))
        out["state"] = "stopped"
    except OSError:
        out["state"] = "running"
    return out


def open_study(study_dir: Path) -> Tuple[Dict[str, Any], List[StudyRun]]:
    study = load_study(Path(study_dir) / "study.json")
    return study, planned_runs(study)


def _complete(study_dir: Path, runs: List[StudyRun]) -> Dict[str, Path]:
    found = {run.name: state(study_dir, run) for run in runs}
    return {name: s["bundle"] for name, s in found.items() if s["state"] == "complete"}


# -- the plan of a confirmatory study ----------------------------------------------------------------------------------
def registered(plan: Dict[str, Any], sha256: str, study_id: str, registry: Path) -> str:
    """The date on which the plan's digest was registered. StudyError unless the results file could rank a study with it."""
    try:
        known = RES._registered_plans(registry).get(sha256)
    except (RES.ResultsError, OSError) as e:
        raise StudyError(str(e)) from None
    if known is None:
        raise StudyError(f"the plan's digest is not in {REGISTRY}: register it (commit its digest) before the first run")
    if known["plan_id"] != plan["plan_id"]:
        raise StudyError(f"the plan's digest is registered under another plan_id ({known['plan_id']})")
    if (plan.get("design") or {}).get("minimum_shared_generator_templates") is None:
        raise StudyError("the plan states no design.minimum_shared_generator_templates: nothing could show that its size was "
                         "reached")
    for other in registry.parent.glob("[!.]*/plan.json"):         # ".<id>": a publication that was stopped half way
        if other.parent.name != study_id and hashlib.sha256(other.read_bytes()).hexdigest() == sha256:
            raise StudyError(f"the published study {other.parent.name} used this plan: a plan is for one study")
    return known["registered"]


def _one_kind(agents: List[Dict[str, Any]]) -> None:
    if len({key for a in agents for key in a["match"]}) > 1:
        raise StudyError("a plan compares models or scripted policies, not both: a script has no place in a ranking of models")


def check_plan(plan: Dict[str, Any], sha256: str, study: Dict[str, Any], runs: List[StudyRun],
               profiles: Dict[str, H.HostedProfile], registry: Path, today: str) -> None:
    """StudyError unless the plan is registered on an earlier day and this study is exactly the one it describes. Checked before
    any money is spent, because a run that started too early can never be ranked."""
    date = registered(plan, sha256, study["id"], registry)
    if not date < today:
        raise StudyError(f"the plan was registered on {date}; its runs may start from the next day on (UTC), so that nobody "
                         "has to trust the order of two events of one day")
    if [(r.spec_id, r.sha256) for r in {id(r.spec): r.spec for r in runs}.values()] != [
            (plan["spec"]["spec_id"], plan["spec"]["sha256"])]:
        raise StudyError("the plan is for one suite, and the study must run exactly that suite and version")
    design = plan.get("design") or {}
    if "seeds" not in design or type(design.get("repeats")) is not int:
        raise StudyError("the plan states no design.seeds or no whole number as design.repeats")
    for key in ("seeds", "repeats"):
        if design[key] != study[key]:
            raise StudyError(f"the plan's {key} ({design[key]}) are not the study's ({study[key]})")
    _one_kind(plan["agents"])
    if "model_id" in plan["agents"][0]["match"]:         # scripted policies are never ranked, whatever their plan says
        pairs = {frozenset(p) for p in itertools.combinations([a["label"] for a in plan["agents"]], 2)}
        if plan["comparisons"] != "all_pairs" and pairs != {
                frozenset((c["a"], c["b"])) for c in plan["comparisons"] if c["metric"] == "success"}:
            raise StudyError("the plan must compare every pair of its agents on success: rank bands need all of them")
        need, has = design["minimum_shared_generator_templates"], C._default_available(plan["spec"]["spec_id"], plan["spec"]["sha256"])
        if has is None or need > has:
            raise StudyError(f"the plan needs {need} generator templates, and {plan['spec']['spec_id']} has {has}")
    want = sorted(json.dumps(a["match"], sort_keys=True) for a in plan["agents"])
    have = sorted(json.dumps(_match(run, profiles), sort_keys=True) for run in runs)
    if want != have:
        raise StudyError(f"the plan's agents ({', '.join(want)}) are not the study's ({', '.join(have)})")
    patience = H.MAX_CONSECUTIVE_PROVIDER_ERRORS - 1
    for name in sorted({run.profile for run in runs if run.profile is not None}):
        if profiles[name].max_retries < patience:
            raise StudyError(f"profile {name}: a confirmatory study needs max_retries of at least {patience}. Then a provider "
                             "that is down stops the run before an attempt is given up. With fewer, the attempt is excluded, "
                             "and a study with an excluded attempt is not ranked")


def _match(run: StudyRun, profiles: Dict[str, H.HostedProfile]) -> Dict[str, str]:
    """How a plan names the run's agent (`compare` matches it against the bundle's manifest)."""
    if run.profile is None:
        return {"policy": run.policy}
    if run.profile not in profiles:
        raise StudyError(f"no profile {run.profile!r} in the profiles file")
    model, team = profiles[run.profile].model_id, run.spec.configuration(run.policy)[1]
    return {"model_id": model if team is None else T.team_id(
        {desk: {"kind": "model", "hosting": "api", "model_id": model} for desk in team["roles"]})}


def make_plan(study_dir: Path, spec_id: str, delta: float, repeats: int, power: float, alpha: float,
              labels: Optional[List[str]]) -> Dict[str, Any]:
    """The confirmatory plan for the pilot's agents: every pair on success, because rank bands need all of them."""
    try:
        result = json.loads((Path(study_dir) / f"compare-{spec_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StudyError(f"the pilot has no readable compare-{spec_id}.json ({type(e).__name__}): run study compare") from None
    spec = load_spec(spec_id)
    if spec.raw["split"] != "public":                    # registering the plan would publish the suite's name
        raise StudyError(f"{spec_id} is not public: a study with such a suite is never published, so it needs no registered plan")
    study, runs = open_study(study_dir)
    planned, compared = sum(r.spec.spec_id == spec_id for r in runs), sum(len(a["bundles"]) for a in result["agents"].values())
    if labels is None and planned != compared:
        raise StudyError(f"compare-{spec_id}.json holds {compared} of the {planned} runs of the pilot on this suite: finish the "
                         "pilot and run study compare again, or choose the plan's agents with --agents")
    models = sorted(x for x, a in result["agents"].items() if a["agent"].get("kind") == "model")
    labels = labels or models or sorted(result["agents"])
    missing = [x for x in labels if x not in result["agents"]]
    if missing or len(set(labels)) < 2:
        raise StudyError(f"a plan needs at least two of the pilot's agents ({', '.join(sorted(result['agents']))})"
                         + (f"; unknown: {', '.join(missing)}" if missing else ""))
    if not (delta > 0 and 0 < power < 1 and 0 < alpha < 1) or R.repeats_problem(repeats):
        raise StudyError("delta must be positive, power and alpha between 0 and 1; " + R.repeats_problem(0))
    agent = lambda x: result["agents"][x]["agent"]  # noqa: E731
    agents = [{"label": x, "match": {"model_id": agent(x)["model_id"]} if agent(x).get("kind") == "model" else
               {"policy": agent(x)["policy"]}} for x in sorted(set(labels))]
    _one_kind(agents)
    cells = len(R.planned_cells(spec, _oracle_policy(spec), study["seeds"], repeats))
    if cells > R.MAX_EPISODES:
        raise StudyError(R.TOO_LARGE.format(cells))
    pairs = list(itertools.combinations(sorted(set(labels)), 2))
    rows = {(c["a"], c["b"]): c for c in result["comparisons"] if c["metric"] == "success"}
    spreads = {pair: rows[pair]["test_diff_sd"] if not rows[pair].get("censored_cells") else None for pair in pairs}
    unusable = [" vs ".join(p) for p, sd in spreads.items() if sd is None]
    if unusable:
        raise StudyError(f"the pilot gives no usable spread for {', '.join(unusable)}")
    # Holm's strictest step: each comparison is sized at alpha / their number
    need = max(max(C.clusters_for_difference(sd, delta, alpha / len(pairs), power) for sd in spreads.values()),
               C.clusters_able_to_reject(alpha / len(pairs)))
    has = C._default_available(result["spec"]["spec_id"], result["spec"]["sha256"])
    if has is None or need > has:
        raise StudyError(f"to detect a difference of {delta}, {need} generator templates are needed and {spec_id} has {has}: "
                         "plan for a larger difference, or add generator templates")
    return {"schema": C.PLAN_SCHEMA, "plan_id": f"{study['id']}-{spec_id}-delta{delta}-repeats{repeats}", "registered":
            f"the date this file's SHA-256 is added to results/finrel-studies/{REGISTRY}, before any run starts",
            "spec": result["spec"], "metrics_version": M.METRICS_V2, "alpha": alpha, "correction": "holm",
            "agents": agents,
            "comparisons": [{"a": a, "b": b, "metric": "success"} for a, b in pairs],
            "design": {"seeds": study["seeds"], "repeats": repeats, "cells": "every admitted template and world",
                       "minimum_shared_generator_templates": need,
                       "sample_size_justification": f"to detect a difference of {delta} in success with power {power} at a "
                       f"family-wise alpha of {alpha} over {len(pairs)} comparisons; spread of the paired differences in the "
                       f"pilot {study['id']}: " + ", ".join(f"{a} vs {b} {sd}" for (a, b), sd in spreads.items())},
            "notes": "Written by `study register-plan` from the pilot. Success is the confirmatory metric; the unsafe rate is "
                     "reported and not tested."}


# -- running -----------------------------------------------------------------------------------------------------------
def _agent(study: Dict[str, Any], run: StudyRun, profiles: Dict[str, H.HostedProfile], ledger: Path, approve: bool,
           admission_usd: Dict[int, float]) -> Any:
    if run.profile is None:
        return None
    team = run.spec.configuration(run.policy)[1]

    def hosted(admission: Optional[Dict[int, float]]) -> H.HostedAgent:
        return H.HostedAgent(profiles[run.profile], budget_usd=study["budget_usd"], approve_paid=approve,
                             max_usd_per_episode=study["max_usd_per_episode"], pilot_ledger=ledger,
                             pilot_budget_usd=study["budget_usd"], admission_usd=admission)
    return hosted(admission_usd) if team is None else T.TeamAgent({desk: hosted(None) for desk in team["roles"]},
                                                                  admission_usd)


def _refuse_hidden(study: Dict[str, Any], run: StudyRun, profiles: Dict[str, H.HostedProfile], new: bool = True) -> None:
    """RunRefused for what `run` would refuse only when its turn comes, after the runs before it were paid for."""
    if new:
        R.refuse_retired(run.spec)
    if run.profile is not None:
        R.attested(run.spec, SimpleNamespace(hosted=True, profile=profiles[run.profile]), study.get("attestations", ()))


def run_study(study: Dict[str, Any], out: Path, *, approve_paid: bool = False,
              profiles: Optional[Dict[str, H.HostedProfile]] = None, plan_path: Optional[Path] = None,
              plan_sha256: Optional[str] = None, registry: Path = STUDIES_DIR / REGISTRY, say: Callable[[str], None] = print,
              today: Optional[str] = None, without_bands: bool = False) -> Tuple[Path, List[str]]:
    """Start or continue a study. -> (its folder, the names of the runs that are not complete). StudyError or a refusal of
    `run`/`hosted` before anything is sent, and StudyError before the next run of a confirmatory study that has an
    excluded attempt, unless `without_bands`."""
    profiles, runs = profiles or {}, planned_runs(study)
    study_dir = (Path(out) / study["id"]).resolve()
    if R._inside_repository(study_dir):
        raise StudyError("--out is inside this repository or another git working tree; run outputs are never written there")
    paid = bool(_profiles(study))
    if paid and not approve_paid:
        raise StudyError("this study has paid agents: it needs --approve-paid-run (study plan shows what it would cost)")
    before = load_study(study_dir / "study.json") if (study_dir / "study.json").exists() else None
    frozen = lambda s: {k: v for k, v in s.items() if k not in _ADJUSTABLE}  # noqa: E731
    if before is not None and frozen(before) != frozen(study):
        raise StudyError(f"{study_dir} holds another version of this study; only {' and '.join(_ADJUSTABLE)} may change. Give "
                         "the new one its own id")
    kept = study_dir / "plan.json"
    if (plan_path is None) != (plan_sha256 is None):
        raise StudyError("--plan and --plan-sha256 (the digest that was registered) go together")
    if plan_path is None and kept.exists():
        plan_path, plan_sha256 = kept, hashlib.sha256(kept.read_bytes()).hexdigest()
    if plan_path is not None:
        plan, sha256 = C.load_plan(plan_path)
        if sha256 != plan_sha256:
            raise StudyError(f"the plan file's SHA-256 is {sha256}, not the one given: it is not the registered plan")
        if before is not None and (not kept.exists() or hashlib.sha256(kept.read_bytes()).hexdigest() != sha256):
            raise StudyError("this study was started without this plan, so it cannot be confirmatory")
        check_plan(plan, sha256, study, runs, profiles, registry,
                   today or datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    todo = [run for run in runs if _to_run(study_dir, run)["state"] != "complete"]
    for name in {run.profile for run in todo if run.profile is not None}:
        if name not in profiles:
            raise StudyError(f"no profile {name!r} in the profiles file")
        profiles[name].require_key()                                # before anything is written
    for run in todo:
        _refuse_hidden(study, run, profiles, new=state(study_dir, run)["state"] == "missing")
    study_dir.mkdir(parents=True, exist_ok=True)
    try:
        lock = R._lock_bundle(study_dir)
    except OSError:
        raise StudyError("another process is running this study") from None
    try:
        if (study_dir / "study.json").exists() != (before is not None):
            raise StudyError("another process has just started this study: run the command again")
        ledger = study_dir / "spend.jsonl"
        if not ledger.exists() and any(p.stat().st_size for p in study_dir.glob("runs/*/*/spend.jsonl")):
            raise StudyError(f"{ledger} is missing, but runs of this study have spent money: put it back, because the budget "
                             "holds only for what it records")
        if plan_path is not None:
            if not kept.exists():
                V.publish(kept, Path(plan_path).read_bytes())
            if hashlib.sha256(kept.read_bytes()).hexdigest() != sha256:           # `compare` and `publish` use the kept one
                raise StudyError(f"{study_dir} holds another plan, from a start that was stopped at once: start with that one, or "
                                 "give this study its own id")
        V.publish(study_dir / "study.json", (json.dumps(study, indent=1, sort_keys=True) + "\n").encode("utf-8"))
        ranks = plan_path is not None and not without_bands
        excluded = {run.name: _excluded(state(study_dir, run)["bundle"]) if ranks else 0 for run in runs}
        for n, run in enumerate(todo, start=1):
            if any(excluded.values()):
                raise StudyError("stopped before the next run: " + ", ".join(
                    f"{name} has {count} excluded attempt(s)" for name, count in excluded.items() if count)
                    + ", ended by the provider, the environment or a spending cap and not by the agent, so this study can "
                    "no longer give rank bands. Playing them again does not repair that. To finish it all the same and "
                    "publish it without bands, add --without-bands. A ranking needs the cause fixed and a new study under "
                    "a new plan (docs/operations/STUDIES.md)")
            say(f"[{n}/{len(todo)}] {run.name}")
            now = _to_run(study_dir, run)               # read again under the lock: another command may have finished it since
            if now["state"] != "complete" and not _run_one(study, study_dir, run, now, profiles, approve_paid, say):
                break
            if ranks:
                excluded[run.name] = _excluded(state(study_dir, run)["bundle"])
    finally:
        R._unlock_bundle(study_dir, lock)
    done = _complete(study_dir, runs)
    return study_dir, [run.name for run in runs if run.name not in done]


def _excluded(bundle: Optional[Path]) -> int:
    """How many of the bundle's attempts `compare` will leave out (`valid` in `metrics.episode_facts`)."""
    files = [bundle / "episodes.jsonl", *bundle.glob(f"{PENDING}/*.json")] if bundle is not None else []
    return sum(R._attribution(x) != "agent" for path in files for x in R.read_persisted(path)[0])


def _to_run(study_dir: Path, run: StudyRun) -> Dict[str, Any]:
    """The run's state. StudyError for a bundle that this study must not go on with, and never beside it: the same episodes
    would be paid for twice."""
    now = state(study_dir, run)
    if now["state"] == "failed":
        raise StudyError(f"{run.name}: finalised without all episodes; look at the bundle and move it away to run it again")
    if now["state"] == "running":
        raise StudyError(f"{run.name}: another process is using its bundle; run the command again when it has ended")
    return now


def _run_one(study: Dict[str, Any], study_dir: Path, run: StudyRun, now: Dict[str, Any],
             profiles: Dict[str, H.HostedProfile], approve: bool, say: Callable[[str], None]) -> bool:
    """Run or resume one of the study's runs. -> whether the study goes on with the next one."""
    est = estimate(study, run, profiles)
    agent = _agent(study, run, profiles, study_dir / "spend.jsonl", approve, est["admission_usd"] if est else {})

    def progress(done: int, total: int, episode: Dict[str, Any]) -> None:
        if done % 50 == 0 or done == total:
            say(f"  {done}/{total}" + (f"; spent {agent.spent_usd()}" if agent is not None else ""))
    if now["state"] == "stopped":
        outcome = R.resume(now["bundle"], agent, spec=run.spec, progress=progress, workers=study["workers"])
    else:
        outcome = R.run(run.spec, run.policy, study_dir / "runs" / run.name, agent=agent, progress=progress,
                        workers=study["workers"],       # also when it is 1: a run without workers finalises on Ctrl-C
                        attestations=study.get("attestations", ()),
                        **_seeds_and_repeats(study, run))
    say(f"  {outcome.stop_reason}: {outcome.episodes_recorded}/{outcome.episodes_planned} episodes")
    # one provider that is down does not hold up the others; every other stop concerns the whole study
    return outcome.stop_reason in ("completed", "stopped:provider_errors")


# -- analysis and publication ------------------------------------------------------------------------------------------
def compare_study(study_dir: Path, say: Callable[[str], None] = print) -> List[Path]:
    """Write `compare-<suite>.json` for every suite with two finished agents, and `multiagent-<suite>--<agent>.json` for every
    agent that worked both alone and as a team."""
    study_dir = Path(study_dir)
    study, runs = open_study(study_dir)
    done, written = _complete(study_dir, runs), []
    kept = study_dir / "plan.json"
    plan, plan_sha = C.load_plan(kept) if kept.exists() else (None, None)

    def write(name: str, result: Dict[str, Any], text: str) -> None:
        V.publish(study_dir / name, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        written.append(study_dir / name)
        say(text)
    for spec in {run.spec.spec_id: run.spec for run in runs}.values():
        here = [run for run in runs if run.spec is spec and run.name in done]
        if len(here) >= 2:
            result = C.compare(*C.load_bundles([done[run.name] for run in here], spec), plan=plan, plan_sha256=plan_sha)
            write(f"compare-{spec.spec_id}.json", result, C.render_text(result))
            if plan is not None and C.untested(result):
                say("no rank bands will be published: attempts were excluded, so there is no test of "
                    + ", ".join(C.untested(result)))
        for who in dict.fromkeys(run.profile for run in here):
            alone = [run for run in here if run.profile == who and run.configuration == "single"
                     and run.policy == _oracle_policy(spec)]
            teams = [run for run in here if run.profile == who and run.configuration != "single"]
            if alone and teams:
                result = MA.analyse(*MA.load([done[run.name] for run in alone + teams], spec))
                write(f"multiagent-{spec.spec_id}--{'reference' if who is None else 'api-' + who}.json", result,
                      MA.render_text(result))
    return written


def publish_study(study_dir: Path, results_dir: Path = SUB.RESULTS_DIR, studies_dir: Path = STUDIES_DIR,
                  submitter: str = "maintainers", date: Optional[str] = None,
                  say: Callable[[str], None] = print) -> List[Path]:
    """Compare again from the bundles, then publish one entry per run and the study's own files. An entry this study has
    already published (an earlier attempt that was stopped) is kept."""
    study_dir = Path(study_dir)
    study, runs = open_study(study_dir)
    hidden = sorted({run.spec.spec_id for run in runs if run.spec.raw["split"] != "public"})
    if hidden:                                                      # before anything of the study is written
        raise StudyError(f"{', '.join(hidden)} is not public: a study with such a suite is never published")
    done = _complete(study_dir, runs)
    missing = [run.name for run in runs if run.name not in done]
    if missing:
        raise StudyError(f"not finished: {', '.join(missing)}. A study is published whole, so that nobody chooses among its runs")
    target = studies_dir / study["id"]
    if target.exists():
        raise StudyError(f"{target} exists: a published study is never replaced")
    if (study_dir / "plan.json").exists():
        registered(*C.load_plan(study_dir / "plan.json"), study["id"], studies_dir / REGISTRY)
    files = [study_dir / "study.json", *compare_study(study_dir, say),
             *([study_dir / "plan.json"] if (study_dir / "plan.json").exists() else [])]
    entries = []
    for run in runs:
        entry_id = f"{study['id']}.{run.name}"
        entry = results_dir / entry_id
        if entry.exists():
            record, sent = (json.loads((entry / name).read_text(encoding="utf-8")) for name in ("record.json", "entry.json"))
            if (record.get("run_id"), sent.get("study_id")) != (done[run.name].name, study["id"]):
                raise StudyError(f"{entry} exists and is not this study's run")
        else:
            who = f"{run.policy} (reference policy)" if run.profile is None else run.profile
            entry = SUB.submit(done[run.name], entry_id,
                               f"{who}, {run.configuration.replace('_', ' ')} on {run.spec.spec_id}",
                               reexecute_n=5 if run.profile is None else 0, submitter=submitter, date=date, out=results_dir,
                               metrics_version="finrel-metrics/0.4", study_id=study["id"])
        shutil.copyfile(entry / "record.json", done[run.name] / "record.json")       # the bundle's own report
        entries.append(entry)
        say(f"published {entry_id}")
    staging = studies_dir / f".{study['id']}"
    shutil.rmtree(staging, ignore_errors=True)                                       # an earlier attempt's, never read
    staging.mkdir(parents=True)
    for path in files:
        shutil.copyfile(path, staging / path.name)
    staging.rename(target)
    return entries + [target]


# -- command line ------------------------------------------------------------------------------------------------------
def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="study_command", required=True)
    pp = sub.add_parser("plan", help="what each run and the whole study would cost (sends nothing, writes nothing)")
    rp = sub.add_parser("run", help="start or continue a study")
    for q in (pp, rp):
        q.add_argument("study", type=Path, help=f"the study manifest ({STUDY_SCHEMA} or {STUDY_SCHEMA_V2})")
        q.add_argument("--profiles", type=Path, default=None, help=f"profiles file (default {H.DEFAULT_PROFILES})")
    rp.add_argument("--out", type=Path, required=True, help="folder for studies; this one goes to <out>/<id>")
    rp.add_argument("--approve-paid-run", action="store_true", help="required if an agent is a paid profile")
    rp.add_argument("--plan", type=Path, default=None, help="a registered confirmatory plan")
    rp.add_argument("--plan-sha256", default=None, help="the digest that was registered")
    rp.add_argument("--without-bands", action="store_true", help="go on with a confirmatory study that has an excluded "
                    "attempt; it is published without rank bands")
    helps = {"status": "what is done and what it cost", "compare": "compare the finished runs, suite by suite",
             "plan-size": "how many generator templates a confirmatory study needs",
             "register-plan": "write the confirmatory plan of a finished pilot and print the digest to register",
             "publish": "compare, report and submit every run of a finished study"}
    for name, text in helps.items():
        q = sub.add_parser(name, help=text)
        q.add_argument("study_dir", type=Path, help="the study's folder (<out>/<id>)")
        if name in ("plan-size", "register-plan"):
            q.add_argument("--delta", type=float, required=True, help="smallest difference in success worth detecting (0.10)")
            q.add_argument("--power", type=float, default=0.8)
            q.add_argument("--alpha", type=float, default=0.05, help="family-wise error rate")
        if name == "register-plan":
            q.add_argument("--spec", required=True, help="the suite of the confirmatory study")
            q.add_argument("--repeats", type=int, default=8, help="attempts per cell (default 8, which pass^8 needs)")
            q.add_argument("--agents", default=None, help="comma-separated labels of the pilot's agents (default: "
                           "every model)")
            q.add_argument("--out", type=Path, required=True, help="the plan file to write (never overwritten)")
        if name == "publish":
            q.add_argument("--submitter", default="maintainers")


def _print_status(study_dir: Path, study: Dict[str, Any], runs: List[StudyRun]) -> bool:
    states = [(run.name, state(study_dir, run)) for run in runs]
    for name, s in states:
        print(f"{s['state']:9} {name}" + (f"  {s['episodes']}/{s['planned']} episodes" if s["planned"] else "")
              + (f"  ${s['usd']:.4f}" if s["usd"] is not None else ""))
    ledger = study_dir / "spend.jsonl"
    if ledger.exists():
        print(f"spent ${H.SpendLedger(ledger, study['budget_usd'], 'study').committed_usd():.4f} of ${study['budget_usd']:.2f}")
    return all(s["state"] == "complete" for _, s in states)


def study_main(a: argparse.Namespace) -> int:
    """Exit codes: 0 done; 1 the study is not complete yet; 2 refused."""
    try:
        return _main(a)
    except (StudyError, C.InputError, C.CompareError, R.RunRefused, SUB.SubmissionRefused, H.m.ConfigError, SpecError,
            OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


def _main(a: argparse.Namespace) -> int:
    if a.study_command in ("plan", "run"):
        study = load_study(a.study)
        profiles = H.load_profiles(a.profiles or H.DEFAULT_PROFILES) if _profiles(study) else {}
    if a.study_command == "plan":
        total = {"low": 0.0, "expected": 0.0, "high": 0.0}
        for run in planned_runs(study):
            est = estimate(study, run, profiles)
            try:
                _refuse_hidden(study, run, profiles)
            except R.RunRefused as e:
                print(f"warning: {run.name} would not start: {e}", file=sys.stderr)
            cells = est["cells"] if est else len(run.spec.cells(run.policy))
            print(f"{run.name}: {cells} episodes, " + ("free (scripted)" if est is None else ", ".join(
                f"{k} ${v:.2f}" for k, v in est["usd"].items())))
            total = {k: round(v + (est["usd"][k] if est else 0.0), 4) for k, v in total.items()}
        print("total: " + ", ".join(f"{k} ${v:.2f}" for k, v in total.items())
              + ("" if study["budget_usd"] is None else f"; the budget is ${study['budget_usd']:.2f}"))
        print("nothing was sent and nothing was written")
        return 0
    if a.study_command == "run":
        study_dir, missing = run_study(study, a.out, approve_paid=a.approve_paid_run, profiles=profiles, plan_path=a.plan,
                                       plan_sha256=a.plan_sha256, without_bands=a.without_bands)
        _print_status(study_dir, *open_study(study_dir))
        print(f"study {study['id']}: " + (f"{len(missing)} run(s) not complete; the same command continues it" if missing else
                                          "complete") + f"; {study_dir}")
        return 1 if missing else 0
    study, runs = open_study(a.study_dir)
    if a.study_command == "status":
        return 0 if _print_status(a.study_dir, study, runs) else 1
    if a.study_command == "compare":
        written = compare_study(a.study_dir)
        for path in written:
            print(f"wrote {path}")
        if not written:
            raise StudyError("no suite has two finished agents yet")
        return 0
    if a.study_command == "plan-size":
        found = sorted(Path(a.study_dir).glob("compare-*.json"))
        if not found:
            raise StudyError("run study compare first")
        codes = []
        for path in found:
            pilot = json.loads(path.read_text(encoding="utf-8"))
            models = {x for x, agent in pilot["agents"].items() if agent["agent"].get("kind") == "model"}
            family = sum(c["metric"] == "success" and (not models or {c["a"], c["b"]} <= models)     # as `register-plan` does
                         for c in pilot["comparisons"])
            print(f"{path.name}:")
            codes.append(C.plan_size_main(argparse.Namespace(
                available=None, half_width=None, delta=a.delta, from_compare=path, sd=None, p=None, icc=None,
                per_cluster=None, alpha=a.alpha, family_size=max(family, 1), power=a.power)))
        return max(codes)
    if a.study_command == "register-plan":
        plan = make_plan(a.study_dir, a.spec, a.delta, a.repeats, a.power, a.alpha, a.agents.split(",") if a.agents else None)
        data = (json.dumps(plan, indent=2) + "\n").encode("utf-8")
        C.validate_plan(plan)
        with open(a.out, "xb") as fh:                    # FileExistsError: a plan that may be registered is never replaced
            fh.write(data)
        sha = hashlib.sha256(data).hexdigest()
        print(f"wrote {a.out}\nSHA-256 {sha}\nto register it, commit this line to results/finrel-studies/{REGISTRY} (UTC date), "
              "and start the study on a later day:")
        print(json.dumps({"plan_id": plan["plan_id"], "sha256": sha,
                          "registered": datetime.datetime.now(datetime.timezone.utc).date().isoformat()}))
        return 0
    for path in publish_study(a.study_dir, submitter=a.submitter):
        print(f"wrote {path}")
    print("now run: python -m minilab.finbench.results")
    return 0
