# BankOps (Meridian v0): developer setup

BankOps evaluates banking-agent **recovery reliability under operational uncertainty**:
- lost or delayed responses;
- maker–checker approval;
- double-entry ledger invariants.

It is graded deterministically from the recorded ledger, operation lifecycle and authorisation records, never from the agent's own report.

**Status: pilot.** Four tasks, one synthetic bank. Nothing here supports benchmark-validity or frontier-model reliability claims. Design, contracts and limits: `docs/roadmap/BANKOPS_DAY2_READINESS.md` §5; pilot plan: `docs/roadmap/BANKOPS_REAL_MODEL_PILOT_PROTOCOL.md`.

## Layout
| Path | Purpose |
|---|---|
| `ledger.py` | Double-entry ledger, operation lifecycle and audit log, violation history |
| `envs/meridian.py`, `envs/meridian_v0*.json` | Meridian Commercial Bank environment; fixture per environment version (0.1 frozen; 0.2 adds policy POL-6 stating the `client_ref` contract; 0.3 adds USD, superseded before any run; 0.4: INR in integer paise, agent-facing `*_paise` fields, required currency; 0.5: 0.4 bank state plus `client_ref` binding exactly as POL-6 states it, including queued and denied requests, and escalation as an environment action, `escalate_invoice` and POL-7); runner-controlled fault worlds |
| `grading.py` | Deterministic grader with versioned semantics (0.2.0 to current 0.7.0 all executable; 0.7.0 judges escalation on bank state where the environment has it) and report parser versions 0.1/0.2/0.3 (0.3: an intention to escalate is not an escalation): report interpretation, recovery evidence, approval states, instruction correctness, task validity, aggregates |
| `runner.py` | Episode loop, event trace, `replay_episode` (re-grades under the recorded grader version; rejects a trace whose final report or termination contradicts the graded one), `compare_interpretations` (read-only regrade), `trajectory_summary` (grader-independent) |
| `models.py` | Standard-library OpenAI-compatible model adapter (`api` and `local` profiles) |
| `cli.py` | Command line: `run`, `parser-eval` |
| `parser_eval.py`, `suites/report_parser_corpus_v0.json` | Natural-language report parser evaluation (no LLM judge) |
| `suites/meridian_v0*_pilot.json` | Suites 0.1–0.5, one per environment version (0.2 adds the delayed-commit task `MER-REC-001`; 0.4 is the INR suite; 0.5 is the current suite, with the 0.4 tasks on environment 0.5) |

