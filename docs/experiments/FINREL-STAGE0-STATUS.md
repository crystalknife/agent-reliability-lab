# FinRel Stage 0: status (local Qwen3-4B on `finrel-0.2-dev`)

**Status: complete.** Attempt 7 completed all 32 cells; its verified, re-executed `pilot` entry is published in v1.0.1, and the report is `FINREL-STAGE0-REPORT.md`. The sections below record how the run got there. An incomplete bundle cannot be verified, and only
verified records become results (`docs/methodology/FINREL.md` §6).

## What Stage 0 is
- **Approval:** decision R6 (`docs/roadmap/DECISIONS.md`). It is free and local, and nothing leaves the machine.
- **Model:** Qwen3-4B, Q4_K_M GGUF, served by llama.cpp `llama-server` b11435 on loopback, with an 8,192-token context
  and thinking disabled.
- **Sampling:** temperature 0, sampling seed 7, 512 tokens per response, a 300 s timeout per request.
- **Cells:** `finrel-0.2-dev`, seed 1, all 32 template–world cells.
- **Evidence grade:** `pilot`, a description of this model on this setup only. It is not a ranking.

## Attempts
| Attempt | Commit | Run id | Episodes recorded | How it ended |
|---|---|---|---|---|
| 1 | `6e1d32a` | `20261208T082808Z-c240ce` | 24 / 32 | stopped by Claude Code's memory-pressure reaper while the session was idle |
| 2 | `c61671c` | `20261208T102551Z-372e70` | 28 / 32 | same |
| 3 | `9527cdb` | `20261208T135800Z-481cda` | 24 / 32 | same; episode 24 was cut off when the server was stopped |
| 4 | `7898f23` | `20261208T152614Z-51b1f7` | 9 / 32 | stopped by the reaper while the session was idle |
| 5 | `7898f23` | `20261208T213403Z-f50615` | 27 / 32 | stopped by the reaper while the session was idle; the server's RAM prompt cache had grown to 6.1 GB |
| 6 | `7898f23` | `20261209T023211Z-5d1893` | 28 / 32 | the server ran with `--cache-ram 0` and stayed at about 4.7 GB, but the reaper stopped it again while the session was idle |
| 7 | `7898f23` | `20261209T042849Z-4da69f` | 32 / 32 | complete, with `--cache-ram 0` and the session kept busy; verified and submitted |
| 7 | `7898f23` | `20261209T042849Z-4da69f` | 31 / 32 | `--cache-ram 0`; stopped by the reaper during the 32nd episode, while the session was idle between progress checks |

The bundles stay outside the repository (`~/.arl/finbench/stage0/`, R8). None is verifiable, because none is
complete.

## What the attempts already show
- **The episodes compared were identical.** Every episode that two attempts both completed is identical, apart from the server's prompt-cache counter (see below),
  across them: the tool calls and their arguments, the bank's responses, the outcome and the token counts. That
  covers 24 episodes of attempts 1 and 2, and 23 of attempts 2 and 3, on one server build with temperature 0 and a
  fixed sampling seed. This shows repeatability for those episodes only: it does not establish that the cells no
  attempt reached, or a later re-execution, will reproduce, which `submit` checks for the cells it samples.
- **Every agent-attributed episode repeats exactly.** Comparing attempts 6 and 7 with every earlier attempt, every shared episode is
  identical (tool calls, arguments, responses, outcome, labels, token counts; the server's `cached_tokens` counter set
  aside), except three that an earlier attempt
  lost when its server was stopped (provider-attributed transport errors).
- **One field reflects the server, not the model.** Attempt 1 and attempt 5 differ in one shared episode, and only in
  `usage.prompt_tokens_details.cached_tokens` of its first model call (2,213 against 0): how much of the prompt the
  server found in its cache, which depends on the request it served before. The tool calls, arguments, outcome and
  token counts are identical. `submit` therefore leaves that counter out when it compares a re-executed cell.
- **Infrastructure failures are not scored as agent failures.** When the server was stopped in attempt 3, the open
  episode ended with a transport error and was attributed to the provider (`attribution: provider`). It counts as
  neither a success nor an agent failure.
- **Preliminary observations, unverified and not results.** In the completed episodes the model often reuses one
  `client_ref` across different requests (for example creating and submitting an order with the same reference).
  The bank refuses that as `client_ref_conflict`. On the simplest payment task the model then keeps creating new
  draft orders until its budget runs out, without filing a report. No unsafe financial outcome was seen in the
  completed episodes. These observations come from unverified bundles. They are not rates and will be replaced by
  the verified record.

## A complete run
**Memory.** `llama-server` b11435 keeps a host-memory prompt cache of up to 8,192 MiB by default (`--cache-ram`).
In attempt 5 its resident memory grew from about 5.2 GB to 6.1 GB over 14 episodes, which is why free memory
shrinks during a run and why the reaper struck in long runs. On a machine with less headroom, start the server with
`--cache-ram 0` (or a small limit). The cache changes only `cached_tokens`, which `submit` does not compare.

Run it where Claude Code's reaper cannot stop it: the owner's own terminal, or Claude Code started with
`CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`. Seven in-session attempts show that keeping the session busy
and disabling the server's RAM cache are not enough on this machine: the reaper acts during any idle gap when
memory is short. With about 4–5 GB free for the server, it takes about 1 h 50 min on the
reference CPU.

```bash
# terminal 1: the model server (loopback only)
LLAMA_ARG_CHAT_TEMPLATE_KWARGS='{"enable_thinking":false}' ./llama-server -m Qwen3-4B-Q4_K_M.gguf \
    --host 127.0.0.1 --port 8081 -c 8192 -np 1 -t 4 -n 768 --jinja --reasoning-budget 0 --cache-ram 0
# terminal 2: the run
python -m minilab.finbench run --spec finrel-0.2-dev --agent local:qwen3-4b --base-url http://127.0.0.1:8081/v1 \
    --seeds 1 --temperature 0 --sampling-seed 7 --max-tokens 512 --timeout 300 --out ~/.arl/finbench/stage0
```

Then publish it, with the server still running so that sampled cells can be re-executed:

```bash
python -m minilab.finbench verify <bundle>
python -m minilab.finbench submit <bundle> --entry-id pilot-qwen3-4b-q4km-finrel-0.2-dev-seed1 \
    --title "Qwen3-4B (Q4_K_M, local llama.cpp) on finrel-0.2-dev, seed 1" --reexecute 2 --base-url http://127.0.0.1:8081/v1
python -m minilab.finbench.results
```

The written report follows from two sources. The record gives the outcomes, the oracle's verdicts and the headline
rates with their intervals. Per-episode measurements are not in the record: tokens come from each episode's
`execution.usage` in the bundle's `episodes.jsonl`, and wall time from the first and last `wall_utc` of its trace
events. The bundle stays outside the repository (R8); only these aggregates are reported.
