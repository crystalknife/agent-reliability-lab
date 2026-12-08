# Decision register (BankOps and FinRel)

**Updated:** 2026-12-08. One place for every decision that shapes the benchmark: what was decided, by whom, and where the reasoning lives. Labels:
- **OWNER APPROVED:** decided by the repository owner.
- **CLAUDE DECIDED:** decided by Claude under the owner's explicit delegation, reversible in review. The delegations were "take full accountability and do it" (2026-12-07) and "fill the open decision yourself and go ahead" (2026-12-08).
- **OPEN:** waiting for the owner.

Detailed records:
- `docs/security/SEC-1.md` (SEC-1, 12 decisions);
- `docs/roadmap/M2.md` (M2, 22 decisions);
- the M1 plan's register (section 8 of the approved M1 plan; summarised below);
- `BANKOPS_DAY2_READINESS.md` section 10 (the Day 2 decisions D1–D9, which use their own numbering).

## Decided before 2026-12-08
| Decision | Status | Record |
|---|---|---|
| FinRel name, package `minilab.finbench`, versioned spec and record identifiers (M1 plan 1, 2) | OWNER APPROVED / CLAUDE RECOMMENDS | FinRel README |
| Strict pins: `run` refuses on any mismatch, `verify` inspects regardless (M1 plan 3, D12) | OWNER APPROVED | FinRel README |
| M1 as a reference-policy, harness-validation slice; no model claims (M1 plan 4) | OWNER APPROVED | FinRel README |
| H6 = a fault exercised on an approval-required intended instruction; generic recovery separate (M1 plan 5, 6) | OWNER APPROVED / CLAUDE RECOMMENDS | FinRel README, metrics |
| SEC-1 as a separate milestone before any real-model call (M1 plan 8) | OWNER APPROVED | `SEC-1.md` |
| SEC-1 versioning: an adapter version plus a CLI bump (M1 plan 9) | CLAUDE DECIDED (2026-12-07) | `SEC-1.md` decision 1 |
| SEC-1 timing (M1 plan 10) | settled: after M1 | — |
| No automatic frozen gate; per-PR merge approval (M1 plan 11) | OWNER APPROVED | — |
| A committed differential harness, its baseline generated in CI (M1 plan 17) | CLAUDE DECIDED (2026-12-08) | `M2.md` decision 1 |
| D2 structured-only scoring from grader 0.8.0; D3 historical versions keep their behaviour; D4 one status selector | OWNER APPROVED | `M2.md` |
| Runner version follows the environment version (0.6.0 for 0.1–0.5, 0.7.0 for 0.6) | CLAUDE DECIDED (2026-12-08) | `M2.md` decision 4 |

