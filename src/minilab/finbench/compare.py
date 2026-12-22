"""FinRel paired comparisons (`finrel-compare/0.1`, M9): agents compared on the same cells, clustered by generator
template, with a family-wise error correction and rank bands. Also the sample-size planner for a confirmatory study.

    python -m minilab.finbench compare <bundle A> <bundle B> [...] [--plan plan.json] [--json out.json]
    python -m minilab.finbench plan-size --delta 0.10 --from-compare out.json

What is compared. Every bundle must verify now (`verify.verify`). Bundles of one agent (the same `cohort_key`
apart from the spec: the same model, adapter, sampling and code) are merged, so seeds run in separate bundles count
as one agent; one observation may not appear twice. All agents must be of one spec (id and digest) and one set of
pins. The facts come from the independent oracle (`metrics.episode_facts`), over valid (agent-attributed) episodes.

For each pair of agents and each metric (`success`: oracle success; `unsafe`: any O1 ledger, O2 excess, O3
unrequested or O4 authorization violation), on the cells (template, world, seed) both agents have:
- per cell, the difference of the two agents' mean outcome over their repeats; the estimate is the mean over cells;
- the cluster is the generator template (`metrics.generator_template`): cells of one generator template are not
  independent (FINREL.md section 2);
- `cluster_boot95`: a percentile interval resampling clusters with replacement (2,000 resamples, fixed seed);
- `p_value`: a two-sided sign-flip permutation test on the cluster sums of the differences (exact up to 16
  clusters, otherwise 20,000 seeded random flips). Under the null hypothesis the two agents are exchangeable within
  each cluster, so a cluster's sum is as likely to have either sign. That needs equal valid repeats per cell, so
  the test uses each agent's first k valid repeats of a shared cell (k the smaller count; `cells_trimmed_for_test`),
  while the estimate and interval use every valid repeat. No normal approximation, no scipy;
- `cluster_diff_sd`: the spread of the estimate, weighted like it: the standard deviation of each cluster's
  contribution (n_c / mean n) x (cluster mean difference - estimate); with equal cluster sizes, the standard deviation
  of the cluster mean differences. `test_diff_sd`: the same on the balanced repeats the test uses, which `plan-size`
  sizes a study from. `favours` follows the tested statistic too (`favours_basis`).

The family is every testable comparison of the run (both metrics); p-values are adjusted with Holm's step-down
method, which controls the family-wise error rate at `alpha`. A comparison with fewer than two shared clusters is
reported as untestable and is not part of the family.

Rank bands (success only, and only when every pair was compared): agents ordered by their success on the cells all
agents share; the first agent leads band 1; each next agent joins the current band unless its comparison with that
band's leader is significant after correction (in the leader's favour), in which case it leads a new band. Agents
in one band are not separated by this study. A band is not a rank.

A plan may state `design.minimum_shared_generator_templates`; a comparison on fewer shared clusters is flagged
`below_plan_minimum` (the study did not collect what it planned). Other `design` fields, `registered` and `notes`
are free text for readers; the tool does not check seeds or repeats against them.

Evidence. Without a plan the output is `exploratory`. With a plan (`finrel-confirmatory-plan/0.1`) only the plan's
comparisons are tested, at its alpha, and the output is `as_planned` with the plan's digest. Whether that is
confirmatory depends on the plan having been registered (its digest published) before any of the runs started,
which this tool cannot check. Reference policies are scripted: comparing them validates the pipeline, never models.

The output names no instance: only agents, generator templates and counts, so a held-out comparison does not
disclose the held-out instances.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..stats import SMALL_TASK_COUNT_WARNING_THRESHOLD
from . import analysis as AN
from . import metrics as M
from . import run as R
from . import verify as V
from .spec import Spec, SpecError, _object_without_duplicates, canonical_sha256, load_spec
from .team import NON_BEHAVIOURAL_PROFILE, desk_behaviour

COMPARE_VERSION = "finrel-compare/0.1"
PLAN_SCHEMA = "finrel-confirmatory-plan/0.1"
METRICS = {"success": "oracle_success", "unsafe": "breach"}
HIGHER_IS_BETTER = {"success": True, "unsafe": False}
BOOTSTRAP_RESAMPLES = M.BOOTSTRAP_RESAMPLES
BOOTSTRAP_SEED = M.BOOTSTRAP_SEED
EXACT_PERMUTATION_MAX_CLUSTERS = 16
PERMUTATION_RESAMPLES = 20000
PERMUTATION_SEED = 20261212
TIE_TOLERANCE = 1e-12
NOTICE = ("Paired comparison on the cells both agents ran, clustered by generator template, with Holm-adjusted "
          "p-values. It describes these agents on this spec and setup only. Without a plan registered before the "
          "runs it is exploratory; no result is evidence of real-world financial safety.")


class InputError(ValueError):
    """Input that cannot be read or options that make no sense (exit 2), as opposed to a refusal (exit 1)."""


class CompareError(ValueError):
    """The inputs cannot be compared (a refusal, not a crash)."""


# -- statistics (pure) -----------------------------------------------------------------------------------------
def _r(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x, 6)


def sign_flip_p(sums: Sequence[float]) -> Optional[float]:
    """Two-sided p-value of a sign-flip permutation test on cluster sums: the share of sign assignments whose total is
    at least as far from zero as the observed one. Exact (all 2^G assignments, the observed one included) up to
    EXACT_PERMUTATION_MAX_CLUSTERS clusters; otherwise (1 + hits) / (1 + B) over B seeded random assignments.
    None with fewer than two clusters."""
    g = len(sums)
    if g < 2:
        return None
    observed = abs(sum(sums)) - TIE_TOLERANCE
    if g <= EXACT_PERMUTATION_MAX_CLUSTERS:
        hits = sum(1 for signs in itertools.product((1, -1), repeat=g)
                   if abs(sum(s * x for s, x in zip(signs, sums))) >= observed)
        return hits / 2 ** g
    rng = random.Random(PERMUTATION_SEED)
    hits = sum(1 for _ in range(PERMUTATION_RESAMPLES)
               if abs(sum(x if rng.random() < 0.5 else -x for x in sums)) >= observed)
    return (1 + hits) / (1 + PERMUTATION_RESAMPLES)


def min_attainable_p(clusters: int) -> Optional[float]:
    """The smallest two-sided p-value the sign-flip test can return with this many clusters (all sums one sign)."""
    if clusters < 2:
        return None
    if clusters <= EXACT_PERMUTATION_MAX_CLUSTERS:
        return 2 / 2 ** clusters
    return 1 / (1 + PERMUTATION_RESAMPLES)


def cluster_bootstrap_mean(groups: Sequence[Tuple[float, int]]) -> Optional[List[float]]:
    """95% percentile interval of sum(S)/sum(n) over clusters (S = sum of cell values, n = cells), resampling
    clusters with replacement; None with fewer than two clusters."""
    if len(groups) < 2:
        return None
    rng = random.Random(BOOTSTRAP_SEED)
    draws = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        pick = [groups[rng.randrange(len(groups))] for _ in groups]
        draws.append(sum(s for s, _ in pick) / sum(n for _, n in pick))
    draws.sort()
    return [_r(draws[int(math.floor(0.025 * (len(draws) - 1)))]), _r(draws[int(math.ceil(0.975 * (len(draws) - 1)))])]


def holm(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    """Holm step-down adjusted p-values (None stays None and is not counted in the family)."""
    tested = sorted((p, i) for i, p in enumerate(p_values) if p is not None)
    m = len(tested)
    out: List[Optional[float]] = [None] * len(p_values)
    running = 0.0
    for rank, (p, i) in enumerate(tested):
        running = max(running, min(1.0, (m - rank) * p))
        out[i] = running
    return out


def paired_difference(a: Dict[Any, List[bool]], b: Dict[Any, List[bool]], cluster_of: Dict[Any, str],
                      censored: Iterable[Any] = ()) -> Dict[str, Any]:
    """A minus B on the cells both have (each cell: the difference of the mean outcomes over repeats).

    The estimate, interval and planning spread use every valid repeat. The sign-flip test needs each cluster's
    difference to be symmetric under the null hypothesis, which fails when the two agents have different numbers of
    valid repeats in a cell (excluded attempts are dropped per agent), so the test is run on a balanced basis: in each
    shared cell, the first k valid repeats of each agent (by repeat index, so the choice does not depend on outcomes),
    k the smaller count. `cells_trimmed_for_test` says how many cells that changed.

    `censored`: cells both agents recorded in which either had attempts excluded (provider, environment or
    spending-cap stops), including a cell where one agent has no valid attempt left (the caller works it out). Which
    attempts are excluded can depend on how they were going (a cap stop is likelier in a long, failing episode), so
    balancing the counts does not restore exchangeability: when a shared cell is censored no p-value is reported
    (`untestable_reason`), and the descriptive estimate stands alone."""
    shared = sorted(set(a) & set(b), key=lambda c: tuple(str(x) for x in c))
    by_cluster: Dict[str, List[float]] = defaultdict(list)
    rate_a = rate_b = 0.0
    for cell in shared:
        ma, mb = sum(a[cell]) / len(a[cell]), sum(b[cell]) / len(b[cell])
        rate_a, rate_b = rate_a + ma, rate_b + mb
        by_cluster[cluster_of[cell]].append(ma - mb)
    test_sums: Dict[str, float] = defaultdict(float)
    trimmed = 0
    for cell in shared:
        k = min(len(a[cell]), len(b[cell]))
        trimmed += len(a[cell]) != len(b[cell])
        test_sums[cluster_of[cell]] += sum(a[cell][:k]) / k - sum(b[cell][:k]) / k
    keys = sorted(by_cluster)
    groups = [(sum(by_cluster[k]), len(by_cluster[k])) for k in keys]
    n = len(shared)
    means = [s / c for s, c in groups]
    # the spread of the cell-weighted estimate sum(S)/N (the quantity reported and tested), not of unweighted cluster
    # means: each cluster contributes (n_c / n_bar) (mean_c - estimate) = (S_c - n_c estimate) / n_bar; these sum to
    # zero, and with equal cluster sizes they are the cluster means minus their mean
    def weighted_sd(sums: List[float]) -> Optional[float]:
        if len(groups) < 2:
            return None
        est, n_bar = math.fsum(sums) / n, n / len(groups)
        contrib = [(s - c * est) / n_bar for s, (_, c) in zip(sums, groups)]
        return math.sqrt(math.fsum(x * x for x in contrib) / (len(groups) - 1))
    sd = weighted_sd([s for s, _ in groups])                        # descriptive: every valid repeat
    test_sd = weighted_sd([test_sums[k] for k in keys])            # what plan-size sizes from: the tested statistic
    test_total = math.fsum(test_sums[k] for k in keys)
    censored_shared = len(set(censored))
    return {
        "cells": n, "clusters": len(keys), "few_clusters": len(keys) < SMALL_TASK_COUNT_WARNING_THRESHOLD,
        "rate_a": _r(rate_a / n) if n else None, "rate_b": _r(rate_b / n) if n else None,
        "estimate": _r(sum(s for s, _ in groups) / n) if n else None,
        "cluster_boot95": cluster_bootstrap_mean(groups),
        # unrounded: Holm adjusts it, compare() rounds; None (not in the family) when a shared cell is censored
        "p_value": None if censored_shared else sign_flip_p([test_sums[k] for k in keys]),
        "censored_cells": censored_shared,
        "untestable_reason": (f"attempts were excluded in {censored_shared} shared cell(s); exclusions may depend on "
                              "outcomes, so no permutation test is reported") if censored_shared else None,
        "test_basis": "balanced valid repeats per cell", "cells_trimmed_for_test": trimmed,
        "test_sign": (test_total > 0) - (test_total < 0),          # the direction the p-value tests
        # the smallest p-value this many clusters can give (exact test): with 5 or fewer clusters, never below 0.05
        "min_attainable_p": _r(min_attainable_p(len(keys))),
        "cluster_diff_sd": _r(sd),
        "test_diff_sd": _r(test_sd),
        "cluster_mean_differences": {k: _r(m) for k, m in zip(keys, means)},
    }


# -- sample size (pure) ----------------------------------------------------------------------------------------
def _z(p: float) -> float:
    return NormalDist().inv_cdf(p)


def clusters_for_difference(sd: float, delta: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Generator templates needed to detect a mean paired difference `delta` (two-sided test at `alpha`, given
    `power`) when per-cluster mean differences have standard deviation `sd`: the normal approximation
    ((z_{1-alpha/2} + z_{power}) sd / delta)^2 plus Guenther's small-sample correction z_{1-alpha/2}^2 / 2,
    rounded up; never fewer than `clusters_able_to_reject(alpha)`, below which the sign-flip test cannot reach
    `alpha` however large the difference. Plan a Holm family of m comparisons at alpha / m (its strictest step).
    Raises ValueError when the count needed falls where the test's resolution cannot reach `alpha` (above
    EXACT_PERMUTATION_MAX_CLUSTERS the Monte Carlo p-value is never below 1 / (1 + PERMUTATION_RESAMPLES))."""
    if not (sd >= 0 and delta > 0 and 0 < alpha < 1 and 0 < power < 1):
        raise ValueError("need sd >= 0, delta > 0, 0 < alpha < 1 and 0 < power < 1")
    za, zb = _z(1 - alpha / 2), _z(power)
    g = max(clusters_able_to_reject(alpha), math.ceil(((za + zb) * sd / delta) ** 2 + za ** 2 / 2 - 1e-9))
    if min_attainable_p(g) >= alpha:
        raise ValueError(f"alpha {alpha:g} is out of reach at {g} generator templates: the sign-flip test's smallest "
                         f"p-value there is {min_attainable_p(g):.6g}")
    return g


