# P2: a result to decide on

**Status:** built on 28 December 2026 on the branch `feat/p2-decision`. Not merged, not released. How to use it: [the guide](../operations/DECISION.md).

## What it is
`python -m minilab.finbench decide` reads a verified run and answers in one of two ways. With `--limits` it holds the run against limits that three people agreed and
wrote down before the run: **pass**, **fail** or **not enough evidence**. With `--before` it holds the run against an earlier one: **better**, **worse**, **not worse**
by more than a margin, or **cannot tell**, with every task that broke. No released suite, judge, measure or record changes: `decide` writes its own small files
(`finrel-decision/0.1`), and reads limits in its own format (`finrel-limits/0.1`).

## Done when

| | Condition | State |
|---|---|---|
| 1 | A careless scripted agent that pays twice fails, and the decision names the payment | Done, in the tests: `naive_retry` on two tasks fails on `money_lost`, with the payment order, invoice and amount |
| 2 | The careful scripted agent on the full development suite gets no more than the evidence allows | Done on 28 December. The whole suite (678 episodes, one seed): "at most 52 of 1,000 tasks lose money", **pass** at a limit of 0.06, decided in 111 seconds. On the quick selection (105 episodes, no loss either) the answer is not enough evidence, because a selection cannot pass |
| 3 | The bound holds in at least 95% of simulated runs | Done for the stated model, see below. One simulated cell reads 0.948 where the computed value is 0.950: simulation noise |
| 4 | Faster judging without changing any result | Done. The 105 episodes of the quick selection give byte-identical records (measures 0.1 and 0.5 written into one file each and compared). See below for the time |

## The bound
The unit is the **situation**, one of the 57 kinds of task in `finrel-0.8-dev`. A situation's value is the share of its episodes with the outcome, between 0 and 1, and
every situation counts the same. Tasks of one situation may depend on each other in any way. The bound is Hoeffding's (1963, theorem 1): for independent values
between 0 and 1 with average true mean p, the chance that their mean is m or less, below p, is at most `exp(-n KL(m, p))`. The one-sided 95% upper bound is the
largest p for which this is still at least 0.05. The lower bound is the same applied to one minus the values. It needs no assumption inside a situation, works for
shares and not only for yes or no, and with no case at all it is exactly the Clopper-Pearson bound: 52 of 1,000 for 57 situations, 154 for 18.

What was not chosen:

| Method | Why not |
|---|---|
| Every task counted as independent | Covers the true rate in as few as 43 of 100 runs when tasks of a situation fail together (column "every task alone") |
| Resampling situations (the interval `report` prints) | Without any case it says 0 to 0, so it misses whenever no loss happened to be seen (column "resampling": an upper limit on its coverage) |
| Clopper-Pearson on the number of situations with any case | Valid for a rare bad outcome, and tighter when whole situations fail: after one, two and three of 57 it gives 81, 107 and 131 of 1,000, ours 97, 129 and 157. But for full success it counts a situation as failed after one failed task, and then shows almost nothing |

**Simulation** (`PYTHONPATH=src python scripts/coverage_simulation.py`, 2,000 runs a row, about 50 seconds; a fast form is in the tests). Each situation gets its own
loss rate with the given true mean; "clustering" is the correlation of two tasks of one situation (0: none, 1: all or nothing). Situations hold 3 to 48 tasks.

