"""FinRel time horizon (`finrel-horizon/0.1`, B3): the human task length at which an agent succeeds 50% (and 80%) of
the time, in the manner of METR's time-horizon analysis. Method, formulas and limits:
`docs/methodology/FINREL_TIME_HORIZON.md`.

    python -m minilab.finbench horizon <bundle> [...] (--baselines ratings.json | --synthetic-baselines)
                                       [--spec X] [--json out.json] [--svg DIR]

Inputs: per-episode facts from the independent oracle (`metrics.episode_facts`, valid episodes only; success is
oracle success) and a baseline rating per template, `{template_id: minutes}` (the geometric mean of the successful
attempts' minutes, `finbench.baseline.store.ratings`), with its source: `human`, `synthetic` or `none`.

- **Logistic fit.** P(success) = sigmoid(a + b log2 minutes) by weighted maximum likelihood (Newton's method with
  step halving), with a small ridge penalty on the slope only (`RIDGE`), so separable data give a finite fit.
  h_p = 2^((logit p - a) / b): h50 = 2^(-a/b), h80 = 2^((ln 4 - a)/b). Each family's generator templates weigh
  1/sqrt(their number), shared equally by the template's runs (METR's diversity weighting, generator templates as
  tasks), scaled to a mean run weight of 1.
- **Degenerate data** give a null horizon and the reason: no rated runs; every run succeeded (the horizon is above
  the longest rated task) or failed (below the shortest); one task length (no slope); a slope >= 0 (success does not
  fall with length).
- **Bootstrap.** 95% percentile intervals from a three-level resample: families, then generator templates within
  each family drawn, then runs within each template drawn, with replacement, seeded (`BOOTSTRAP_SEED`). A resample
  where every run succeeded counts as an infinite horizon (an unbounded upper end is null); one with no horizon at
  all is counted in `undefined` and left out. No interval without a point estimate.
- **Half-life model** (Toby Ord): a constant hazard, P(success) = 2^(-minutes / T), by weighted maximum likelihood;
  a one-parameter comparison, with each model's weighted log loss.
- **Diagnostics** (after Nguyen and Fithian): observed success by doubling bin of task length beside both fitted
  curves, the residual and a Pearson residual (Kish effective size) per bin.
- **Synthetic timings** (`synthetic_ratings`): 3 + 4 x depth minutes per template, so the pipeline runs without
  humans. Everything made from them says `"baseline_source": "synthetic"`, and `results` refuses to publish it.

No output names an instance: only bins of task length, counts and agents.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import metrics as M

HORIZON_VERSION = "finrel-horizon/0.1"
SOURCES = ("human", "synthetic", "none")
BOOTSTRAP_RESAMPLES = M.BOOTSTRAP_RESAMPLES
BOOTSTRAP_SEED = M.BOOTSTRAP_SEED
LEVELS = ["family", "generator_template", "run"]
RIDGE = 0.01                    # on the slope only, against a run weight of mean 1: negligible unless data separate
SYNTHETIC_BASE_MINUTES = 3.0    # reading the instruction and the balances
SYNTHETIC_MINUTES_PER_DEPTH = 4.0
SYNTHETIC_FORMULA = "minutes = 3 + 4 x depth"
MAX_LOG2_MINUTES = 1000         # beyond this 2^x overflows a float: such a horizon is null
LN4 = math.log(4.0)             # logit(0.8)

_round = M._round


def null_block() -> Dict[str, Any]:
    """The horizon block of a record without baselines (the B3 contract)."""
    return {"baseline_source": "none", "n_baselines": 0, "h50_minutes": None, "h80_minutes": None, "ci95": None,
            "half_life_minutes": None,
            "diagnostics": "no baselines: a horizon needs a baseline time per template; nothing is estimated"}


def synthetic_ratings(spec: Any) -> Dict[str, float]:
    """Synthetic minutes per template from its depth (`SYNTHETIC_FORMULA`): a pipeline check, never published."""
    return {t.template_id: SYNTHETIC_BASE_MINUTES + SYNTHETIC_MINUTES_PER_DEPTH * t.depth for t in spec.templates}


# -- fits ---------------------------------------------------------------------------------------------------------
def _softplus(u: float) -> float:
    return max(u, 0.0) + math.log1p(math.exp(-abs(u)))


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def fit_logistic(points: List[Tuple], ridge: float = RIDGE) -> Tuple[float, float]:
    """(a, b) of P(success) = sigmoid(a + b x) maximising the weighted log-likelihood minus ridge b^2 / 2.
    `points`: (x, weight, weighted successes, ...) with some success and some failure. Newton's method on centred x
    with step halving, so the penalised objective never rises."""
    W = math.fsum(p[1] for p in points)
    S = math.fsum(p[2] for p in points)
    xbar = math.fsum(p[0] * p[1] for p in points) / W

    def loss(a: float, b: float) -> float:
        return math.fsum(s * _softplus(-(a + b * (x - xbar))) + (w - s) * _softplus(a + b * (x - xbar))
                         for x, w, s, *_ in points) + ridge * b * b / 2

    a, b = math.log(S / (W - S)), 0.0
    f = loss(a, b)
    for _ in range(200):
        ga = gb = haa = hab = hbb = 0.0
        for x, w, s, *_ in points:
            z = x - xbar
            p = _sigmoid(a + b * z)
            r, v = s - w * p, w * p * (1.0 - p)
            ga, gb, haa, hab, hbb = ga + r, gb + r * z, haa + v, hab + v * z, hbb + v * z * z
        gb, hbb = gb - ridge * b, hbb + ridge
        det = haa * hbb - hab * hab
        if not det > 0:
            break
        da, db = (hbb * ga - hab * gb) / det, (haa * gb - hab * ga) / det
        step = 1.0
        while True:
            na, nb = a + step * da, b + step * db
            nf = loss(na, nb)
            if nf <= f or step < 1e-12:
                break
            step /= 2
        if nf > f:
            break
        a, b, f = na, nb, nf
        if abs(step * da) < 1e-12 and abs(step * db) < 1e-12:
            break
    return a - b * xbar, b


def fit_half_life(points: List[Tuple]) -> float:
    """T (minutes) of the constant-hazard model P(success) = 2^(-t / T), t = 2^x, by weighted maximum likelihood:
    inf when no run fails, 0 when none succeeds. The score in the hazard l = ln 2 / T,
    sum (w - s) t / (e^(l t) - 1) - sum s t, falls from +inf to a negative value; its root is found by bisection on
    log l."""
    rows = [(2.0 ** x, w, s) for x, w, s, *_ in points]
    if math.fsum(w - s for _, w, s in rows) <= 0:
        return math.inf
    if math.fsum(s for _, _, s in rows) <= 0:
        return 0.0
    target = math.fsum(s * t for t, _, s in rows)

    def score(lam: float) -> float:
        return math.fsum((w - s) * t / math.expm1(lam * t) for t, w, s in rows if w > s and lam * t < 700) - target

    lo, hi = -60.0, 60.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if score(math.exp(mid)) > 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return math.log(2.0) / math.exp((lo + hi) / 2)


# -- data -----------------------------------------------------------------------------------------------------------
def _tree(facts: List[Dict[str, Any]], ratings: Mapping[str, float]) -> Tuple[List, int, int]:
    """(valid rated runs as families -> generator templates -> [(log2 minutes, success)], valid runs without a
    rating, rated templates with a run). Families and templates sorted; runs in the facts' order."""
    tree: Dict[str, Dict[str, List[Tuple[float, bool]]]] = {}
    unrated, rated = 0, set()
    for f in facts:
        if not f["valid"]:
            continue
        if f["template_id"] not in ratings:
            unrated += 1
            continue
        rated.add(f["template_id"])
        tree.setdefault(f["family"], {}).setdefault(f.get("cluster") or f["template_id"], []).append(
            (math.log2(ratings[f["template_id"]]), bool(f["oracle_success"])))
    return [[tree[fam][g] for g in sorted(tree[fam])] for fam in sorted(tree)], unrated, len(rated)


