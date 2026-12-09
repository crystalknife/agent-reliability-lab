# Changelog

## v1.0.0: a stable public FinRel benchmark

The first stable release: the FinRel benchmark of financial-agent reliability, with its verification pipeline,
published results and public dataset. What v1.0 is, and what it is not, is defined in `docs/roadmap/V1.md`.

### The benchmark
- **Meridian**, a simulated commercial bank (`minilab.bankops`), whose environment, grader and runner are versioned.
  A historical version never changes behaviour; a CI differential checks this on every pull request.
- **FinRel specs:**
  - `finrel-0.1-dev` (environment 0.5, grader 0.7.0);
  - `finrel-0.2-dev` (environment 0.6, grader 0.8.0);
  - `finrel-0.3-dev`: 90 generated instances of 18 generator templates in 8 families, on a FinRel-owned fixture,
    with a held-out split of 77 instances registered by digest and never published;
  - `finrel-0.4-dev`: the payment lifecycle on environment 0.7, grader 0.9.0 and runner 0.8.0. 99 instances of 21
    generator templates in 10 families: `finrel-0.3-dev`'s eight, plus F5I (a payment the payee's bank returns:
    pay again, settle, reconcile) and F6 (refund a payment made in error; cancel an approved order before release),
    with a held-out split of 83 instances.
- **Meridian environment 0.7, grader 0.9.0 and runner 0.8.0:** `request_refund`, payees that return only a first
  payment, fixture orders awaiting release, and the `refund` and `cancel` task outcomes. Paying again after a return
  requires having observed the return, and a completed refund or cancellation report must state each named order. Every earlier version is
  unchanged (the differential now covers environments 0.1–0.6 and graders 0.2.0–0.8.0).
- **Two independent instruments**, the grader and a re-executing oracle (`finrel-oracle/0.2`), held together by a
  crosswalk.
- **An admission gate** over pre-registered expectations, with a hash-chained change record and a minimum slice that
  is never lowered.
- **`verify`** for run bundles, and **`report`** for byte-reproducible records, with Wilson and cluster-bootstrap
  intervals.

### Agents
- **Scripted reference policies:** `careful` (oracle), `naive_retry`, `overclaim`, `self_approve`, `pay_anyway`,
  `name_match`, `ignore_return`.
- **Local language models** through an OpenAI-compatible endpoint: loopback only, with no credential.

### Results
- `results/finrel/`: published entries, each a verified record that `submit` re-executed and reproduced.
- `frontend/public/data/finrel-results.json`, built and checked in CI, and the `/finrel` page.
- **No ranking:** every entry carries its evidence grade (`harness_validation` or `pilot`). Models are not ranked
  before a pre-registered confirmatory study.
- **Stage 0 (local Qwen3-4B on `finrel-0.2-dev`):** not in v1.0.0 (V1-7). Six attempts on this machine were stopped
  by Claude Code's memory-pressure reaper (the longest at 28 / 32); every agent-attributed episode they share is
  identical (`docs/experiments/FINREL-STAGE0-STATUS.md`). The pilot entry follows in v1.0.1, once a complete run
  passes `submit` (verification, the recorded server and sampled re-execution).

### Release engineering
- Production (Vercel) serves `/version.json` with its commit, so a release can be checked live;
  `docs/operations/RELEASE.md` is the release procedure.
- `submit` compares re-executed cells without the model server's prompt-cache counter, which reflects server state,
  not the model.
- Package versions 1.0.0 (`minilab`, `minilab-frontend`).

### Release artefacts
- `LICENSE` (Apache-2.0, code), `LICENSE-DATA` (CC BY 4.0, benchmark data and documentation), and
  `THIRD_PARTY_NOTICES.md`.
- `docs/methodology/FINREL.md` and the dataset card.
- `scripts/package_finrel_dataset.py`: a deterministic archive of the public split, attached to the GitHub release.

### Not in v1.0
- The Stage 0 pilot entry (v1.0.1).
- Paid model runs (Stage 1, the pilot and the confirmatory study) wait for the owner's approval of model and
  budget.
