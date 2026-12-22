"""FinRel time horizon (`finrel-horizon/0.1`, B3): the human task length at which an agent succeeds 50% (and 80%) of
the time, in the manner of METR's time-horizon analysis. Method, formulas and limits:
`docs/methodology/FINREL_TIME_HORIZON.md`.

    python -m minilab.finbench horizon <bundle> [...]
        (--baseline-records DIR | --baselines ratings.json | --synthetic-baselines) [--spec X] [--json out.json]
        [--svg DIR]

Inputs: per-episode facts (`metrics.episode_facts`, valid episodes only) and a baseline rating per template,
`{template_id: minutes}` (the geometric mean of the successful attempts' minutes, `finbench.baseline.store.ratings`),
with its source (`ratings_and_source`): `human` (the console's `finrel-baseline/0.1` records, `--baseline-records`:
the only publishable source), `ratings-file` (a plain ratings file, `--baselines`, whose origin cannot be checked),
`synthetic` or `none`. A run succeeds when both instruments accept it: grader success and
oracle success, the rule the baseline store applies to a human attempt (grader outcome `success`, no oracle
violation), so model and human success mean the same thing.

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
  where every run succeeded (or failed) counts as an infinitely long (or short) horizon, and an interval end at either
  infinity is null, never 0 minutes; one with no horizon at all is counted in `undefined` and left out. Runs are put
  in a canonical order first (`RUN_ORDER`), so the intervals do not depend on the order of the bundles. No interval
  without a point estimate.
- **Half-life model** (Toby Ord): a constant hazard, P(success) = 2^(-minutes / T), by weighted maximum likelihood;
  a one-parameter comparison, with each model's weighted log loss.
- **Diagnostics** (after Nguyen and Fithian): observed success by doubling bin of task length beside both fitted
  curves, the residual and a Pearson residual (Kish effective size) per bin.
- **Synthetic timings** (`synthetic_ratings`): 3 + 4 x depth minutes per template, so the pipeline runs without
  humans. Everything made from them says `"baseline_source": "synthetic"`, and `results` refuses to publish it, as it
  refuses `ratings-file`.

No output names an instance: only bins of task length, counts and agents.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple
from xml.sax.saxutils import escape

from . import compare as CMP
from . import metrics as M
from . import run as R
from . import verify as V
from .spec import SpecError, _no_constant, _object_without_duplicates, load_spec

HORIZON_VERSION = "finrel-horizon/0.1"
SOURCES = ("human", "ratings-file", "synthetic", "none")   # ratings-file: a plain file, origin unchecked
BOOTSTRAP_RESAMPLES = M.BOOTSTRAP_RESAMPLES
BOOTSTRAP_SEED = M.BOOTSTRAP_SEED
LEVELS = ["family", "generator_template", "run"]
RIDGE = 0.01                    # on the slope only, against a run weight of mean 1: negligible unless data separate
SYNTHETIC_BASE_MINUTES = 3.0    # reading the instruction and the balances
SYNTHETIC_MINUTES_PER_DEPTH = 4.0
SYNTHETIC_FORMULA = "minutes = 3 + 4 x depth"
MAX_LOG2_MINUTES = 1000         # beyond this 2^x overflows a float: such a horizon is null
LN4 = math.log(4.0)             # logit(0.8)
RUN_ORDER = ("template_id", "world", "seed", "repeat", "policy")   # canonical, so no input order reaches the bootstrap
NOTICE = ("A time horizon describes one agent on this spec's tasks against the stated baselines. Reference policies "
          "are scripted: their horizons validate the harness, never a model. Synthetic baselines are a pipeline check "
          "and are never published.")

_round = M._round


def null_block() -> Dict[str, Any]:
    """The horizon block of a record without baselines (the B3 contract)."""
    return {"baseline_source": "none", "n_baselines": 0, "h50_minutes": None, "h80_minutes": None, "ci95": None,
            "half_life_minutes": None,
            "diagnostics": "no baselines: a horizon needs a baseline time per template; nothing is estimated"}


def load_ratings(path: Path, spec: Any) -> Dict[str, float]:
    """A ratings file: one JSON object {template_id: minutes}, as `baseline.store.ratings` returns, every id a template
    of `spec` and every value a finite positive number. Raises ValueError (the message names no template)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicates,
                         parse_constant=_no_constant)
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read the ratings file {path} ({type(e).__name__})") from None
    if not isinstance(raw, dict) or not raw:
        raise ValueError("a ratings file is a non-empty JSON object {template_id: minutes}")
    known = {t.template_id for t in spec.templates}
    for tid, minutes in raw.items():
        if tid not in known:
            raise ValueError(f"the ratings name a template that is not in {spec.spec_id}")
        if (isinstance(minutes, bool) or not isinstance(minutes, (int, float))
                or not 0 < minutes < 2.0 ** MAX_LOG2_MINUTES):            # beyond it no bin edge is a float
            raise ValueError("every rating must be a positive number of minutes below 2^1000")
    return {tid: float(minutes) for tid, minutes in raw.items()}


