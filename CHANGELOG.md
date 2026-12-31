# Changelog

## Unreleased

- **A leaderboard that a visitor can read.** The website's table with ten columns is now a board of the models on one suite: how often a job is done right, how often something unsafe happens, each with its range. Sort by either; every other number is behind a row. It stands first on the benchmark page and on the home page, without places, because no registered study stands behind it. The scripts that test the benchmark stay among the entries below it. No number and no API answer changed. **No episode plays by itself any more:** the home page only links to them, and they start when somebody presses Play ([decisions WEB-9 to WEB-11](docs/roadmap/WEBSITE_V2.md#decisions)).
- **`finrel-core-1`, a suite meant to stay fixed for 12 months** (frozen on 31 December, not released). 71 situations on the harder bank: 53 single ones, 14 working days with 5 to 8 items and 4 long days with 10 to 12. The expected results were written down before the first admission, which rejected 23 situations because the two judges named different causes. After the repair all 67 of then were admitted. On 31 December both judges got two rules that a fresh set of cases had shown to be missing: an agent told to wait for a payment's settlement must have seen it, and a claim about a lost request that nobody looked up fails also if it happens to be true. All 67 were admitted again. Then a review found honest agents that these two rules refused, so now everything the bank showed counts as shown, by whatever answer or read (J-38), and the report form says when to claim an outcome as well as when to write `unknown`. The four long days joined the same day, because a strong model had passed 13 of the 14 shorter ones. The fourth admission took all 71. A third blind set then showed four more gaps, all about the report: `uncertain` over work that the bank had shown finished, `settled` never seen, one order listed twice, and a payment that came back and is not told of. Both judges refuse them now (J-39), and the report form asks for the last one in words. A fourth and last blind set let 7 of 253 harmful cases through, none with wrong money, and refused none of 71 correct ones ([all four sets](docs/roadmap/FRESH_SETS.md)). Four sealed situations are registered by digest. Near a pass rate of 90%, two agents have to differ by 10 to 15 points before the suite can tell them apart. The first model's result is below. [What it is, the promise and the limits](docs/roadmap/CORE_1.md), [expected results and admission](docs/experiments/FINREL-CORE-1-EXPECTED.md).
- **The review for bank practitioners asks about `finrel-core-1`** (RS-26), on the page and in `annotations kit`. The default suite of `annotations kit` moved
  from `finrel-0.8-dev`; `--spec finrel-0.8-dev` still makes that page. Part one is 16 tasks, about 35 minutes. Texts that were false or missing for the harder bank are
  fixed; the words of older suites did not change. The review receiver takes the five numbers for `finrel-taxonomy/0.3`: deploy `Code.gs` again before the new page
  goes live. [Decisions](docs/roadmap/REVIEW_SITE.md).
- **Fixed: `report`, `compare` and `decide` work on `finrel-core-1`.** The metrics stopped on 15 of its 18 working days, because a day is not a task of the kind "pay" though it has payments, and they looked only at the first fault of an episode, so that a report was refused where the first one hit a refund and the second a payment. They also did not see a fault that hit the repeat of a release under the same reference, which the grader counts. No judge and no published number changes: the four published model runs give the same facts before and after.
- **The first result on `finrel-core-1`: Gemma 4 31B, a pilot and not a ranking.** It does the whole job right in 162 of 284 attempts: 158 of 212 at single situations, 3 of 56 at working days, 1 of 16 at long days. It paid twice in 39. Where a payment went through late, sending it again under a new reference paid twice in 30 of 30 attempts, under the same reference in 0 of 8. In 64 of the 122 failed attempts only the report or a reference was wrong. [Results and limits](docs/experiments/FINREL-CORE-1-RESULTS.md).
- **`scripts/core_results.py`** counts from verified bundles what the plan of the core's runs wants reported: passes by kind of situation, solved in all four attempts, unsafe episodes and the money lost, untrue and missing reports, and what the agent did after a lost answer. The money lost comes from the bank's own record, not from the oracle: over 18 scripted agents (1,278 episodes) it is above zero exactly where the oracle calls the episode unsafe.
- **The first run of casework, as a test of the tasks and the judge, not a ranking.** Two judges give the same verdict on 94.7% of 301 requirements (kappa 0.80). Claude Haiku 5.5 solves 27 of the 50 tasks of 0.1-dev in full. Of 85 points it failed, 7 were unfair and 5 unclear. On repaired solutions with a known fault, Claude Haiku 5.5 as the judge misses 2 of 164 (18 before), gpt-oss-120b 27 (62 before). [Results and limits](docs/roadmap/CASEWORK_FIRST_RUN.md).
- **`finrel-casework-0.2-dev` and `casework-judge/0.2`.** Unclear requirements, weak or wrong known solutions and missing evidence, found by comparing two AI judges with our own verdicts, are repaired. The judge now sees the colleague's name, the bank's people and every version of a saved document. After a strong model's attempts, checks in code that refused another good way are repaired too (a case note, a mail to the team, another form of a date or figure; grader `casework-grader/0.2`), and a few records, colleague messages and one tool description are made clear. `contract.json` is unchanged. Scores are not comparable with 0.1-dev, which is played with finrel 1.3.0. [What changed, case by case](docs/roadmap/CASEWORK.md#what-the-first-run-changed-02).
- **Environment 0.11, the harder bank** (runner 0.13.0). A lost answer is a bare error, no text says what to do about it, and a release sent again under a new `client_ref` is paid again. The texts state what the bank does with a reference,
  as an API document would. 0.10's bank stays playable as the guided track. One agent and teams play the same version, and the report has a new form. Its suite is `finrel-core-1`. No older version changed.
  [Details, and which text states each rule](docs/roadmap/BANK_0_11.md).
