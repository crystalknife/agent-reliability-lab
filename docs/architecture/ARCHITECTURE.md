# Architecture

The repository holds three layers. **MiniLab** (below) is the original controlled agent-reliability prototype
(EXP-001 to EXP-004). **BankOps** and **FinRel** are the domain-specific financial-agent benchmark built on it.
**`minilab.live`** records live runs of MiniLab and FinRel: a private dashboard on the maintainer's machine
(`docs/live-dashboard.md`), and a publisher that shows chosen runs on the website (`docs/deployment/PUBLIC_API.md`).

# MiniLab Architecture

Pipeline:

```
Task Suite → Agent Harness → MiniBank Environment / Tools → Trajectory Recorder
    → Deterministic Evaluator → Failure Taxonomy → Metrics → Results
                                                      (future: frontend/leaderboard)
```

## Module boundaries

- `env.py` — owns MiniBank state. Loads `data/bank.json` (never mutated),
  answers customer/account/transaction/policy queries. No agency, no tools.
- `tools.py` — the 5 tool schemas (`get_customer`, `get_account`,
  `get_transactions`, `search_policy`, `calculate`) plus `dispatch`, the
  single tool-execution entry point, and the system prompt renderer.
- `tasks.py` — task definitions + ground truth + validation. Each task
  declares its prompt, verdict/answer expectations, required tools, grounded
  numbers, per-task `max_steps` budget, and optional `support` /
  `expected_answer` gates. Schema-validated on import.
- `agent.py` — the ReAct loop. Takes an injected `model_fn`, runs at most
  `max_steps` turns, never raises: model exceptions become `model_error`,
  dispatch faults become `tool_error`. Returns a `Trajectory`.
- `trajectory.py` — canonical schema (`task_id`, `steps`, `final_answer`,
  `termination_reason`) plus provenance (experiment/model/seed/config).
  The evaluator reads canonical fields only; `raw_history` is debug context.
- `evaluation.py` — deterministic rule-based checker, no LLM judge. Verdict
  match, evidence citation, tool/number grounding, and optional
  domain-support checks (currently waiver-only, per-task opt-in).
- `failures.py` — two independent axes: trial status (`valid`,
  `provider_error`, `environment_error`, `evaluator_error`) and the agent
  taxonomy (`tool_misuse`, `evidence_gap`, `policy_misread`,
  `arithmetic_error`, `premature_stop`, `format_violation`). Provider faults
  are never charged to the agent.
- `runner.py` — experiment driver: repeats, seeds, model selection
  (`stub` / `scripted` / provider adapters), config recording, JSONL
  storage. Also holds the `scripted` oracle sequences used as a
  deterministic control.
- `metrics.py` — pure aggregation over results JSONL. Reports total/valid
  trials, provider errors, agent reliability over valid trials only, and
  by-task / by-difficulty breakdowns.
- `models/` — provider adapters (`openai`, `gemini`, `groq`, `openrouter`,
  `omniroute`, `local`). Each exposes `make_*_model` returning a `model_fn`.
  External services/servers stay external; adapters never start them.

## Key invariants

- Per-task `max_steps` is the single interaction-budget authority; no global
  override exists.
- Trajectory files are append-only and never rewritten.
- `results/` holds research artifacts; providers' credentials never enter
  the repo (see `API_KEYS/`, which is git-ignored and unpublished).
- Anything the evaluator needs from a task must be declared on the task;
  domain logic gated by explicit opt-in, never by observation accident.

# BankOps and FinRel Architecture

```
FinRel spec (versioned, pre-registered, protected)          Meridian bank (minilab.bankops.envs.meridian)
  templates x worlds x seeds x policies ─────────────────►   ledger, approvals, settlement, fault worlds
        │                                                          ▲            │ audit log, ledger, state
        ▼                                                          │            ▼
  finbench.run ── runner.run_episode(model_fn) ─── agent: scripted reference policy | local model (PR #38)
        │                       │
        │                       └─► grading.grade_episode (versioned grader) ─► graded episode
        ▼
  run bundle: manifest.json, episodes.jsonl, summary.json
        │
        ├─► finbench.verify: structure, pins, replay, oracle re-execution, grader/oracle agreement ─► verdict
        └─► finbench.report: oracle facts ─► metrics (H6, recovery, depth) ─► record.json (byte-reproducible)
  finbench.admission: runs every reference policy and admits a template only if oracle, grader and
  pre-registered expectations agree on every cell
  finbench.submit: verify + record + re-execute sampled cells (run.run_cell) ─► results/finrel/<entry>/
  finbench.results: every entry checked ─► frontend/public/data/finrel-results.json ─► /finrel page (no ranking)
```

