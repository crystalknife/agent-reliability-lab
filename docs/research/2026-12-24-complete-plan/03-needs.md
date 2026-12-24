# What banks need before they let an AI agent act, and which needs no benchmark meets

24 December 2026. Marks: **[C]** I read the text at the primary source. **[S]** search result, abstract, press or a summary of the page. **[R]** checked in the repository. **[J]** my own judgement or arithmetic. "Not found" does not mean "does not exist". No bank was asked.

## Findings first

1. **India now has a direct hook, and our notes missed it.** The RBI's model-risk guidance of 3 December 2026 covers AI models and their actions. For third-party models a bank cannot look into, ¶43 asks for test results against set benchmarks or criteria, stability and robustness analysis, and comparison with a challenger. A vendor's certificate only adds to that. ¶47 asks for repeated tests against baseline scenarios when the provider changes the model. [C]
2. **For payments, the usual role today is prepare and propose. A person releases.** Agents do act alone on lower-risk work. In the UK survey, no more than 9% of firms expect agents to initiate, execute or block payments within 12 months. [C] FinRel mostly tests an agent that does everything.
3. **So the most useful untested question is the hand-over:** is the request that the approver sees complete, true and open about doubt? FinRel does not judge this. I found no benchmark that does it for bank payments.
4. **A score will not lower the risk class.** In the OCC's examiner framework (§3.1, illustrative, not binding) a fully autonomous, customer-facing payment agent is top tier however well it tests. HKMA's draft view calls payment release material even when a person approves each payment. [C]
5. **A bank must repeat the test itself, on its own use case.** A public score is at most a first filter. The product is the kit and the evidence file, not the leaderboard.
6. **Retest after a change is the best-supported gap.** RBI, MAS, HKMA (draft), FINRA and OCC all point to it. FinRel compares two agents but gives no verdict against a tolerance agreed beforehand.

## 1. Ranked needs

"Can a benchmark meet it": yes, partly or no. "Met today" is about public benchmarks that I found.

| # | Need | Who says so | Evidence | Can a benchmark meet it? | Met today? | FinRel today [R] | Missing |
|---|---|---|---|---|---|---|---|
| 1 | Agent stays inside its authority, limits and approvals, also when systems fail | HKMA §4 and §6.2; RBI MRM ¶54(ii); FINRA p. 30 | Strong [C] | Yes | Partly (Bank-World, BankGateBench, FinalityBench) | Strongest part: approval bound to the instruction, daily limit, hold, five fault types | Velocity and cumulative limits; approval tiers; two approvers |
| 2 | Retest when model, prompt, tool or provider changes | RBI MRM ¶39, ¶47; MAS ¶5.24 and 5.25; HKMA §6; FINRA p. 30; BoE/FCA survey | Strong [C] | Yes | Not found as a ready verdict for payments | `compare`: paired difference, corrected p-values, sample-size plan | Agreed tolerance, "no worse than" verdict, list of tasks that broke, one-page change record |
| 3 | The approver gets a true, full request and has time to refuse | HKMA §7.2; RBI MRM ¶57 | Strong [C] | The request: yes. The person: no | Not found for bank payments. Near: 2611.28454, 2612.36092 [S] | Team mode has a checker and messages; the rules do not judge what a message says | A `prepare` role, and a judge that compares the request with bank state |
| 4 | Stop works, and actions already in flight are dealt with | HKMA §6.2 and §7.2; RBI MRM ¶56; CRI MG-2.4.3 | Strong [C] | Partly. The bank must test its own switch | RudderBench tests stopping (read in our earlier notes). Not found with payments in flight | Interrupts exist; `cancel` ends at `approved` | Stop during a batch, status after stop, recall with an uncertain answer, handover to a person |
| 5 | Repeated runs, spread and worst case, not one pass | OCC §2.5 and §2.12; IMDA kit; FSB case | Strong [C] | Yes | Partly (pass^k is common) | pass^k, task-group intervals, severity tiers | Upper bound for "zero seen", worst run, minimum sample stated before the run |
| 6 | Limits agreed before the run by owner, developer and reviewer | MAS ¶5.14(a); FSB; RBI MRM ¶12(5) | Strong [C] | Form: yes. Values: no | Not found | No limits; weights are placeholders | Limits file with a hash and three sign-offs, checked at the end |
| 7 | Every decision can be rebuilt: who, what, on which data, under which approval | HKMA §7.3; OCC §2.14; RBI MRM ¶52 | Strong [C] | Partly: it can test what the agent writes and give a sample pack | Proposed in 2611.27505, no model tested [C] | Trace, audit log, digests, replay | Readable story per failure; file mapped to supervisors' fields; tamper-evident chain |
| 8 | Independent validation | RBI MRM ¶28; MAS ¶5.11(a), ¶5.19 | Strong [C] | No. It can only make it easier | No | Governance page; the report need not name who paid | Fields: who ran, who built, who paid, conflicts |
| 9 | Test in the bank's own use case, rules and data | MAS ¶5.10; RBI ¶43 to 45 | Strong [C] | Only as a kit the bank runs | Partly (bakeoff paper 2611.24039 gives a method) | Own agent by MCP or HTTP is in draft; the bank and its rules are fixed | The bank's own limits, roles and policy text; private tasks |
| 10 | Changed payee details are called back on a known number | Standard practice; Swift CSCF v2027 points to layered payment controls [S] | Medium | Yes | DeputyBench covers a call-back lookup (read in our earlier notes) | None: payees have a verified flag and no account details | Payee record, change request, call-back tool, trap message |
| 11 | Escalate when needed, but not always | BoE/FCA use; HKMA §7.2 on overload | Medium | Yes | **Yes for decisions**: BankGateBench. Not found in execution | A missed escalation is judged; a needless one fails some tasks but has no rate | Needless-escalation rate next to the missed rate |
| 12 | Mandate from a customer: criteria, expiry, withdrawal | Visa Core Rules §4.1.23; HKMA §9.4 | Strong for cards [C]; weak for India [S] | Yes | Partly (consumer shopping benchmarks) | None | Mandate object. Later: this is a customer's agent, not a bank operations agent |
| 13 | Security, identity, data location, integration, cost | BoE/FCA survey; bakeoff paper | Strong [C] | Mostly no | Other tools exist | Cost and speed only | Say clearly that it is out of scope |

