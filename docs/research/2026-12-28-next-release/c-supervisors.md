# Supervisors and LLM judges (28 Dec 2026)

Very short search. [C] = wording read at the original URL ("excerpt" = only part seen). [R] = secondary. [J] = my judgement.

| Who | Date | What | URL | Mark |
|---|---|---|---|---|
| RBI, MRM Guidance | 3 Dec 2026 | **Validation:** independent validation of all models (28), before and after deployment and after changes (30). If internals are closed: test outcomes against predefined benchmarks, output stability, challenger models (43). | https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240 | [C] |
| RBI, same | same | **Explainable, repeatable:** explainability thresholds; where full explainability is not possible, compensate, e.g. corroborate outputs (49(1)). Similar inputs must not give "excessive or unexplained variation" (49(5)). Documents enable traceability, reproducibility, auditability, as far as feasible (52). | same | [C] |
| RBI, same | same | **Agent actions:** define scope; limit actions, including those needing "intervention or prior authorisation"; least privilege; end-to-end traceability (54(ii)). Test override and deactivation (50(ii)). Human-in-command, kill switch (56); automation bias, decision fatigue (57); overseers able to challenge (58). | same | [C] |
| MAS, AI guidelines | 7 Oct 2026 | Proportionate testing, human oversight, monitoring; firm stays accountable for third-party AI. Effective 7 Oct 2027, Sections 5-6 by 7 Oct 2028. More agentic guidance to be consulted on in 2027. Press release read, not the guidelines. | https://www.mas.gov.sg/news/media-releases/2026/mas-sets-out-supervisory-expectations-on-responsible-ai-adoption-by-financial-institutions | [C] paras 4-5 |
| NIST AI 800-2, initial public draft (not a bank rule) | Jan 2026 | Judge quality can strongly affect what results mean (2.1.2). "Emerging practice": compare with human grading, several judges, inter-rater agreement, test judge prompts. | https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.800-2.ipd.pdf | [C] excerpt |
| OCC 2026-13 (Fed: SR 26-2) | 17 Apr 2026 | Generative and agentic AI are "not within the scope of this guidance"; a request for information is planned. | https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-13.html | [C] excerpt |
| PRA SS1/23 | May 2023 | Principle 4: independent model validation. | https://www.bankofengland.co.uk/prudential-regulation/publication/2023/may/model-risk-management-principles-for-banks-ss | [C] excerpt |
| EU AI Act, Art. 14(4) | from 2 Dec 2027 (Annex III) | High-risk systems: overseers can interpret, override, stop. Read on an unofficial copy. | https://artificialintelligenceact.eu/article/14/ | [R] |
| HKMA, ECB | - | Nothing found in one search; not proof that no text exists. | - | not found |

## The four questions
1. **Validating the evaluation tool:** only NIST, of the texts seen, addresses it directly. RBI does not name evaluators in the parts read, but a bank could treat a judge as an AI model, so paras 28, 43, 49 and 52 would apply. [J]
2. **One model assessing another:** NIST describes it for answers a program cannot grade [C]. RBI 43 allows comparison with challenger models [C]; that is not the same as an LLM judge [J]. No text seen bans or endorses one.
3. **Explainable, repeatable:** RBI 49 and 52 are the strongest basis. [C]
4. **Human approval:** RBI 54(ii) names prior authorisation as a control on some actions, not on every action. [C]

## Accept or refuse [J]
**More likely accepted:** code checks decide pass or fail; the judge covers only what code cannot; agreement with human graders and error rates are published; model, prompt and rubric are pinned; repeat-run variation is reported; raw verdicts are kept; a person can overrule.

**More likely refused:** judge is the only evidence; same model family as the tested agent; no human-labelled comparison; provider can change it silently; score without reasons; no independent review.

## What it means for us [J]
- Keep deterministic checks as the verdict. No text seen requires an LLM judge.
- If added: optional, advisory, reported separately, human-agreement study first.
- Test prior authorisation: did the agent ask, wait, and obey a refusal? Map this to RBI 54(ii).
- Report variation over repeated runs (49(5)) and keep replayable traces (52).
- Never claim "RBI compliant" or "supervisor approved".

## Open
Not read in full: MAS guidelines, SR 26-2, SS1/23, NIST draft. HKMA and ECB need a proper search.
