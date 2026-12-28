# How wrong are language-model judges, measured? (2026-12-28)

[C] = checked in the paper's full text; [R] = arXiv abstract only; [J] = our judgement.
All are recent preprints; few are replicated.

| Topic | Measured finding | Source, date | Mark |
|---|---|---|---|
| False passes, tool agents (closest to us) | tau2-bench airline/retail, 120 human-labelled episodes. gpt-4.1-mini judge: task agreement 0.584, false passes 39.9% of episodes, false fails 1.8%. Minimal rule check 0.766; state-based scoring 0.818. | https://arxiv.org/abs/2611.14581, Nov 2026 | [C] |
| Stronger judge, same study | gpt-5.6 Sol: 0.737, passed 6 of 11 confirmed wrong writes. Given the policy it passed 0 of 11 but failed 40 of 55 fully correct episodes. | same | [C] |
| Small open judges | 416 injected clinical faults, full trajectory. Discrimination (flag rate on faulty minus correct): Gemma 3 27B 0.81, Qwen3 32B 0.81, gpt-oss-120B 0.77, gpt-oss-20B 0.69 (71% caught, 1% false alarms). No closed frontier judge tested. | https://arxiv.org/abs/2611.33012, Nov 2026 | [C] |
| Evidence shown, same study | Final answer only: no discrimination on unchanged-answer faults, 56% false alarms. Adding agent reasoning cut detection of misreported values by 0.18. | same | [C] |
| Rules plus judges, same study | Faults caught: rule checker 71%, judge majority 87%, both 97%. | same | [C] |
| Agreement with experts | Checklist items: two model coders agreed with each other at kappa 0.71, with experts at 0.25-0.29 (second instrument: 0.76 against 0.45-0.52). Authors: this cannot show which labels are right. | https://arxiv.org/abs/2612.27710, Dec 2026 | [R] |
| Shared errors | Over 85% of flash-tier LLM verdicts repeat a decision model's most confident errors; independence would give about half. | https://arxiv.org/abs/2609.29769, Sep 2026 | [R] |
| Misled by text | One false note attributed to an authority overturned up to 40% of a tool-using judge's correct verdicts. A bias probe, not agent-written text. | https://arxiv.org/abs/2611.05662, Nov 2026 | [R] |
| Panels, injected traces | Five-vendor majority trailed one frozen judge by 0.110 balanced accuracy (CI 0.032-0.185). | https://arxiv.org/abs/2612.11523, Dec 2026 | [R] |
| Run-to-run instability | Temperature 0, same reported version: about 5% of verdicts flip, about 40% on close calls. | https://arxiv.org/abs/2609.33044, Sep 2026 | [R] |
| Repeatable but wrong | tau2-bench judge: 98.1% self-agreement, 56.2% agreement with state-based scoring. | 2611.14581, above | [C] |
| Self-preference | Vanished in blind evaluation; "self" labels raised scores, "other" labels lowered them. No size in abstract. | https://arxiv.org/abs/2608.18091, Jun 2026 | [R] |

## Not found in the time available
- How often text written by the tested agent fools its judge.
- Any judge error rate on payment agents.
- 20B-30B open judges against closed frontier judges on the same agent traces.

## What it means for us [J]
1. Keep rule-based judges as the only source of pass/fail. On the closest benchmark no judge was significantly better than a minimal rule check.
2. Rules also miss things: that rule check caught only 24 of 53 wrong commitments [C], mostly missing writes with wrong content or timing. Inject faults into our own correct traces to test our rules.
3. An added judge should be advisory, for what rules cannot see, and never overturn a rule verdict. Combining both caught the most faults.
4. A 27B-32B open judge is a reasonable candidate; gpt-oss-20B missed more. These are clinical results, so measure on our own labelled set first.
5. Publish false passes and false alarms separately, plus kappa against people. Repeatability is not accuracy.
6. Show the judge tool calls and ledger state, hide model names, treat agent text as untrusted, and test with and without agent reasoning.
7. Do not treat a panel vote or agreement between judges as proof.