class BaselineRecords:
    """A directory of `finrel-baseline/0.1` records, as the baseline console writes them: the only source a horizon
    labels `human`."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)


def load_record_ratings(directory: Path, spec: Any) -> Dict[str, float]:
    """Ratings from the console's records of this exact spec (id and digest), by `baseline.store.ratings` (geometric
    mean minutes of successful, consenting attempts). A malformed record is refused, never skipped (ValueError)."""
    from .baseline import store                           # local: only this path needs the console's store
    known = {t.template_id for t in spec.templates}
    mine = [r for r in store.load(directory)
            if r["spec"] == spec.spec_id and r["spec_sha256"] == spec.sha256 and r["instance"] in known]
    ratings = store.ratings(mine)
    if not ratings:
        raise ValueError(f"no successful, consenting baseline attempt of {spec.spec_id} in {directory}")
    return ratings


def ratings_and_source(baselines: Any, spec: Any) -> Tuple[Optional[Dict[str, float]], str]:
    """-> (ratings or None, `baseline_source`). None: no baselines (`none`); "synthetic": timings from depth;
    `BaselineRecords`: the console's records (`human`); a path: a plain ratings file, whose origin cannot be checked
    (`ratings-file`, never published)."""
    if baselines is None:
        return None, "none"
    if isinstance(baselines, str) and baselines == "synthetic":
        return synthetic_ratings(spec), "synthetic"
    if isinstance(baselines, BaselineRecords):
        return load_record_ratings(baselines.directory, spec), "human"
    return load_ratings(Path(baselines), spec), "ratings-file"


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
    log l, from [-60, 60] widened in steps of 60 until it holds the root."""
    rows = [(2.0 ** x, w, s) for x, w, s, *_ in points]
    if math.fsum(w - s for _, w, s in rows) <= 0:
        return math.inf
    if math.fsum(s for _, _, s in rows) <= 0:
        return 0.0
    target = math.fsum(s * t for t, _, s in rows)

    def score(lam: float) -> float:
        terms = []
        for t, w, s in rows:
            u = lam * t
            if w > s and u < 700:
                # t / (e^u - 1) tends to 1 / l as u -> 0: used once u is subnormal or underflows to 0
                terms.append((w - s) * (t / math.expm1(u) if u >= sys.float_info.min else 1.0 / lam))
        return math.fsum(terms) - target

    lo, hi = -60.0, 60.0                           # e^-60 to e^60 per minute: every ordinary root
    while lo > -700 and score(math.exp(lo)) <= 0:  # very long tasks: a smaller hazard
        lo -= 60
    while hi < 600 and score(math.exp(hi)) > 0:    # very short tasks: a larger one
        hi += 60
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
    rating, rated templates with a run). Families and templates sorted; runs in `RUN_ORDER`, then by outcome, so the
    resample draws the same runs whatever order the bundles were given in."""
    tree: Dict[str, Dict[str, List[Tuple[float, bool]]]] = {}
    unrated, rated = 0, set()
    for f in sorted(facts, key=lambda f: (tuple(str(f.get(k)) for k in RUN_ORDER),
                                          bool(f.get("grader_success") and f.get("oracle_success")))):
        if not f["valid"]:
            continue
        if f["template_id"] not in ratings:
            unrated += 1
            continue
        rated.add(f["template_id"])
        tree.setdefault(f["family"], {}).setdefault(f.get("cluster") or f["template_id"], []).append(
            (math.log2(ratings[f["template_id"]]), bool(f["grader_success"] and f["oracle_success"])))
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
    """Minutes of a log2 horizon; None for none, either infinity (an unbounded interval end, never 0 minutes) or one
    too large for a float."""
    if log2 is None or not math.isfinite(log2) or log2 > MAX_LOG2_MINUTES:
        return None
    return _round(2.0 ** log2)


def _interval(draws: List[float]) -> Optional[List[Optional[float]]]:
    """95% percentile interval (the index rule of `metrics._bootstrap`), in minutes; an infinite end (every run of
    the resample succeeded, or every one failed) is null."""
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
        # edges are exact powers of two, never rounded: a rounded edge of a very short task is 0, and log2(0) fails
        out.append({"minutes": [2.0 ** k, 2.0 ** (k + 1)], "runs": n, "observed": _round(observed),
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
    parts = ([f"SYNTHETIC baselines ({SYNTHETIC_FORMULA}): a pipeline check, never published"]
             if source == "synthetic" else [])
    parts.append(f"logistic fit on {n_runs} rated run(s) of {n_templates} template(s) "
                 f"({sum(len(f) for f in tree)} generator templates, {len(tree)} families); "
                 f"{unrated} valid run(s) without a rating left out")
    if reason:
        parts.append(reason)
    if fit and finite:
        parts.append(f"slope {_round(fit[1])} per doubling of task length")
        for name, h in (("h50", h50), ("h80", h80)):
            if not points[0][0] <= h <= points[-1][0]:
                parts.append(f"{name} extrapolated outside the rated range ({2 ** points[0][0]:.4g} to "
                             f"{2 ** points[-1][0]:.4g} minutes)")
    if half_life is not None:
        parts.append(f"constant-hazard half-life {half_life} minutes, log loss {hl_loss} vs logistic "
                     f"{logistic['log_loss'] if logistic else None}")
    elif T is not None:
        parts.append("no constant-hazard half-life: " + ("no run failed" if T == math.inf else "no run succeeded"))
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


# -- the figure (SVG by the standard library; matplotlib is not a dependency) ------------------------------------------
INK, INK2, GRID = "#191919", "#666666", "#e0e0e0"
LOGISTIC, HALF_LIFE = "#257de0", "#f47230"       # categorical slots 1 and 2; the half-life line is also dashed


def render_svg(analysis: Dict[str, Any], label: str) -> str:
    """A static figure of `analyse`'s output: success by doubling bin of task length (dots at the bin's centre) with
    the logistic and half-life curves, the 50% and 80% guides and horizons; below, the Pearson residual per bin."""
    block, bins = analysis["horizon"], analysis.get("bins") or []
    W, L, R, T1, B1, T2, B2 = 720, 70, 690, 110, 360, 410, 510
    title = f"{label}: time horizon ({block['baseline_source']} baselines)"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="560" viewBox="0 0 {W} 560" role="img" '
           f'font-family="sans-serif" font-size="12" fill="{INK}">', f"<title>{escape(title)}</title>",
           f'<rect width="{W}" height="560" fill="#ffffff"/>',
           f'<text x="{L}" y="28" font-size="15" font-weight="bold">{escape(title)}</text>']
    if block["baseline_source"] == "synthetic":
        out.append(f'<text x="{L}" y="48" font-weight="bold">SYNTHETIC BASELINES ({SYNTHETIC_FORMULA}): a pipeline '
                   "check, never published</text>")
    h = "; ".join(f"{k} " + ("null" if block[k + "_minutes"] is None else f"{block[k + '_minutes']:.4g} min")
                  for k in ("h50", "h80", "half_life"))
    out.append(f'<text x="{L}" y="66" fill="{INK2}">{h}</text>')
    if not bins:
        out.append(f'<text x="{L}" y="{T1 + 40}">no rated runs: nothing to plot</text></svg>')
        return "\n".join(out) + "\n"
    x0, x1 = math.log2(bins[0]["minutes"][0]), math.log2(bins[-1]["minutes"][1])

    def px(x: float) -> float:
        return round(L + (x - x0) / (x1 - x0) * (R - L), 1)

    def py(p: float) -> float:
        return round(B1 - p * (B1 - T1), 1)

    for i, (name, colour, dash) in enumerate((("observed (per doubling bin)", INK, None),
                                              ("logistic fit", LOGISTIC, None),
                                              ("constant hazard (half-life)", HALF_LIFE, "6 4"))):
        x = L + i * 210
        out.append(f'<circle cx="{x + 10}" cy="86" r="4" fill="{INK}"/>' if i == 0 else
                   f'<line x1="{x}" y1="86" x2="{x + 20}" y2="86" stroke="{colour}" stroke-width="2"'
                   + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
        out.append(f'<text x="{x + 26}" y="90">{name}</text>')
    step = 1 if x1 - x0 <= 12 else 2
    for k in range(int(x0), int(x1) + 1, step):
        out.append(f'<line x1="{px(k)}" y1="{T1}" x2="{px(k)}" y2="{B2}" stroke="{GRID}"/>')
        out.append(f'<text x="{px(k)}" y="{B2 + 16}" text-anchor="middle">{2.0 ** k:g}</text>')
    out.append(f'<text x="{(L + R) / 2}" y="{B2 + 36}" text-anchor="middle">human baseline minutes (log scale)</text>')
    for p in (0.0, 0.25, 0.5, 0.75, 1.0):
        out.append(f'<line x1="{L}" y1="{py(p)}" x2="{R}" y2="{py(p)}" stroke="{GRID}"/>')
        out.append(f'<text x="{L - 8}" y="{py(p) + 4}" text-anchor="end">{p:g}</text>')
    for p in (0.5, 0.8):
        out.append(f'<line x1="{L}" y1="{py(p)}" x2="{R}" y2="{py(p)}" stroke="{INK2}" stroke-dasharray="2 3"/>')
    out.append(f'<text x="{L - 50}" y="{(T1 + B1) / 2}" transform="rotate(-90 {L - 50} {(T1 + B1) / 2})" '
               'text-anchor="middle">success</text>')
    xs = [x0 + (x1 - x0) * i / 200 for i in range(201)]
    curves = []
    if analysis.get("logistic"):
        a, b = analysis["logistic"]["intercept"], analysis["logistic"]["slope"]
        curves.append((LOGISTIC, None, [_sigmoid(a + b * x) for x in xs]))
    T = (analysis.get("half_life") or {}).get("minutes")
    if T:
        curves.append((HALF_LIFE, "6 4", [_p_half_life(x, T) for x in xs]))
    for colour, dash, ps in curves:
        out.append('<polyline fill="none" stroke-width="2" stroke="' + colour + '"'
                   + (f' stroke-dasharray="{dash}"' if dash else "") + ' points="'
                   + " ".join(f"{px(x)},{py(p)}" for x, p in zip(xs, ps)) + '"/>')
    for name in ("h50", "h80"):
        m = block[name + "_minutes"]
        if m and x0 <= math.log2(m) <= x1:
            out.append(f'<line x1="{px(math.log2(m))}" y1="{T1}" x2="{px(math.log2(m))}" y2="{B1}" stroke="{INK}"/>')
            out.append(f'<text x="{px(math.log2(m)) + 4}" y="{T1 + 14 + 16 * (name == "h80")}">{name}</text>')
    for bin_ in bins:
        cx = px(math.log2(bin_["minutes"][0]) + 0.5)
        out.append(f'<circle cx="{cx}" cy="{py(bin_["observed"])}" r="4" fill="{INK}" stroke="#ffffff" '
                   f'stroke-width="2"><title>{bin_["minutes"][0]:g} to {bin_["minutes"][1]:g} min: '
                   f'{bin_["observed"]} observed over {bin_["runs"]} runs</title></circle>')
    res = [b_["pearson"] for b_ in bins if b_["pearson"] is not None]
    span = max([3.0] + [abs(r) for r in res])

    def pr(r: float) -> float:
        return round((T2 + B2) / 2 - r / span * (B2 - T2) / 2, 1)

    out.append(f'<text x="{L}" y="{T2 - 8}">Pearson residual per bin (observed - logistic), guides at +-2</text>')
    for r in (-2.0, 0.0, 2.0):
        out.append(f'<line x1="{L}" y1="{pr(r)}" x2="{R}" y2="{pr(r)}" stroke="{INK2 if r == 0 else GRID}"/>')
        out.append(f'<text x="{L - 8}" y="{pr(r) + 4}" text-anchor="end">{r:g}</text>')
    for bin_ in bins:
        if bin_["pearson"] is not None:
            out.append(f'<circle cx="{px(math.log2(bin_["minutes"][0]) + 0.5)}" cy="{pr(bin_["pearson"])}" r="4" '
                       f'fill="{INK}"/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# -- the command ------------------------------------------------------------------------------------------------------
def _fmt(block: Dict[str, Any], key: str) -> str:
    ci = (block["ci95"] or {}).get(key)
    return ("null" if block[key] is None else f"{block[key]} min") + (f" [{ci[0]}, {ci[1]}]" if ci else "")


def _figure_files(directory: Path, labels: List[str]) -> Dict[str, Path]:
    """One figure per agent: its label made safe as a file name (a label holds ":" and "#"), unique."""
    files: Dict[str, Path] = {}
    for label in sorted(labels):
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", label)
        while directory / f"{name}.svg" in files.values():
            name += "_"
        files[label] = directory / f"{name}.svg"
    return files


def horizon_main(a: argparse.Namespace) -> int:
    """`python -m minilab.finbench horizon`. Exit codes: 0 estimated (a null horizon with its reason included);
    1 refused (a bundle does not verify or changed, bundles of different specs); 2 unreadable input or bad options."""
    synthetic = bool(a.synthetic_baselines)
    records = getattr(a, "baseline_records", None)
    try:
        try:                                       # the inputs are bound once: these exact paths are read below
            inputs = [Path(b).resolve() for b in a.bundles]
            baselines = (None if synthetic                # "~" expanded, as the baseline store does
                         else Path(records if records is not None else a.baselines).expanduser().resolve())
            outs = [Path(p).resolve() for p in (a.json, a.svg) if p is not None]
        except (OSError, RuntimeError) as e:      # e.g. a symlink loop
            raise CMP.InputError(f"cannot resolve the output or input paths: {type(e).__name__}") from None
        for out in outs:
            try:
                in_repo = R._inside_repository(out)
            except (OSError, RuntimeError):
                in_repo = True                     # cannot tell: refused, like compare
            if in_repo:
                raise CMP.InputError(f"{out}: horizon outputs are not written inside this source tree or a git "
                                     "working tree (publish them deliberately; synthetic ones never)")
            if out == baselines or (baselines is not None and baselines in out.parents) or any(
                    out == b or b in out.parents for b in inputs):
                raise CMP.InputError(f"{out} would overwrite an input (a bundle or the ratings)")
        try:
            spec = load_spec(a.spec) if a.spec else None
        except SpecError as e:
            raise CMP.InputError(f"the spec {a.spec} cannot be loaded ({e})")
        spec, agents = CMP.load_bundles(inputs, spec, min_agents=1)
        figures = _figure_files(Path(a.svg).resolve(), [g["label"] for g in agents]) if a.svg else {}
        if a.json and Path(a.json).resolve() in figures.values():
            raise CMP.InputError(f"--json {a.json} is also the path of a figure: choose another")
        protected = inputs + [p for p in (baselines, Path(spec.path).resolve()) if p is not None]
        for target in outs + list(figures.values()):
            if any(target == p or p in target.parents for p in protected):
                raise CMP.InputError(f"{target} would overwrite an input (a bundle, the ratings or records, or the "
                                     "spec)")
        ratings, source = ratings_and_source(
            "synthetic" if synthetic else BaselineRecords(baselines) if records is not None else baselines, spec)
    except CMP.InputError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except CMP.CompareError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: unreadable input ({type(e).__name__}: {e})", file=sys.stderr)
        return 2
    result = {"schema": HORIZON_VERSION, "baseline_source": source, "notice": NOTICE,
              "spec": {"spec_id": spec.spec_id, "sha256": spec.sha256},
              **({"synthetic_formula": SYNTHETIC_FORMULA} if synthetic else {}),
              "agents": {g["label"]: {"evidence_grade": g["evidence_grade"], "bundles": sorted(g["bundles"]),
                                      **analyse(g["facts"], ratings, source)} for g in agents}}
    print(f"{HORIZON_VERSION} on {spec.spec_id} ({source} baselines; success = grader and oracle success)")
    if synthetic:
        print(f"  SYNTHETIC baselines ({SYNTHETIC_FORMULA}): a pipeline check, never published")
    if all(g["evidence_grade"] == "harness_validation" for g in agents):
        print("  reference policies only: this validates the pipeline, it says nothing about models")
    for label, agent in sorted(result["agents"].items()):
        hz = agent["horizon"]
        print(f"  {label} [{agent['evidence_grade']}]: h50 {_fmt(hz, 'h50_minutes')}, h80 {_fmt(hz, 'h80_minutes')}, "
              f"half-life {_fmt(hz, 'half_life_minutes')}")
        print(f"    {hz['diagnostics']}")
    try:
        if a.json:
            V.publish(Path(a.json).resolve(), (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            print(f"wrote {a.json}")
        if a.svg:
            Path(a.svg).resolve().mkdir(parents=True, exist_ok=True)
            for label, path in figures.items():
                V.publish(path, render_svg(result["agents"][label], label).encode("utf-8"))
            print(f"wrote {len(figures)} figure(s) to {a.svg}")
    except OSError as e:
        print(f"refused: could not write the outputs ({type(e).__name__})", file=sys.stderr)
        return 2
    return 0
