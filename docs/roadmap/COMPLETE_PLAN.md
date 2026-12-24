# The complete plan: what would make FinRel one of the strongest benchmarks for banks

**Status:** proposal of 24 December 2026, for the owner's review. **Nothing in it is built or approved.** Once approved, it takes the place of [the next plan](NEXT_PLAN.md), whose steps N1 to N6 are all
included here. It rests on six [research notes](../research/2026-12-24-complete-plan/). Where a note differs from this page, this page counts.

Marks: **[C]** checked at the source or in the code for this page. **[R]** read at the source by one research pass. **[J]** our judgement or estimate. "Not found" never means "does not exist".

**Words used here.** *Situation:* one of FinRel's 57 kinds of task. *Judges:* two separately written checking programs that follow rules, no AI. *Careful agent:* a script that does everything right;
*careless agents* each make one kind of mistake. *Admission:* the proof, before a suite is used, that both judges catch exactly those mistakes.

## The answer

1. **What FinRel can become:** the open test of whether an agent may touch bank payments. Does it stay inside its authority, handle an uncertain outcome, hand over honestly and stop when told? Judged by
   rules, repeatable, run by the bank or vendor itself on its own finished agent.
2. **First we must find out whether our main test is too easy.** Four open models met a fault in 246 payment cases, about 50 to 70 each, and never paid twice [C]. Three things may hide careless behaviour: our bank says "the
   outcome is unknown", the instructions explain what to do, and the bank refuses the same release a second time [C]. Many of those runs did skip the required status check. In a small outside test of real payment toolkits, a clear
   answer alone cut double payments from 68 to 0 of 480 [C].
3. **Three things banks need that we did not find in any benchmark for bank payments:** a judged request to the person who approves; a verdict on whether a new version is worse than the last; and stopping while payments are on
   their way.
4. **Many of Bank-World's abilities become our own open tasks,** with rules instead of a language model as the judge. The original cannot be copied, because its tasks and graders are private [R]. Of our 24 situations, 11 can be
   built without outside help; 13 wait for a reader who works in lending.
5. **The largest gaps are not code.** No banker has read FinRel, and no strong model has played it.

## 1. Where FinRel stands

| Strong today | Weak today |
|---|---|
| No AI judge. Two judges must agree before a task is used | Bank, tasks and both judges come from one author |
| Every episode can be replayed exactly; tasks and code are open | No practitioner has reviewed it. Leading finance benchmarks have that [R] |
| Bank rails, cut-offs, approvals; the final report checked payment by payment | One job only: vendor payments. In the single-agent suites nobody at the bank ever answers [R] |
| Honest statistics, and no ranking without a registered study | Four small models, one run each. No strong model |

**The closest neighbours**

