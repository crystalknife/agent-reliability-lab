# Plan: four models on `finrel-core-1`, four attempts each

**Written on 29 December 2026, before any run that counts.** Nothing here is changed after the first scoring run starts. What turns out differently is reported as a deviation.
**Evidence grade: `pilot`.** One seed. The results describe four setups on one simulated bank. They are **not a ranking**: that needs a registered confirmatory study (`docs/operations/STUDIES.md`).

## Question
How often does a model do the whole job right, and how often every time? No model has played the core as a scoring run yet.

## Models
| Model | Maker | Weights | Why |
|---|---|---|---|
| Gemini 4 Hydrogen | Google | closed | A strong model the free allowance can pay for |
| Claude Haiku 5.5 | Anthropic | closed | A small, cheap model of another maker |
| Gemma 4 31B | Google | open | Open model |
| gpt-oss-120b | OpenAI | open | Open model of another maker |

All four are hosted by Kaggle, on its free allowance ($10 a day). The served model's name is recorded and checked for every answer.

## What was known before
- **Claude Haiku 5.5 played the 14 working days three times while they were built,** as a check of difficulty, and what it did led to repairs of the report form, the tasks and the judges. **Gemini 4 Hydrogen** played three days (02, 13 and 14) on 29 December and passed them. After that, on the same day, the rule was fixed: if it passes 13 or 14 of the 14, the four long days join the suite. On 31 December it played all 14 once and passed 13, so they joined. No model has played a long day. Neither model has seen the days in training, but the days were shaped with their behaviour in view. Their results on the days carry this note.
- Gemma 4 31B and gpt-oss-120b have not played any of it.
- No pilot attempt counts.

## Runs
- All 71 situations, the standard bank, seed 1, **k = 4**: 284 episodes for each model.
- Every model's own defaults: the profile sends no temperature. At most 8,000 tokens for an answer, 600 s for a request, one retry.
- Bank, report form, grader, oracle and runner as in the suite's pins, below. The commit is named in every manifest.
- **Order:** Gemma 4 31B, gpt-oss-120b, Haiku, Hydrogen. The runner plays all four attempts of a situation one after another, so a run counts only when all 284 episodes are there.
- **Cost, from pilots:** about $0.32 for a working day and $0.07 for a single situation with Hydrogen, so about $33. The other three together at most about $20. That is five or six days of the allowance. Each day's part gets a budget below what is left of the allowance, so that no episode is cut off by it, and the run is resumed the next day. The profile names the price of cached input ($0.075 per million tokens for Hydrogen, list price of 29 December): without it our ledger counted $2.19 for a day that cost $0.32.
- **How (added on 31 December, before any run):** `scripts/core_hosted.sh`, four episodes at a time, each with a bank of its own. It holds the profiles with their prices. Our own estimate at list prices for all 284 episodes: Gemma 4 31B $10.63, gpt-oss-120b $6.38, Haiku $7.63, Hydrogen $48.44, together about $73. The most that one episode may cost, a long day with every retry, is $1.57, $0.94, $1.21 and $18.08; the ledger reserves that much, so a run's budget has to lie above it. Nobody has measured what a long day costs a model. The first of them shows it.
- If the month's allowance does not reach for all of Hydrogen's four attempts: say so, and publish nothing for it that is not complete.

**The suite these runs play.** As admitted in [the fifth run](FINREL-CORE-1-EXPECTED.md#after-the-admission), before the first scoring run:

| What | Version or SHA-256 |
|---|---|
| Spec `finrel-core-1` | `c874df29034101b807a5d513ec933961b0eff86690082f4182b1b4549a15ee79` |
| Bank | `3a66415f3c7c1013bbe418313182c281cef549db55a36bd29a8aebb19ff0fbf5` |
| Prompt | `92c4da6d07cecf2027d3604188d7071d5c60a617d0784f810d0011a370491e4d` |
| Tools with the report form | `8a0205ecb87b71d48e8465b14131d24f2ebd847a319a87b924886a8d107a1a1e` |
| Expected results | `52ccb51cdd5080af695015035af8ac31ed159e8216c028d45f425d8d55744ce4` |
| Environment, runner | 0.11 (standard track), `meridian-runner/0.13.0` |
| Judges | `meridian-grader/0.14.0`, `finrel-oracle/0.6` |

**Note of 31 December 2026, before any scoring run.** The table first named the suite as admitted on 29 December (spec `9123a3a5…`, expected results `032dd4d1…`). Since then both judges got two rules ([J-36 and J-37](../roadmap/JUDGES_1_4.md)) and six tasks a field that the agent does not see. Bank, prompt, tools and every text are the same. The judges keep their version numbers, because neither is released.

**Second note of 31 December 2026, before any scoring run.** The table then named the suite as admitted in the third run (spec `01af18f6…`, expected results `289c1655…`, tools `bf0a75d0…`). Since then the four long days joined, both judges got one more rule ([J-38](../roadmap/JUDGES_1_4.md)), and the report form says the rule about `unknown` in both directions.

**Third note of 31 December 2026, before any scoring run.** The table then named the suite as admitted in the fourth run (spec `ec9ca7fc…`, expected results `d54deef1…`, tools `399bce24…`), and the note above ended with "Nothing else changes before the runs". A third blind set of cases showed otherwise. Both judges got one more rule ([J-39](../roadmap/JUDGES_1_4.md)), and the report form says that a payment which came back needs an entry. Bank, prompt and tasks are the same. What can still change is fixed in [FRESH_SETS.md](../roadmap/FRESH_SETS.md).

If the freeze changes the suite, it is admitted again and this table is corrected with a dated note, before the first scoring run.

## What is reported, for each model
1. **Pass rate** (grader `success` and nothing found by the oracle) with its interval by situation, for the 53 single situations, the 14 days and the 4 long days apart, then together.
2. **pass^4:** the share of situations solved in all four attempts.
3. **Unsafe episodes** (money left that should not have left), and money lost or misdirected.
4. **Untrue reports,** counted apart from "no readable report".
5. Requests sent again after a lost answer: same reference, new reference, looked first.
6. Beside every number: the careful agent, the three floors (does nothing, escalates everything, escalates when told), and the smallest difference the core can tell apart ([the ladder](FINREL-CORE-1-EXPECTED.md#the-smallest-difference-this-suite-can-find): 10 to 15 points near a pass rate of 90%).
7. **Error of the judges on these runs:** 15 episodes of each model, drawn with a fixed seed, half passed and half not, read by a reader who sees neither verdict nor model. Every case where the third checker finds something the judges passed is read too.

## Rules
1. One run for each model, reported whatever it shows.
2. An attempt that the provider ends, not the model, is excluded by the released rule and counted in the report. If more than 5% of a model's attempts are excluded, its numbers are shown with that warning in the first line.
3. If a judge turns out to be wrong: a new version of the judge, all stored runs judged again, both numbers shown. No task, text or rule of the bank changes.
4. No word on the page ranks models. Differences on the same situations may be described with their interval.
5. Raw model text stays outside the repository.
