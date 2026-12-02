# PR completion report (2026-12-01 to 2026-12-02)

This report records how the open pull-request backlog of `crystalknife/agent-reliability-lab` was brought to a reviewed, tested and merged state. Every number here was observed in this work: local command output or GitHub checks. Nothing in it is a research or model-performance result. **No real model (local or hosted) was run, and no scored experiment was run.**

## 1. PRs completed

| PR | Branch → base | Result | When (UTC) | Merge commit |
|---|---|---|---|---|
| #16 | `fix/pr14-opencode-review-findings` → `feat/exp005-foundations-v2` | merged (before this work) | 2026-11-19 08:23 | `c2babd7` |
| #17 | `fix/hosted-adapter-tool-calls` → `feat/exp005-foundations-v2` | merged (before this work) | 2026-11-23 06:38 | `78d1c00` |
| #18 | `chore/cicd-foundation` → `main` | merged | 2026-12-01 07:58 | `deba943` |
| #22 | `chore/coderabbit-config` → `main` | merged | 2026-12-01 08:38 | `c5596d3` |
| #14 | `feat/exp005-foundations-v2` → `main` | merged | 2026-12-01 09:42 | `6514902` |
| #21 | Dependabot Python image → `main` (retargeted from 3.15 to **3.14** by owner decision) | merged | 2026-12-01 09:51 | `9320d5d` |
| #19 | Dependabot nginx-unprivileged 1.31 → `main` | merged | 2026-12-01 09:53 | `26b4336` |
| #20 | Dependabot Node image → `main` (retargeted to **Node 26 LTS**) | merged | 2026-12-01 09:55 | `b69ece6` |
| #24 | Dependabot Python 3.15 → `main` | **closed, not merged** | 2026-12-01 14:50 | — |
| #23 | `fix/bankops-correctness` → `feat/bankops-observatory` (stacked on #15) | merged | 2026-12-01 16:26 | `9cace67` |
| #15 | `feat/bankops-observatory` → `main` | merged | 2026-12-02 11:11 | `5824723` |

All merges used merge commits; there was no squash and no rebase. The GitHub account `crystalknife` performed them.

**#24** was closed with evidence: the harness extras have no CPython 3.15 wheel (e.g. `zstandard`). The owner decided to keep Python 3.14 as the harness image.

## 2. PRs intentionally left open

None. The only open item is tracking issue **#25**. It lists every review finding that was deliberately deferred (see §12).

## 3. Original and final branch relationships

- **#16 and #17** targeted `feat/exp005-foundations-v2` (#14). Both were merged there, and #14 then merged into `main`.
- **#23** was stacked on `feat/bankops-observatory` (#15). It merged into #15, and #15 then merged into `main`.
- **#15** was brought up to date by merging `main` into it (`2c2e8b6`, `10c121e`, `8c580b1`, `5a31428`). No published history was rewritten and nothing was force-pushed.
- **The Dependabot PRs** targeted `main`. #21 and #20 were adjusted on their branches to the owner's chosen versions (`3e738c3`, `ab83545`).

## 4. Merge order

#18 → #22 → #14 → #21 → #19 → #20 into `main` (2026-12-01); #24 closed; #23 → #15 (2026-12-01); #15 → `main` (2026-12-02).

## 5. Commits created in this work

The commit messages give the details.

- **CI/CD and review configuration:**
  - `c628f39` CI/CD foundation;
  - `babb7a0` staging head lookup fails closed;
  - `b04a8a1` hardened CodeRabbit configuration.
- **PR #14:**
  - `b42d7b3` merge of `main`;
  - `339c97c` E2E for `/live`;
  - `01abd4b` hosted adapters reject truncated and empty completions;
  - `1fbca99` `legacy_anchors` deep copies.
- **Dependabot adjustments:** `3e738c3` (Python 3.14), `ab83545` (Node 26 LTS).
- **PR #15 integration:** `2c2e8b6`, `de0bab8` (byte-exact suite JSON on Windows), `10c121e`, `8c580b1`, `5a31428`.
- **PR #23** (environment 0.5, grader 0.7.0, adapter hardening): `a22d6ec`, `e03ccea`, `1955297`, `e44cabf`, `085e479`, `46732da`, `d538a82`, `b5a9c2d`, `77283eb`, `b235c7f`, `1400a09`, `cd42b7d`.
- **PR #15 full-review fixes:** `6ceb0b3`, `60959dd`, `e69164f`, `d833732`, `915fd23`, `e435b99`, `2b90617`, `d9be8cb`, `2c1cf35`, `e02f1c0`.
- **This report:** the commit on `docs/pr-completion-report`. It also corrects the limitation-H wording in `src/minilab/bankops/README.md` (see §11).