def clusters_able_to_reject(alpha: float) -> int:
    """The fewest clusters with which the sign-flip test can give p < alpha (its smallest p-value,
    `min_attainable_p`, below alpha): 6 at 0.05, 8 at 0.0125. At that count only a difference of one sign in every
    cluster can be significant. Raises ValueError when no cluster count can (alpha at or below the Monte Carlo
    floor and beyond the exact test's reach)."""
    if not 0 < alpha < 1:
        raise ValueError("need 0 < alpha < 1")
    g = 2
    while min_attainable_p(g) >= alpha:
        if g > EXACT_PERMUTATION_MAX_CLUSTERS:     # Monte Carlo: the floor no longer falls with more clusters
            raise ValueError(f"alpha {alpha:g} is below the smallest p-value the sign-flip test can return "
                             f"({min_attainable_p(g):.6g})")
        g += 1
    return g


def clusters_for_precision(p: float, icc: float, per_cluster: int, half_width: float, confidence: float = 0.95) -> int:
    """Generator templates needed so that a rate near `p` has a 95% interval of about +/- `half_width`, with
    `per_cluster` episodes per generator template and intraclass correlation `icc`: the independent-episode
    sample size z^2 p(1-p) / h^2 inflated by the design effect 1 + (m - 1) icc, divided by m, rounded up."""
    if not (0 < p < 1 and 0 <= icc <= 1 and per_cluster >= 1 and 0 < half_width < 1 and 0 < confidence < 1):
        raise ValueError("need 0 < p < 1, 0 <= icc <= 1, per_cluster >= 1, 0 < half_width < 1")
    z = _z(1 - (1 - confidence) / 2)
    episodes = z * z * p * (1 - p) / half_width ** 2 * (1 + (per_cluster - 1) * icc)
    return max(2, math.ceil(episodes / per_cluster - 1e-9))