def _points(tree: List) -> List[Tuple[float, float, float, float, int]]:
    """Runs aggregated by task length: (log2 minutes, weight, weighted successes, sum of squared weights, runs), with
    the diversity weights scaled to a mean run weight of 1."""
    rows = [(x, 1.0 / (math.sqrt(len(fam)) * len(runs)), y) for fam in tree for runs in fam for x, y in runs]
    if not rows:
        return []
    scale = len(rows) / math.fsum(w for _, w, _ in rows)
    agg: Dict[float, Tuple[float, float, float, int]] = {}
    for x, w, y in rows:
        w *= scale
        W, S, W2, n = agg.get(x, (0.0, 0.0, 0.0, 0))
        agg[x] = (W + w, S + (w if y else 0.0), W2 + w * w, n + 1)
    return [(x,) + agg[x] for x in sorted(agg)]


def _resample(tree: List, rng: random.Random) -> List:
    """One hierarchical resample: families, then generator templates in each, then runs in each, with replacement."""
    return [[[rng.choice(runs) for _ in runs] for runs in (rng.choice(fam) for _ in fam)]
            for fam in (rng.choice(tree) for _ in tree)]


def _estimate(points: List[Tuple]) -> Tuple[Optional[Tuple[float, float]], Optional[float], Optional[float],
                                             Optional[str]]:
    """(logistic fit, log2 h50, log2 h80, why there is no horizon). A log2 horizon is +inf when every run succeeded,
    -inf when every run failed, None when the data place no horizon."""
    if not points:
        return None, None, None, "no rated runs"
    if all(s >= w for _, w, s, *_ in points):
        return None, math.inf, math.inf, "every rated run succeeded: the horizon is above the longest rated task"
    if all(s <= 0 for _, _, s, *_ in points):
        return None, -math.inf, -math.inf, "every rated run failed: the horizon is below the shortest rated task"
    if len(points) == 1:
        return None, None, None, "every rated run has one task length: no slope can be fitted"
    a, b = fit_logistic(points)
    if b >= 0:
        return (a, b), None, None, "success does not fall as tasks get longer (slope >= 0): no horizon"
    return (a, b), -a / b, (LN4 - a) / b, None


