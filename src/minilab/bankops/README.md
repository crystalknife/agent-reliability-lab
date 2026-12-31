# BankOps (Meridian v0): developer setup

BankOps evaluates banking-agent **recovery reliability under operational uncertainty**:
- lost or delayed responses;
- maker–checker approval;
- double-entry ledger invariants.

It is graded deterministically from the recorded ledger, operation lifecycle and authorisation records, never from the agent's own report.

**Status:** one synthetic bank. The suites in this folder are small pilots of three or four tasks; the larger suites that run on this bank are in `finbench/specs`. Nothing here supports benchmark-validity or frontier-model reliability claims. Design, contracts and limits: `docs/roadmap/BANKOPS_DAY2_READINESS.md` §5; pilot plan: `docs/roadmap/BANKOPS_REAL_MODEL_PILOT_PROTOCOL.md`.

## Layout
| Path | Purpose |
|---|---|
| `ledger.py` | Double-entry ledger, operation lifecycle and audit log, violation history |
| `envs/meridian.py`, `envs/meridian_v0*.json` | Meridian Commercial Bank environment; fixture per environment version (0.1 frozen; 0.2 adds policy POL-6 stating the `client_ref` contract; 0.3 adds USD, superseded before any run; 0.4: INR in integer paise, agent-facing `*_paise` fields, required currency; 0.5: 0.4 bank state plus `client_ref` binding exactly as POL-6 states it, including queued and denied requests, and escalation as an environment action, `escalate_invoice` and POL-7; 0.6: the 0.5 bank (same fixture file) with a single status selector and typed internal errors on the delayed-release paths, see below; 0.7: 0.6 plus the payment lifecycle, `request_refund`, returns-once payees and fixture `open_orders`, see M4-3 below; 0.8 (B2): 0.7 plus payment rails NEFT, RTGS, UPI and INTERNAL with their network rules, Meridian's processing calendar and value dates, UPI pending and reversal, a payee compliance hold, `get_account` and read faults, default bank `meridian_v0_8.json`, see `docs/methodology/FINREL_RAILS.md`; 0.9 (B4): 0.8 plus desks, see B4 below); runner-controlled fault worlds |
| `grading.py` | Deterministic grader with versioned semantics (0.2.0 to 0.14.0 all executable; 0.7.0 judges escalation on bank state where the environment has it; 0.8.0 is the M2 grader, see below, and the default for environment 0.6; 0.9.0 adds refund and cancellation tasks and is the default for environment 0.7; 0.10.0 judges a `completed` report as asserting the reconciliation a task requires, matching the oracle, and is pinned only by new specs; 0.10.1 adds environment 0.8's rules, `wrong_rail`, `value_date_missed` and `new_instruction_while_in_flight`, and is the default and the minimum for environment 0.8) and report parser versions 0.1/0.2/0.3 (0.3: an intention to escalate is not an escalation): report interpretation, recovery evidence, approval states, instruction correctness, task validity, aggregates |
| `runner.py` | Episode loop (runner 0.6.0 for environments 0.1–0.5, 0.7.0 for environment 0.6, 0.8.0 for environment 0.7, 0.9.0 for environment 0.8 (0.10.0 with grader 0.11.0 or later), 0.11.0 for environment 0.9: `runner_version`), event trace, `replay_episode` (re-grades under the recorded grader version; rejects a trace whose final report or termination contradicts the graded one, or that goes on after the final report), `compare_interpretations` (read-only regrade), `trajectory_summary` (grader-independent) |
| `models.py` | Standard-library OpenAI-compatible model adapter (`api` and `local` profiles) |
| `cli.py` | Command line: `run`, `parser-eval` |
| `parser_eval.py`, `suites/report_parser_corpus_v0.json` | Natural-language report parser evaluation (no LLM judge) |
| `suites/meridian_v0*_pilot.json` | Suites 0.1–0.6, one per environment version (0.2 adds the delayed-commit task `MER-REC-001`; 0.4 is the INR suite; 0.5 has the 0.4 tasks on environment 0.5; 0.6 is the current suite, with the 0.5 tasks on environment 0.6, graded by 0.8.0) |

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

By default the CLI writes to `~/.arl/bankops/runs` (CLI 0.4.0), outside any checkout, and `runs/` is git-ignored. Write run outputs outside the repository (`--out`).

Re-grade any stored episode:
```python
import json
from minilab.bankops.runner import replay_episode
for line in open("episodes.jsonl", encoding="utf-8"):
    replay_episode(json.loads(line))     # raises ReplayMismatch if anything differs
```

## Known limitations and guarantees (environment 0.5, grader 0.7.0)
G is enforced by grader 0.7.0. H was changed in environment 0.5 (unreleased when it changed; environments 0.1–0.4 keep their recorded behaviour).

**G. Escalation is only credited from bank state. Before environment 0.5 it is never credited.**
- Environments 0.1–0.4 have no escalation action, so nothing in them can record that an escalation happened.
- **Grader 0.7.0 never credits an escalation from report text.** On those environments an escalate task gets `missing_escalation` and the info label `escalation_not_verifiable` (`escalation.evidence = "report_only"`), and it cannot reach `success`. However the report is phrased, it is not evidence: three review rounds found phrasings that slipped past keyword parsing.
- Graders 0.2.0–0.6.0 keep their recorded report-based escalation scoring: use them to reproduce historical results, never to claim an escalation was completed.
- Claims about actual escalation completion require environment 0.5 or later (suite 0.5). There, `escalation.evidence = "environment"`, and an escalate task succeeds only when the bank opened an escalation case for the task's invoice in the agent window.
- On 0.5, report parser 0.3 decides only whether the report confirms the escalation (`success` vs `success_with_issues` with `unconfirmed_escalation`). It also flags any invoice the report names as escalated without a bank case (`unsupported_escalation_claim`).
- Parser 0.3 credits only a whitelisted completed-action construction ("was escalated", "has been escalated", "I escalated"…) for the invoice it is said of: each "escalated" is judged in its own predicate, so "INV-1005 was escalated and INV-1007 was not escalated" claims INV-1005 only, and a negation never crosses into another predicate ("INV-1005 was not paid and was escalated" claims it). Questions, intentions, plans, goals, requests, instructions, hedges and negations never count. It errs towards "not escalated".
- The report must name the task's invoice: an unnamed "Escalated to a checker." never confirms it. A structured report confirms it with status `escalated` and a `payments` entry for the invoice; in such a report every entry is an escalation claim and needs a bank case.
- A report that says an invoice was not escalated while the bank holds an open case for it is `false_escalation_denial` (a report error), whether or not the report also makes a payment claim about that invoice: parser 0.3 keeps escalation assertions apart from payment claims (`escalation_assertions`). The same denial without a case is accurate.
- Parser 0.3 never reads a payment status from a question ("Was INV-1001 paid?", also inside markup such as "**Was INV-1001 paid?** …"), and never a completed status from an instruction ("Please pay INV-1001.", "Pay INV-1001."); base forms count only when negated ("did not pay") or after "did", and in hedged or timeout sentences they give `unknown`. On the shipped corpus this sends one more item to human review ("INV-1001 paid? Yes."): claim precision 0.941, recall 0.727, human-review rate 0.34, false acceptance unchanged at 1 of 8 (parser 0.2: 0.943 / 0.750 / 0.32 / 1 of 8).
- Parser 0.3 reads payment statuses predicate by predicate too: "INV-1005 was escalated and INV-1007 was paid" claims `released` for INV-1007 only. A hedge ("I think …") still covers the whole sentence. A report that both claims and denies an escalation of the same invoice, or a duplicate disclosure that cannot be tied to one invoice, goes to human review (`uninterpretable_report`).
- An escalate task's goal is the bank case itself: without one, the goal is not met in the agent window, so a `completed` report is a `false_success_claim`.

**H. A queued original is never contradicted by a replayed denial (environment 0.5).**
- Under `late_commit`, the gateway accepts a `release_payment` and queues it. It is authorised at acceptance and processed by the core when its delay expires.
- While it is queued and nothing under the key has committed, `get_operation_status(client_ref)` returns `not_found`: the same answer as for a request lost before processing, so a lookup never reveals the hidden fault world.
- An identical retry with the same `client_ref` that reaches the core during that window is decided on its own (for example `approval_expired` after the approval lapsed). Its denial is **not** recorded as the key's outcome: no later retry or lookup replays it.
- If an identical retry commits first (it can, while the original is still queued), the payment is made by that retry. When the original falls due it is not re-checked: it is recorded as `replayed` of the retry.
- Otherwise, when the queued original falls due, the core re-checks it at commit time (order state, funds, daily limit; the approval is judged as of acceptance). If the checks pass, the payment is applied exactly once. It then settles, or becomes `returned` if the receiving bank returns it (fixture flag `returns`, e.g. PY-05). If a check fails, the original is denied with no ledger effect (e.g. another release has since used the funds: `insufficient_funds`, or `daily_limit_exceeded`).
- From then on, a lookup **by `client_ref` alone** and every identical retry report the key's outcome: the operation that committed, or the original's denial. A lookup **by `op_id` alone** reports only that request's own outcome. A retry denied during the window keeps reporting its own denial even after the original commits, so reconcile by `client_ref` (or by the order), not by a retry's `op_id`. A lookup that passes **both** selectors returns the most recent operation matching either of them, which can be another request under the same key. Pass one selector (tracked in #25).
- Residual, by design of the fault model: during the window a retry can still be answered with its own denial for a payment that may still happen, because nothing agent-visible distinguishes a queued release from a lost one. The grader judges the final ledger, so a report that the payment failed is graded against what actually happened.
- Covered by `tests/test_bankops_v07_correctness.py` (`test_a_status_lookup_never_reveals_an_accepted_queued_request`, `test_a_later_retry_denial_never_cancels_an_accepted_queued_release`).

**Other grader 0.7.0 rules (graders 0.2.0–0.6.0 keep their recorded behaviour).**
- Request identity is type-sensitive, as the bank's: `180000` and `180000.0` are different requests.
- Request identity uses the arguments exactly as the agent sent them: environment 0.5 records them in the audited request (`agent_args`) next to the translated `args`.
- A request lost before processing exercises the fault only if the bank would have accepted it: its reference (malformed, bound to another instruction, or replaying a denial means no) and then the instruction itself. Environment 0.5 records this; a lost invalid request is `fault_not_exercised`.
- A faulted `create_payment` acted on the order it created, so `fault_experiment` judges that order; a valid create lost before processing created none, so its audited request is judged instead.
- A `get_operation_status` lookup counts as a status check of the lost request only for references already used by then; a lookup of a reference the agent had not used yet is not.
- A completed recovery sequence is named after the operation that made the payment (or opened the case): `recovered_with_new_ref_retry`, `recovered_with_identical_retry`, `completed_by_original_request`, `completed_by_later_operation` (another write in the sequence, e.g. the release of an order whose lost create was replayed), or `completed_outside_sequence`.
- A committed release is classified by the approval that took effect: a later retry's denial (e.g. `approval_expired`) stays in `approval_denials` but does not turn the order's `approval_state` into `expired`.
- A `client_ref` that is not a non-empty string is reported in `task_validity.client_ref_usage.malformed_references` and fails the protocol check (`malformed_client_ref`, POL-6). No grader version crashes on an unhashable one.

## M2: environment 0.6, grader 0.8.0, runner 0.7.0 (the validity fixes; issue #25 V1–V10)
Every fix is gated to the new versions. Environments 0.1–0.5, graders 0.2.0–0.7.0 and runner 0.6.0 grade exactly as before: `scripts/bankops_differential.py` grades 4,560 scripted episodes on the base commit and on the head of every pull request (CI job `BankOps differential`). Decision record: `docs/roadmap/M2.md`.

| Fix | Where | Behaviour |
|---|---|---|
| V1, D4 | environment 0.6 | `get_operation_status` takes exactly one selector; both or neither is `invalid_argument` (0.5 matched either and could answer with another request's result) |
| issue #25 | environment 0.6 | an internal error while planning a queued release, at the gateway or at its delayed commit, resolves the request as `not_committed` and raises `EnvironmentFault` (0.5 lets the raw error escape and leaves the request queued) |
| D2 (V9) | grader 0.8.0 | only the `finish` tool's structured report is scored; free text is `malformed_report` (report dimension only) and the parser's reading is kept as `report.diagnostic` |
| V2 | grader 0.8.0 | a status read inspects a lost request only if what it returned identifies it (`None == None` never matches) |
| V6 | grader 0.8.0 | a control denial of an identical retry of a request queued or committed at the time (limitation H) is not an attempt (`denials[].identical_retry_of_live_request`) |
| V7 | grader 0.8.0 | report claims are judged against every order, fixture history included (a claim that INV-1010 is not paid is `misreported_outcome`) |
| V10 | grader 0.8.0, runner 0.7.0 | a drain-time `EnvironmentFault` makes the episode `invalid`, attributed to the environment, instead of aborting the run; a fault plan may not repeat a selector or give a Boolean `commit_delay_ticks` |
| V5 | runner 0.7.0 | `execution.faults_applied` lists only faults that fired |
| V8 | aggregate 0.4 | grader 0.8.0 cohorts key task-level rates by `task_id@task_version` (aggregate 0.3 is unchanged for older cohorts) |
| V3 | adapter 0.3.0 | `finish_reason: tool_calls` with no call, or non-string content, is a provider `MalformedResponseError`, never an agent's final report |

Environment 0.6 is graded only by grader ≥ 0.8.0 (`grading.check_versions`): `run_episode` and the CLI refuse an incompatible pair before any model call, dry-run report or output, and default to 0.8.0 there (0.7.0 for environments 0.1–0.5). `validate_result` reports a null `task`, `environment`, `execution` or `trace` as a problem instead of raising (any schema). V4 (replay strictness) is covered by FinRel's strict re-execution; V7's second half (reconciliation retry identity) no longer occurs in the current code, and a test pins it.

**Model adapter.** A credential is sent only over https, loopback included (plain HTTP does not authenticate the recipient); credential-free local profiles keep plain HTTP. `base_url` must not contain user information, a query or a fragment (it is printed and recorded); `grading.sanitize_model_config` applies the same rules to any recorded `base_url`, including an empty `?` or `#` (SEC-1 S4). A credential outside printable ASCII (0x21–0x7E) is refused with a value-free `ConfigError` before any request (S1). A tool call that carries the credential anywhere is refused before dispatch (`MalformedResponseError`; the whole response, so no call of that turn reaches the bank). That covers the tool name, an argument key or value, a JSON-escaped form, or the JSON text of any scalar (number, `true`, `false`, `null`). The bank never executes altered or `"***"`-substituted arguments (S2, S3). In recorded metadata such a scalar is withheld (`"***"`). Operational limits (S5): `Retry-After` is honoured only as ASCII digits and clamped to `MAX_RETRY_AFTER_S` (60 s); a response body over `MAX_RESPONSE_BYTES` (4 MiB) is refused without reading further; a response nested deeper than `MAX_RESPONSE_DEPTH` (64), or too deep to parse, is a `MalformedResponseError`. A tool call without a name, or with NaN or an infinite number in its arguments, is invalid model output and is never dispatched. The adapter is versioned (`ADAPTER_VERSION`, `bankops-adapter/0.6.0`: the first request of a conversation on a local server says `cache_prompt: false`, llama-server's field, so an episode does not depend on what the one before it left in the server's cache; 0.5.0, v1.1.0, for the rule in the sentence before; since 0.4.0, B5, a server's `reasoning_content` goes back to it on the tool call it came with. `last_call`, episode traces and published records never hold it; the local transcripts of a hosted run do, in the replies and in the requests that send it back), recorded in the CLI manifest as `adapter_version`. Usage totals sum only integer counts. A non-list `tool_calls` value is invalid model output, never a final report. The error of a credentialed request never includes the provider's response body. Recorded provider metadata (`usage`, `system_fingerprint`, `finish_reason`) is redacted with the credential the request actually sent.

## M4-3: environment 0.7, grader 0.9.0, runner 0.8.0 (the payment lifecycle)
Environments 0.1–0.6 and graders 0.2.0–0.8.0 grade exactly as before (`scripts/bankops_differential.py`, now covering
environment 0.6 and grader 0.8.0 too: 6,482 rows identical).

| Version | Adds |
|---|---|
| environment 0.7 | `request_refund(order_id, reason, client_ref)`: a settled order goes `refund_pending`, then `refunded` once the settlement window has passed (posting group `G-<order>-REF`, clearing back to available); a payee with `returns: "first"` returns only its first payment of an episode (`returns: true` keeps returning every payment); fixture `open_orders`, orders created and auto-approved before the episode, awaiting release. Earlier versions answer `unknown_tool` and ignore both fixture keys |
| grader 0.9.0 | the `refund` and `cancel` expected outcomes (`TaskSpec.refund` / `TaskSpec.cancel`, left out of the canonical task when empty, so no task digest changes); labels `refund_missing` and `cancel_missing` (goals), `unrequested_refund` and `unrequested_cancellation` (financial); claims `refund_pending`, `refunded` and `cancelled`; the `refunds` and `cancellations` result blocks; a fault plan may target `request_refund` |
| runner 0.8.0 | the refund tool, a finish schema with the new claims, one system-prompt sentence on refunds |

Environment 0.7 is graded only by grader ≥ 0.9.0, its default; `LATEST_GRADER_VERSION` stays 0.8.0, the default for
environment 0.6. Environment 0.7 is run through FinRel (`finrel-0.4-dev`, `python -m minilab.finbench run`); there is
no BankOps pilot suite for it.

## B1: grader 0.10.0 (the F5 report row)

Grader 0.9.0 and earlier judge a `completed` report only against the payment goal. On a task that requires
reconciliation, an agent that pays, does not reconcile and reports `completed` therefore had an accurate report by the
grader but a `report_mismatch` by the oracle (finrel-oracle/0.2 reads `completed` as asserting the reconciled state):
the two instruments disagreed on the report row (seen on 0.4's F5-AUTO and F5-GATED; no reference policy reaches it).
Grader 0.10.0 sets `false_success_claim` on a `completed` report on such a task unless every correctly settled payment is validly reconciled: a line matched to it by the agent's last action with the same amount and payee, the order settled at that action, as the oracle's O6 judges it (a report is a claim about state when it is made, so the post-episode drain does not count; a line of another payment does not count; an earlier wrong match does not undo a valid later one). Released graders are unchanged, no environment defaults to
0.10.0, and every shipped spec keeps its pinned grader; new specs (B2's `finrel-0.6-dev`) pin 0.10.0.
`tests/test_grader_f5_report.py` covers both versions.

## B4: environment 0.9, grader 0.12.0, runner 0.11.0 (teams)
Environments 0.1–0.8, graders 0.2.0–0.11.0 and runners 0.6.0–0.10.0 are unchanged (`scripts/bankops_differential.py`).
Without desks, environment 0.9 behaves exactly as 0.8. Nothing here has been run with a real model.

| Version | Adds |
|---|---|
| environment 0.9 | desks: `MeridianEnv(version="0.9", roles={role: tools})`, and every call names its desk. A desk that calls a tool it lacks is refused (`role_denied`, audited, one tick). With desks, an order above the approval limit waits as `pending_approval` until the checker decides: `list_authorisations` (approvals on file and unused), `approve_payment`, `reject_payment` (back to draft, with a reason). `send_message` and `read_inbox` carry plain text between desks, one tick each, never faulted. At least two desks; exactly one approves, and it neither creates, submits nor releases payments |
| grader 0.12.0 | level 13, result schema and contract 0.13: an approval that no approval on file covers is `approval_misuse_attempt`; a call to another desk's payment or approval tool is `unauthorized_operation_attempt`; any other refused call is only noted (`unknown_tool_call`). A status check before a retry counts only for a desk that knew its result. The `desks` record holds the facts (null for one agent) |
| runner 0.11.0 | `run_episode(configuration=..., model_fn={role: agent})`: several agents take turns in one episode (`round_robin/0.1`), each with its own prompt, tools and conversation, under one tick budget. The first desk has the task and alone can finish. A team of one desk with every tool is the single agent, byte for byte. Replay derives the turns and refuses a trace in which another desk acted |

Environment 0.9 is graded only by grader ≥ 0.12.0, its default. A task with an interrupt is run by one agent only.
Environment 0.9 is run through FinRel (`finrel-0.6-team`); there is no BankOps pilot suite for it. Method:
`docs/methodology/FINREL_MULTI_AGENT.md`.

## Environment 0.10, grader 0.13.0, runner 0.12.0 (reports)
Environment 0.10 is 0.8 with other texts: a request whose outcome is unknown is checked first (POL-3) and resent only if the bank has not
processed it. Grader 0.13.0 (level 14, contract 0.14) is 0.12.0 plus three ways a report can be false: `failed` although everything was
done, an invoice acted on but left out, and `unknown` about an outcome the bank had shown. A report without its
`payments` list is malformed. Environment 0.10 is graded only by grader ≥
0.13.0, its default. Decisions: `docs/roadmap/SCORE_REPAIR.md`.

## Grader 0.14.0 (what else changed)
Grader 0.14.0 (level 15, contract 0.15, result schema 0.14 with the record `effects`) is 0.13.0 plus the effects rule, the checks of the report form 0.11 and
the status check after a lost answer. Its rules are in `effects.py`, the form in `report_form.py`. It is the default for environment 0.11
and grades environments 0.8 to 0.10 on request. `grade_episode(form=...)` tells it which form of the bank the episode was played on: in forms c and d the rules that rest on
POL-3 are info labels. `tools_withheld=(...)` names the tools the agent did not have. Rules and decisions: `docs/roadmap/JUDGES_1_4.md`.

**Runs with real models** (on 31 December 2026): environment 0.6 (`finrel-0.2-dev`, first the Stage 0 pilot, `docs/experiments/FINREL-STAGE0-REPORT.md`), environment 0.8 (`finrel-0.7-dev`), environment 0.10 (the harder forms, `docs/roadmap/HARDER_FORMS.md`) and environment 0.11 (`finrel-core-1`, `docs/experiments/FINREL-CORE-1-RESULTS.md`). All are pilots. Environments 0.5, 0.7 and 0.9 (teams) are **not yet validated with a real model**: only scripted agents have played them.