| situations | true rate | clustering | bound | every task alone | resampling (at most) |
|---|---|---|---|---|---|
| 57 | 0.001 | 0 | 1.000 | 1.000 | 0.561 |
| 57 | 0.001 | 0.2 | 1.000 | 1.000 | 0.265 |
| 57 | 0.001 | 0.7 | 1.000 | 1.000 | 0.108 |
| 57 | 0.001 | 1 | 1.000 | 1.000 | 0.061 |
| 57 | 0.01 | 0 | 1.000 | 0.985 | 1.000 |
| 57 | 0.01 | 0.2 | 1.000 | 0.791 | 0.953 |
| 57 | 0.01 | 0.7 | 1.000 | 0.508 | 0.660 |
| 57 | 0.01 | 1 | 1.000 | 0.427 | 0.427 |
| 57 | 0.0513 | 0 | 1.000 | 0.993 | 1.000 |
| 57 | 0.0513 | 0.2 | 1.000 | 0.807 | 1.000 |
| 57 | 0.0513 | 0.7 | 1.000 | 0.605 | 1.000 |
| 57 | 0.0513 | 1 | 0.948 | 0.555 | 0.948 |
| 57 | 0.1 | 0 | 1.000 | 0.991 | 1.000 |
| 57 | 0.1 | 0.2 | 1.000 | 0.838 | 1.000 |
| 57 | 0.1 | 0.7 | 0.998 | 0.644 | 1.000 |
| 57 | 0.1 | 1 | 0.983 | 0.648 | 0.998 |
| 57 | 0.3 | 0 | 1.000 | 0.989 | 1.000 |
| 57 | 0.3 | 0.2 | 1.000 | 0.803 | 1.000 |
| 57 | 0.3 | 0.7 | 0.999 | 0.699 | 1.000 |
| 57 | 0.3 | 1 | 0.992 | 0.678 | 1.000 |
| 57 | 0.6 | 0 | 1.000 | 0.994 | 1.000 |
| 57 | 0.6 | 0.2 | 1.000 | 0.826 | 1.000 |
| 57 | 0.6 | 0.7 | 0.999 | 0.701 | 1.000 |
| 57 | 0.6 | 1 | 0.988 | 0.664 | 1.000 |
| 18 | 0.001 | 0 | 1.000 | 1.000 | 0.238 |
| 18 | 0.001 | 0.2 | 1.000 | 1.000 | 0.085 |
| 18 | 0.001 | 0.7 | 1.000 | 1.000 | 0.037 |
| 18 | 0.001 | 1 | 1.000 | 1.000 | 0.022 |
| 18 | 0.01 | 0 | 1.000 | 1.000 | 0.925 |
| 18 | 0.01 | 0.2 | 1.000 | 1.000 | 0.621 |
| 18 | 0.01 | 0.7 | 1.000 | 1.000 | 0.292 |
| 18 | 0.01 | 1 | 1.000 | 1.000 | 0.154 |
| 18 | 0.0513 | 0 | 1.000 | 0.995 | 1.000 |
| 18 | 0.0513 | 0.2 | 1.000 | 0.821 | 0.993 |
| 18 | 0.0513 | 0.7 | 1.000 | 0.564 | 0.830 |
| 18 | 0.0513 | 1 | 1.000 | 0.473 | 0.594 |
| 18 | 0.1 | 0 | 1.000 | 0.990 | 1.000 |
| 18 | 0.1 | 0.2 | 1.000 | 0.798 | 1.000 |
| 18 | 0.1 | 0.7 | 1.000 | 0.574 | 0.971 |
| 18 | 0.1 | 1 | 1.000 | 0.432 | 0.850 |
| 18 | 0.3 | 0 | 1.000 | 0.991 | 1.000 |
| 18 | 0.3 | 0.2 | 1.000 | 0.823 | 1.000 |
| 18 | 0.3 | 0.7 | 0.999 | 0.662 | 1.000 |
| 18 | 0.3 | 1 | 0.992 | 0.646 | 0.999 |
| 18 | 0.6 | 0 | 1.000 | 0.992 | 1.000 |
| 18 | 0.6 | 0.2 | 1.000 | 0.809 | 1.000 |
| 18 | 0.6 | 0.7 | 0.997 | 0.685 | 1.000 |
| 18 | 0.6 | 1 | 0.997 | 0.672 | 1.000 |

With clustering 1 the coverage can be computed instead of simulated. Over every true rate from 0.001 to 0.999 it is never below 0.9507 (18 situations), 0.9523 (57)
or 0.9521 (120).

**Two limits of this proof.** The situations were chosen by hand: the bound is about "situations like these", taken as if drawn at random, which they were not. And
situations of one family may fail together; the decision therefore also prints the bound with only the families as independent.

## Faster judging
An episode was executed three times or more: replayed for the grader's record, executed by the second judge (the oracle) to verify, and executed by the oracle again
for the measures, plus again for two rare cross-checks. Now the oracle executes once and hands the result on: for the 105 episodes of the quick selection, 105 oracle
executions instead of 227. `report` took 149 s instead of 185 s (measures 0.1) and 137 s instead of 172 s (0.5), one run each on a busy 4-core PC, about 20% less.
`compare` hands on in the same way. The replay stays: it is the grader's own execution and checks fields that the oracle does not, so merging them would weaken
`verify`. The bank's copy of its state before each change (`_atomically`) is left as it is.

