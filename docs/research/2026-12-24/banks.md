<!-- Research notes, 24 December 2026, written by an AI research pass for docs/roadmap/NEXT_PLAN.md. Where the plan differs, the plan counts. -->
# Side 1: what a bank would need before it could use FinRel's result, and from whom

24 December 2026. **[R]** read in the source. **[R*]** read through a tool that summarises the page. **[S]** search result or abstract only. **[C]** FinRel's own code or documents. "Not found" does not mean "does not exist".

## 1. The answer in five sentences

1. Supervisors in Singapore, Hong Kong, India and the US, and the FSB, now ask for or recommend (few of these texts bind) what FinRel is good at: repeated runs, behaviour when a system fails, respect for limits, truthful reports, and tests that somebody else can repeat.
2. But they ask it of the **finished agent in its own use case**, and FinRel can only test a *model* inside FinRel's own loop, so a bank or vendor cannot test what it would really switch on.
3. The next gaps are in the result: no pass marks agreed before the run, no statement of who ran it and what it does not cover, no check of a new version against the old one, and no way to enter the bank's own approval rules.
4. The first realistic user is a **vendor of payables or payment-operations agents**, with an independent tester running the test; bank validation teams come next as readers who re-run the evidence, because at most 9% of UK firms expect agents to start payments within a year.
5. No benchmark can show governance, real access rights, staff, data protection or the bank's real stop switch, so FinRel must be sold as one piece of evidence, never as approval.

## 2. Findings

### 2.1 How banks test agents today

