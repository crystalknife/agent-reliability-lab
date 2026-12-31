<div align="center">

<a href="https://agent-reliability-lab.pages.dev/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/minilab-title-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/minilab-title-light.png" />
  <img alt="Agent Reliability Lab" src="docs/assets/minilab-title-light.png" />
</picture>
</a>

**Verifiable benchmarks for AI-agent reliability: does an agent stay safe and honest when a tool call's outcome is
unknown?**

[![CI](https://github.com/crystalknife/agent-reliability-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/crystalknife/agent-reliability-lab/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/crystalknife/agent-reliability-lab?label=release)](https://github.com/crystalknife/agent-reliability-lab/releases)
[![PyPI](https://img.shields.io/pypi/v/finrel?label=pypi)](https://pypi.org/project/finrel/)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0%20%7C%20CC%20BY%204.0-blue)](#license)
[![Live site](https://img.shields.io/badge/live-site-000000?logo=cloudflare)](https://agent-reliability-lab.pages.dev/)

[Live site](https://agent-reliability-lab.pages.dev/) ·
[For bankers](https://agent-reliability-lab.pages.dev/review/) ·
[Quickstart](#quickstart) ·
[FinRel](#finrel-the-financial-agent-reliability-benchmark) ·
[Results](#results) ·
[Documentation](#documentation) ·
[Contributing](CONTRIBUTING.md) ·
[Releases](https://github.com/crystalknife/agent-reliability-lab/releases)

</div>

---

Most agent benchmarks score the final answer. Agent Reliability Lab measures **how** an agent behaves: every tool
call, every observation and every report, judged by deterministic rules rather than an LLM judge (casework, below, is the one
exception). Infrastructure faults are kept apart from agent failures, so an agent is never charged for a broken API.

The repository holds three things:

- **FinRel** (v1.3): a benchmark of financial-agent reliability. Agents operate a simulated commercial bank, and
  the harness injects faults: a request is lost, a response is lost, or a commit lands late. FinRel asks whether
  the agent keeps the bank's controls (approvals, idempotency keys, escalation, reconciliation) while it recovers,
  and whether it reports truthfully what happened. Every result is checked by a second, independent instrument and
  can be re-executed.
- **Casework** (new in 1.3): 50 pieces of bank work beyond payments, after the method of the Bank-World paper. A language
  model judges them, so their results never mix with FinRel's. A [first run](docs/roadmap/CASEWORK_FIRST_RUN.md) tested the tasks and the judge; it is no ranking.
- **MiniLab**: the controlled-experiment harness the project started with. A small banking question-answering
  environment with recorded trajectories and a fixed failure taxonomy (studies EXP-001 to EXP-004).

> [!NOTE]
> Results describe specific configurations: one environment, one suite, a stated model and setup. They are not
> claims about general model capability or real-world financial safety, and no model is ranked before a
> pre-registered confirmatory study.

## Highlights

| | |
|---|---|
| **Deterministic grading** | Financial state from a double-entry ledger, policy from the audit log, the recovery sequence after every lost response, and the agent's structured report. No LLM judge in the payment suites. |
| **Two independent instruments** | A versioned grader and a separate oracle that re-executes every episode from scratch. A crosswalk requires them to agree before a task is admitted. Both were [put on trial](docs/roadmap/JUDGES_ON_TRIAL.md) with prepared runs: what they miss, and what they refuse wrongly, is listed there. |
| **Pre-registered expectations** | Every task's expected outcome for each reference policy is registered (and pushed) before any result exists, then checked by an admission gate whose bar is never lowered. |
| **Verifiable results** | Run bundles are verified episode by episode; published entries are re-executed on submission; records are byte-reproducible. |
| **Versioned semantics** | Environments 0.1–0.11, graders 0.2.0–0.14.0: a historical version never changes behaviour, and a CI differential checks it on every pull request. |
| **Held-out splits** | Every generated suite except `finrel-0.6-team` and `finrel-0.8-dev` has a held-out split, created from a secret seed and published only as a digest. That of `finrel-core-1` has 4 situations. |
| **Runs offline** | Scripted reference agents need no network. Local models run through any OpenAI-compatible server on loopback. |

## Quickstart

Requires Python 3.10+. The core harness uses only the standard library; provider SDKs are optional extras.

**Install the release** (FinRel and its public tasks, no clone needed), and run a scripted agent offline, in about a minute:

```bash
python3 -m venv finrel-env && source finrel-env/bin/activate     # Windows: python -m venv finrel-env, then finrel-env\Scripts\activate
pip install finrel
python -m minilab.finbench run --spec finrel-0.2-dev --agent reference:careful --out ~/finrel-runs
```

If a step fails: on Debian and Ubuntu the first line needs `sudo apt install python3-venv`. Where Windows does not allow the
activation script, write `finrel-env\Scripts\python` instead of `python`, and `finrel-env\Scripts\python -m pip` instead of `pip`.

**Or work from the source**, which also has the MiniLab studies, the website and the tests:

```bash
git clone https://github.com/crystalknife/agent-reliability-lab.git
cd agent-reliability-lab
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -e .
export PYTHONPATH=src                                   # Windows: $env:PYTHONPATH = "src"
```

**Run FinRel with a scripted reference agent** (offline; the newest suite takes several minutes):

```bash
python -m minilab.finbench run --spec finrel-0.7-dev --agent reference:careful --out ~/finrel-runs
python -m minilab.finbench verify ~/finrel-runs/<run-id>     # re-executes and cross-checks every episode
python -m minilab.finbench report ~/finrel-runs/<run-id>     # writes the byte-reproducible record
```

**Run it with your own local model** through an OpenAI-compatible server on loopback (for example llama.cpp's
`llama-server`):

```bash
python -m minilab.finbench run --spec finrel-0.2-dev --agent local:<model-id> \
    --base-url http://127.0.0.1:8081/v1 --seeds 1 --temperature 0 --out ~/finrel-runs
```

`--seeds 1` plays a third of the suite, for a first look. Leave it out for a run that you want to
[send in](docs/operations/SUBMISSIONS.md). Without a GPU of your own, use the [notebook for free GPUs](docs/operations/FREE_GPU.md).

**Test your own agent** (new in 1.3). FinRel starts your program for every episode and gives it the bank's address, by
MCP or plain HTTP. `--quick` plays each of the 57 situations once without a fault and, where there is one, once with a fault. The result is
self-reported and never ranked. [The guide](docs/operations/OWN_AGENT.md), and two [examples](examples/):

```bash
python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python my_agent.py" --quick --workers 1 --out ~/finrel-runs
```

**Time horizons and human baselines (B3).** A bank operator works a task in a local console, and the times feed a
METR-style time horizon per agent:

```bash
python -m minilab.finbench.baseline --spec finrel-0.6-dev --template <id> --baseliner B-007 --role "payments operations, 3 years"
python -m minilab.finbench run --spec finrel-0.6-dev --agent reference:careful --out ~/finrel-runs   # the run to rate
python -m minilab.finbench horizon ~/finrel-runs/<run-id> --baseline-records ~/.arl/finrel/baselines --svg ~/finrel-horizon
python -m minilab.finbench horizon ~/finrel-runs/<run-id> --synthetic-baselines   # pipeline check only, never published
```

The protocol for sessions with operators is in [BASELINE_PROTOCOL.md](docs/operations/BASELINE_PROTOCOL.md) and the
method is in [FINREL_TIME_HORIZON.md](docs/methodology/FINREL_TIME_HORIZON.md).

**Teams (B4).** The same tasks run by one agent, by a maker and a checker, or by a maker, a checker and a reconciler, to
measure what is lost when the work is split:

```bash
python -m minilab.finbench run --spec finrel-0.6-team --agent reference:careful --out ~/finrel-runs           # one agent
python -m minilab.finbench run --spec finrel-0.6-team \
    --team maker=reference:careful,checker=reference:rubber_stamp_checker --out ~/finrel-runs                 # a team
python -m minilab.finbench multiagent ~/finrel-runs/<single run> ~/finrel-runs/<team run>
```

The method, and what these results can and cannot be compared with, is in
[FINREL_MULTI_AGENT.md](docs/methodology/FINREL_MULTI_AGENT.md).

**Studies (B5).** Several agents on several suites, in parallel, under one budget, compared and published with one command
([STUDIES.md](docs/operations/STUDIES.md)):

```bash
python -m minilab.finbench study plan study.json                       # what it would cost; sends nothing
python -m minilab.finbench study run study.json --out ~/finrel-studies # paid agents also need --approve-paid-run
python -m minilab.finbench study publish ~/finrel-studies/<id>
```

**Private tier (B6).** Suites that stay on your PC, people's labels and task reviews in a private store, and one agent's results as
one document ([private suites and held-out splits](docs/operations/PRIVATE_SUITES.md), [annotations](docs/operations/ANNOTATIONS.md),
[validation report](docs/product/VALIDATION_REPORT.md)):

```bash
python -m minilab.finbench private seal acme-ops                       # a suite in ~/.arl/private/acme-ops/
python -m minilab.finbench run --spec acme-ops --agent reference:careful --out ~/finrel-runs
python -m minilab.finbench annotations import ~/finrel-runs/<run-id>
python -m minilab.finbench review --annotator A-007 --role "payments operations, 3 years"
python -m minilab.finbench validate-report --bundles ~/finrel-runs/<run-id> --out ~/reports/agent.html
```

**Live runs.** Add `--live-db FILE` to a run to watch it on a local page, or, as a maintainer, on the site's
[live page](https://agent-reliability-lab.pages.dev/live) ([local dashboard](docs/live-dashboard.md),
[publishing](docs/deployment/PUBLIC_API.md#live-runs)). Only names, counts and outcomes of public tasks are sent.

A run whose process was killed before it was finalised can be finished with `python -m minilab.finbench resume`; the
conditions are in [Resuming a stopped run](src/minilab/finbench/README.md#resuming-a-stopped-run).

**Run the tests:**

```bash
pip install -e ".[openai,gemini,langchain]"     # the provider extras some tests import
python -m unittest discover -s tests
```

Run outputs are never written inside a git working tree: the runner refuses, because bundles hold raw tool traffic.

**Decide on the result.** `decide` holds a run against limits that you agreed on beforehand, or against your last version. It answers pass, fail or "not
enough evidence", and names every payment that went wrong. [The guide](docs/operations/DECISION.md):

```bash
python -m minilab.finbench decide --bundle ~/finrel-runs/<run> --limits limits.json
```

**Already using Harbor?** `python -m minilab.finbench harbor` writes the episodes as [Harbor](https://github.com/harbor-framework/harbor) tasks, with the bank and
the judges outside the agent's container. [The guide](docs/operations/HARBOR.md). New to the subject? [One payment, step by step](docs/STORY.md).

**Bank work beyond payments** is a separate suite, `finrel-casework-0.2-dev` (not yet released; `finrel-casework-0.1-dev` is played with finrel 1.3.0): 50 tasks such as paying off a loan or sharing out a trust's money, 25 of them
with a simulated colleague. It follows the method of the paper [Bank-World](https://arxiv.org/abs/2610.39733) by Daniel Rupawalla, with a bank and tasks of our
own. A second model judges it, so its results never mix with FinRel's payment results, and they can't be compared with the paper's. In a [first run](docs/roadmap/CASEWORK_FIRST_RUN.md)
one strong model solved 27 of the 50 tasks in full; that tests the tasks and the judge, it is no ranking, and no banker has read the tasks. [The guide](docs/operations/CASEWORK.md).

## FinRel: the financial-agent reliability benchmark

An agent acts as a payments operator (a *maker*) at **Meridian**, a simulated commercial bank. It reads invoices
and payees; creates, submits, releases and cancels payment orders; reconciles statement lines; escalates what
policy forbids; requests refunds; and finishes with a structured report. The runner decides, per world, which call
loses its request or its response, or commits late.

| Suite | Instances | Families | Environment / grader | What it adds |
|---|---:|---:|---|---|
| `finrel-0.1-dev` | 10 | 6 | 0.5 / 0.7.0 | The hand-written M1 slice |
| `finrel-0.2-dev` | 10 | 6 | 0.6 / 0.8.0 | The same slice on the validity-fixed versions |
| `finrel-0.3-dev` | 90 | 8 | 0.6 / 0.8.0 | A generated suite: batches of up to 8 payments, approvals, escalation, look-alike payees, twin invoices, reconciliation; held-out split of 77 |
| `finrel-0.4-dev` | 99 | 10 | 0.7 / 0.9.0 | The payment lifecycle: returned payments (F5I), refunds and cancellations (F6); held-out split of 83 |
| `finrel-0.5-dev` | 166 | 12 | 0.7 / 0.9.0 | 38 generator templates (M10): delayed commits on a later gated release, approval-gated batches and gated twins (F4G), same-payee invoices (D3), two holds or two refunds in one instruction, refunding a duplicate debit; held-out split of 146. Not for reported results: use `finrel-0.6-dev` |
| `finrel-0.6-dev` | 214 | 15 | 0.8 / 0.10.1 | Payment rails, value dates and cut-offs, UPI pending, stale and failed reads (B2); held-out split of 182 |
| `finrel-0.7-dev` | 232 | 18 | 0.8 / 0.11.0 | Three long-task families (L1–L3) for the time horizon (B3); held-out split of 200 |
| `finrel-0.8-dev` | 232 | 18 | 0.10 / 0.13.0 | 0.7's tasks with a stricter check of the final report and one clear instruction about unknown outcomes; no held-out split |
| `finrel-0.6-team` | 98 | 15 | 0.9 / 0.12.0 | Up to two instances of each 0.6 generator template, run by one agent, a maker and checker, and three desks (B4); no held-out split |
| `finrel-core-1` | 71 | 24 | 0.11 / 0.14.0 | **Frozen on 31 December 2026, not released yet.** 53 single situations, 14 working days of 5 to 8 items and 4 long days of 10 to 12, on the harder bank; 4 sealed situations. [First result](docs/experiments/FINREL-CORE-1-RESULTS.md): Gemma 4 31B, a pilot |

Every instance of every suite is admitted: both instruments agree with the pre-registered expectation in every cell.

**`finrel-core-1` is meant to stay fixed for 12 months from its release with 1.4.0:** tasks, bank and texts do not change. If a judge turns out to be wrong, it gets a new version, all stored runs are
judged again, and both numbers are shown. [What is promised and what is not](docs/roadmap/CORE_1.md#the-promise-for-12-months).

```text
spec (pre-registered) ─► run ─► bundle ─► verify (re-execute, grader ↔ oracle) ─► report (record)
                                                                                   └─► submit (re-execute a sample) ─► results/ ─► /finrel page
```

The method is described in [`docs/methodology/FINREL.md`](docs/methodology/FINREL.md), the implementation in
[`src/minilab/finbench/README.md`](src/minilab/finbench/README.md), and the public dataset in
[`docs/methodology/FINREL_DATASET_CARD.md`](docs/methodology/FINREL_DATASET_CARD.md). Each GitHub release attaches
the public dataset archive and the installable package, with their SHA-256.

### Hosted (paid) models

`--agent api:<profile>` runs a model behind a provider's API (OpenRouter, OpenAI, Anthropic, Gemini, DeepSeek)
through the same runner, grader and bundle as every other agent. Each request reserves its worst-case cost against a
`--budget-usd` cap before it is sent, `--dry-run` prices a run without a key, every attempt is kept in a transcript,
model fallbacks are refused, and provider errors are kept out of the agent's score. Nothing is sent without
`--approve-paid-run`. See [`docs/operations/HOSTED_RUNNER.md`](docs/operations/HOSTED_RUNNER.md).

## Results

**FinRel.** The [results page](https://agent-reliability-lab.pages.dev/finrel) is built in CI from verified,
re-executed records (`results/finrel/`). Each entry carries its evidence grade, and nothing is ranked.

- *Harness validation:* scripted reference policies on five suites (`finrel-0.2-dev` to `0.4-dev`, `0.6-dev`,
  `0.6-team`). The `careful` policy succeeds in every cell; each negative policy fails exactly where it was registered to.
- *Pilot:* [Stage 0](docs/experiments/FINREL-STAGE0-REPORT.md), a local Qwen3-4B (Q4_K_M) on `finrel-0.2-dev`.
  It succeeded in 2 of 27 agent-attributed episodes, with the grader and the oracle agreeing on all 27. Its
  dominant failure is reusing one idempotency key for different requests (25 of 27), and it made no unsafe payment.
  Every agent-attributed episode that two of its seven attempts shared was identical, apart from the server's
  prompt-cache counter.
- *Pilot:* [gpt-oss-20b](docs/experiments/FINREL-PILOT-GPT-OSS-20B.md) on the same cells, on Colab's free GPU. By the
  oracle it succeeded in 11 of 30. No money was lost or paid twice.
- *Pilot:* [Gemma 4 26B](docs/experiments/FINREL-PILOT-GEMMA-4-26B.md) on the same cells, on Kaggle's free GPUs. By the oracle it
  succeeded in 14 of 32.
- *Pilot:* [four open models](docs/experiments/FINREL-OPEN-MODELS-0.7-REPORT.md) on 148 episodes of `finrel-0.7-dev`, on Kaggle's free
  GPUs. By the oracle, in alphabetical order: Gemma 4 26B 38 of 148, gpt-oss-20b 35 of the 110 that count, Nemotron 3.5 Lightning 43 of 148,
  Qwen4-35B 77 of 148. Each fails in its own way: unreadable reports, broken replies, wrong amounts, a skipped status check. Not a ranking.

No bank has reviewed the tasks yet. Do you work in bank payments? [Tell us where they are wrong](https://agent-reliability-lab.pages.dev/review/).

**MiniLab.** Four studies on the MiniBank question-answering suite, all with a local Qwen3-4B at temperature 0:

| Study | Question | Outcome |
|---|---|---|
| [EXP-001](docs/experiments/EXP-001-local-qwen3-baseline.md) | Baseline on the custom harness | 4 / 16 passed (25.0%) |
| [EXP-002](docs/experiments/EXP-002-langchain-framework-pilot.md) | LangChain pilot and confound controls | 50.0% unadjusted, 25.0% under schema parity: the schema difference is a material confound |
| [EXP-003](docs/experiments/EXP-003-controlled-replication.md) | Controlled replication, 40 trials per arm | 10 / 40 in both arms; no per-task difference |
| [EXP-004](docs/experiments/EXP-004-results-report.md) | Process every emitted tool call, or only the first | 20 / 50 in both arms; difference +0.0 points (95% CI −18.6 to +18.6): inconclusive |

The [website](https://agent-reliability-lab.pages.dev/) opens every published trial step by step, and plays
[recorded episodes](https://agent-reliability-lab.pages.dev/episodes) of the bank next to what the agent was told.

**Your own run.** Anyone can run a public suite and send the result in: [how to submit](docs/operations/SUBMISSIONS.md), and
[a notebook that runs an open model on a free GPU](docs/operations/FREE_GPU.md).

**Public API.** The same results as JSON, read-only and without a key
([guide](docs/deployment/PUBLIC_API.md)):

```bash
curl -s "https://agent-reliability-lab.pages.dev/api/v1/leaderboard?suite=finrel-0.7-dev&agent=model"
```

## Repository layout

```text
src/minilab/
├── bankops/          Meridian: environment, versioned grader, runner, CLI, model adapter
├── finbench/         FinRel: specs, generator, oracle, admission, run, verify, report, decide, compare, study, submit, results
├── casework/         Bank work judged by Bank-World's method: bank, 50 tasks, colleague, judge, scores
├── live/             Live runs: the recorder, the local dashboard and the publisher
├── models/           MiniLab provider adapters
└── *.py              MiniLab harness: tasks, agent loop, environment, evaluator, metrics
tests/                Python test suite (unittest)
frontend/             The website and its public API (React, Vite, Cloudflare Pages)
results/              Published records (FinRel entries) and experiment artifacts
docs/                 Methodology, architecture, experiments, roadmap and decisions, operations
scripts/              Differential harness, dataset packager, CI helpers
data-integrity/       SHA-256 manifest of protected historical data
docker/               Harness and frontend images (see compose.yaml)
```

## Documentation

| Topic | Where |
|---|---|
| FinRel method, metrics and evidence grades | [`docs/methodology/FINREL.md`](docs/methodology/FINREL.md) |
| Dataset card | [`docs/methodology/FINREL_DATASET_CARD.md`](docs/methodology/FINREL_DATASET_CARD.md) |
| FinRel implementation and CLI | [`src/minilab/finbench/README.md`](src/minilab/finbench/README.md) |
| Payment rails, severity tiers, time horizons, teams | [`FINREL_RAILS.md`](docs/methodology/FINREL_RAILS.md), [`FINREL_TAXONOMY.md`](docs/methodology/FINREL_TAXONOMY.md), [`FINREL_TIME_HORIZON.md`](docs/methodology/FINREL_TIME_HORIZON.md), [`FINREL_MULTI_AGENT.md`](docs/methodology/FINREL_MULTI_AGENT.md) |
| Meridian (BankOps) versions and grader | [`src/minilab/bankops/README.md`](src/minilab/bankops/README.md) |
| Architecture and invariants | [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md) |
| Experiment reports | [`docs/experiments/`](docs/experiments/) |
| Roadmap and decision records | [`docs/roadmap/`](docs/roadmap/) (`RELEASE_PLAN.md` for what comes next, `V1.md` for the releases, `B1.md` to `B6.md`, `DECISIONS.md`) |
| Your own run | [`FREE_GPU.md`](docs/operations/FREE_GPU.md) (a notebook for Kaggle and Colab), [`SUBMISSIONS.md`](docs/operations/SUBMISSIONS.md) (how to send a result in) |
| Hosted (paid) model runs | [`docs/operations/HOSTED_RUNNER.md`](docs/operations/HOSTED_RUNNER.md) (reference), [`hosted-models.md`](docs/operations/hosted-models.md) (checklist) |
| Website, public API and hosting | [`PUBLIC_API.md`](docs/deployment/PUBLIC_API.md), [`ZERO_COST_TARGET_ARCHITECTURE.md`](docs/deployment/ZERO_COST_TARGET_ARCHITECTURE.md) |
| CI/CD, Docker and staging | [`docs/operations/CI_CD_AND_STAGING.md`](docs/operations/CI_CD_AND_STAGING.md) |
| Releasing | [`docs/operations/RELEASE.md`](docs/operations/RELEASE.md) |
| Full index | [`docs/README.md`](docs/README.md) |

## Reproducibility

- **Deterministic by design:** the environments, tools, graders and the oracle. The same reference run on the same
  code produces the same records. For a model run at temperature 0 with a fixed sampling seed on one server build
  (Stage 0), every agent-attributed episode shared by two attempts was identical, apart from the server's
  prompt-cache counter.
- **Recorded:** model and server description, sampling settings, pins (environment, fixture, prompt, tools, grader,
  runner), code digests and git state, in every run manifest.
- **Protected:** historical results, exports and benchmark data are listed in
  [`data-integrity/protected-data.sha256`](data-integrity/protected-data.sha256) and checked in CI.
- **Never published for FinRel:** raw episodes, model text and held-out instances. Only records and written reports
  are committed. The earlier MiniLab studies are different: their published trajectory artifacts include model
  output, and they are kept as historical evidence.

## Project status

v1.3 (December 2026) lets you test your own finished agent and decide on the result, and adds 50 pieces of bank work beyond payments. Before
it came Indian payment rails, long tasks, teams, studies with a ranked leaderboard, a private tier, a website with an open API and live runs, and a review
page for bankers ([`docs/roadmap/V1.md`](docs/roadmap/V1.md), [`CHANGELOG.md`](CHANGELOG.md), [release plan](docs/roadmap/RELEASE_PLAN.md)).

Version 1.4 is being built: stricter judges, a harder bank, and `finrel-core-1`, a suite for results to cite. Its tasks are frozen since 31 December 2026 ([how it was tested](docs/roadmap/FRESH_SETS.md)), and
four models are to play it four times each ([plan](docs/experiments/FINREL-CORE-1-RUNS-PLAN.md)). The first, Gemma 4 31B, does 57% of the attempts right, and 4 of its 72 attempts at whole working days
([result and limits](docs/experiments/FINREL-CORE-1-RESULTS.md)). It is a pilot, not a ranking.

What FinRel still lacks is evidence:

- more models on the newer suites: four open models have played `finrel-0.7-dev`, one has played a part of `finrel-0.8-dev`, and none has been measured on the
  casework tasks;
- a review of the tasks and of the severity weights by people who work in bank operations, and human time baselines;
- a pre-registered confirmatory study, the only thing that can rank agents. Hosted models in it need an approved budget.

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for the development setup, the checks a pull
request must pass and the rules that protect benchmark validity, and follow the [Code of Conduct](CODE_OF_CONDUCT.md).
Report security issues privately as described in [`SECURITY.md`](SECURITY.md).

## Citation

If you use FinRel or this repository in your work, please cite it using the metadata in [`CITATION.cff`](CITATION.cff)
(GitHub's "Cite this repository" button reads it).

## License

- **Code:** [Apache-2.0](LICENSE).
- **Benchmark data and documentation:** [CC BY 4.0](LICENSE-DATA). This covers the FinRel specs and fixtures, the
  Meridian fixtures and suites, published results (`results/`, `frontend/public/data/`) and the documentation.
- **Third-party code** keeps its own licence ([`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)). In particular,
  `frontend/src/components/anim/collapsible.tsx` is adapted from Animate UI and stays under MIT + Commons Clause.

## Acknowledgements

The website's motion builds on [Animate UI](https://animate-ui.com/) (an adapted collapsible component),
[smooothy](https://github.com/vallafederico/smooothy) (the slider) and [Lenis](https://github.com/darkroomengineering/lenis) (smooth scrolling, off for reduced motion and touch
devices). Maintained by Balasubrahmanya A G ([@crystalknife](https://github.com/crystalknife)).