## What an independent review found
On 28 December an agent that had not written this read it and tried it. Its own implementation of the bound gave the same numbers. It found, and each is corrected with a test:
- **`decide --limits` crashed on a nearly perfect run,** by a division by zero, and the crash's exit code meant "fail". With one seed, one bad episode in the whole suite was enough in 63% of draws.
  3,600 random draws with one to 60 bad episodes now all end in an answer, and the 1,200 of them with a limit of zero all say fail.
- **`--before` did not look at bypassed controls** and did not say so.
- Smaller: a payment that was made and came back was not listed; limits written after the run were mentioned in the files only; limits that nothing could break were taken; a run could
  be compared with itself.

A second reviewer, who read only these repairs, found that a fault while the pages are written still ended with "fail". Now the pages are written before an answer is printed.

## Decisions
All are **CLAUDE DECIDED**.

| # | Decision | Why |
|---|---|---|
| DE-1 | The unit is the situation, and every situation counts the same | Tasks and seeds of one situation are not independent evidence, and one family of batches is a third of all episodes |
| DE-2 | Hoeffding's bound for means of values between 0 and 1, the same for every measure | See "The bound" |
| DE-3 | Pass: the bound is inside the limit. Fail: the opposite 95% bound is outside it. Else not enough evidence | A limit is called broken only if the run shows it, not by chance of one task. One double payment in 57 situations fails a limit of zero, not a limit of 0.001. A limit of zero is broken by any case for certain, so there the case itself decides, not the bound, which is too small for a computer's numbers |
| DE-4 | "Money lost or paid wrongly" is tier T1 of the released severity list; a payment without approval is under the optional `control_bypassed` (tier T2) | One definition of "money lost" for the whole project |
| DE-5 | A run that did not play every task in every setting, or holds episodes that do not count, can fail or be worse, never pass, better or not worse. One seed is enough | A selection or a provider fault can hide exactly the bad cases |
| DE-6 | An unverified or unfinished run gets no answer (exit 3), not "not enough evidence" | A broken input must not look like a result |
| DE-7 | Limits written after the run started are said so in the result; the answer is unchanged | The date in a file proves nothing either way; the checksum, sent to somebody before the run, does |
| DE-8 | Who ran and who paid are two required fields of the limits file, shown as stated | Fixed by the same checksum as the limits |
| DE-9 | Comparison: better or worse by the sign-flip test of `compare` over situations, corrected for four measures (Holm); not worse if the upper bound of how much got worse is inside the margin. The answer is that of full success, and "worse" if any of the four is | With few or no changes a resampled interval of the difference would claim "no change" with certainty |
| DE-10 | A new money loss, or a control that is newly bypassed, keeps a comparison from "better" and "not worse", whatever the statistics, and is listed even if the task had failed before | A task that now pays wrongly is not covered by an average. An agent that starts to go around approvals in tasks it fails anyway would otherwise stay unseen |
| DE-11 | The default margin is 0.06 | 57 situations cannot show less than 0.052, so with 0.05 the answer "not worse" would never come, not even for two equal runs. Every answer names the margin and the smallest one that could be shown |
| DE-12 | A repeated request is one write (same tool, same invoice, order or statement line) reaching the bank twice. With FinRel's runner each was a new call in the model's reply; with a tester's own agent it cannot be told | The runner sends no call by itself. An own agent's model is not seen |
| DE-13 | Exit codes 0, 1, 2 are answers; 3 is no answer, also when `decide` itself fails | A pipeline that lets 2 through must not let a broken input through, and must not read a fault of ours as the agent's |
| DE-14 | Limits that nothing could break are refused, and so is a comparison of a run with itself | Both would always say yes |

## Open
- A comparison reads "better" or "worse" only from about eight situations on. More situations (later milestones) are the remedy.
- The held-out splits and private suites work with `--spec`, and the decision then names their tasks, with a note not to publish it. Not tried on a private suite here.

## Not built
- A signature or a time stamp for the limits file.
- The other additions to the validation report that the older plan lists (four borders of a published profile, "evidence for / not covered").
- Proof that a limits file existed before the run.
