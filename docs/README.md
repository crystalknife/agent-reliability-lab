# Documentation

Start with the [project README](../README.md). This index lists every document, grouped by what you want to do.

## Use the benchmark

| Document | What it covers |
|---|---|
| [FinRel methodology](methodology/FINREL.md) | The method: environment, tasks and worlds, instruments, admission, verification, metrics, evidence grades, limitations |
| [Test your own agent](operations/OWN_AGENT.md) | Your finished agent plays the simulated bank through MCP or plain HTTP: the start program, the rules, what the result says |
| [A result to decide on](operations/DECISION.md) | Pass, fail or not enough evidence against limits agreed beforehand; better or worse than the last version |
| [Play the tasks yourself](operations/PLAY.md) | A person takes the agent's place on a local page (from 1.4.0): install, what you see, how to send the result back |
| [FinRel in Harbor](operations/HARBOR.md) | The episodes as tasks for the runner Harbor |
| [One payment, step by step](STORY.md) | What an episode is, told without jargon |
| [Casework](operations/CASEWORK.md) | 50 pieces of bank work, half of them with a simulated colleague, judged by a second model |
| [FinRel teams](methodology/FINREL_MULTI_AGENT.md) | What is lost when the work is split between a maker, a checker and a reconciler: configurations, desks, scheduler, reference teams, metrics, comparability |
| [Payment rails](methodology/FINREL_RAILS.md) | NEFT, RTGS, UPI and internal transfers in the simulated bank: rules, calendar, value dates, and their public sources |
| [Severity taxonomy](methodology/FINREL_TAXONOMY.md) | The five tiers of failures, and the weights that bank staff still have to set |
| [Time horizon](methodology/FINREL_TIME_HORIZON.md) | How long a task an agent can do reliably, against the time people need |
| [FinRel dataset card](methodology/FINREL_DATASET_CARD.md) | The public dataset archive: contents, splits, canary, intended use |
| [FinRel confirmatory plan](methodology/FINREL_CONFIRMATORY_PLAN.md) | How to pre-register a model comparison and analyse it as planned |
| [FinRel implementation](../src/minilab/finbench/README.md) | Spec format, CLI (`run`, `verify`, `report`, `resume`, `submit`, `admit`), oracle predicates, reference policies |
| [Meridian (BankOps)](../src/minilab/bankops/README.md) | The simulated bank, its versions, the grader and the runner |
| [MiniLab](MINILAB.md) | The original controlled-experiment harness: MiniBank, failure taxonomy, providers, observatory |
| [Live runs dashboard](live-dashboard.md) | Watching your own runs on your machine while they happen |

## Results and experiments

| Document | What it covers |
|---|---|
| [FinRel Stage 0 report](experiments/FINREL-STAGE0-REPORT.md) | The local Qwen3-4B pilot on `finrel-0.2-dev` (v1.0.1) |
| [FinRel Stage 0 status](experiments/FINREL-STAGE0-STATUS.md) | How the Stage 0 run was completed: attempts, repeatability, the server's memory |
| [FinRel on Google Colab](experiments/FINREL-COLAB-RUNBOOK.md) | Running gpt-oss-20b on Colab's free GPU: the cells, the choices, what happened |
| [FinRel pilot: gpt-oss-20b](experiments/FINREL-PILOT-GPT-OSS-20B.md) | Its results on `finrel-0.2-dev`, how much they vary, and their limits |
| [FinRel pilot: Gemma 4 26B](experiments/FINREL-PILOT-GEMMA-4-26B.md) | Its results on the same tasks, and their limits. Not a ranking |
| [Plan: four open models on `finrel-0.7-dev`](experiments/FINREL-OPEN-MODELS-0.7-PLAN.md) | Which models, episodes and settings, fixed before the first run |
| [Plan: four models on `finrel-core-1`](experiments/FINREL-CORE-1-RUNS-PLAN.md) | Which models, runs and numbers, fixed before the first run that counts |
| [Results on `finrel-core-1`](experiments/FINREL-CORE-1-RESULTS.md) | Gemma 4 31B, the first of four models: passes, double payments, reports, limits. A pilot, not a ranking |
| [EXP-001](experiments/EXP-001-local-qwen3-baseline.md) | MiniLab baseline, local Qwen3-4B |
| [FinRel: four open models](experiments/FINREL-OPEN-MODELS-0.7-REPORT.md) ([plan](experiments/FINREL-OPEN-MODELS-0.7-PLAN.md)) | Gemma 4, gpt-oss, Nemotron 3.5 and Qwen4 on 148 episodes of `finrel-0.7-dev`: results and limits. Not a ranking |
| [EXP-002](experiments/EXP-002-langchain-framework-pilot.md) | LangChain framework pilot and confound controls |
| [EXP-003 protocol](experiments/EXP-003-protocol.md) · [results](experiments/EXP-003-controlled-replication.md) | Controlled framework replication |
| [EXP-004 protocol](experiments/EXP-004-protocol.md) · [results](experiments/EXP-004-results-report.md) | Batch-handling comparison |
| [BankOps local pilot](research/BANKOPS_LOCAL_PILOT_REPORT.md) | The first Meridian runs with a local model (pre-FinRel) |