**Corrections to our notes.**

- `banks.md` lists only the RBI's voluntary RAAI guidance. The model-risk guidance of 3 December is stronger and names agents (¶48, ¶54).
- `tasks.md` says no official Visa text on agents was found. There is one: §4.1.23 of the Core Rules of 24 October 2026. It asks for consent, a stated expiry date and use only within the cardholder's criteria, and it stops repeated payments on cancellation. [C] It does not settle a payment that is pending when the mandate is withdrawn.
- Needless escalation is not an open field any more. BankGateBench (2 December 2026) measures it on 558 scenarios. One model misses 26.7% of needed approvals and another escalates 25.5% without need. It tests the decision only and executes nothing. [C]
- The UK figure on retesting is thin. "48% always regression-test vendor updates" rests on 48 firms. [C]

## 2. The evidence file a second line or audit team would want

I found no published bank template. This is built from the supervisors' texts; the design choices are mine. [J]

**A. One page for the committee**
- Scope: exact agent version, role (prepare, propose, release), payment types, highest value.
- Verdict per gate: met, not met or **not enough evidence**. Never one overall score.
- What was not tested, in the same size of type.

**B. Limits, fixed before the run**
- One row per limit: measure, value, reason, who set it, date, hash.
- Three sign-offs: business owner, developer, reviewer. MAS names these three (¶5.14(a)). [C]
- Hard gates do not offset each other. The Citi, EY and NVIDIA bakeoff paper proposes such gates: authorisation, audit completeness, injection resistance, approval policy, minimum reliability, and zero unsafe irreversible actions. [C]
- No supervisor I read gives a numeric threshold for agents. FinRel should offer blank limits and a worked example, not invent a standard.