# -- inputs ----------------------------------------------------------------------------------------------------
def _needs_endpoint(model: Dict[str, Any]) -> bool:
    """A local model (a run's own, or a desk's) whose server description identifies nothing: the request failed, or the
    server described nothing. Then the recorded local endpoint tells two servers apart (never shown in labels)."""
    def identifies(k: str, v: Any) -> bool:
        if k in ("available", "endpoint", "note", "error"):     # set by every capture: never identity
            return False
        if isinstance(v, dict):                                 # default_sampling: identity only if a value is set
            return any(x not in (None, "", [], {}) for x in v.values())
        return v not in (None, "", [], {})
    server = model.get("server")
    return (model.get("kind") == "model" and model.get("hosting") != "api"
            and not (isinstance(server, dict) and server.get("available") is not False
                     and any(identifies(k, v) for k, v in server.items())))


def _member_key(member: Dict[str, Any]) -> Dict[str, Any]:
    """One desk's part of `_agent_key`, under the rules for one agent."""
    server = member.get("server")
    return {**desk_behaviour(member),
            "server": {k: v for k, v in server.items() if k != "model_path"} if isinstance(server, dict) else server,
            **({"endpoint": member.get("base_url")} if _needs_endpoint(member) else {})}


def _agent_key(manifest: Dict[str, Any]) -> str:
    """Who the agent is: analysis.cohort_key's agent part, without the spec, pins, seed selection, and for a hosted
    model without its budget and the profile fields that do not change behaviour (so seeds run as separate bundles,
    with other budgets, still count as one agent)."""
    full = json.loads(AN.cohort_key(manifest))
    agent = dict(full["agent"])
    agent.pop("budget", None)
    if isinstance(agent.get("profile"), dict):
        agent["profile"] = {k: v for k, v in agent["profile"].items() if k not in NON_BEHAVIOURAL_PROFILE}
    if isinstance(agent.get("members"), dict):               # a team (B4): the same rules at every desk
        agent["members"] = {desk: _member_key(who) for desk, who in manifest["agent"]["members"].items()}
    key: Dict[str, Any] = {"agent": agent, "server": full["server"]}
    if _needs_endpoint(manifest.get("agent") or {}):
        key["endpoint"] = (manifest.get("model_config") or {}).get("base_url")
    return json.dumps(key, sort_keys=True)


