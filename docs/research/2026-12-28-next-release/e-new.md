# New since about 15 December 2026 (checked 28 December 2026)

Two quick search rounds; no paper read in full. [C] = checked at the original source on 28 Dec; for papers this means only the arXiv date and the numbers in the row, in the abstract. [R] = abstract from an index, or search excerpt. [J] = judgement.

| Date | What | Why it matters to us [J] | URL | Mark |
|---|---|---|---|---|
| 18 Dec | "Who Holds the Wallet?": review of 24 transactional-agent workflows. None reported reconciling records after an uncertain outcome; 13 of 24 reported customer approval first. Has a 10-item reporting checklist | Strongest support for our lost/late-reply focus; map our report to the checklist | https://arxiv.org/abs/2612.30153 | [C] |
| 20 Dec | "Absence Is Not Permission": 34 scenarios (trading authorisations, ISO 20022-based payments), 65,280 trials, 4 open models. Declined 100% when the field excluded the request, 0.4% when the field was deleted | Closest new neighbour; ground truth comes from rules. Add missing-authority-field cases | https://arxiv.org/abs/2612.33455 | [C] date, 65,280; [R] rest |
| 23 Dec | LLM judges in cross-organisation agent systems: judges approved up to 96% of late refunds that the request assumed were on time | Argues against an LLM judge deciding money outcomes | https://arxiv.org/abs/2612.39883 | [C] date; [R] 96% |
| 16 Dec | C-Bench: rubric judging when rules change with state, banking included. Best judge averages 18.6% pair-exact agreement | Same point; its paired-case metric is worth copying | https://arxiv.org/abs/2612.25888 | [C] |
| 17 Dec | CyberTempt: shortcut completions in 21.5% of 4,320 runs. Three with no approval wait; much higher with a 180 s wait | Add slow-approval cases; score the path, not only the goal | https://arxiv.org/abs/2612.27877 | [C] date, 21.5%; [R] rest |
| 17 Dec | Pre-registered test of LLM action gates, 600 decisions. Re-runs flipped up to 5.7% of verdicts | If a gate or judge is ever used, report retest stability | https://arxiv.org/abs/2612.29776 | [C] date, 5.7%; [R] rest |
| 22 Dec | x402 payment defects: 90 artifacts, nine categories, including settlement inconsistencies | Source of realistic fault types | https://arxiv.org/abs/2612.36511 | [C] date, nine categories; [R] rest |
| 18 Dec | "Verify Before You Sign": gpt-5.6-luna copied 14 of 16 planted portfolios that broke the cash floor | Add wrong-tool-output cases; keep hard rules outside the model | https://arxiv.org/abs/2612.29821 | [C] date, 14 of 16; [R] rest |
| 14 Dec (v2 later) | VIC-HTN and RIVET: 4,300 replay-verified DeFi episodes | Neighbour, but not bank operations | https://arxiv.org/abs/2612.21640 | [C] date, 4,300; [R] rest |

## Known projects
- Bank-World (2610.39733): still v1, 29 October 2026. [C] arXiv API, 28 Dec
- Limbo (2609.29095): still v1, 24 September 2026. arXiv title: "Where Does Exactly-Once Live?" [C] arXiv API, 28 Dec
- tau2-bench: latest GitHub release v2.0.0, 20 October 2026; none since. Commits not checked. [C] GitHub API, 28 Dec, https://github.com/sierra-research/tau2-bench/releases
- EnterpriseSim (https://arxiv.org/abs/2612.01881) and BankGateBench (https://arxiv.org/abs/2612.04538, seen as v1): one search showed no newer item; versions not checked. [R]

## Just before the window
- 3 Dec: New York DFS request for information on consumer-facing agentic AI; answers due 16 February 2027. Law-firm summary: it asks about evidencing authorisation and preventing unauthorised actions. A possible outlet for our results [J]. https://www.dfs.ny.gov/industry-guidance/industry-letters/il20261203-Request-for-Information-Regarding-Consumer-Facing-Agentic-AI [R]
- 4 Nov: OCC supervisory framework, bulletin 2026-54. A vendor blog says it is an examiner resource that sets no expectations for banks. https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-54.html [R]
- 7 Dec: FINRA 2027 oversight report, with agent controls. https://www.finra.org/rules-guidance/guidance/reports/2027-finra-annual-regulatory-oversight-report/ai [R]

## Not found
- Payment products (AP2, Visa, Mastercard, Stripe): one search gave only overviews of earlier launches, no launch dated since 15 December.
- Incidents of an agent paying wrongly: one search gave liability warnings only, no documented case.
- GitHub: one search for "agent payment benchmark" repositories created since 15 December gave none.

## What to do [J]
1. Keep rule-based scoring as the authority; do not let an LLM judge decide money outcomes.
2. Add three case types: missing authority field, slow approval, wrong tool output.
3. Read 2612.30153 and 2612.33455 in full before claiming novelty.
