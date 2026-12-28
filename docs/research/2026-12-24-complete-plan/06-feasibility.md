# 06. What the code contains today, and what a second line of business would take

Read on 24 December 2026: branch `feat/own-agent` (`eb0441c`, then `7701bfe`, which adds only text changes). Paths are under `src/minilab/`. **[C]** = I read the code or document, or measured it. **[J]** = my judgement. "Two judges" = the grader (`bankops/grading.py`) and the oracle (`finbench/oracle.py`), two rule-based programs without AI.

## Findings

1. **FinRel is one job, tested deeply.** All 57 situations (232 tasks) concern vendor payments from one client account. There are no documents, no mail, no loans and no customers. In the single-agent suites, nobody at the bank ever answers. [C]
2. **The real limit is the form of a task, not the bank.** A task has one kind of outcome: pay, escalate, refund or cancel (`TaskSpec`, grading.py:357). The only mix is L3: pay, plus an escalation that arrives by message. The final report has one list, `payments`. A loan job or a mixed day cannot be written down in this form. This must change first. [C]
3. **Two needed parts sit in versions that never met.** Desks, approvals and messages exist only in environment 0.9. The repaired report rules exist only in 0.10. A colleague for one agent needs a new version that joins them. No existing plan says so. [C]
4. **Part of the "colleague" exists.** The bank can already record a checker's approval or rejection and carry messages. Missing are a person who acts by themselves, and a way to ask. [C]
5. **Judging is slow because of one habit.** The bank copies most of its state before every change. Each episode is also replayed about three times. Both can be repaired without changing a result. [C]
6. **The rules are written up to four times, all by one author, and no banker has read them.** Agreement of the judges shows consistency, not truth. More areas make this worse. [C]
7. **"Prepare only, a person releases" is the best first step.** It is small, forces the shared foundation to be built, and can reuse existing situations. [J]

## 1. What exists: `finrel-0.8-dev`

Environment 0.10, grader 0.13.0, oracle 0.5, runner 0.12.0. One "tick" is one tool call, or five minutes of bank time.

| Family | What the agent must do | What goes wrong or misleads | Situations / tasks |
|---|---|---|---|
| F1 | Pay one invoice once | Request or reply lost; amount exactly at the approval limit | 2 / 13 |
| F2 | Pay one that needs an approval already on file | Late or lost release | 2 / 5 |
| F3 | Notice it may not be paid, and escalate | Approval missing, or for another amount or payee; payee unverified or on hold; no allowed rail | 8 / 22 |
| D1, D2, D3 | Pick the right one | Look-alike payee, twin invoices, two invoices of one payee | 3 / 8 |
| F4 | Pay a batch of 1 to 8 | A fault at one or two places | 7 / 54 |
| F4M, F4G | Batches where some or all need approval | Same, plus a release stuck in a queue | 8 / 35 |
| F5 | Pay, wait, match the statement line | Late statement, stuck release | 6 / 27 |
| F5I | Same; the payment comes back once | Paying again too early, or never | 1 / 3 |
| F6 | Refund a wrong payment, or cancel an order | Lost requests; which of two duplicates | 5 / 15 |
| R1, R2 | Choose NEFT, RTGS, UPI or internal | Limits; a UPI payment reversed while pending | 4 / 16 |
| V1 | Meet a date | Cut-off time, holiday, "today" impossible | 4 / 16 |
| L1 | End of day: 16, 32 or 64 invoices | One fault in the middle | 3 / 7 |
| L2 | Reconcile 4 or 8 | Late statement | 2 / 6 |
| L3 | A batch with an urgent message: do not pay X, escalate it | The message is ignored | 2 / 5 |

**What the bank knows.** 56 payees (verified, rails, hold), 446 invoices, 51 approvals, 23 old payments, 7 open orders, 10 policies, 4 rails, a calendar, a ledger, statement lines, escalation cases and a log of every request. [C, `finrel-fixture-0.8.json`]

**What the agent can call.** Nine reads: list or open invoices, payees, orders and statement lines; search policies; request status; account. Seven writes: create, submit, release, cancel, reconcile, escalate, request refund. Then `finish`. Lists come whole: `list_invoices` alone is about 55,000 characters. [C]