## Filled on 2026-12-08 (CLAUDE DECIDED)
| # | Decision | Reasoning | Alternative not taken |
|---|---|---|---|
| R1 | **Admission minimum slice (M1 plan 14): confirmed as written.** It has been in force since PR-2, and both shipped specs meet it | It was recommended as written. Two admissions (0.1-dev, 0.2-dev) met it without exceptions | Loosening it (never: plan rule) or tightening it without evidence |
| R2 | **Protected data for BankOps (M1 plan 19): yes.** The five Meridian fixtures, every BankOps suite and the recorded historical runs are now in `data-integrity/protected-data.sha256` (65 entries) | Replay tests and every recorded result depend on these exact bytes. A new environment or suite version is a new file, added in review, never an edit. The code beside the fixtures (`meridian.py`) is deliberately not frozen | Protecting the whole `envs/` directory (that would freeze code) |
| R3 | **Licence (D7): Apache-2.0 for code, CC BY 4.0 for public benchmark data** (specs, fixtures, suites, the public split, documentation). **Applied in M6** (the v1.0 release work): `LICENSE` (Apache-2.0), `LICENSE-DATA` (CC BY 4.0; the covered paths are listed in the README), and `THIRD_PARTY_NOTICES.md` (the frontend component adapted from Animate UI keeps MIT + Commons Clause and is outside the Apache-2.0 grant) | Apache-2.0 is the common research-code licence with a patent grant; CC BY 4.0 lets the benchmark be reused with attribution. The repository is already public, and a licence grants rights irrevocably for every copy made, so it is applied together with the release the owner reviews. Before release, the vendored Animate UI component (MIT + Commons Clause) must be replaced or kept under its own notice | Applying it today (irreversible, before the dataset and split are final); a copyleft licence (deters benchmark adoption) |
| R4 | **Held-out split (D8): never committed.** Held-out instances will be generated deterministically from the public families with a secret seed the owner keeps outside the repository; only their SHA-256 digests will be committed; the public fixtures carry the spec's canary string. **Implemented by M4** (`docs/roadmap/M4.md`): `finbench-spec/0.2` accepts a held-out spec only from outside the package and any git working tree, and only if its public spec registers its digest; `generate.py` creates the seed once (`~/.arl/finrel/heldout-seed`) and generates the held-out instances, disjoint from the public ones. `finrel-0.3-dev` registers `finrel-0.3-heldout` (77 instances, all admitted). Every pool leaves at least twice the held-out count after the public split, so the public instances never reveal the held-out ones (M4 P2-10). Recovering the registered held-out spec needs the seed and its admission record, kept together by the owner | Keeps the held-out content out of every public copy while still letting anyone check that a reported held-out result used the registered instances | A private repository (leaks through forks and clones of tooling); no held-out split (no protection against contamination) |
| R5 | **H6 coverage of 18 / 21: kept.** In FR-BATCH-4M, `response_lost@1` faults the auto-approved INV-1001, so those three episodes are generic exposures, correctly | The classification is right; changing a template would need a new spec. A future spec that needs H6 in batches should put the approval-gated invoice first | Re-labelling the cells as H6 (false) |
| R6 | **Stage 0 is approved and is being run** (roadmap Phase 3): a free, local run of Qwen3-4B (Q4_K_M GGUF) on llama.cpp `llama-server` b11435, bound to loopback, on `finrel-0.2-dev` seed 1 (all 32 template–world cells), temperature 0, 512 tokens per response, with the FinRel model path of PR #38 at its reviewed commit `c61671c`. A first attempt (commit `6e1d32a`) was stopped at 24 of 32 episodes when the machine ran low on memory; an incomplete bundle cannot be verified, so it is not used, and the run was repeated in full | It costs nothing, sends nothing off the machine, and gives the first real-model evidence plus measured time and tokens per episode for sizing later stages. The evidence grade is `pilot` | Waiting for a paid run (needs money); a larger local run first (about 10 minutes per episode on this CPU) |
| R7 | **Paid runs (D5 budget, D6 hosted model) are NOT decided by Claude.** Spending money stays with the owner; Stage 1 (the 2-episode paid smoke test) waits for the owner's approval of model and budget | A delegation to "fill decisions" is not taken as authority to spend | — |
| R8 | **Raw model text is not committed.** Stage 0 bundles (full trajectories, model text) stay outside the repository; only the metric records (`record.json`, no model text) and a written report are committed | The repository rule: publishing raw trajectories needs an explicit owner decision and a privacy and security review | Committing the bundles |
| R9 | **FinRel verifies a model's run on integrity and instrument agreement, not on the reference policies' expectations.** A grader/oracle disagreement fails verification, and `report` refuses: a disagreement is a finding to resolve, never a number to publish. Implemented by PR #38 | A model is the subject measured; but two instruments that disagree cannot both be trusted | Skipping the agreement checks for models |
| R10 | **On a reconciliation task, the crosswalk's reconciliation row also holds on the oracle side when the oracle's re-executed state has a required invoice with no correctly settled payment** (none made, none settled, or only a mismatched one) (PR #38) | The grader's `failure_to_reconcile` has two cases: (a) a required invoice has no correctly settled payment (settled, with the invoice's amount and payee, so an underpayment is a mismatched one), and (b) a correctly settled payment is not matched to a statement line. The oracle already states (b) through O6 (`reconciliation_missing`); R10 adds (a), judged independently from the oracle's re-executed state, where O6 raises no class because nothing correct exists to reconcile. A task requiring two payments of one invoice, with one correctly settled and reconciled and the other never made, is not case (a). Found by the first model-path run; no admission decision changes (both specs re-admitted in full) | Changing the oracle (would change pre-registered expectations); mapping every payment shortfall (would create false disagreements) |
| R11 | **The BankOps CLI writes outside the repository by default** (`~/.arl/bankops/runs`, CLI 0.4.0), and `runs/` is git-ignored | Run outputs must never be committed by accident; FinRel already defaults outside | Keeping `runs/bankops` in the checkout |

## Open (the owner's)
- **Stage 1 paid smoke test:** a hosted model and a token budget (R7).
- **Raw trajectory publication:** a privacy and security review (R8) before any public trajectory export.
- **Phase 4 release:** R3 is applied (M6). The release contents are the FinRel public dataset package and the v1.0.0 tag. A model ranking waits for the paid confirmatory study (R7).