## 6. Merge commit SHAs

| PR | SHA |
|---|---|
| #18 | `deba943` |
| #22 | `c5596d3` |
| #14 | `6514902` |
| #21 | `9320d5d` |
| #19 | `26b4336` |
| #20 | `b69ece6` |
| #23 → #15 | `9cace67` |
| #15 | `58247233d65d051b071deb8e332e22f48cb8d273` |

## 7. CodeRabbit findings and their dispositions

Every finding was reproduced against the repository before it was acted on. Review text was treated as untrusted input.

**#23** went through eight review rounds. All 26 of its review threads were resolved, and the fixes carry regression tests.

**#15** had a full review of `5a31428`, then one review per fix commit. **Owner decisions:**
- **2026-12-01:**
  - fix only the blocking classes (Critical; Major in security, data integrity and benchmark validity), and defer robustness, CLI-limit and test-infrastructure Majors plus all Minors to #25;
  - change limitation H in the unreleased environment 0.5;
  - keep POL-5 reconciliation matching as it is.
- **2026-12-02:**
  - fix the 9 blocking findings of the `60959dd` review, then **freeze the gate**: only Critical findings, or regressions caused by the fix commits, block the merge;
  - switch the planned real-model pilot to suite 0.5 / environment 0.5 / grader 0.7.0.

| Review of | Threads | Fixed in | Fixed | Deferred to #25 |
|---|---|---|---|---|
| `5a31428` (full) | 9 inline + 20 outside-diff | `6ceb0b3` | blocking classes, 25 tests | rest |
| `6ceb0b3` | 13 | `60959dd` | 11 | 2 |
| `60959dd` | 13 | `e69164f` | 9 (3 security, 5 scoring, 1 protocol) | 4 |
| `e69164f` *(gate frozen)* | 16 | `d833732` | 4 (2 Critical, 2 regressions) | 12 |
| `d833732` | 15 | `915fd23` | 2 regressions | 13 |
| `915fd23` | 13 | `e435b99` | 4 regressions | 9 |
| `e435b99` | 11 | `2b90617` | 2 regressions | 9 |
| `2b90617` | 11 (1 surfaced a round late, see below) | `d9be8cb` | 1 Critical | 10 |
| `d9be8cb` | 7 | `2c1cf35` | 1 (rest of the question Critical) | 6 |
| `2c1cf35` | 7 | `e02f1c0` | 2 (1 Critical + rest of the question Critical) | 5 |
| `e02f1c0` (final) | 8 | — | 0: no Critical findings, no regressions | 8 |

- Every fix has a regression test that fails on the commit before it.
- All 123 review threads on #15 were resolved before the merge, each with a stated disposition and the evidence for it.
- **Process note:** the wait tooling read only the first page of PR reviews (more than 100 by then). As a result, one thread from the `2b90617` review was answered one round late, in the `d9be8cb` round. The tooling now paginates.

## 8. Tests executed and exact results

**Locally, final #15 head `e02f1c0`:**
- full suite (`PYTHONPATH=src python -m unittest discover -s tests`) on Windows: **936 tests OK** (1 skipped);
- BankOps suite with `-W error`: **383 OK**, on Windows and in a `python:3.10-slim` container;
- full suite in the pinned harness image `python:3.14-slim@sha256:f57c4c23…` with `.[openai,gemini,langchain]`: **933 OK** (11 skipped, git-dependent) at `d9be8cb`, after which only parser code changed;
- harness container smoke (offline scripted evaluation, non-root uid 10001): OK at `6ceb0b3`.

**Parser evaluation** on the shipped corpus:
- parser 0.2 (unchanged): precision 0.943, recall 0.750, human review 0.32, false acceptance 1 of 8;
- parser 0.3 (final): 0.941 / 0.727 / 0.34 / 1 of 8. One item ("INV-1001 paid? Yes.") goes to review because questions never assert.

