# FinRel public dataset

**FinRel** is a benchmark of AI-agent reliability in a simulated bank's payment workflow under ambiguous outcomes
(lost requests, lost responses, late commits). This archive is its **public split**: the specs, the fixtures they pin,
and nothing else. The method is described in `docs/methodology/FINREL.md` of the source repository.

## Contents
| Path | What it is |
|---|---|
| `specs/finrel-0.1-dev.json` | 10 templates on Meridian environment 0.5, grader 0.7.0 (M1) |
| `specs/finrel-0.2-dev.json` | the same 10 templates on environment 0.6, grader 0.8.0 (M2) |
| `specs/finrel-0.3-dev.json` | 90 generated instances of 18 generator templates in 8 families, on environment 0.6, grader 0.8.0 and the FinRel fixture (M4) |
| `specs/finrel-0.4-dev.json` | 99 generated instances of 21 generator templates in 10 families (adding returned payments, refunds and cancellations), on environment 0.7, grader 0.9.0 and the FinRel fixture 0.4 (M4-3) |
| `specs/finrel-0.5-dev.json` | 166 generated instances of 38 generator templates in 12 families (adding approval-gated batches, same-payee invoices, delayed commits on a later gated release, two-target holds, refunds and cancellations, and duplicate debits), on environment 0.7, grader 0.9.0 and the FinRel fixture 0.5 (M10) |
| `specs/finrel-0.6-dev.json` | 214 generated instances of 50 generator templates in 15 families (adding payment rails, value dates and cut-offs, reversed UPI payments, and failed or stale reads), on environment 0.8, grader 0.10.1 and the FinRel fixture 0.6 (B2) |
| `specs/finrel-0.6-team.json` | 98 instances: up to two of each of 0.6's 50 generator templates, to be run by one agent, by a maker and a checker, and by a maker, a checker and a reconciler, on environment 0.9, grader 0.12.0 and a fixture of its own (B4) |
| `specs/finrel-0.7-dev.json` | 232 generated instances of 57 generator templates in 18 families (adding batches of up to 64 invoices, reconciliation across several settlement batches, and batches interrupted by an urgent escalation), on environment 0.8, grader 0.11.0 and the FinRel fixture 0.7 (B3) |
| `specs/finrel-0.8-dev.json` | the 232 public tasks of `finrel-0.7-dev`, judged with stricter rules for the final report, on environment 0.10, grader 0.13.0 and the FinRel fixture 0.8 |
| `specs/finrel-core-1.json` | from version 1.4.0: 71 situations in 24 families, 18 of them whole working days, on environment 0.11, grader 0.14.0 and a fixture of its own; fixed for 12 months |
| `fixtures/` | the environment fixtures the specs pin (each checked against its spec's `fixture_sha256`) |
| `SHA256SUMS` | the SHA-256 of every file |

Every spec contains its templates (task, family, worlds), the pre-registered expectations of the reference policies,
the registration digest and change chain, exclusions, known limitations and disclosures. The specs are loaded and
run by the `minilab.finbench` package of the source repository at the pinned versions.

## Splits
- **Public:** this archive.
- **Held-out:** `finrel-0.3-dev`, `0.4-dev`, `0.5-dev`, `0.6-dev` and `0.7-dev` each register a held-out spec (77, 83, 146, 182 and 200
  instances) by digest only (`heldout` in the spec). They are generated from a secret seed, disjoint from every public instance, and
  never published. `finrel-0.6-team` and `finrel-0.8-dev` have none. `finrel-core-1` has 4 sealed situations, registered the same way.

## Known issues
`finrel-0.5-dev` is not for reported results, permanently: issues #58 and #59 of the source repository are fixed in
`finrel-0.6-dev`, and an admitted spec is never edited. Its reference runs remain valid harness checks.

No bank has reviewed the tasks yet. The payment-rail rules come from public RBI and NPCI documents; where those leave something open,
the rule is marked as assumed (`docs/methodology/FINREL_RAILS.md` of the source repository).

## Privacy
The specs contain the agent-facing instructions of the public split. They are benchmark-authored text about a
fictional bank, published by the owner's decision (2026-12-15). They contain no model output, no personal data and
no credentials. Held-out instructions are never published.

## Canary
Each spec carries a `canary` string (`FINREL-CANARY-...`), and so does each FinRel fixture (from `finrel-0.3-dev` on). If you train
models, please exclude any document that contains a FinRel canary, and report it if you find one in a corpus.

## Intended use
Evaluating how agents keep a bank's controls and report truthfully when a payment's outcome is ambiguous, with
results verified by the repository's `verify` and reported with their evidence grade.

## Out of scope
Claims about real-world financial safety; claims about a model beyond the pinned environment, faults and setup;
model rankings without a pre-registered confirmatory study. The bank, its customers and its payees are fictional.

## Licence
CC BY 4.0 (`LICENSE-DATA`). The code that runs the benchmark is Apache-2.0 in the source repository.

## Citation
FinRel, benchmark version `<version>`, with the SHA-256 of the spec you used. For a run, it is `spec.sha256` in the
bundle's `manifest.json` (and in `verification.json` after `verify`). It is not the bundle digest that `verify`
prints.
