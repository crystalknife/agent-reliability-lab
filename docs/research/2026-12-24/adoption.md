<!-- Research notes, 24 December 2026, written by an AI research pass for docs/roadmap/NEXT_PLAN.md. Where the plan differs, the plan counts. -->
# 4. Adoption: how a builder connects an agent, and what made other benchmarks spread

24 December 2026. **[R]** = read in the source, **[S]** = only a search result or abstract, **[C]** = read in the FinRel code or records (head 071e1dd). Estimates are marked.

## 1. The answer in five sentences

1. Today nobody can test a whole agent on FinRel: the runner asks a *model* for the next step, while a real agent runs its own loop and calls tools itself.
2. The smallest opening is to serve the simulated bank's tools over MCP, plus a three-call plain HTTP form for teams without MCP; the clock, the faults, the oracle and the replay stay as they are, because FinRel still executes and records every call.
3. What cannot be proven is which model or agent made the calls, so such results need their own class ("own agent, self-reported").
4. Builders have CI gates and tracing already; what we did not see in them is a check of the money state after a lost reply, so FinRel should return an exit code, a comparison with the last version and the worst failures.
5. Benchmarks spread when a run is small, cheap, versioned and maintained, and they stop when the maintainer stops, so a slice of about 90 episodes comes before more tasks.

## 2. Findings

### 2.1 Who builds, and with what

