# CI/CD and staging

What ships today is the **static frontend** (`frontend/`, Vite/React reading the committed JSON exports).
The Python evaluation engine (`src/minilab`) is a **CLI**: it runs locally or in its container and is never
hosted. The frontend's artifact also holds the [public API](../deployment/PUBLIC_API.md) (`_worker.js`, a Cloudflare Pages
function on `/api/v1`), which keeps the published live runs in one free D1 database. There is no queue and no other server.

## 1. Architecture

```
pull request (any base) ──► CI: python · python-min · differential · frontend ─► e2e · data-integrity · security · docker
push to main / manual run ► same checks ─► deploy-cloudflare (only if every check passed)
                                            └─ deploys THIS run's frontend artifact to Cloudflare Pages, smoke-tests it,
                                               and rolls production back if the smoke test fails
```

- **Build once:** the `frontend` job builds `frontend/dist` and stamps `version.json`. That artifact is what the
  E2E job tests and what Cloudflare Pages serves; nothing is rebuilt for deployment.
- **Production:** `https://agent-reliability-lab.pages.dev`, deployed only by `deploy-cloudflare` from `main`
  (`CLOUDFLARE_PRODUCTION_ENABLED=true`). Staging alias: `https://staging.agent-reliability-lab.pages.dev`, used when
  production is switched off. Full guide: [`docs/deployment/`](../deployment/DEPLOYMENT_GUIDE.md). Releases:
  `docs/operations/RELEASE.md`.
- Vercel hosted the site until 2026-12-09 and has been retired.

## 2. GitHub Actions checks (`.github/workflows/ci.yml`)

| Job name | What it checks | Required by the `main` ruleset |
|---|---|---|
| `Python tests (204)` | install with extras, byte-compile, import every module, `unittest` suite, tests leave the tree clean | **yes** (name kept byte-identical; "204" is historical) |
| `Frontend tests, typecheck, build` | `npm ci`, Vitest, `tsc`, production build, `version.json`, deploy allowlist, tree clean; uploads `frontend-dist` | **yes** |
| `Python tests (3.10 minimum)` | the suite on the declared minimum Python | recommended |
| `BankOps differential (historical versions unchanged)` | pull requests only: `scripts/bankops_differential.py` grades a fixed corpus (every environment, 0.1–0.11, × every grader, 0.2.0–0.14.0, × 8 scripted policies × 5 fault worlds, with refusals recorded, plus `grading.aggregate` of each environment/grader cohort) on the base commit and on the head, and fails on any type-aware difference. It does not cover the model adapter (no provider is called). A pull request that introduces a version lists it in the script (`INTRODUCED_ENVS`, `INTRODUCED_GRADERS`), and its rows are reported as new. **The next pull request has to empty those lists**, so that they are compared like all others (rule D3) | recommended |
| `Frontend E2E (Playwright)` | Chromium against the built artifact (`vite preview`) | recommended |
| `Protected data integrity` | `scripts/check_protected_data.py` against `data-integrity/protected-data.sha256`; `scripts/ci/check_private_data.py`: no private suite, held-out spec or held-out seed is committed | recommended |
| `Security scan` | gitleaks (history + tree, redacted), pip-audit (blocking), npm audit (critical production advisories block; the rest are warnings) | recommended |
| `Docker build and container smoke` | builds both images, health-checked container, smoke test, offline harness run | recommended |
| `Deploy to Cloudflare Pages` | push to `main` or a manual run on `main`; see section 6 | no |
| `Cloudflare Pages preview` | same-repository pull requests, only if previews are enabled | no |

The [review site](REVIEW_SITE.md) has its own workflow, `review-site.yml`: pull requests build it and test it in a browser, and `main` puts it on GitHub
Pages once the variable `REVIEW_RECEIVER_URL` is set. The main site has the same review at `/review/`: `npm run build` makes both.

Two more workflows are started by hand and call no model:

| Workflow | What it does | Needs, once |
|---|---|---|
| `Live run` (`live-run.yml`) | Plays a scripted policy on a public suite and shows it on `/live` | The environment `live-runs` with the secret `ARL_LIVE_KEY` ([PUBLIC_API.md](../deployment/PUBLIC_API.md#switch-it-on-once-the-owner)) |
| `Publish to PyPI` (`pypi.yml`) | Takes the package of a GitHub release, tries it and puts that same file on PyPI | Set up on 2026-12-24: a trusted publisher in the owner's PyPI account, and the environment `pypi` ([RELEASE.md](RELEASE.md)) |

Standards: workflow token is `contents: read`; actions are pinned to commit SHAs (Dependabot updates them);
every job has a timeout; PR runs cancel superseded runs; deployments are serialised and never cancelled.

**Adding the recommended checks to the ruleset** (after their first green run on `main`; the pull-request-only
`BankOps differential` never runs on `main`, so add it after its first green pull-request run): Settings → Rules →
Rulesets → "main protection" → Require status checks → add the job names above exactly as written.

## 3. Protected historical data

`data-integrity/protected-data.sha256` records the SHA-256 of every protected file: `results/**` (raw experiment
results and published entries), `frontend/public/data/**` (published exports), `docs/experiments/**` (reports), the FinRel specs and
fixtures, the Meridian fixtures and suites, the recorded historical runs, `data/bank.json` and `src/minilab/tasks.py`. The check hashes the committed bytes, so Linux CI and Windows
checkouts agree. It fails on any modified, deleted or unlisted protected file.

An intended change, such as a new experiment's results, must update the manifest **in the same PR**, so the change
is explicit in review:

```bash
python scripts/check_protected_data.py --write   # only for an approved change
```

No CI job runs the exporter (`npm run data`) or any experiment; tree-clean steps fail a job that writes files.

## 4. Local development

```powershell
# Python (stdlib core; extras only for hosted adapters / LangChain)
$env:PYTHONPATH = "src"           # an editable install elsewhere may otherwise shadow this checkout
python -m unittest discover -s tests
python scripts/check_protected_data.py

# Frontend
cd frontend
npm ci
npm test; npm run typecheck; npm run build
npm run e2e                       # Playwright against dist/ (uses the installed Chrome locally)
```

## 5. Docker

| Image | Dockerfile | Runtime |
|---|---|---|
| `arl-frontend` | `docker/frontend.Dockerfile` (node build stage → `nginx-unprivileged`) | uid 101, port 8080, `/healthz`, JSON access log, security headers, SPA fallback |
| `arl-harness` | `docker/harness.Dockerfile` (`python:3.13-slim`) | uid 10001, offline scripted evaluation by default, outputs to the `/out` volume |

```bash
GIT_SHA=$(git rev-parse HEAD) docker compose up -d --wait frontend   # http://127.0.0.1:8080 (loopback only)
docker compose run --rm harness                                      # offline, network disabled
bash scripts/ci/smoke_static_site.sh http://127.0.0.1:8080
docker compose down --volumes
```

- **Build context:** `.dockerignore` is an allowlist. Only `src/`, `data/bank.json`, `pyproject.toml`, `frontend/` and
  `docker/` are sent; `results/`, docs, `API_KEYS/`, `.env*` and evidence folders never reach a build.
- **Runtime hardening:** base images are pinned by digest. Compose runs both services read-only, with all capabilities
  dropped, `no-new-privileges` and CPU/memory limits.

## 6. Deployment (Cloudflare Pages)

**Where:** Cloudflare Pages project `agent-reliability-lab` on the Free plan. HTTPS, the CDN, deployment history and
rollback come from Cloudflare. Setup, switches and secrets: [`docs/deployment/CLOUDFLARE_SETUP.md`](../deployment/CLOUDFLARE_SETUP.md).

**Flow:** once every check passes, `deploy-cloudflare` runs these steps:
1. It skips if `main` has already moved on, so a stale commit is never deployed.
2. It records the live production deployment (the rollback target).
3. It downloads this run's `frontend-dist`, re-runs the allowlist check and deploys it with Wrangler.
4. It smoke-tests the target: the app shell, the deep-route fallback, `data/manifest.json` and every referenced asset
   must load; `version.json` must report this commit; the bundles must contain no credential-shaped strings.
5. On a failed production smoke test it rolls back to the recorded deployment, verifies it, and fails the job.
6. It checks the public API. A failure there fails the job and rolls nothing back.

The token is the `cloudflare` environment secret (deployment branches: `main` only) and reaches only the steps that
call Cloudflare. Only allowlisted files can ship (`index.html`, `version.json`, `_headers`, `_worker.js`, `_routes.json`, `assets/*`, `data/*.json`).

## 7. Rollback

- **Bad change:** revert it on `main` through a PR; CI deploys the revert.
- **Immediate:** Cloudflare keeps every deployment; roll back in the dashboard or with
  `scripts/ci/cloudflare_pages.py rollback <id>` ([`ROLLBACK_PROCEDURE.md`](../deployment/ROLLBACK_PROCEDURE.md)).

## 8. Health and version endpoints

| Endpoint | Where | Meaning |
|---|---|---|
| `/healthz` | container | nginx is serving (used by the Docker `HEALTHCHECK` and `compose up --wait`) |
| `/version.json` | container and Cloudflare Pages | `{"service","commit","built_at", …}` of the deployed build |

## 9. Environment variables

| Name | Used by | Purpose |
|---|---|---|
| `GIT_SHA` | compose | image tag and `version.json` commit (default `dev`) |
| `FRONTEND_PORT` | compose | host port, bound to 127.0.0.1 (default 8080) |
| `E2E_BASE_URL` | Playwright | test an already-running site instead of `vite preview` |
| `SMOKE_HEALTHZ` | `scripts/ci/smoke_static_site.sh` | also check `/healthz` (container image) |
| `CLOUDFLARE_*` | workflow (repository variables, `cloudflare` environment secret) | see [`ENVIRONMENT_VARIABLES.md`](../deployment/ENVIRONMENT_VARIABLES.md) |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `OMNIROUTE_API_KEY`, `LOCAL_API_KEY`, `OPENAI_API_KEY` | harness model adapters | real-model runs only; pass at `docker run -e …` time. CI never uses them, and they are never built into images |

## 10. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Protected data integrity` fails with `modified:` | A protected file changed. Revert it, or for an approved change run `--write` and commit the manifest in the same PR. |
| `unlisted:` | A new file under `results/`, `frontend/public/data/` or `docs/experiments/`. Add it via `--write` once approved. |
| Tree-clean step fails | A test or build wrote into the repository. Make it write to a temporary directory. |
| `npm audit` warnings | Known advisories. Only critical advisories in production dependencies block. |
| `Deploy to Cloudflare Pages` skipped | `CLOUDFLARE_PAGES_PROJECT` unset, the run is not on `main`, a check failed, or `main` moved on. |
| Deploy job red | Read [`OPERATIONS_RUNBOOK.md`](../deployment/OPERATIONS_RUNBOOK.md#incidents): it may have rolled back, or the failed version may be live. |
| Python import errors locally | Set `PYTHONPATH=src`; an editable install of another checkout may shadow this one. |