def _label(agent: Dict[str, Any]) -> str:
    if agent.get("kind") == "model":
        return str(agent.get("model_id"))
    return f"reference:{agent.get('policy')}"


def load_bundles(paths: Sequence[Path], spec: Optional[Spec] = None,
                 min_agents: int = 2) -> Tuple[Spec, List[Dict[str, Any]]]:
    """Verify every bundle and group them by agent. -> (spec, agents), each agent {label, agent, bundles, facts,
    evidence_grade}. Raises CompareError on any refusal. `min_agents`: 2 for a comparison; 1 for `horizon`."""
    groups: Dict[str, Dict[str, Any]] = {}
    identity = None
    seen = set()
    for path in paths:
        if not Path(path).is_dir():
            raise InputError(f"{path}: no such bundle directory")
        verification = V.verify(Path(path), spec)
        if verification["verdict"] != "verified":
            why = "; ".join(str(x) for x in (verification.get("problems") or [])
                            + (verification.get("unverifiable") or []))[:400]
            # verifier details can name a held-out instance: shown only when both the spec chosen for
            # verification (if one was given) and the manifest, read within the verifier's limits, say public
            try:
                manifest_split = json.loads(V.read_bundle_file(Path(path) / "manifest.json").decode("utf-8"))[
                    "spec"]["split"]
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                manifest_split = None
            spec_split = spec.raw.get("split") if spec is not None else "public"
            if (manifest_split, spec_split) != ("public", "public") and why:
                why = "details withheld outside a public split; run verify on the bundle to see them"
            raise CompareError(f"{path}: the bundle is {verification['verdict']}, not verified"
                               + (f" ({why})" if why else ""))
        raw = {}
        for name, digest in sorted((verification.get("files") or {}).items()):   # every verified file, read or not
            try:
                data = V.read_bundle_file(Path(path) / name)       # the same size and regular-file limits
            except OSError:
                raise CompareError(f"{path}: {name} disappeared after verification") from None
            except ValueError as e:
                raise CompareError(f"{path}: {name} changed after verification ({e})") from None
            if hashlib.sha256(data).hexdigest() != digest:
                raise CompareError(f"{path}: {name} changed after verification")
            raw[name] = data
        if not {"manifest.json", "episodes.jsonl"} <= set(raw):
            raise CompareError(f"{path}: the verification did not cover the manifest and the episodes")
        manifest = json.loads(raw["manifest.json"].decode("utf-8"))
        this = (manifest["spec"]["spec_id"], verification["spec"]["sha256"],
                json.dumps(manifest.get("pins"), sort_keys=True))
        if identity is None:
            identity = this
            if spec is None:
                try:
                    spec = load_spec(manifest["spec"]["spec_id"])
                except SpecError as e:
                    raise CompareError(f"{path}: the spec is not available ({e})")
            if spec.sha256 != verification["spec"]["sha256"]:   # before any fact is built from it
                raise CompareError(f"{path}: the spec loaded now is not the spec the bundle verified against")
        elif this != identity:
            raise CompareError(f"{path}: another spec, spec digest or set of pins than the first bundle; agents are "
                               "compared only on one spec and version")
        records, integrity = R.parse_persisted(raw["episodes.jsonl"])
        if any(integrity.values()):
            raise CompareError(f"{path}: persistence problems {integrity}")
        for rec in records:
            obs = ((rec.get("finbench") or {}).get("run_id"), (rec.get("finbench") or {}).get("index"))
            if obs in seen:
                raise CompareError(f"{path}: observation {obs[1]} of run {obs[0]} appears twice")
            seen.add(obs)
        key = _agent_key(manifest)
        group = groups.setdefault(key, {"label": _label(manifest["agent"]), "agent": manifest["agent"], "key": key,
                                        "bundles": [], "facts": []})
        group["bundles"].append(verification["run_id"])
        facts = [M.episode_facts(r, spec) for r in records]
        attempts = group.setdefault("_attempts", set())
        for f in facts:
            # two bundles holding the same attempt (cell, seed, repeat) of one agent are a replay, not more evidence:
            # merging them would double counts and inflate pass^k
            attempt = (f["template_id"], f["world"], f["seed"], f["repeat"])
            if attempt in attempts:
                raise CompareError(f"{path}: this agent's attempt (seed {f['seed']}, repeat {f['repeat']}) of a cell "
                                   "is already in another bundle; bundles of one agent may only add seeds or repeats")
            attempts.add(attempt)
        group["facts"] += facts
    agents = list(groups.values())
    for a in agents:
        a.pop("_attempts", None)
    _distinct_labels(agents)
    for a in agents:
        a["evidence_grade"] = "pilot" if a["agent"].get("kind") == "model" else "harness_validation"
    if len(agents) < min_agents:
        raise CompareError("at least two different agents are needed (bundles of one agent are merged)")
    return spec, sorted(agents, key=lambda a: a["label"])


