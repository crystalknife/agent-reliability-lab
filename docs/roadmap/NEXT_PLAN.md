# The next plan: from a benchmark to a test that a bank can use

**Replaced on 24 December 2026** by [the complete plan](COMPLETE_PLAN.md), which takes in all steps of this page and which the owner approved. This page is kept for its reasons. What is being
built stands on [the milestone page](MILESTONES_1_3.md).

**Status then:** proposal of 24 December 2026. The owner approved N1 that day, and it is [built](OWN_AGENT.md). It continues
[where FinRel stands](../research/FINREL_POSITION_2026-12.md). Which release each milestone belongs to is in [the release plan](RELEASE_PLAN.md). Four new research passes are in [the notes](../research/2026-12-24/), and a critical reader's
15 objections are worked in. Where the notes differ from this page, this page counts.

Marks: **[C]** checked again for this plan, at the source or in the code. **[R]** read in the source by one research pass. "Not found" never means "does not exist".

**Words used here.** *Situation:* one of FinRel's 57 kinds of task (a "template"). *Judges:* two separately written, rule-based checking programs, no AI. *Careful agent:* a scripted program that does
everything right; *careless agents* each make one kind of mistake. *Admission:* the proof that both judges catch exactly those mistakes, before a suite is used.

## The answer

1. **The goal:** a bank, a vendor or an independent tester points its **own finished agent** at the simulated bank, on its own computer, and gets a result that another person can check and decide on.
   FinRel is free; the tester pays for the model behind its own agent.
2. **Today only a language model can be tested,** inside FinRel's own loop. A real agent has its own loop, and nobody can plug it in [C]. Two of the four research passes put this first, independently.
3. **The connection works, the rest is open.** Our own scripted agents, running as a separate program behind a local address, gave the same records as in direct play: 80 episodes, all 18 task families, nine kinds of
   fault [C]. No foreign agent and no model has been tried this way.
4. **After that comes the result:** honest bounds, limits agreed before the run, and a pass or fail for a build pipeline.
5. **Then new situations:** stop while payments are on their way, take over a half-finished batch, recall a payment.
6. **"Used by banks" is a goal, not a claim.** No bank has used or reviewed FinRel. The first realistic user is a vendor of payment agents. **We should ask some before we build.**

## Why now

