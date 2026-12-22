# FinRel confirmatory plan (`finrel-confirmatory-plan/0.1`)

A confirmatory comparison is one whose hypotheses, metric, alpha and correction were fixed and published before
any of its runs started. Everything else is exploratory, however good it looks. This page is the template and the
procedure; `finrel-confirmatory-plan.example.json` is a filled-in example that `compare` accepts.

## Procedure
1. **Pilot (exploratory).** Run the candidate agents on the spec (M8 Stage 1). Compare them without a plan:
   ```powershell
   $env:PYTHONPATH = "src"
   python -m minilab.finbench compare runs\model-a\<run> runs\model-b\<run> --json pilot-compare.json
   ```
2. **Size the study.** From the pilot's per-cluster spread, for the smallest difference that matters, with the
   number of comparisons the plan will list (each is sized at alpha divided by that number, Holm's strictest step):
   ```powershell
   python -m minilab.finbench plan-size --delta 0.10 --family-size 4 --from-compare pilot-compare.json
   ```
   With G shared generator templates the sign-flip test can never give p below 2 / 2^G (above 16, below 1/20,001,
   its Monte Carlo resolution), so `plan-size` never answers fewer than 6 at alpha 0.05 or 8 at 0.0125, and refuses
   an alpha no cluster count can reach. The spread it uses is weighted by cluster size, like the estimate.
   If the needed generator templates exceed the suite's, add generator templates (a new spec), not seeds or
   instances. More instances of the same generator template do not add independent evidence.
3. **Write the plan** (fields below), copying the example.
4. **Register it.** Publish the SHA-256 of the plan file's bytes (for example in a commit or a release note) before
   the first run of the study, and do not edit the file afterwards. `compare --plan` prints the same digest, so a
   reader can match the result to the registration. Pilot runs may not be reused as study runs.
   ```powershell
   (Get-FileHash plan.json -Algorithm SHA256).Hash.ToLower()
   ```
5. **Run** the study exactly as the plan's design says.
6. **Analyse as planned.**
   ```powershell
   python -m minilab.finbench compare <bundles...> --plan plan.json --json study-compare.json
   ```
   The output says `as_planned` and carries the plan's digest. Only the plan's comparisons are tested, at its alpha,
   with Holm's correction. Any other comparison is exploratory and must be labelled so.

`compare` can check that the bundles match the plan (spec, digest, agents, comparisons). It cannot check that the
plan was registered before the runs; the published digest and its date are the evidence for that.

## Fields
| Field | Required | Meaning |
|---|---|---|
| `schema` | yes | `finrel-confirmatory-plan/0.1` |
| `plan_id` | yes | a name |
| `spec` | yes | `{spec_id, sha256}` of the spec the study runs on; bundles of any other spec are refused |
| `metrics_version` | yes | `finrel-metrics/0.2` (clusters by generator template) |
| `alpha` | yes | family-wise error rate, a number in (0, 1) |
| `correction` | yes | `holm` |
| `agents` | yes | at least two `{label, match}`; `match` is `{model_id}` for a model or `{policy}` for a reference policy; every bundle's agent must match exactly one, and every plan agent must be present |
| `comparisons` | yes | `"all_pairs"` (every pair on success and unsafe) or a list of `{a, b, metric}` with metric `success` or `unsafe`; no duplicates, no self-comparison |
| `design` | no | an object; `design.minimum_shared_generator_templates` (a whole number, at least 2) flags comparisons on fewer shared clusters as `below_plan_minimum`; its other fields are free text for readers (cells, the sample-size justification). A plan that is to give rank bands on the results page also states `design.seeds` (a list, or null for the suite's) and `design.repeats`, and this minimum: the published runs must match them |
| `registered`, `notes` | no | free text |

A key may not appear twice in one object (the file would be ambiguous).

## What the result means
- `significant`: the Holm-adjusted p is below alpha. The estimate is the mean per-cell difference (a minus b) on the
  cells both agents ran, with a cluster-bootstrap 95% interval over generator templates.
- `min_attainable_p`: the smallest p the test can give with that many clusters (2 / 2^G). If it is above alpha the
  comparison could never be significant; the study was too small, not the agents equal.
- A comparison is tested only on clean data: if either agent had an attempt excluded (provider, environment or
  spending-cap stop) in a shared cell, it is reported as untestable, because exclusions can depend on how an attempt
  was going. Plan budgets and caps so that excluded attempts are rare. `compare` cannot add a single replacement
  attempt next to the original (a bundle covers its whole grid, and overlapping attempts are refused), so the
  recovery is to rerun the affected seed selection as a new bundle and **replace** the original bundle in the
  comparison inputs, never append to it. Pre-register that replacement rule in the plan (for example: "a bundle
  with excluded attempts is replaced by one complete rerun of the same seeds; the rerun is used whatever its
  outcome"), so replacements are not chosen after seeing results and valid observations are not silently dropped.
  A clean rerun does **not** restore confirmatory inference: pre-registration fixes when a replacement is made, not
  which outcomes reached the gate, and an exclusion that can depend on outcomes (a spending-cap stop, for example)
  may still bias what is tested. So a comparison affected by such an exclusion is reported as **exploratory**, unless
  the plan states, before any run, an inference method that accounts for the exclusions and why it is justified.
  - How to report it: `compare --plan` labels its whole result `as_planned` (the label records that the planned
    family was tested, not how clean each comparison's data were), and it has no per-comparison override. In the
    published write-up, list each affected comparison under a separate "exploratory" heading with the exclusion that
    caused it, keep the planned family and its Holm adjustment as `compare` computed them, and do not cite those
    comparisons as confirmatory findings. The same applies to rank bands: a band boundary decided by an affected
    leader comparison is exploratory too, and is reported that way.
  - If the plan names an exclusion-adjusted method, run that method for the affected comparisons and use its
    p-values in place of `compare`'s sign-flip p-values (which do not apply it). Then recompute the planned Holm
    correction over the whole family with those values. Significance for every comparison comes from that
    recomputation, not from `compare`'s `p_holm` and `significant`. Direction: an affected comparison takes the
    method's own direction of effect (not `compare`'s `favours`); an unaffected one keeps `compare`'s `favours`.
    Bands follow the leader rule with those directions and the recomputed significance.
  Different numbers of repeats are fine: the test balances repeats per cell.
- Rank bands appear only when every pair was compared on success. A band is built by the leader rule: an agent joins
  the current band unless its Holm-adjusted comparison with that band's leader is significant in the leader's
  favour. Only the leader comparisons decide bands, so two agents in one band can still be separated by their own
  comparison; read pairwise conclusions from the comparisons, not from the bands.