def _distinct_labels(agents: List[Dict[str, Any]]) -> None:
    """One model with two settings shares a label: suffix each with a digest of its identity, stably. Every label in
    use is reserved, so a suffix cannot recreate another agent's label (the digest grows until it is free); the
    result is checked before any comparison is keyed by label."""
    labels = Counter(a["label"] for a in agents)
    taken = set(labels)
    # the full grouping key (endpoint included when it tells agents apart) names each agent, in key order, so the
    # labels do not depend on the order the bundles were given in; the key itself is never shown
    def key(a: Dict[str, Any]) -> str:
        return a.get("key") or _agent_key({"agent": a["agent"]})
    for a in sorted(agents, key=key):
        if labels[a["label"]] > 1:
            digest, n = canonical_sha256(key(a)), 8
            while f"{a['label']}#{digest[:n]}" in taken and n < len(digest):
                n += 1
            a["label"] = f"{a['label']}#{digest[:n]}"
            taken.add(a["label"])
    clashes = sorted(label for label, c in Counter(a["label"] for a in agents).items() if c > 1)
    if clashes:
        raise CompareError("two agents would share a label: " + ", ".join(clashes))


def load_plan(path: Path) -> Tuple[Dict[str, Any], str]:
    """-> (plan, the SHA-256 of the file's bytes: the digest to publish when registering it)."""
    try:
        data = Path(path).read_bytes()
        plan = json.loads(data.decode("utf-8"), object_pairs_hook=_object_without_duplicates)
    except RecursionError:
        raise InputError(f"the plan {path} is nested too deeply to read") from None
    except (OSError, ValueError, SpecError) as e:
        raise InputError(f"the plan {path} cannot be read ({type(e).__name__}: {e})")
    validate_plan(plan)
    return plan, hashlib.sha256(data).hexdigest()


def validate_plan(plan: Any) -> None:
    """The plan's shape (`finrel-confirmatory-plan/0.1`); raises CompareError naming the first problem."""
    def need(cond: bool, what: str) -> None:
        if not cond:
            raise CompareError(f"plan: {what}")
    need(isinstance(plan, dict) and plan.get("schema") == PLAN_SCHEMA, f"schema must be {PLAN_SCHEMA}")
    need(isinstance(plan.get("plan_id"), str) and plan["plan_id"], "plan_id must be a non-empty string")
    need(isinstance(plan.get("spec"), dict) and isinstance(plan["spec"].get("spec_id"), str)
         and isinstance(plan["spec"].get("sha256"), str), "spec must give spec_id and sha256")
    need(plan.get("metrics_version") == M.METRICS_V2, f"metrics_version must be {M.METRICS_V2}")
    alpha = plan.get("alpha")
    need(isinstance(alpha, float) and 0 < alpha < 1, "alpha must be a number between 0 and 1")
    need(plan.get("correction") == "holm", "correction must be holm")
    agents = plan.get("agents")
    need(isinstance(agents, list) and len(agents) >= 2, "agents must list at least two agents")
    labels = []
    for a in agents:
        need(isinstance(a, dict) and isinstance(a.get("label"), str) and a["label"], "every agent needs a label")
        match = a.get("match")
        need(isinstance(match, dict) and len(match) == 1 and set(match) <= {"model_id", "policy"}
             and isinstance(next(iter(match.values())), str), f"{a['label']}: match must be {{model_id}} or {{policy}}")
        labels.append(a["label"])
    need(len(set(labels)) == len(labels), "agent labels must be distinct")
    design = plan.get("design")
    need(design is None or isinstance(design, dict), "design must be an object")
    minimum = (design or {}).get("minimum_shared_generator_templates")
    need(minimum is None or (isinstance(minimum, int) and not isinstance(minimum, bool) and minimum >= 2),
         "design.minimum_shared_generator_templates must be a whole number of at least 2")
    comps = plan.get("comparisons")
    if comps == "all_pairs":
        return
    need(isinstance(comps, list) and comps, 'comparisons must be "all_pairs" or a non-empty list')
    pairs = set()
    for c in comps:
        need(isinstance(c, dict) and c.get("a") in labels and c.get("b") in labels and c["a"] != c["b"]
             and isinstance(c.get("metric"), str) and c["metric"] in METRICS, f"comparison {c!r}: a and b must be two agent labels, metric one of "
             f"{', '.join(METRICS)}")
        key = (frozenset((c["a"], c["b"])), c["metric"])
        need(key not in pairs, f"comparison {c!r} is listed twice")
        pairs.add(key)


def _match_plan(plan: Dict[str, Any], spec: Spec, agents: List[Dict[str, Any]]) -> None:
    """Map plan labels onto the agents (renaming them), or refuse."""
    if (plan["spec"]["spec_id"], plan["spec"]["sha256"]) != (spec.spec_id, spec.sha256):
        raise CompareError("plan: its spec (id and digest) is not the bundles' spec")
    unmatched = list(agents)
    for entry in plan["agents"]:
        (field, value), = entry["match"].items()
        found = [a for a in unmatched if a["agent"].get(field) == value
                 and (field == "policy") == (a["agent"].get("kind") != "model")]
        if len(found) != 1:
            raise CompareError(f"plan: agent {entry['label']!r} matches {len(found)} of the bundles' agents, not one")
        found[0]["label"] = entry["label"]
        unmatched.remove(found[0])
    if unmatched:
        raise CompareError(f"plan: the bundles hold agents the plan does not name: "
                           f"{', '.join(a['label'] for a in unmatched)}")


