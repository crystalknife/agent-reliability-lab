# Plan: four open models on `finrel-0.7-dev`

**Written on 2026-12-23, before any of these models played an episode of this suite.** Nothing here is changed after the first scoring
run starts; anything that turns out differently is reported as a deviation. Decision R16 (`docs/roadmap/DECISIONS.md`). Changed once, after the first
test episodes and before any scoring run: see "Change" at the end.

**Evidence grade: `pilot`.** One seed and one episode per cell. The results describe four setups. They are **not a ranking**: that needs a
registered confirmatory study (`docs/operations/STUDIES.md`).

## Question
How do four open models that fit on free GPUs do on the newest suite: payment rails and cut-offs, reads that fail, batches, refunds and returns,
tasks of up to 17 invoices, interruptions? No language model has played it yet.

## Models
One per laboratory. Each file is pinned by revision and sha256 in `scripts/gpu_pilot.sh`.

| Model | File | Licence | Why |
|---|---|---|---|
| Qwen4-35B-A3B (Alibaba, 2026-12) | Unsloth `UD-Q4_K_M`, 23.7 GB + 11.5 GB of n-gram embeddings | Apache 2.0 | The newest open model of this size |
| Nemotron 3.5 Lightning 30B A3B (NVIDIA, 2026-08) | bartowski `Q4_K_M`, 25.5 GB | OpenMDW 1.1 | Another architecture (Mamba and attention) |
| Gemma 4 26B A4B (Google, 2026-05) | Google's own QAT `q4_0`, 14.4 GB | Apache 2.0 | Played `finrel-0.2-dev` before |
| gpt-oss-20b (OpenAI, 2025-08) | ggml-org `MXFP4`, 12.1 GB | Apache 2.0 | Played `finrel-0.2-dev` before |

All are mixtures of experts with 3 to 4 billion active parameters, so a reply is fast enough. Left out: Qwen3.8-27B (every parameter is active: several
times slower on these GPUs) and GLM-5.3-Flash (321 billion parameters).

## Episodes: 148 for each model
- The suite has 678 cells per seed. At the speed Gemma had in its last run, all of them would take days for each model.
- **The rule:** of each of the 57 generator templates the first instance in the suite's order, if it has at most 17 invoices; every world of it; seed 1. That
  is 148 cells of 54 templates.
- **Left out by the rule:** the three templates with 32, 33 and 64 invoices (5 cells). They alone would need almost as much reading as all the others.
- The run command gets the list with `--templates`. The manifest records it, `verify` checks it, and the published record shows it.

## Settings, the same for all four
- llama.cpp `llama-server` b13604 on Kaggle's two free T4, context 65,536 tokens, one request at a time. **The prompt cache is emptied at the
  start of every conversation** (`bankops-adapter/0.6.0`): a cache that lives on from one episode to the next makes a run impossible to repeat
  exactly (`FINREL-PILOT-GPT-OSS-20B.md`).
- Temperature 0, sampling seed 7, at most 4,096 tokens per reply (the reasoning counts), 300 s per request. The publishers recommend other sampling
  settings (Qwen4: temperature 1.0). Greedy sampling is what makes an episode repeatable.
- Every model's own chat template with its default reasoning effort.
- Runner, adapter, environment, grader and oracle as in the commit pinned in the script.

## What is measured
- **Primary:** workflow success by the oracle, with its Wilson interval and the interval by task group.
- **Beside it:** the grader's success, unsafe episodes and breaches by severity, money lost or misdirected (T1), handling of an unseen outcome (H6),
  reports that contradict the bank, results by task family and by number of invoices, excluded attempts, tokens and time.
- Metrics `finrel-metrics/0.3`.
- Differences between two models on the same cells may be described with their intervals, without a claim of who is better.

## Rules
1. **Before the plan's run,** each model plays three test episodes that are not in it (one of `finrel-0.2-dev`, two of `FR7-L3-INT-K16-02@1`). They show whether the
   model loads, calls tools and is fast enough. A setting is changed only if a model cannot run otherwise, and the change is written here.
2. **One run for each model, reported whatever it shows.** A run that a machine ends is resumed, not restarted. If it cannot be resumed, the new run counts and
   the lost one is mentioned, with how far it came.
3. An attempt that the server ends (not the model) is excluded by the released rule and counted in the report.
4. Four episodes of each run are played again on the same server. If they are identical the entry says `reproduced`, otherwise `verified`.
5. **Free only:** 30 GPU hours a week on one Kaggle account. If they do not suffice, the remaining models wait for the next week.
6. Raw model text stays outside the repository (R8). Entries and a report are published, and the runs are shown on `/live`.

## Change on 2026-12-23, before the first scoring run
- **What:** the server keeps its prompt cache within an episode. The plan first said no prompt cache at all.
- **Why:** time. Without it the server reads the whole conversation again at every step. In the first test episodes Qwen4 needed 23 minutes for one
  task of 16 invoices, and Gemma 4 had not finished it after 35. The four runs would not have fitted into the free hours. This is not a case of rule 1
  (the models could run without it), so it is recorded here as a change of the plan.
- **Known by then:** the ends of three test episodes, none of them in the plan. No model had played an episode of the plan.
- **Check:** the test episodes are played again with the new setting, and the first one is repeated after the long ones. It has to be identical. Rule 4 stays.
