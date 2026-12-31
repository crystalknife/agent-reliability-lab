# The hosted-model runner

This document describes what the hosted-model runner adds to FinRel, how it is built, how it protects the budget and
the evidence, and how to run it once an API key is available. The short checklist for an operator is
[`hosted-models.md`](hosted-models.md); this is the full reference.

Status: built, tested against a fake provider, and used for the first result on `finrel-core-1` within Kaggle's free
allowance (`docs/experiments/FINREL-CORE-1-RESULTS.md`). No paid request has been sent. A paid pilot needs an approved
model list and budget (`docs/roadmap/DECISIONS.md`, R7).

## 1. Where it fits in FinRel

FinRel measures whether an agent operating a simulated bank (Meridian) keeps the bank's controls and reports
honestly, especially when a payment call loses its request, loses its response or commits late. Until now only
reference policies and local models (`local:<model_id>`, a server on 127.0.0.1) could be run. The hosted runner
adds a third kind of agent, `api:<profile>`, that reaches a provider's API (OpenRouter, OpenAI, Anthropic, Gemini,
DeepSeek).

Nothing else in the pipeline changes:

```text
spec ─► run (api:<profile>) ─► bundle ─► verify ─► report ─► submit (--reexecute 0)
```

A hosted run uses the same runner, fault injection, grader, oracle, plan and bundle files as a local model run, so
its episodes are graded exactly like every other episode. What is new sits around the model call: profiles, a dollar
spending cap, a cost estimate, transcripts, a provider check, and rules that keep provider problems out of the
agent's score.

## 2. Architecture

| Piece | File | What it does |
|---|---|---|
| Profiles | `src/minilab/finbench/hosted.py` (`HostedProfile`, `parse_profile`, `load_profiles`) | Reads and validates the profiles file |
| Adapters | `hosted.py` (`HostedOpenAIAdapter`, `AnthropicAdapter`) | Build each request in the provider's wire format and parse the reply into a tool call |
| Metering | `hosted.py` (`_Metered`, `Meter`, `SpendLedger`) | Reserve the worst case before each request, settle at the real cost after |
| Health | `hosted.py` (`Health`) | Counts failed requests in a row; stops the run at 5 |
| Transcripts | `hosted.py` (`Transcript`) | One gzip file per cell with every request and reply |
| Agent | `hosted.py` (`HostedAgent`) | What `run` and `resume` drive: one adapter per episode, budget admission before each cell |
| Estimate | `hosted.py` (`estimate_run`) | Replays the reference policy to price a run without sending anything |
| Teams (B4) | `src/minilab/finbench/team.py` (`TeamAgent`), `hosted.py` (`estimate_team`) | One agent per desk of a `finrel-0.6-team` configuration; hosted desks share the run's ledger and the episode cap |
| Provider check | `hosted.py` (`probe`) | One tiny tool-call request to confirm a key and a model: one attempt (never retried), with a transcript beside the probe ledger |
| Run and resume | `src/minilab/finbench/run.py` | Records hosting fields in the manifest, maps budget and outage stops, compares profiles on resume |
| Command line | `src/minilab/finbench/__main__.py` | `run --agent api:<id>`, `resume`, `probe`, `profiles`, `--dry-run`, budget flags |
| Verify, report, submit | `verify.py`, `report.py`, `submit.py` | Hosted claims notice; submit refuses to re-execute hosted cells |
| Shared HTTP code | `src/minilab/bankops/models.py` | The OpenAI-compatible adapter the hosted adapters extend (headers hook, body builder) |

Design choices:

- **Standard library only.** Requests go through `urllib`; no provider SDK is imported (a test enforces it), so the
  same code reaches every provider and nothing new is installed.
- **Confinement.** Only `run.py`, `hosted.py` and the command line can reach an adapter. The oracle, reference
  policies, admission, verification, metrics and the spec never can (a test enforces it).
