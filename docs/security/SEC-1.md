# SEC-1: the security milestone before any real-model call

**Status:** implemented on branch `feat/sec-1`; awaiting owner merge approval.
**Plan:** FinRel M1 plan, section 6 (S1–S6). The milestone itself is owner approved (plan decision 8).
**Authority for the open choices below:** the owner delegated them on 2026-12-07: "if there's any doubt take full accountability and do it and have a doc ready for what decision have been taken by you". Each choice is labelled **CLAUDE DECIDED** and can be reversed in review.

SEC-1 makes no model call and authorises none. Afterwards, paid or external calls still require M2 (V3) and the owner's explicit approval of the run and its budget (plan D5).

## What changed

| Item | Fix | File | Observable change |
|---|---|---|---|
| S1 credential characters | `resolve_credential` refuses a credential with any character outside printable ASCII (0x21–0x7E). The `ConfigError` names only the reference (`env:NAME`) and is raised before any request. Before, a newline or tab reached the `Authorization` header, and `http.client`'s error message quoted the whole header, credential included. The legacy `run_agent` loop then recorded that message in the trajectory | `bankops/models.py` | Such credentials are refused up front. No recorded episode changes |
| S2 echoed credential in a tool call | A tool call that carries the credential anywhere (the tool name, an argument key or value, the JSON-escaped form) is refused before dispatch with a value-free `MalformedResponseError`, attributed to the provider like the existing numeric-echo path. Before, such calls were **dispatched with `***` substituted**, so the bank executed altered arguments and its audit log held the substitute | `bankops/models.py` | **Yes.** Such turns now end at `model_error` (provider) instead of being dispatched |
| S3 echo in any JSON scalar | The echo check covers the JSON text of every scalar (number, `true`, `false`, `null`): it refuses tool calls and withholds (`"***"`) recorded metadata (`usage`, `finish_reason`, `system_fingerprint`) | `bankops/models.py` | Yes, for contrived credentials only |
| S4 recorded `base_url` | `grading.sanitize_model_config` applies the model-profile URL rules to a string `base_url`: no user information, no query or fragment (an empty `?` or `#` included), and a valid port. The `GradingError` never echoes the URL. `None` (reference agents) passes | `bankops/grading.py` (validation only) | Programmatic callers with such URLs are refused. Every recorded `base_url` passes (`http://127.0.0.1:8081/v1` in the 4 historical fixtures, `None` in FinRel) |
| S5 operational limits | `Retry-After` is honoured only as ASCII digits and clamped to 60 s. A response body over 4 MiB is refused without reading past the cap, and an error body is read only as far as its excerpt (800 bytes). A body shorter than its declared `Content-Length` is still a `TransportError`: the capped read must not lose the incomplete-read detection. JSON too deep to parse, or nested deeper than 64 levels, is a `MalformedResponseError`. Decoded tool arguments deeper than 64 levels are invalid model output, with or without a credential | `bankops/models.py` | Yes, for oversize and pathological responses |
| S6 CLI limits | `--max-episodes` and `--max-total-tokens` must be at least 1. Otherwise argparse exits 2 before any side effect. Before, 0 meant "no limit" and a negative value sliced the plan | `bankops/cli.py` | CLI input contract only |
| Versioning | `ADAPTER_VERSION = "bankops-adapter/0.2.0"`, recorded in the CLI manifest as `adapter_version`. `CLI_VERSION` goes from `bankops-cli/0.2.0` to `bankops-cli/0.3.0` | `bankops/models.py`, `bankops/cli.py` | New manifest field |

