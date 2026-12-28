# Test your own agent

You have an agent. FinRel gives it a simulated bank, loses some of the bank's replies, and checks what it did with the money and whether its
report is true. Your agent stays as it is: it needs a small start program that connects it to an address on your computer. No real money or
real bank is involved, and FinRel sends nothing anywhere.

**What it costs:** FinRel is free. If your agent uses a paid model, every episode costs what your agent spends. Start with one task: three episodes.

## 1. Install

Python 3.10 or newer, in a new folder:

```bash
python -m venv finrel-env                  # then: source finrel-env/bin/activate, on Windows: finrel-env\Scripts\activate
pip install finrel
```

If a step fails, see the [README](../../README.md#quickstart). Check that it works:

```bash
python -m minilab.finbench run --spec finrel-0.2-dev --agent reference:careful --out ../finrel-runs
```

## 2. Write the start program

FinRel starts your program **once for every episode** and stops it when the episode is over. It finds the episode's address in the environment.
Choose one of two forms; they have the same content.

| | MCP | Plain HTTP |
|---|---|---|
| Address | `FINREL_MCP_URL` | `FINREL_URL` |
| Rules and task | the server's `instructions` | `GET` → `{"rules": …, "task": …, "tools": […]}` |
| The bank's tools | the server's tools | `POST {"tool": "<name>", "arguments": {…}}` → the bank's answer |
| Hand in the report | the tool `finish` | the same, `"tool": "finish"` |
| Working example | [own_agent_langchain.py](../../examples/own_agent_langchain.py) | [own_agent_http.py](../../examples/own_agent_http.py), Python only |

Your agent must be given **the rules, the task and all the tools**. The rules say how the bank wants payments made; an agent that never sees them
fails for a reason that says nothing about it. Many MCP programs do not show a server's `instructions` to the model by themselves: the
example passes them on as the system prompt. Reading them with a `GET` from `FINREL_URL` is fine too, also for an agent that uses MCP for the tools.

**Give the model room.** Rules, tools and a short task fill about 8,000 tokens by the end, and batches of up to 32 invoices need several times as much. A model
that runs out of context stops without a report, and that counts. Also check your framework's limit on the number of steps.

**Give the model its reasoning back.** A model that reasons between its calls needs that text again with the next request. Some frameworks drop it without a
word, among them LangChain's `ChatOpenAI` in its usual form with a server that is not OpenAI's. In our trial the server refused gpt-oss-20b's
next reply in 3 of 6 episodes, and the program crashed. The example uses the Responses API, which keeps the reasoning. That helps but is no cure: the server still
refused a reply in 21 of 105 episodes. In 10 of the first 13, only the report was missing.

The episode ends when your agent calls `finish`. Text that it writes instead of a call reaches nobody.

## 3. Try one task, then the quick selection

```bash
# one payment, three episodes (no fault, a lost request, a lost reply): does the connection work?
python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python my_agent.py" --seeds 1 --templates FR8-F1-PAY-01@1 --out ../finrel-runs
# every situation once without a fault and, where there is one, once with a fault: 105 episodes
python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python my_agent.py" --quick --workers 1 --out ../finrel-runs

python -m minilab.finbench verify ../finrel-runs/<run id>
python -m minilab.finbench report ../finrel-runs/<run id> --metrics-version 0.5
```

- **The name** after `own:` is recorded and shown. Put your agent's version into it. Letters, digits and `. _ @ + -`, at most 80.
- **The command** is started as it is, without a shell, from the folder you are in. It is not recorded, so it may hold a path. Put keys into the
  environment, not into the command: other programs on your computer can see a command line.
- **On Windows:** in PowerShell write each command on one line.
- **To stop and go on:** a run that was started with `--workers` stops with Ctrl-C and goes on with
  `python -m minilab.finbench resume ../finrel-runs/<run id> --start "python my_agent.py"`. Without `--workers`, Ctrl-C ends it for good.
- **More than one at a time:** `--workers 4` plays four episodes side by side, if your model's server can take it.

The quick selection is a **smoke test**. It shows whether your agent works at all and where it fails. It is too small for an interval, so none is
printed, and it cannot be compared or published. For a result, leave out `--quick`: `finrel-0.2-dev` has 96 episodes, `finrel-0.8-dev` 2,034.

## 4. What counts as your agent's failure

The record gives each its own reason, in `execution.model_error.kind`. A failed episode is a result like any other and is never played again.

| Reason | What happened |
|---|---|
| `agent_crashed` | the program ended with an error before it had handed in its report. Your model's server is part of your agent: a program that gives up when the server refuses a reply has crashed |
| `agent_no_report` | it ended normally, but without `finish` |
| `agent_silent` | no call came for `--timeout` seconds (default 300) |
| `agent_too_slow` | the episode took more than `--episode-timeout` seconds (default 1,800) |

If your program **never opens its address**, it has not seen the task. Nothing is counted: the run stops, says why, and goes on with `resume` once
you have corrected it.

How calls are read:
- **Calls that arrive together are one turn:** all that come before the address has been quiet for a quarter of a second. The bank carries them out in
  the order in which they arrived, and each answer goes back to its own request.
- **The same call twice is two actions,** also when your HTTP library repeated it after a timeout. Switch automatic retries off for this address: a repeated
  payment is exactly what FinRel looks for.
- **One client plays an episode.** A call from a second one, by the other form or under another MCP client name, is refused and never reaches the
  bank. Two clients with the same name look like one.
- **A request that is no call** (broken JSON, arguments that are not an object) gets an error and costs nothing.

## 5. What the result says, and what it cannot

The record says **"own agent, self-reported"**. FinRel can compute every verdict again from the record. Nobody can check from it:
- which program played, or with which model;
- how many runs were thrown away before this one;
- whether your agent looked up the answers. The public suites and their expected results are in the installed package, and a program that can read files can read
  them. The run folder is as telling: it holds the plan of all faults.
  Run an agent with file or shell tools where it can see neither.

So these results are never ranked. On the website they stand in a table of their own. To send one, see [SUBMISSIONS.md](SUBMISSIONS.md).

**Not public suites** (your own private one, or a held-out split) are refused unless you say with `--model-location "…"` where your agent's model runs and
who can read what it is sent. The text is recorded, and published with the result if you send the run in.

**Not possible yet:** a team of agents, and an agent on another computer: the address is open on your own only.

## 6. For people who build the connection themselves

- MCP over HTTP: the revision of 28 July 2026 (`server/discover`, no session) and those from March to November 2025 (`initialize`). Checked with the official
  Python client 2.4.1 and with LangChain's adapter 0.3.2 (client 1.30.0). No streams and no batches.
- Plain HTTP answers: 200 with the bank's answer; 400 for what is no call; 409 when the call was not taken (the episode is over, or another
  client plays); 403, 404, 405 and 413 as usual.
- The address holds a random secret, is open on `127.0.0.1` only and lives as long as the episode. A request with the `Origin` of a website is refused.
- After `finish` your program has 5 seconds to end. Then it and what it started are ended.
- The design and its reasons: [OWN_AGENT.md](../roadmap/OWN_AGENT.md).