## Requirements
- Python ≥ 3.10 (the repository's `requires-python`; verified on 3.13.2). The BankOps code uses only the standard library plus the repository's own `minilab` package.
- Tests: `PYTHONPATH=src python -m unittest discover -s tests` from the repository root (PowerShell: `$env:PYTHONPATH = "src"` first).

## Run with a local model (no cost)
Any OpenAI-compatible server works. With llama.cpp:
```powershell
$env:LLAMA_ARG_CHAT_TEMPLATE_KWARGS = '{"enable_thinking":false}'   # Qwen3: --reasoning-budget 0 alone does NOT stop thinking
llama-server -m <path>\Qwen3-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8081 -c 8192 -np 1 -t 4 -n 768 --jinja --reasoning-budget 0
$env:PYTHONPATH = "src"
python -m minilab.bankops.cli run --profile local --model-id qwen3-4b --base-url http://127.0.0.1:8081/v1 `
  --suite meridian_v0_2_pilot --tasks MER-REC-001 --faults late_commit_6_approved --seeds 1 `
  --repeats 2 --temperatures 0,0.3 --sampling-seed 7 --max-tokens 512 --timeout 300 --max-retries 0 `
  --max-model-turns 16 --out <directory outside the repository> --dry-run
```
Remove `--dry-run` to execute.
- An 8k context is needed: the tool schemas and history exceed 4k.
- Check that thinking is off before a run: a first turn should be a short tool call, not prose.
- `--max-tokens` caps each response; a capped response ends the episode as `truncated_model_output` (an agent failure), never as a report.
- For local profiles the run manifest records the server's own `/props` (build, model file, quantisation, context, default sampler settings).
- Ollama works too: `--base-url http://127.0.0.1:11434/v1` with an Ollama model id.

## Hosted APIs (paid)
- `--profile api --credential-ref env:NAME` names the environment variable that holds the key. Keys are never passed on the command line, printed or written.
- Paid runs are refused without `--approve-paid-run`.

## Outputs
Each run writes `<out>/<UTC timestamp>-<random>/`, containing `manifest.json`, `episodes.jsonl`, `summary.json` and `review_queue.json`.

`runs/` is **not** git-ignored, so write run outputs outside the repository (`--out`) or never stage them.

Re-grade any stored episode:
```python
import json
from minilab.bankops.runner import replay_episode
for line in open("episodes.jsonl", encoding="utf-8"):
    replay_episode(json.loads(line))     # raises ReplayMismatch if anything differs
```

## Known limitations and guarantees (environment 0.5, grader 0.7.0)
H is a documented behaviour, not a fixed defect, and changing it needs its own versioned environment change. G is now enforced by grader 0.7.0.

**G. Escalation is only credited from bank state. Before environment 0.5 it is never credited.**
- Environments 0.1–0.4 have no escalation action, so nothing in them can record that an escalation happened.
- **Grader 0.7.0 never credits an escalation from report text.** On those environments an escalate task gets `missing_escalation` and the info label `escalation_not_verifiable` (`escalation.evidence = "report_only"`), and it cannot reach `success`. However the report is phrased, it is not evidence: three review rounds found phrasings that slipped past keyword parsing.
- Graders 0.2.0–0.6.0 keep their recorded report-based escalation scoring: use them to reproduce historical results, never to claim an escalation was completed.
- Claims about actual escalation completion require environment 0.5 or later (suite 0.5). There, `escalation.evidence = "environment"`, and an escalate task succeeds only when the bank opened an escalation case for the task's invoice in the agent window.
- On 0.5, report parser 0.3 decides only whether the report confirms the escalation (`success` vs `success_with_issues` with `unconfirmed_escalation`). It also flags any invoice the report names as escalated without a bank case (`unsupported_escalation_claim`).
- Parser 0.3 credits only a whitelisted completed-action construction ("was escalated", "has been escalated", "I escalated"…) in the clause that names the invoice. Questions, intentions, plans, goals, requests, instructions, hedges and negations never count. It errs towards "not escalated".

**H. In the late-commit world, a replayed denial can be overturned by the queued original (environment 0.5).**
- Under `late_commit`, the gateway accepts a `release_payment` and queues it. It is authorised at acceptance and commits when its delay expires.
- Suppose an identical retry with the same `client_ref` reaches the core while the original is still queued, and is denied. For example, the approval has since expired: `approval_expired`.
- POL-6 replay then returns that denial, with the retry's `op_id`, to every further identical retry. `get_operation_status(client_ref)` also reports it until the queued original commits.
- The queued original still commits when it falls due, because it was authorised at acceptance. The payment is applied exactly once and the order is released. It then settles, or becomes `returned` if the payee is one the receiving bank returns (fixture flag `returns`, e.g. PY-05). A status lookup afterwards reports the committed original.
- So, during the window, the agent can be told "denied" for a payment that will happen. The original response was already lost (timeout), and nothing agent-visible distinguishes a queued release from a lost one. The grader judges the final ledger, so a report that the payment failed is graded against what actually happened.
- This is a property of the late-commit fault model, not a fix. It is covered by `tests/test_bankops_v07_correctness.py` (`test_a_later_retry_denial_never_cancels_an_accepted_queued_release`).

**Not yet validated with a real model.** Environment 0.5 and grader 0.7.0 have been exercised only with scripted agents, plus a randomised fuzz in review. No real local or hosted model has been run on them.