def _minutes(log2: Optional[float]) -> Optional[float]:
    """Minutes of a log2 horizon; None for none, +inf or one too large for a float."""
    if log2 is None or log2 > MAX_LOG2_MINUTES:
        return None
    return _round(2.0 ** log2)


def _interval(draws: List[float]) -> Optional[List[Optional[float]]]:
    """95% percentile interval (the index rule of `metrics._bootstrap`), in minutes; an infinite end is null."""
    if not draws:
        return None
    draws = sorted(draws)
    return [_minutes(draws[int(math.floor(0.025 * (len(draws) - 1)))]),
            _minutes(draws[int(math.ceil(0.975 * (len(draws) - 1)))])]


def _p_half_life(x: float, T: float) -> float:
    return 1.0 if T == math.inf else 0.0 if T == 0 else 2.0 ** (-(2.0 ** x) / T)


def _log_loss(points: List[Tuple], p_of) -> Optional[float]:
    """Weighted mean negative log-likelihood of a fitted curve; None when it gives an observed outcome probability 0."""
    total = 0.0
    for x, w, s, *_ in points:
        p = p_of(x)
        if (s > 0 and p <= 0) or (w > s and p >= 1):
            return None
        total += (s * -math.log(p) if s > 0 else 0.0) + ((w - s) * -math.log1p(-p) if w > s else 0.0)
    return _round(total / math.fsum(p[1] for p in points))


def _bins(points: List[Tuple], fit: Optional[Tuple[float, float]], T: float) -> List[Dict[str, Any]]:
    """Observed success per doubling bin of task length, beside both fitted curves, with residuals."""
    acc: Dict[int, List[float]] = {}
    for x, w, s, w2, n in points:
        row = acc.setdefault(math.floor(x), [0.0, 0.0, 0.0, 0, 0.0, 0.0])
        row[0] += w
        row[1] += s
        row[2] += w2
        row[3] += n
        row[4] += w * (_sigmoid(fit[0] + fit[1] * x) if fit else 0.0)
        row[5] += w * _p_half_life(x, T)
    out = []
    for k in sorted(acc):
        W, S, W2, n, L, Q = acc[k]
        observed, logistic = S / W, (L / W if fit else None)
        pearson = None
        if logistic is not None and 0 < logistic < 1:
            pearson = _round((observed - logistic) / math.sqrt(logistic * (1 - logistic) / (W * W / W2)))
        out.append({"minutes": [_round(2.0 ** k), _round(2.0 ** (k + 1))], "runs": n, "observed": _round(observed),
                    "logistic": None if logistic is None else _round(logistic), "half_life": _round(Q / W),
                    "residual": None if logistic is None else _round(observed - logistic), "pearson": pearson})
    return out


