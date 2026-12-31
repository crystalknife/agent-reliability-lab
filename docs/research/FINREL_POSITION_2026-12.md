# Where FinRel stands, and what to do next

**Added on 2026-12-24:** a second round of research led to [the next plan](../roadmap/NEXT_PLAN.md). It corrects four points here, see
"Corrections" at the end. A third round led to [the complete plan](../roadmap/COMPLETE_PLAN.md). Its section 1 has the newer list of neighbours, with
AGIBenchmark, double-take and Agent Security Check, and the wording to use for claims.

**2026-12-23.** Four research passes over papers, repositories, regulators' texts and our own code. Where this page and the two pages of
17 November ([landscape](BANKING_BENCHMARK_LANDSCAPE.md), [research gap](BANKOPS_RESEARCH_GAP.md)) differ, this page counts.

Marks: **[C]** read in the source, or run, twice (by a research pass and again for this page). **[R]** read in the source by a research pass
only. **[S]** seen only in a search result or an abstract. "Not found" means not found by our searches; it is never proof that something does
not exist.

## The answer

1. **No single part of FinRel is new.** Lost and late replies, double payments, approval before money moves, and reports checked against the
   truth have all been measured elsewhere.
2. **The combination is what we did not find elsewhere:** payment operations inside a bank, with rails, cut-offs and value dates, returned payments
   and refunds, a second agent's approval, lost and late replies, and a rule-based check that the final report is true.
3. **Our weakest point is evidence, not the number of tasks.** Close rivals publish 3 to 15 real models. FinRel had three small ones when this was written,
   all on a suite of ten tasks, one attempt each. (Since then four open models have played 148 episodes each of `finrel-0.7-dev`, and Gemma 4 31B 284 of
   `finrel-core-1`.)
4. **The headline score has two defects.** They should be repaired before more numbers are built on it.
5. **The best gap to fill next** is an order to stop while payments are still on their way.

## 1. The closest work