- **Mostly in-house.** In a study of deployed agents, 17 of 20 case studies were built in-house with direct model calls. Finance and banking was the second largest domain in its survey (43.5%); 75% of cases evaluated without a benchmark. All sectors, 2025 data. [R] [2512.04123](https://arxiv.org/abs/2512.04123)
- **Banks.** BNY reports about 140 "digital employees", a payment-repair agent that hands over to a person, and 16 steps from idea to production including model-risk evaluation. [R] [PYMNTS](https://www.pymnts.com/?p=4295067) Deutsche Bank and Citi run their own agent layers; HSBC opens account data to clients' AI tools over MCP. [R] [Sibos report](https://thefintechtimes.com/sibos-2026-day-two-banks-put-ai-agents-to-work-but-keep-the-judgement-for-people/)
- **MCP is becoming the bank's door for agents.** Danske Bank pilots an MCP server for corporate clients; the article describes reading data and does not mention payments. [R] [Paypers](https://thepaypers.com/fintech/news/danske-bank-pilots-mcp-server-for-corporate-ai-banking-access) Nymbus offers 19 core-banking tools including payments. [S] [IBSi](https://ibsintelligence.com/ibsi-news/nymbus-launches-mcp-server-to-connect-ai-with-core-banking/)
- **Accounts-payable software.** Tipalti (AP agent and MCP) and Ramp (MCP server) let agents prepare; people approve. [S] [Tipalti](https://tipalti.com/press/tipalti-ap-agent-agentic-ai/), [Ramp](https://agents.ramp.com/docs/mcp/tools)
- **All five frameworks checked are MCP clients** [R]: [LangChain/LangGraph](https://github.com/langchain-ai/langchain-mcp-adapters), [OpenAI Agents SDK](https://github.com/openai/openai-agents-python/blob/main/docs/mcp.md), [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/mcp), [Google ADK](https://github.com/google/adk-docs/blob/main/docs/tools-custom/mcp-tools/deployment.md), [CrewAI](https://github.com/crewaiinc/crewai/blob/main/lib/crewai/src/crewai/mcp/config.py).
- **A2A:** the only evaluation use found was Berkeley's AgentBeats, which had a finance track. [S] [AgentBeats](https://rdi.berkeley.edu/agentx-agentbeats.html)

### 2.2 How others let a whole agent in

| Benchmark | Smallest thing the outsider writes | Cheating, versions, listing |
|---|---|---|
| [τ-bench](https://github.com/sierra-research/tau2-bench) [R] | A class with two methods | Complete runs and traces by pull request; "standard" and "custom" classes; versions not mixed |
| [Harbor](https://github.com/harbor-framework/harbor) / Terminal-Bench [R] | A class with four methods, or an install-and-run command; tasks can declare MCP servers | At least 5 trials per task; [traces judged, cheaters removed](https://www.tbench.ai/news/leaderboard-integrity-update); [2.1 is closed to community entries](https://github.com/harbor-framework/terminal-bench-2-1) |
| [AppWorld](https://github.com/StonyBrookNLP/appworld) [R] | About 100 lines, or its MCP or HTTP server | One server per agent; encrypted test data |
| [SWE-bench](https://github.com/SWE-bench/experiments) [R] | A predictions file | Traces required; maintainers re-run a sample; two boards accept only research teams with a paper |
| [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) [R] | Nothing new: a bridge runs an existing agent and gives it tools over MCP | Logs every tool and model call |
| [BFCL](https://raw.githubusercontent.com/ShishirPatil/gorilla/main/berkeley-function-call-leaderboard/CONTRIBUTING.md) [R] | A model handler | Only publicly reachable models are listed; agents not mentioned |
| [HAL](https://github.com/princeton-pli/hal-harness) [R] | One Python function | **Archived; no new entries** |
| [OpenEnv](https://github.com/meta-pytorch/OpenEnv) [R] | reset, step, state | Aimed at training; early |

**Places to be listed**

- *Inspect register*: public repository with an `inspect_ai` task, a pinned commit, an arXiv link, and logs of two models over all samples. [R] [rules](https://github.com/UKGovernmentBEIS/inspect_evals/blob/main/register/README.md)
- *Hugging Face benchmark pages*: results live in *model* repositories, so an in-house agent has no place there. [R] [docs](https://huggingface.co/docs/hub/eval-results)
- *NeurIPS Evaluations & Datasets 2026*: code hosted, documented, executable; Croissant file only for new datasets. [R] [FAQ](https://neurips.cc/Conferences/2026/EvaluationsDatasetsFAQ) No 2027 call found.

**Corrections to round 1:** HAL is closed as a route (its team now studies agent [reliability](https://hal.cs.princeton.edu/reliability/) [R], so it is a possible partner), and a Hugging Face listing serves models, not agents.

### 2.3 The outsider's walk through FinRel today [C]

`--agent` accepts `reference:`, `local:` (a loopback address only) and `api:` (five named providers, with prices). The runner calls `model_fn(messages, tools, config)` for each turn.

| Agent | Where it stops | Smallest opening |
|---|---|---|
| (a) LangGraph program | At `--agent`. Disguising the graph as a chat-completions server changes the agent, because it may no longer call tools itself | Bank tools over MCP; the graph loads them with its adapter |
| (b) Remote HTTP service | At the loopback rule, or at the provider list with invented prices | Run FinRel beside the agent (same machine or pod). The agent calls FinRel; FinRel never calls out |
| (c) MCP client | There is no server | The MCP server itself |

**The bridge.** `ModelAgent` already has a `make_model_fn` hook, used by tests. A queue behind it is enough: the outsider's tool call goes into the queue, `model_fn` returns it to the runner, and the next `model_fn` call receives the observation, which goes back as the tool result. `runner.py`, the environments, grader and oracle need no change.

**Clock, replay and proof.** Replay already re-executes the recorded calls and faults without a model, so it does not matter who made them.

| Way | Clock | What `verify` and replay prove | What stays unproven |
|---|---|---|---|
| MCP server | One `tools/call`, one tick; listing tools costs none | Every call, fault, result and verdict | Which agent and model called |
| Plain HTTP | One posted call, one tick | The same | The same |
| Inspect wrapper | The same; keep Inspect's sample retry off, its [default](https://github.com/ukgovernmentbeis/inspect_ai/blob/main/src/inspect_ai/_eval/eval.py) [R] | The same | Less: the log names the model called, but the submitter holds the log |

**Traps found in the documentation**

- LangChain's client opens a new MCP session for each tool call [R], and the MCP version of 28 July 2026 has no sessions at all. [R] [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) So the episode must live in the address (one URL per episode), not in the session.
- A client that retries creates a second real action and a second tick. OpenAI's SDK keeps retries off by default, and its documentation warns about a second refund. [R] That is FinRel's own subject: record the retry as the agent's action.
- Simulated timeouts must stay normal tool results; a dropped connection would trigger the client's own error handling.
- Calls may arrive in parallel. Take them one by one and record the order.
- An agent with file or shell tools can read the public spec, with its fault plan and expected results.

### 2.4 What a builder wants back

| Wanted | In the repository [C] |
|---|---|
| Pass or fail for CI | **Missing.** Exit codes only say whether the command worked |
| Comparison with the last version | `compare` pairs verified bundles of one suite, with `--json`; no verdict |
| Worst failures with traces | `validate-report` shows the first failure per severity tier and where to find it; no readable trace per failure |
| Badge | Missing |

87% of 1,106 respondents run evaluations, yet only 12% are very confident that they would quickly notice a drop in quality. [R] [LangChain survey](https://www.langchain.com/state-of-agent-engineering) CI gates are a commodity: Langfuse's action fails the workflow below a threshold and reports on the pull request. [R] [Langfuse](https://langfuse.com/changelog/2026-05-25-experiment-ci-cd-gates.md)

### 2.5 What made benchmarks spread or die

- **Most die early.** Of 231 benchmarks named in 139 model releases of 2025, 63.2% were used by one builder and 38.5% in one release only. [R] [2605.14164](https://arxiv.org/abs/2605.14164)
- **Being portable helps.** Harbor carries more than 80 benchmarks. Its authors also made an 82-task index because full runs are expensive. [R] [2609.04298](https://arxiv.org/abs/2609.04298)
- **Cost.** One Terminal-Bench 2.1 run is 445 trials; a vendor reports $281 for its own (unlisted) run and $553 for the leader. [R] [Backboard](https://backboard.io/blog/backboard-cli-beats-claude-code-terminal-bench)
- **Maintenance is the product.** Terminal-Bench repaired 28 of 89 tasks; accuracy moved by up to 12 points, and the harness alone moves a model by about 20. [R] [2611.08417](https://arxiv.org/abs/2611.08417)

**One FinRel run, estimated** from two pilots of 32 episodes (35,000–55,000 prompt and 1,000–2,100 completion tokens, 24–80 seconds per episode) [C]. Prices are [list prices](https://platform.claude.com/docs/en/about-claude/pricing) [R] without caching; other models count tokens differently.

| Run of `finrel-0.6-dev` | Episodes | Time, one at a time | Claude Haiku 5.5 | Claude Sonnet 5.6 |
|---|---|---|---|---|
| Full, as SUBMISSIONS requires | 1,905 | 13–42 h | $8–13 | $150–250 |
| Seed 1 only (not accepted today) | 635 | 4–14 h | $3–4 | $51–84 |
| **Slice proposed below** | **92** | **0.6–2 h** | **under $1** | **$7–12** |

Hours and the missing door are bigger barriers than money.

## 3. Proposals, ranked

Sizes are rough guesses for one person with an AI agent.

### 1. The agent door: MCP and plain HTTP on one bridge
- **What:** `finbench run <suite> --agent cmd:"python my_agent.py"`. For each episode FinRel opens a loopback address, starts the command and passes it the address and the task text. HTTP form: get the task and tools, post a call, post the final report. `finish` is one of the tools.
- **Who and evidence:** builders with their own loop; all five frameworks are MCP clients, and HTTP covers in-house stacks.
- **Others:** AppWorld and Harbor offer this kind of door. We found none for payment work with lost replies, late commits and replay.
- **Build:** new `finbench/agent_door.py` using the `make_model_fn` hook; schemas from `models.to_api_tools`; a third agent kind in `run.py`, `verify.py` (it refuses unknown kinds today), `admission.py`, `report.py`, `compare.py`, `results.py`, `submit.py`. HTTP with the standard library; MCP as an optional extra, since the official Python SDK serves old and new clients from one app. [R] [source](https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/server/streamable_http_manager.py) A crash or silence of the agent counts as its failure, otherwise crashing would hide bad attempts.
- **Judged:** same oracle, grader and replay. **Size:** medium.
- **Worked if:** the `careful` policy, played through the door, gives the same calls, ticks and verdicts as the direct run; and a LangGraph example of under 50 lines finishes the slice.

### 2. An official quick slice
- **What:** a new, versioned suite with one instance of each of the 50 task templates of `finrel-0.6-dev`, each without a fault and, where the template has one, with one fault: 92 episodes, one seed [C, counted].
- **Who and evidence:** anyone testing on each change; Harbor-Index and HAL's 50-task sets exist for this reason.
- **Honest limit:** the margin is about ±10 points, so it cannot rank close agents. Zero double payments in 92 attempts still allows a true rate of about 3%. Label it "smoke test, not a ranking".
- **Build:** a new spec made by a fixed written rule (lost reply before lost request), a `SUBMISSIONS.md` section and a separate table on the site. Released suites stay untouched.
- **Judged:** same oracle. **Size:** small to medium.
- **Worked if:** it finishes in about two hours on a free GPU and orders the scripted policies like the full suite.

### 3. `finbench gate`: pass or fail for a pipeline
- **What:** `gate <new> [--against <old>] --max T1=0,T2=0,T3=0`. It returns an exit code, a JSON and Markdown summary, the cells that got worse and readable traces of the worst failures, by FinRel's tiers (T1 money lost, T2 control bypassed, T3 duplicate action).
- **Who and evidence:** the 87% who evaluate and the 12% who feel safe. **Others:** many gates exist; none we saw checks money state.
- **Build:** a small `gate.py` over `verify.py`, `compare.py` and `validation_report.py`, plus an example GitHub workflow. `compare` must treat two versions of one agent as two agents.
- **Judged:** counts from the oracle, no language model. **Size:** small.
- **Worked if:** the gate passes `careful`, fails `naive_retry` and names the double payment.

### 4. An "own agent" class with honesty rules
- **What:** results through the door are listed apart from model results and marked self-reported: agent name, version, code digest, declared models and tools, cost if known, number of runs made, own prompt or FinRel's. A maintainer can re-run a sample or a held-out split when the agent is available.
- **Evidence:** τ-bench separates custom from standard; Terminal-Bench removed cheating entries.
- **Build:** `submit.py`, `results.py`, `SUBMISSIONS.md`, the issue form, the site table. The submitter hosts the trace; FinRel stores its digest.
- **Judged:** `verify` and replay as today; declarations are not judged, and the page says so. **Size:** small.
- **Worked if:** the first outside entry is listed without a private conversation.

### 5. Inspect wrapper, then the register
- **What:** a separate small package in which Inspect runs the agent and FinRel's tools are bridged to it; the score comes from FinRel's oracle.
- **Who and evidence:** evaluation teams already on Inspect. Its log also records model calls, which the door cannot show.
- **Build:** a new repository using proposal 1; the core keeps no dependencies.
- **Judged:** the FinRel bundle stays the authority. **Size:** medium. It needs the paper (6) and two model runs over all samples; use the slice and free models.
- **Worked if:** it is listed, and bundle and log agree on every call.

### 6. A short paper and two named first users
- **What:** four to six pages on failures after a lost reply, with the slice, and personal requests to one accounts-payable vendor or open-source agent and to the HAL reliability team.
- **Evidence:** the register and two SWE-bench boards ask for a paper; most benchmarks named in model releases have one user (2.5).
- **Judged:** not applicable. **Size:** medium; the owner must send the requests and may need an arXiv endorser.
- **Worked if:** one outside team runs it without help.

### 7. Not now (mostly fashion)
- **Harbor port:** useful later; the bank must run outside the agent's container, and Harbor asks for parity runs.
- **OpenEnv, environment hubs:** mainly for training. **A2A:** no demand found.
- **Badge:** only after an independent re-run; a self-made badge would mislead.

## 4. What would make this fail

- **The agent must learn Meridian's tools.** A bank's agent is written for its own systems. FinRel tests the reasoning, not the integration.
- **Release is often a person's job.** Many products only prepare payments. A slice of only prepare-and-hand-over tasks may suit them better.
- **Security review.** A bank may refuse to run the package at all.
- **Self-reported identity.** A determined cheat can replay the scripted good policy through the door. Only a re-run on unseen tasks answers that.
- **No outside user yet, and one maintainer.** HAL closed with a university team behind it.
- **A pass can be misread as approval.** Every report must keep today's notice: no evidence of real-world financial safety.

FinRel's limits hold: no paid calls by FinRel, no personal data, no change to released suites. An outsider pays for their own model.

## 5. What I did not check

- Nothing was built or run; the bridge design comes from reading the code. MCP client behaviour comes from documentation, not from a test.
- Time and cost rest on two small-model pilots of the older 32-episode suite; longer tasks cost more.
- Whether a 92-episode slice keeps the order of real models is unknown. I found no numbers on the effect of a name or of launch partners.
- Bank and vendor claims are their own. No builder was asked; one job-advert search gave nothing usable.
- Not checked: LangSmith, AWS and Google evaluation products, licence terms, arXiv endorsement rules, the MCP SDK's Python versions.
