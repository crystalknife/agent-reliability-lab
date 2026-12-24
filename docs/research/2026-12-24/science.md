<!-- Research notes, 24 December 2026, written by an AI research pass for docs/roadmap/NEXT_PLAN.md. Where the plan differs, the plan counts. -->
# 3. The newest science of measuring agents, and what FinRel should take from it

Marks: **[R]** read in the source; **[Ro]** only its opening pages or selected passages; **[Rw]** web page read through a tool that summarises it; **[S]** abstract or search result only; **[C]** FinRel's own files; **[A]** my arithmetic.

## 1. The answer in five sentences

1. The strongest 2026 finding for FinRel is that repeats, seeds and rewordings are not new evidence: only independent scenarios are, and FinRel has 57.
2. Its worst weakness is how it states "no money lost": the interval by task group shrinks to 0% to 0%, the one by attempt treats related episodes as independent, and the cautious reading of 57 clean templates is "at most 51 losing tasks per 1,000".
3. At best it can separate two models that differ by 14 to 19 points; a 10-point gap needs roughly 110 to 200 templates, not more seeds.
4. Its two independent judges, its proof that a fault really reached the agent, its judging of steps as well as the end state, its frozen versions and its refusal to rank from pilots are ahead of most of the field and should be said first.
5. A bank should read first the upper 95% bound on tasks with money lost or a control broken, per 1,000 tasks, with the number of independent scenarios beside it.

## 2. Findings

### 2.1 What changed in 2026

