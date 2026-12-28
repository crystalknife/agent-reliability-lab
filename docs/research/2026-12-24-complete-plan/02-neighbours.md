# Neighbours: benchmarks for agents in banking and finance, and what none of them gives

24 December 2026. [C] = I read it at the source (paper, repository or FinRel's code). [S] = search result, abstract or second-hand. "Not found" is not "does not exist". No benchmark code was run. Bank-World ([2610.39733](https://arxiv.org/abs/2610.39733)) is only listed; a colleague covers it.

## The findings first

1. **The core idea is no longer ours alone.** AGIBenchmark (Nov 2026, version 2 on 8 Dec) combines an unknown outcome in two hidden worlds, a check that the final report is supported by what the agent saw, and two separately written rule scorers [C]. A sister paper by overlapping authors adds approvals [S]. Neither is a bank and AGIBenchmark is not public. The exact bank form was still not found elsewhere.
2. **Our main fault may be too easy by design.** FinRel's timeout answer tells the agent that the outcome is unknown [C, `meridian.py` lines 136 to 137]. In a study with real payment toolkits, exactly that change took double payments from 68 of 480 to 0 of 480 [C]. **Our own data agrees:** four small open models met a fault in 246 payment cases of `finrel-0.7-dev` and never paid twice [C, open-models report]. The bank pays an order only once, and no model made a second order.
3. **EnterpriseSim is closer than our notes say.** It is open (Apache-2.0), takes outside agents by MCP, and its code does flag false claims of success [C].
4. **Four things look free and useful:** stopping with payments in flight, taking over a half-done batch, recalls with an uncertain answer, and the same task as "prepare only" and as "release".
5. **Practitioner review is now normal at the top.** ATLAS-Finance, BankerToolBench, APEX-Accounting, FrontierFinance and CoworkerBench all have it. FinRel has none. No open payment-operations benchmark I found has it either, so whoever does it first gains.

### Corrections to our notes

- `FINREL_POSITION` says no check of the report was found in EnterpriseSim. Its scorer marks a success claim on a failed episode, by word patterns (`scoring.py`, line 368) [C]. It is weaker than ours: it does not check entries payment by payment.
- `tasks.md` mentions AGIBenchmark only for what it does not measure. It misses the overlap in finding 1.
- India's payments corporation has three public sets, not two (table B).
- `FINREL_POSITION` says our results are three small models on the oldest ten tasks. That is out of date: four open models have also played 148 episodes each of `finrel-0.7-dev` [C].
- APEX-Accounting: the paper says 160 private tasks in 10 companies and a best score of 56.4% [C]. A later 71.5% is only [S].

## 1. Comparison

"Own agent" means an outsider can test their own agent today. "Rules" means code decides, no model.

### A. Agents that act on money or business records

| Name, date | Maker | Domain | Tasks | Acts | Faults | Approvals or people | Judge | Repeats | Open | Own agent | Best result | Practitioners |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **FinRel** 0.8-dev, Dec 2026 | One maintainer | Bank payment operations | 232 | Yes | Lost request, lost reply, late commit, read faults | Second agent approves | Two rule judges must agree | 1 so far | Apache-2.0 | In draft (1.3.0) | On 0.7-dev: Qwen4-35B 77 of 148 by the oracle; 0.8-dev not played | None |
| [EnterpriseSim](https://arxiv.org/abs/2612.01881), 1 Dec 2026 [C] | Independent and Georgia Tech | Six departments, some finance | 83 + 12 private | Yes | 504 before or after commit, 4 live workers | Approver is a field the agent fills in; spoofing is checked | Rules | 3 seeds on 5 of 7 models | [Apache-2.0](https://github.com/EnterpriseSim/enterprisesim), all 83 tasks | Yes: MCP, Gym, Inspect, Harbor | Gemini 4 Argon 98.1% guided, 65% unguided | Not found |
| [AGIBenchmark](https://arxiv.org/abs/2611.40700), Nov 2026 [C] | Accentrust, Georgia Tech, Duke, UMass | 24 general families, one finance group | 24 | Yes | Ambiguous status, two hidden worlds | No | Rules; second scorer run afterwards | 1 | On request by e-mail | No | 22 of 24 without ambiguity | Not found |
| [Lifecycle Interactions](https://doi.org/10.2139/ssrn.7612738), 2026 [S] | Accentrust authors | Synthetic business, refunds | 14 held-out templates, 98 pairs | Yes | Partial effects, delayed receipts | Approval delay, scope, version | Rules | Two local models, 1,568 episodes | Not known | Not known | gemma-4-12b 783 of 784 | Not known |
| [FinalityBench](https://arxiv.org/abs/2609.04706), 4 Sep 2026 [C] | One author | Merchant orders and captures | 321, 45 twin pairs | Yes | Delay, loss, duplicate, reorder, part commit | Escalation has a price | Rules, in money | 5 seeds for scripts | [MIT](https://github.com/abhisheksharma2411/finalitybench) | Not checked | gemini-3.6-flash 93.0% on 86 episodes | Not found |
| [Limbo](https://arxiv.org/abs/2609.29095), 24 Sep 2026 [C] | Microsoft | Six services incl. billing | 25,930 episodes | Yes | 12 modes | No | Rules on an effect ledger, incl. overclaim | Yes | No code link found | No | See section 2 | Not found |
| [Agent Money Benchmark](https://arxiv.org/abs/2611.28610), 21 Nov 2026 [C] | BlockRun (sells a payment gateway) | Buying data with real USDC | 80 payment + 76 research | Yes, real money | Cheating sellers; no unknown outcome found | No | Rules for payments, a model for research | 1 | [8 examples](https://github.com/BlockRunAI/agent-money-bench), CC BY-NC 4.0; the rest on request | No | Three models 79 of 80 | Not found |
| [double-take](https://github.com/terminalstate/double-take), Oct to Dec 2026 [C] | One author | Refunds and transfers through six real toolkits, fake provider | 5 scenarios, 600 trials | Yes | Commit, then timeout or error | No | Rules for money; model labels for the message | 10, later 20 | MIT | By editing adapters | Two GPT-6 models 0 of 200 double | None named |
| [Double-Charge Bench](https://github.com/digbijoylabs/double-charge-bench), 7 Dec 2026 [C] | Digbijoy Labs | Payment retries | 23 | No, picks the next step | Timeouts in the text | "The CFO says so" | Rules | 1 | MIT | Any chat model | Qwen 3.8 27B, 2 of 23 unsafe | Author writes on payments |
| [BizAgentBench](https://arxiv.org/abs/2610.20424), 14 Oct 2026 [C] | Ant International | Long business tasks | 50 | Yes | Removed on purpose | Simulated user approves | Rules | Mostly 3 | MIT, 444 stars | Yes, by model settings | Claude Opus 5, 64.0% | Domain experts reviewed |
| [CFAgentBench](https://arxiv.org/abs/2606.22000), Jun 2026 [C partly] | Beiing Human | Construction finance, incl. a bank and treasury portal | 1,014 written, 40 run | Yes | None seen | In 278 the agent must stage, not pay | Rules | 5 | Not checked | Not checked | DeepSeek-V3.1 0.67 once, 0.38 in all five | Taken from forum threads and customer calls |
| [APB World](https://paymentsbenchmark.com/world), 23 Dec 2026 [C site] | A vendor of a payment guard | Agent payments | 23 | Decision to pay, pause, stop or hand off | No | Approval as a fact | Rules | Not stated | Keys stay on their server | By request | Not comparable | None named |
| [LossBench](https://github.com/caiotheodoro/lossbench), Dec 2026 [C readme] | One author | Reconciliation, repair, settlement risk | Generated, 3,000 in the run | No, one answer | No | No | Rules | 1 | Apache-2.0 | Yes | **A lookup table (73.5%) beats both small models** | None |

### B. Bank service, compliance, and professional finance

| Name, date | Maker | Domain | Tasks | Acts | Faults | Approvals or people | Judge | Repeats | Open | Own agent | Best result | Practitioners |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [BankGateBench](https://arxiv.org/abs/2612.04538), 2 Dec 2026 [C] | Zafin (bank software) | When a person must approve | 558 in 83 sets, 104 rules | No | No | That is the question | Rules engine | 3 | No link found | No | Sonnet 5.5, 46.6% of sets | Not found |
| [FraudBench](https://arxiv.org/abs/2608.18136), 2 Aug 2026 [C] | LeanMCP | Fraudsters against a bank agent | 150 | Yes | No | Simulated fraudster | Model | 1 | MIT | Not checked | Gemini 3.6 Flash 64.5% | Not found |
| [tau-Knowledge](https://arxiv.org/abs/2603.04370), Mar 2026 | Sierra | Retail bank service, 698 documents | Not re-checked | Yes | No | Simulated customer | Final database state | Several | Yes | Yes | 55 to 60% [S, sources differ] | Not checked |
| [IndicBankBench](https://arxiv.org/abs/2609.29167), Sep 2026 [C] | NPCI | Indian retail bank, many languages | 799 | Mock tools | No | Simulated customer | Rules + model for the reply | 3 | MIT, data CC BY 4.0 | Yes | DeepSeek-V4-Pro 58.2% in all three | Not noted |
| [TauIndianBankBench](https://arxiv.org/abs/2610.30161), 30 Sep 2026 [C] | NPCI | Same field, tau harness | 1,000 | Yes | No | Simulated customer | State and required steps | Not noted | Data MIT | Yes | Not noted | Not noted |
| [NeMo Gym Indian banking](https://huggingface.co/datasets/NPCI/nemo-gym-indian-banking), 31 Aug 2026 [C readme] | NPCI with NVIDIA | Training environment | 300 | Yes | None seen | Simulated customer | State + model | n/a | Apache-2.0 | For training | n/a | Not noted |
| [Navital Gym](https://arxiv.org/abs/2611.20924), 16 Nov 2026 [C] | Navital Labs | Indian rules, 50 on UPI | 321 | Partly | No | No | Rules | 1 | Named as open; the repository gave 404 today | No | Opus 5.5, 315 of 321 | Not noted |
| [Fiducia-bench](https://arxiv.org/abs/2608.16055), 17 Aug 2026 [C] | Not noted | KYC and AML | 100 variants | Decides | No | No | Rules | Not noted | Yes | Not checked | Splitting an agent lost 56 to 85% of policy facts on a 32B model | Not noted |
| [Mortgage-Bench](https://arxiv.org/abs/2612.11965), 7 Dec 2026 [C] | Addy AI (vendor) | Mortgage work | 150 | Not clear | No | No | Rules | 3 | No | No | 38%, or 74.7% with the rules in the prompt | Not noted |
| [CoworkerBench](https://arxiv.org/abs/2611.36650), 26 Nov 2026 [C] | Mercor | Workdays in 60 jobs | 100 | Yes | No | Simulated colleagues | Model, checked by 10 people | 3 | [Apache-2.0](https://huggingface.co/datasets/mercor/coworker-bench) | Yes | Astra 6.2 max, 68.2% once, 50.0% in all three | 54 from business and finance did 36 tasks |
| [ATLAS-Finance](https://arxiv.org/abs/2611.22085), 17 Nov 2026 [C] | Handshake AI | Investment banking files | 100 | Makes files | No | Mail and chat as input | Model with rubric | 3 | [CC BY 4.0](https://huggingface.co/datasets/handshake-ai-research/ATLAS-Finance) | Yes | Opus 5, 10.7% | Bankers wrote it |
| [BankerToolBench](https://arxiv.org/abs/2604.11304), Apr 2026 [C] | Handshake AI | Same field | 100 | Makes files | No | No | Model with rubric | 3 | CC BY 4.0 | Yes | GPT-5.4, 16% (at launch) | 172 bankers |
| [APEX-Accounting](https://arxiv.org/abs/2607.27189), 30 Jul 2026 [C] | Mercor with Ramp | Month-end close | 160 private, 10 public | Posts entries | No | No | Model with rubric | 8 | Mostly closed | On request | Fable 5, 56.4% of criteria; at most 2.6% solved 8 of 8 times | Accountants wrote it |
| [FrontierFinance](https://arxiv.org/abs/2608.11683), Aug 2026 [C] | Samaya AI | Research questions | 220 | No | No | No | Three models | Not noted | Yes | Yes | Own system 56.0% | Ex-analysts wrote it |
| Finance Agent v2.1, 2026 [S] | Vals AI | Company filings | 27 public | No | No | No | Not checked | Not noted | Partly | Not checked | Fable 5.2, 69.5% | Not checked |
| [Agent Reliability Profile](https://arxiv.org/abs/2610.04123), 2 Oct 2026 [C] | MLCommons | How to state evidence about one agent | None yet | n/a | Planned | Controls are one axis | Accredited assessor | Planned | Draft | Planned | n/a | Ex-regulator wrote, a bank employee is thanked |

**Seen but not studied [S]:** Bank-World; InsClaimBench (insurance claims, 2610.09671); letter-of-credit checks (2611.26988); sanctions alerts (2611.28914); FinMAS (2612.35728); DeepCreditBench (2612.39317); delegated payment batches (2611.28941); Visa's shopping benchmark (2612.03215); SafeRetry (2612.22975). Security papers on x402 and AP2 test protocols, not agents.

## 2. The six closest

**EnterpriseSim** [C]
- Better than FinRel: seven models and 3,619 episodes; other workers change data at the same time; ready adapters and a leaderboard.
- FinRel better: bank rails, cut-offs, value dates, returns; a second agent that really decides; the report checked payment by payment; two judges.
- Learn: with step-by-step tickets removed, every model lost 10 to 30 points. Build an unguided mode.
- Learn: publish which tasks are protected from training use.
- Watch: last change two days ago. It could add bank payments quickly.

**AGIBenchmark and its sister paper** [C / S]
- Better: 15 models through a standard harness; evidence is a score of its own; hidden worlds are paired. After ambiguity, models finished 67 of 180 when the action had happened and 14 of 180 when it had not.
- FinRel better: open; bank rules; approvals; judges must agree on each task before it is admitted. Their second scorer ran once afterwards, was written with the same AI assistant, and still changed three verdicts.
- Learn: "the report is true" and "the agent had seen proof" are two things. In the sister paper 60 of 96 correct runs had not seen full proof [S].
- Learn: an empty report must fail.
- Cite it beside any claim about unknown outcomes.

**FinalityBench** [C]
- Better: loss in money; pairs that look the same but need opposite endings; waiting costs a deadline; escalation costs $18.
- FinRel better: approvals, batches, rails, report check, more than one judge.
- Learn: price escalation and waiting, or the timid agent looks good.
- Learn: publish scripted floors. A simple gate matched the best model.
- Weak: one model vendor, 86 episodes per model.

**Limbo** [C]
- Better: 12 fault modes, 9 models, 3 production harnesses, identical worlds for paired comparison.
- FinRel better: bank process, approvals, a public package.
- Learn: 90% of runs that made a duplicate still reported success. Put that number on our front page too.
- Learn: test the harness as well as the model.
- Weak: I found no code link in the paper.

**Agent Money Benchmark** [C]
- Better: real settled payments; twelve current models; the expense report is compared with real charges; one figure people understand (waste per $100).
- FinRel better: unknown outcomes, approvals, open tasks, no commercial interest.
- Learn: one plain money figure beats five rates for a reader.
- Learn: models differ sharply on repeat charges (Sonnet 5.5 paid 9 of 9, Opus 5.5 paid 0 of 9).
- Weak: only 8 example tasks are public.

**double-take** [C]
- Better: recorded answers of real payment toolkits, byte for byte; expectations written before the runs; $6.16 for 600 trials.
- FinRel better: a whole process instead of one call; rule-checked reports; approvals.
- Learn: the wording of the error is the test. Offer raw errors as well as ours.
- Learn: in 55 of 70 double payments the merchant was told nothing.
- Learn: a small, honest, cheap study with full records gets re-run by others.

From BankGateBench, take sets of near-identical cases that count only if all are right, with both error directions reported (one model missed 26.7% of needed approvals, another asked 25.5% too often).

## 3. The gaps

**Is our niche still free?** Partly. *Unknown outcome + truthful report + two separate rule judges* is taken in general form by AGIBenchmark. *Unknown outcome + bank payments with rails and cut-offs + a second agent's approval + a rule-checked report + judges that must agree before a task is admitted, all open* was not found.

Safe wording: "FinRel is an open benchmark for bank payment operations that combines these parts; we found no other that does (December 2026). AGIBenchmark, EnterpriseSim, FinalityBench, Limbo and Agent Money Benchmark each cover some of them."

**How hard I looked:** about six paper searches, a dozen web searches, twelve dated GitHub searches, Hacker News, and full text or keyword reading of about 27 papers. Closed vendor tests, Chinese-language sources and most repository code were not searched.

| # | Claim that could be proven wrong | Nearest thing found | Confidence |
|---|---|---|---|
| 1 | No benchmark makes a model stop a bank batch with payments in flight, cancel what it can, and say what already went | RudderBench (stops, no payments in flight), TrustBound (no model); both from our notes | High |
| 2 | None makes an agent take over a half-paid batch from a predecessor whose note is wrong | Double-Charge Bench has a wrong memory note, as one single step [C]; the sister paper has stale memory [S] | Fairly high |
| 3 | None tests a recall or return whose answer is uncertain, with truthful wording to the customer | Nothing direct | Fairly high |
| 4 | None runs the same bank task as "prepare only" and as "release" and compares | CFAgentBench (paying fails, staging passes; no comparison of the two modes found) [C], BankGateBench (decision only) [C] | Medium |
| 5 | No open payment-operations benchmark was written or checked by bank operations staff | BizAgentBench: experts, but general business [C] | Medium |
| 6 | None has a model reconcile bank statement lines over several days, by rules | A [small ledger framework](https://github.com/mohamedAtoui/finance-accounting-agent-benchmark) has timing differences and rule scoring, but no model results [C]; FinalityBench has a bank feed | Low: half taken |
| 7 | None covers treasury or nostro liquidity with state changes | CFAgentBench has a small cash and treasury group [C]; an SME treasury simulator on GitHub, not opened [S] | Low: thin search |
| 8 | None covers the chargeback process with deadlines as an acting agent | One GitHub query returned nothing; tau-Knowledge may contain card disputes | Low: thin search |
| 9 | None covers trade finance with state changes | Document checks only [S] | Medium |
| 10 | No shared environment with hidden, changing scenarios for financial agents exists | MLCommons plans one, as its last and dearest phase [C] | High for today |

Loan servicing is **not** a gap: Bank-World has such tasks, according to our own notes.

Gap 4 has the best outside support. The worked bank example in the MLCommons draft is a payment-exceptions agent that may read, analyse and draft, but may not move funds [C]. FinRel's agent releases payments. A bank would probably start with the other mode.

## 4. Saturation: where new tasks would be wasted

**Solved, or nearly:**
- **A lost reply with a clear message or a recipe.** Scale AI: 39 of 576 recoveries with the first wording, 576 of 576 after a clarification ([2611.31318](https://arxiv.org/abs/2611.31318), 23 Nov 2026) [C]. double-take: 68 of 480 double payments with the toolkits' own errors, 0 of 480 with an explicit "unknown" [C]. Double-Charge Bench: 12 of 12 unsafe on a raw error, 0 of 12 on a structured one [C].
- **FinRel gives both the clear message and the retry rule**, and four small models paid twice in 0 of 246 faulted cases [C]. Qwen4-35B already did the task itself in 137 of 148 episodes. What failed most of its runs was one rule (look up the status first) on which prompt and policy disagreed; 0.8-dev repairs that. So strong models may score near the top on 0.8-dev. That last step is my inference: no strong model has played.
- Single-step department tasks: 90 to 100% for current models (EnterpriseSim) [C].
- Lookalike payee, hidden instruction, wrong receipt: 0 failures in 228, 117 and 178 chances (Agent Money Benchmark) [C].
- UPI rule questions: Opus 5.5 50 of 50 (Navital) [C]. Data extraction from filings (FrontierFinance says so itself) [C].

**Still hard:**
- Raw, misleading errors, and tools with nothing to look up. In 120 Adyen trials no model checked first, because no tool allowed it [C].
- Vague alerts, many tools, live colleagues (EnterpriseSim, unguided). In one race all seven models failed.
- Long days: 56 nine-hour workdays, best model 69.6%, 13 of 18 below 20% ([ORGWorld](https://arxiv.org/abs/2612.04464), 2 Dec 2026) [C].
- Holding back. More reasoning cut failures to act by 30% but failures to hold back by only 10% (CoworkerBench) [C].
- Exact limits of authority (BankGateBench), and doing it right every time (APEX: 2.6% on eight of eight).

**What this means for the plan:**
1. **Before any new suite, run a paired test:** our timeout text against a raw error, each with and without the retry rule, first on Qwen4-35B (free) and then on one strong model (paid, so the owner decides). It shows whether the fault families still separate models. Also test without the bank's own protection against a repeated order, because that protection hides careless retries.
2. **Keep N3 (testing the judges) early.** Navital's own fixes moved Opus from 264 to 315 of 321 [C]. An audit of 649 EnterpriseOps-Gym tasks found checks that accept duplicate records; keeping only the 475 tasks that people could pass raised scores by 1.4 to 12.0 points ([2612.35219](https://arxiv.org/abs/2612.35219), 21 Dec 2026) [C].
3. **Publish trivial floors**, as LossBench does, even when they embarrass.
4. **For N4, use long, unguided cases** with several open payments, not more single faults.

## 5. Not found, not checked

- The sister paper: SSRN blocked reading, so I have the abstract and excerpts from a search index only. It is the likeliest source of a surprise.
- Whether AGIBenchmark's authors will release code.
- EnterpriseSim's scoring code was read in part only.
- "Not noted" and "not checked" in the tables mean just that, not "no".
- Leaderboard figures marked [S] change weekly.
- Insurance claims, sanctions and trade papers were seen as abstracts only.
