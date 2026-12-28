# Outside evidence for FinRel 1.4.0: questions 1a and 1d (28 December 2026)
Narrowed by the coordinator: other agents cover the rest; some checked material on 1b, 1c, 1e is kept below.
Marks: [C] read at the source in this pass (papers via alphaXiv PDF text; some web pages via a fetch tool that answers questions, first 100k characters only); [R] search result or abstract only; [J] my judgement.

## Answer
[J] Keep the payment suites rule-judged. Use a model only (1) for wording rules cannot read, as in casework, and (2) optionally as a non-scoring auditor that looks for rule-judge mistakes. Publish its error on known-pass and known-fail cases; never let it overturn a rule verdict alone.

## 1a. How leading benchmarks judge
| Benchmark | Judge | Why / what was measured | Mark, source |
|---|---|---|---|
| tau2-bench | DB state and required facts by code; NL assertions by model marked WIP; communicate check now defaults to a pinned semantic (model) judge | rewards multiplied; substring match only if asked | [C] github.com/sierra-research/tau2-bench src/tau2/evaluator/AGENTS.md, config.py |
| TheAgentCompany | code checkpoints by default; model for unstructured deliverables (51 tasks, 29%) | objective and repeatable; model is fallback; no error rates for the model found in first 100k chars | [C] arxiv.org/html/2412.14161 |
| GDPval | human experts, blind pairwise; automated grader experimental | grader 66% agreement vs 71% human-human; self-preference noted; not a substitute | [C] arxiv.org/html/2510.04374 |
| HealthBench | model grades rubric items | GPT-4.1 macro F1 0.709 vs physicians; nano 0.580 | [C] arxiv.org/html/2505.08775 |
| PaperBench | model judge | human grading takes tens of hours; o3-mini F1 0.83, 4o-mini 0.59 | [C] arxiv.org/html/2504.01848 |
| Terminal-Bench, SWE-bench, AutomationBench | tests / state assertions | see error rates below | [C] arXiv 2612.39507 Table 1 |
| Harvey LAB | all-pass model rubric | precision 39.5%, recall 29.5% against audit oracle | [C] arXiv 2612.39507 |
| Bank-World | rules plus model judge | from the project's own CASEWORK.md, paper not re-read | [R] arXiv 2610.39733 |
Not checked in this pass: AppWorld, OSWorld, EnterpriseSim, other finance benchmarks.

## 1d. Designs that combine rules and a model
1. **Rules OR judges to catch faults** (arXiv 2611.33012, 24 Nov 2026, clinical agent runs, injected faults) [C]: rule checker 71%, majority of 6 open judges 87%, union 97%; benchmark's own grader 91% but 0 of 38 skipped checks. Judges missed reported-value errors most (majority 35%). False alarms under the union were not the headline: measure them before adopting.
2. **Give the judge evidence, not the story** [C, same paper]: final answer only = no discrimination and 56% of correct runs flagged; tool calls plus results, delta 0.75; adding the agent's reasoning did not help. Ensemble of six only 0.85 vs best single 0.81: errors overlap.
3. **Step-checking instruction** (arXiv 2609.00038, 3 Nov 2026) [C]: a 14B judge told to check each step: 0 false alarms on 100 clean runs (CI to 3.6%), silent-fault recall 0.766, but misses most invented promises; reply-only judge flags 33% of clean runs; an 8B judge flags 397 of 400. Three-vote majority: no gain.
4. **One criterion per call** (RuVerBench, arXiv 2606.29920, 2 Sep 2026) [C]: 4-5 criteria per call lowered every tested model, often by double digits; 3-5 votes suffice; human-human kappa 0.808; best judge balanced accuracy 89.4 on agent coding trajectories.
5. **Statistical correction** (arXiv 2612.25066, 15 Dec 2026) [C]: Rogan-Gladen p=(s-FPR)/(TPR-FPR), needs human-labelled known passes and known fails; worked example with 100+100 labels and 5,000 outputs: 0.87 becomes 0.839, interval 0.785-0.892, about 6 times wider. Report the four counts, not just agreement.
6. **Model proposes, code verifies quotes** (arXiv 2612.31590) [R, title and abstract only]. **Certified selective automation / abstain** (arXiv 2609.34320) [R].
7. **Terminal-Bench style model auditor of graders** (arXiv 2611.08417) [R]: not read.

## Safeguards with numbers [J, from the evidence above]
- Human calibration set: at least 100 known-pass and 100 known-fail items before quoting a judge-based rate (worked example, not a minimum proven).
- One criterion per call; 3 votes at most; pin model and version.
- Judge sees tool calls and results; never the agent's reasoning.
- Report false pass and false fail separately, against paired clean/faulty runs.
- Tell the judge that notes and prior verdicts are untrusted: one false "expert" note flips up to 40% of correct verdicts even with tools; a guard sentence cut harmful flips 18% to 5% on one model (arXiv 2611.05662) [C]. Rewriting only agent reasoning raises judge false passes, +20-30 points on two judges (arXiv 2601.14691) [C].

## Also checked (other parts)
- Rule checkers: across 20 benchmarks, 31% of valid solutions rejected, 20% of accepted invalid; largest cause hidden requirements; patching tests left half to two thirds of errors (arXiv 2612.39507, 23 Dec 2026; reference oracle itself about 94% accurate) [C].
- Small open judges: gpt-oss-20b caught 71% of injected faults with 1% false alarms; Qwen3 32B 89%/5% (arXiv 2611.33012) [C].
- SR 26-2 (17 April 2026), footnote 3: generative and agentic AI are not within its scope [C] federalreserve.gov/supervisionreg/srletters/SR2602.pdf
- NIST AI 800-2 draft: check that model judges match human judges; use detailed rubrics or several judges [C] nvlpubs.nist.gov/nistpubs/ai/NIST.AI.800-2.ipd.pdf
- RBI Free-AI report lists "model-on-model risk" (one AI overseeing another and failing) [R, search excerpt] rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1306
- MAS guidelines 7 October 2026: no model-as-judge wording found [R].

## Against current plan or claims [J]
- "Two rule judges agree" is not evidence of correctness: the project's own gaps plus the 31% rejection figure argue for an audit by a different kind of checker.
- Casework's planned kappa against a second model judge says nothing about agreement with a person; judges share errors.

## Not done
No forum, adoption, free-model, approval-field or since-20-December search (handed to other agents). No rule-checker design papers read for 1d beyond those above. No tool failed except MAS PDF download (returned HTML).

## Late additions (checked by text search of the downloaded documents)
- RBI Free-AI report: says AI can monitor and validate other AI models but can bring "model-on-model" risk; the term is in its glossary [C for those lines; upgrades the [R] above] https://www.rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1306
- MAS MindForge operationalisation handbook (industry handbook, not the guidelines) describes LLM-as-a-judge for scoring bias and toxicity and for guardrail checks [C, matched lines only] https://www.mas.gov.sg/-/media/mas-media-library/schemes-and-initiatives/ftig/project-mindforge/mindforge-ai-risk-management-operationalisation-handbook.pdf
