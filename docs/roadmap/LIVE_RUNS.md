# Live runs on the site, and submissions

**Status:** done, merged on 2026-12-23 (PR #69, `423a790`), and switched on by the owner the same day. The owner asked for the parts that
Website 2 left out: a backend for live runs, submissions and accounts, at ₹0. The setup is in
[PUBLIC_API.md](../deployment/PUBLIC_API.md#switch-it-on-once-the-owner). Decisions are **CLAUDE DECIDED** unless marked otherwise and can be reversed in
review.

## How it works

```
finbench run --live-db F          the run: on a PC, or on a free GitHub runner (.github/workflows/live-run.yml)
      │ each finished episode, reduced to names, counts and outcomes (live/finrel.py)
      ▼
SQLite file F                     the same file the local dashboard reads
      │ python -m minilab.live.publish: a process of its own, every 5 s, with the maintainer's key
      ▼
PUT /api/v1/live/{id}             _worker.js checks the key and the content again; one row a run in Cloudflare D1
      ▼
GET /api/v1/live, /live/{id}      open to everyone; the /live pages ask again every 5 s while a run is going
```

A finished run can also be sent from its bundle: `python -m minilab.live.publish --bundle <folder>` verifies it, lets the same recorder
go through its episodes into a temporary file F, and sends that (LIVE-13).

## Decisions

| # | Decision | Why |
|---|---|---|
| LIVE-1 | Nothing is played on Cloudflare. A PC or a GitHub runner plays, and the site only shows | The free plan gives 10 ms of processor time a request; an episode takes about 100 ms, a suite minutes |
| LIVE-2 | Cloudflare D1 holds one row a run, replaced by each update | Free: 100,000 rows written and 5 million read a day, 500 MB. Above that it answers with errors and does not bill. A 10-hour run writes 7,200 times |
| LIVE-3 | Reading is open. Writing needs a key that only the maintainer has; the site knows its SHA-256 only | The rule in `live-dashboard.md`: nothing is exposed before there is authentication and an access policy |
| LIVE-4 | Only runs of public tasks, and only those the maintainer publishes one by one | A held-out or private suite must never leave the maintainer's machine. The recorder, the publisher and the site each check it |
| LIVE-5 | What is sent: totals, one letter for each trial, and names, counts and outcomes of the latest 30 | No prompts, arguments, answers or model text. It is also what fits the time limit: an update takes about 2 ms and a read 0.4 ms (Node on a PC; the first call after a start about 28 ms) |
| LIVE-6 | An episode passes by the oracle's rule, as in the published entries, and not by the grader's label | The two differ, for example for a policy that approves its own payment. It replays each episode once more, about 0.1 s, only with `--live-db` |
| LIVE-7 | Each page says that live figures are not a result yet and not a ranking, and names a scripted policy as one | A run counts once its bundle is verified and published |
| LIVE-8 | The pages ask again (5 s, or a minute when nothing runs, never in a hidden tab); no open stream | 100,000 calls a day are shared by everybody. One open page uses 720 an hour while a run is going |
| LIVE-9 | The publisher is a process of its own | A run never waits for the network and does not notice a failed upload |
| LIVE-10 | No accounts of our own. GitHub is the account: a submission starts with an issue form, a run on GitHub is started by people with write access | A sign-in of our own means storing people's data, resetting access and answering for abuse. Nothing here needs it yet |
| LIVE-11 | No open upload of runs | A bundle is up to gigabytes of another person's text. It needs a private place, moderation and a maintainer's check anyway ([SUBMISSIONS.md](../operations/SUBMISSIONS.md)) |
| LIVE-12 | A run that is taken down leaves an empty row and cannot come back | Its publisher may still be sending, and would show it again five seconds later |
| LIVE-13 | A finished run is published from its bundle (`publish --bundle`), and `resume` gets no `--live-db`. **CLAUDE DECIDED** | A free GPU machine can end at any time, and then the live record has only the first part of the run. A resume could not count on that file: it may be lost, and nothing in it names the bundle. The bundle has everything and is checked first. The same recorder reads it, so nothing else is sent. The site shows the run's own times, and its id is `finrel-<run id of the bundle>`: sent again, it replaces itself |

**OWNER decides:** whether the workflow `Live run` gets its GitHub environment (the database and the key are set up), and whether accounts
are ever wanted.

## Checks

- `tests/test_live_publish.py` plays a real run and compares its totals with those of the official report of the same bundle; it
  searches the database and the snapshot for raw text; it breaks the recorder, the network and the key on purpose. It also publishes the
  same runs from the live record and from the bundle, one of them cut off and resumed, and compares what the site was sent.
- `worker.test.ts` runs the deployed worker on a real SQLite database made from `scripts/d1/live_runs.sql`, fed with a snapshot of the
  Python publisher (`tests/fixtures/live_run.json`, which a test keeps up to date).
- `live.test.tsx` and Playwright: both sources, a run that grows, a hidden tab, an unknown run, 360 px wide.
- By hand in Cloudflare's own runtime with a local D1 database: a run of 84 episodes published while it was played.

- CodeRabbit reviewed `f7554fc` and found 16 points. All were right; one was met in a smaller way (the API page gives no example address
  for a single run, because no run is there for ever). The two that mattered most: a run that was taken down came back with the next update,
  and the site itself did not check that a suite is public.

## Limits, and what was not checked

- `resume` does not record: a run that is stopped and finished later is shown as stopped. Publish it from its bundle when it is
  finished. If its first part was already published, that has another id: take it down with `--remove`.
- A bundle does not say that a scripted run had workers, or how `--team` was written. Published from its bundle, such a run is shown
  as sequential, and a team by its desks in alphabetical order with the models' ids. For every other run the two ways give the same.
- An episode is recorded when it ends, so a slow model's page can stand still for minutes.
- A run that is killed cannot say so. After two minutes without news its page says "no recent update", and the publisher stops after an
  hour.
- Checked on the hosted database after the setup: reading the list of one run reads one row, an update writes one row, a wrong or missing
  key gets 401. The first published run (`finrel-20261223T111549Z-5f9484`: the scripted `trust_stale_read` on 84 episodes of
  `finrel-0.7-dev`) shows the same numbers as its record on the PC, and its bundle is verified.
- Not checked: `live-run.yml` on GitHub, which needs the environment. No model has been run with `--live-db`; only scripted policies have.