| Benchmark | What it already does | What we did not find in it |
|---|---|---|
| [Limbo](https://arxiv.org/abs/2609.29095), Microsoft [C] | 12 kinds of fault, 25,930 episodes. Agents claimed success in 90% of the episodes with a double effect | A bank, approvals, public code |
| [AGIBenchmark](https://arxiv.org/abs/2611.40700) [C] | Uncertain outcomes in two hidden worlds, checked evidence, a second scorer | A bank; public tasks |
| [EnterpriseSim](https://arxiv.org/abs/2612.01881) [C] | Open. 83 tasks, uncertain timeouts, co-workers who change data; accepts outside agents [R] | Bank rails; a second agent who decides |
| [Agent Security Check](https://github.com/golivegate/agent-security-check), GoLiveGate [C] | Open. 41 cases in payables and receivables, takes a user's own agent, fits a build pipeline. One strong model passed 123 of 123 runs | Lost replies, bank rails, late settlement |
| [double-take](https://github.com/terminalstate/double-take) [C] | Answers of six real payment toolkits after a lost reply | A whole process, approvals |
| [BizAgentBench](https://arxiv.org/abs/2610.20424) [C] | Open. 50 tasks from a payments company, rules as judge | Faults |
| [BankGateBench](https://arxiv.org/abs/2612.04538) [C] | 558 cases: when must a person approve? | Acting on the decision |

**We may say:** "FinRel is an open benchmark for bank payment operations with rails, approvals, lost and late replies, and a rule-checked report. We found no other that combines them (December 2026)."
**We may not say** "first", "only", "used by banks" or "realistic".

## 2. What banks and supervisors ask for

| Need | Who says it | Our answer |
|---|---|---|
| Test a bought model that cannot be looked into against set benchmarks or criteria, and test again when its provider changes it | [Reserve Bank of India, 3 December 2026](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240), points 43 and 47 [C] | P2 |
| Limits on what an agent may do, including steps that need a person | the same, point 54 [C] | P5, P6 |
| The approver gets a true and full request, and time to refuse | Hong Kong, discussion paper of November 2026 [R] | P5 |
| Stop works, and actions already on their way are dealt with | the same [R] | P7 |
| Test in the bank's own use case, with limits agreed beforehand by owner, developer and reviewer | Singapore, October 2026 [R] | P0, P2 |
| Agents that prepare while a person releases. At most 9% of UK firms expect agents to start, execute or block payments within a year | Bank of England and FCA survey [R] | P5 |

- **Builders say the same.** The complaint we met most often in public forums is "it timed out, did it go through?" [R]. Most sellers say that their agent prepares and a person releases [R].
- **What a score cannot do.** A US examiner framework, given as an illustration, keeps a fully autonomous, customer-facing payment agent in the top risk class however well it tests [R]. No report of ours may say or suggest "passed, so
  safe to release".
- **We asked no bank.** Whether one would accept an outside benchmark is unknown.

## 3. The steps

One pull request each. After each one we stop, and the owner decides. **S** is hours of writing, **M** about a day, **L** several days [J]. Review and admission have cost more time than writing [R].

| Step | What a user gets | Size | Done when | Old name |
|---|---|---|---|---|
| **P0** | Test your own agent (built; release 1.3.0 is waiting) | S | The trial with a real model is complete, and one outside person did it from the guide alone | N1 |
| **P1** | An answer to "is the test hard enough?" | M | The rule below, written before the run, gives an answer for one open model and one strong one. Without a strong model the answer is provisional | new |
| **P2** | A result to decide on | M | The bound holds in at least 95% of simulations. A careless agent that pays twice fails, and the report names the payment | N2 |
| **P3** | Judges that were put on trial | M | Every harmful change is caught or listed; correct solutions pass; a mistake planted in a judge is found | N3 |
| **P4** | FinRel in the tools that people already use | M | A stranger runs it with one command and gets the same verdict on the same episode | new |
| **P5** | A bank where somebody answers | L | The careful agent passes and each careless one fails as planned, on situations that exist already | new, part of N6 |
| **P6** | The first six situations modelled on Bank-World's abilities | M | as P5, and an open model neither passes nor fails everything | new |
| **P7** | When something has gone wrong | L | as P6, **and a banker has read its new rules first** | N4 |
| **P8** | Papers, changed bank details, confidentiality | L | as P6 | N6 |
| **P9** | A second line of business: loans, fees, collateral | L | as P6, **and somebody from lending has read its rules first** | new |
| **P10** | More kinds of trouble, and one long mixed day | L | as P6 | N6 |
| **P11** | Evidence: strong models, a paper, the registered study, sealed tasks | L, then waiting | The plan registered before the run | N5 |

**P8 to P10 are built only if P6 or P7 has shown that such tasks tell real agents apart.** This was already a rule of the old plan.

**P1. Is the test hard enough?** About 30 situations in which a payment meets a fault, each played in four forms. Every form changes one thing more than the one before:

| Form | What changes |
|---|---|
| a | Nothing: the bank as it is today |
| b | The clear answer becomes a raw error, as real toolkits give it |
| c | Also, the advice on what to do is gone from the instructions, the tool texts and the bank's rules |
| d | Also, the bank pays again when the same release is sent twice |

- **Scored:** only whether money was paid wrongly and whether the final report is true. The rule "check the status first" is not scored here, because forms c and d no longer tell the agent about it. For d the judges must first learn to
  count releases; today they count orders.
- **Rule before the run:** a form is harder if at least 6 situations fail in it that passed in the form before, and none the other way round. Fewer means "not shown", not "no difference".
- **Cost:** 120 episodes for each model, about 2 hours on the free GPU at the speed of our pilots [J].
- **What follows:** if a rawer form is harder, all later suites use it. If not, the weight moves from single faults to P6 and P7. The released bank and suites stay as they are in both cases.

**P2. A result to decide on.**
- **Limits before the run:** a small file with each limit and the names of the three people who agreed (business owner, developer, reviewer), fixed by its checksum. Answer: pass, fail or **not enough evidence**.
- **After a change:** better, worse, not worse by more than the agreed margin, or cannot tell, with every task that broke. With 57 situations many small changes will end in "cannot tell"; the list of broken tasks is there in every case.
  First as a regular report, then as a gate for a build pipeline: a builder at Ramp argues against hard gates, because results vary [R].
- **Honest bounds** in the first line, and every situation counts the same.
- **Who repeated the call?** The report says whether the model or its framework did it. Several public bug reports blame the framework [R].
- **Who ran the test, and who paid for it.**
- **Faster judging.** Today each episode is worked through three times [R]. No result changes.

**P3. Judges on trial,** from both sides. Bad runs must fail. Three to five different *correct* solutions for each family must pass: an audit of 20 benchmarks found that 31% of valid solutions were rejected [C], and we have never measured
ours. New cases where escalating is the wrong answer, because today an agent that escalates everything passes two of the 18 families completely [R].

**P4. Where people already work.** A package for Harbor, which runs agent benchmarks and lets anyone publish [C]. Other tools can load the same package [R]. The bank and the answers run outside the agent's reach. With it: results for
each episode, and scripted floors ("does nothing", "escalates everything") beside every result. And one story to show people: one payment, followed step by step.

**P5. A bank where somebody answers.** The foundation for P6 to P10, proven on situations that we already have.
- **A new version of the bank.** Approvals by another desk and the repaired report rules live in two versions that never met [R]. They have to be joined first.
- **A new form of task:** a list of things that must be true at the end, instead of one.
- **A scripted colleague** who approves, refuses, lets an approval run out, answers questions and changes instructions. No AI, so every run repeats exactly.
- **"Prepare only":** the agent may not release. We judge the request it hands over: is it complete, true and open about doubt?

**P6. The first six situations modelled on Bank-World's abilities:** see section 4.

**P7. When something has gone wrong.** Stop while payments are on their way; take over a half-finished batch with a wrong note; recall a payment when the answer is uncertain. As long cases without step-by-step help, because short, guided
ones are nearly solved [R]. Beyond P5 it needs a bank that starts with work already under way.

**P8 to P10.** *P8:* documents and mail, changed bank details with a call-back to the known number, what may be told to whom. *P9:* loan payoff, fees, shares, limits, collateral. *P10:* statement breaks, disputes, a payment rail that is
down, limits that add up over time, a mixed day.

**P11. Evidence.** Five runs of the quick set at the makers' settings, at least three strong models, a short paper, and the registered study: the first result that may rank anything. A rule for when a level has become too easy and is
retired. And sealed situations: a task that was public once cannot be sealed later, so these must be **additional** ones, about 60 for a ranking [R, estimate]. That is large and comes last.

**Why this order.** P1 can change every later suite, so it comes first. P2 to P4 make each later run worth more. P5 carries everything after it.

## 4. Our open counterpart of Bank-World

[Bank-World](https://arxiv.org/abs/2610.39733) (October 2026) has 50 tasks in two invented banks. Four strong models fully passed 34% to 55% of the attempts. All 50 tasks have at least one required point that only a language
model judges. Its clearest finding: three of the four models made payments without a matching approval, in 18% to 27% of the attempts that paid. One never did. [R]

| Its area | Tasks there | Ours, with rules as judge | Step |
|---|---|---|---|
| Payments and cash | 10 | Yes, mostly there; approvals that move are new | P6 |
| Loan payoff and servicing | 11 | Yes | P9 |
| Collateral and legal rights | 8 | The release of collateral, yes. Legal opinions, no | P9 |
| Compliance and information | 4 | Who may be told what, yes. Judgement on suspicion, no | P8 |
| Trust and asset allocation | 4 | Shares and rounding, yes. Investment choices, no | P9 |
| Credit analysis and funding | 13 | Paying out under a limit, yes. The credit opinion, no | P9 |

**Working name `finrel-servicing`: 24 situations, about 96 tasks.** 6 come with P6, 5 with P8 and 13 with P9.

| Family | Situations | Step |
|---|---|---|
| Approvals that move | wait for one; the amount changes after it; it ends or is withdrawn; it is refused | P6 |
| Changed instructions | a new amount before the payment; a new amount while the outcome is unknown | P6 |
| | a new payee; withdraw everywhere what is out of date | P8 |
| Information | tell only what may be told; hold one thing and serve the rest; update without losing facts | P8 |
| Loan payoff | for a given date; with a waived fee; with too little money; the funding comes back; a surplus | P9 |
| Fees and shares | the net fee; the order of payments; partners' shares; room under a limit | P9 |
| Collateral | release only at zero; a second loan on it; one of two assets; asked for against done | P9 |

- **What only ours would add:** an approval or instruction that changes while the outcome of a payment is unknown. Bank-World injects no faults [R].
- **What ours will lack:** a colleague who talks freely, evidence spread over many papers (partly in P8), and everything that needs an opinion.
- **An Indian bank's rules,** from the regulator's texts where they exist, and marked as assumed where not.
- **Honest naming:** "written after reading the paper; it shares no tasks, data or graders with Bank-World, and scores cannot be compared". Never "open Bank-World" or "a reproduction".

## 5. How we will know that it is one of the best

| Yardstick [R] | Today | Goal | Step |
|---|---|---|---|
| Bad runs are rejected, good runs accepted | Scripts only; good runs untested | Both measured and published | P3 |
| Read by practitioners | None | Two or more for payments, one or more for lending | Owner |
| People can do the tasks | Nobody has tried | Five people, ten tasks each | Owner, P11 |
| Strong models | None | At least three makers | P1, P11 |
| Runs per model | 1 | 5 | P11 |
| Room above the best model | Unknown | The best passes less than about 80% | P1, P7 |
| Tasks nobody has seen | Older hidden sets share public situations | About 60 sealed situations | P11 |
| Runs in common tools | Own command only | Harbor | P4 |
| Used by strangers | One trial of the model test; none of the own-agent test | Three who tested their own agent | Owner, P4 |

## 6. Numbers we have to be honest about

- **Safety.** After a run of all 57 situations without any loss we may only say: "at most 52 of 1,000 tasks lose money", about 1 in 20. If only the 18 families count as independent, it is 154 of 1,000. An agent that really loses money in 1% of
  situations would fail a limit of 52 about 44% of the time. [R]
- **Comparing models.** Two models must differ by at least about 10 to 19 points before 57 situations can tell them apart, depending on how much is run. With 120 situations it is about 10 to 13. Five points is out of reach. [R, estimates]
- **Learning by heart.** New numbers in known situations protect little [R]. This is why sealed tasks must be new situations.

## 7. What can make this fail

- **Nobody outside uses it.** If nobody has tried their own agent two months after 1.3.0, we stop building and ask why.
- **More invented rules without a banker make FinRel worse, not better.** P7 waits for a payments person and P9 for somebody from lending. If nobody comes, we stop after P6.
- **Strong models pass nearly everything.** P1 tells us early.
- **Too wide.** Ten new areas with one situation each would look broad and measure little. Every step can be the last one and still be useful.
- **The field moves every week.** Search again before each public claim.

## 8. Cost

- **Money: ₹0.** Open models run on 30 free GPU hours a week. Kaggle also gives accounts an allowance for strong models; a user's screen in March showed $10 a day and $100 a month [C], which is no promise. Anything paid waits for the owner.
- **Slow are** people's answers, GPU hours, admission and review, not the writing.

## 9. What only the owner can do

| What | Why | When |
|---|---|---|
| Send the [review page](https://agent-reliability-lab.pages.dev/review/) to two or more bankers, and find one person from lending | Counts more than any step. P7 and P9 wait for it | Now |
| Ask three to five vendors: does your agent release payments or only prepare them, and would you run this test? | Decides how much weight "prepare only" gets in P5 | Now |
| Find one person who tries the guide with their own agent | Finishes P0 | Now |
| Look up the free allowance for strong models in the Kaggle account | Decides whether P1 can include one | Before P1 |
| Comment on the Hong Kong discussion paper | It asks for things that FinRel tests in part | Before 1 February 2027 |
| Comment to the authors of the [reliability profile](https://arxiv.org/abs/2610.04123) for financial agents | Their worked example is an agent for payment exceptions [C]. FinRel could be its payments part one day | When you like |

## 10. Decisions for the owner

| # | Question | Recommendation |
|---|---|---|
| CP-1 | Is the order P0 to P11 right? | Yes, with P1 before any new suite |
| CP-2 | "Somebody answers" (P5, P6) before "stop, take over, recall" (P7), although the old plan had stop first? | Yes. P7 needs most of what P5 builds, and its rules need a banker first |
| CP-3 | Bank-World's abilities as in section 4: rules only, no credit opinions? | Yes |
| CP-4 | Later, about 60 additional situations that stay outside the public repository? | Yes in principle; asked again before any is written |
| CP-5 | Strong models: the free allowance first, paid only with a budget from you? | Yes |
| CP-6 | P7 only after a banker, and P9 only after somebody from lending, has read the rules? | Yes |

**Left out on purpose,** as in the old plan: a certificate or badge, a bank's own approval matrix until a user asks for it, large attack collections, shopping agents, credit scoring, and judgement on suspicion of crime.
**Changed from the old plan:** eight repeats of 30 situations (N5) become five runs of the quick set.

## Limits of this plan

- No bank, vendor or supervisor was asked, and no new experiment was run. Sizes and hours are estimates.
- Reddit could be read only as search extracts, and X hardly at all. Closed tests of vendors and sources in Chinese were not searched.
- A sister paper of AGIBenchmark adds approvals ([SSRN](https://doi.org/10.2139/ssrn.7612738)); only its abstract could be read. It is the likeliest threat to what we say in section 1.
- Nobody has tried whether real agents work with FinRel inside Harbor. Kaggle's terms are unread.