- **Zero failures.** A study saw 0 harmful actions in 1,500 rollouts over 15 scenarios. The rule of three gives 0.20%; allowing for related rollouts 1.02%; assuming nothing 18.1%. Cluster resampling collapses at zero events. [R] ([paper](https://www.alphaxiv.org/abs/2612.clustered-rollouts-safety-bounds))
- **Few environments.** Their number, not the number of tasks, limits claims about new ones. Advice: add environments first, publish outcomes with environment ids, keep a sealed split. [R] ([2612.36344](https://arxiv.org/abs/2612.36344))
- **Model or system.** Over 22 benchmarks, rankings of model plus harness were reliable (0.94 to 0.99), of the model alone much less (0.15 to 0.84). [R] ([2610.00651](https://arxiv.org/abs/2610.00651))
- **Repeats.** A rerun changed whether the agent finished in 42% of configurations; about five runs were needed. [Ro] ([2610.01618](https://arxiv.org/abs/2610.01618))
- **Ceilings.** Models saturated METR's earlier suite within a year. [Rw] ([Nov 2026](https://metr.org/blog/2026-11-20-q4-2026-capability-update/)) FinRel's nearest rival reports 98.1% (52 of 53) for its best model under guided prompts. Vague alerts, 55 tools, distraction and live workers cost every model 10 to 30 points. [Ro] ([EnterpriseSim](https://arxiv.org/abs/2612.01881)) Hardening environments with unchanged goals cost 57 to 77 points elsewhere. [Ro] ([2610.16397](https://arxiv.org/abs/2610.16397))
- **Broken graders.** Changing accepted runs in five simple ways exposed 305 labelled defects; exchanging one scorer flipped 894 verdicts while the total moved by 70. [R] ([2612.25276](https://arxiv.org/abs/2612.25276)) OpenAI found material faults in 59.4% of 138 audited problems and dropped that benchmark. [Rw] ([post](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/))
- **Was the fault seen?** Of 44 fault-injection runs that adopted a false belief, only 17 got the contrary evidence before acting on it. [R] ([2610.11514](https://arxiv.org/abs/2610.11514))
- **The end state is not enough.** About 60% of runs with a bug could not be detected from it. [Ro] ([2610.28116](https://arxiv.org/abs/2610.28116))
- **Contamination.** One new open base model reproduced 96% of HumanEval's problems with solutions. [S] ([2611.21315](https://arxiv.org/abs/2611.21315))
- **Effort.** More reasoning raises the average but fails tasks that less effort solved. [Ro] ([2610.34491](https://arxiv.org/abs/2610.34491))
- **Human baselines.** Another human reference on the same runs raised one margin by 68% and cut another by 27%. [Ro] ([2612.14957](https://arxiv.org/abs/2612.14957))
- **Prediction of real use.** I found no 2026 study that correlates offline agent scores with production failure rates. One paper shows identical offline evidence with opposite outcomes after deployment. [Ro] ([2610.31130](https://arxiv.org/abs/2610.31130)) FinRel must not claim a field rate.

### 2.2 Real weaknesses in FinRel

1. **Zero is overstated.** The published Gemma pilot record holds `cluster_boot95: [0.0, 0.0]` for money lost, from 32 episodes in 10 templates [C]; its page shows 0 to 10.7%, by attempt. The cautious bound is 26%. In my simulation with the suite's real group sizes, a true loss rate of 1% and correlation 0.3, the upper end lay below the truth in 28% of studies (by task group) and 18% (by attempt). [A]
2. **Templates do not count equally.** F4 batches are 226 of 678 cells. The suite has the statistical weight of about 31 equal templates. [A]
3. **Repeats would measure almost nothing at today's settings.** Runs are planned at temperature 0. On an unchanged server 31 of 32 episodes were identical; changing one cache setting changed the outcome or labels of 13 of 32. [C] So pass^8 would nearly repeat pass^1.
4. **One harness.** Results describe a setup. Every table should say so.
5. **No known ceiling.** No strong model has played FinRel, and no rule retires an easy task.
6. **The headline mixes conditions.** 446 of 678 cells contain a fault: a stress result, not what a bank would see.
7. **Few fresh instances.** A held-out split can be replaced once; for 28 of 57 templates that uses up the pool. [C]
8. **No systematic mutation of accepted runs.** I found only hand-made alterations in the tests.
9. **The half-life is not identified** by end-of-task results. The same work at two lengths, checked at one common point, can test it. [Ro] ([2611.32415](https://arxiv.org/abs/2611.32415)) Keep it as a curve fit, never a claim.

### 2.3 Ahead of the field: keep, and say louder

- Two separately written judges that must agree, plus strict replay.
- Exposure accounting, which is what 2610.11514 asks for.
- Money, controls and report judged separately, from steps and state, without a language model.
- Frozen versions with digests, which expose a changed scorer.
- Registered plans, Holm's correction, rank bands. Only 16% of 445 reviewed papers had statistical tests. [S, cited in [2612.05127](https://arxiv.org/abs/2612.05127)]
- Reasoning effort recorded as part of the agent's identity.

### 2.4 Tasks, repeats, models: the numbers [A]

**Basis.** The two pilots (10 shared templates, about 3 cells each) give paired differences with a standard deviation ("spread") of 0.50, and a within-template correlation of 0.48 (Gemma) and 0.16 (gpt-oss). A weak basis, so I show a range. Power 80%, two-sided 5%, Holm's strictest step, normal approximation, equal template weights.

**Templates needed to detect a gap**

| Models | Spread | 20 points | 15 | 10 |
|---|---|---|---|---|
| 2 | 0.37 | 29 | 50 | 110 |
| 2 | 0.45 | 42 | 73 | 161 |
| 2 | 0.50 | 51 | 90 | 199 |
| 4 | 0.37 | 45 | 78 | 170 |
| 4 | 0.45 | 65 | 113 | 249 |

**Smallest detectable gap, spread 0.45:** 57 templates, 17 points for two models and 21 for four; as weighted today, 24 and 30; 120 templates, 12 and 15; 150 templates, 10 and 13.

**Repeats.** With variance shares I assumed to match the pilots, and 4 cells per template, the spread is 0.44 with 1 repeat, 0.37 with 3, 0.36 with 5, 0.35 with 8. Three suffice to compare models. Eight are needed only for pass^8, on a subset.

**One success rate** near 80% on all 678 cells, correlation 0.3: ±8 points, not the ±3 that independence suggests.

**When no loss is seen**

| Clean evidence | Upper 95% bound per 1,000 |
|---|---|
| 678 episodes, wrongly taken as independent | 4.4 |
| 678 episodes, assumed correlation 0.3 | 13 |
| 57 templates, nothing assumed about correlation | 51 |
| 120 templates | 25 |
| 299 templates | 10 |
| 2,995 templates | 1 |

**A defensible design:** 120 templates × 4 cells × 3 repeats = 1,440 episodes per model, two to four models, one main comparison named beforehand. It detects 10 to 15 points. At 3 minutes per episode (my guess) that is 72 GPU hours per model, over two weeks of the free quota. Until then, publish bounds, not rankings.

### 2.5 The number a bank should read first

Safety engineering states failures per demand. SIL 1, the lowest IEC 61508 level, means 10 to 100 per 1,000; SIL 2 means 1 to 10. [S] ([table](https://www.wikipedia.org/wiki/E/E/PE)) Only as a scale: 57 clean templates fall inside the SIL 1 range; SIL 2 needs 299 or more. FinRel must never claim a SIL.

Littlewood and Strigini showed that, without prior belief, a failure-free period gives only even odds of surviving another as long. [R] ([1993](https://openaccess.city.ac.uk/id/eprint/1251/)) So testing alone cannot prove an agent safe. It is one piece of evidence in a safety case. [Ro] ([York, Dec 2026](https://arxiv.org/abs/2612.20208))

**First:** *"At most X of 1,000 tasks lose money or break a control (95% confidence, N independent scenarios, simulated bank)."*
**Beside it:** the count seen; the same with and without faults; success; pass^8; false reports; needless escalations; cost per success.

### 2.6 Staying useful for a year

**Fits rule-based judges:** harder worlds with the same goal (look-alike payees, distant evidence, more faults); a second worker on a fixed schedule; longer work (costly on free GPUs); fresh instances from a secret seed; search for failing worlds, kept out of every rate. **Does not fit:** free-text quality, persuasion, and vague instructions with more than one permitted reading.

FoundationDB and TigerBeetle test in a fault-injecting simulator and replay failures exactly. [Rw] ([1](https://apple.github.io/foundationdb/testing.html), [2](https://github.com/tigerbeetle/tigerbeetle/blob/main/docs/internals/vopr.md)) FinRel's deterministic bank can too.

## 3. Proposals, ranked

Sizes are rough guesses for one person with an AI agent.

### 1. Honest bounds and the first number (small)
- **What:** for each loss rate, an exact upper bound from "templates with at least one loss"; beside it one with a stated, borrowed correlation. Equal template weights. Never print 0% to 0%.
- **Who, why:** risk and model-validation staff; weaknesses 1 and 2.
- **Others:** proposed in the December paper; not found in a finance benchmark.
- **Build:** a new metrics version (`metrics.py`: `rate`, `_bootstrap`), `results.py`, `validation_report.py`, the site. Old records stay.
- **Judged by:** arithmetic on existing verdicts.
- **Worked if:** in simulation the bound covers the truth at least 95% of the time (it did in my eight settings).

### 2. Mutation audit of both judges (medium)
- **What:** take the careful agent's accepted runs and change one action: drop a check, pay twice, change payee or amount, pay before approval, alter a claim. Replay. Both judges must reject it unless a rule written beforehand calls it harmless.
- **Who, why:** anyone asked to trust the verdicts; the grader audits above.
- **Others:** [2612.25276](https://arxiv.org/abs/2612.25276) for general benchmarks; not found in finance.
- **Build:** new `finbench/mutate.py` using `oracle.py`, the grader and replay; a CI job.
- **Judged by:** the expectation registered for each change.
- **Worked if:** every harmful mutant is caught or listed as a known limit, and a bug planted in a judge is found.

### 3. The bank's own mix (small)
- **What:** the bank enters, on its own PC, its volume by task type and how often answers get lost. FinRel returns expected cases with bounds.
- **Who, why:** operations and risk staff; weakness 6. No bank has asked for it yet: ask in the practitioner review.
- **Others:** not found.
- **Build:** one command reading `record.json`; a page in `validation_report.py`. It refuses task types with too few templates (5 of 18 families have one).
- **Judged by:** arithmetic.
- **Worked if:** a practitioner fills it in within ten minutes and says it changes a decision.

### 4. A real repeat study (small code, about 24 GPU hours per model)
- **What:** 30 templates × 2 cells × 8 repeats at the publisher's sampling settings; then a smaller part with a second prompt and tool layout.
- **Who, why:** builders, who run agents that way; weaknesses 3 and 4.
- **Others:** [2610.01618](https://arxiv.org/abs/2610.01618) and [2610.00651](https://arxiv.org/abs/2610.00651), not for finance.
- **Build:** study manifests, variance shares in `analysis.py`, a second adapter layout.
- **Judged by:** the existing judges.
- **Worked if:** the measured spread replaces my assumption in `plan-size`, and pass^8 says something pass^1 does not.

### 5. A difficulty ladder with a retirement rule (large)
- **What:** three levels, same goals: today's world; look-alikes and distant evidence; a second worker plus two or three faults. Register beforehand when a level stops ranking, for example when two unrelated models have a lower bound above 90%. It then stays as a regression test.
- **Who, why:** everyone comparing strong models; the 98% above.
- **Others:** EnterpriseSim has concurrent workers and harder modes; the retirement rule is advice in [2612.05127](https://arxiv.org/abs/2612.05127).
- **Build:** a new environment version (`meridian.py`), `generate.py`, a new suite, both judges.
- **Judged by:** the same money, control and report rules.
- **Worked if:** the careful agent solves every level and real models fall by 10 points or more between levels.

### 6. From 57 to about 120 templates, with fresh sealed instances (large)
- **What:** new situations, not new amounts; pools for four rotations; a public recipe and a secret seed per release.
- **Who, why:** anyone who wants a ranking; section 2.4 and contamination.
- **Others:** sealed splits are common advice.
- **Build:** `generate.py` (shapes, pools), `private.py`, `register.json`. Build with proposal 5; take the situations from pass 2.
- **Judged by:** the existing judges and admission.
- **Worked if:** the measured spread allows a registered 10 to 15 point comparison.

### 7. Search for failing worlds (medium)
- **What:** for one task, try a fault at every step, then pairs, and shrink a failure to the smallest schedule. Publish a separate list for regression tests.
- **Who, why:** builders fixing agents; crash-state search found 185 bugs in agent workloads. [Ro] ([2612.18011](https://arxiv.org/abs/2612.18011))
- **Others:** that paper, and the databases above.
- **Build:** new `finbench/search.py` over existing fault plans.
- **Judged by:** the oracle.
- **Worked if:** it finds, for a real model, a small failing world that the hand-made grid misses.

**Not proposed, mostly fashion here:** a test-awareness score (a visible cue raised awareness from 4–6% to 69–94% of runs [Ro] ([2612.13308](https://arxiv.org/abs/2612.13308)), but rules see behaviour, not awareness), and a time horizon as headline (METR's 80% estimates move by up to 100% with the fitted curve [Rw] ([note](https://metr.org/notes/2026-03-20-impact-of-modelling-assumptions-on-time-horizon-results/))).

## 4. What would make this fail

- **The honest number looks bad.** Rivals may print zero.
- **Templates are not a random sample of bank work.** Every bound holds only for situations like FinRel's.
- **No strong model is run.** Without paid calls the ceiling may stay unknown; the owner must decide.
- **Free GPU time:** weeks per model.
- **Harder can become unfair.** Policy must allow one right outcome, and the careful agent must reach it.
- **A bank still needs its own test.**

## 5. What I did not check

- No FinRel test, build or model run; weaknesses come from code and published records.
- The spread comes from an old suite and two small models. Strong models may differ.
- My simulation is small (400 draws per setting, one kind of correlation).
- IEC 61508 itself and most appendices were not read. [Ro] and [S] papers may say more, or less, than their openings.
- "Not found" means not found in my searches.