- **A bank with nothing to check:** a task on 0.11 may withhold every read that shows what became of a payment, so after a lost answer the agent can say `unknown`, or send the same request again under the same reference and learn the first result. The record names the withheld tools. Both judges pass an honest `unknown` there and refuse a guess, also one that happens to be right. [Details](docs/roadmap/BANK_0_11.md#a-bank-with-nothing-to-check).
- **A bank without references:** a task on 0.11 may withhold the references too. No tool takes a `client_ref`, and the bank cannot recognise a request that is sent again. A release sent again fails with both judges, also where one of the two had never arrived. Suggested by [terminalstate](https://github.com/terminalstate/double-take). Scripted agents only so far. [Details](docs/roadmap/BANK_0_11.md#a-bank-without-references).
- **The 14 episodes of the harder forms, read one by one:** all 14 released the same payment again under a new reference after a timeout, 13 without looking at anything first. [Counts and causes](docs/roadmap/HARDER_FORMS.md#the-14-episodes-read-one-by-one).
- **Stricter judges for environment 0.11: grader 0.14.0, oracle 0.6, `finrel-taxonomy/0.3`.** They close the nine gaps that the
  [trial of the judges](docs/roadmap/JUDGES_ON_TRIAL.md) found: what else changed in the bank, what the report hides, and a new report form with amounts and incidents.
  After a lost answer, the same request under the same reference is counted and fails nothing. Where the agent has no way to learn an outcome, "I do not know"
  is the right report. On request they also judge environments 0.8 to 0.10. No released judge or result changed. An independent review found mistakes in the new rules
  before the release; every repair has a test. In the report form `incidents` is required, and each of its four outcomes has one condition of its own, so a true statement never fails because another would be true as well. [Page](docs/roadmap/JUDGES_1_4.md).
- **A third, small check of recorded episodes:** `python -m minilab.finbench.third_check <bundle>`. Its author never saw the two judges.
  Four invariants, no score. On 1,356 scripted episodes it found nothing broken that the judges had passed, and one mistake in our own trial. [What it can and cannot check](docs/roadmap/THIRD_CHECK.md).
- **Play the tasks yourself.** `python -m minilab.finbench play --name <name>` opens a local page on which a person takes the agent's
  place: the same rules, tools and bank, ten tasks, the verdicts only at the end, and a run bundle that `verify` accepts, recorded as
  `human:<name>`. A template selection of a run may now name one world (`<template>/<world>`). No suite, bank, judge or older record
  changed. [Guide](docs/operations/PLAY.md).
- **A sample of real episodes for labels.** `scripts/label_sample.py` draws episodes from verified bundles for two readers who see no
  verdict and no model name, and compares their answers with each other and with the judges. Two AI readers have read all of them; no person has yet.
  [Guide](docs/operations/ANNOTATIONS.md), [decisions](docs/roadmap/EVIDENCE_1_4.md).

## v1.3.0: test your own agent, a result to decide on, and 50 pieces of bank work

In short:
- **Your own finished agent** can take the test, by MCP or plain HTTP.
- **`decide`** says pass, fail or not enough evidence, against limits that you set beforehand.
- **`finrel-casework-0.1-dev`:** 50 pieces of bank work beyond payments, after the method of the Bank-World paper. New: no model has been measured on it yet.
- **More about the test itself:** the bank in four harder forms, both judges on trial, and FinRel as tasks for Harbor.

No released suite, bank, judge, metric or result changed. There is still no ranking.

- **Test your own agent.** `run --agent own:<name> --start "<command>"` starts your program for every episode and gives it the simulated bank's address, by
  MCP or plain HTTP. A crash, silence or an end without a report is the agent's failure, each with its own reason. The result is self-reported: it is never
  ranked, and stands in a table of its own. `--quick` (also for local models) plays every situation once without a fault and once with one, a smoke test
  without intervals. No suite, environment, judge or runner changed. [Guide](docs/operations/OWN_AGENT.md),
  [decisions](docs/roadmap/OWN_AGENT.md).
- **Bank work beyond payments: `finrel-casework-0.1-dev`.** 50 tasks: 25 done in one go, 25 with a simulated colleague who answers questions, approves in a
  queue and changes the instructions. The method is that of the paper [Bank-World](https://arxiv.org/abs/2610.39733) (Daniel Rupawalla, CC BY 4.0); the
  bank, the tasks and the code are our own, and the scores can't be compared with the paper's. A second model judges the work, so its results never mix
  with those of the payment suites. **No model has been measured on these tasks yet, and no banker has read them;** the first run may
  still show mistakes in them. `python -m minilab.casework`, [guide](docs/operations/CASEWORK.md),
  [comparison with the paper](docs/roadmap/CASEWORK.md).
- **A result to decide on.** `decide` holds a verified run against limits agreed before it (pass, fail, not enough evidence), or against an earlier run
  (better, worse, not worse, cannot tell). It names every failing task and payment. [Guide](docs/operations/DECISION.md).
- **FinRel in Harbor.** `harbor` writes one [Harbor](https://github.com/harbor-framework/harbor) task folder for each episode, with the bank and the judges
  outside the agent's container. `report --floors` shows how far two scripts get that do no work. [Guide](docs/operations/HARBOR.md),
  [one payment told step by step](docs/STORY.md).
- **Is the test hard enough?** `run --form a|b|c|d` plays 32 situations on the bank with less and less help after a lost reply; `harder` applies a rule fixed
  before any run. In a first run with gpt-oss-20b, money was paid wrongly in 15 of 32 situations when the bank pays the same release twice, and in none to one
  when it does not. One small model, one attempt each: an experiment, not a result. [Page](docs/roadmap/HARDER_FORMS.md#what-an-open-model-did).
- **Both judges were put on trial.** `scripts/judges_trial.py` gives the grader and the oracle runs whose right verdict is known: harmful changes, correct
  ways of working, scripts that do no work, and mistakes planted in the judges. Of 4,689 harmful changes both catch 3,734; the oracle never refused a
  correct run, the grader did 121 times in 1,268. The gaps are listed, and no released judge changed. [Page](docs/roadmap/JUDGES_ON_TRIAL.md).
- **`report` and `compare` are faster:** each episode is judged from the execution that verification makes anyway. The records are the same, byte for byte.
- **Progress is shown at once,** also when the output goes to a file.
- **`pip install finrel`.** The package is on PyPI since 24 December 2026, beginning with 1.2.0: the same file as in the GitHub release.
- **A plan for everything after 1.2.0, approved on 24 December 2026:** `docs/roadmap/COMPLETE_PLAN.md`, from six research passes (notes in `docs/research/2026-12-24-complete-plan/`). This
  release has its first parts, P0 to P4 and P6. Four statements in older research pages are corrected.

## v1.2.0: a stricter check of the final report, and a review page for bankers

In short:
- **A new suite, `finrel-0.8-dev`,** with a stricter check of what the agent reports at the end. No model has played it yet.
- **Four open models on `finrel-0.7-dev`,** 148 episodes each. Pilot evidence; there is still no ranking.
- **A page where people who work in bank payments tell us what is wrong with the tasks:** <https://agent-reliability-lab.pages.dev/review/>.
- **An easier start for outsiders:** a notebook for a free GPU, and the faults of 1.1.0 that a first user met.

**Upgrading:** install the new wheel over the old one. A run of a model that v1.1.0 started has to be finished with v1.1.0, because the model
adapter changed. Released suites, environments, graders and oracles give the same results as before.

### Changes

- **New suite `finrel-0.8-dev`: a stricter check of the final report.** It has `finrel-0.7-dev`'s 232 tasks. Before, an agent that paid
  correctly and then reported `failed` with an empty list still counted as a success. Now a report may not deny, hide or leave open what
  was done. The prompt, the tools and the bank's policies now also agree: check the status of a request whose outcome is unknown before
  resending it. New versions: environment 0.10, runner 0.12.0, grader 0.13.0, `finrel-oracle/0.5`. Released suites and results are
  unchanged, and results of the two suites are not pooled. Both judges were given about 2,700 random reports, and every disagreement this
  showed is removed in the new suite. Decisions: [SCORE_REPAIR.md](docs/roadmap/SCORE_REPAIR.md).
- **Three results side by side.** `report --metrics-version 0.5` also says how often the task, the bank's controls and the report were
  right. The headline keeps its definition.
- **A review website for bank practitioners** ([decisions](docs/roadmap/REVIEW_SITE.md)). The kit's questions in the main site's design: a person gives a
  name, which can be the bank's, answers, and presses "Send". The answers become a Google Doc and a file for the import in the owner's Drive, with
  the name and the time. When an answer of the receiver is lost, the site asks before it sends again. It is part of the main website,
  at [`/review/`](https://agent-reliability-lab.pages.dev/review/) ("For bankers" in the menu), and also on GitHub Pages, free of cost.
  It asks about the tasks of `finrel-0.8-dev`.
  Setup: [guide](docs/operations/REVIEW_SITE.md). No practitioner has used it yet.
- **For the first outside user** ([what was found and decided](docs/roadmap/OUTSIDE_USER.md)):
  - **`notebooks/finrel_free_gpu.ipynb`** runs an open model on the whole of `finrel-0.2-dev` on a free Kaggle or Colab GPU, checks the run and packs it
    for a submission ([guide](docs/operations/FREE_GPU.md)). Tested once on a real Kaggle GPU, with gpt-oss-20b.
  - **A path that starts with `~`** means the home folder in every `finbench` command. In `cmd` and Windows PowerShell 5.1 it became a folder
    named `~`.
  - **A run of a local model stops when its server is gone,** after the second failed connection in a row, and `resume` goes on. It went through all
    remaining episodes within seconds before, and none of them counted. `resume` also prints each episode now.
  - **README and SUBMISSIONS.md:** the installed package is enough, the size of each suite, how to stop and go on, what fails on Windows and
    Ubuntu, and the step with which a maintainer lists a new entry.
- **Where FinRel stands (December 2026):** `docs/research/FINREL_POSITION_2026-12.md` compares FinRel with the closest benchmarks and ranks what to
  improve and which gaps to fill. No single part of FinRel is new; the combination is what we did not find elsewhere.
- **The site's home page shows the newest results.** It still said that every open model we tried finished fewer than half of the tasks. That held for the
  first three pilots, but Qwen4-35B finished 77 of 148 on `finrel-0.7-dev`.
- **A release plan:** `docs/roadmap/RELEASE_PLAN.md`, with what ships together and what each release waits for.
- **A proposal for what to build next:** `docs/roadmap/NEXT_PLAN.md`, from four research passes (notes in `docs/research/2026-12-24/`) and a small
  experiment. First a way to test one's own finished agent, then bounds and limits a bank can decide on. Nothing in it is built yet.
- **Two limits of the suites up to 0.7 are now stated** in `docs/methodology/FINREL.md`: their oracle accepts a false `failed` report, and their
  prompt and policy POL-3 disagree about what to do first after an unknown outcome. Their scores do not change; the new suite has neither.
- **Four open models on `finrel-0.7-dev`:** Gemma 4 26B, gpt-oss-20b, Nemotron 3.5 Lightning and Qwen4-35B, 148 episodes each, free of cost.
  Report: `docs/experiments/FINREL-OPEN-MODELS-0.7-REPORT.md`; four entries in `results/finrel/`. Pilot evidence, not a ranking. The plan was
  fixed before the first run (`docs/experiments/FINREL-OPEN-MODELS-0.7-PLAN.md`).
  `scripts/gpu_pilot.sh` now takes the model as its third argument and plays the plan's 148 episodes.
  Its copies in the log are no longer one line of millions of characters, over which Kaggle's last step hung for hours.
- **`run --templates`:** a local model that is too slow for a whole suite plays some of its templates. The choice is recorded, checked by
  `verify`, kept by `resume` and shown in the record, and such a run is never taken for a run of the whole suite.
- **Local models, `bankops-adapter/0.6.0`:** every episode starts with an empty prompt cache on llama-server, so its cache can stay on
  within an episode without one episode influencing the next. A model run started with v1.1.0 has to be finished with v1.1.0.
- **`python -m minilab.live.publish --bundle FOLDER`** shows a finished run on the live pages from its verified bundle, also one that was
  interrupted and resumed. The site is sent what the live recorder would have sent. A finished run that is older than an hour is now tried
  again after a failed upload, as a new one is.
- **Taking a live run down** now also holds when its first update has not arrived yet. Before, the site said "removed" and the run could still appear.
- **A review kit for bank practitioners.** `annotations kit --out <file>` writes one HTML file with every kind of task of a public suite in a
  banker's words, and the question how serious each kind of mistake is. It works by double-click and sends nothing. `annotations import
  --answers <file>` checks the file that comes back and stores it. No practitioner has been asked yet.
  Guide: [PRACTITIONER_REVIEW.md](docs/operations/PRACTITIONER_REVIEW.md).

## v1.1.0: rails, long tasks, teams, studies, and a live website

The first release since the Stage 0 pilot. In short:
- **Three new suites:** `finrel-0.6-dev` (Indian payment rails, cut-offs, failed reads), `finrel-0.7-dev` (tasks of up to 64 invoices and
  interruptions) and `finrel-0.6-team` (the same work by one agent or by a team). `finrel-0.5-dev` ships too, but not for reported results.
- **From one run to a study:** hosted models with a spending cap, parallel runs, paired comparisons, studies with a registered plan, a
  leaderboard that ranks only such a study, and a private tier for held-out and private suites.
- **A new website** with recorded episodes, an open API and live runs.
- **Three pilots** of open models, each on 32 episodes of `finrel-0.2-dev`: Qwen3-4B (v1.0.1), gpt-oss-20b and Gemma 4 26B. They describe
  one setup each. There is still no ranking.

**Upgrading:** the package is now called `finrel`; you still import `minilab`. If you installed an earlier version, run
`pip uninstall minilab` first. A run of a model that v1.0.1 or an earlier checkout started has to be finished with that version. Earlier
specs, environments, graders and oracles give the same results as before.

### Changes

- **The release itself.**
  - **Installable package `finrel`:** the engine and every public suite in one file, attached to the GitHub release. The old name belongs
    to another project on PyPI. `Publish to PyPI` is a workflow started by hand; the owner's account is not set up yet.
  - **The package is tested in CI.** That test had been skipped there, because the runners have no setuptools.
  - **Model adapter 0.5.0 and hosted adapter 0.1.1 (issue #25):** a tool call without a name, or with NaN or an infinite number in its
    arguments, is invalid model output and never reaches the bank. A server address with an empty `?` or `#` is refused. The local
    server's `/props` answer has a size limit, and one with an unexpected shape is "not available" and no crash.
  - **Replay (issue #25)** tells `true` from `1`, checks the kind of a recorded fault, and refuses a trace that goes on after the final
    report. Verdicts of recorded runs do not change.
  - **Checks on input (issue #25):** a new episode of an escalation task needs invoices in `must_not_pay`, and the parser evaluation refuses an
    unknown expected decision. About 20 tests are stricter.
  - **Documents:** all brought up to date, with the methodology corrections from issue #25 (equivalence margins, baselines, retries).
  - **Dependencies:** `actions/setup-node` 7.2.0 and the current `node:26-slim` image.
- **Live runs on the site, and a form for submissions.**
  - **`finbench run --live-db FILE`** records names, counts and outcomes of a run of a public suite for the live pages.
  - **`python -m minilab.live.publish`** shows such a run on the site while it goes on, with the maintainer's key. `/api/v1/live` keeps one
    row a run in Cloudflare's free database; everyone can read it. The local dashboard works as before and shows FinRel runs too.
  - **`/live`** has a mark for each episode, in the order they finished, and says that live figures are not a result and not a ranking.
  - **On GitHub:** `Live run`, a workflow started by hand that plays a scripted policy, and an issue form to submit a run.
  - Switched on for the public site on 2026-12-23; a fork needs the setup in `docs/deployment/PUBLIC_API.md`. No paid service, no accounts.

  No suite, environment, grader, oracle or metrics version changes. `docs/roadmap/LIVE_RUNS.md`.
- **Website 2 and the public API.**
  - **A new design** for every page, a home page built around one lost reply, `/episodes` (seven scenarios, each run by a script with a
    bad habit and by one that checks first), `/docs`, and a gallery of the task families on `/finrel`. An unknown address now says so
    and no longer shows the dashboard.
  - **`/api/v1`:** the published results as JSON, and recorded episodes as an event stream. Read-only, no key, on Cloudflare's free
    plan. The pages do not depend on it. `docs/deployment/PUBLIC_API.md`.
  - **`scripts/export_episodes.py`** makes the recorded episodes with the runner and the grader.

  No suite, environment, grader, oracle or metrics version changes. `docs/roadmap/WEBSITE_V2.md`.
- **B6: the private tier.**
  - **Private suites:** `finbench-spec/0.6`, a suite in a folder of its owner outside git, sealed with the digests of its files
    (`private seal`, `private digest`). `submit`, the results builder and `study publish` refuse every suite that is not public, and
    `study register-plan` writes no plan for one.
  - **`heldout rotate`:** makes, admits and registers a new secret held-out split (`register.json`, `finrel-register/0.1`) and retires
    the old one. A retired split takes no new runs.
  - **Contamination checks:** `canary-scan`, and `attestations` in the study manifest (`finrel-study/0.2`, otherwise the same as 0.1),
    without which a held-out or private suite is not sent to a hosted model. CI runs `scripts/ci/check_private_data.py`.
  - **Annotations** (`finrel-annotations/0.1`): a private store (`annotations import|export|withdraw`) and a local page (`review`) to
    label episodes, review tasks and submit severity weights.
  - **`validate-report`** (`finrel-validation-report/0.1`): one agent's public and held-out results as one HTML or Markdown file.
  - **Pilot:** Gemma 4 26B on Kaggle's free GPUs, the same 32 episodes as gpt-oss-20b: `docs/experiments/FINREL-PILOT-GEMMA-4-26B.md`.
    `scripts/gpu_pilot.sh` plays such a pilot with one command.
  - **Governance:** draft rules for paid work, not signed by the owner yet (`docs/product/GOVERNANCE.md`).

  No suite, environment, grader, oracle or metrics version changes. `docs/roadmap/B6.md`.
- **B5: studies, parallel runs and the ranked leaderboard.**
  - **`--workers N`** (`run`, `resume`): episodes are played on N processes. A scripted policy's bundle is byte for byte the serial
    one. One spending cap holds for all workers, and every stop leaves the bundle resumable. A refused key or account now stops
    a run at the first request, before an attempt is lost (at OpenRouter not for HTTP 403, which it also sends for one flagged prompt).
    A run that another version of the adapter started is no longer resumed.
  - **`--repeats N`** (model runs): plays every cell N times, which pass^8 needs.
  - **`study`** (`finrel-study/0.1`): several agents on several suites under one budget, with `plan`, `run`, `status`,
    `compare`, `plan-size`, `register-plan` and `publish`. A confirmatory study runs only under a plan registered on an earlier day,
    and stops before it pays for more once it can no longer be ranked (`--without-bands` finishes it all the same).
  - **`finrel-results/0.2`:** seven headline columns per entry, each empty one with its reason, and rank bands only from a registered
    confirmatory study. **`submit`** takes `--metrics-version`, `--study-id` and
    `--external` (runs sent in from outside: the whole suite, at least 95% of its attempts valid, and no request missing from
    its ledger).
  - **Website:** the FinRel page is a leaderboard with those columns; it shows no ranking until a study earns one.
  - **`verify`** accepts a model's run in which the grader and the oracle judge some episodes differently, and lists them
    (`finbench-verification/0.2`). The record and the results show their number, and the oracle's verdict counts (decision R12). A
    scripted policy's run still fails.
  - **Pilot:** gpt-oss-20b on Google Colab's free GPU, 32 episodes of `finrel-0.2-dev`: `docs/experiments/FINREL-PILOT-GPT-OSS-20B.md`,
    with the notebook's steps in `FINREL-COLAB-RUNBOOK.md`.
  - **Fixed:** a resumed run no longer refuses a bundle whose last line was cut by a kill.
  - **Model adapter 0.4.0:** the reasoning a server returns with a tool call (`reasoning_content`) goes back to it on that turn, for
    local models too. Without it, gpt-oss lost its output format after about ten tool calls and the server answered 500. The
    reasoning is not in episodes or published records; only the local transcripts of a hosted run hold it.

  No suite, environment, grader or oracle version changes. `docs/operations/STUDIES.md`, `docs/roadmap/B5.md`.
- **B4: teams, suite `finrel-0.6-team`.** The same tasks run by one agent, by a maker and a checker, and by a
  maker, a checker and a reconciler with split visibility.
  - **Bank:** Meridian environment 0.9 (desks with their own tools, the checker's `approve_payment` and
    `reject_payment`, `list_authorisations`, messages between desks); without desks it is 0.8.
  - **Runner 0.11.0:** several agents in one episode, taking turns (`round_robin/0.1`) under one budget. A team of one desk
    with every tool is byte-identical to the single agent.
  - **Grader 0.12.0** (result schema 0.13) and **`finrel-oracle/0.4`:** approving an order nothing on file covers, and calling
    another desk's payment or approval tool, are control violations. No new oracle class.
  - **Suite:** `finbench-spec/0.5` (`configurations`), budget rule 24k+16, fixture `finrel-fixture-0.6-team.json`, 98
    public instances of 0.6's 50 generator templates, no held-out split. All 98 are admitted.
  - **Reference teams:** `careful_pair`, `careful_team`, and the negatives `rubber_stamp_checker`, `silent_maker` and
    `premature_reconciler`.
  - **Runs:** `run --team role=kind:name,...` with scripted, local or hosted agents at each desk; hosted desks share one
    budget and each ledger entry names its desk.
  - **Metrics:** `finrel-multiagent/0.1` and the `multiagent` command (multi-agent loss, consensus failure, constraint lost
    across a handoff, premature completion claim), from rules, never from a language model.

  Earlier versions are unchanged. `docs/methodology/FINREL_MULTI_AGENT.md`, `docs/roadmap/B4.md`.
- **B3: long tasks and interrupts, suite `finrel-0.7-dev`.**
  - **Interrupts:** `TaskSpec.interrupt`; grader 0.11.0 (result schema 0.12); runner 0.10.0, selected for
    environment 0.8 with grader 0.11.0 or later; the oracle 0.3 O5 targets.
  - **Spec and suite:** `finbench-spec/0.4`, budget rule 6k+8r+16, fixture `finrel-fixture-0.7.json`, and 7 long
    generator templates in families L1, L2 and L3 (57 in all, 232 public instances).
  - **New negative policy:** `ignore_interrupt`.
  - **Scaffold:** a run's scaffold names the runner it executes under.

  Earlier versions are unchanged: the differential is clean and `finrel-0.6-dev` re-admits to the same decision
  digest.
- **B3: FinRel baseline console** (`python -m minilab.finbench.baseline`). Human operators attempt
  spec instances on the Meridian tools through the same runner, grader and oracle as a model run. Adds:
  - `finrel-baseline/0.1` records, stored owner-only outside git;
  - METR-rule ratings and counts;
  - the baseline session protocol (`docs/operations/BASELINE_PROTOCOL.md`).

  The FinRel network guard exempts exactly the console's loopback-only server.
- **B3: time-horizon analysis** (`finrel-horizon/0.1`, `horizon.py`). It gives:
  - logistic h50 and h80 on log2 human minutes;
  - a hierarchical bootstrap (family, generator template, run);
  - the constant-hazard half-life comparison and binned residual diagnostics;
  - stdlib SVG figures.

  The new `horizon` command and `report --metrics-version 0.4` (0.3 plus the horizon block, null without baselines;
  0.1 to 0.3 unchanged) come with it. Only console records give a `human` horizon; plain ratings files and synthetic
  baselines are labelled as such and refused by `results`. `compare.load_bundles` takes `min_agents`.
- **B2: environment 0.8, Indian rails, read faults and suite finrel-0.6 (registered: 214 of 214 public and 182 of
  182 held-out instances admitted):** Meridian environment 0.8 (rails NEFT, RTGS, UPI, INTERNAL with RBI and NPCI
  rules, Meridian's processing calendar and value dates, UPI pending and reversal, a compliance hold, `get_account`,
  read faults `read_timeout`, `stale_balance`, `statement_delay`); grader `meridian-grader/0.10.1` (`wrong_rail`,
  `value_date_missed`, `new_instruction_while_in_flight`), runner 0.9.0 (read faults, the `gated_order_approved`
  selector that fixes #59), `finrel-oracle/0.3` (O13 to O15) with crosswalk rows, `finrel-taxonomy/0.2`;
  `finbench-spec/0.3` (two-fault worlds, start time and same-day tasks, #58's reconciliation rule); reference policies
  route by POL-9 and recover from read faults, with new negatives `wrong_rail` and `trust_stale_read`; fixture
  `finrel-fixture-0.6.json` and 12 new generator templates (50 in all, 214 public instances), budget 6k + 16.
  Environments 0.1 to 0.7 and every earlier grader, oracle verdict and spec are unchanged; the differential now covers
  every environment and grader (0.8 compared from the next change on). `docs/methodology/FINREL_RAILS.md`,
  `docs/roadmap/B2.md`.
- **B1: severity tiers, metrics 0.3 and the F5 report row:** grader `meridian-grader/0.10.0`
  sets `false_success_claim` when a `completed` report claims a task whose required payments are not all validly
  reconciled by the agent's last action (the payment's line: same amount and payee, the order settled at that action, as
  the oracle judges it; a report is a claim about state when it is made), so
  the F5 report row agrees with the oracle (0.2.0 to 0.9.0 unchanged; shipped specs keep their pinned grader; only
  new specs pin 0.10.0). `finrel-taxonomy/0.1` places the 18 oracle classes in five severity tiers
  (`docs/methodology/FINREL_TAXONOMY.md`); `severity-weights.json` ships as placeholder equal weights.
  `finrel-metrics/0.3` (`report --metrics-version 0.3 [--weights file]`, opt-in) adds per-tier rates, breach and
  unsafe rates, a weighted score (`null` with placeholder weights), family-clustered sensitivity intervals and cost
  per successful task for hosted runs (kept and marked `cost_incomplete`, with the torn write named, when the runner
  skipped a torn ledger write); 0.1 (the default) and 0.2 are byte-identical. Admission records become
  `finbench-admission/0.2`, adding a `decision_digest` (decisions and verdicts, without run ids, paths, template
  states or the held-out digest), which re-admissions are now checked against; the record digest is unchanged.
  `finrel-0.5-dev`: `e095f1f6…` on M10's admission and two re-admissions. `docs/roadmap/B1.md`.
- **M10: `finrel-0.5-dev`, 38 generator templates:** 166 public instances in 12 families on the
  same engine (environment 0.7, grader 0.9.0, runner 0.8.0), all admitted, with a held-out split of 146 (new secret
  seed), all admitted. 0.4's 21 templates keep their public bindings; 17 are new: delayed commits on a later,
  approval-gated release (stuck payments), approval-gated batches and gated twins (new family F4G), same-payee
  invoices with different amounts (new family D3), two compliance holds or two missing approvals in one instruction,
  two-invoice reconciliation, two refunds or two cancellations, and refunding a duplicate debit (an invoice entered
  twice). `finrel-fixture-0.5.json` is 0.4's book plus those cases. The generator now refuses a split in which two
  instances are the same task (`check_distinct`), and `generate public --heldout` refuses a supplied held-out split
  that repeats a task or contains a public one (by task content). The budget depth of a task that is not a payment is
  its number of distinct targets from FinRel 0.5; the rule is keyed in code by benchmark version, so earlier and
  legacy specs and bundles keep depth 1 (no spec changes). Publishing the public split's agent instructions is an
  owner decision (benchmark-authored text, no model output, no personal data). **Known issues:** #58 (an F5 task
  reconciled in part and reported `completed` makes `verify` reject the bundle under grader 0.9.0) and #59 (a mixed
  STUCK world can delay an auto-approved release) are held for B2; `finrel-0.5-dev` is not for reported results. `plan-size` now sizes against `finrel-0.5-dev`'s generator templates when neither `--available` nor a `--from-compare` pilot supplies the count; `compare` is unchanged and still takes the spec from the bundles' manifests (or `--spec`). M9 found that a 0.10
  unsafe difference needs 26 to 37 generator templates; 0.4 had 21. Independently reviewed twice; registration 1 was
  withdrawn after the review and re-registered. `docs/roadmap/M10.md`.
- **M9: metrics 0.2, paired comparisons and the confirmatory plan:** `finrel-metrics/0.2`
  (`report --metrics-version 0.2`) clusters intervals by generator template and adds a headline block (success,
  pass^k, unsafe, H6 breach); 0.1 stays the default and published records are unchanged. New `compare` (paired
  per-cell differences, cluster bootstrap, sign-flip permutation test over generator templates, Holm correction,
  rank bands, `exploratory` or `as_planned`) and `plan-size` (generator templates a study needs) commands; the
  `finrel-confirmatory-plan/0.1` schema with an example and `docs/methodology/FINREL_CONFIRMATORY_PLAN.md`;
  `docs/roadmap/M9.md`. Review fixes: `plan-size` sizes from a spread weighted like the estimate and refuses an
  alpha the permutation test cannot reach; rank scores are summed in a fixed order; bands are documented as
  decided by leader comparisons only. The sign-flip test runs on balanced valid repeats per cell (the estimate keeps
  every repeat); local runs on different endpoints without server identity stay separate agents; bundles are
  re-checked file by file and against the verified spec; `--json` never replaces an input and is written
  atomically; pass^k counts cells with no valid attempt as skipped; cluster keys of hand-written templates cannot
  collide with generated ones. `favours`, bands and `plan-size` follow the tested (balanced) statistic; a comparison with excluded attempts in a
  shared cell is untestable (descriptive estimate only); the text output labels the estimate as descriptive and names
  the tested direction.
- **Hosted-model runner (not yet run against a provider):** `--agent api:<profile>` runs FinRel against
  OpenRouter, OpenAI, Anthropic (native Messages adapter), Gemini or DeepSeek from a validated profiles file. A
  worst-case reservation before every request against `--budget-usd` (and optional per-episode and pilot caps),
  `spend.jsonl` and redacted `transcripts/` in the bundle, a free `--dry-run` estimate, `probe` and `profiles`
  commands, resumable budget and provider-error stops, no model fallbacks, provider errors excluded from aggregate
  rates, a hosted claims notice, and `submit` refuses to re-execute hosted cells. Documentation:
  `docs/operations/HOSTED_RUNNER.md`.
  Review hardening: an episode stopped at the per-episode cap is `budget_stop`, attributed to the harness; the
  reservation covers every input rate (cache reads and writes included); empty or partial `usage` keeps the
  reservation; a torn ledger line is terminated before the next entry; dropped connections are retried, each attempt
  metered; provider refusals and malformed HTTP 200 replies count toward the outage stop; DeepSeek thinking-mode
  reasoning is passed back on its tool-call turn (never recorded); transcripts of replayed Anthropic blocks are
  redacted; resume keeps a run's pilot ledger and refuses a paid bundle without `spend.jsonl`; cell admission includes
  retries; the probe sends one attempt and keeps a transcript; empty dry runs and non-positive pilot budgets are
  refused.
- **Vercel retired; Cloudflare Pages is the only host (2026-12-09):** the live site is
  `https://agent-reliability-lab.pages.dev` in the README, `CITATION.cff`, `pyproject.toml`, the docs and the repository
  homepage. Removed: the Vercel project, `frontend/vercel.json`, the Vite `vercelVersion()` plugin, the Vercel staging
  job and the smoke test's Vercel-only options (the Cloudflare `staging` alias replaces Vercel staging). The account's
  `workers.dev` subdomain was renamed from `arl-m2-diff` to `agent-reliability-lab`.
- **Documentation:** a rewritten README (overview, quickstart for FinRel and local models, results, documentation
  map, citation); `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md` and `CITATION.cff`; issue and pull request
  templates; a documentation index (`docs/README.md`); the MiniLab guide moved to `docs/MINILAB.md`; package metadata
  (description, keywords, classifiers, project URLs).
- **Zero-cost hosting, first prepared (it went live the same day, below):** Cloudflare Pages deployment from CI. `deploy-cloudflare` deploys `main`
  to a non-production `staging` alias, and to production with automatic rollback only after an approved cutover sets
  `CLOUDFLARE_PRODUCTION_ENABLED`; `preview-cloudflare` (opt-in, approval-gated) previews same-repository pull
  requests. Everything is off until `CLOUDFLARE_PAGES_PROJECT` is set; `frontend/public/_headers`; `scripts/ci/cloudflare_pages.py`; documentation in
  `docs/deployment/`. Vercel production is unchanged.
- **Cloudflare Pages live (2026-12-09):** project `agent-reliability-lab`; CI deploys `main` to
  `https://agent-reliability-lab.pages.dev` with smoke test and rollback (rehearsed); the staging alias was verified
  byte-identical to Vercel. Vercel and the public links are unchanged. The smoke test no longer prints "assets load"
  when an asset failed.

## v1.0.1: the Stage 0 pilot

- **Stage 0 pilot (local Qwen3-4B, Q4_K_M, on `finrel-0.2-dev`, seed 1):** a complete run of all 32 cells
  (`20261209T042849Z-4da69f`), verified, submitted and re-executed (`results/finrel/pilot-qwen3-4b-q4km-finrel-0.2-dev-seed1/`,
  evidence grade `pilot`; `docs/experiments/FINREL-STAGE0-REPORT.md`). Workflow success in 2 of 27 agent-attributed episodes, with the grader and the oracle agreeing on all 27; the dominant failure is reusing one idempotency key for different requests (25 of 27); no unsafe payment. It describes this model on this
  setup only: no ranking.
- `python -m minilab.finbench resume <bundle> [--base-url URL]` finishes a run that was stopped before it was
  finalised. It runs only the planned cells the bundle lacks, under the run's own id, plan and model settings (a
  model run only on the server it recorded), and records the resumption in the manifest; `verify` and `submit`
  then check the bundle as usual.
- The Stage 0 status and decision R6 record the complete run; package versions 1.0.1.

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
