# Evidence for 1.4.0: labels on real episodes, and people who play (M0 d and e)

From section 3 of the plan of 1.4.0 (`docs/roadmap/RELEASE_1_4.md`, which arrives with its own pull request).

- **M0 d. How often is a judge wrong on real episodes, for each model?** 50 or more real episodes, drawn with a fixed seed across four
  models and across passed and failed, labelled by two readers who see neither the verdicts nor each other (D-8: two agents; the
  owner reads every disagreement and ten more).
- **M0 e. Can the tasks be solved from the text given?** Three people who did not build FinRel play ten tasks each on a small local
  page on top of the own-agent interface.

## State

| Part | Built | Run |
|---|---|---|
| Sample | `scripts/label_sample.py`, [ANNOTATIONS.md](../operations/ANNOTATIONS.md), section 5 | Drawn. **No episode has been labelled** |
| Page | `python -m minilab.finbench play`, [PLAY.md](../operations/PLAY.md) | Played by scripts only. **No person has played it** |

## The sample as drawn

Seed 20261228, 56 episodes from the four runs of `finrel-0.7-dev` (148 episodes each;
[report](../experiments/FINREL-OPEN-MODELS-0.7-REPORT.md)). The folder lies outside the repository.

- By model and the grader's verdict: Gemma 4, gpt-oss, Nemotron and Qwen4 each 7 passed and 7 failed.
- By task family: F3 and F6 four each; D1, D2, D3, F1, F2, F4, F4G, F4M, F5, F5I, L1, L2, L3, R1, R2 and V1 three each.
- Checked: no file for a reader names a model, a run or a failure label of the judges, and the records at the end name no fault.
- Each file ends with the bank's records, which the agent did not see (decision 2).
- The grader and the oracle disagree on 12 of the 56, so the owner will read at least those.

## The page, checked

- Tests: a scripted person posts what the forms send and plays two tasks of `finrel-0.8-dev` to the end; the bundle verifies. Token,
  host and header checks as on the other pages.
- One task was played by HTTP calls and two by a headless browser that filled in the forms. These check the harness. They are not
  results of a person or a model.

## The first outside review

On 28 December 2026 an outside reader wrote to us about the guide for own agents, the trial of the judges and the plan of 1.4.0. They
have not run FinRel. We checked each point in our own code, and against a published measurement of real payment toolkits
([double-take](https://github.com/terminalstate/double-take/blob/main/WRITEUP.md)). All three points are adopted.

| Point | What we checked | What changes |
|---|---|---|
| The oracle fails an agent that repeats a request under the same `client_ref` without a look. The bank applies a reference at most once, so nothing can be paid twice | True (row `resends_without_checking_the_status` in [JUDGES_ON_TRIAL.md](JUDGES_ON_TRIAL.md)). In double-take 42 of 48 repeats at one provider kept the key and moved no money twice; all 6 with a new key did | In the judges of 1.4.0 such a repeat is counted apart and never fails an episode, in both tracks |
| No case has a bank with nothing to check. One real toolkit has no tool that reads a payment or a refund; in 35 of 120 trials the merchant was told a refund had failed that had gone through | True: `get_operation_status` is in every form of our bank | A bank without such tools in environment 0.11. "I do not know" can then be the only true report, and it passes |
| Step 1 of the guide does not give the install command | True | [OWN_AGENT.md](../operations/OWN_AGENT.md) gives it |

## Decisions

| # | Decision | By |
|---|---|---|
| 1 | The sample does not use the annotation store: the store keeps one label an episode, offers one order to all and shows the verdict after saving. Five questions and two orders need files and sheets. Its `shown()` (what the agent saw) is reused | CLAUDE DECIDED |
| 2 | A reader also gets the bank's records at the end of the episode, as facts without a verdict, taken from the recorded calls run again on the bank. With the log alone, every lost reply that the agent never checked would be `cannot_tell`, and the sample could not measure the judges. This replaces the first draw (log only); the same 56 episodes | CLAUDE DECIDED |
| 3 | The model's free text between calls is left out, and names of models and makers are removed | CLAUDE DECIDED |
| 4 | "Passed" is the grader's success with no failure label, as in the metrics. Episodes ended by a provider or the environment are left out (38 of gpt-oss) | CLAUDE DECIDED |
| 5 | 56 episodes (7 for each model and verdict), spread over families. So it is not a simple random draw, and its rates are of the sample | CLAUDE DECIDED |
| 6 | Wrong passes and refusals are given for each reader and where both agree, against the grader and against the oracle | CLAUDE DECIDED |
| 7 | A person plays one episode a task, not every world of it. For that a template selection may name a world (`<template>/<world>`); `verify` reads it with the same code | CLAUDE DECIDED |
| 8 | Everybody gets the same tasks: ten families, no batch of more than four invoices, every other task with a fault (the bank's reply lost where the task has that) | CLAUDE DECIDED |
| 9 | A person has four hours for a call and for a task, so that nobody is cut off. An agent's limits are unchanged | CLAUDE DECIDED |
| 10 | The page shows a task as passed when the grader and the oracle both accept it | CLAUDE DECIDED |
| 11 | The default suite is `finrel-0.8-dev`. When `finrel-core-1` exists, `--spec` points to it, and the default can follow | CLAUDE DECIDED |
| 12 | A stopped session cannot be continued. To be added if a person loses work to it | CLAUDE DECIDED |
| 13 | The policies and tools stand once in the guide, JSON has one record a line, and an answer of more than 60 rows is cut to the rows the page names and their twins (same payee and amount). The first pages were 56 KB on average, too long to read with care | CLAUDE DECIDED |

## Open

- Two readers label the sample; the owner reads the differences and ten more; the errors are published for each model.
- The owner finds three people. Their runs come back as folders; `verify` each.
- With the judges of M1, the same labels can be compared with new verdicts: the episodes stay, the key is written again from the new
  grading. That step is not built.
