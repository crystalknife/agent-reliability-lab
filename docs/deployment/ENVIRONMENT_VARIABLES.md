# Environment variables and secrets

The deployed pages have **no runtime configuration**: they are static files. Only the API's live runs have two settings in the Pages
project, below. Nothing here is ever built into the frontend bundle; `scripts/ci/check_deploy_artifact.py` fails the build if a credential-shaped string appears in it.

## Deployment (GitHub)

| Name | Kind | Used by | Value | Notes |
|---|---|---|---|---|
| `CLOUDFLARE_PAGES_PROJECT` | Repository **variable** | `deploy-cloudflare`, `preview-cloudflare` | The Pages project name | The on/off switch: unset means both jobs are skipped |
| `CLOUDFLARE_PRODUCTION_ENABLED` | Repository **variable** | `deploy-cloudflare` | `true` only after the approved cutover | Unset: `main` deploys to the non-production `staging` alias |
| `CLOUDFLARE_PREVIEWS_ENABLED` | Repository **variable** | `preview-cloudflare` | `true` to deploy pull request previews | Read the warning in [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md#previews) first |
| `CLOUDFLARE_API_TOKEN` | **Environment secret** in `cloudflare` (deployment branches: `main`), and in `cloudflare-preview` only if previews are enabled | Only the steps that call Cloudflare (Wrangler and `scripts/ci/cloudflare_pages.py`) | API token with *Account · Cloudflare Pages · Edit* on one account | Never printed; rotate as in [`OPERATIONS_RUNBOOK.md`](OPERATIONS_RUNBOOK.md#rotate-the-api-token) |
| `CLOUDFLARE_ACCOUNT_ID` | Repository **variable** | both Cloudflare jobs | 32-character account ID | An identifier, not a credential |
| `WRANGLER_SEND_METRICS` | Set in the workflow | Wrangler | `false` | Turns off Wrangler's usage telemetry |

`CLOUDFLARE_API_BASE` exists only for the unit tests of `scripts/ci/cloudflare_pages.py`; the script accepts only
https, or http on 127.0.0.1.

## Live runs (optional)

Set up as in [`PUBLIC_API.md`](PUBLIC_API.md#switch-it-on-once-the-owner). Without them the site has no live runs.

| Name | Kind | Used by | Value |
|---|---|---|---|
| `LIVE` | D1 binding of the Pages project | `/api/v1/live` | The database `arl-live` |
| `LIVE_KEY_SHA256` | Secret of the Pages project | `/api/v1/live` | SHA-256 of the key, never the key |
| `ARL_LIVE_KEY` | Environment variable on the maintainer's machine; secret of the GitHub environment `live-runs` | `python -m minilab.live.publish`, `live-run.yml` | The key: at least 32 random characters |

## Build

| Name | Used by | Notes |
|---|---|---|
| `GITHUB_SHA`, `GITHUB_REF`, `GITHUB_RUN_ID` | CI frontend job | Stamped into `/version.json` |
| `E2E_BASE_URL` | Playwright | Optional target for the E2E tests |
| `ARL_LIVE_API` | Vite dev server | Development only: where `/api` is proxied |

## Local harness only (never in hosting)

Model-provider keys are read by the evaluation harness on the maintainer's machine and are never needed by, or given
to, any hosting provider or deployment job: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`,
`OPENROUTER_API_KEY` (with optional `OPENROUTER_REFERER`, `OPENROUTER_TITLE`), `OMNIROUTE_API_KEY`, `LOCAL_API_KEY`.
Paid model calls need owner approval ([`docs/security/SEC-1.md`](../security/SEC-1.md)).
