# MiniLab: the controlled-experiment harness

MiniLab is the harness Agent Reliability Lab started with: a small, deterministic banking question-answering
environment (MiniBank), a ReAct agent loop, full trajectory recording, a rule-based evaluator and a fixed failure
taxonomy. Its four studies (EXP-001 to EXP-004) are reported in [`experiments/`](experiments/), and their trials are
browsable on the [live observatory](https://agent-reliability-minilab.vercel.app/). The FinRel benchmark is described
in [`methodology/FINREL.md`](methodology/FINREL.md).

> MiniLab results describe specific configurations (one local model, one task suite, pilot-scale trial counts,
> deterministic evaluator). They are not broad claims about model intelligence, framework superiority or production
> readiness.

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

See [`architecture/ARCHITECTURE.md`](architecture/ARCHITECTURE.md) for module boundaries and invariants.

## Quickstart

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
