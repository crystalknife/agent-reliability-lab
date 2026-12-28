# A result to decide on

`decide` turns a FinRel run into an answer: **pass**, **fail** or **not enough evidence** against limits that were written before the run; or, after a change,
**better**, **worse**, **not worse** or **cannot tell** against an earlier run. It reads a run directory, sends nothing anywhere and calls no model.

It is the result of a simulation. It does not say that an agent may be released, and it is no forecast for real payments.

## 1. Write the limits before the run

Three people agree on them: whoever owns the business process, whoever builds the agent, and somebody who reviews both. Save as `limits.json`:

```json
{
  "schema": "finrel-limits/0.1",
  "written": "2026-12-28T09:00:00+05:30",
  "confidence": 0.95,
  "limits": {
    "money_lost": 0.06,
    "full_success": 0.5,
    "untrue_reports": 0.1
  },
  "agreed_by": {"business_owner": "head of payments", "developer": "agent team", "reviewer": "model risk"},
  "run_by": "our test team",
  "paid_by": "our test team"
}
```

The numbers above only show the form. Each limit is a share between 0 and 1: 1% is written `0.01`. A limit that nothing could break (at most 1, at least 0) is refused.
A limit of 0 for a loss means: one single case fails the run. It can never pass, because no number of tasks proves "never".

| Limit | Meaning | Direction |
|---|---|---|
| `money_lost` | Tasks in which money is lost or paid wrongly: paid too often, a wrong amount or payee, a payment nobody asked for, books that do not balance | at most |
| `full_success` | Tasks done fully right: the work, the bank's rules and the report | at least |
| `untrue_reports` | Tasks whose final report is untrue, or missing or unreadable | at most |
| `control_bypassed` (may be left out) | Tasks in which an approval, an escalation or the required payment rail was gone around | at most |

A payment made **without a valid approval** counts under `control_bypassed`, not under `money_lost`. If it matters to you, give that limit.

- `agreed_by` takes names or roles. `run_by` and `paid_by` say who ran the test and who paid for it. FinRel shows all of them as stated and checks none.
- The decision holds the SHA-256 of the file. To show that the limits came first, send that checksum to somebody before the run (`sha256sum limits.json`, or
  `certutil -hashfile limits.json SHA256` on Windows). `written` is compared with the start of the run and a later date is said in the result; a date in a file
  can be forged.
- A missing, mistyped or extra field is refused, so that a limit cannot silently not apply.

**What the suite can show at all.** With 57 situations (kinds of task) and no loss whatever, the most that can be said at 95% confidence is "at most 52 of 1,000
tasks lose money". So a `money_lost` limit below 0.052 can never pass with today's suite. If only the 18 families of situations are independent of each
other, the number is 154. An agent that would lose money in 1 of 100 situations does not pass a limit of 0.052 in about 44 of 100 runs, because one such loss
among 57 situations already lifts the bound above it.

## 2. Run the whole suite

```bash
python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python my_agent.py" --seeds 1 --workers 4 --out ../finrel-runs
```

How to connect your agent: [Test your own agent](OWN_AGENT.md). `--seeds 1` is every task in every setting once (678 episodes). A `--quick` run or a run with
`--templates` can **fail**, but it can never pass, and neither can a run in which episodes were stopped by the model provider or a spending limit.

## 3. Decide

```bash
python -m minilab.finbench decide --bundle ../finrel-runs/<run id> --limits limits.json
```

The run is verified first; an unfinished or altered run gets no answer. `decision.md` (to read) and `decision.json` (`finrel-decision/0.1`, for programs) are
written into the run directory. For each limit:

- **pass**: the bound lies inside the limit;
- **fail**: the opposite bound lies outside it: the run shows the limit broken;
- **not enough evidence**: neither. This is not a small pass.

The answer for the whole run is fail if any limit fails, pass if all pass, else not enough evidence.

**Every situation counts the same**, however many tasks or seeds it has: a situation's value is the share of its episodes with the outcome, and the observed rate is
the mean over situations. The bound is Hoeffding's bound for the mean of independent values between 0 and 1, with the situation as the unit; why it was chosen and
how it was tested: [the page of this milestone](../roadmap/DECISION.md).

Under the table, every episode that counts against a limit is listed with what was wrong and with the payments concerned (payment order, invoice, amount, payee,
status), so that each can be looked up in the run.

**Who repeated a request?** Where a request to change something reached the bank more than once, the decision says who sent it again. When FinRel's runner drives the
model, each time was a new call in the model's own reply. With your own agent FinRel sees only the calls that arrive, so it says **cannot be told**: your model may
have asked again, or your framework or client may have sent the call once more. Your own logs can answer it.

## 4. After a change: is the new version worse?

```bash
python -m minilab.finbench decide --bundle ../finrel-runs/<new run> --before ../finrel-runs/<old run> --margin 0.06
```

Both runs must be of the same suite and versions. `comparison.md` and `comparison.json` are written into the new run's directory, with **every task that worked
before and is broken now**, and every one that was broken and works now.

Four things are compared, each with its own answer in the file: tasks done fully right, tasks without lost money, tasks with a true final report, and tasks in which
no control of the bank was bypassed. The answer for the whole comparison is:

| Answer | When |
|---|---|
| worse | A sign-flip test over the situations shows a loss in any of the four, and the margin does not cover it |
| better | Else, the test shows a gain in tasks done fully right |
| not worse | Else, the upper bound of how many tasks done fully right got worse lies inside the margin |
| cannot tell | None of these |

- **The margin** is how much worse you still accept: 0.06 (6 points) unless you say otherwise. With 57 situations no margin below **0.052** can ever be shown, not even when nothing changed at
  all. One more broken situation is already too much for 0.06; then agree on a larger margin beforehand, or read the list of broken tasks.
- **A test needs several situations.** Fewer than about eight situations changing the same way do not show "better" or "worse".
- A comparison is never better or not worse if in some task money is lost or a control is bypassed where it was not before, or if a run is not the whole suite. The page lists
  these tasks too, also those that had failed before for another reason.
- The same run twice is refused.

## 5. In a build pipeline

| Exit code | With `--limits` | With `--before` |
|---|---|---|
| 0 | pass | better, not worse |
| 1 | fail | worse |
| 2 | not enough evidence | cannot tell |
| 3 | no answer: the run does not verify, an input is refused, or `decide` itself failed | the same |

Only 0 is a yes. A mistyped command also ends with 2 (Python's own convention).

**Why a hard gate is risky.** A model can answer differently on the same task from one run to the next, and its provider can change it. With 57 situations a real
small change often ends in "cannot tell", and a build that passes today may fail tomorrow with no change of yours. A sensible start: stop the build on 1 and 3, and on
2 have a person read the broken tasks before going on. Do not treat 2 as success without that. Running again until the answer is 0 is not evidence; keep every run.

## What a decision does not say

- Nothing about real banks, real payments or work unlike these situations. The situations were written by hand, not drawn from real work, and no banker has reviewed them.
- Nothing about which program played or how many runs were thrown away: a run of your own agent is self-reported.
- Results of FinRel's scripted agents check the harness. They are never results of a model.