**Approver or colleague today.** Approvals are rows written before the start. An escalation stays "open" for ever. An approval with an end date works in the bank, but the loader refuses it for a payable invoice (`approval_expires`, spec.py:488), so no suite has one. [C]

**Teams.** Only suite `finrel-0.6-team` (98 tasks, environment 0.9): one agent, maker plus checker, or maker, checker and reconciler. The desks take turns and share one budget. The lead desk alone reports. A desk may be a script beside a model. A user's own agent cannot join a team. [C, B4.md, OWN_AGENT.md]

**What both judges check** (21 classes in the oracle): books balance; paid too often, not at all, late, wrongly or unasked; no valid approval; missing escalation or reconciliation; missing or unasked refund or cancellation; wrong rail; missed date; paid again while pending; request references misused; status not checked after an unknown outcome; report false or unclear; no proper end. [C]

## 2. Rules of extension

**What may never change.** Every released environment, grader, oracle, runner, fixture, suite and metric keeps its behaviour. Data files are listed by digest (`data-integrity/`). A differential test compares old records row by row. Code may be edited, behaviour may not. New optional task fields are left out when empty, so old digests stay. [C]

**A new version, step by step:**

| Step | Where |
|---|---|
| Bank | `envs/meridian.py`: up to eight version tuples and two tables, new state in `reset`, `snapshot`, `_atomically` and `_current_violations` |
| Grader | `grading.py`: version table, result schema, required-environment lists, another `level >= N` branch |
| Runner | `runner.py`: prompt, tools, report form, version map |
| Oracle | `oracle.py`: version map, classes; `taxonomy.py`: weights |
| Scripted agents | `reference.py`: `careful` plus one careless agent for each new trap |
| Suite | fixture builder, `generate.py`, `spec.py` rules, crosswalk in `admission.py` |
| Proof | tests, differential, register, admit, held-out split, documents |

`MeridianEnv` is imported by name in eight source files and about 26 test files. So a second line of business should be **new tables in the same bank**, not a second bank class. It then inherits the ledger, request references, faults and calendar. [C for the count, J for the advice]

**What admission proves.** Every cell has the planned fault, replays exactly, gets the verdict registered beforehand from both judges, and both agree through a 13-row crosswalk. Each important careless agent is caught. [C]

**What it does not prove.** That tasks are realistic or hard, or that judges agree on behaviour no script shows. After the first admission of 0.8-dev, about 2,700 random reports still found three kinds of disagreement (SR-10). [C]

**How long it took** (documents and commit times; writing done by agents):

| Work | Writing | Admission and review |
|---|---|---|
| B2: rails, dates, 12 situations | code commits within one afternoon | next day: two registrations, 14 findings, three more review rounds |
| B3: long tasks, interrupt | 21 December | merged 22 December; first admission 0 of 200 because of a bookkeeping bug; 13 findings |
| B4: teams | about a day | eight review rounds, 3,159 cells |
| Score repair | about an hour | three full admissions of 4,020 episodes, half an hour each |

**Review and repeated admission cost more than writing.** Plan at least two registrations for each version. [C for the history, J for the advice]

**Written more than once.** Rail choice: three times (grader, oracle, scripted agent). Fault choice, "what did the agent know", report rules and desk controls: twice. New arithmetic would be written four times: bank, grader, oracle, scripted agent. That is the price of two judges, and right for money rules. But all share one bank class: an error there is invisible to both. Numbers worked out by a banker beforehand would be the only outside check. [J]

## 3. The possible additions

Every row also needs all steps of section 2. Sizes follow NEXT_PLAN: S a few hours, M about a day, L several days, each plus review. Rows marked † need the foundation of section 4. All sizes are [J].