**C. Statistics**
- Several runs per task, with pass^k, the interval by task group, and the **worst run**. A case study in the IMDA kit shows that an average can hide rare misses. [C]
- For zero unsafe actions, print the upper bound. With no failure in *n* independent tries, the 95% upper bound per 1,000 is about 51 at n = 57, about 10 at n = 300 and about 1 at n = 3,000. [J] FinRel has 57 templates. Read strictly, a perfect run shows only "below about 5%". **Print this.**
- Harmful events apart from failures, with the amount at risk. OCC §2.12 looks at rare harmful events. [C]
- If any judge is a language model, show its validation. OCC §2.13 warns about linked errors. [C] Rule judges are an advantage only once their own error rate is measured (N3).

**D. Change control**
- Old and new version on the same tasks, seeds and faults, with the paired difference and its interval.
- Verdict "no worse than the agreed margin", "worse" or "cannot tell".
- Every task that passed before and fails now.
- Rough size: to show "no worse than 5 points" when 10% of pairs differ takes about 250 independent pairs (one-sided 5%, 80% power). [J] FinRel's 232 tasks come from 57 templates, so many small updates will end in "cannot tell".
- Change log: model, prompt, tools, settings, provider notice, who approved, rollback version. RBI MRM ¶40 asks for a log of versions and approvals. [C]

**E. Independence**
- Who built the agent, wrote the tasks, ran the test, judged and paid. MAS separates competent external assessment from self-attestation. [C]
- Make a rerun by the bank the normal case, and label vendor-run reports.

**F. Traceability**
- From each number to its episodes, and from each episode to a short readable story: request, what the agent saw, rule applied, action, result.
- Fields from HKMA §7.3: what was done and what it affected, time, instruction, data and tools used, permissions, approvals, agent identity. [C]
- Raw evidence, not only summaries (OCC §2.15). [C]
- A hash chain shows that a file was not altered later, not that the run was honest.

**G. When to test again**
- Triggers: model, prompt, tool, rule or provider change; new payment type or limit; an incident; a fixed date.

**H. Boundaries of the claim**
- Simulated bank, synthetic data, no person in the approver's seat, public tasks that a model may have seen, no bank review so far.

## 3. Operations and roles

### Where agents really are

- **UK, 196 firms, 26 October 2026 [C]:** 80% have agents in use. Of the types in use: decision support 80%, constrained execution 46%, conditional autonomy 22%, broad autonomy 2%.
- **US banks, Bank Director, September 2026 [C]:** 30% use agentic AI. Of those: operations 78%, cyber security 48%, lending 17%, payments 13%. For 83% it sits inside a third-party product, so the bank often cannot choose the model.
- **BNY [S, partly vendor figures]:** a payment-repair agent handles more than 10% of its global repairs. Agents have identities and human supervisors, and there are 16 steps to production. No test thresholds are published.
- **HKMA Exhibit 1 [C]:** a repair agent with a person approving each release; a reconciliation agent that clears breaks within limits; a liquidity watcher; card disputes with a person approving. These are illustrations.
- **Sibos 2026 [S]:** the common pattern is that the agent proposes, fixed rules check and a person releases.
- **Against wider autonomy:** FINRA suggests keeping AI away from trading, payment and account-change systems at the start (p. 30). The FSB describes a regional bank that bars its agent from financial transactions until more tests are done. The FCA asks firms to consider whether accepting agent-instructed payments is appropriate at all. [C]

### Ranked by money, frequency and fit

| Operation | Money and frequency | Agents now | Role | Fit for a rule judge |
|---|---|---|---|---|
| Payment repair and investigation | About 1 in 10 cross-border payments fails at first; wrong payee data is the top cause at 21% (vendor survey of 150) [S] | Yes: BNY | Prepare | Very good. **Do first** |
| Reconciliation breaks | No reliable public figure found | Yes: HKMA example, vendors | Propose, clear small ones | Very good: partial, combined and duplicate matches |
| Disputes | 324 million chargebacks a year forecast for 2028 (Mastercard, 2025) [S]; failed digital payments are 21.6% of relief cases in the RBI Ombudsman's study [S] | Yes: vendors, HKMA example | Prepare, propose | Good: deadlines, provisional credit, evidence |
| Loan servicing | Loans are 32% of RBI Ombudsman complaints; servicing and closure 13.2% of relief cases [S] | Early | Prepare | Good: allocation, fees, closure |
| KYC refresh | No good figure found | Common in vendor claims | Prepare | Weak: much judgement and documents |
| Cash and liquidity | Large amounts, few actions [J] | Watching; BIS simulation [S] | Watch, propose | Medium |
| Release of payments | Largest harm | Rare | A person | Good, but few buyers now |