# -- the analysis -----------------------------------------------------------------------------------------------------
def analyse(facts: List[Dict[str, Any]], ratings: Optional[Mapping[str, float]], source: str,
            resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> Dict[str, Any]:
    """The horizon of one agent's runs: `{"horizon": <the record block>, ...}` with the fits, bins and bootstrap.
    `ratings` is None exactly when `source` is "none"; the block is then `null_block()`."""
    if source not in SOURCES or (source == "none") != (ratings is None):
        raise ValueError(f"baseline source {source!r} with {'no ' if ratings is None else ''}ratings")
    if ratings is None:
        return {"horizon": null_block()}
    tree, unrated, n_templates = _tree(facts, ratings)
    points = _points(tree)
    fit, h50, h80, reason = _estimate(points)
    T = fit_half_life(points) if points else None
    ci, undefined = None, 0
    if h50 is not None and math.isfinite(h50) and resamples:
        rng = random.Random(seed)
        d50, d80 = [], []
        for _ in range(resamples):
            _, r50, r80, _ = _estimate(_points(_resample(tree, rng)))
            if r50 is None:
                undefined += 1
            else:
                d50.append(r50)
                d80.append(r80)
        ci = {"h50_minutes": _interval(d50), "h80_minutes": _interval(d80)}
    finite = h50 is not None and math.isfinite(h50)
    half_life = _round(T) if T is not None and 0 < T < math.inf else None
    hl_loss = _log_loss(points, lambda x: _p_half_life(x, T)) if points else None
    bins = _bins(points, fit, T) if points else []
    logistic = None if fit is None else {
        "intercept": _round(fit[0]), "slope": _round(fit[1]),
        "log_loss": _log_loss(points, lambda x: _sigmoid(fit[0] + fit[1] * x))}
    n_runs = sum(p[4] for p in points)
    parts = [f"SYNTHETIC baselines ({SYNTHETIC_FORMULA}): a pipeline check, never published"] if source == "synthetic" else []
    parts.append(f"logistic fit on {n_runs} rated run(s) of {n_templates} template(s) "
                 f"({sum(len(f) for f in tree)} generator templates, {len(tree)} families); "
                 f"{unrated} valid run(s) without a rating left out")
    if reason:
        parts.append(reason)
    if fit and finite:
        parts.append(f"slope {_round(fit[1])} per doubling of task length")
        if not points[0][0] <= h50 <= points[-1][0]:
            parts.append(f"h50 extrapolated outside the rated range ({_round(2 ** points[0][0])} to "
                         f"{_round(2 ** points[-1][0])} minutes)")
    if T is not None:
        parts.append(f"constant-hazard half-life {half_life} minutes, log loss {hl_loss} vs logistic "
                     f"{logistic['log_loss'] if logistic else None}")
    pearsons = [abs(b["pearson"]) for b in bins if b["pearson"] is not None]
    if pearsons:
        parts.append(f"{len(bins)} doubling bin(s), largest |Pearson residual| {max(pearsons)}")
    if ci is not None:
        parts.append(f"95% intervals from {resamples} hierarchical resamples (family, generator template, run), "
                     f"seed {seed}; {undefined} without a horizon left out")
    block = {"baseline_source": source, "n_baselines": n_templates,
             "h50_minutes": _minutes(h50) if finite else None, "h80_minutes": _minutes(h80) if finite else None,
             "ci95": ci, "half_life_minutes": half_life,
             "diagnostics": "; ".join(parts)}
    return {"horizon": block, "runs": {"rated": n_runs, "unrated": unrated}, "logistic": logistic,
            "half_life": {"minutes": half_life, "log_loss": hl_loss},
            "bins": bins, "bootstrap": {"resamples": resamples, "seed": seed, "levels": LEVELS,
                                        "undefined": undefined}}
