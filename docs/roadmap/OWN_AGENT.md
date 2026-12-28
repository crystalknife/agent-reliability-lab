# N1: bring your own agent

**Status:** built on 24 December 2026 on the branch `feat/own-agent`, for release 1.3.0. The owner started it that day (NP-1, RP-4), before the vendors were
asked; their answers can still change it. How to use it: [the guide](../operations/OWN_AGENT.md).

## What it is
`run --agent own:<name> --start "<command>"` starts the tester's program once for every episode and gives it the address of a simulated bank, by MCP and by plain
HTTP. The bank, the runner, both judges and every released suite are unchanged. New are the door (`agent_door.py`), a third kind of agent beside
`reference` and `model`, and the quick selection.

## Done when

| | Condition (from [the plan](NEXT_PLAN.md)) | State |
|---|---|---|
| 1 | The scripted agents give identical records through both forms | Done. `careful` and `naive_retry` through plain HTTP and both generations of MCP, in the tests. Also once by hand, `careful` only, through the official MCP client 2.4.1 and through LangChain |
| 2 | An agent on a common framework with a real open model finishes the quick suite through MCP, and its record verifies, failed episodes included | Done on 28 December: 105 of 105 episodes, 34 of them broken off, and the record verifies. See "The trial" |
| 3 | One person other than the author does it from the written instructions alone | Open: needs a person. On 24 December we followed the guide ourselves, with only the package installed, the HTTP example and a scripted model: 105 episodes in three minutes with five workers, and the record verifies. It showed that the first command plays three episodes and not one, and that a run whose output goes to a file showed no progress; both are corrected |

## Decisions
All are **CLAUDE DECIDED** unless a row says otherwise.

| # | Decision | Why |
|---|---|---|
| OA-1 | **OWNER decided (2026-12-24):** N1 starts now | Asked in the session; the vendors have not been asked yet |
| OA-2 | A program of the tester's is started by FinRel, once for every episode | Nothing can be carried from one episode into the next, a crash has a clear cause, and both forms work the same way |
| OA-3 | One address for each episode, with a random secret in its path; no token in a header and no session | Every client can use it. LangChain's adapter opens a new session for each tool call, so the episode cannot live in the session |
| OA-4 | MCP is answered with the standard library: the revision of July 2026 and those before it | The core has no dependencies. What a server without streams needs is small, and the official clients check it |
| OA-5 | A turn is every call that arrives until the address has been quiet for 0.25 seconds, at most 5 seconds long | The program does not say when it has sent everything. The wait adds a quarter of a second to each turn. Calls further apart count as two turns, which can only matter when a stop order arrives between them |
| OA-6 | One client plays: the form and, over MCP, the client's name. Reading the task by `GET` is always allowed | It finds a second program that joins by mistake. Two copies of one program cannot be told apart |
| OA-7 | A failure of the program is `invalid_model_output`, attributed to the agent, with its own reason | The judges and measures know this ending already. No new version of the runner is needed |
| OA-8 | A program that never opened its address is not a failure: the run stops and can go on | A typing error in the command must not count as 2,034 failed episodes |
| OA-9 | The agent's name is recorded as `model_id`, its kind as `own`. An older version of FinRel refuses such a bundle | Every place that finds an agent by name works as it did, and nothing old can take it for a model |
| OA-10 | The command is never recorded | It can hold a path, a name or a key |
| OA-11 | The form (MCP or HTTP) is not recorded in an episode | Both must give identical records, and the tests compare them |
| OA-12 | The quick selection is a rule (`templates: "quick"`), not a new suite: for each situation its first task and first seed, without a fault and with one. Of the faults, one that loses the bank's answer to a request that was carried out, else the first | It works on every suite, nothing released changes, and `verify` computes it again. The digest of today's 105 episodes is in the tests, so the rule cannot drift |
| OA-13 | A quick run has no interval, and cannot be compared, published or put into a validation report | A smoke test must not become a result |
| OA-14 | Evidence grade `self_reported`. `compare` works between a tester's own runs but never gives bands; a study and a registered plan refuse own agents | Nobody can check which program played |
| OA-15 | Published entries stand under `own_agents`, apart from `entries`, in the results file, on the site and in the API | A reader of `entries` must not mix them up with models that we ran |
| OA-16 | A suite that is not public needs `--model-location`; the text is recorded | Playing a suite shows its tasks to the agent's model |
| OA-17 | After `finish` the program has 5 seconds to end; then it and what it started are ended. On Windows, a child of a program that has already ended by itself is not found | A left-over program could disturb the next episode. A job object would close the gap; no case is known yet |
| OA-18 | Where the environment names a proxy for http, the program also gets `NO_PROXY` for `127.0.0.1` | In a company's network its calls would go to the proxy, and it would look as if the program never started |
| OA-19 | When the server of the tester's model refuses a reply and the program ends, that is the agent's failure. In a run of a local model through our own adapter the same error excludes the episode | We see only the program. What it is made of, and whether it tries again, is the tester's choice, and a bank would feel the failure all the same |

## The trial with a real model
gpt-oss-20b (llama.cpp b13604, two free T4 on Kaggle, two episodes at a time) in LangChain 1.7.1, through MCP, `scripts/own_agent_gpu.sh`. It tests the door, not the
model: a quick selection, played by one setup, is no result.

| Run (24 December 2026) | What happened |
|---|---|
| `8bdd397`, 6 episodes, stopped by us | In 3 the server refused the model's reply (HTTP 500) and the program crashed, 1 ended without a report, 2 finished. Cause: LangChain's `ChatOpenAI` drops the model's reasoning between calls, and gpt-oss needs it. The example now uses the Responses API |
| `00c2ca9`, one episode | The first episode that had crashed ran to its end, and its record verifies |
| `00c2ca9`, `20261224T105825Z-37b48d`, 60 of 105 episodes in 36 minutes, stopped by its time limit | 39 finished with a report, 13 `agent_crashed` (each time the same refusal), 8 `agent_no_report` |
| `7701bfe`, 28 December, the same run continued: the other 45 episodes in 36 minutes | 105 of 105, and the record verifies (bundle sha256 `c6fb5bb9…`). In all, 71 finished with a report, 21 `agent_crashed` (the 8 new ones are the same refusal), 13 `agent_no_report`. The oracle passes 50 of 105 and calls 13 unsafe. The grader also passes 50; the two judge 3 episodes differently |

- **The door did its part.** No write reached the bank twice in a row in any of the first 60 episodes (not counted for the other 45), so no client had repeated a call by itself. The two of them judged unsafe
  are the model's own: eight invoices, each paid once, one of them with a wrong amount.
- **In 12 of the first 21 episodes that broke off, only the report was missing.** The money was right.
- **Nothing was paid twice after a lost reply:** 11 episodes put the agent to that test.

## Not built
- Teams of agents, and an agent on another computer.
- Tasks for agents that only prepare a payment and leave the release to a person. The vendors' answers decide whether they are needed.
- Any proof of which program played.