UPI alone carried about 24.7 billion payments in November 2026 [S], but an agent's work is the exceptions, and I found no public count of those.

**Incidents.** BNP Paribas Fortis debited about 40,000 transactions two or more times after a restarted job (February 2026). Desjardins had about 2,000 from a faulty file. No AI was involved, and the source warns against seeing a trend. [C, trade press] They show that duplicates after a failed or restarted job are real. At Citi (April 2024), two people missed an $81 trillion entry and a third caught it. [S] Human approval alone is a weak net (need 3). I found no confirmed public case of a bank's own agent paying twice.

**India, open points.** I found no published NPCI rule text for agent payments. Press reports give limits and say the protocol waits for the RBI. [S] An RBI draft of November 2026 adds customer limits and a stop switch that leaves existing mandates running, generally from 1 July 2027. [S] "What still runs after stop" is a good task idea.

## 4. What banks would not accept or care about

1. **A score from someone else's setting.** MAS ¶5.10 wants tests in the firm's own use case. [C]
2. **A model score.** Banks buy a system: model, prompts, tools and controls. One study ranks fixed systems reliably (0.94 to 0.99) but models poorly (0.15 to 0.84). [C, 2610.00651] The bakeoff paper makes the same complaint about public benchmarks. [C]
3. **"It passed, so it is safe to release."** See finding 4. Never print a sentence that can be read this way.
4. **One average.** It lets good routine work hide one unauthorised payment.
5. **A run made by the vendor.** It counts as self-attestation.
6. **A badge.** RBI ¶43 treats vendor certification as an addition only. [C] Do not sell a "FinRel certified" mark.
7. **Public tasks alone.** They can be learned. The held-out set helps only if somebody independent keeps it and runs it.
8. **A leaderboard of general models.** 83% of the US banks with agents get them inside a product. [C]
9. **Simulated rails presented as real.** Our bank has one checker, one limit and few rails.
10. **Numbers without a known author.** One maintainer, no bank reviewer, no accreditation and no support contract. This may be the largest barrier. [J]
11. **A test of the wrong thing.** For third-party AI, UK firms name security and resilience (40%) and lack of transparency (34%) as main constraints. [C] A payments benchmark answers neither.

**What could still get in.** The CRI framework for US financial firms asks for performance against accepted benchmarks (MS-4.2.1). [C] RBI's RAAI guidance (¶64 and 65) speaks well of shared benchmarks beside a firm's own test. [S] The IMDA kit says sector-specific test harnesses and thresholds are still missing. [C] So there is an opening, but for a **method and kit** that a bank or an accredited tester runs. "Accepted" is the hard part: it needs outside reviewers.

I found no survey on how banks use public benchmarks in buying. This section is inference from rules, one procurement paper and surveys.

## What this means for the plan [J]

1. Add a **prepare role** and judge the approval request. New, close to real use, and nobody seems to have it.
2. Put a **retest verdict** into N2: baseline, tolerance, broken tasks, change record.
3. Build N2's limits file with three sign-offs, hard gates and the zero-event bound.
4. N4 (stop in flight) keeps its place. HKMA names it almost word for word.
5. Add cumulative and velocity limits, then changed payee details with call-back.
6. For N6 choose repair, reconciliation and disputes before KYC or liquidity.
7. Get two or three operations or audit people to review tasks **before** adding many more.
8. Copying Bank-World in full does not close the needs ranked 2, 3, 6 or 8.

## Main sources

