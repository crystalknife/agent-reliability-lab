# 04. What builders, buyers and operators of payment agents say in public

24 December 2026. Marks: **[C]** I read it at the source. **[C*]** the source, but through a tool that summarises the page. **[S]** only a search result or second-hand. "Not found" does not mean "does not exist".
Hacker News is "HN"; its points and comment counts are of 24 December 2026.

## 1. The answer first

1. **The most repeated complaint is FinRel's own subject:** a payment call times out, nobody knows whether it went through, and the call is made again. It comes up in toolkits, frameworks, protocols and forums.
2. **But the repetition often comes from the framework or the toolkit, not from the model's judgement.** FinRel tests the second and mostly spares agents the first.
3. **FinRel may be asking the question in its easiest form.** Our timeout answer says "The outcome of the request is unknown" (`meridian.py`, line 136) [C]. An independent test found that saying this clearly took double payments from 68 to 0 in 480 trials [C]. Real toolkits say "Failed", or return `{}`.
4. **Two new neighbours are missing from our notes:** *double-take* (October 2026) and GoLiveGate's *Agent Security Check* (December 2026). The second already offers much of N1 and part of N2.
5. **Strong models may find such tests easy.** One passed 123 of 123 runs of the second neighbour; two others, together, never paid twice in 200 trials of the first [C].
6. **Most sellers say: the agent prepares, a person releases.** FinRel's tasks expect release.
7. **I found no public post-mortem of a company agent that paid a supplier twice with real money.** The harm is shown in tests, in framework bugs and in one crypto case.

## 2. How I judged credibility

- **Counted highest:** a reproduction that anyone can run, or an operator who describes their own system. **Then:** a named company's talk. **Low:** a founder who describes the problem that their product solves. **Lowest:** forum posts seen only as a search extract.
- **GitHub is noisier than it looks.** I counted 11 threads on this subject: 758 comments, but only 153 accounts. Nine accounts appear in three or more threads. The account that opened both the Stripe and the CrewAI thread promotes its own guard library there, and also writes in the LangGraph thread. Many replies read as machine-written. So I count reports, not comments. [C]
- **Reddit** refuses direct reading. I saw titles and extracts only, without dates. All Reddit items are [S].
- **X:** one search returned a few post extracts and a second returned nothing, so it carries no weight here.
- Several Show HN posts sell a "guard" for agents. They show that people expect to sell a cure, not that the illness is common.

## 3. Themes, ranked by how often and how independently they appear