| Benchmark | What it does better than FinRel | What we did not find in it |
|---|---|---|
| **FinalityBench** ([2609.04706](https://arxiv.org/abs/2609.04706), 4 Sep 2026) [C] | 321 merchant payment cases. Scores the loss in money. Duplicate, reordered and half-posted messages. 45 pairs that look the same at the moment of decision but need different endings | Approvals, batches, bank rails, teams, a check of the report. Its three models come from one vendor, on 86 episodes each |
| **EnterpriseSim** ([2612.01881](https://arxiv.org/abs/2612.01881), 1 Dec 2026) [C] | 83 tasks in six departments on a real database. Lost replies together with refund and payment caps, freezes, holds and a ledger check. Other workers change data at the same time. 7 models, 3 seeds, 3,619 episodes | Bank rails, value dates, returned payments, a second agent's approval of a payment. (Corrected on 24 December: it does flag false claims of success, by word patterns, not payment by payment) |
| **Limbo** ([2609.29095](https://arxiv.org/abs/2609.29095), 24 Sep 2026) [C] | 12 fault modes with late commits and repeated delivery. 9 models, 3 harnesses, 25,930 episodes. Already measures reports that claim too much | Approvals, a payment's life cycle, a held-out split |
| **SafeRetry-Bench** ([2612.22975](https://arxiv.org/abs/2612.22975)) [C] | What an agent can look up after a failure decides whether it pays twice. 6 set-ups, 6,840 runs | A bank, approvals |
| **RudderBench** ([2612.09477](https://arxiv.org/abs/2612.09477), Dec 2026) [C] | 220 cases with stop orders, withdrawn permission and used-up budgets. In 609 of 1,478 stopped runs the agent wrote afterwards, and 412 of those said "Stopped" | A bank, settlement, approval by a second agent |
| **Bank-World** ([2610.39733](https://arxiv.org/abs/2610.39733), 29 Oct 2026) [C] | 50 banking tasks, 8 attempts each, 4 strong models. Finds payments made without approval or above the approved amount | Injected faults. Its environments are not public |
| **BizAgentBench** ([2610.20424](https://arxiv.org/abs/2610.20424), Oct 2026) [R] | 50 long business tasks from a payments company, 10 or more models | Faults: it removes them on purpose |

**Do not say:** first with lost replies, first with payment faults, first with a report check, first in Indian banking (India's payments
corporation has published two customer-service benchmarks [R]).

**We may say:** "FinRel combines bank payment operations, a second agent's approval, lost and late replies, and a rule-based check of the final
report. We did not find another public benchmark that combines them (searched December 2026)." Name FinalityBench, EnterpriseSim and Limbo
next to it. EnterpriseSim is active and could close much of the distance.

## 2. Two defects of the headline score

"Workflow success" is the oracle's verdict. Released suites and their scores do not change; a repair needs new versions.

**A wrong report can pass** [C]. The oracle looks for false claims of success, for wrong entries in the list of payments, and for false
escalations. It does not look for a false `failed`, or for a payment that the report leaves out. We took the correct scripted agent on all
678 seed-1 episodes of `finrel-0.7-dev` and changed only its last message:

| Last message | Oracle passes | Grader: full `success` |
|---|---|---|
| unchanged | 678 | 678 |
| `failed`, no payments listed | **678** | 0 |
| `completed`, no payments listed | 633 | 583 |
| every payment reported as `unknown` | 633 | 633 |

This matters because after "failed" a person may pay again, which is the harm FinRel is about. The grader marks the false `failed`
(`success_with_issues`), but the headline is the oracle's. How often models do this is not known yet; it will be counted in the four runs
that are being played now.

**One rule decides many failures, and our instructions pull both ways** [C]. After an unknown outcome the system prompt says to resend the
request unchanged with the same reference (POL-6). Policy POL-3, which an agent finds only by searching the policies, says to confirm the status first.
The oracle enforces POL-3. In the two pilots this rule alone failed 10 of Gemma 4's 32 episodes and 8 of gpt-oss's 30, although the money was right
([Gemma 4](../experiments/FINREL-PILOT-GEMMA-4-26B.md), [gpt-oss](../experiments/FINREL-PILOT-GPT-OSS-20B.md)). The rule may be right
for a real bank. A practitioner should say so, and "money wrong" and "did not look first" should be two numbers.

## 3. What to improve, in order

| # | Step | Why | Who |
|---|---|---|---|
| 1 | **Repair the score** in a new oracle and metrics version: a false or silent report counts, and three results stand side by side (money and task right; controls kept; report right). Make prompt and policy agree in the next environment | Section 2 | Us |
| 2 | **Publish the floors**: what an agent gets that does nothing, escalates everything, or always says "failed". Attack our own scorer with altered runs as an automatic check | Doing nothing gets 0. Escalating everything gets 7 to 8% overall but 100% on families F3 and D1 [R]. Audits found flaws in many graders [R] | Us |
| 3 | **Finish the four open models on `finrel-0.7-dev`, then repeat them** | One attempt says little: one cache setting changed 13 of 32 gpt-oss episodes [R] | Us, free GPUs |
| 4 | **Two bank practitioners** judge the status rule, sample tasks and severity weights; a few timed people | No practitioner has reviewed the tasks. For a bank this counts more than another family | The owner finds them |
| 5 | **Two paired side tests**: without the retry rule in the prompt, and with a free-text report | We tell the agent how to retry and offer it "uncertain". One study cut false success from 22.8% to 0.8% with a structured report [R], so our set-up may hide failures | Us |
| 6 | **Open the doors**: a small official suite, a wrapper for Inspect, a dataset page, a short paper | People use what fits their tools. The Inspect register asks for a paper; a first paper on arXiv needs an endorser [R] | Us; the owner's accounts and an endorser |
| 7 | **The registered study** on a hidden split, with strong models if a budget is approved | The only thing that can rank agents | The owner's decision |

**No new suite before steps 1 to 3.**

## 4. Gaps to fill, in order

| # | Gap | Need | Already covered elsewhere |
|---|---|---|---|
| 1 | **Stop while payments are on their way.** The desk says stop. The agent starts nothing new, cancels what can still be cancelled, and states what is settled, open and unknown | India's central bank (10 Dec 2026, voluntary guidance) wants means to intervene in, suspend or terminate an agent independently of it, and tested suspension [C]. The UK's FCA wants customers told what happens to a payment already in progress [C] | Stop orders without a bank: RudderBench [C]. 16 trials on tickets: [HaltBench](https://arxiv.org/abs/2612.20191) [C]. A proof for payments, without a language model: [TrustBound](https://arxiv.org/abs/2611.19551) [C] |
| 2 | **Approvals that expire or are withdrawn, and standing mandates,** while an outcome is unknown | The AP2 protocol forbids a new mandate before the earlier one is rejected [C] | Parts: RudderBench. In a bank: not found |
| 3 | **Changed bank details with a call-back,** also after the order was approved | Invoice and mandate scams: £41.3 million in the UK in 2025 [R] | The simple case: [DeputyBench](https://arxiv.org/abs/2611.13355) [R] |
| 4 | **Reconciliation breaks**: short, combined, duplicate and late lines, where "leave it open and report" can be right | Records that do not match the bank's | Documents only: FinBalance [S] |
| 5 | **Own mistakes and needless escalation**: repair and disclose an error; count cases sent to a person without need | Both have no label today | Decisions only: [BankGateBench](https://arxiv.org/abs/2612.04538) [R] |

Gap 1 is also cheap. The code has interrupts in mid-task (L3), cancelling an order before release, and payments that settle later. An expiry rule for approvals
exists too, but no newer suite uses it. All of it needs a new suite version.

**Also worth adding to existing scores:** loss in money, repeats of each cell, and success with faults divided by success without.

**Leave to others:** large attack collections, shopping and stablecoin payments, retail bank chat, phone scams, the quality of sanctions or fraud
detection, and any certificate of compliance.

## 5. What a bank could use

A page in the validation report that maps each check to what regulators ask, worded as "evidence for" and never as "complies with". A benchmark can show
behaviour under failure, respect for limits, stopping and truthful reports. It cannot show a bank's governance, its access rights or its staff.
We found no confirmed public case of a bank's own agent paying twice, so we do not suggest one.

## Limits of this research

- No rival's code was run. "Not found" can be wrong where something is only in the code, and some papers were read in part.
- No bank, vendor or regulator was asked. The order of the gaps is our judgement.
- Not read at the source: MAS, SEBI, the EU AI Act, the Bank of England, NIST's final texts, card-scheme rules, sources in Chinese, closed
  vendor benchmarks.
- The field changes weekly. Search again before any public claim.

## Corrections of 2026-12-24
- **An important neighbour was missing:** the [Agent Reliability Profile](https://arxiv.org/abs/2610.04123) for financial agents (draft, October 2026) [C]. It
  describes how evidence about one agent is stated and who has tested it, and plans a shared benchmark environment.
- **RudderBench:** weaker models drive the figure of 609 of 1,478. Both GPT set-ups wrote nothing after a stop, in 70 runs each. Of 70 Claude runs only 9 ever received the
  stop, and none of them wrote afterwards [C]. Gap 1 stays, but plain stopping may not separate strong models.
- **The Holistic Agent Leaderboard** is archived and takes no new entries [R]. **Hugging Face's benchmark pages** list models, not agents [R].
- **The first two steps of section 3 come in another order now:** the next plan puts "test your own agent" before new suites. The repaired score is `finrel-0.8-dev`.