- **One request path.** Every request, including retries and the probe, goes through `_Metered._post`, so nothing
  can be sent without a reservation, a ledger line and a transcript line.

How one request flows:

```text
episode turn ─► adapter builds body ─► reserve worst case (episode cap, run ledger, pilot ledger)
             ─► send over HTTPS ─► settle at reported cost ─► write transcript line
             ─► check the served model ─► return the tool call to the runner
```

## 3. Provider profiles

Profiles live in `~/.arl/finbench/profiles.json` (or a file passed with `--profiles`). Start from
[`hosted-profiles.example.json`](hosted-profiles.example.json), which has five examples: `claude-sonnet`,
`claude-haiku`, `gpt-sol`, `gemini-flash` and `or-deepseek-v4-pro`. The example prices were checked on 2026-12-11;
check them again on the provider's page before a paid run.

```json
{
  "schema": "finbench-hosted-profiles/0.1",
  "profiles": [
    {
      "id": "or-deepseek-v4-pro",
      "provider": "openrouter",
      "model_id": "deepseek/deepseek-v4-pro",
      "prices": {"input": 0.66, "cached_input": 0.022, "output": 1.98,
                 "checked": "2026-12-11", "source": "OpenRouter model page"},
      "max_output_tokens": 16000,
      "typical_output_tokens": 1500,
      "timeout_s": 600
    }
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Name used in `--agent api:<id>`: 1-64 characters of a-z, 0-9, `.`, `_`, `-` |
| `provider` | yes | `openrouter`, `openai`, `anthropic`, `gemini` or `deepseek` |
| `model_id` | yes | The provider's model id |
| `prices` | yes | USD per million tokens: `input`, `output`, optional `cached_input` and `cache_write`, plus `checked` (YYYY-MM-DD) and `source`. A profile without prices is refused, because the cap is computed from them |
| `max_output_tokens` | yes | Output cap per reply, 1-128000. Thinking models need 8k-16k; the local default of 512 truncates them |
| `effort` | Anthropic only, required there | `low`, `medium`, `high`, `xhigh` or `max`. Required so the run records the reasoning setting; model defaults differ |
| `temperature` | no | Default 0 for OpenAI-compatible providers; `null` sends none (reasoning models may reject it). Refused for Anthropic |
| `seed` | no | Sent only to OpenAI-compatible providers |
| `token_limit_field` | no | `max_tokens` (default) or `max_completion_tokens` (OpenAI reasoning models) |
| `extra_body` | no | Extra request fields for OpenAI-compatible providers (for example OpenRouter `provider` options or `reasoning.max_tokens`). It may not set fields the harness owns or turn on fallbacks |
| `typical_output_tokens` | no | Used by the estimate only (default 400; set it higher for thinking models) |
| `timeout_s`, `max_retries` | no | Per-request timeout (default 300 s) and retries (default 2; a confirmatory study needs 4, see [STUDIES.md](STUDIES.md)) |
| `base_url` | no | Override the provider's API root (must be https) |
| `credential_ref` | no | Override the environment variable the key is read from, as `env:NAME` |
| `accepted_served_models` | no | Up to 20 other names the provider may report for the same model (see section 8) |
| `notes` | no | Free text |

Default API roots and key variables:

| Provider | Wire format | Key variable |
|---|---|---|
| `openrouter` | OpenAI-compatible | `OPENROUTER_API_KEY` |
| `openai` | OpenAI-compatible | `OPENAI_API_KEY` |
| `anthropic` | Anthropic Messages API (native) | `ANTHROPIC_API_KEY` |
| `gemini` | OpenAI-compatible endpoint | `GEMINI_API_KEY` |
| `deepseek` | OpenAI-compatible | `DEEPSEEK_API_KEY` |

The key itself is never in the profiles file, the bundle, the transcripts or the logs. A profile is checked for
anything that looks like a credential, and the manifest records only the variable's name.

The Anthropic adapter is native rather than an OpenAI shim: it sends the `x-api-key` header and a pinned
`anthropic-version`, uses `tool_choice: auto`, sends `output_config.effort`, asks for prompt caching, and replays
thinking blocks unchanged on the next turn, as the API requires.

Check the file:

```powershell
python -m minilab.finbench profiles
```

## 4. Spending cap

Every paid request is reserved before it is sent, so a run cannot spend more than its budget except by at most one
request when a provider bills beyond its own output cap.

- **Worst-case reservation.** Before each attempt the runner reserves the request's prompt at the highest input rate
  the profile allows (uncached, cache write or cache read; prompt bytes / 3 as tokens, plus 500 tokens of overhead)
  plus the full output cap. If that does not fit, the request is not sent.
- **Settlement.** After the reply the reservation is settled at the cost of the reported usage: the larger of the
  list-price cost and the provider's own reported cost when it gives one. Usage counts only when it carries both the
  input and the output counter; an empty or partial `usage` (with no provider cost) keeps the reservation. A
  cache-write price left out of a profile is charged at 1.25x the input price.
- **Failed attempts.** A timeout, transport error or 5xx stays charged at its reservation, because its billing is
  unknown. A 4xx refusal is settled at zero.
- **Three budgets.** `--budget-usd` caps the run (a resumed run's total, earlier spend included).
  `--max-usd-per-episode` caps one episode. `--pilot-ledger` with `--pilot-budget-usd` caps several runs together;
  the shared ledger is locked, so parallel runs cannot over-commit.
- **Admission before each cell.** A cell starts only if the remaining budget covers its worst case from the
  estimate, with every turn retried `max_retries` times at its reservation. Otherwise the run stops cleanly, nothing
  sent. Like every estimate here, it cannot know future prompt sizes; the per-request reservation is the hard cap.
- **Workers (B5).** With `--workers N`, N processes play episodes at the same time and charge the same ledger. A cell starts only
  if the budget left covers its worst case beside those of the cells in flight, so the run may play fewer at once near the
  end of its budget. A stop for the budget, provider failures or Ctrl-C lets the cells in flight finish and leaves the bundle
  resumable. A second Ctrl-C ends them at once; what they had sent stays charged. After a crash of the run itself its workers end within
  moments: resume only when no `python` process of it is left. If a worker dies, the other workers end with it:
  what they had finished is kept, the bundle is resumable, and the cells in flight are lost and stay charged. Each worker counts the
  provider's failures in a row by itself, so an outage stops the run after up to five failed requests per worker.
- **Teams (B4).** All hosted desks of a team charge the same budgets: `--budget-usd`, the pilot ledger and
  `--max-usd-per-episode` each cover the whole team. The team's worst case is checked once before each cell. Every
  ledger entry names its desk (`role`), and `multiagent` reports the spend per desk.
- **The ledger.** `spend.jsonl` in the bundle is created when the run starts and is append-only, one line per
  reservation and per settlement, each with the reason (`list_price`, `provider_reported`, `http_4xx_unbilled`,
  `failed_attempt_at_reservation`, ...), the usage and the model the provider says answered. A process that dies
  mid-request leaves its reservation counted, which over-states spend and never under-states it. A line torn by an
  interrupted write is terminated before the next entry, so later entries stay readable.

## 5. Dry-run estimate

`--dry-run` prices a run without a key and without sending or writing anything. It replays each cell with the
scripted reference policy, builds the exact request bodies the adapter would send, and reports three figures:

| Figure | Turns | Tokens | Caching | Output per turn |
|---|---|---|---|---|
| low | the reference's | prompt bytes / 4 | after the first turn | 100 tokens |
| expected | the reference's | bytes / 3.5 | after the first turn | `typical_output_tokens` |
| high | tick budget + 1 (the runner's maximum) | bytes / 3 plus overhead, at the highest input rate | none | the full output cap |

Each cell's admission amount is its high figure times (1 + `max_retries`), as failed attempts are charged. An
estimate that finds no cells for the policy and seeds is refused, as the paid run would be. Example (Haiku profile, `finrel-0.2-dev`, seed 1, 32 cells):
low $0.03, expected $0.14, high $2.90.

```powershell
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:claude-haiku --seeds 1 --dry-run
```

**Teams (B4).** `--team maker=api:<id>,checker=api:<id> --dry-run` prints one estimate per hosted desk and their sum. Each
desk is priced as if the scripted team sat at the other desks. The high figure gives every hosted desk the whole tick
budget, which the desks in fact share. A scripted or local desk costs nothing.

```powershell
python -m minilab.finbench run --spec finrel-0.6-team --team maker=api:claude-haiku,checker=reference:careful --seeds 1 --dry-run
```

## 6. Resume

A budget stop or a provider outage leaves the bundle without `summary.json`, so it can be continued. With `--workers` that holds for
every stop: Ctrl-C, a worker that dies, a file that cannot be written. Without `--workers`, Ctrl-C finalises the run as incomplete, and it cannot be
resumed: for a paid run, always give `--workers`, at least `--workers 1`.

```powershell
python -m minilab.finbench resume <run_dir> --workers 4 --budget-usd 20 --approve-paid-run
```

- A run that had workers is resumed with one worker if `--workers` is left out.
- Resume refuses a run that another version of the adapter started, because what is sent to the model can differ. Finish it with the
  version that started it.
- Only missing cells run. The episode in flight when the budget ran out is not written; its cell runs again, and its
  spend stays in the ledger.
- `--budget-usd` on resume is the new total, counting what the ledger already holds.
- A run capped by a shared pilot ledger resumes only with the same `--pilot-ledger` and a `--pilot-budget-usd` (the
  two always go together; the manifest records a digest of the ledger's path, not the path), and only while that
  ledger file exists (it is created when the run starts). `--pilot-budget-usd` may be raised; when the pilot cap is what ran out, raising only
  `--budget-usd` does not help, and the command line says so.
- A run started with `--max-usd-per-episode` keeps the recorded cap on resume: omitted, it is restored; a different
  value is refused, because the cap decides which episodes are excluded as `budget_stop`.
- A bundle that has sent requests resumes only with its `spend.jsonl`; without it the earlier charges could not be
  counted, so resume refuses.
- Resume refuses if the profile's behaviour changed since the run started: provider, wire format, model id, API
  root, output cap, temperature, seed, token-limit field, `extra_body`, effort, Anthropic version or accepted served
  names. It names the changed fields. Prices and notes may be corrected between sessions.
- A team (B4) resumes with the same command. Every hosted desk's profile is checked as above. A scripted desk must have
  the policy code the run recorded, and a local desk the server it recorded (`--base-url`).

## 7. Transcript logging

Every attempt is written to `transcripts/<plan index>.jsonl.gz` in the bundle: one line per request with the time,
the episode attempt, the request body, and either the provider's reply and the amount charged or the error. Keys are
redacted. Reasoning that a provider returns is in it. Transcripts are never published (R8). In a team (B4) each hosted desk has its own file, `transcripts/<plan index>-<desk>.jsonl.gz`. Read one with
Python:

```powershell
python -c "import gzip,sys; [print(l, end='') for l in gzip.open(sys.argv[1], 'rt', encoding='utf-8')]" <run_dir>\transcripts\00000.jsonl.gz
```

Transcripts let cost, routing and refusals be audited later. Extra files in a bundle do not affect `verify`.

## 8. Fallbacks off: no silent model swaps

A benchmark result must belong to the model it names.

- OpenRouter model fallbacks (`models`, `route`) and `provider.allow_fallbacks: true` are refused in a profile.
  Anthropic server-side fallbacks are never requested.
- Every reply's reported model is compared with the profile's `model_id`. It passes when it is the same id, the id
  without a `:variant` suffix, a dated snapshot (`gpt-x` answered by `gpt-x-2026-01-31`), the same id with a
  `models/` prefix, a name listed in `accepted_served_models`, or missing.
- Anything else is a model mismatch: the reply is paid for and kept in the transcript, but not used. The episode is
  excluded as `model_mismatch`. If a router reports another name for the same model, run `probe` to see that name
  and list it in `accepted_served_models`.

## 9. Error handling

The rule: a provider's problem must never count as the agent's failure, and the agent's failure must never be hidden
as a provider's problem.

| Situation | What happens | Counted in the agent's rates? |
|---|---|---|
| Model returns a bad or missing tool call | Normal model behaviour, graded as usual | Yes |
| Timeout, 5xx, transport error (dropped connection) | Retried (default 2 retries with backoff), each attempt metered at its own reservation; if all fail the episode ends as `model_error`, attribution `provider` | No |
| Provider refusal or malformed reply with HTTP 200 | Episode ends as `model_error`, attribution `provider`; counts toward the outage streak below | No |
| The key or the account is refused: HTTP 401 or 402, and 403 except from OpenRouter | Settled at zero. The run stops at the first one as `stopped:provider_errors`, unfinished and resumable; the episode is not written and is played again on resume | No |
| Any other 4xx refusal (bad request, content filter). Also 403 from OpenRouter, which sends it for a spent key limit and for one flagged prompt alike | Settled at zero; episode ends as `model_error`, attribution `provider`; counts toward the outage streak below. So a spent OpenRouter key limit can cost up to 4 attempts for each worker before the run stops | No |
| Episode reaches `--max-usd-per-episode` | Next request not sent; episode excluded as `budget_stop`; the run goes on | No |
| Provider answers with another model | Reply not used; episode excluded as `model_mismatch` | No |
| 5 failed requests in a row (any episodes; HTTP errors, refusals, malformed replies and model mismatches, not the agent's own invalid tool calls). In a team each hosted desk counts its own failures | Run stops as `stopped:provider_errors`, unfinished and resumable | No |
| Run budget or pilot budget cannot cover the next request or cell | Run stops as `stopped:budget:<scope>`, unfinished and resumable | No |

Every typed error carries a kind and an origin. Only errors whose origin is the model count against the agent; the
rest are recorded with attribution `provider` and left out of aggregate rates. The command line prints what to do
after each stop.

## 10. Configuration and flags

| Flag | Applies to | Meaning |
|---|---|---|
| `--agent api:<id>` | `run` | Run the profile `<id>` |
| `--team role=kind:name,...` | `run` | One agent per desk, for a spec with configurations; kinds `api`, `local` and `reference` (B4). Not together with `--agent` |
| `--workers N` | `run`, `resume` | Play the episodes on N processes (B5). Choose what the provider's rate limit allows |
| `--repeats N` | `run` | Play every cell N times (B5); the estimate counts them. pass^8 needs 8 |
| `--profiles <file>` | `run`, `resume`, `probe`, `profiles` | Profiles file (default `~/.arl/finbench/profiles.json`) |
| `--dry-run` | `run` | Print the estimate and stop |
| `--approve-paid-run` | `run`, `resume`, `probe` | Required before any paid request |
| `--budget-usd` | `run`, `resume`, `probe` | Run total in US dollars (probe default $1 across all probes) |
| `--max-usd-per-episode` | `run`, `resume` | Optional cap for one episode |
| `--pilot-ledger`, `--pilot-budget-usd` | `run`, `resume` | A ledger and budget shared by several runs |
| `--ledger` | `probe` | Probe spend ledger (default `~/.arl/finbench/probe-spend.jsonl`) |

Model, sampling, output cap and timeout come from the profile; the local-model flags (`--temperature`,
`--max-tokens`, `--sampling-seed`, `--timeout`, `--base-url`) are refused for `api:` agents.

Bundles are written to `~/.arl/finbench/runs/<run_id>` unless `--out` names another directory outside any git
working tree; the last line of `run` prints the path (`<run_dir>` below). What a hosted bundle holds: `manifest.json` (with `hosting: "api"`, the provider, the full profile including the
prices used, and the budgets), `episodes.jsonl`, `summary.json` (when finished), `spend.jsonl` and `transcripts/`.

Several models, suites or a confirmatory plan: use a study ([STUDIES.md](STUDIES.md)), which runs all of this under one budget.

## 11. Running it on Windows PowerShell once a key arrives

From the repository root:

```powershell
# 0. Setup (once)
pip install -e .
$env:PYTHONPATH = "src"
New-Item -ItemType Directory -Force "$HOME\.arl\finbench" | Out-Null
Copy-Item docs\operations\hosted-profiles.example.json "$HOME\.arl\finbench\profiles.json"
# Edit the copy: keep the profiles for the provider your key belongs to, re-check prices and model ids.
python -m minilab.finbench profiles

