# FinRel time horizon

FinRel reports a time horizon per agent: the length of task, measured in the time a human bank operator takes, at
which the agent succeeds half the time (h50) or 80% of the time (h80). The idea and most of the method follow METR's
time-horizon analysis (Kwa et al., 2025, "Measuring AI Ability to Complete Long Tasks"). The implementation is
`src/minilab/finbench/horizon.py` (`finrel-horizon/0.1`). It uses the standard library only: the fits, the bootstrap
and the SVG figures are written by hand.

## 1. Inputs

- **Runs.** Every valid episode (attribution `agent`) of verified run bundles, read through the independent oracle
  (`metrics.episode_facts`). A run **succeeds** when both instruments accept it: grader success and oracle success
  (goal met, no oracle violation). The baseline store applies the same rule to a human attempt (grader outcome
  `success`, no oracle violation), so "success" means the same thing for people and agents.
- **Baseline ratings.** One time per template, `{template_id: minutes}`: the geometric mean of the minutes of the
  successful attempts by consenting operators (METR's rule), from `finrel-baseline/0.1` records
  (`finbench.baseline.store.ratings`). A template without a rating is left out; its runs are counted as unrated.
  Ratings files are checked: one JSON object, every id a template of the spec, every value a
  positive number of minutes below 2^1000 (so every bin edge, an exact power of two, is a float).
- **Source.** `human` (the console's records, `--baseline-records`), `ratings-file` (a plain ratings file,
  `--baselines`, origin unchecked), `synthetic` (section 6) or `none`. Every output carries it as `baseline_source`.
  Only `human` can be published: `results` refuses `ratings-file` and `synthetic`.

## 2. The logistic fit

For run i with rated time t_i and outcome y_i (1 success, 0 failure), let x_i = log2 t_i. The model is

    P(success | x) = sigmoid(a + b x),        sigmoid(z) = 1 / (1 + e^-z)

fitted by weighted maximum likelihood with a small ridge penalty on the slope only:

    maximise  sum_i w_i [ y_i log p_i + (1 - y_i) log(1 - p_i) ]  -  (lambda / 2) b^2,     lambda = 0.01

The fit is Newton's method on centred x with step halving, so the penalised objective never rises. The horizon at
success probability p solves a + b x = logit p:

    h_p = 2^((logit p - a) / b),     h50 = 2^(-a / b),     h80 = 2^((ln 4 - a) / b)

**Weights.** Each task family's generator templates share a weight of 1/sqrt(the number of generator templates of
that family). A generator template's runs share its weight equally. This is METR's diversity weighting, with FinRel's
generator templates playing the role of tasks: instances of one generator template have the same structure and are
not independent (FINREL.md, section 2). The weights are scaled so that the mean run weight is 1, which keeps the
ridge penalty negligible unless the data separate.

**Degenerate data.** A null horizon, with its reason in `diagnostics`, when:

| Data | Result |
|---|---|
| no rated run | null: "no rated runs" |
| every rated run succeeded | null: the horizon is above the longest rated task |
| every rated run failed | null: the horizon is below the shortest rated task |
| every rated run has one task length | null: no slope can be fitted |
| fitted slope b >= 0 | null: success does not fall as tasks get longer |
| separable data (every success shorter than every failure) | finite: the ridge keeps the slope finite, and h50 falls in the gap |

A horizon outside the rated range is reported, and `diagnostics` says that it is extrapolated. One too large for a
floating-point number (above 2^1000 minutes) is null.

## 3. Uncertainty: the hierarchical bootstrap

95% percentile intervals (`ci95`, for h50 and h80) come from a three-level resample, seeded (2,000 resamples, seed
20261203, the house values of `metrics.py`):

1. draw task families with replacement, as many as there are;
2. within each family drawn, draw its generator templates with replacement;
3. within each generator template drawn, draw its runs with replacement.

Runs are put in a canonical order first (template, world, seed, repeat, policy, then outcome), so the intervals do
not depend on the order the bundles were given in. The weights are recomputed for each resample, and the model is
refitted. A resample where every run succeeded counts
as an infinitely long horizon, and one where every run failed as an infinitely short one. An interval end at either
infinity is reported as null (unbounded), never as 0 minutes. A resample with no horizon
at all (one task length, or a slope >= 0) is left out and counted in `bootstrap.undefined`. With no point estimate
there is no interval. The same inputs and seed give the same intervals.

## 4. The comparison model: a constant hazard

Ord (2025, "Is there a half-life for the success rates of AI agents?") suggests that success decays like a constant
hazard: every minute of human work carries the same chance of a fatal error, so

    P(success | t) = 2^(-t / T)

with T the half-life in minutes. Under this model h50 = T and h80 = T log2(1.25) = 0.32 T. T is fitted by weighted
maximum likelihood. With hazard l = ln 2 / T, the score

    sum_i w_i (1 - y_i) t_i / (e^(l t_i) - 1)  -  sum_i w_i y_i t_i

falls from +infinity to a negative value as l grows, and its root is found by bisection on log l. T is infinite when
no run fails and 0 when none succeeds, and the half-life is then null. Both models report their weighted mean log
loss. Lower is better, but the logistic model has two parameters and the constant hazard one.