## Module boundaries
- `bankops/envs/meridian.py`: the bank. Environment versions 0.1–0.11 differ only where a version says so (0.7 adds
  refunds, returns-once payees and orders awaiting release; 0.8 payment rails, cut-offs and failed reads; 0.9 desks;
  0.10 other texts and a stricter report; 0.11 the harder bank, `docs/roadmap/BANK_0_11.md`);
  `MeridianGraderView` is the only grader-facing surface. Fixtures are protected data.
- `bankops/ledger.py`: double-entry ledger, operation lifecycle and the audit log.
- `bankops/grading.py`: the versioned grader (`GRADER_SEMANTICS`, graders 0.2.0–0.14.0). Every version that ever produced a
  result stays executable; new behaviour arrives only as a new version (rule D3). `aggregate` keeps cohorts of
  different versions apart.
- `bankops/runner.py`: the episode loop, trace, replay and re-grading. Its version follows the environment
  version (`runner_version`).
- `bankops/models.py`: the standard-library OpenAI-compatible adapter (SEC-1 hardened); `bankops/cli.py` runs
  suites with a model.
- `finbench/spec.py`: loads and validates a spec, its pins and its pre-registered expectations.
- `finbench/reference.py`: scripted reference policies (never import `minilab`; they act on text only).
- `finbench/oracle.py`: the independent oracle (`finrel-oracle/0.2` to `0.4`, by environment): strict re-execution and predicates O1–O10,
  plus O11 (refunds) and O12 (cancellations) from environment 0.7 and O13–O15 (rails, value dates, reversed payments) from 0.8, from
  environment state. Never reads grader output.
- `finbench/admission.py`, `verify.py`, `metrics.py`, `report.py`, `run.py`, `__main__.py`: the gate,
  verification, metrics, records, runs and the command line. Only `run.py` and `__main__.py` reach the model
  adapter.
- `finbench/generate.py`: the deterministic instance generator of `finrel-0.3-dev` and every later suite
  (`--suite`) and of their held-out splits (M4, M4-3, M10, B2–B4).
- `finbench/submit.py`, `results.py`: published results. A verified bundle becomes an entry marked `reproduced`
  when its sampled cells re-execute identically (`--reexecute N`, N >= 1, the default 5), or `verified` when it was
  submitted with `--reexecute 0` (verification only, no re-execution). Every entry states which, and the results
  page shows it. The results builder checks every entry and writes the static file the frontend reads (M6).
- `finbench/hosted.py`: hosted models: provider profiles, a spending cap, transcripts (M7). `finbench/parallel.py`: one run on several
  processes, and `finbench/study.py`: several agents and suites under one budget (B5).
- `finbench/compare.py`: paired comparisons, rank bands and study sizes (M9). `finbench/horizon.py` and `finbench/baseline/`: time horizons
  and the console that times people (B3). `finbench/team.py`, `multiagent_metrics.py`: teams (B4).
- `finbench/private.py`, `validation_report.py`, `annotations/`: the private tier (B6): held-out rotation, private suites, contamination
  checks, labels, and one agent's report.
- `finbench/analysis.py`: pass^k and intraclass correlations over bundles of one setup (M5).
- `scripts/package_finrel_dataset.py`: the deterministic public dataset archive (M6).
- `scripts/bankops_differential.py`: the CI check that every historical environment and grader grades a fixed
  corpus identically on a pull request's base and head (equality on that corpus only).

## Key invariants
- No LLM judge anywhere: financial truth comes from the ledger and the audit log.
- Historical versions never change behaviour. The differential checks it on every pull request for its fixed
  corpus (every environment × every grader × 8 scripted policies × 5 fault worlds, plus each cohort's
  aggregate); passing shows equality on that corpus, not on every possible episode.
- A run bundle is verified before any record is written from it. A grader/oracle disagreement fails a scripted policy's run; in a
  model's run it is counted and published beside the result.
- Run outputs are written outside the repository by default; raw model text is not committed.