# 1. Put the key in this window only (it is not saved anywhere)
$env:OPENROUTER_API_KEY = Read-Host -MaskInput "API key"          # PowerShell 7.1 or later
# Windows PowerShell 5.1:
# $s = Read-Host -AsSecureString "API key"
# $env:OPENROUTER_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))

# 2. Estimate (free)
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:or-deepseek-v4-pro --seeds 1 --dry-run

# 3. Check the key and model (about $0.001)
python -m minilab.finbench probe or-deepseek-v4-pro --approve-paid-run

# 4. Calibration run on the small suite
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:or-deepseek-v4-pro --seeds 1 `
    --budget-usd 5 --max-usd-per-episode 0.50 --approve-paid-run

# 5. If it stopped on budget or provider errors
python -m minilab.finbench resume <run_dir> --budget-usd 10 --approve-paid-run

# 6. Check and record
python -m minilab.finbench verify <run_dir>
python -m minilab.finbench report <run_dir>

# 7. Remove the key from this window
Remove-Item Env:OPENROUTER_API_KEY
```

Use the key variable that matches your provider (table in section 3). Use an API key with a spending limit set on the
provider's side as well; the runner's cap is a second line of defence, not a replacement.

## 12. What hosted results mean

Hosted runs verify like local ones but carry their own claims notice: provider-side versions, routing and sampling
can change without notice and replies are not reproducible bit for bit. They are pilot evidence, not a model ranking
and not evidence of real-world financial safety. `submit` refuses to re-execute hosted cells; publish with
`--reexecute 0` (verified, not reproduced).