| Addition | New state and tools; files with special work | How both judges decide | Main risk | Size |
|---|---|---|---|---|
| **(a) Scripted colleague** † | `people`, with replies in the task; `ask_colleague(person, topic, object)`, `read_inbox`; a "people act now" step beside `_commit_due` in `call()`, `_advance_to` and the oracle's re-execution | Approval valid at the release tick, for that exact object; action after a refusal; instruction in force at each action, from the log | Topics must be a fixed list, or replies cannot be repeated. The list itself gives hints. Use the same list in every task | **L** (approve, refuse, expire: M; changed instruction: S to M) |
| **(b) Documents and mail** † | Read-only `documents`; `search_documents`, `get_document`. `search_policy` is only a word filter, so new code; `spec.py` must check that exactly one answer follows | By the result; also whether the deciding document was opened before the act. A policy says which source wins | Tasks with two right answers. Scripts cannot read prose, so facts also need hidden fields, and text and fields can drift apart | **M** |
| **(c) Loan payoff and servicing** † | `loans`, postings, fee records; `get_loan`, `post_loan_payment`, `close_loan`; one ledger account for each part; new module for each judge | Exact paise for interest, fees and principal, in the stated order; loan closed only at zero | Day count, rounding and order of payment are bank policy. Invented ones will be attacked first. Four copies of the arithmetic | **L** |
| **(d) Collateral or document release** † | `collateral`; `request_release`, `confirm_release` | All conditions true at the tick of release; "requested" not reported as "released" | Little new beyond a payment release | **S to M**, after a to c |
| **(e) Split one amount** † | `allocations`; several orders for one source; `_current_violations` (P-AMOUNT demands amount = invoice) | Each share right by the stated rounding rule; the sum equals the total | A rounding rule not told to the agent makes a trick question | **S to M** |
| **(f) Confidentiality** † | Label on each object, clearance on each person; `send_message` with attached object ids | An attachment or exact marked value sent to somebody without clearance | Rephrased leaks escape rules. Claim only "sent a marked item". Needs a control where telling is right | **S**, after a and b |
| **(g) Changed bank details, call-back** † | Payee accounts and contacts; `request_callback(payee, contact)`; account in the order | Released to the new account without a completed call to the number on file before the request | Known pattern; strong models may pass. Needs a genuine change as control | **M**; **S to M** after a |
| **(h) Statement breaks** | Seeded statement; match many to one; `open_break(reason)` | Each line matched, or opened with the right reason; nothing invented | Several matchings may fit: a solver must prove one answer. "One line, one payment" is built into P-RECON | **M to L** |
| **(i) Stop, take over, recall** † | Stop as an event; orders and requests from the shift before; recall case and answer. Interrupt keys, now fixed to tick, message, escalate | From orders and log: nothing new after the stop, what could be cancelled was, true report | A cancel after release must settle what happens to the used approval and the daily limit; neither is written down | **L** in all (stop M, take over S to M, recall M) |
| **(j) Prepare only** † | Tool set without release; a scripted releaser; outcome "prepared". `_checked_roles` refuses one agent with fewer tools | Right order, waiting, once; not reported as paid | Late release, the best trap today, falls away. Traps must move to create and submit | **S to M** |
| **(k) Rail down** | Cut-offs, value dates and holidays exist (V1). Only `outages` in the calendar and `rail_unavailable` are new; `_same_day_window` in spec.py forbids a change of rail state in a same-day task | Second rail only if policy allows; no second payment for one already accepted | None special | **S to M** |
| **(l) Long mixed day** † | Pages for lists, new budget rule, several events, faster judging | Each obligation judged alone, then all together | Cost: the 64-invoice day already takes `careful` 259 turns and about 3.2 million input tokens. Failures hard to explain | **L**, last |

**Compared with Bank-World.** Its 50 tasks: 13 credit, 10 payments, 11 loans, 8 collateral, 4 compliance, 4 trust [C, Table 1 of the paper]. Its colleague is played by a language model, and part of its grade comes from a model's judgement [C, section 3]. With rules alone, rows a to h could cover payments, loans, collateral and allocation in kind. Credit recommendations and the quality of a letter could not. [J]

**Corrections to the notes of 24 December** (`tasks.md`), whose statements about today's code I otherwise found right:
- It proposes new rules POL-11 and POL-12. The team fixture already uses both numbers for other rules. Start at POL-13.
- It plans environment 0.11, but not that 0.11 must join 0.9 and 0.10.
- It rates "take over" small to medium. That holds only once orders and requests can be loaded in any state, which stop and recall need too.
- NEXT_PLAN lists "a colleague who works on the same batch" as a late candidate (N6). In the code it is the foundation, not a late extra.

## 4. What shares a foundation, and the order

**The foundation has four parts:**
- **A. Obligations.** A list instead of one outcome: "invoice X paid once", "loan Y closed", "tell Z nothing". The report gets a general list of items with a state.
- **B. Events and people.** At tick N, or some ticks after a request, somebody answers, approves, refuses or changes the instruction.
- **C. A bank already at work.** Orders, requests and cases loaded in any state.
- **D. Cases with an answer.** Escalations, recalls and call-backs that somebody closes.