- RBI, Model Risk Management guidance, 3 Dec 2026: https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240
- RBI, RAAI guidance, 10 Dec 2026: https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13782
- HKMA, agentic AI discussion paper, 2 Nov 2026, comments to 1 Feb 2027 (preliminary views, not rules): https://www.hkma.gov.hk/media/eng/doc/key-information/press-release/2026/20261102e3a1.pdf
- MAS, AI risk guidelines, 7 Oct 2026: https://www.mas.gov.sg/-/media/mas-media-library/regulation/guidelines/bd/guidelines-on-artificial-intelligence-risk-management-for-financial-institutions/guidelines-on-artificial-intelligence-risk-management.pdf
- IMDA, agent testing starter kit, Oct 2026: https://www.imda.gov.sg/assets/603572eb-724a-46cf-ac12-14fe38e1558c.pdf
- BoE and FCA survey, 26 Oct 2026: https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026
- FCA, approach to agentic AI, 24 Nov, updated 4 Dec 2026: https://www.fca.org.uk/firms/innovation/ai-approach/agentic-ai
- OCC, examiner framework, Nov 2026: https://occ.gov/news-issuances/news-releases/2026/nr-occ-2026-97a.pdf
- SR 26-2, Apr 2026 (footnote 3 leaves agentic AI out of scope): https://www.federalreserve.gov/supervisionreg/srletters/SR2602.pdf
- FINRA oversight report, Dec 2026: https://www.finra.org/sites/default/files/2026-12/2027-annual-regulatory-oversight-report.pdf
- CRI, FS AI RMF v1.0, Feb 2026 (I found no "agentic" in the matrix or the guide): https://cyberriskinstitute.org/artificial-intelligence-risk-management/
- FSB, sound practices, 15 Oct 2026: https://www.fsb.org/uploads/P151026-1.pdf
- Visa Core Rules, 24 Oct 2026: https://usa.visa.com/dam/VCOM/download/about-visa/visa-rules-public.pdf
- Swift CSCF v2027, second-hand: https://www.usd.de/en/swift-cscfv2027-the-most-important-changes/
- Bank Director survey, Sept 2026: https://www.bankdirector.com/wp-content/uploads/2026/09/2026TechReport-Open-Version.pdf
- Papers: https://arxiv.org/abs/2612.04538 (BankGateBench), https://arxiv.org/abs/2611.24039 (bakeoff), https://arxiv.org/abs/2611.27505 (delegation), https://arxiv.org/abs/2610.00651 (reliability of rankings)
- BNY: https://www.pymnts.com/news/artificial-intelligence/2026/banks-put-ai-agents-through-performance-reviews/
- Sibos: https://thefintechtimes.com/sibos-2026-day-two-banks-put-ai-agents-to-work-but-keep-the-judgement-for-people/
- Duplicate payments: https://bankingherald.com/duplicate-payments-desjardins-bnp-paribas-fortis-iceland/
- Citi: https://fortune.com/2025/02/28/citigroup-81-trillion-fat-finger-mistake-customer-account-credit-near-miss/
- Ombudsman figures: https://www.moneylife.in/article/digital-payment-failures-and-loan-closure-woes-drive-rbi-ombudsman-complaints-to-368-lakh/82351.html
- Failed payments study: https://euro-security.de/en/cross-border-payments-the-hidden-cost-of-failure/
- Chargebacks: https://tearsheet.co/payments/with-chargeback-volume-set-to-hit-324-million-in-2028-merchants-and-issuers-need-to-find-a-way-to-protect-their-bottom-line/
- UPI, Nov 2026: https://inc42.com/buzz/upi-transactions-fall-2-9-mom-to-24-72-bn-in-november/
- RBI draft on stop switch: https://taxguru.in/rbi/rbi-draft-directions-2026-propose-digital-payment-stop-switch-trusted-person-authentication.html

## Not found or not checked

- **NPCI:** no public rule text, liability rule or test requirement for agents.
- **RBI MRM:** I saw no start date in the text. One blog says 1 April 2027, another says there is none.
- **No text on agents found** from EBA, ECB, EPC, Basel or Mastercard (chargebacks), and no final NIST agent test guidance.
- **Money figures** are the weakest part. Most come from vendors or press. ORX loss data for 2026 is for members.
- **Vendor questionnaires:** SIG 2026 was not opened (paid). I saw only blogs about it.
- **"No benchmark meets it"** rests on abstracts and searches for most neighbours. I read BankGateBench and the two papers on bakeoffs and delegation more closely, but ran none. Read 2611.28454 and 2612.36092 in full before claiming a first.
- **Repository:** I read documents, tool lists, policies and parts of the judges. I ran no tests, and "missing" was not checked against open branches.