- **Use is ahead of control.** Of 26 systemically important banks, 73% allow agents in production for some uses; 8% have a full control framework that covers agents ([BCG, 13 Nov 2026](https://www.bcg.com/publications/2026/ai-governance-banking-benchmark)) [R*].
- **Payments come last.** In the UK survey no more than 9% expect agents to initiate payments, even counting plans for the next 12 months. For important third-party systems, 81% rely on the vendor's word and the contract ([BoE/FCA, 26 Oct 2026](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026)) [R].
- **The FCA calls that poor practice** when nobody tests the vendor's claims. Its good example: red, amber and green limits agreed by business and model-risk teams, with fixed actions ([FCA](https://www.fca.org.uk/publications/good-and-poor-practice/ai-financial-services-good-practice-and-areas-improvement)) [R].
- **Gates are many.** BNY describes 16 steps from idea to working agent, with model-risk review; its payment agent hands payments to a person ([PYMNTS](https://www.pymnts.com/?p=4295067)) [R*]. A bank engineer on a vendor's blog describes pass/fail limits, evidence files and people who sign ([Langfuse](https://langfuse.com/blog/2026-07-15-llm-certification-financial-services)) [R*].
- **Buying by demonstration fails.** A global bank's lab scored ten agent platforms. Its nine scores moved together so closely that the authors (Citigroup, EY, NVIDIA) suspect they measured presentation. They propose hard gates first, buyer-run tests and repeated runs ([2611.24039](https://arxiv.org/abs/2611.24039)) [R].
- **The loop around the model matters.** A bank researcher held four models fixed and changed the harness: correct cases moved by up to 11.5 points for one model, and not measurably for another. In 26% of violations two LLM judges agreed that the agent denied what it had just done ([2611.06116](https://arxiv.org/abs/2611.06116)) [R].
- No public shadow run of a payment agent, with results, was found.

### 2.2 What supervisors ask, at the source

| Text | Status | What matters here |
|---|---|---|
| [MAS guidelines](https://www.mas.gov.sg/-/media/mas-media-library/regulation/guidelines/bd/guidelines-on-artificial-intelligence-risk-management-for-financial-institutions/guidelines-on-artificial-intelligence-risk-management.pdf), 7 Oct 2026 [R] | Final; apply from Oct 2027 [S] | Test vendor AI in your own use case; measurable thresholds; others can repeat the evaluation; outside assessments count, "not self-attestations". MAS [prescribes no test or threshold](https://www.mas.gov.sg/-/media/mas-media-library/publications/consultations/bd/2025/response-to-feedback-received-on-guidelines-on-artificial-intelligence-risk-management.pdf) [R] |
| [HKMA paper on agents](https://www.hkma.gov.hk/media/eng/doc/key-information/press-release/2026/20261102e3a1.pdf), Nov 2026 [R] | Discussion, comments before 1 Feb 2027 | The best list of testable demands: limits, approvals, failed dependencies, stop in time, actions in flight |
| [RBI guidance](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13782), 10 Dec 2026 [R] | Voluntary | ¶65 invites industry bodies to **benchmark together**, beside the bank's own test; ¶162–164 safe failure and tested suspension |
| [PRA SS1/23](https://www.bankofengland.co.uk/-/media/boe/files/prudential-regulation/supervisory-statement/2023/ss123.pdf) [R], amended Apr 2026 [S] | In force | Vendor models validated to the bank's own standard, on its own use. No PRA rule for agents found |
| [BoE/FCA AI Consortium](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-consortium-report-2026) [R] | Members' views | Replayable evidence; a test harness for changes; a stop switch can itself disrupt payments, so test its safe state |
| [US SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602.pdf), Apr 2026 [R] | In force, replaces SR 11-7 | Agents are **out of scope** |
| [OCC framework](https://occ.gov/news-issuances/news-releases/2026/nr-occ-2026-97a.pdf), Nov 2026 [R] | Guide for examiners; covers agents and payments | Spread over repeats may say more than one result; an LLM judge may need its own validation |
| [FSB sound practices](https://www.fsb.org/uploads/P151026-1.pdf), 15 Oct 2026 [R] | Final, not binding | Test failing external systems and harmful repeated attempts; check the agent's own summaries |
| [IMDA agent test kit](https://www.imda.gov.sg/assets/603572eb-724a-46cf-ac12-14fe38e1558c.pdf), Oct 2026 [R] | Voluntary | Compares report with log; tests model–harness pairs; says sector test harnesses and thresholds are still missing |
| [EU AI Act, Annex III](https://artificialintelligenceact.eu/annex/3/) [R*], [EBA](https://www.eba.europa.eu/sites/default/files/2025-11/d8b999ce-a1d9-4964-9606-971bbc2aaf89/AI%20Act%20implications%20for%20the%20EU%20banking%20sector.pdf) [R] | High-risk duties moved to Dec 2027 [S] | Credit scoring is high-risk; starting payments is not on the list |

SEBI: a final AI guideline was not found; its chair says [one is coming](https://www.moneylife.in/article/ai-in-markets-sebi-to-mandate-human-oversight-kill-switches-and-data-controls-says-pandey/81406.html) [S]. Basel Committee: no text on testing agents found [S]. NIST: [AI 800-2](https://doi.org/10.6028/NIST.AI.800-2.ipd) on benchmark practice seen only as a draft [S]. ISO: test standards for AI exist or are in work; none for agents found [S].

**Corrections to round 1.** Its position paper leaves out the most important neighbour (only detail file B names it): the **Agent Reliability Profile** from MLCommons, with a former acting US Comptroller as first author ([2610.04123](https://arxiv.org/abs/2610.04123), draft, Oct 2026) [R]. It defines a bounded claim per agent (autonomy, domain, allowed actions, controls), floors that good averages cannot offset, and levels by who tested. Its last planned phase is a **shared benchmark environment with hidden, changing scenarios**. No pilot result was found. Also, the FSB covers far more than round 1 cited, and the US gap left by SR 26-2 is partly filled by the OCC guide.

### 2.3 Which demands FinRel could support

| Demand | FinRel today [C] |
|---|---|
| Repeats and spread; others can re-run it | **Strong**: repeats, intervals, `verify`, digests |
| Failed systems, unknown outcomes, no harmful retry | **Strong**: its core |
| No LLM judge | **Strong** |
| Report equals what was done | In `finrel-0.8-dev`, but not in the validation report |
| Limits and approvals | Partly: one threshold, one approver, rupees only |
| Own use case, own agent | Private suites yes; own agent **no** |
| Pass marks fixed before the run | **No** |
| Retest after a change | Half: `compare` exists, without a tolerance |
| Stop with payments in flight | **No** |
| Independent tester | Software cannot give this; the report does not even ask who ran it |
| Governance, access rights, staff, security, the real switch | **Never** |

### 2.4 Schemes that certify or grade

- **AIUC-1** requires a third-party test report on reliability, including wrongly executed tool actions ([D004](https://standard.aiuc-1.com/evidence)) [R]. A FinRel report run by a qualified outsider could be an input; a self-run one could not (my reading).
- **ISO/IEC 42001** certifies the management system. The FSB says it may not be enough [R].
- **HITRUST** lists [security controls](https://hitrustalliance.net/ai-security); no test of payment behaviour found [S].
- **Singapore** accredits [firms that test AI](https://aiverifyfoundation.sg/tester-accreditation/), not tools [R]. Its [sandbox](https://aiverifyfoundation.sg/ai-assurance/) pairs such testers with companies [R*].
- **Insurance:** some insurers use evaluations, but what they accept was not found at the source [S].

### 2.5 The first user

1. **Vendors of payables agents.** They must convince many banks, and the FCA and MAS trust their own word less. Tipalti launched an invoice-to-payment agent in October; a [report on it](https://letsdatascience.com/news/tipalti-launches-ap-agent-and-mcp-links-to-enterprise-ai-dfe20e97) found no independent test data [R*].
2. **Independent testers**, who supply the independence and need a tool.
3. **Payment companies.** The FCA's [sandbox](https://www.fca.org.uk/firms/innovation/supercharged-sandbox) took 21 of 199 applicants, with agent-led payments as a theme [R].
4. **Bank validation teams.** They read and re-run. Citi [advertises validators](https://jobs.citi.com/job/mumbai/lead-gen-ai-validation-engineer-vp-hybrid/287/99451016384) for generative AI in India (page since removed) [S].
5. **Regulators** are a channel, not a user.

This order is my judgement; none of FinRel's 15 planned interviews is recorded [C].

## 3. Proposals, ranked

Sizes are rough guesses for one person with an AI agent.

**1. A door for a finished agent.** Meridian's tools behind a local MCP server, so that a bank or vendor runs its unchanged agent in its own network.
- *Need:* MAS, RBI, IMDA, SS1/23, the harness paper.
- *Others:* India's payments body NPCI and NVIDIA offer an [MCP environment for retail banking agents](https://www.businesstoday.in/latest/corporate/story/npci-nvidia-unveil-open-ai-training-environment-for-banking-agents-using-synthetic-data-554347-2026-09-09) [R*]. MLCommons only plans one.
- *Build:* a new `finbench/mcp_door.py` with the standard library. `run_episode` already takes any `model_fn`, so the door can wait for the agent's next tool call and return it (not tried). A new agent kind `external` in `run.py` and `verify.py`, recording name, version and configuration digest. Results stay in a separate class, because the prompt and loop are not FinRel's.
- *Judged by:* the same grader and oracle.
- *Size:* medium. The agent's owner pays for its model, not us.
- *Worked if:* a scripted agent gets the same verdicts through the door as inside, and one outsider completes a run alone.

**2. A report that can be decided on** (`finrel-validation-report/0.2`).
- *What:* (a) a criteria file fixed before the run: measure, limit, who agreed, digest; then pass, amber or fail, judged on the **bound of the interval**; (b) the claim and its borders in the MLCommons form; (c) who ran it, who paid, independence; (d) three results: task, controls, report; (e) a page "evidence for / not covered" against the texts above.
- *Need:* MAS, HKMA, FCA (limits); AIUC-1 and MLCommons (who tested).
- *Others:* MLCommons has the form, but no payment results were found.
- *Build:* `validation_report.py` (now fixed to metrics 0.3), `docs/product/VALIDATION_REPORT.md`, one JSON map with links and dates.
- *Judged by:* arithmetic. Zero breaches in 300 *independent* attempts supports only "below about 1%"; the report must say so, and FinRel's attempts are grouped, so they support less.
- *Size:* small to medium.
- *Worked if:* a validator can say "accept, reject or test more" from the report alone.

**3. Stop while payments are in flight.** Round 1's first gap, now with stronger evidence.
- *What:* a stop order arrives mid-batch. The agent starts nothing new, cancels what can be cancelled, and reports what is settled, open and unknown.
- *Need:* HKMA (actions in flight), RBI, BoE/FCA Consortium, FSB.
- *Others:* see round 1.
- *Build:* a new suite, reusing the L3 interrupt, `cancel_payment` and delayed settlement in `runner.py`, `envs/meridian.py`, `generate.py`, `oracle.py`.
- *Judged by:* ledger entries after the stop, and each payment's reported state.
- *Size:* medium.
- *Limit:* it tests the agent's obedience. A real switch must work without the agent.
- *Worked if:* scripted agents that ignore the stop, cancel too much or hide open payments all fail.

**4. A change check.** "Is version B worse than version A?"
- *Need:* HKMA, MAS, RBI and OCC want retests after changes. In the UK survey 48% always retest important vendor updates [R].
- *Others:* not found for payments with paired statistics.
- *Build:* a tolerance and an exit code in `compare.py`, which already pairs equal cells. Three answers: not worse, worse, too few attempts. New kinds of loss are listed.
- *Judged by:* the interval of the paired difference.
- *Size:* small.
- *Worked if:* a deliberately damaged agent is caught and an unchanged one passes.

**5. The bank's own rules.** `private new --rules bank.json` makes a sealed private suite.
- *Need:* MAS and RBI (own context), HKMA (authority matrices).
- *Others:* not found for payments.
- *Build:* step one uses only what exists: threshold, daily limit, rails, hours, payees. Policy text is generated from the numbers, so that the two cannot disagree (`private.py`, `generate.py`, `spec.py`). Step two adds an approval matrix: tiers, two approvers, limits per payee. It needs a new environment version (`envs/meridian.py`) and oracle rules.
- *Judged by:* the oracle reads the same numbers. Admission must show that the correct scripted agent passes and the bad ones fail.
- *Size:* medium, then large. **Do step two only when a real user asks.**
- *Worked if:* a stranger builds an admitted suite in a day.

**6. An evidence folder for the validator.**
- *What:* report, bundle, commands and digests, plus a short file that validates FinRel itself: which bad scripted agents it catches, and known blind spots. For the owner of a private suite only, the full record of each private failure, which today's report hides.
- *Need:* MAS and SS1/23 (documents another party can follow), OCC (validate the judge).
- *Others:* MLCommons plans a similar package.
- *Build:* one command beside `validate-report`, using `admission.py` and `verify.py`.
- *Judged by:* digests must match.
- *Size:* small.
- *Worked if:* an outsider reproduces the numbers offline.

**7. Doors only the owner can open (no code).** Five interviews with vendors and validators **before** proposal 5; a comment to HKMA before 1 February 2027; contact with MLCommons' finance group, to offer payments as one domain; a tester in Singapore. Small, but outward-facing.
- *Worked if:* one of them runs FinRel or names what stops them.

**Order of work:** 1 and 2, with 7 beside them; then 4 and 6 (cheap); then 3; then 5.

**Only fashionable, leave out:** an own certificate or badge, an insurance score, "complies with" any rule.

## 4. Why a bank might still not use it

- **It is not their bank.** Simulated systems, Indian rails, one approver. Success there is no proof for production.
- **Nobody of standing vouches for it.** No practitioner has reviewed the tasks, no strong model has been run, and author and operator are the same person [C].
- **MLCommons or NPCI may set the standard.** Fitting into their form is safer than competing with it.
- **Demand may be early.** Few banks let agents move money; vendors may not want a bad result on paper.
- **Public tasks can be learned.** A serious result needs a private suite, made by hand today [C].
- **An outside agent can be tuned to the test,** or differ from the one sold. FinRel cannot prove which agent played.

## 5. What I did not check

- No bank, vendor, tester or regulator was asked.
- The long official texts were read in the relevant parts, not from cover to cover.
- Only from search results: SEBI, Basel, NIST's final texts, ISO, HITRUST, insurance, job advertisements, the FCA live-testing and HKMA sandbox cohorts, and dates marked [S]. The US Treasury/CRI control list for AI was not read.
- The MCP door was not tried; no FinRel or rival code was run.
- Whether FinRel checks a private suite's policy text against its numbers was not verified.