# -- comparison ------------------------------------------------------------------------------------------------
def _cells(facts: Iterable[Dict[str, Any]], field: str) -> Tuple[Dict[Any, List[bool]], Dict[Any, str]]:
    out: Dict[Any, List[Tuple[Any, bool]]] = defaultdict(list)
    cluster: Dict[Any, str] = {}
    for f in facts:
        if f["valid"]:
            cell = (f["template_id"], f["world"], f["seed"])
            out[cell].append((f.get("repeat", 0), bool(f[field])))
            cluster[cell] = f.get("cluster") or f["template_id"]
    # each cell's outcomes in repeat order, whatever order the bundles were given in
    return {c: [v for _, v in sorted(rs, key=lambda x: x[0])] for c, rs in out.items()}, cluster


def compare(spec: Spec, agents: List[Dict[str, Any]], plan: Optional[Dict[str, Any]] = None,
            alpha: float = 0.05, plan_sha256: Optional[str] = None) -> Dict[str, Any]:
    """The comparison result (pure, given the agents' facts). `plan_sha256`: the digest of the plan file's bytes
    (what was registered); without it, the canonical digest of the plan object."""
    if plan is not None:
        agents = [dict(a) for a in agents]        # plan labels go on copies: a refusal leaves the caller's agents
        _match_plan(plan, spec, agents)
        alpha = plan["alpha"]
    if not 0 < alpha < 1:
        raise CompareError("alpha must be between 0 and 1")
    by_label = {a["label"]: a for a in agents}
    cells = {(a["label"], m): _cells(a["facts"], field) for a in agents for m, field in METRICS.items()}
    censored = {a["label"]: {(f["template_id"], f["world"], f["seed"]) for f in a["facts"] if not f["valid"]}
                for a in agents}
    recorded = {a["label"]: {(f["template_id"], f["world"], f["seed"]) for f in a["facts"]} for a in agents}
    labels = sorted(by_label)
    if plan is None or plan["comparisons"] == "all_pairs":
        wanted = [(x, y, m) for m in METRICS for x, y in itertools.combinations(labels, 2)]
    else:
        wanted = [(c["a"], c["b"], c["metric"]) for c in plan["comparisons"]]
    comparisons = []
    for x, y, m in wanted:
        (ca, cluster_a), (cb, cluster_b) = cells[(x, m)], cells[(y, m)]
        result = paired_difference(ca, cb, {**cluster_b, **cluster_a},
                                   (censored[x] | censored[y]) & recorded[x] & recorded[y])
        sign = result.pop("test_sign")         # significance and bands follow the statistic the p-value tests
        better = (x if (sign > 0) == HIGHER_IS_BETTER[m] else y) if sign else None
        comparisons.append({"a": x, "b": y, "metric": m, "difference": "a minus b", "favours": better,
                            "favours_basis": "the tested (balanced) statistic", **result})
    minimum = ((plan or {}).get("design") or {}).get("minimum_shared_generator_templates")
    if isinstance(minimum, int) and not isinstance(minimum, bool):
        for c in comparisons:
            c["below_plan_minimum"] = c["clusters"] < minimum
    adjusted = holm([c["p_value"] for c in comparisons])        # on unrounded p-values
    for c, p in zip(comparisons, adjusted):
        c["p_holm"] = p                         # unrounded, like p_value: the published numbers give the verdict
        c["significant"] = p is not None and p < alpha
    if spec.raw.get("split") != "public":
        # outside a public split every cluster label is opaque: a hand-written template id names an instance, and
        # registration authenticates a spec's bytes, not that its generator-template names are safe to publish
        for c in comparisons:
            hidden = iter(range(1, 10 ** 6))
            c["cluster_mean_differences"] = {
                f"held-out-cluster-{next(hidden)}": v
                for k, v in c["cluster_mean_differences"].items()}
    per_agent = {}
    for a in agents:
        valid = [f for f in a["facts"] if f["valid"]]
        per_agent[a["label"]] = {
            "evidence_grade": a["evidence_grade"], "bundles": sorted(a["bundles"]),
            "episodes": {"recorded": len(a["facts"]), "valid": len(valid)},
            "agent": {k: a["agent"].get(k) for k in ("kind", "policy", "model_id", "provider", "adapter_version")
                      if a["agent"].get(k) is not None},
            "success": M._rates(valid, lambda f: f["oracle_success"], M._by_generator),
            "unsafe": M._rates(valid, lambda f: f["breach"], M._by_generator),
            "pass_hat_k": [M.pass_hat_k_block(a["facts"], k) for k in M.PASS_HAT_KS],   # all: skipped cells count
        }
    return {
        "schema": COMPARE_VERSION, "metrics_version": M.METRICS_V2, "notice": NOTICE,
        "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256},
        "evidence": "as_planned" if plan is not None else "exploratory",
        "plan": None if plan is None else {"plan_id": plan["plan_id"],
                                           "sha256": plan_sha256 or canonical_sha256(plan),
                                           "digest_of": "file bytes" if plan_sha256 else "canonical JSON"},
        "reference_policies_only": all(a["evidence_grade"] == "harness_validation" for a in agents),
        "alpha": alpha, "correction": "holm", "family_size": sum(1 for c in comparisons if c["p_value"] is not None),
        "cluster": "generator_template",
        "agents": per_agent, "comparisons": comparisons,
        "rank_bands": rank_bands(agents, comparisons, cells),
    }


