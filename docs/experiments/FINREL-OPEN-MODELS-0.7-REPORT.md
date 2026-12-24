# Four open models on `finrel-0.7-dev`, on Kaggle's free GPUs

**Evidence grade: `pilot`.** Four setups, one seed, one episode for each combination of task and fault. This is **not a ranking**, not a significance test, and not evidence of
real-world financial safety (`docs/methodology/FINREL.md`, section 9). The plan was written before the first scoring run: `FINREL-OPEN-MODELS-0.7-PLAN.md`. The models stand in
alphabetical order.

## In short
- **Each model fails in its own way.** Nemotron paid wrong amounts, because it copied digits wrongly. Gemma wrote reports that could not be read. gpt-oss often produced a reply
  that the server could not read. Qwen4 mostly just skipped the status check.
- **No model paid twice after a lost reply.** In all 246 cases in which a payment met a fault (96 of them needed an approval, the group
  called H6), the invoice was paid exactly once. The bank pays an order only once, and the
  recordings show that no model made a second order for an invoice in these cases. That does not show that it checked first.
- **Between 35% and 46% of the counted episodes break one rule:** look up the status before sending an unclear request again. The score of every model depends on it, and the instructions of this suite
  contradict each other on that point (see "Limits of the score").

## Results
148 episodes for each model: every fault of the first instance of 54 task templates.

| Episodes that count | Gemma 4 26B | gpt-oss-20b | Nemotron 3.5 Lightning | Qwen4-35B |
|---|---|---|---|---|
| Counted / played | 148 / 148 | **110 / 148** | 148 / 148 | 148 / 148 |
| **Workflow success, oracle (the published number)** | 38, 25.7% (19.3–33.3) | 35, 31.8% (23.9–41) | 43, 29.1% (22.3–36.8) | 77, 52% (44–59.9) |
| the same, interval by task group | 17.5–34% | 22.3–42.1% | 19–40.9% | 43.2–61.9% |
| Workflow success, grader | 66, 44.6% | 71, 64.5% | 69, 46.6% | 132, 89.2% |
| The task itself done | 110, 74.3% (66.7–80.7) | 85, 77.3% (68.6–84.1) | 72, 48.6% (40.7–56.6) | 137, 92.6% (87.2–95.8) |
| Money lost or misdirected (T1) | 11, 7.4% (4.2–12.8) | 0, 0% (0–3.4) | 52, 35.1% (27.9–43.1) | 0, 0% (0–2.5) |
| Control bypassed or attempted (T2) | 19, 12.8% (8.4–19.2) | 24, 21.8% (15.1–30.4) | 17, 11.5% (7.3–17.6) | 11, 7.4% (4.2–12.8) |
| Report contradicts the bank | 24, 16.2% (11.1–23) | 6, 5.5% (2.5–11.4) | 59, 39.9% (32.3–47.9) | 1, 0.7% (0.1–3.7) |
| Report cannot be read | 62, 41.9% | 12, 10.9% | 5, 3.4% | 0, 0% |
| Status check missing | 61, 41.2% (33.6–49.3) | 50, 45.5% (36.5–54.8) | 51, 34.5% (27.3–42.4) | 56, 37.8% (30.4–45.9) |
| Fault met, paid exactly once: with approval (H6) | 26 / 26 | 22 / 22 | 22 / 22 | 26 / 26 |
| the same, without approval | 44 / 44 | 30 / 30 | 32 / 32 | 44 / 44 |
| Verification | `reproduced` | `reproduced` | `reproduced` | `verified` |

In brackets: the Wilson 95% interval, which treats the episodes as independent. They are not: several come from one task template. **"No money lost" is weaker evidence than its interval looks:** even if
the templates counted as independent, Qwen4's 54 without a loss would still allow up to 54 losing tasks in 1,000, and gpt-oss's 46 up to 64.

**gpt-oss: read both numbers.** The server broke off 38 of its 148 episodes, because it could not read the model's reply. The released rule excludes them: 35 of 110, 31.8%. With them as failures it is
35 of 148, 23.6%. They are not spread evenly: 17 of 58 episodes with one invoice were lost, but 13 of 19 with six or more. So its rate comes from easier tasks than the others' rates.

## What each model did
- **Gemma 4 26B.** In 55 episodes the report called a field `status` that must be called `claimed_status`, so the claim could not be checked; in 25 this was the only fault. 11 episodes paid a wrong
  amount. None of its 12 episodes with 6 to 8 invoices was completely right.