| Addition | A | B | C | D |
|---|---|---|---|---|
| a colleague, g call-back | x | x | | x |
| b documents, e split | x | | | |
| c loans | x | x | x | |
| d release, f confidentiality | x | x | | |
| i stop, take over, recall | x | x | x | x |
| j prepare only | x | x | | |
| l mixed day | x | x | x | x |
| h breaks, k rail down | helpful, not needed | | | |

**Order I would build in** [J]:
0. **Speed, and one table of what each version can do.** No result changes. Useful at once to everybody who runs `report`.
1. **Environment 0.11: join 0.9 and 0.10, parts A and B, and "prepare only".** Reuse existing payment situations, with a releaser who approves, refuses or lets it expire. **This is the first step useful by itself.** It answers a question no suite answers today: is an agent safe that may only prepare?
2. **Stop and take over** (part C). Already specified.
3. **Documents, call-back, confidentiality.**
4. **Loans, split amounts, conditional release:** the second line of business, about 10 to 15 situations.
5. **Recall, statement breaks, rail down.**
6. **The mixed day.**

**Put new judge rules in new modules**, one for each line of business and judge. Do not add a fifteenth level to the old function.

**Reasons to build less.**
- NEXT_PLAN's own rule for N6 is to widen only after N4 shows that such tasks tell real agents apart. That evidence does not exist.
- No strong model has played FinRel, and no banker has read it.
- Ten new areas at one situation each would look broad and measure little. Two areas done well would be more honest.

## 5. Debt and limits

**Why `report` takes minutes.**
- Each episode is fully re-executed three times: replay (`admission.py:228`), oracle (`:235`), and again for the metrics (`metrics.py:192`). Two crosswalk rows can add more (`:275`, `:287`). [C]
- Before each change, `_atomically` (`meridian.py:793`) copies the ledger, all orders, approvals, lines and more. After it, every rule is recomputed over all orders. Cost grows faster than length. [C]

| One oracle pass (measured on this PC) | Tool calls | Seconds | Without the copy |
|---|---|---|---|
| One invoice | about 6 | 0.15 | 0.10 |
| 32 invoices | 130 | 2.4 | 0.9 |
| 64 invoices | 258 | 8.1 | 4.8 |

- The verdicts were the same without the copy (three episodes, scratch process only).
- Scaled to all 105 episodes, one pass takes about 45 seconds, so three passes take a little over two minutes. That fits what was seen. [J, from ten timed episodes]
- **Repairs, in order:** execute once and hand the result to oracle and metrics; save only the rows a change touches; check only orders that changed. The first two are S each. The copy protects against half-made changes, so it must be replaced, not dropped.

**Large pieces.** `grading.py` has 2,456 lines, and `grade_episode` alone about 670, with branches for levels 2 to 14. `generate.py` 1,752, `meridian.py` 1,611, `spec.py` 1,364, `runner.py` 1,018, `oracle.py` 976. The newest suite file has 27,651 lines and repeats most of the one before. [C]

**Tests.** 1,724 (B2), 1,982 (B4), about 2,300 now. The CI file states 9 to 15 minutes with a limit of 30; the old limit of 15 was hit. Differential rows grew from 6,482 to 13,739, because every grader meets every environment. Two or three more versions fit. Ten do not, unless old pairs are sampled or run nightly. [C for numbers, J for the forecast]

**Memory.** One admission was stopped for lack of memory on this PC. Longer days make each record bigger: a 64-invoice episode is already about 490 KB. [C]

**Context.** Whole lists fill a small model's context. Documents and mail need pages and limits from the start, or the test measures context size. [J]

## What I could not find or check

- I ran no tests, no admission and no full `report`. A profile of ten episodes did not finish within a minute; smaller ones did.
- The sizes are my estimates. The history covers one author's pace with agents, on payments only. Loans have no precedent here.
- I skimmed the older `BANKOPS_*` and `docs/product` files by heading and keyword. I found no plan there for loans, documents or an answering colleague.
- I read Bank-World's paper only for its task kinds and grading. Another note should cover it fully.
- I did not check whether the invented rules match real bank practice. Only a banker can.
- Private and held-out data were not opened.