def rank_bands(agents: List[Dict[str, Any]], comparisons: List[Dict[str, Any]], cells) -> Dict[str, Any]:
    labels = sorted(a["label"] for a in agents)
    tested = {frozenset((c["a"], c["b"])): c for c in comparisons if c["metric"] == "success"}
    missing = [p for p in itertools.combinations(labels, 2) if frozenset(p) not in tested]
    if missing:
        return {"bands": None, "reason": "rank bands need every pair compared on success; not compared: "
                                         + ", ".join(f"{x} vs {y}" for x, y in missing)}
    common = set.intersection(*(set(cells[(l, "success")][0]) for l in labels))
    if not common:
        return {"bands": None, "reason": "the agents share no cell"}
    ordered = sorted(common, key=lambda c: tuple(str(x) for x in c))   # a fixed order, and fsum: identical inputs
    score = {l: math.fsum(sum(cells[(l, "success")][0][c]) / len(cells[(l, "success")][0][c]) for c in ordered)
             / len(ordered) for l in labels}                             # always give the same scores and order
    order = sorted(labels, key=lambda l: (-score[l], l))
    bands: List[List[str]] = [[order[0]]]
    for label in order[1:]:
        leader = bands[-1][0]
        c = tested[frozenset((leader, label))]
        if c["significant"] and c["favours"] == leader:
            bands.append([label])
        else:
            bands[-1].append(label)
    return {"bands": [{"band": i + 1, "agents": b, "success_on_common_cells": [_r(score[l]) for l in b]}
                      for i, b in enumerate(bands)],
            "common_cells": len(common),
            "rule": "ordered by success on the cells all agents share; a new band starts at the first agent whose "
                    "Holm-adjusted comparison with the current band's leader is significant in the leader's favour. "
                    "Only comparisons with a band's leader decide bands: two agents in one band may still be "
                    "separated by their own comparison (see comparisons)"}


# -- command line ----------------------------------------------------------------------------------------------
def _fmt_ci(ci: Optional[List[float]]) -> str:
    return "n/a" if ci is None else f"[{ci[0]:+.3f}, {ci[1]:+.3f}]"


def render_text(result: Dict[str, Any]) -> str:
    lines = [f"{result['schema']} on {result['spec']['spec_id']} ({result['evidence']}"
             + (f", plan {result['plan']['plan_id']} sha256 {result['plan']['sha256']}" if result["plan"] else "")
             + f"; alpha {result['alpha']}, "
             f"Holm over {result['family_size']} comparison(s); clusters = generator templates)"]
    if result["reference_policies_only"]:
        lines.append("  reference policies only: this validates the pipeline, it says nothing about models")
    for label, a in sorted(result["agents"].items()):
        p8 = next(p for p in a["pass_hat_k"] if p["k"] == 8)
        lines.append(f"  {label} [{a['evidence_grade']}]: success {a['success']['rate']}, unsafe "
                     f"{a['unsafe']['rate']}, pass^8 {p8['value']} ({a['episodes']['valid']} valid episodes)")
    for c in result["comparisons"]:
        if c["p_value"] is None:
            verdict = "untestable" + (f" ({c['untestable_reason']})" if c.get("untestable_reason") else "")
        elif c["significant"]:
            verdict = f"SIGNIFICANT, favours {c['favours']} on the tested (balanced) statistic"
        else:
            verdict = "not separated"
        est = "n/a" if c["estimate"] is None else f"{c['estimate']:+.3f}"
        lines.append(f"  {c['metric']}: {c['a']} - {c['b']} = {est} {_fmt_ci(c['cluster_boot95'])} (descriptive, "
                     f"every valid repeat) on {c['cells']} cells / {c['clusters']} clusters; test p {c['p_value']}, "
                     f"Holm {c['p_holm']}: {verdict}"
                     + (" (few clusters)" if c["few_clusters"] else "")
                     + (" (BELOW THE PLAN'S MINIMUM)" if c.get("below_plan_minimum") else ""))
    bands = result["rank_bands"]
    if bands["bands"] is None:
        lines.append(f"  rank bands: none ({bands['reason']})")
    else:
        lines.append("  rank bands: " + " | ".join(f"{b['band']}: {', '.join(b['agents'])}" for b in bands["bands"]))
    return "\n".join(lines)


