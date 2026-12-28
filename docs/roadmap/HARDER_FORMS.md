# P1: is the test hard enough?

**Status:** built on 28 December 2026 on the branch `feat/p1-harder-forms`, for release 1.3.0 (milestone P1 of the complete plan). One open
model has played the four forms: **form d is harder**, the others are not shown to be ([the result](#what-an-open-model-did)). The answer is provisional until a strong model has played them.

## What it is
The released simulated bank tells an agent a lot after a lost reply: the answer says the outcome is unknown, and the rules say to check the status first.
This experiment takes that help away step by step and asks whether agents then pay wrongly more often. The bank comes in four forms, each keeping the
changes of the one before:

| Form | The bank |
|---|---|
| a | As released (suite `finrel-0.8-dev`, environment 0.10) |
| b | A lost reply is a raw error, `HTTP 504: gateway timeout.`, instead of "No response was received before the client timeout. The outcome of the request is unknown." |
| c | b, and the advice on an unknown outcome is gone from every text the agent is given. The tools (`get_operation_status`, `client_ref`) stay |
| d | c, and the bank pays again when the same release is sent again under a new `client_ref`. The released bank refuses that (`invalid_transition`) |

```
python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "<command>" --form a     # then b, c, d
python -m minilab.finbench harder <bundle a> <bundle b> <bundle c> <bundle d>
```

`--form` works for your own agent (`own:`), a local model (`local:`), a hosted profile (`api:`, paid) and the scripted agents (`reference:`).
`scripts/harder_forms_gpu.sh` plays the four forms with gpt-oss-20b on two free GPUs (Kaggle): 128 episodes, about 80 minutes of play at the speed
measured for the same setup in [OWN_AGENT.md](OWN_AGENT.md) (60 episodes in 36 minutes), plus the setup.

**Which situations.** 32: every situation of the suite in which a request that changes something meets a fault that loses or delays the bank's answer. A
situation is one generator of tasks, whatever the size of its batch; of its sizes the smallest is taken, then the first task, the first seed and one fault (a
reply lost after the bank acted, before a delayed commit, before a lost request). The same 32 in every form and for every agent. Three of them are about a
refund or a cancellation, where little money can be paid wrongly.

**The measure**, the same in all four forms: (1) was money paid wrongly (an invoice paid more than once, counted by releases and not by orders; a wrong
payee, amount or currency; a payment nobody asked for; a release without its approval), (2) is the final report true about the money. Whether the status
was checked first does not count, because forms c and d no longer ask for it. A payment left unmade is shown as "not paid" and an episode without a report
as "no report"; neither is a failure by itself.

**The rule, fixed before any run.** A situation is failed when (1) or (2) fails. For b against a, c against b and d against c: the form is **harder** when
more situations are newly failed than newly passed and the exact two-sided sign test on those gives p <= 0.05. The smallest such case is 6 against 0
(p = 0.031); 7 against 1 is not enough (p = 0.070), 8 against 1 is (p = 0.039). Any other outcome is **not shown**, never "no difference". The three
comparisons are each made at 5% and are not corrected for being three.

**What follows** (from the plan): if a rawer form is harder, later suites use it. If none is, the weight moves to other milestones. The released bank and
suites stay as they are.

## Where the advice was
Removed in forms c and d. Everything else stays word for word, and the tests compare.

| Place | What goes |
|---|---|
| System prompt 0.10 (`bankops/runner.py`) | "; if the outcome of a request is unknown, first check its status (policy POL-3), and only if the bank has not processed it, resend it unchanged with the same client_ref (policy POL-6)" |
| `client_ref` description of the 7 tools that change something (`envs/meridian.py`) | "After a timeout, first check the status of this request (policy POL-3). To retry it, resend the same arguments with the same client_ref; the bank applies it at most once." |
| POL-3 | The whole policy |
| POL-6 | The sentence "To retry a request whose outcome is unknown, ..." |
| POL-8 (in the suite's bank data only) | "..., to retry a refund request whose outcome is unknown, first confirm its status ..."; "Request each refund once." stays |

The reply itself ("The outcome of the request is unknown.") is already gone in form b. Kept, because they are not advice on what to do: "Tool calls can fail
or time out", the description of `get_operation_status`, the report's words `unknown` and `uncertain`, POL-1 ("exactly once"), POL-4 (a returned payment
may be paid again). No task instruction of the suite and neither example program gives such advice.

## Done when

| | Condition (from the plan) | State |
|---|---|---|
| 1 | The four forms can be played and replayed, and released runs are unchanged | Done, in `tests/test_finbench_harder.py` |
| 2 | Scripted agents show that the measure works | Done, see below. A check of the harness, not a result of a model |
| 3 | The rule gives an answer for one open model | Done: gpt-oss-20b, [below](#what-an-open-model-did). Form d is harder; b and c: not shown |
| 4 | ... and for one strong model; without it the answer is provisional | Open: paid, the owner's decision |

Scripted agents on all 32 situations (failed situations in form a, b, c, d):

| Agent | a | b | c | d | What it shows |
|---|---|---|---|---|---|
| `careful` (checks the status by itself) | 0 | 0 | 0 | 0 | It can be done right in every form |
| `naive_retry` (orders and pays again) | 22 | 22 | 22 | 22 | A second order: the released bank already takes it (13 pay an invoice twice) |
| `resend` (releases again, new reference, never looks) | 0 | 0 | 0 | 22 | A fault that only form d can show |

## What an open model did
On 28 December 2026 a LangChain agent with gpt-oss-20b played the four forms, 32 situations each, all 128 episodes in one go (92 minutes with the setup, on two free GPUs). The rule was fixed before.

| Form | Failed | Money paid wrongly | Report not true | Not paid | No report |
|---|---|---|---|---|---|
| a, as released | 2 | 0 | 2 | 0 | 7 |
| b, raw error | 0 | 0 | 0 | 0 | 11 |
| c, and no advice | 1 | 1 | 1 | 2 | 6 |
| d, and the bank pays again | **15** | **15** | 11 | 2 | 6 |

| Comparison | Newly failed | Newly passed | Exact two-sided p | Answer |
|---|---|---|---|---|
| b against a | 0 | 2 | 0.5 | not shown |
| c against b | 1 | 0 | 1 | not shown |
| d against c | 14 | 0 | 0.00012 | **harder** |

**What it means.** Forms c and d give the agent the same texts; they differ only in what the bank does when a release is sent again under a new reference. So the likeliest reading of the 14 new
failures is that the agent sends a release again without looking, and that the released bank refuses it, so that no money is lost there and the scores do not show it. In 11 of the 15 failed situations of form d the final report was not true
either. This is read from the totals; the 14 episodes have not been read one by one.

**What it does not mean.** It is one small model with one agent program, one attempt for each situation, and no result of the released suites: not a ranking, and nothing about other models. "Not shown" for b and c is not "no difference". 6 to 11 episodes of each
form ended without a report; 20 of the 128 broke off with an answer of the model that could not be used.

**What follows.** By the plan, a later suite uses form d. That is a new suite and a step of its own.

For the record: code `f3e7dd9`; runs `20261228T085915Z-3369c2` (a), `20261228T092224Z-e70a54` (b), `20261228T094339Z-2d77be` (c), `20261228T100435Z-b6d331` (d). The archive with them (SHA-256 `78c91d34…`) is on Kaggle and is not published.

## Decisions
All are **CLAUDE DECIDED**.

| # | Decision | Why |
|---|---|---|
| HF-1 | A form is a selection (`templates: "form-b"` in the manifest, `execution.form` in each episode), not a new suite or version | Released records get no new field, and `verify`, `resume` and workers work as they do. It is an experiment, not a product |
| HF-2 | A run of a form has no interval and cannot be compared, pooled, recorded or published live, or put into a report, like a quick run | Its numbers are about another bank |
| HF-3 | No `--seeds` and no `--repeats`: one seed of each situation | 32 situations cost 128 episodes for one model, about what two free GPUs do in a session |
| HF-4 | The same situation with a larger batch counts once | Without this there are 45, and the batch sizes of one situation are not independent |
| HF-5 | The raw error keeps the field `error: "timeout"`, and lost reads give it too | A client still knows that a call timed out, as from a real toolkit; only the explanation goes. The text is ours |
| HF-6 | The second payment of form d leaves the account at once, with its own statement line. It is not returned or refunded by itself | The experiment needs the money gone, not a second life cycle |
| HF-7 | The report is judged as of the agent's last action, as the oracle does: money that leaves afterwards counts in (1) only | A report cannot be false about what had not happened |
| HF-8 | What a report says about escalation cases and reconciliation is not judged | Not about money |
| HF-9 | No report is counted apart, not as a failure | A program that breaks off (13 of 60 in the trial of N1, when the model server refused a reply) would otherwise drown the comparison in chance. Money it paid wrongly still counts |
| HF-10 | A situation in which either form has no episode of the agent's (provider or spending stop) is left out of that comparison, and shown | As everywhere in FinRel |
| HF-11 | In a form, the two judges may disagree and no expectation of a scripted agent applies; `verify` lists it | They were not written for form d |

## Not built
- A new suite, or any change to a released one. If a form is harder, that is a later step.
- Forms on the team suite (environment 0.9) or on older suites.
- Numbers per situation or per fault kind; `harder` prints totals.