## 5. Diagnostics

Following Nguyen and Fithian (Drew T. Nguyen and William Fithian, "On the estimation and validity of AI time horizons: a statistical look at the METR plot", OpenReview, https://openreview.net/forum?id=IfzVLvrymT), the analysis shows the data beside the fitted curves, so a reader can see when the
model does not fit. Runs are grouped into doubling bins of task length ([2^k, 2^(k+1)) minutes). For each bin the
output gives the runs, the weighted observed success, the mean fitted probability under each model, the residual
(observed minus logistic), and a Pearson residual, which divides the residual by sqrt(p (1 - p) / n_eff), where
n_eff is Kish's effective sample size of the bin's weights. The SVG figure plots the observed success per bin (dots at
the bin's centre), both curves, the 50% and 80% guides and the horizons, and below them the Pearson residuals with
guides at plus and minus 2. The record's `diagnostics` string summarises the same information: the runs and templates
used, the reason for any null, the slope, extrapolation, the half-life and both log losses, the largest Pearson
residual and the bootstrap.

## 5a. Where the baseline times come from
The only source labelled `human` is a directory of `finrel-baseline/0.1` records written by the baseline console
(`--baseline-records <dir>`). Only records of this exact spec (its id and digest) are used. Each one is validated, and
`baseline.store.ratings` rates them: the geometric mean minutes of successful, consenting attempts.

A plain ratings file (`--baselines <file>`) is accepted for analysis, but it cannot prove where its numbers came from.
Its horizon is labelled `ratings-file`, and `results` refuses to publish it, as it refuses synthetic horizons.

## 6. Synthetic timings

`--synthetic-baselines` gives every template a time from its depth k (the payments a pay task makes, or the targets
of another task; `spec.task_depth`):

    minutes = 3 + 4 k

That is 3 minutes to read the instruction and the balances, and 4 per payment or target. The formula has no data
behind it. It exists so that the whole pipeline (ratings, fit, bootstrap, record, figures) runs without humans. Every
output made from it says `"baseline_source": "synthetic"`, its figure says SYNTHETIC in the heading, and the record
diagnostics say so. **Nothing synthetic is ever published:** `python -m minilab.finbench.results` (and `--check` in
CI) refuses any entry whose record contains `"baseline_source": "synthetic"` anywhere. Synthetic ratings exist only
in memory and are never written as a ratings file.

## 7. Where the horizon appears

- `python -m minilab.finbench horizon <bundle> [...] (--baseline-records DIR | --baselines ratings.json |
  --synthetic-baselines) [--json out.json] [--svg DIR]`: one horizon per agent (bundles of one agent are merged, as
  in `compare`), with the fits, bins and bootstrap in the JSON, and one SVG per agent. The outputs are refused inside
  a git working tree. They name no instance, only bins of task length, counts and agents.
- `report --metrics-version 0.4`: `finrel-metrics/0.4` is `finrel-metrics/0.3` plus a `horizon` block:

      {"baseline_source": "human|ratings-file|synthetic|none", "n_baselines": 0, "h50_minutes": null,
       "h80_minutes": null, "ci95": null, "half_life_minutes": null, "diagnostics": "..."}

  `n_baselines` is the number of rated templates the run covers. `ci95`, when present, is
  `{"h50_minutes": [lo, hi], "h80_minutes": [lo, hi]}`; an unbounded end is null, never 0. Without
  `--baseline-records`, `--baselines` or `--synthetic-baselines` every value is null and the source is `none`.
  Versions 0.1 to 0.3 are unchanged, byte for byte.

## 8. Limitations

- **Worlds are pooled.** A template's runs in every world (fault-free and each fault) share its one human time. A
  fault makes a task harder for an agent without changing its rated length.
- **Few, short tasks.** Up to `finrel-0.6-dev`, depths run from 1 to 8, so under the synthetic formula the rated
  times run from 7 to 35 minutes, a little over two doublings. A horizon far outside the rated range is an extrapolation, and the diagnostics
  say so. The long templates of `finrel-0.7-dev` are meant to widen the range.
- **Baselines are small samples.** Three to five operators per sampled template. The bootstrap does not resample
  baseliners, so the intervals leave out the uncertainty in the ratings themselves.
- **The logistic form is an assumption.** The bins and residuals show where it fails, and the constant-hazard model
  is one alternative. Neither is tested formally.
- **Floating point.** The fits use `math.exp` and `math.log`, and values are rounded to six decimals. The same inputs
  give the same bytes on one platform, and almost always across platforms.

## 9. Honest claims

- A horizon describes one agent, on this spec's tasks, against the stated baselines. It is not a measure of
  real-world banking skill.
- **Reference policies are scripted.** Their horizons validate the harness and are never evidence about models. A
  run's `evidence_grade` (`harness_validation` or `pilot`) is carried into every output.
- **Synthetic timings are never evidence and are never published.** Only horizons from consented human baselines
  can be reported as horizons.
- Without pre-registration, a horizon is exploratory. Comparing two agents' horizons calls for a confirmatory plan
  (FINREL_CONFIRMATORY_PLAN.md).