## Design and architecture

| Document | What it covers |
|---|---|
| [Architecture](architecture/ARCHITECTURE.md) | Module boundaries, data flow and invariants |
| [BankOps system architecture](architecture/BANKOPS_SYSTEM_ARCHITECTURE.md) | The BankOps system design |
| [SEC-1](security/SEC-1.md) | The security milestone before any real-model call |
| [Security policy](../SECURITY.md) | How to report a vulnerability |

## Roadmap and decisions

| Document | What it covers |
|---|---|
| [Release plan](roadmap/RELEASE_PLAN.md) | The next releases: what ships together, when it is ready, and what it waits for |
| [Releases 1.0 to 1.3](roadmap/V1.md) | What each release is, and the decisions behind it |
| [M4](roadmap/M4.md) | The financial benchmark suite and the payment lifecycle: evidence trail and decisions |
| [M10](roadmap/M10.md) | `finrel-0.5-dev`: 38 generator templates |
| [B1](roadmap/B1.md) | Severity tiers, metrics 0.3 and the grader's fix for reconciliation reports |
| [B2](roadmap/B2.md) | Environment 0.8 (payment rails, cut-offs, failed reads) and `finrel-0.6-dev` |
| [B3](roadmap/B3.md) | Long tasks, human baselines, time horizons and `finrel-0.7-dev` |
| [B4](roadmap/B4.md) | Teams, environment 0.9 and `finrel-0.6-team`: decisions, registration and review |
| [B5](roadmap/B5.md) | Studies, parallel runs and the ranked leaderboard: interfaces, decisions and review |
| [N1: bring your own agent](roadmap/OWN_AGENT.md) | A third kind of agent, the local address, the quick selection: decisions and state |
| [P1: is the test hard enough?](roadmap/HARDER_FORMS.md) | The bank in four forms with less and less help, and a rule fixed before any run |
| [P2: a result to decide on](roadmap/DECISION.md) | The bound, its simulation, the decisions |
| [P3: both judges on trial](roadmap/JUDGES_ON_TRIAL.md) | What the grader and the oracle miss, what they wrongly refuse, and whether it touches published results |
| [M1 of 1.4.0: stricter judges](roadmap/JUDGES_1_4.md) | Grader 0.14.0 and oracle 0.6: the rules in plain words, the nine repairs, and 554 real episodes judged again |
| [Fresh sets](roadmap/FRESH_SETS.md) | Four sets of cases by authors who had not seen the judges: what the judges missed and wrongly refused, and why the core suite is frozen |
| [The third checker](roadmap/THIRD_CHECK.md) | A blind second look at every episode of the harder bank. It scores nothing |
| [M4 of 1.4.0: the core suite](roadmap/CORE_1.md) | `finrel-core-1`: 71 situations, frozen on 31 December 2026: working days, the promise for 12 months, the bridge, limits, decisions. [Expected results and admission](experiments/FINREL-CORE-1-EXPECTED.md) |
| [P4: Harbor](roadmap/HARBOR.md) | How the folders are built, and what was run |
| [Casework and the Bank-World paper](roadmap/CASEWORK.md) | What is taken from the paper, what differs, what is still open |
| [The first run of casework](roadmap/CASEWORK_FIRST_RUN.md) | How far AI judges can be trusted there, what a strong model solved, which of its failures were our fault |
| [The score repair](roadmap/SCORE_REPAIR.md) | `finrel-0.8-dev`: reports that deny or hide what was done, one instruction about unknown outcomes, and three results side by side |
| [Evidence for 1.4.0](roadmap/EVIDENCE_1_4.md) | M0 d and e: the sample of real episodes for labels and the page on which people play; state and decisions |
| [B6](roadmap/B6.md) | The private tier: private suites, held-out rotation, annotations, validation report: decisions, checks and what the owner must decide |
| [The review site](roadmap/REVIEW_SITE.md) | The same questions as a website whose answers are saved in the owner's Drive: contract, decisions, checks and limits |
| [The practitioners' review kit](roadmap/PRACTITIONER_KIT.md) | One HTML file for bank practitioners, and the import of their answers: decisions, checks and limits |
| [Website 2](roadmap/WEBSITE_V2.md) | The redesigned site: what was built, what came from where, decisions and checks |
| [Live runs](roadmap/LIVE_RUNS.md) | Live runs on the site and submissions: how they work, decisions and checks |
| [The first outside user](roadmap/OUTSIDE_USER.md) | What a stranger could not do with the instructions, what was changed, the notebook: decisions and checks |
| [M9](roadmap/M9.md) | Metrics 0.2, paired comparisons, rank bands and the confirmatory plan: decisions |
| [M2](roadmap/M2.md) | The validity fixes under new versions |
| [Decision register](roadmap/DECISIONS.md) | Project-level decisions (R1–R15), and what is still open |
| [Real-model pilot protocol](roadmap/BANKOPS_REAL_MODEL_PILOT_PROTOCOL.md) | The protocol for real-model runs |
| [Day 2 readiness](roadmap/BANKOPS_DAY2_READINESS.md) · [backlog](roadmap/BANKOPS_IMPLEMENTATION_BACKLOG.md) · [one-week plan](roadmap/BANKOPS_ONE_WEEK_EXECUTION_PLAN.md) | Earlier BankOps planning documents (historical) |
| [Changelog](../CHANGELOG.md) | What each release contains |

## Research

| Document | What it covers |
|---|---|
| [Where FinRel stands (December 2026)](research/FINREL_POSITION_2026-12.md) | Closest benchmarks, defects of our score, what to improve and which gaps to fill |
| [The complete plan](roadmap/COMPLETE_PLAN.md) ([research notes](research/2026-12-24-complete-plan/)) | What FinRel lacks to be among the best and what banks need, in steps P0 to P11. Approved by the owner on 24 December 2026 |
| [Milestones of 1.3.0](roadmap/MILESTONES_1_3.md) | What was built for release 1.3.0, how it was reviewed, and what is open |
| [Plan for 1.4.0](roadmap/RELEASE_1_4.md) ([research notes](research/2026-12-28-next-release/)) | Whether FinRel needs a language model as a judge, and what the next release should hold: a fixed core suite, a strong model, stricter judges. Second version, approved by the owner on 28 December 2026 |
| [The plan before](roadmap/NEXT_PLAN.md) ([research notes](research/2026-12-24/)) | Replaced by the complete plan; kept for its reasons |
| [Benchmark landscape](research/BANKING_BENCHMARK_LANDSCAPE.md) | Banking and financial agent benchmarks, validated |
| [Research gap](research/BANKOPS_RESEARCH_GAP.md) | Where BankOps fits |
| [Failure taxonomy (v2 proposal)](research/BANKOPS_FAILURE_TAXONOMY.md) | Annotation handbook proposal |
| [Dataset and provenance strategy](research/BANKOPS_DATASET_AND_PROVENANCE_STRATEGY.md) | Data, IP and provenance |
| [Long-horizon methodology](research/BANKOPS_LONG_HORIZON_METHODOLOGY.md) · [multi-agent methodology](research/BANKOPS_MULTI_AGENT_METHODOLOGY.md) | Proposed future methodologies |

## Product (proposals)

| Document | What it covers |
|---|---|
| [Observatory product spec](product/BANKOPS_OBSERVATORY_PRODUCT_SPEC.md) | A proposed BankOps observatory product |
| [Public API and submissions](product/BANKOPS_PUBLIC_API_AND_SUBMISSIONS.md) | A proposed submissions API |
| [Commercial validation](product/BANKOPS_COMMERCIAL_VALIDATION.md) | A commercial validation plan |
| [Governance](product/GOVERNANCE.md) | Rules for paid work, conflicts of interest, private material and corrections. Draft, not signed |
| [Validation report](product/VALIDATION_REPORT.md) | What the validation report holds, what it does not say, how to make one. Draft |

## Operations

| Document | What it covers |
|---|---|
| [Hosted-model runner](operations/HOSTED_RUNNER.md) | Paid model runs: profiles, spending cap, estimate, resume, transcripts, errors, PowerShell steps ([checklist](operations/hosted-models.md)) |
| [Studies](operations/STUDIES.md) | Several agents under one budget: manifest, resume, confirmatory plan, publication |
| [Human baseline sessions](operations/BASELINE_PROTOCOL.md) | How bank operators are timed on the same tasks, and what is kept about them |
| [Running a model on a free GPU](operations/FREE_GPU.md) | A notebook for Kaggle and Colab: one open model on a whole suite, up to the file for a submission |
| [Sending a run from outside](operations/SUBMISSIONS.md) | What to send, and how it is checked |
| [Private suites and held-out splits](operations/PRIVATE_SUITES.md) | A suite that stays on your PC, a new held-out split, hidden suites and hosted models, looking for leaks |
| [Annotating runs](operations/ANNOTATIONS.md) | The private annotation store and the local review page; the sample of real episodes for two readers |
| [Setting up the review site](operations/REVIEW_SITE.md) | For the owner: how practitioners' answers get from the website into a Google Drive |
| [Asking bank practitioners](operations/PRACTITIONER_REVIEW.md) | The HTML file to send, what people are told, importing their answers, and what may be said about it |
| [CI/CD and staging](operations/CI_CD_AND_STAGING.md) | Pipeline jobs, the other workflows, Docker, staging, secrets and rollback |
| [Releasing](operations/RELEASE.md) | How a release is cut and checked |
| [Public API](deployment/PUBLIC_API.md) | The website's API: endpoints, live runs and their setup, limits, decisions |
| [Zero-cost deployment](deployment/ZERO_COST_TARGET_ARCHITECTURE.md) | Cloudflare Pages + GitHub Actions: [audit](deployment/ZERO_COST_INFRASTRUCTURE_AUDIT.md), [setup](deployment/CLOUDFLARE_SETUP.md), [deployment guide](deployment/DEPLOYMENT_GUIDE.md), [variables](deployment/ENVIRONMENT_VARIABLES.md), [backup](deployment/BACKUP_AND_RESTORE.md), [rollback](deployment/ROLLBACK_PROCEDURE.md), [security](deployment/SECURITY_CHECKLIST.md), [cost](deployment/COST_AND_FREE_TIER_LIMITS.md), [runbook](deployment/OPERATIONS_RUNBOOK.md), [Oracle (not used)](deployment/ORACLE_CLOUD_SETUP.md) |
| [PR completion report](operations/PR_COMPLETION_REPORT.md) | A historical report (2026-12-01 to 2026-12-02) |
| [Contributing](../CONTRIBUTING.md) | Setup, checks and the rules that keep results valid |
