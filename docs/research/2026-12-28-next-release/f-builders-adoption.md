# Builders' untested needs, and small-benchmark adoption (2026-12-28)

Short note: two short search rounds under a hard deadline. [C] = checked at source. [R] = read only as a search excerpt of the linked page, page not opened. [J] = judgement. Undated pages are marked "not found".

## 1. What builders and buyers say they cannot test

| Finding | URL | Date | Mark |
|---|---|---|---|
| Reddit AI_Agents post: agent believes a convincing email, pays the wrong account, and the log looks perfect | https://www.reddit.com/r/AI_Agents/comments/1y235ij/if_an_agent_can_still_move_money_after_its_prompt/ | not found | [R] |
| Reddit FPandA advice on AP tools: judge exceptions (price mismatch, duplicate, credit note), not invoice capture | https://www.reddit.com/r/FPandA/comments/1xunqd2/ai_for_accounts_payable/ | not found | [R] |
| Reddit ERP advice: test duplicate-invoice detection hardest before buying | https://www.reddit.com/r/ERP/comments/1yclm8x/invoice_automation_that_handles_the_exceptions/ | not found | [R] |
| Vendor: asks whether a retry, timeout or replay can produce two payments; says a sandbox pass does not prove production readiness | https://getfailsafe.com/mas-agentic-money-sandbox-assurance | not found | [R] |
| Kybernis founder (HN): agents retry and re-plan while infrastructure assumes actions run once | https://news.ycombinator.com/item?id=47267063 | 2026-03-05 | [C] |
| Khaos author (HN): most payment/PII agents could be tricked past safety policies in under 30 seconds (self-reported; 1 point) | https://news.ycombinator.com/item?id=46997680 | 2026-02-13 | [C] |
| SyncAI founder (HN): AP automation worked for ~90% of documents; the other 10% was the problem | https://news.ycombinator.com/item?id=46593987 | 2026-01-12 | [C] |

These sources describe what to test. None is a direct "we cannot test this" statement: **not found**. Most are buyer advice or people selling a fix.

## 2. What drove or limited adoption

| Finding | URL | Date | Mark |
|---|---|---|---|
| Terminal-Bench co-creator names easy adoption (Docker, one line) and a capability people care about that is not already measured | https://snorkel.ai/blog/benchtalks-alex-shaw-terminal-bench-harbor-building-the-benchmark-factory/ | not found | [R] |
| Terminal-Bench team claims use by virtually every frontier lab, 1k Discord members, 100 GitHub contributors (self-reported) | https://www.tbench.ai/news/announcement-2-0 | 2025-11-07 | [C] |
| Three merged tasks earned co-authorship; tasks passed CI and human review | https://speed1313.github.io/en/posts/terminal-bench/ | not found | [R] |
| A visible rank gave others something to announce: HN post about topping TerminalBench, 393 points, 148 comments | https://news.ycombinator.com/item?id=47920787 | 2026-04-27 | [C] |
| Trust risk: the same post mentions many reports of cheating on Terminal-Bench 2.0 | https://news.ycombinator.com/item?id=47920787 | 2026-04-27 | [C] |
| Terminal-Bench 1.0 had task defects, e.g. a YouTube task broken by changing anti-bot rules; 2.0 added verification | https://www.tbench.ai/news/announcement-2-0 | 2025-11-07 | [C] |
| Little notice: "GPT-6.2 Sol in 123 finance-agent runs" (invoices, payments, credit memos), 1 point, 0 comments; owner not checked | https://news.ycombinator.com/item?id=50855522 | 2026-12-11 | [C] |
| Harbor: 8,480 stars, 2,542 forks | https://github.com/harbor-framework/harbor | 2026-12-28 | [C] |
| tau-bench 1,542 stars; tau2-bench 2,708 | https://github.com/sierra-research/tau2-bench | 2026-12-28 | [C] |
| Inspect Evals: 798 stars but 528 forks | https://github.com/UKGovernmentBEIS/inspect_evals | 2026-12-28 | [C] |
| Low-star contrast: SecondState finance-agents-benchmark, 5 stars, created 2026-09-27 | https://github.com/SecondState-ai/finance-agents-benchmark | 2026-12-28 | [C] |

Stars show attention, not use. Why the low-star projects stalled: **not found**; the finance example is also only three months old. Proof that a leaderboard caused adoption, and any CI-gate example: **not found**.

## 3. What this suggests [J]

- Lead with wrong payee after a persuasive email, duplicate payment after retry, and AP exceptions. Grade the final ledger, not the agent's log.
- Make the first run one command.
- Publish in a format people already run (Harbor or Inspect) before building a new hub.
- Offer named credit for accepted tasks.
- Before relying on demand, interview builders: this note does not prove they lack such tests.

## Not covered

Hacker News: one page of results for five queries, post text only, comment threads not read. GitHub issue searches returned nothing. No talks or podcasts were opened; agent-reach was not used.