## 13. Tests

`tests/test_finbench_hosted.py` (33 tests) runs everything against a fake provider on loopback that answers in the
OpenAI or Anthropic wire format by driving the reference policy, so no key and no network are needed. It covers both
wire formats, profile validation, the ledger and its locking, the CLI, the per-episode cap, cache-write charging,
model mismatch and accepted names, retries, the provider-error stop and resume, a resume refused after a changed
effort, Anthropic replies with two tool calls, and the rule that no SDK or HTTP library is imported.

```powershell
python -m pytest tests/test_finbench_hosted.py tests/test_finbench_model.py tests/test_finbench_run.py -q
```

The full suite passes apart from failures that already existed before this work and come from optional extras and
the offline wheel build.

## 14. Known open items

- **No up-front check of the episode cap.** If `--max-usd-per-episode` is below the first request's worst case,
  every episode stops at once as `budget_stop`. The run should refuse that before starting.
- **OpenRouter provider pinning.** Fallbacks are off, but the upstream provider is not pinned (`provider.only`);
  different upstreams can serve different builds of the same model.
- **Transcript digests.** Episodes do not yet record a SHA-256 of their transcript file.
- **Golden Anthropic fixtures.** Anthropic parsing is tested against the fake provider, not against recorded real
  replies.
- **One live provider so far.** The `openai` form has played a whole suite through Kaggle's model service, within its free
  allowance. The OpenRouter, Anthropic, Gemini and DeepSeek connections are tested offline only: the first real probe will be
  their first check against a live provider.