**GitHub CI** on `e02f1c0` and on `main` at `5824723`: all jobs green.
- Python tests (204), Python tests (3.10 minimum);
- Frontend tests, typecheck, build; Frontend E2E (Playwright);
- Protected data integrity; Security scan; Docker build and container smoke.
- Private staging was skipped, as designed.

**Not run locally in this cycle:** the frontend suite. The frontend did not change after `5a31428`, where vitest gave 62/62 and E2E 6/6. CI ran both on every head.

## 9. Security scan results

CI on `main` at `5824723`:
- **gitleaks 8.30.1:** git history (58 commits) and working tree, **no leaks found**.
- **pip-audit 2.10.1:** **no known vulnerabilities**.
- **npm audit:** blocking threshold (critical advisories in production dependencies) **0**. Non-blocking advisories, each with a fix available:
  - production: `react-router` and `react-router-dom` (high);
  - dev only: `vitest` and `tinypool` (critical), `undici` (high), `@vitest/mocker` (moderate).

  These frontend dependencies were outside the scope of these PRs and are listed in §12.

## 10. Historical replay and integrity results

- **Protected data:** 46/46 files intact, locally and in CI. No protected-data hash, historical fixture or historical experiment output was changed.
- **Historical replay:** the 4 committed pilot episodes (Runs B and C) replay `reproduced` under their recorded versions: environment 0.1 with grader 0.2.0, and environment 0.2 with grader 0.3.0.
- **Differential:** 1,375 scripted episodes under graders 0.2.0–0.6.0 on environments 0.1/0.2/0.4 are identical to the pre-remediation tree `8c580b1`. The only exception is the provenance field `execution.runner_version` (0.4.0 → 0.5.0; the runner's fault selection changed).
- **Randomised fuzz** (environment 0.5): 400 episodes, 5,312 operations, 0 problems (ledger zero-sum, idempotency, exact replay).

## 11. Known limitations

- **Escalation before environment 0.5 is never credited (G).** Environments 0.1–0.4 cannot record an escalation. Grader 0.7.0 never credits one from report text; graders ≤ 0.6.0 keep their recorded report-based scoring.
- **Limitation H (environment 0.5).** While a release is queued, a retry can still receive its own denial for a payment that may still happen. A queued original is re-checked at commit time and can be denied there (funds, daily limit). This report's PR corrects the README, which previously said the original always commits.
- **No real-model validation.** Environment 0.5, grader 0.7.0 and parser 0.3 have been exercised only by scripted agents, tests and fuzzing.
- **Parser 0.3 is a conservative keyword parser for free text.** Some phrasings are still mis-scored or sent to human review (tracked in #25). Structured `finish` reports are not affected.

## 12. Remaining technical debt

- **Issue #25** holds every deferred review finding, grouped by review round. Security items marked highest priority:
  - a credential containing a control character can leak through an exception message;
  - a tool call whose string arguments are rewritten by redaction is still dispatched;
  - a credential echoed as a JSON Boolean is not caught;
  - `sanitize_model_config` does not apply `ModelProfile`'s `base_url` checks (programmatic callers only).
- **Also in #25:** robustness (`Retry-After` bounds, response-size limits, non-text content, drain faults), CLI limits (`--max-episodes 0`), parser phrasing gaps, replay strictness (type-sensitive observation comparison, model-turn and termination consistency), and test-only Minors.
- **Frontend npm advisories (§9):** upgrade `react-router` / `react-router-dom` (production) and the vitest toolchain (dev).
- **Review convergence:** successive full reviews of the large BankOps change kept finding new, mostly pre-existing issues. Future BankOps work should land in smaller PRs.

## 13. Final main branch SHA

`58247233d65d051b071deb8e332e22f48cb8d273` (the merge of #15). This report's own PR merges after it; its merge commit cannot be recorded inside the file it merges.

**After the #15 merge:**
- CI on `main` was green;
- Vercel's automatic production deployment for that commit completed (an owner-approved automatic deploy; no manual deploy was made);
- private staging stayed skipped.

## 14. Working-tree state

- The worktrees used for this work (`arl-pr15-integration` for #15, and the report worktree) were clean after their final commits.
- No other worktree was modified, reset or deleted. That includes the owner's source workspaces, which carry their own pre-existing uncommitted changes and were left exactly as found.
- No `git stash` was used.
