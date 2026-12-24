# The public API

The website's backend: `https://agent-reliability-lab.pages.dev/api/v1`. JSON, no key, open to any website. It serves
the published results, replays recorded episodes and shows the runs that the maintainer publishes while they execute. It keeps no user
data, and it costs ₹0. Only [publishing a live run](#live-runs) needs a key.

## Use it

```bash
B=https://agent-reliability-lab.pages.dev/api/v1
curl -s $B                                                      # lists the endpoints
curl -s "$B/leaderboard?suite=finrel-0.2-dev&agent=model"
curl -sN "$B/episodes/lost-reply.naive_retry/stream?pace=300"     # server-sent events
```

| `GET` | Returns |
|---|---|
| `/health` | `status`, and the `commit` of the deployment |
| `/suites` | The public FinRel suites, with their digests |
| `/leaderboard` | Published entries with their headline numbers. Filters: `suite`, `evidence` (`harness_validation`, `pilot`, `confirmatory`), `agent` (`model`, `reference`). The answer carries the notice, and `ranking` is `null` until a registered study earns one |
| `/entries/{id}` | One entry, with every metric |
| `/experiments`, `/experiments/{id}` | The MiniBank experiments; one of them with a row for each trial |
| `/episodes`, `/episodes/{id}` | Recorded episodes: what the agent was told, and what the bank did |
| `/episodes/{id}/stream` | The same episode as server-sent events: one `step` for each step, then `end`. `pace` is the pause in milliseconds, 50 to 2000 (700 if absent). `Last-Event-ID` goes on after that event |
| `/live`, `/live/{id}` | The newest 50 runs the maintainers published, also while they execute; one of them with its progress, its totals, one letter for each trial (`P` passed, `U` unsafe, `F` failed in another way, `X` not counted, `.` not finished) and its latest 30 trials. Not a result until the run is published as an entry |

An error is `{"error": "…"}` with 400 (a bad value), 404 (no such thing), 405 (not `GET`, `HEAD` or `OPTIONS`) or 503 (the store of live runs does not
answer). Answers may be cached for five minutes, those of `/live` not at all.

## How it works

`frontend/public/_worker.js` is one file of plain JavaScript that Cloudflare Pages runs beside the static files (advanced
mode). It reads the site's own JSON files through `env.ASSETS`, so an answer and the page next to it always come from one commit.
`frontend/public/_routes.json` sends only `/api/v1` and `/api/v1/*` to it. Every other request is a static file.

The same file runs in three places, so what is tested is what is deployed: under Vitest (`src/lib/__tests__/worker.test.ts`), under
`vite dev` and `vite preview` (the plugin in `vite.config.ts`, which the Playwright tests use), and on Cloudflare. To run it in
Cloudflare's own runtime on this machine:

```bash
cd frontend && npm run build && npx --yes wrangler@4.172.1 pages dev dist
```

The container image (nginx) serves the static site only. There the pages use their own copy of the data and say so.

## Live runs

How they work and why: [LIVE_RUNS.md](../roadmap/LIVE_RUNS.md). The access policy: everyone may read; only the holder of the key may
write; only runs of public tasks are published, each by the maintainer's own decision.

### Publish a run

```bash
export PYTHONPATH=src
python -m minilab.finbench run --spec finrel-0.7-dev --agent reference:careful --live-db ~/live.sqlite &
ARL_LIVE_KEY=... python -m minilab.live.publish --db ~/live.sqlite      # the run that is going now; ends when it has ended
ARL_LIVE_KEY=... python -m minilab.live.publish --db ~/live.sqlite --run <run id>    # a finished one
ARL_LIVE_KEY=... python -m minilab.live.publish --bundle <out>/<run_id>  # a finished one without its live record, or resumed
ARL_LIVE_KEY=... python -m minilab.live.publish --remove <run id>       # take it off the site, for good
```

`--bundle` first checks the bundle as `finbench verify` does and says nothing meanwhile: 40 seconds for 267 episodes on a PC. A bundle
that is not complete or not verified is not sent.

A run that was taken down stays down, also when its publisher is still sending. Copies that readers have made cannot be taken back. A run
that is not finished and has recorded nothing for an hour is sent once more, and then the publisher stops.

Or on GitHub, without a PC: **Actions → Live run → Run workflow**. It plays a scripted policy; no model is called and nothing is paid.
If the site cannot be reached, the live record is kept for seven days as the workflow run's file `live-record`, to publish it from a PC.

### Switch it on, once (the owner)

**Steps 1, 2, 3 and 5 were done on 2026-12-23; step 4 is open.** Each step is free and none asks for a payment method. Without them the
site works as before and `/live` has no runs.

1. Sign in and make the database:

   ```bash
   npx wrangler@4.172.1 login
   npx wrangler@4.172.1 d1 create arl-live
   npx wrangler@4.172.1 d1 execute arl-live --remote --file scripts/d1/live_runs.sql
   ```

2. In the Cloudflare dashboard: **Workers & Pages → agent-reliability-lab → Settings → Bindings → Add → D1 database bindings**, variable
   name `LIVE`, database `arl-live`.
3. Make a key and give the site its digest. The site stores only the digest; the key travels to it over HTTPS with each update and is
   not kept. In PowerShell, in the repository:

   ```powershell
   $env:PYTHONPATH = "src"
   $env:ARL_LIVE_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
   python -m minilab.live.publish --key-digest | npx wrangler@4.172.1 pages secret put LIVE_KEY_SHA256 --project-name agent-reliability-lab
   ```

   Keep the key in a password manager.
4. For runs on GitHub: **Settings → Environments → New environment** `live-runs`, deployment branch `main` only, with the secret
   `ARL_LIVE_KEY`.
5. Deploy again (re-run the last `main` workflow): a binding and a secret reach the site with the next deployment.

**A lost or leaked key:** repeat step 3 with a new key, replace the secret of step 4, and deploy. The old key stops working with that
deployment. Whoever has a key can publish and remove live runs, and nothing else.

## Limits

| | Free plan | This API |
|---|---|---|
| Requests | 100,000 a day for the account, reset at midnight UTC. Static files are free, unlimited and not counted | One call for the home page's health line, one for each episode played |
| Processor time | 10 ms for each request. Waiting does not count | Under 1 ms to read and write the largest file, about 2 ms to take an update of a live run, measured with Node on a PC |
| Database (D1) | 5 million rows read and 100,000 written a day, 500 MB. Above that it answers with errors and does not bill | One row written for each update (every 5 s while a run is going), at most 50 read for the list |
| Over the limit | The function does not run until the next day: Cloudflare sends its error 1027 or, if the project is set to fail open, the site's own page. It does not bill. A client should check that the answer is JSON | The site stays up: pages read static files, and a replay goes on from the page's own copy. The pages of live runs say that they could not load. The publisher tries 24 times in a row, then stops: start it again with `--db` and `--run`. Until then the run is marked "no recent update" |

A deployment checks the API last. An API that does not answer makes the deploy job red, but it does not roll the site back.

There is no rate limit for each visitor: one client can use up the day's calls. The site keeps working then, and only the API pauses.

## Decisions

| # | Decision | Why | Status |
|---|---|---|---|
| API-1 | A Pages function in the site's own project, not a separate Worker or a server | One deployment, one commit and one rollback for site and API; nothing new to create or pay | CLAUDE DECIDED |
| API-2 | Read-only for everyone but the maintainer, over files that are already public and runs of public tasks | Nothing to leak or back up: the record of a run is its bundle, on the maintainer's machine | CLAUDE DECIDED |
| API-3 | The pages do not depend on the API | 100,000 calls a day are shared by everybody; the site must not go down with them | CLAUDE DECIDED |
| API-4 | `Access-Control-Allow-Origin: *` | Public CC BY 4.0 data, no cookies, no credentials | CLAUDE DECIDED |
| API-5 | The local live service keeps `/api/*` without `v1` | It has no authentication and stays on the maintainer's machine ([live dashboard](../live-dashboard.md)) | CLAUDE DECIDED |
| API-6 | Live runs are stored; there are no accounts, and submissions start with an issue form on GitHub | [LIVE_RUNS.md](../roadmap/LIVE_RUNS.md), LIVE-1 to LIVE-11 | CLAUDE DECIDED, asked for by the owner on 2026-12-23 |
| API-7 | An episode publishes a short text for each step, the tool's name and the amounts, and not the arguments of the call | The tasks are public, the bank is fictional and the policies are scripts, so nothing is secret; but nothing on the site needs the arguments | CLAUDE DECIDED |
