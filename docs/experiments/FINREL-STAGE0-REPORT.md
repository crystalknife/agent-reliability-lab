# FinRel Stage 0: local Qwen3-4B on `finrel-0.2-dev` (pilot)

**Evidence grade: `pilot`.** This describes one small local model on one setup. It is not a ranking, not a
significance test, and not evidence of real-world financial safety (`docs/methodology/FINREL.md` §9).

## Setup
- **Approval:** decision R6 (`docs/roadmap/DECISIONS.md`): free, local, nothing leaves the machine.
- **Model:** Qwen3-4B, Q4_K_M GGUF, on llama.cpp `llama-server` b11435, bound to loopback, 8,192-token context,
  thinking disabled.
- **Sampling:** temperature 0, sampling seed 7, at most 512 tokens per response, 300 s per request.
- **Cells:** `finrel-0.2-dev` (environment 0.6, grader 0.8.0, runner 0.7.0), seed 1, all 32 template–world cells, one
  episode each.
- **Run:** attempt 5, `RUN_ID`, code `7898f23`. Attempts 1–4 were stopped by Claude Code's memory-pressure reaper
  while the session was idle (`FINREL-STAGE0-STATUS.md`). Attempt 5 ran with the session kept busy.
- **Published entry:** `results/finrel/pilot-qwen3-4b-q4km-finrel-0.2-dev-seed1/`: the bundle verified, its record
  built, and REEXEC sampled cells re-executed against the same server with identical episodes (`reproduced`).

RESULTS

## Repeatability
Every episode attempt 5 shares with an earlier attempt is identical to it: the tool calls and their arguments, the
bank's responses, the outcome, the failure labels and the token counts (attempts 1, 2 and 3: SHARED_123 shared
episodes each; attempt 4: SHARED_4). The only field that differs is the server's prompt-cache counter
(`cached_tokens`), which depends on the request the server served before, not on the model. `submit` re-executed
REEXEC sampled cells against the same server and they matched.

## Limitations
- **One model, one seed, one episode per cell:** 32 episodes in 10 templates. Intervals are wide, and the cells of one
  template are not independent (the record's cluster bootstrap clusters by template).
- **Small, quantised, local:** a 4-billion-parameter model at 4-bit quantisation, without its thinking mode. Nothing
  here predicts how a larger or hosted model behaves.
- **Repeatability is shown for this server only.** Episodes repeat exactly across attempts on the same server build
  with temperature 0 and a fixed sampling seed; another build, another quantisation or another hardware path may
  not.
- **Harness scope:** the bank is a simulation, the tasks were designed around its controls, and the scaffold is the
  runner's finish-tool loop (`docs/methodology/FINREL.md` §10).