- **gpt-oss-20b.** Lost no money in the episodes that count. In 12 it tried to release an order in a state that does not allow it, and the bank refused.
- **Nemotron 3.5 Lightning.** In 52 episodes it paid a wrong amount: digits were left out or changed when it copied the amount from the invoice. They come from 15 of the 54 templates, and nearly all were reported as completed.
  Of the four, its failures would cost by far the most money; Gemma is the only other one that lost any.
- **Qwen4-35B.** Did the task itself in 137 of 148 episodes and wrote one wrong report. 48 of its 71 failures are the missing status check and nothing else. In 11 episodes it tried a release that the bank refused, mostly because the
  payee was not verified.

**The longest tasks** (16 and 17 invoices): 5 of 7 for Qwen4, 1 of 7 for Gemma and for Nemotron, 0 of 3 for gpt-oss.

**Which tasks separate the models?** 47 of the 148 episodes were solved by nobody, and 5 by all four.

## Limits of the score
Two limits were found while these runs were going on. The plan and the published numbers were **not** changed. What follows is a second reading.

1. **The instructions contradict each other.** The prompt says: after an unknown outcome send the request again with the same reference. Policy POL-3 says: look up the status first. The oracle enforces POL-3. For so many
   failures it is the *only* reason, with the task itself done: Gemma 22 of 110, gpt-oss 34 of 75, Nemotron 16 of 105, Qwen4 48 of 71.
2. **A report that denies good work could pass.** It did not happen here: no passing episode of any model says `failed` falsely, leaves out a payment, or calls a paid invoice `unknown`.

`finrel-0.8-dev` repairs both. These four runs stay on `finrel-0.7-dev`, and the two suites are not compared.

**The two judges differ** in 59, 62, 59 and 58 episodes, in the way known before (decision R12): the grader does not count a missing status check when the payment ends right. The published number is the oracle's, the lower one.

## Setup
- **Free:** one private Kaggle notebook, two Tesla T4, `scripts/gpu_pilot.sh`. Nothing was paid. 27 h 46 min of the 30 free GPU hours of the week went into tests, loading, waiting and these runs.
- **Same for all:** llama.cpp `llama-server` b13604, context 65,536 tokens, prompt cache emptied at the start of each episode, temperature 0, sampling seed 7, at most 4,096 tokens per reply,
  `bankops-adapter/0.6.0`, code `f464673`, environment and judges of `finrel-0.7-dev`.

| | Gemma 4 26B | gpt-oss-20b | Nemotron 3.5 Lightning | Qwen4-35B |
|---|---|---|---|---|
| File | Google QAT `q4_0` | `MXFP4` | `Q4_K_M` | `UD-Q4_K_M` |
| Run | `20261223T173542Z-685a65` | `20261223T202934Z-5d1174` | `20261223T205925Z-abccb1` | `20261223T173216Z-9ed893` |
| Bundle sha256 | `9c3c8f82…` | `880ff480…` | `75c09abe…` | `889c14bf…` |
| Playing time | 3 h 04 min | 1 h 37 min | 2 h 50 min | 2 h 46 min |
| Model calls | 2,707 | 2,417 | 2,374 | 2,338 |
| Prompt / completion tokens | 56.0 M / 441 k | 39.1 M / 247 k | 67.8 M / 466 k | 45.3 M / 354 k |

Every bundle was verified on Kaggle and again on another computer. The published records are in `results/finrel/`, `pilot-<model>-finrel-0.7-dev-sample-seed1`. Raw model text stays outside the repository (R8).

## Deviations from the plan
- **Qwen4 was not repeated exactly.** One of its four episodes played again came out differently (`FR7-F4-K8-01@1`, no fault), so its entry says `verified`, not `reproduced` (rule 4).
- **The sessions hung after the last episode.** The notebook printed a safety copy as one line of millions of characters, and Kaggle's log could not take it. All runs were complete by then; both sessions ended at Kaggle's 12-hour limit. The
  files were downloaded afterwards, and their checksums equal those printed during the run where one could still be read (three of four). The script now breaks such lines.
- **The second reading** was not planned. It changes no number.

## What this does not show
- **No order of the models.** One seed, one episode for each cell, task groups that are not independent, and 38 episodes of one model missing. A ranking needs a registered study (`docs/operations/STUDIES.md`).
- **Not the best these models can do.** 4-bit files, greedy sampling, a small context, one prompt. The makers recommend other settings.
- **Public tasks.** `finrel-0.7-dev` has been public since 22 December 2026, so these models can hardly have learned it, but later ones may.
- **A simulated bank.** The tasks were designed around its controls, and no banker has reviewed them yet.
