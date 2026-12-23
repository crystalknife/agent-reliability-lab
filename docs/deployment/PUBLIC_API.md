# The public API

The website's backend: `https://agent-reliability-lab.pages.dev/api/v1`. Read-only JSON, no key, open to any website. It serves
the published results and replays recorded episodes. It has no storage, no secrets and no user data, and it costs ₹0.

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

An error is `{"error": "…"}` with 400 (a bad value), 404 (no such thing) or 405 (not `GET`, `HEAD` or `OPTIONS`). Answers may be
cached for five minutes.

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

## Limits

| | Free plan | This API |
|---|---|---|
| Requests | 100,000 a day for the account, reset at midnight UTC. Static files are free, unlimited and not counted | One call for the home page's health line, one for each episode played |
| Processor time | 10 ms for each request. Waiting does not count | Under 1 ms to read and write the largest file, measured with Node on a PC |
| Over the limit | The function does not run until the next day: Cloudflare sends its error 1027 or, if the project is set to fail open, the site's own page. It does not bill. A client should check that the answer is JSON | The site stays up: pages read static files, and a replay goes on from the page's own copy |

A deployment checks the API last. An API that does not answer makes the deploy job red, but it does not roll the site back.

There is no rate limit for each visitor: one client can use up the day's calls. The site keeps working then, and only the API pauses.

## Decisions

| # | Decision | Why | Status |
|---|---|---|---|
| API-1 | A Pages function in the site's own project, not a separate Worker or a server | One deployment, one commit and one rollback for site and API; nothing new to create or pay | CLAUDE DECIDED |
| API-2 | Read-only, over files that are already public | Nothing to leak, abuse or back up | CLAUDE DECIDED |
| API-3 | The pages do not depend on the API | 100,000 calls a day are shared by everybody; the site must not go down with them | CLAUDE DECIDED |
| API-4 | `Access-Control-Allow-Origin: *` | Public CC BY 4.0 data, no cookies, no credentials | CLAUDE DECIDED |
| API-5 | The local live service keeps `/api/*` without `v1` | It has no authentication and stays on the maintainer's machine ([live dashboard](../live-dashboard.md)) | CLAUDE DECIDED |
| API-6 | No submissions, no accounts and no stored runs | They need a database, keys and rules for outside data | OWNER decides |
| API-7 | An episode publishes a short text for each step, the tool's name and the amounts, and not the arguments of the call | The tasks are public, the bank is fictional and the policies are scripts, so nothing is secret; but nothing on the site needs the arguments | CLAUDE DECIDED |