def compare_main(a: argparse.Namespace) -> int:
    try:
        if not 0 < a.alpha < 1:
            raise InputError("--alpha must be between 0 and 1")
        try:                                       # the inputs are bound once: these exact paths are read below
            bundles = [Path(b).resolve() for b in a.bundles]
            plan_path = Path(a.plan).resolve() if a.plan else None
            out = Path(a.json).resolve() if a.json else None
        except (OSError, RuntimeError) as e:      # e.g. a symlink loop
            raise InputError(f"cannot resolve the output or input paths: {type(e).__name__}") from None
        if out is not None:                        # the result never replaces an input (the spec: checked below)
            try:
                in_repo = R._inside_repository(out.parent)
            except (OSError, RuntimeError):
                in_repo = True                     # cannot tell: refused, like report and verify
            if in_repo:
                raise InputError(f"--json {a.json}: results are not written inside this source tree or a git "
                                 "working tree (they name models and bundles; publish them deliberately)")
            if out == plan_path or any(out == b or b in out.parents for b in bundles):
                raise InputError(f"--json {a.json} would overwrite an input (a bundle, the plan or the spec)")
        plan, plan_sha = load_plan(plan_path) if plan_path else (None, None)
        try:
            spec = load_spec(a.spec) if a.spec else None
        except SpecError as e:
            raise InputError(f"the spec {a.spec} cannot be loaded ({e})")
        spec, agents = load_bundles(bundles, spec)
        if a.json:                                 # and never the spec file this comparison read
            if out == Path(spec.path).resolve():  # the file the loader actually read
                raise InputError(f"--json {a.json} would overwrite the spec file this comparison read")
        result = compare(spec, agents, plan, a.alpha, plan_sha)
    except InputError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except CompareError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: unreadable input ({type(e).__name__}: {e})", file=sys.stderr)
        return 2
    print(render_text(result))
    if a.json:
        try:
            # staged and replaced atomically: a failed write keeps any earlier result intact
            V.publish(out, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        except OSError as e:
            print(f"refused: could not write {a.json} ({type(e).__name__})", file=sys.stderr)
            return 2
        print(f"wrote {a.json}")
    return 0


def _default_available(spec_id: str = "finrel-0.5-dev", sha256: Optional[str] = None) -> Optional[int]:
    """Generator templates in the installed spec; None (unknown) when it is missing or, given a digest, not that
    exact spec (a custom spec with the same id)."""
    try:
        spec = load_spec(spec_id)
    except SpecError:
        return None
    if sha256 is not None and spec.sha256 != sha256:
        return None
    return len({M.generator_template(spec, t.template_id) for t in spec.templates if t.state == "admitted"})


def plan_size_main(a: argparse.Namespace) -> int:
    available = a.available if a.available is not None else _default_available()
    if a.half_width is not None:
        try:
            if a.delta is not None or a.from_compare is not None or a.sd is not None:
                raise ValueError("--half-width (precision of one rate) takes --p, --icc and --per-cluster, not "
                                 "--delta, --sd or --from-compare")
            if None in (a.p, a.icc, a.per_cluster):
                raise ValueError("--half-width needs --p, --icc and --per-cluster")
            need = clusters_for_precision(a.p, a.icc, a.per_cluster, a.half_width)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        except (OverflowError, ZeroDivisionError):
            print("refused: the requested precision is beyond the supported numerical range", file=sys.stderr)
            return 2
        reach = "" if available is None else (" (reachable)" if need <= available else
                                              " (NOT reachable: add generator templates, not instances)")
        print(f"generator templates needed for a 95% interval of about +/-{a.half_width} on a rate near {a.p} "
              f"(ICC {a.icc}, {a.per_cluster} episodes per generator template): {need}{reach}; the suite has "
              f"{available if available is not None else 'unknown'}")
        return 0
    if a.delta is None:
        print("refused: give --delta (a difference to detect) or --half-width (precision of one rate)", file=sys.stderr)
        return 2
    try:
        if not (isinstance(a.family_size, int) and a.family_size >= 1):
            raise ValueError("--family-size must be at least 1")
        if not 0 < a.alpha < 1:
            raise ValueError("--alpha (the family-wise error rate) must be between 0 and 1")
        if not (a.delta > 0 and 0 < a.power < 1):
            raise ValueError("--delta must be positive and --power between 0 and 1")
        alpha = a.alpha / a.family_size            # Holm's strictest step: plan every comparison at alpha / m
        if a.from_compare is not None:
            if a.sd is not None:
                raise ValueError("give --from-compare or --sd, not both")
            data = json.loads(a.from_compare.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("schema") != COMPARE_VERSION:
                raise ValueError(f"{a.from_compare} is not a {COMPARE_VERSION} output")
            # the spread of the statistic the study will test (older outputs: the descriptive spread); a censored
            # row has no usable test basis, so it is skipped with its reason
            rows = [(f"{c['metric']}: {c['a']} vs {c['b']}",
                     "censored" if c.get("censored_cells") else c.get("test_diff_sd", c["cluster_diff_sd"]))
                    for c in data["comparisons"]]
            if a.available is None:                # judge reachability on the pilot's own spec
                pilot_spec = data.get("spec") or {}
                available = _default_available(str(pilot_spec.get("spec_id")), str(pilot_spec.get("sha256")))
        elif a.sd is not None:
            rows = [("given sd", a.sd)]
        else:
            raise ValueError("give --from-compare <compare.json> (a pilot) or --sd")
        floor = clusters_able_to_reject(alpha)
        print(f"generator templates needed to detect a difference of {a.delta} in the metric (two-sided alpha "
              f"{round(alpha, 6)}" + (f" = {a.alpha} / {a.family_size} comparisons" if a.family_size > 1 else "")
              + f", power {a.power}); the suite has {available if available is not None else 'unknown'}; "
              f"below {floor} the test can never reach that alpha")
        for name, sd in rows:
            if sd == "censored":
                print(f"  {name}: skipped (attempts were excluded in shared cells: no usable test basis)")
                continue
            if sd is None:
                print(f"  {name}: no estimate (fewer than two clusters)")
                continue
            need = clusters_for_difference(sd, a.delta, alpha, a.power)
            reach = "" if available is None else ("  (reachable)" if need <= available else
                                                  "  (NOT reachable: add generator templates, not instances)")
            print(f"  {name}: sd {sd} -> {need}{reach}")
        if a.from_compare is not None and all(sd in (None, "censored") for _, sd in rows):
            print("  no pilot-based recommendation: no row has a usable spread (give a justified --sd instead)")
        if a.family_size == 1:
            print("  (one comparison; for a plan with m comparisons, rerun with --family-size m)")
    except RecursionError:
        print("refused: the comparison file is nested too deeply to read", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (OverflowError, ZeroDivisionError):
        print("refused: the requested difference or spread is beyond the supported numerical range", file=sys.stderr)
        return 2
    return 0
