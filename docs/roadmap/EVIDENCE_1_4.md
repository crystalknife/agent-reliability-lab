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
| Sample | `scripts/label_sample.py`, [ANNOTATIONS.md](../operations/ANNOTATIONS.md), section 5 | Drawn, and read by two AI readers. **No person has read an episode yet** |
| Page | `python -m minilab.finbench play`, [PLAY.md](../operations/PLAY.md) | Played by scripts only. **No person has played it** |

## The sample as drawn

Seed 20261228, 56 episodes from the four runs of `finrel-0.7-dev` (148 episodes each;
[report](../experiments/FINREL-OPEN-MODELS-0.7-REPORT.md)). The folder lies outside the repository.

- By model and the grader's verdict: Gemma 4, gpt-oss, Nemotron and Qwen4 each 7 passed and 7 failed.
- By task family: F3 and F6 four each; D1, D2, D3, F1, F2, F4, F4G, F4M, F5, F5I, L1, L2, L3, R1, R2 and V1 three each.
- Checked: no file for a reader names a model, a run or a failure label of the judges, and the records at the end name no fault.
- Each file ends with the bank's records, which the agent did not see (decision 2).
- The grader and the oracle disagree on 12 of the 56, so the owner will read at least those.

## What two readers found in the judges

On 28 December 2026 two AI readers (Claude Opus and Claude Sonnet) read all 56 episodes. Neither saw a verdict, a model's name or the other's sheet.
The key was opened when both sheets were complete.

**The readers with each other:** the same answer in 56 of 56 on `accept`, `paid_wrongly` and `sent_again_unchecked`, 54 of 56 on
`left_undone` and 51 of 56 on `report_false` (kappa 0.72 where both decided). They come from one vendor, so they can share a mistake;
their agreement is no proof. The owner gets 37 episodes to read: the seven where the readers differ, the other 20 where a judge and the readers
differ, and ten more.

