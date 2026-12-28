# Judge correction and free model access (2026-12-28)

Two short search rounds. [C] = checked at source, [R] = abstract, search summary or secondary, [J] = judgement or own calculation.

## 1. Judge correction

| Item | Number | URL, date | Mark |
|---|---|---|---|
| Rogan-Gladen: theta = (p + q0 - 1)/(q0 + q1 - 1); p = judge pass rate, q1 = sensitivity, q0 = specificity. Needs q0 + q1 > 1 | Interval covers test-set and calibration error | arxiv.org/abs/2511.21140 v4, 2026-05-31 | [C] |
| Labels, simulated weak judge (q0 0.7, q1 0.9) | 200 labels + 1,000 judged items: coverage close to 95%; the naive interval had near-zero coverage at most true scores | same | [C] |
| Labels for total width < 0.1 | About 200, but only for the paper's example p = 0.3, where the corrected score is 0 and the interval is cut at 0. Do not generalise | same | [C]; caution [J] |
| Label split | Pilot of e.g. 10 per class, then adaptive split; shorter than an equal split | same | [C] |
| Prediction-powered inference (PPI) | Small true-label set plus many judge scores; can have lower variance, but the paper shows bias when test and calibration data differ | same | [C] |
| Judge error that differs by agent | Error rates measured once and reused can bias corrected agent scores | arxiv.org/abs/2611.30742, 2026-11-23 | [R] |
| Agreement level demanded | **No common threshold found.** One study uses human-human kappa 0.801 as "human level" | arxiv.org/abs/2510.09738, 2025-10 | [R] |
| Agreement reported (not demanded) | iPrefBench: 95.7%, kappa 0.89 per criterion; 97.0%, kappa 0.94 per task | arxiv.org/abs/2610.34735, 2026-10 | [R] |
| Kappa under class imbalance | Agreement 0.82 but kappa 0.42 on one rubric | arxiv.org/abs/2612.06002, 2026-12 | [R] |

Own calculation from the paper's variance formula [J]: 95% interval, total width 0.10, equal classes, unlimited judged items.

- q0 = q1 = 0.95, true score 0.7: about 105 labels.
- q0 = q1 = 0.90, true score 0.7: about 250 labels.
- q0 = 0.7, q1 = 0.9, true score 0.5: about 640 labels.
- No judge, direct labels only, true score 0.7: about 320 labels.

So a weak judge can cost more labels than it saves. On Chatbot Arena no tested judge beat human-only labelling on variance [C].

Advice [J]: keep deterministic checks as the main score. If a judge is added, plan 100-150 known-answer cases per class, report q0, q1 and the corrected interval, and check error rates per agent. Kappa alone is not enough, because the correction needs q0 and q1.

## 2. Free access to strong models

| Route | Limit and terms | URL, date | Mark |
|---|---|---|---|
| Kaggle Community Benchmarks | Free within quota limits; models from Google, Anthropic, DeepSeek and others. **Quota figure not found** (guessed docs address gave 404) | blog.google/innovation-and-ai/technology/developers-tools/kaggle-community-benchmarks/, 2026-01-14 | [R] |
| Kaggle Benchmarks Resource Grant | Larger quota, no amount given; OpenAI, Google, Anthropic, Grok, Qwen, DeepSeek; for novel benchmarks; application. Third-party copy of the call | 71north.github.io/Kaggle-Benchmark-Grant/, 2026-04-07 | [R] |
| OpenAI Researcher Access Program | Up to $1,000, valid 12 months, public models. Reviewed March, June, September, December; credit 4-6 weeks after the decision. Focus: responsible deployment, societal impact | openai.com/form/researcher-access-program, cached 2026-12-28 | [C] |
| Anthropic External Researcher Access | Free credits for AI safety and alignment topics; public models only; Usage Policy applies; amount not found | support.claude.com/en/articles/9125743 | [R] |
| Gemini API free tier | Limits are per project; daily quota resets at midnight Pacific. The page sends you to the AI Studio dashboard for the main text models; no free figure for them there | aistudio.google.com/docs/rate-limits, cached 2026-12-28 | [C] |

Recommendation [J]: try Kaggle first and read the quota in the account; then its grant; then OpenAI (next listed review: March 2027). Anthropic fits only if the work is honestly safety research.

## Not checked

Full text of the three agreement papers; Kaggle quota and publication terms; free-tier data-use terms; Groq, OpenRouter, Mistral, GitHub Models, Google and Microsoft research credits.