**Unchanged, and asserted by `tests/test_bankops_sec1.py::Acceptance`:**
- runner `meridian-runner/0.6.0`;
- grader `meridian-grader/0.7.0` (the grader's scoring semantics are untouched; only `sanitize_model_config` validates more);
- environment versions 0.1–0.5;
- the FinRel spec `finrel-0.1-dev`, whose pin check still passes.

Protected data, the historical replays and both suites pass unchanged. Replaying a recorded result never calls the adapter, so no recorded result can change.

## Decisions taken by Claude

| # | Decision | Why | Alternative not taken |
|---|---|---|---|
| 1 | **Versioning (plan decision 9, was OPEN):** add `ADAPTER_VERSION` `bankops-adapter/0.2.0` to the CLI manifest and bump `CLI_VERSION` to 0.3.0. No environment, grader or runner bump | The plan's recommended option. S2, S3 and S5 change what an adapter-driven episode records, so the change must be identifiable in a run's manifest. The environment, grading semantics and episode loop are unchanged, so bumping them would falsely mark historical results as different. 0.1.0 names the unversioned adapter before SEC-1 | Bumping the runner, which would mislabel the cause and break FinRel's pins (plan C5) |
| 2 | **Timing (plan decision 10, was OPEN):** after M1 | M1 is merged, so the question is settled | — |
| 3 | **S2 refuses the whole response**, not only the echoing call | "No request for that turn" (plan S2). Dispatching the other calls of a multi-call turn would execute a partial plan the model did not intend as a whole | Dropping only the echoing call |
| 4 | **S1 also rejects the space character** (0x20) | The plan's range is 0x21–0x7E. No provider issues API keys with spaces, and a space in a key is a paste error | Allowing 0x20 |
| 5 | **S5 values:** `Retry-After` cap 60 s; body cap 4 MiB; error excerpt read 800 bytes (4 × the 200-character excerpt, enough for UTF-8). An HTTP-date or fractional `Retry-After` is ignored, and the adapter's own backoff applies | 60 s matches the order of providers' documented rate-limit windows and bounds the worst case at 5 × 60 s per turn. A chat completion is kilobytes, so 4 MiB leaves a large margin | A smaller cap (risk of refusing long legitimate outputs); parsing HTTP dates (more code, rarely sent) |
| 6 | **A nesting-depth limit of 64**, beyond the plan's literal "RecursionError on raw JSON" | A response just under the parser's recursion limit parses, but the adapter's own recursive redaction and echo checks then overflow the stack. That is the same pathological input, escaping as a raw `RecursionError`. The limit check is iterative. Chat completions nest fewer than 10 levels | Catching `RecursionError` at every recursive call site |
| 7 | **S4 is enforced at the recording boundary** (`sanitize_model_config`). `ModelProfile` is unchanged | The plan names `sanitize_model_config`. `ModelProfile` already refuses user information, queries, fragments and bad ports. Its only gap (an *empty* `?` or `#`) cannot carry a credential, and any CLI or runner use of such a URL is refused at the sanitizer before a request is sent | Duplicating the rule in `ModelProfile` |
| 8 | **S6 uses an argparse type**, so the exit code is 2, the CLI's existing convention for refused input | The plan requires exit 2 and no run directory. argparse exits before any side effect | Checking in `_plan`, which raises `SystemExit("...")` with exit code 1 |
| 9 | **Three existing hardening tests were rewritten** to the S2 contract: `test_valid_tool_arguments_are_never_corrupted`, `test_an_echoed_key_in_the_tool_name_is_refused_and_a_non_string_name_is_invalid` and `test_an_echoed_key_never_reaches_any_export` | They asserted the old behaviour (`***` substitution), which S2 deliberately replaces. What each protected is still asserted: valid arguments are never rewritten; a non-string name is invalid output; no export contains the credential | Keeping the old assertions, which would contradict the approved S2 |
| 10 | **Issue #25:** SEC-1 closes its Retry-After (clamp, ASCII digits) and CLI-limit items. Its other items (`envs/meridian.py`, `validate_result`, `commit_delay_ticks: true`, test infrastructure) stay open | Those items change environment or grader code, which SEC-1 must not touch (its acceptance asserts unchanged versions) | Folding them into SEC-1 |
| 11 | **The token budget is not changed** for replies that S5 refuses before their usage is read (oversize). Such a reply's tokens are not counted toward `--max-total-tokens` | It cannot be counted without reading the body the cap exists to avoid. Each refusal ends its episode, and the summary records the turn under `turns_without_usage`. With the per-response `--max-tokens` cap that paid runs use, a compliant provider cannot send 4 MiB. Stopping the whole run on such a refusal changes the CLI's budget semantics beyond SEC-1's scope. Raised as an architecture note in review; kept as a known limitation | Stopping the run, or estimating usage, on a size refusal |
| 12 | **Review fixes kept the limits sound** (CodeRabbit on PR #32). The capped `read(n)` does not raise on a body shorter than its `Content-Length` (verified on CPython), so the adapter checks the undelivered length itself. The argument depth check runs whether or not there is a credential, because the runner deep-copies arguments outside its error handler | Both are regressions the new limits would otherwise have introduced | — |

## Evidence

| Check | Result |
|---|---|
| `tests/test_bankops_sec1.py` (20 tests) | All pass; **14 fail on `main`**. The other 6 guard what must not change or regress: valid credentials and URLs, the versions, FinRel pins, incomplete-read detection under the cap, and argument depth without a credential |
| `tests/test_bankops_models_hardening.py` | Passes, with the 3 rewritten tests (decision 9) |
| Windows (Python 3.13) full suite, historical replays included | 1274 OK (3 skipped: Windows has no symlink privilege) |
| Windows, warnings as errors | BankOps 411 OK, FinRel 309 OK |
| Pinned Python 3.14 image (no network) | 1274 OK (12 skipped) |
| Python 3.10 with `-W error` | BankOps 411 OK, FinRel 309 OK |
| Protected data | 47 checked, 0 problems |
| gitleaks and pip-audit | The CI "Security scan" job |

## What SEC-1 does not do

- It does not authorise or run any model, paid or local.
- It does not change the environment, the grader's scoring, the runner, FinRel, protected data or recorded results.
- It does not protect against a provider that learns the credential some other way. It only stops this harness from sending, recording or executing it.