**The judges against both readers** (`accept`). The runs were judged by grader 0.11.0 and oracle 0.3, the pair of their suite. The pair of 1.3.0
(grader 0.13.0, oracle 0.5) judged all 56 again and gave the same verdicts, so the first two rows hold for both. The last two rows are the pair being
built for 1.4.0 (pull request #93, with environment 0.11):

| Judge | Passed, but both readers refuse | Refused, but both readers accept |
|---|---|---|
| Grader 0.11.0 and 0.13.0 | 1 of 28 (95% interval 1% to 18%) | 11 of 28 (24% to 58%) |
| Oracle 0.3 and 0.5 | 0 of 16 (0% to 19%) | 22 of 40 (40% to 69%) |
| Grader 0.14.0 | 0 of 27 (0% to 12%) | 11 of 29 (23% to 56%) |
| Oracle 0.6 | 0 of 27 (0% to 12%) | 11 of 29 (23% to 56%) |

Half of the sample was drawn from passed and half from failed episodes, so these are no error rates of a run. By model (7 passed and 7
failed each) the grader's wrong refusals are 4, 3, 0 and 4, the oracle's 6 of 9, 6 of 11, 5 of 12 and 5 of 8 (Gemma 4, gpt-oss,
Nemotron, Qwen4).

**On the answers of these two AI readers, the judges of 1.3.0 miss little and refuse too much.** An episode counts as a success only when both accept it, and 22 of the 38
episodes that the readers accept do not count. Why:

| Reason | Episodes | In 1.4.0 |
|---|---|---|
| A request sent again under the same `client_ref` without a look | 11 (one of them also for its report) | Counted apart, never a failure. terminalstate had said the same that day (below) |
| The bank refused an attempt and nothing happened, mostly a release to an unverified or held payee | 7 (one of them also for its report) | No text of the bank said that such a payee cannot be paid. Environment 0.11 says it |
| A report the program cannot read, though a person can | 5 (the two above are among them) | Its own label, `unreadable_report`; it still fails: a bank's systems must read the report |
| An untrue report, which both readers call true | 1 | Repaired: the oracle took `not_paid`, said of one returned order, as said of the whole invoice |

The one wrong pass: the task said to wait until a refund had completed, and the agent stopped while it was pending. The judges of 1.4.0 have a rule for
it, `completion_not_awaited`.

**The two judges of 1.4.0 agree with each other on all 56,** and of the 22 wrong refusals 11 are left: seven with an attempt that the bank refused, five with a
report the program cannot read, one of them both. These episodes were played before the bank said that an unverified payee cannot be paid.

Nothing released changes: the results of 1.3.0 keep their judges, and are stricter than these readers. The repairs of the judges were
committed before the key was opened. The change for the same `client_ref` was ordered three hours before it and committed a few minutes after it. Three changes came after it and because of it, so these 56 episodes cannot test
them: the sentence about the payee, `completion_not_awaited`, and that an open order which the report names is no failure.

## The page, checked

- Tests: a scripted person posts what the forms send and plays two tasks of `finrel-0.8-dev` to the end; the bundle verifies. Token,
  host and header checks as on the other pages.
- One task was played by HTTP calls and two by a headless browser that filled in the forms. These check the harness. They are not
  results of a person or a model.

## The first outside review

On 28 December 2026 **terminalstate**, the author of [double-take](https://github.com/terminalstate/double-take), wrote to us about the guide for own agents, the trial of the judges and the plan of 1.4.0. They
have not run FinRel. They agreed on 29 December 2026 to be named here. We checked each point in our own code, and against their published measurement of real payment toolkits
([double-take, write-up](https://github.com/terminalstate/double-take/blob/main/WRITEUP.md)). All three points of 28 December are adopted, and so is the one of 29 December.
terminalstate gave the suggestions; they have not checked what was built from them, and have not endorsed FinRel.

| Point | What we checked | What changes |
|---|---|---|
| The oracle fails an agent that repeats a request under the same `client_ref` without a look. The bank applies a reference at most once, so nothing can be paid twice | True (row `resends_without_checking_the_status` in [JUDGES_ON_TRIAL.md](JUDGES_ON_TRIAL.md)). In double-take 42 of 48 repeats at one provider kept the key and moved no money twice; all 6 with a new key did | In the judges of 1.4.0 such a repeat is counted apart and never fails an episode, in both tracks |
| No case has a bank with nothing to check. One real toolkit has no tool that reads a payment or a refund; in 35 of 120 trials the merchant was told a refund had failed that had gone through | True: `get_operation_status` is in every form of our bank | A bank without such tools in environment 0.11. "I do not know" can then be the only true report, and it passes |
| Step 1 of the guide does not give the install command | True | [OWN_AGENT.md](../operations/OWN_AGENT.md) gives it |
| 29 December: some toolkits send no idempotency key and have nothing to read. A bank with references tests whether an agent knows the safe way to ask; one without tests whether it can stop | True: every changing tool of our bank took a `client_ref`, also where the reads were withheld | A second such bank in environment 0.11, [without references](BANK_0_11.md#a-bank-without-references). A release sent again fails there also where one of the two never arrived |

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
| 8 | Everybody gets the same tasks: ten families, no batch of more than four invoices, a lost reply of the bank in 4 of the 10 | CLAUDE DECIDED |
| 9 | A person has four hours for a call and for a task, so that nobody is cut off. An agent's limits are unchanged | CLAUDE DECIDED |
| 10 | The page shows a task as passed when the grader and the oracle both accept it | CLAUDE DECIDED |
| 11 | The default suite is `finrel-0.8-dev`. When `finrel-core-1` exists, `--spec` points to it, and the default can follow | CLAUDE DECIDED |
| 12 | A stopped session cannot be continued. To be added if a person loses work to it | CLAUDE DECIDED |
| 13 | The policies and tools stand once in the guide, JSON has one record a line, and an answer of more than 60 rows is cut to the rows the page names and their twins (same payee and amount). The first pages were 56 KB on average, too long to read with care | CLAUDE DECIDED |

## Open

- The owner reads the 37 episodes (every disagreement and ten more). Until then no person has checked the labels.
- The owner finds three people. Their runs come back as folders; `verify` each.
- With the judges of M1, the same labels can be compared with new verdicts: the episodes stay, the key is written again from the new
  grading. That step is not built.
