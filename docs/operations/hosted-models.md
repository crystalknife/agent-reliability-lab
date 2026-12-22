# Running FinRel against hosted (paid) models

The operator checklist. The full reference (architecture, error handling, open items) is
[`HOSTED_RUNNER.md`](HOSTED_RUNNER.md).

Hosted runs bill a provider account. Nothing is sent until you pass `--approve-paid-run` and a `--budget-usd` cap,
and every request reserves its worst-case cost against that cap before it is sent.

## 1. Profiles

Copy `docs/operations/hosted-profiles.example.json` to `~/.arl/finbench/profiles.json` (or pass `--profiles`).
Each profile names the provider, the model id, the output cap and the **prices you checked, with the date and the
source**. Re-check prices and model ids against the provider's pricing page before any paid run; the runner refuses a
profile without them. Keys are never stored in the file: `credential_ref` is an environment-variable reference
(`env:OPENROUTER_API_KEY` by default for OpenRouter).

Providers: `openrouter` (one key reaches every model in the example), `openai`, `anthropic` (native Messages API,
thinking blocks replayed verbatim), `gemini`, `deepseek`. Server-side model fallbacks are refused: a run must be
answered by the model it names.

```powershell
python -m minilab.finbench profiles            # validates the file and lists the profiles
```

## 2. Estimate first (free, no key needed)

```powershell
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:or-deepseek-v4-pro --seeds 1 --dry-run
```

Prints low / expected / worst-case USD from a replay of the reference policy. Nothing is sent or written.

## 3. Check the key (about $0.001)

```powershell
$env:OPENROUTER_API_KEY = Read-Host -MaskInput "key"   # PowerShell 7; the key stays in this session only
python -m minilab.finbench probe or-deepseek-v4-pro --approve-paid-run
```

One tiny tool-call request. It confirms the key, the model id and tool calling, and prints `served_model`: the model
the provider says answered.

## 4. Paid run

```powershell
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:or-deepseek-v4-pro --seeds 1 `
    --budget-usd 5 --approve-paid-run
```

- `--max-usd-per-episode` caps one episode: an episode that reaches it ends, is recorded as excluded (`budget_stop`,
  not the agent's failure), and the run goes on. `--pilot-ledger` with `--pilot-budget-usd` caps several runs together.
- If the provider answers with a different model than the profile names, that answer is not used and the episode is
  recorded as excluded (`model_mismatch`). Dated snapshots (`gpt-x` answered by `gpt-x-2026-01-31`) pass; if a router
  or alias reports another name for the same model, list it in the profile's `accepted_served_models` (check it with
  `probe` first).
- After 5 failed requests in a row (in a team: of one desk) the run stops as `stopped:provider_errors`, unfinished, and can
  be resumed. A refused key or account (HTTP 401 or 402, and 403 except from OpenRouter) stops it at the first request.
- Anthropic profiles must set `effort`. A cache-write price left out is charged at 1.25x the input price.
- On a budget stop the bundle is left without `summary.json`, so it can be continued with a larger budget:
  `python -m minilab.finbench resume <run_dir> --budget-usd 20 --approve-paid-run`.
  A run capped by a pilot ledger resumes with both pilot flags, the same ledger and a pilot budget (keep the current
  one, or raise it if the pilot cap is what ran out):
  `python -m minilab.finbench resume <run_dir> --budget-usd 20 --pilot-ledger <same path> --pilot-budget-usd 50 --approve-paid-run`.
  A run started with `--max-usd-per-episode` keeps that cap on resume: leave the flag out (the recorded cap is
  restored) or give the same value; a different cap is refused.
- All three steps use the same profile, so one key (`OPENROUTER_API_KEY`) is enough; another provider's profile needs
  its own key (section 1) and its own `probe` first.
- The bundle gains `spend.jsonl` (every reservation and settlement) and `transcripts/` (gzip, one line per attempt,
  credentials redacted).

## What hosted results mean

Hosted runs verify like local ones, but carry their own claims notice: the provider's model can change behind the
same id, so they are pilot evidence, not reproducible results. `submit` refuses to re-execute them; publish with
`--reexecute 0` (verified, not reproduced).

Thinking models need a large output cap (8k-16k in the example profiles); the local default of 512 tokens truncates
them.