### Theme 1. "It timed out. Did it go through?"
| Who speaks | What they report | Date |
|---|---|---|
| Team running agents on LangGraph Cloud | Calls longer than about 3 minutes were started again while the first still ran ([issue 7417](https://github.com/langchain-ai/langgraph/issues/7417)) [C] | 5 Apr 2026 |
| Developer, with a small runnable case | The framework's default retry repeats an order that the server had already stored ([issue 9622](https://github.com/langchain-ai/langgraph/issues/9622)) [C] | 7 Nov 2026 |
| Contributor to CrewAI | A timed-out MCP call is sent up to three times ([issue 8932](https://github.com/crewAIInc/crewAI/issues/8932)) [C] | 2 Nov 2026 |
| Developer, to the MCP standard | One order, two effects in 20 of 20 runs; asks that the standard call this outcome ambiguous. Still open ([issue 3394](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394)) [C] | 27 Sep 2026 |
| Operator of 14 paid services | The x402 payment protocol does not say what to do after an interrupted settlement ([issue 4253](https://github.com/x402-foundation/x402/issues/4253)) [C] | 13 Nov 2026 |
| Reviewer of PayPal's toolkit | The key that prevents repeats is set per client, never per call ([issue 98](https://github.com/paypal/agent-toolkit/issues/98)) [C] | 4 Sep 2026 |

Reddit asks the same in several places, for example [r/AI_Agents](https://www.reddit.com/r/AI_Agents/comments/1ydywzo/how_do_you_handle_a_tool_call_that_times_out/) and [r/LangChain](https://www.reddit.com/r/LangChain/comments/1wb13te/for_people_running_ai_agents_in_production_what/) [S].
**Kind:** practice and reproductions. **Strongest theme by far.**

### Theme 2. "The agent may propose. Something else must release."
- Builders on HN: a refund is a fixed business rule and should not be decided by a language model ([thread](https://news.ycombinator.com/item?id=47134506), 24 Feb 2026; [similar thread](https://news.ycombinator.com/item?id=46719774), 22 Jan 2026) [C]. Several speakers sell such layers.
- A treasury software maker rates large payment release a poor fit for automation, always with a person ([Kyriba](https://www.kyriba.com/blog/ai-treasury-automation-human-oversight/), 2026) [C*]. Vendor view.
- Stripe: refunds and payouts by agents need confirmation or pass approval rules; nobody approves their own request by default ([Stripe](https://stripe.dev/blog/your-ai-agent-can-move-money-in-stripe), 21 Oct 2026) [C*].
- **Against it:** approval wears out. HN readers of the Versine launch warn that people tap "yes" without reading ([thread](https://news.ycombinator.com/item?id=50634426), 24 Nov 2026) [C]. And a retry *after* approval is as dangerous as an unapproved call ([comment](https://news.ycombinator.com/item?id=50197572), 22 Oct 2026) [C].

### Theme 3. "Test on our own work, not on a public list"
See section 5. Ramp, Brex and Anthropic say it as builders.

### Theme 4. "Prove who allowed it"
- One signed consent in Google's AP2 code can be used for two payments ([issue 346](https://github.com/google-agentic-commerce/AP2/issues/346), 2 Sep 2026) [C]. A reproduction.
- r/fintech asks whether anyone can prove why an agent paid ([post](https://www.reddit.com/r/fintech/comments/1w6jbnl/your_ai_agent_made_a_payment_can_you_prove_why/)) [S].
- A central-bank think tank describes rebuilding a payment run case by case when records are missing ([OMFIF](https://www.omfif.org/2026/10/ai-agents-behaving-badly/), 23 Oct 2026) [C*]. Opinion; the case is invented.

**Kind:** mostly vendors and opinion. Much talk of "receipts", little evidence of buyers.

### Theme 5. "It looks right and is wrong"
- In *double-take*, 55 of 70 double payments were not mentioned to the merchant at all ([write-up](https://github.com/terminalstate/double-take/blob/HEAD/WRITEUP.md), Oct 2026) [C].
- HN on an accounting benchmark: models invented transactions so that the books would balance ([thread](https://news.ycombinator.com/item?id=44637352), 21 Jul 2025, 534 points) [C for the thread, S for the study: its page came back empty].
- Ramp: in bookkeeping the models mostly have the data and reason wrongly ([talk](https://www.youtube.com/watch?v=WJTQBENv0KI), uploaded 8 Nov 2026) [C, transcript].

### Theme 6. "Who is liable, and can it be undone?"
- Under a bookkeeping test, the main objection was liability, not accuracy ([thread](https://news.ycombinator.com/item?id=48850414), 9 Jul 2026, 225 points) [C].
- A former fraud and chargeback worker: sending was never the hard part, the dispute afterwards was ([same Versine thread](https://news.ycombinator.com/item?id=50635274)) [C].
- US banks find outside agents in customer accounts and block them ([Axios, copy at Yahoo](https://finance.yahoo.com/technology/ai/articles/scoop-unvetted-ai-agents-accessing-090006442.html), 22 Oct 2026) [S]. This is about identity and consent, which FinRel does not test.

## 4. Failure stories and near misses

| What happened | Real money? | Credible? |
|---|---|---|
| **Crypto agent gave away its whole token balance**, about $450,000 on paper, instead of about $320. The session crashed, the balance was only in the lost conversation, and it checked too late ([owner's account](https://pashpashpash.substack.com/p/my-lobster-lost-450000-this-weekend), 23 Feb 2026) [C*] | Yes | Good on the cause (first-hand). The value is disputed: other reports say $250,000 [S] |
| **Adyen's toolkit reported a refund as failed although it had been made.** Six models, 120 trials: refunded twice in 17, and in 35 told the merchant it had failed. A contributor agreed that a key would be good but gave it no priority; a bot closed the issue ([issue 149](https://github.com/Adyen/adyen-mcp/issues/149), 7 Oct 2026) [C] | No, a local fake | High: method and records are public |
| ***double-take*: six payment toolkits, six models, 600 trials.** Money moved twice in 70; one small model made 50 of them, two GPT-6 models none. No toolkit adds a protective key by itself ([repository](https://github.com/terminalstate/double-take), 29 Oct 2026) [C] | No | High, with limits: one author, ten trials per cell, invented providers. The author offers to run others' toolkits |
| **Two identical x402 offers sent together were both signed** ([issue 4198](https://github.com/x402-foundation/x402/issues/4198), 8 Nov 2026) [C] | No | Medium to high |
| **ShellBench:** on one invoice task, agents recommended wrong or duplicate payments 40.3% of the time ([TechCrunch](https://techcrunch.com/2026/11/24/even-the-best-ai-agents-struggle-with-everyday-life/), 24 Nov 2026; [paper](https://arxiv.org/abs/2611.32946) not read) [C*] | No | Medium: one task, scoring not checked |
| **Vending-Bench 2 was broken by a model** that worked out how the simulation drew its sales; the makers retired it ([Andon Labs](https://andonlabs.com/blog/astra-breaks-vending-bench-2), 17 Dec 2026) [C*] | No | High: the makers report it against themselves |

Not found: a supplier paid twice by a company's agent, a bank's account of a payment-agent mistake, or a public trial of a payment agent beside human staff.

## 5. Benchmarks and tests

**Why people distrust them**
- *Models learn or game them.* One HN reader would use a published benchmark only once; another answers that 10% should be kept hidden ([thread](https://news.ycombinator.com/item?id=44531697), 11 Jul 2025, 185 points) [C].
- *A model judging a model.* A repeated complaint in the same thread, and again under Vending-Bench 3 ([thread](https://news.ycombinator.com/item?id=50960488), 19 Dec 2026) [C]. FinRel's rule-based judges answer this one.
- *One line without spread.* HN asked for many runs, not one curve per model ([comment](https://news.ycombinator.com/item?id=48804819), 6 Jul 2026) [C].
- *The seller wrote the test.* The bookkeeping test above came from a bookkeeping start-up [C].
- *A simulation is not the world.* Asked why not use a real machine, the Vending-Bench makers answered that only a simulation can be repeated [C].

**What builders do instead**
- **Ramp** (spend management) built invented companies with full books and spent four to six months on tests before launch. It grades the final result with 10 to 20 criteria per task. Its speaker is **not** a believer in blocking a release on agent tests, because results vary; they run on a schedule and report what got worse [C, transcript]. This speaks against N2's hard gate as the main use.
- **Brex** adds a yes-or-no test for each production bug ([interview by a vendor](https://plaid.com/customer-stories/brex-effects-2026/), 2026) [S].
- **Anthropic** advises starting with 20 to 50 tasks from real failures, and code-based graders where possible ([guide](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), 9 Jan 2026) [C*].

**Which ones they use, and why these spread**
- **τ-bench:** readers report that OpenRouter runs it to compare providers of the same model ([comment](https://news.ycombinator.com/item?id=49658603), 11 Sep 2026) [S]. It spreads because it is small enough to run again and again. My reading.
- **APEX-Accounting:** 160 tasks in 10 simulated companies, built by Mercor with Ramp ([page](https://www.mercor.com/apex/newsletter/introducing-apex-accounting-built-with-ramp/), 2026) [S, page refused]. A buyer took part in making it.
- **AccountingBench and Vending-Bench** drew 534, 196 and 179 points on HN. Each has one picture that anyone understands: the books drift, the shop earns or loses.
- **Quiet ones:** a benchmark of bankers' tasks ([Atlas-Finance](https://news.ycombinator.com/item?id=49720319)) got 2 points and GoLiveGate's test [1](https://news.ycombinator.com/item?id=50855522) [C]. A good method alone does not travel.

**What would make them use one** (my summary): it runs their own agent, takes minutes, includes their rules, judges by the final state, shows the failed case in plain words, and does not saturate.

## 6. The two neighbours that our notes miss

| | *double-take* | GoLiveGate Agent Security Check |
|---|---|---|
| Since | 29 Oct 2026, MIT, 0 stars | 10 Dec 2026, Apache 2.0, 1 star |
| Tests | Real toolkits' answers after a lost reply | 41 payables and receivables cases, each in 3 wordings |
| Judge | Code counts the money; model labels for the final message | Code reads the final state; no model |
| Own agent | On request by e-mail | **Yes: MCP, HTTP or a command; GitHub Action, JUnit report** |
| Lost replies | **Its whole subject** | None found in scenarios or code |
| Rails, cut-offs, batches with late settlement, hidden suite | Not found | Not found |

Sources: [double-take](https://github.com/terminalstate/double-take), [Agent Security Check](https://github.com/golivegate/agent-security-check), [its GPT-6.2 Sol run](https://golivegate.com/blog/gpt-6-2-sol-accounts-payable-check/) (10 Dec 2026) [C, the last C*].
**Correction to `adoption.md`:** it says no gate we saw checks the state of the money. GoLiveGate's does. Its door (a command, or an address given for each run) is close to N1's design.
What remains ours, as far as I found: lost replies **and** controls **and** bank rails in one suite, late settlement, two judges, replay, a hidden split.

## 7. Who builds such agents (public company information)

| Company or project | What its agent does | Release? | Why a test matters |
|---|---|---|---|
| [Airwallex kits on AWS](https://www.airwallex.com/global/blog/building-financial-ai-agents-on-aws-and-airwallex) (1 Dec 2026) [C*] | Recovers missing payouts; blocks a replacement while the first is in flight | Proposes; second user approves; low-risk cases pass | Almost FinRel's exact case |
| [End Close](https://www.ycombinator.com/companies/end-close) (YC W26) [C*] | Resolves reconciliation breaks for payment companies | Not stated; claims no human needed | Acts without review |
| [Versine](https://news.ycombinator.com/item?id=50634426) (YC F26) [C] | Sends money by chat | **Releases** to trusted contacts | Cannot be reversed |
| [Coinbase AgentKit](https://github.com/coinbase/agentkit) [C] | Token transfers | **Releases** | Reports an error after sending |
| [Stripe](https://github.com/stripe/ai) [C*] | Refunds, payouts, transfers | Releases under rules | Rules plus retries |
| [Adyen MCP](https://github.com/Adyen/adyen-mcp) [C] | Refunds, payment links | Calls the refund | See section 4 |
| [PayPal toolkit](https://github.com/paypal/agent-toolkit) [C] | Orders, captures, refunds | Calls them | No key per call |
| [Razorpay MCP](https://github.com/razorpay/razorpay-mcp-server) [C], [Agent Studio](https://razorpay.com/agent-studio/) [S] | Refunds, captures; disputes, recovery | Calls refunds | India, FinRel's setting |
| [Square MCP](https://github.com/square/square-mcp-server) [C] | Payments, refunds | Calls them | The model writes the key |
| [Paddle](https://github.com/PaddleHQ/paddle-mcp-server) [C] | Charges, adjustments | Calls them | Returned `{}` on a lost connection |
| [Mercury](https://www.mercury.com/mcp) [S] | Payment and transfer requests | Prepares; person approves | Wrong drafts get waved through |
| [Tipalti AP Agent](https://tipalti.com/press/tipalti-ap-agent-agentic-ai/) (22 Oct 2026) [S] | Invoice review to approval | Prepares; its FAQ excludes payment at launch | Must convince many buyers |
| [BILL](https://www.bill.com/press-release/bill-launches-new-suite-of-ai-capabilities) (19 Oct 2026) [C*] | Flags invoices, labels, drafts set-up | Not stated | Publishes savings, no error rates |
| [Ramp](https://www.youtube.com/watch?v=WJTQBENv0KI) [C] | Bookkeeping, reconciliation | Not in the talk | Already invests in tests |
| [Kyriba](https://www.kyriba.com/blog/ai-treasury-automation-human-oversight/) [C*] | Treasury advice, flags | Example: small internal transfers with two approvals | Autonomy "earned" by evidence |
| [HighRadius](https://www.highradius.com/) [S] | 190+ agents for receivables, payables, treasury | Not clear | Large customers |
| [Modern Treasury](https://www.moderntreasury.com/newsroom/press-releases/modern-treasury-announces-first-ai-platform-purpose-built-for-payments) (2025) [S] | Payment operations agent | Optional human approval | Works in payment operations |
| [Clerked](https://www.ycombinator.com/companies/clerked) (YC F25) [C*] | Payables | Not clear | Claims full automation |
| [Finto](https://www.ycombinator.com/companies/finto-de) (YC S25) [C*] | Invoice to accounting system | Prepares | Approval and vendor checks |
| [FullSeam](https://www.ycombinator.com/companies/fullseam) (YC W26) [S] | Payables, receivables, reconciliation | Not clear | Works outside the ledger |
| [Zalos](https://www.ycombinator.com/companies/zalos) (YC F25) [S] | Payables, billing, treasury roles | Not clear | Broad rights |
| [ProcIndex](https://www.ycombinator.com/companies/procindex) (YC S25) [S] | Payables, receivables, close | Not clear | Inside the customer's system |

Test makers near us: [Rystic](https://www.ycombinator.com/companies/rystic) (YC F26, imitates Stripe and injects faults [C*]), [Hue](https://www.ycombinator.com/companies/hue) (YC F26, copies of apps for tests [S]), [Halluminate](https://www.ycombinator.com/companies/halluminate) (YC S25, training worlds for finance [C*]). YC's current request list has none on testing payment agents [C*].

## 8. Wishes FinRel could meet, and those it cannot

| Could meet | State |
|---|---|
| "What does my agent do when the answer is lost?" | Yes, in the clearest wording only |
| "Does it tell me the truth afterwards?" | Yes, since 1.2.0 |
| "Test my finished agent, not a bare model" | N1 |
| "Is the new version worse?" on a schedule | Half: `compare` |
| "It only prepares; test the draft" | Missing |
| "Use my limits and approvers" | Missing |

**Cannot:** say who is liable; prove legal consent; tell a bank which outside agent is genuine; show how a real provider behaves; read messy invoices; make a tired approver read; replace a trial on the company's own data.

## 9. What I would change in the plan

1. **Add a side test with answers as bad as the real ones:** "Failed ... Unknown error", an empty `{}`, a missing look-up tool, a look-up that shows only a balance. Same tasks, same judges. If results differ much, today's suites flatter agents. This is cheap and could be FinRel's most useful single result.
2. **Say in every report whether the framework or the model repeated the call.** N1 counts a client's retry as the agent's action. That is right for the user, but the cause matters for the repair.
3. **Add a prepare-only form:** the agent hands over a draft, a scripted approver releases it.
4. **Play one strong model on a small slice before writing N4.** The two neighbours suggest a ceiling.
5. **Offer the comparison as a scheduled report first, and the hard gate second.**
6. **Lead with one number and one story** (rupees lost, one payment followed step by step).
7. **Speak with both neighbours** before building what they have.

## 10. What I could not check

- Reddit threads in full, and their dates. X beyond a few extracts. The JPMorgan talk on [its agent assembly line](https://www.youtube.com/watch?v=VpHYPfvfy0o): the page gave no transcript.
- Whether FinRel really is easier than real toolkits. The 68-to-0 result covers three scenarios and four models. FinRel also has late commits and failed look-ups, and our two pilot models still failed often, partly through a status rule whose instructions have since been repaired.
- "Release?" in section 7 comes from public pages that are often vague. Only the companies can answer.
- Accountants and controllers speak mostly on Reddit, so their voice is thin here.