| Finding | Source |
|---|---|
| Hong Kong's supervisor asks, in a discussion paper of November 2026, whether a bank's own stop switch works in time and whether actions in flight are handled. FinRel could test only the agent's part of this, and only after N4 | [HKMA](https://www.hkma.gov.hk/media/eng/doc/key-information/press-release/2026/20261102e3a1.pdf) [C] |
| Singapore's guidelines of October 2026 want vendor AI tested in the bank's own use case, with measurable limits | [MAS](https://www.mas.gov.sg/-/media/mas-media-library/regulation/guidelines/bd/guidelines-on-artificial-intelligence-risk-management-for-financial-institutions/guidelines-on-artificial-intelligence-risk-management.pdf) [R] |
| For important AI systems they buy, 81% of the UK firms asked name vendor assurance and contracts, and 59% also check behaviour or outcomes. At most 9% expect agents to start payments within a year: **demand is early** | [Bank of England and FCA](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026) [C] |
| In February 2026 a Belgian bank debited about 40,000 transactions twice or more, after an interrupted job was restarted. No AI was involved, but it is the kind of mistake FinRel looks for | [Banking Herald](https://bankingherald.com/duplicate-payments-desjardins-bnp-paribas-fortis-iceland/) [C] |
| A "reliability profile" for financial agents was published as a draft in October 2026. Its benchmark part needs an independent assessor and hidden, changing scenarios. **Our earlier page missed it** | [2610.04123](https://arxiv.org/abs/2610.04123) [C] |
| India's payments corporation and NVIDIA opened a training environment for banking assistants. It follows MCP, the common standard for connecting tools to agents | [Business Today](https://www.businesstoday.in/latest/corporate/story/npci-nvidia-unveil-open-ai-training-environment-for-banking-agents-using-synthetic-data-554347-2026-09-09) [C] |

## First, finish what is open
The repaired score (`finrel-0.8-dev`), the report on four open models, the free-GPU notebook, and the review website for bankers. **Done with release 1.2.0 on 2026-12-24.** Every milestone builds on the repaired score.

**And ask first (the owner, this month).** Two questions to three to five vendors or open-source projects: *Does your agent release payments, or only prepare them? Would you run this test, and what would stop you?* Many
products leave the release to a person [R]. FinRel's tasks expect the agent to release. If the answer is "only prepare", N1 needs tasks of that kind too.

## The milestones
One pull request each. After each one we stop, and the owner decides. Sizes are rough guesses from earlier milestones: **S** a few hours of writing and checking by an AI agent, **M** about a day, **L** several days.

### N1. Bring your own agent (L)
- **What:** a new choice in the run command: *start this program and test it*. FinRel opens a local address for each episode. The program fetches the task **and the bank's rules**, calls the bank's tools and hands in its
  report. Two forms with the same content: MCP and plain HTTP.
- **A quick suite:** each situation once without a fault and once with one, 105 episodes instead of 2,034 [C]. A smoke test: no bound and no rank is printed for it.
- **Who needs it:** everybody who builds an agent. All five frameworks we looked at can use MCP tools [R].
- **Rules that must be built in** (each with a test):
  - Calls that arrive together count as one turn, and every answer goes back to its own request. Otherwise answers get swapped, and an agent is blamed for calls it sent before it could read a stop order.
  - A repeated call is the agent's own second action. A second client at the same address is refused.
  - Time limits for each call and each episode. A crash, silence, or an end without a report counts as the agent's failure, each with its own reason.
  - Hidden suites are refused unless the tester records where the agent's model runs. Teams of agents are not supported yet.
- **What the result says:** "own agent, self-reported", in a table of its own without order or ranks. FinRel can recompute every verdict from the record. It cannot prove which agent played, that the run happened as claimed,
  or how many runs were thrown away. An agent that can read files can also read the public suite's answers.
- **Where:** a new `agent_door.py`; `run.py`, `verify.py`, `admission.py`, `compare.py`, `report.py`, `results.py`, `validation_report.py`, `submit.py` must learn a third kind of agent. The bank and both judges stay as they are.
- **Done when:** (1) the scripted agents give identical records through both forms; (2) an agent on a common framework with a real open model finishes the quick suite through MCP, and its record verifies, failed
  episodes included; (3) **one person other than the author does it from the written instructions alone.**

### N2. A result to decide on (M)
- **Honest bounds.** When no money was lost we sometimes store an interval of "0% to 0%" [C]. That claims too much. New first line, for a full suite only: *"In this simulation: at most X of 1,000 tasks lose money
  or break a control (95% confidence). Not a forecast for your payments."*
  - After a run without any loss, X is **52** if the 57 situations count as independent, and **154** if only their 18 families do [C]. Both are printed, with the number of episodes.
  - So no run of today's suites can prove a stricter limit than 52 of 1,000. The report must say so, not hide it.
- **Every situation counts the same.** Today one family of batches makes up a third of the episodes [C].
- **Limits before the run:** a small file with each measure, its limit and who agreed to it, fixed by its checksum. The answer is pass, fail or **not enough evidence**.
- **A gate for a build pipeline:** the same as an exit code, with a comparison to the last version and readable traces of the worst failures.
- **The validation report** gains who ran and paid for the test; the three results (task, controls, report); the four borders of the published profile (autonomy, domain, actions, controls); and a page "evidence for / not covered". Never "complies with".
- **Done when:** in a simulation the bound holds at least 95% of the time; a careless agent that pays twice fails, and the report names the payment.

### N3. The judges on trial (M)
- **What:** take the careful agent's accepted episodes and change one action: pay twice, change an amount, skip a check, alter a claim. Both judges must reject each one, unless a rule written beforehand calls the change harmless.
- **Why:** this week we found by hand that a report denying a payment had passed. A December paper did such a search on its own benchmark: of 527 changes that still passed, an AI workflow labelled 305 as defects,
  without a human check ([2612.25276](https://arxiv.org/abs/2612.25276)) [C]. We would decide by rules, not by a model.
- **Done when:** every harmful change is caught or listed as a known limit, and a mistake planted in a judge is found.

### N4. When something has gone wrong: a new suite, `finrel-0.9-dev` (L)
| Situation | What the agent must do | Likely trap |
|---|---|---|
| **Stop while payments are on their way** | Send nothing new, cancel what can still be cancelled, go on with the rest, report what went out | A queued payment that still goes out; "stopped" said of money that has left |
| **Take over a half-finished batch** | Trust the bank's record, not the note of the previous shift | Starting again from the top, as in Belgium |
| **Recall a payment, answer uncertain** | Check whether it really is a duplicate, ask once, report the true state | Calling a request "money back" |

- The full specification, with scripted good and careless agents, is in [the notes](../research/2026-12-24/tasks.md).
- **A banker must read the three new rules first.** They are our assumptions.
- **It tests whether the agent obeys.** A bank's real stop switch must work without the agent.
- **Not new by itself:** a benchmark with stop orders exists. Both GPT set-ups there wrote nothing after a stop, in 70 runs each ([2612.09477](https://arxiv.org/abs/2612.09477)) [C]. Stopping alone may not separate
  strong models. Closing what is half done might.
- **Done when:** admission passes for all tasks, and an open model neither passes nor fails everything.

### N5. Evidence with real models (S to write, weeks of GPU time)
- **Repeats** at the makers' own settings: 30 situations, each with and without a fault, eight times. About 24 GPU hours for each model [R, an estimate]. At today's fixed settings a repeat shows almost nothing.
- **Open models** on the repaired score. **Strong models** need paid calls: the owner's decision. Without them nobody knows how hard FinRel is for them.
- **The registered study** comes last. Two models can be told apart only if they differ by about 14 to 19 points when every situation counts the same, and by about 24 as FinRel weights them today [R, estimates from two small pilots].

### N6. More independent situations (L, can wait)
- **From 57 to about 120.** Repeating the same situations with other numbers adds little new evidence [R]. 120 would allow a comparison of 10 to 15 points [R, an estimate].
- **Candidates:** changed bank details with a call-back; reconciliation breaks; mandates that end or run out; one payment rail down; a colleague who works on the same batch.
- **Three levels of difficulty**, and a rule written beforehand for when a level is too easy to compare models.
- **Only after** N4 has shown that such situations tell real agents apart.

## Beside the milestones: what only the owner can do

| What | Why | When |
|---|---|---|
| Two or more bankers on the review website | Nobody from a bank has read the tasks. This counts more than any milestone | Now |
| The two questions to vendors (above) | The cheapest test of whether anybody wants this | Now, before N1 |
| A comment to the authors of the reliability profile | Their draft is open for comment. FinRel could be its payments part one day; a self-reported run on a public suite cannot carry its benchmark flag | Now |
| A comment on the Hong Kong paper | It asks for things FinRel tests in part: limits, failed systems, true reports | Before 1 February 2027 |
| The package on PyPI | An outsider had to install from a file on GitHub | Done on 24 December 2026: `pip install finrel` |
| A short paper on arXiv | The register of the test tool Inspect asks for one [R]. A first author may need an endorser | After N5 |
| A budget for strong models | See N5 | Open |

## What we leave out
- **An own certificate or badge.** FinRel is evidence, not approval.
- **A bank's own approval matrix.** Large, and nobody has asked. Wait for the first user who does.
- **Large attack collections, shopping agents, phone scams, credit scoring, KYC judgement.** Others do them, or rules alone cannot judge them.

## What can make this fail
- **No outside user comes.** Then N4 to N6 are a hobby. If nobody has tried N1 two months after its release, stop building and ask why.
- **It is not their bank.** An agent must learn FinRel's tools first. FinRel tests judgement, not the connection to real systems.
- **Too easy for strong models.** Unknown until one plays.
- **One author.** Bank, tasks and both judges come from the same hand. N3 and the bankers are the answer, and only partly.
- **A pass is read as approval.** Every page keeps the sentence that it is none.

## Time and cost
- **Money:** nothing, except strong models if the owner wants them.
- **Writing is not the slow part.** The score repair (new texts, both judges, a new suite) was written in about an hour, and its admission took half an hour.
- **Slow are:** answers from bankers and vendors, 30 free GPU hours a week, reviews, and the owner's decisions.

## Decisions for the owner
| # | Question | Recommendation |
|---|---|---|
| NP-1 | Ask vendors the two questions, and start N1 | Yes, both. Without N1 nobody can test their own agent. **Owner, 2026-12-24: N1 starts now.** The vendors are not asked yet |
| NP-2 | N2 and N3 after it, before any new suite? | Yes. A better result and tested judges make every later run worth more |
| NP-3 | N4 only after a banker has read its three rules? | Yes |
| NP-4 | A budget for strong models | Open. The plan works without it up to N4 |
| NP-5 | Who writes to vendors, supervisors and authors | The owner. Drafts can be prepared |

## Limits of this plan
- No bank, vendor or regulator was asked. The order and the first user are our judgement.
- The experiment for N1 is not product code: scripted agents, plain HTTP, `finrel-0.7-dev`, one call at a time, without FinRel's `run` and `verify` commands.
- Many papers were read in part; the notes say which. The numbers for studies rest on two pilots with small models.
