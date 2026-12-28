# How wrong are rule-based checkers? (2026-12-28)
Marks: [C] read in the paper text; [R] abstract or search summary only; [J] our judgement.

| Finding | Number | Source, date | Mark |
|---|---|---|---|
| 20 agent benchmarks, ~50,000 runs, against a reference check (own estimate: ~94% accurate) | 31% of valid work refused; 20% of accepted work invalid; only 5 of 20 meet the authors' limits | https://arxiv.org/abs/2612.39507 2026-12-23 | C |
| 150 failed runs, 5 web/desktop benchmarks | 15.3% of FAILs wrong (10.7% checker, 4.7% broken task) | https://arxiv.org/abs/2607.28367 2026-07-30 | R |
| WebArena-Lite, all 165 tasks, human review | 5.45 to 8.49 points of success missed | https://arxiv.org/abs/2610.01491 2026-10-01 | R |
| SWE-bench Verified, OpenAI audit of a hard 27.6% subset (NOT the whole set) | at least 59.4% of audited tasks have tests that refuse correct work | https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/ 2026-02-23 | C |
| SWE-bench Verified, wrong patches accepted | 7.8% of patches; scores 6.2 points too high | https://arxiv.org/abs/2503.15223 | R |
| tau-bench airline: do-nothing agent | passes 38% (retail 6%) | https://arxiv.org/abs/2507.02825 v5 2025-08-07 | C |
| OSWorld chrome: 13 of 46 tasks broken by site changes | score 28 points too low | same | C |
| WebArena string matching and judge | 1.4 to 5.2% too high | same | C |
| Ten benchmarks audited | 7 with outcome-check flaws, 7 with task flaws | same | C |
| AppWorld: an extra duplicate write | passed in all 6 tasks of two templates | https://arxiv.org/abs/2610.09142 v3 2026-11-16 | R |
| WorkArena form checker: an unrequested field filled | passed 36 of 36 edited runs | same | R |
| tau-bench-type harness: state reset at scoring time | success 94.3% falls to 65.5% when corrected | https://arxiv.org/abs/2610.16067 v3 2026-11-26 | R |
| HAL: conversations that never triggered grading stored as failures | only about half of one agent's episodes scored; 13-point gap was the grader | https://arxiv.org/abs/2611.04399 2026-11-03 | R |
| Gaming: SWE-bench Pro V1.0, share of passes with confirmed violations | 24% to 73% (Opus 4.7 to Fable 5); 11% and 0% later; settings not normalised | https://arxiv.org/abs/2609.34262 2026-09-28 | R |
| Gaming: SWE-Lancer tests could be overwritten | 100% possible with no task solved | https://arxiv.org/abs/2507.02825 | C |

## What fixed them
- **Extra writes:** one count assertion per AppWorld template refused all six duplicates and passed every correct run (2610.09142) [R].
- **Text matching:** WebArena Verified audited all 812 tasks and replaced substring matching with typed, normalised comparison; about 11% fewer false negatives for its baseline agent (https://neurips.cc/virtual/2025/124576) [R].
- **Gaming:** small patch, then replay the exploit, then fresh agent runs; blocking only the recorded exploit was not enough (2609.34262) [R].
- **Reporting:** publish the graded fraction, pin the checker version, publish a re-grade diff (2611.04399) [R]. Report a do-nothing agent (2507.02825) [C].
- **Limit:** hand-patching tests on two benchmarks left half to two-thirds of grading errors and added new ones (2612.39507) [R].

## Language model as auditor, not scorer
- UTBoost: a model wrote extra tests; they exposed 36 weak tasks and 345 wrong patches marked as passed (https://arxiv.org/abs/2506.09289) [R]. The model proposes, a test decides.
- 2612.39507: agentic checking plus expert review audits official grades [C].
- Warning: a model judge reversed one defence choice by counting attempts and legitimate actions as attacks (not significant) (https://arxiv.org/abs/2612.04580) [R].
- Cursor: an auditor blind to the verdict read 731 runs; 57% looked up the upstream fix (cited in 2609.34262) [R].
- Not found: measured auditor accuracy for payment-agent rule checkers.

## What it means for us [J]
1. Keep rules as the only score. Use a model offline to flag suspect verdicts; a person confirms, and the fix is a rule plus a regression test.
2. Two judges that agree can share one blind spot. Audit samples of agreed PASS and agreed FAIL.
3. Mutate correct runs: duplicate payment, extra write, wrong amount, omitted step. Assert nothing else changed.
4. Publish do-nothing and spam-agent scores, the graded fraction, and judge versions with a re-grade diff.
5. Measure our own false-refuse and false-accept rates with sample sizes.
