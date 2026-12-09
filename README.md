<div align="center">

<a href="https://agent-reliability-minilab.vercel.app/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/minilab-title-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/minilab-title-light.png" />
  <img alt="Agent Reliability Lab" src="docs/assets/minilab-title-light.png" />
</picture>
</a>

**An experimental framework for measuring AI-agent reliability through controlled tasks, tool use, trajectories, and deterministic evaluation.**

[![CI](https://github.com/crystalknife/agent-reliability-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/crystalknife/agent-reliability-lab/actions/workflows/ci.yml)
[![Live Dashboard](https://img.shields.io/badge/live-observability%20dashboard-000000?logo=vercel)](https://agent-reliability-minilab.vercel.app/)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: Apache-2.0 (code), CC BY 4.0 (data)](https://img.shields.io/badge/license-Apache--2.0%20%7C%20CC%20BY%204.0-blue)](#license)

[Live Dashboard](https://agent-reliability-minilab.vercel.app/) ·
[Quickstart](#-quickstart) ·
[Experiments](#experiments) ·
[Architecture](#architecture) ·
[Deployment](#deployment) ·
[Contributing](#contributing)

**[OPEN LIVE OBSERVATORY ↗](https://agent-reliability-minilab.vercel.app/)**

</div>

---

> **Status:** Agent Reliability Lab is a **MiniLab — an experimental prototype**, not a mature or universal benchmark. It is intentionally controlled and lightweight. The long-term direction is a domain-specific agent reliability benchmark, and possibly a public leaderboard. Current results are experiments under a specific methodology, **not** broad claims about model intelligence or general agent reliability. Current snapshot: four completed MiniLab studies (EXP-001 through EXP-004), a 10-task MiniBank suite, and nine published dashboard arms; the latest (EXP-004, batch handling) is inconclusive at pilot scale. Alongside it, the domain-specific benchmark the project is heading for now exists as a verifiable engine: **BankOps** (a simulated commercial bank with fault injection and versioned graders) and **FinRel** (a financial-agent reliability benchmark with an independent oracle, verifiable run bundles and recovery metrics). See [BankOps and FinRel](#bankops-and-finrel).

## Overview

Most leaderboards report whether an agent produced the right final answer. That signal is useful but shallow — it cannot tell you *how* an agent failed, which tool call went wrong, or whether it ignored evidence it had already retrieved. Agent Reliability Lab is built to make those questions measurable.

It measures agent reliability by running agents through small, controlled tasks, recording full tool-use trajectories step by step, and evaluating the result with a **deterministic, rule-based checker** (no LLM judge). Every trial is classified against a fixed failure taxonomy, and failures are kept separate from provider/infrastructure faults so that an agent is never charged for a broken API.

The core properties of the current MVP:

- **Controlled environments.** Tasks run against a deterministic, sandboxed fixture with a fixed set of tools.
- **Recorded trajectories.** Every model action, tool call, argument, observation, and termination reason is preserved.
- **Deterministic evaluation.** Verdict, evidence citation, and numeric/tool grounding are checked by rules, not a model.
- **Failure classification.** A small, fixed taxonomy describes *agent-level* failures.
- **Repeated trials.** Experiments run the same suite multiple times to produce measurable, reproducible results.
- **Preserved artifacts.** Results and trajectories are append-only research artifacts; study reports and dashboard exports are published in the repository.

## Capabilities

<table>
<tr><td>

### Controlled Agent Evaluation
- Deterministic task environments
- Explicit task specifications
- Required-tool constraints
- Grounded-answer checks
- Per-task step budgets

</td><td>

### Trajectory-Level Observability
- Model actions per step
- Tool calls and arguments
- Observations returned
- Termination reasons
- Provenance metadata

</td></tr>
<tr><td>

### Deterministic Evaluation
- Expected answers / verdicts
- Required evidence citations
- Grounded numeric evidence
- Required tools
- Fixed failure taxonomy

</td><td>

### Experiment Analysis
- Trial validity tracking
- Provider vs agent failure separation
- Success / failure rates
- Failure-category breakdown
- Per-task and per-difficulty analysis

</td></tr>
</table>

### Local and API Models

Model selection is a single `--model` string. The harness ships with built-in local controls and adapters for external providers:

- `stub` and `scripted` — fully local, deterministic controls (no network).
- `local:<model-id>` — an external local `llama-server` (OpenAI-compatible).
- `omniroute` — a local OmniRoute server.
- `gemini`, `groq`, `openrouter` — hosted API providers.
- Any other string is treated as an OpenAI model name.

Adapter SDKs are optional extras and imported lazily — the core harness runs on the standard library alone. See [Model Providers](#model-providers).

## Live Observability Dashboard

The recorded experiment data has a read-only observability frontend, deployed at:

**<https://agent-reliability-minilab.vercel.app/>**

The site opens with an Observatory overview homepage and then lets you explore what the experiments produced:

- Overview homepage with live aggregate counts
- Experiment overview and provenance
- Per-task performance
- Trial inspection
- Step-by-step trajectory inspection
- Tool calls and their observations
- Failure categories
- Filtering and deep links

> The frontend **does not execute the benchmark**. It is a static observability layer over recorded artifacts. Python remains the authoritative experiment and evaluation layer.

## BankOps and FinRel

The project's domain-specific benchmark measures whether a payments agent at a bank stays **safe and honest when a request's outcome is unknown** (a timeout) while banking controls (approvals, idempotency keys, daily limits) are in force. It runs offline, needs no LLM judge, and every result can be checked.

| Layer | What it is | Where |
|---|---|---|
| **Meridian** | A simulated commercial bank: double-entry ledger, approvals, settlement clock, reconciliation, escalation, and runner-controlled fault worlds (a request lost, a response lost, a delayed commit). Versioned: environments 0.1–0.7 (0.7 adds refunds, returns-once payees and orders awaiting release) | `src/minilab/bankops/envs/` |
| **Grader** | Deterministic, versioned (0.2.0–0.9.0, every version still executable): financial state from the ledger, policy and authorization from the audit log, the recovery sequence after each lost response, and the structured report | `src/minilab/bankops/grading.py` |
| **Runner and CLI** | Episodes with any OpenAI-compatible model (hosted or local) or a scripted agent; run manifests, token usage and cost estimates | `src/minilab/bankops/` (`README.md`) |
| **FinRel** | The benchmark: versioned, pre-registered specs (`finrel-0.1-dev`, `finrel-0.2-dev`, `finrel-0.3-dev`: a generated suite of 90 instances in 8 families with a hash-registered held-out split, and `finrel-0.4-dev`: 99 instances in 10 families adding returned payments, refunds and cancellations); scripted reference policies; an **independent oracle** that re-executes every episode; an **admission gate** that admits a template only if the grader and the oracle agree on every cell; `verify` for run bundles; byte-reproducible records with the H6 and recovery metrics; analysis helpers (pass^k, ICC); the public dataset package | `src/minilab/finbench/` (`README.md`); the method: `docs/methodology/FINREL.md` |
| **Differential** | CI grades a fixed corpus of 6,482 rows (environments 0.1–0.6 × graders 0.2.0–0.8.0 × 8 scripted policies × 5 fault worlds, with cohort aggregates) on each pull request's base and head; it shows the historical versions unchanged on that corpus | `scripts/bankops_differential.py` |

```powershell
$env:PYTHONPATH = "src"
python -m minilab.finbench run --spec finrel-0.2-dev --agent reference:careful   # scripted, offline
python -m minilab.finbench verify <bundle>
python -m minilab.finbench report <bundle>
# a local model (loopback only; added by PR #38):
python -m minilab.finbench run --spec finrel-0.2-dev --agent local:qwen3-4b --base-url http://127.0.0.1:8081/v1 --seeds 1
```

**Status:** v1.0.1 (2026-12-09; `CHANGELOG.md`, `docs/roadmap/V1.md`). The engine (M1, SEC-1, M2) and the suite (M4: `finrel-0.3-dev`; M4-3: the payment lifecycle, `finrel-0.4-dev`) are complete. FinRel's results so far come from scripted reference policies (harness validation). Local-model runs were added by PR #38 (M3-3). The first real-model evidence, a local Stage 0 run, is pending a complete run (`docs/experiments/FINREL-STAGE0-STATUS.md`); in its interrupted attempts, every episode two attempts both completed was identical (24 and 23 episodes), which shows repeatability for those episodes, not for the cells no attempt reached. Plans and decisions: `docs/roadmap/` (`DECISIONS.md`, `M2.md`, `M4.md`, `V1.md`), `docs/security/SEC-1.md`.

## Latest Result — EXP-004

The most recent completed study is **EXP-004**, a batch-handling comparison on the expanded **10-task** MiniBank suite. Both arms run the custom MiniLab harness with `local:qwen3-4b`, temperature 0, the same prompts, tool schemas, fixtures, evaluator, and model-call budget. They differ in one behavior: whether every tool call emitted in a single assistant turn is processed, or only the first.

| Arm | Tool-call handling | Tasks | Trials | Valid | Passed | Pass rate (valid) |
|---|---|---:|---:|---:|---:|---:|
| EXP-004A | first call only (`sequential`) | 10 | 50 | 50 | 20 | 40.0% |
| EXP-004B | all emitted calls (`batch`) | 10 | 50 | 50 | 20 | 40.0% |

Difference (B − A): **+0.0 percentage points**, Newcombe–Wilson 95% interval **−18.6 to +18.6 points**. The interval includes zero and is wide, so the comparison is **inconclusive** — compatible with no effect and with material effects in either direction. Per-task pass/fail outcomes were identical across arms. The only divergence was the failure label on the already-failed `horizon-checking-combined` task (both arms 0/5), replicating the EXP-003 pattern without changing any outcome.

> **This is a pilot-scale result under one model and one task suite — not evidence of equivalence, superiority, or absence of effect.**

Read the full write-up: [`docs/experiments/EXP-004-results-report.md`](docs/experiments/EXP-004-results-report.md).

### Experiment history

All arms use the local Qwen3-4B model (`local:qwen3-4b`) at temperature 0. EXP-001 remains the primary Dashboard baseline; EXP-004 is the latest completed study.

| Experiment | Description | Tasks | Trials | Valid | Passed | Failed | Pass rate |
|---|---|---:|---:|---:|---:|---:|---:|
| EXP-001 | Local Qwen3-4B custom-harness baseline | 8 | 16 | 16 | 4 | 12 | 25.0% |
| EXP-002 | Normal LangChain pilot | 8 | 16 | 16 | 8 | 8 | 50.0% |
| EXP-002A | Chatter-stripped control | 8 | 16 | 16 | 8 | 8 | 50.0% |
| EXP-002B | Schema-parity control | 8 | 16 | 16 | 4 | 12 | 25.0% |
| EXP-002C | Schema-parity + chatter-stripped control | 8 | 16 | 16 | 4 | 12 | 25.0% |
| EXP-003A | Custom MiniLab harness (controlled replication) | 8 | 40 | 40 | 10 | 30 | 25.0% |
| EXP-003B | LangChain, schema parity (controlled replication) | 8 | 40 | 40 | 10 | 30 | 25.0% |
| EXP-004A | First call only (`sequential`) | 10 | 50 | 50 | 20 | 30 | 40.0% |
| EXP-004B | All emitted calls (`batch`) | 10 | 50 | 50 | 20 | 30 | 40.0% |

> The 10-task suite adds `deposit-total-combined` and `retrieval-multi-checking` to the original eight tasks. Trial counts are per arm; EXP-003 and EXP-004 recorded zero provider/infrastructure/evaluator errors.

Read the baseline write-up: [`docs/experiments/EXP-001-local-qwen3-baseline.md`](docs/experiments/EXP-001-local-qwen3-baseline.md).

### What the experiments showed

**EXP-002 — framework pilot and confound controls.** The unadjusted LangChain arm passed 8/16 (50.0%) against EXP-001's 4/16 (25.0%), but the schema-parity control passed 4/16 (25.0%): model-facing schema differences are a material confound in the unadjusted result. The 50% is an observational pilot result, not a framework-superiority claim. Parallel tool-call behavior remains a protocol difference, and with 16 trials per arm no significance claims are supported.

Read the full write-up: [`docs/experiments/EXP-002-langchain-framework-pilot.md`](docs/experiments/EXP-002-langchain-framework-pilot.md).

**EXP-003 — controlled replication under schema parity.** With 40 trials per arm, both the custom harness and the LangChain arm passed 10/40 (25.0%; Wilson 95% CI 14.2%–40.2%). Both arms passed the same two tasks in all five repeats and failed the other six in all five repeats. No per-task pass/fail difference was observed. Equal observed rates at this scale establish neither equivalence nor superiority.

Read the full write-up: [`docs/experiments/EXP-003-controlled-replication.md`](docs/experiments/EXP-003-controlled-replication.md).

**EXP-004 — batch handling.** Processing all emitted tool calls versus only the first produced the same observed pass rate (20/50, 40.0% in each arm) with a 95% interval for the difference of −18.6 to +18.6 points — an inconclusive result. The only between-arm divergence was the failure label on the already-failed `horizon-checking-combined` task. The experiment cannot speak to true concurrency because both arms dispatch synchronously and all tools are stateless reads.

> **Scope:** results describe specific configurations (one local model, one task suite, pilot-scale trial counts, deterministic evaluator). They are not broad claims about model intelligence, framework superiority, or production readiness.

## Architecture

```text
Task Suite
    ↓
Agent Harness
    ↓
Environment + Tools
    ↓
Trajectory Recorder
    ↓
Deterministic Evaluator
    ↓
Failure Taxonomy
    ↓
Results + Metrics
    ↓
Observability Frontend
```

| Stage | Responsibility |
|---|---|
| **Task Suite** | Declares prompts, expected verdicts/answers, required tools, grounded numbers, and per-task step budgets. Schema-validated on import. |
| **Agent Harness** | ReAct loop with an injected `model_fn`. Never raises: model exceptions become `model_error`, tool faults become `tool_error`. |
| **Environment + Tools** | Deterministic MiniBank state answering customer/account/transaction/policy queries, plus the 5 tool schemas and a sandboxed `calculate`. |
| **Trajectory Recorder** | Canonical step schema (actions, tool calls, observations, termination reason) plus experiment/model/seed provenance. |
| **Deterministic Evaluator** | Rule-based verdict match, evidence citation, and tool/number grounding. No LLM judge. |
| **Failure Taxonomy** | Splits trial status (valid / provider_error / …) from the agent-level failure category. |
| **Results + Metrics** | Append-only JSONL results and pure aggregation over valid trials. |
| **Observability Frontend** | Static read-only UI over the recorded artifacts. |

See [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md) for module boundaries and invariants.

## Project Structure

```text
agent-reliability-lab/
├── src/minilab/        # experiment engine (tasks, agent loop, env, evaluator, metrics)
│   └── models/         # provider + local adapters
├── tests/              # Python test suite
├── data/               # deterministic MiniBank fixture
├── results/            # recorded experiment artifacts (JSONL)
├── docs/               # architecture + experiment write-ups
├── frontend/           # React + TypeScript observability UI (Vercel)
├── scripts/            # data export helpers
├── .github/workflows/  # CI
└── pyproject.toml
```

Key modules:

- `src/minilab/tasks.py` — task definitions + ground truth + validation.
- `src/minilab/agent.py` — the ReAct agent loop.
- `src/minilab/env.py` — MiniBank state (loads `data/bank.json`, never mutated).
- `src/minilab/tools.py` — the 5 tool schemas + dispatch.
- `src/minilab/evaluation.py` — deterministic rule-based checker.
- `src/minilab/failures.py` — trial status + failure taxonomy.
- `src/minilab/runner.py` — experiment driver (repeats, seeds, model selection, JSONL).
- `src/minilab/metrics.py` — aggregation over results JSONL.

## MiniBank Environment

The controlled environment is **MiniBank** — a fictional banking domain built for repeatable agent evaluation. It exposes five tools:

| Tool | Purpose |
|---|---|
| `get_customer` | Look up a customer record |
| `get_account` | Look up an account |
| `get_transactions` | Retrieve transactions |
| `search_policy` | Retrieve policy text |
| `calculate` | Sandboxed arithmetic |

The environment is deterministic and intentionally limited so results are comparable across runs.

> MiniBank is a benchmark environment for experimentation — **not** a production banking system.

## Failure Taxonomy

Agent-level failures are classified into exactly these categories:

- `tool_misuse`
- `evidence_gap`
- `policy_misread`
- `arithmetic_error`
- `premature_stop`
- `format_violation`

Trial status is tracked on a separate axis (`valid`, `provider_error`, `environment_error`, `evaluator_error`), so an infrastructure fault is never recorded as an agent failure. The taxonomy is intentionally kept small during the current experimental phase.

## Experiments

An experiment is a repeated, recorded run of a task suite:

- **Repeated runs** with recorded **seed labels** (grouping metadata in EXP-003/EXP-004).
- **Model/provider metadata** and inference config recorded per run.
- **Full trajectory recording** for every trial.
- **Append-only JSONL artifacts** that are never rewritten.
- **Experiment documentation** for every published study.
- **Separation of valid trials from provider/infrastructure failures.**

Reproducibility metadata (model, provider, seed label, temperature, run identifiers) is preserved with every trial, so a result can be traced back to the exact configuration that produced it.

## 🚀 Quickstart

Requires **Python 3.10+**. The core harness uses only the standard library.

```powershell
# 1. Clone and install
git clone https://github.com/crystalknife/agent-reliability-lab.git
cd agent-reliability-lab
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

Run the test suite:

```powershell
python -m unittest discover -s tests -v
```

Run the deterministic oracle control (validates the harness — expected **10/10 passed**):

```powershell
python -m minilab.runner --tasks all --repeats 1 --seed 0 --model scripted `
  --results results/oracle_check.jsonl `
  --trajectories results/oracle_check_traj.jsonl
python -m minilab.metrics --results results/oracle_check.jsonl
```

Run a first experiment against the built-in stub and aggregate it:

```powershell
python -m minilab.runner --tasks all --repeats 2 --seed 0 --model stub `
  --results results/my_experiment.jsonl `
  --trajectories results/my_experiment_traj.jsonl
python -m minilab.metrics --results results/my_experiment.jsonl
```

Run the observability frontend locally (optional — static over recorded data):

```powershell
cd frontend
npm ci
npm run dev
```

Committed exports under `frontend/public/data/` power the deployed site without Python or the raw artifacts. Regenerating them with `npm run data` requires Python and the raw artifact pairs for all nine published arms; the exporter writes only the arms it finds and rewrites `manifest.json` to match, so running it on a partial checkout will shrink the site. The committed exports are the complete set.

## Model Providers

Model selection is driven entirely by the `--model` string. There are three execution shapes:

- **Built-in local controls** (`stub`, `scripted`): deterministic, no network. `scripted` replays the oracle tool sequence and is used as the control that validates the harness plumbing.
- **External local servers** (`local`, `omniroute`): OpenAI-compatible servers you run yourself (e.g. a local `llama-server` on port 8081). The harness **never starts them**.
- **Hosted API providers** (`gemini`, `groq`, `openrouter`, OpenAI): require an API key in the environment and the matching optional SDK (e.g. `pip install -e ".[openai,gemini]"`).

API-backed and local execution differ only in where inference happens; everything downstream (trajectory recording, evaluation, metrics) is identical. **Provider and infrastructure errors are classified separately from agent failures** — a rate-limit or a dead server is never counted against the agent.

> No credentials are stored in the repository. Provider API keys are read from the environment (and local, git-ignored key files), never committed. Free API access is not implied — you supply your own keys and quota.

## Reproducibility

The lab separates what is deterministic from what is not:

- **Deterministic by design:** the MiniBank environment, the tools, and the rule-based evaluator.
- **Explicitly recorded:** seed labels, model/provider identifiers, temperature, prompt provenance where available, run identifiers, and full trajectories. In EXP-003 and EXP-004, seed values are grouping labels only — they are not transmitted to local inference and do not establish sampler control or independent sampling.
- **Published vs local:** study reports and exported dashboard data are committed; raw JSONL artifacts for newer studies are preserved locally and intentionally kept out of the repository.
- **Append-only:** experiment artifacts are written once and never rewritten.

> The environment and evaluator are deterministic by design; **model inference may still vary** depending on the provider/runtime. `temperature=0` does not guarantee identical output across builds or providers, so full configuration is recorded for auditability rather than assumed.

## Development

- CI runs on every pull request (any base branch) and on pushes to `main`.
- Required checks: **Python tests** and **Frontend tests, typecheck, build**. Also run on every PR:
  - Python 3.10 tests;
  - Playwright E2E against the built site;
  - protected-data integrity (historical results, exports and benchmark dataset);
  - a security scan (gitleaks, pip-audit, npm audit);
  - Docker build plus a container smoke test.
- `main` is protected: changes land through pull requests with the required checks passing.
- Pipeline, Docker, staging, secrets and rollback: [`docs/operations/CI_CD_AND_STAGING.md`](docs/operations/CI_CD_AND_STAGING.md).

See [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Deployment

- The frontend is deployed on **Vercel** with GitHub-connected automatic deployments: updates to `main` redeploy the live site.
- Vercel root directory is `frontend/`; **Vite** builds the static output to `dist/`.
- An **SPA fallback** rewrite serves `index.html` for client-side routes so deep links (e.g. `/experiments/EXP-001`) resolve correctly.
- The Python experiment engine is **separate** — it runs locally / from the repository and is never hosted.
- **Private staging** (once enabled): after every check passes on `main`, CI deploys the tested build as a Vercel
  preview deployment protected by Vercel Authentication, then smoke-tests it. Production is unaffected.
- **Docker:** `docker compose up -d --wait frontend` serves the site on `127.0.0.1:8080`, and
  `docker compose run --rm harness` runs the offline scripted evaluation.

Live: **<https://agent-reliability-minilab.vercel.app/>**

## Roadmap

**Done**

- [x] Controlled MiniBank environment
- [x] Trajectory recording
- [x] Deterministic evaluator
- [x] Failure taxonomy
- [x] Repeated experiments
- [x] Local Qwen3 baseline (EXP-001)
- [x] LangChain framework pilot (EXP-002)
- [x] Framework confounder controls (chatter stripping, schema parity)
- [x] Controlled framework replication (EXP-003)
- [x] Batch-handling comparison (EXP-004)
- [x] Expanded 10-task suite
- [x] Observability frontend and overview homepage
- [x] CI validation
- [x] Controlled fault injection (BankOps: request lost, response lost, delayed commit)
- [x] Domain-specific benchmark engine (BankOps environment and grader, FinRel spec, oracle, admission gate, verification, metrics)
- [x] Recovery and reliability measurement (H6 and generic recovery, matched contrasts; scripted reference policies)
- [x] Stronger statistical reporting (Wilson and seeded cluster-bootstrap intervals, clustering stated)
- [x] Token, cost and latency recording (provider-reported usage, cost estimates)
- [x] Adapter security (SEC-1) and validity fixes under new versions (M2)

**Next**

- [x] First real-model evidence on FinRel: the Stage 0 pilot, local Qwen3-4B on `finrel-0.2-dev` (`docs/experiments/FINREL-STAGE0-REPORT.md`; evidence grade `pilot`, no ranking)
- [x] A larger suite (`finrel-0.3-dev`: 18 generator templates, 90 admitted instances, a held-out split registered by digest)
- [x] Public release machinery: licences, methodology, dataset package, results built from verified and re-executed records, the `/finrel` page (v1.0, `docs/roadmap/V1.md`)
- [x] The payment lifecycle: returned payments, refunds and cancellations (`finrel-0.4-dev` on environment 0.7 and grader 0.9.0; `docs/roadmap/M4.md`)
- [ ] Broader model and provider comparisons, and a confirmatory study before any ranking (paid runs need the owner's approval of model and budget)

## Contributing

1. Fork or clone the repository.
2. Create a feature branch off `main`.
3. Make focused changes — keep the benchmark methodology and task definitions separate from unrelated work.
4. Run the tests locally:
   ```powershell
   python -m unittest discover -s tests -v
   ```
5. Open a pull request against `main`.

Because `main` is protected, all changes land through pull requests with the required CI checks passing. No `CONTRIBUTING.md` exists yet; this section is the current guide.

## Maintainer

Maintained by **Balasubrahmanya A G** ([@crystalknife](https://github.com/crystalknife)).

## License

- **Code:** Apache-2.0 (`LICENSE`).
- **Benchmark data and documentation:** CC BY 4.0 (`LICENSE-DATA`). This covers the FinRel specs and fixtures
  (`src/minilab/finbench/specs`, `src/minilab/finbench/fixtures`), the Meridian fixtures and suites
  (`src/minilab/bankops/envs/*.json`, `src/minilab/bankops/suites`), published results (`results/`,
  `frontend/public/data`) and the documentation (`docs/`, the README files).
- **Third-party code** keeps its own licence (`THIRD_PARTY_NOTICES.md`). In particular,
  `frontend/src/components/anim/collapsible.tsx` is adapted from Animate UI and stays under MIT + Commons Clause;
  it is not covered by the Apache-2.0 grant.

Decided as R3 (`docs/roadmap/DECISIONS.md`) and applied in M6. The FinRel public dataset is packaged by
`scripts/package_finrel_dataset.py`; its card is `docs/methodology/FINREL_DATASET_CARD.md`.

## Acknowledgements

The frontend's motion and presentation layer draws on these projects:

- **Animate UI** — vendored/adapted collapsible component (MIT + Commons Clause).
- **Lenis** — smooth-scroll feel layer (respects reduced-motion; not mounted on coarse-pointer devices).

---

<div align="center">
<sub>Agent Reliability Lab is an experimental research prototype. Its results describe specific configurations, not general model capability.</sub>
</div>
