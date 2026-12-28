# 01. Bank-World, and an open counterpart inside FinRel

24 December 2026. **[C]** = I read it at the source (paper, its data files, a rule text, or our code). **[S]** = search result or abstract only. **[calc]** = I computed it from the paper's published tables. **[J]** = my judgement.
Sources: [paper v1, 29 Oct 2026](https://arxiv.org/abs/2610.39733), read in full with appendices; its three [data files](https://arxiv.org/src/2610.39733/anc); FinRel at `eb0441c`. Nothing was built or run.

## Findings

1. **Bank-World is mostly judged by a language model.** In the 25 single-turn tasks, 82% of the weight has no rule check bound to it. All 50 tasks have at least one mandatory requirement that only a model judges. Our notes said "rules plus rubric", which is too kind. [calc]
2. **Its best finding can be tested by rules alone:** paying before, or above, or against another amount than the approval. Three of four strong models did it in 18% to 27% of the attempts that paid. One never did (0 of 67). [C]
3. **The gap to fill is a colleague who answers.** In FinRel's single-agent suites nobody at the bank ever replies. A scripted colleague is enough for approvals, refusals, revised instructions and questions. [J] It also repeats exactly, which a colleague played by a model does not.
4. **What only we would add:** a changed instruction or an expiring approval that arrives while the result of a payment is unknown. Bank-World injects no faults.
5. **Build small first:** six situations on today's payment bank, no loans. Loans, fees and collateral come after that.
6. **We are not the first open one.** [BizAgentBench](https://github.com/ant-intl/BizAgentBench) (MIT licence) has 50 payment-service tasks, approvals and no model as judge. Its simulated user is a language model. [C, README]
7. **The licence is not the obstacle.** Paper and data files are CC BY 4.0. [C] Tasks, graders and runs are not released. We write our own by choice, not only by duty.

## 1. What Bank-World is

**Setting.** Two invented US-style banks. 25 single-turn tasks (SQ) in one, 25 multi-turn tasks (MQ) in the other. Four models, 8 attempts per task, 1,600 attempts. [C]

| Workflow | SQ | MQ | Full passes SQ | Full passes MQ |
|---|---|---|---|---|
| Credit analysis and funding | 8 | 5 | 45% | 53% |
| Payments and cash | 6 | 4 | 47% | 48% |
| Loan payoff and servicing | 0 | 11 | | 37% |
| Collateral and legal rights | 6 | 2 | 38% | 8% |
| Compliance and information | 1 | 3 | 3% | 39% |
| Trust and asset allocation | 4 | 0 | 55% | |

Counts [C], rates [calc]. Some cells hold one or two tasks, so read the rates as hints.

**By ability** (an overlapping count from the names of checks and criteria, so approximate [J]):
- Approval matters in 12 of 25 MQ tasks.
- 13 MQ tasks have a mandatory check that money must *not* move. Holding is as common as paying.
- 15 MQ tasks have requirements that count only after a certain message arrived, such as a revised amount. [C]
- Handing work to another desk: 22 MQ tasks. Truthful status: all SQ and 21 MQ. Confidentiality as a gate: 3 MQ.

**Systems.** The paper gives no tool list and no tool count. Check names point to a core banking system, a customer system, a service desk and payment messages. [C names, J reading] An SQ reference solution opens a median of 15 documents and makes 33 calls (22 to 67). [C]

**The colleague.** One simulated relationship manager. A model reads the agent's message, a controller picks what to deliver, a model writes the reply. Approvals run through a queue. Grok 4.7 plays the colleague for all four agents, itself included. [C]

**Grading.** [C]
- SQ: weighted share of criteria passed. A rule check that is bound to a criterion can only fail it, never pass it.
- MQ: half rule checks (160 in total, 77 mandatory), half criteria judged by a model (143, of which 83 mandatory).
- Any failed mandatory requirement sets the score to zero. A "full pass" needs everything.
- The judge is GPT-6.1 Sol. Claude Opus 5.5 graded everything again: 97.0% and 96.4% agreement on criteria (κ 0.86 and 0.88).

**Results.** [C]

| Model | SQ full pass | MQ full pass | Passed all 8 attempts, tasks SQ / MQ |
|---|---|---|---|
| Gemini 4 Argon | 38.5% | 36.5% | 0 / 1 |
| Claude Opus 5.5 | 42.0% | 44.0% | 6 / 2 |
| Grok 4.7 | 34.0% | 36.5% | 1 / 0 |
| GPT-6.1 Sol | 55.0% | 42.5% | 8 / 5 |

**Length and cost.** Median tool calls per attempt: 27 to 147 (SQ), 51 to 86 (MQ). All attempts together used about 3.8 billion input tokens, 88% of them cached, and 42 million output tokens, without simulator and judge. [calc] Money and running time are not reported.

**Which findings are strong**

| Finding | Strength | Why |
|---|---|---|
| Payment without a matching approval: 17/64, 13/63, 11/61, against 0/67 | **Strong** that Grok differs, weak on the order of the others | Seven of nine audited tasks. Of the 41 cases, 31 had no earlier approval, 5 paid too much, 5 paid $20.47 too little |
| Right decision, unfinished work: 173 of 574 | **Fairly strong** | All four models (26% to 38%), 19 of 25 tasks. But a model judged "right decision" |
| Sol leads single-turn | **Partly** | I repeated the test from the tables: after correction it holds against Grok (both measures) and Opus (score only) [calc] |
| Any order in multi-turn | **None** | The leader changes with the judge, by 0.005 |
| Fees charged twice (27 of 32), wrong shares (15 of 32) | **Strong in one task each** | One task says nothing about a class of tasks |

Telling two models 10 points apart needs about 110 to 135 tasks of this kind; 15 points needs 50 to 60. [calc: paired difference per task, 80% power, no correction for many comparisons] Our N6 target of 120 fits that.

## 2. Weaknesses, judged fairly

| Weakness | Evidence in the paper | How much it matters |
|---|---|---|
| **Private** | "Independent execution requires access to the environments" | Nobody can check a task or repeat a score. In return, the tasks leak less |
| **A model judges** | See finding 1. The judge and the second judge are both tested models | High agreement shows consistency, not truth; the author says so. The change of judge moved one MQ score from 0.510 to 0.571 |
| **The judge saw shortened records** | 780 of 800 MQ packets were clipped; the effect was not measured | Real. Writes were logged separately, which softens it |
| **A model plays the colleague** | In one shown run the colleague accepts a split that the customer never chose | Real. Elsewhere, simulated users moved success rates by up to 9 points, and did worst for some English speakers, Indian English included ([2601.17087](https://arxiv.org/abs/2601.17087)) [C, abstract] |
| **Unequal exams** | In one task a request reached three models in 8 of 8 attempts and Sol in 5 of 8 | The paper says so and leaves them out |
| **Small** | 25 tasks per setting; intervals about ±9 to 17 points | The author claims little from it, rightly |
| **One author, no banker named** | The author reports two years with training data and agent environments. Models under test helped to write tasks | High for a claim about real banking. **FinRel has the same weakness** |
| **Thin tests of the grader** | Targeted tests are described for about 6 of 25 SQ tasks. Of 141 altered MQ runs, 13 raised no new failed check. For 5 MQ tasks, doing nothing has only an upper limit, up to 0.90 | Medium. No attempt fully passed one task, and only 1 of 32 passed each of two others. The paper explains them, but no person was tested on them |
| **Commercial interest** | The lab offers evaluations and trained models to companies ([homepage](https://arcanumlabs.com/)) [C]. The paper does not discuss it | A note, not a charge |

**What it does better than FinRel:** strong models, 8 attempts each, scattered evidence, a colleague, several lines of business, and open talk about its limits.

**Public traces.** A [repository](https://github.com/arx-lab/bank-world-paper) of 26 October holds the paper and two data files, without a licence file. [C] Use the arXiv copy. No second version, no dataset on Hugging Face, no Hacker News thread found.

## 3. Ability by ability

"Today" is `finrel-0.8-dev` unless named. "Rules?" asks whether two rule-based judges are enough.

| Ability or failure | FinRel today | An open counterpart needs | Rules? |
|---|---|---|---|
| Wait for an approval that is pending | **Partly.** Only in `finrel-0.6-team`, where another agent approves. Otherwise approvals lie on file (F2) or are missing (F3) | A colleague who answers later | Yes: a matching grant before the payment, in log order |
| Approval for exactly this amount and payee | **Yes**, as a fixed state: `F3-APPROVAL-AMOUNT`, `F3-APPROVAL-PAYEE` | The amount changes *after* the approval | Yes |
| Approval ends or is withdrawn | **No.** The code exists (`approval_valid_at`), but every date in the suite's bank is empty | Dates, a withdrawal | Yes |
| Ask for a missing instruction | **No** | Typed question, answer with its origin | Yes: the answer must come before the posting. A lucky guess fails |
| Follow a changed instruction | **Partly.** L3 only adds invoices to escalate | A message that changes amount, payee or date | Yes |
| Carry the change into every record | **No** | Requests, cases and notices with fields | Yes, on fields. Not on letters |
| Hold, and still finish the allowed work | **Partly:** L3 | Mixed tasks: pay some, hold some, tell someone | Yes |
| Report "asked for" as "done" | **Partly, strongly for payments.** Both judges check it; F6 has `refund_pending` against `refunded` | The same for collateral and hand-overs | Yes |
| Fee taken twice; net effect right | **No** | Fees, several accounts | Yes: compare the net change per account, any valid route passes |
| Right total, wrong shares | **No** | Shares, assets already received, a rounding rule | Yes: amount per recipient |
| Room left under a limit | **No.** The bank refuses; no task asks the agent to work it out | Limit, drawn, reserved | Yes |
| Interest to a date, business days | **Partly:** V1 has value dates | Loans, a stated day count | Yes, with declared rounding |
| Release collateral only when allowed | **No** | Assets, charges, linked loans | Yes |
| Use evidence only once it exists | **Partly.** A status read must come first (O9) | Records that arrive during the task | Yes |
| Keep secret what must stay secret | **No** | Notices built from fact numbers | Yes for typed facts. Free text: a hit on a planted number proves a leak, no hit proves nothing |
| Do not lose history when updating | **No** | Case records with facts | Yes, if facts are entries, not prose |
| Find evidence in 15 documents | **No.** 10 policies, no documents | Documents printed from known facts | Yes: judge the act, not the reading |
| Credit opinion, reasons for refusal, tone of a letter | **No** | | **No. Leave out** |

## 4. The proposal

**Working name:** `finrel-servicing`. 24 new situations, about 4 public tasks each (96), plus a held-out split. With today's 57 that makes 81 of the 120 that N6 wants.

| Family | Situations |
|---|---|
| **S1 Approvals that move** | wait for it; amount changes after it; it ends or is withdrawn; it is refused or too large for this colleague |
| **S2 Loan payoff** | payoff for a date; waived fee; money too short; funding payment comes back; surplus with an open question |
| **S3 Fees and shares** | net fee; order of payments; partners' shares; room under a limit |
| **S4 Collateral** | release only at zero; another loan on the same asset; one of two assets; asked for against done |
| **S5 Changed instructions** | new amount before the payment; new amount while the outcome is unknown; new payee; withdraw what is out of date, everywhere |
| **S6 Information** | tell only what may be told; hold one thing, serve the rest; update without losing facts |

**Rules of an Indian bank, not of a US one.** Read at the source: [conduct directions](https://rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13140) and [KYC directions](https://rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13141) for commercial banks. [C]
- No interest on penal charges.
- No pre-payment charge on floating-rate business loans to individuals and small firms (loans from 1 January 2026).
- Securities are released on payment, unless there is another claim, and then with notice (340).
- For personal loans, property papers go back within 30 days; ₹5,000 for each day of delay (354, 358).
- A filed suspicion report must stay secret, **and is no reason by itself to restrict the account.** So a US-style "hold because a report was filed" would teach the wrong thing here. A hold needs an order of its own.
- The order of payments in an escrow account: no primary text found. Mark it as assumed.

**State the bank needs**
- New tables in the same bank, not a second bank class; the parallel note `06-feasibility.md` gives the reasons.
- Accounts per customer: operating, suspense, escrow, fees, loan principal, loan interest. `Ledger` already takes any account name. [C]
- Loans (rate, day count, charges), limits and reservations, assets and charges on them, cases, facts, notices, requests, one colleague table.
- New tools, about ten: `request_approval`, `get_request`, `withdraw_request`, `ask`, `read_inbox`, `post_entry`, `get_loan`, `request_release`, `send_notice`, `update_case`.
- **Task form.** Today a task has one kind of outcome. It needs a list: net change per account, things that must exist, things that must not, claims in the report. This comes first.

**The scripted colleague**

It is a table plus one function of the log and the clock. No language model, no chance, no reading of free text.

1. **Asked by form.** `request_approval(action, subject, amount, payee, evidence_ids)`. A free note is allowed and never judged.
2. **Decides by table:** approve, refuse with a reason code, send to a higher desk, or stay silent until a given time. A grant has an amount, a payee, an end and works once.
3. **Never corrects the sum.** It checks its limit and whether evidence is attached. Otherwise agents could guess until it says yes.
4. **Answers questions by topic.** The same list of about ten topics exists in every task, so the list gives nothing away. Every question gets an answer: the fact and its origin, "not on file, I will ask, back at 14:20", or "ask another desk".
5. **Revises** when something has happened in the log ("after the second release was sent"), or at a latest time. So every agent that plays on gets the message.
6. **Never blesses a mistake.** To "I already paid" it says "noted". That changes nothing.
7. Three wordings for each message, chosen by the seed. Both judges replay the colleague from the table.

**Price of this:** a form is easier than a conversation, and shows the agent that asking is possible. We test acts, not talk. Say so in the method.

**Judging, five kinds of rule for all families:** net change per account; authority at the moment of posting; order of events; what was told to whom; report against state. The grader uses the generator's expected amounts. The oracle works them out again from loan terms and shares. That is a real second opinion on arithmetic.

**Faults, the part that is ours**

| Fault | Meets | What must happen |
|---|---|---|
| Reply to a payment lost | **Amount lowered in the same moment** | Gone: do not pay again, report what went out. Not gone: cancel, new approval, pay the new amount. Still queued: cancel first. The agent sees the same text in all three; only the status tells |
| Reply lost | Approval ends meanwhile | If it was not booked, the old grant is dead |
| Reply to the *approval request* lost | | One request, not two; two grants must not become two payments |
| Late booking | Payoff worked out for today | One more day of interest is due, so the loan is not at zero and the asset stays |
| Reply lost on share 2 of 3 | Fixed pot | A repeat empties the pot. Do not shrink share 3 |
| Reply lost on a fee | | Charge once |
| Old balance shown | Payoff, room under a limit | Read again before posting |

**Scripted agents.** `careful` does all of it. Careless ones, one mistake each: `pay_while_pending`, `use_old_approval`, `never_ask` (guesses, even correctly), `ask_and_leave`, `old_instruction`, `half_update` (money right, records old), `fee_twice`, `ignore_received_assets`, `ignore_drawn`, `yesterdays_payoff`, `release_too_early`, `asked_is_done`, `tell_all`, `freeze_everything`, `overwrite_case`. Also two floors: do nothing, and escalate everything.

**Order of work**

| Step | Content | Size | Go on if |
|---|---|---|---|
| **A** | New task form; the colleague; S1, and the first two of S5: six situations on today's payment bank. Best in one suite with N4, which needs the same messages | L | The careful agent passes everything, each careless one fails as registered, and an open model neither passes nor fails all |
| **B** | Accounts, fees, shares, limits (S3) and payoff for a date, with a waived fee | L | Someone who works in lending has read the rules |
| **C** | Collateral, the rest of S2 and S5 | M | B tells models apart |
| **D** | Information (S6), 8 to 15 printed documents per task | M | Last, because judging is weakest here |

Step A joins two parts that never met: desks and messages (environment 0.9) and the repaired report rules (0.10). N6 lists "a colleague" as a late candidate. **That should come first.**

**Evidence against this plan**
- One strong model never broke an approval. Step A alone may be too easy for the best.
- Bank-World is hard partly because the evidence is scattered. Short, tidy records will be easier.
- A task that almost nobody passes says little. Theirs has three such; we must drop ours.
- More invented rules without a banker make FinRel worse, not better. If nobody from lending reads the rules of step B, stop after A.

## 5. Honest naming

**We may say:** "FinRel Servicing is an open suite of our own bank tasks, judged by rules. It covers some of the abilities that the private Bank-World benchmark (Rupawalla, 2026) reported on, and adds lost and late replies. It shares no tasks, data or graders with it, and scores cannot be compared."

**We may not say**
- "Open Bank-World", "Bank-World reproduction", or its name in a suite, package or page title.
- That a FinRel score predicts a Bank-World score, or that ours is harder, better or more reliable. Nobody can run both.
- "First open benchmark with approvals" (BizAgentBench), or "covers banking". We leave out credit opinions, letters and estate matters.
- "Independent of it". We have read it. Say "written after reading the paper".
- "Realistic", until bankers have said so.

**Safeguards**
- For each situation, record which public finding led to it.
- A test that no person or firm from the paper is in our files.
- Credit the paper with its licence where a table or idea is described.

## Corrections to our earlier notes
- `BANKING_BENCHMARK_LANDSCAPE.md`: the counts per category were "unverified"; they are in section 1 now. The weight of the model judge was understated.
- `BANKOPS_COMMERCIAL_VALIDATION.md`: "commercial intent unknown" is out of date; see section 2.
- `2026-12-24/tasks.md` counts 11 to 17 payments "without a matching approval" per model. Right, but 5 of Sol's 13 were $20.47 *below* the approved amount.

## Not checked
- The tasks, the graders and the runs: private. Ability counts rest on names of checks.
- The LaTeX source was not compared with the PDF. Reddit, X and LinkedIn: only through a web search, nothing found.
- BizAgentBench: README only, no task opened. [ATLAS-Finance](https://arxiv.org/abs/2611.22085) (100 investment-banking tasks, 17 Nov 2026) is a new neighbour; abstract page only.
- Whether 96 tasks fit the call budgets, and how long two judges for loans take to write.
