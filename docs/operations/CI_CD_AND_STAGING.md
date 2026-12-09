# CI/CD and private staging

What ships today is the **static frontend** (`frontend/`, Vite/React reading the committed JSON exports).
The Python evaluation engine (`src/minilab`) is a **CLI**: it runs locally or in its container and is never
hosted. There is no backend API, database, queue or worker in this version, so none is deployed.

## 1. Architecture

```
pull request (any base) ──► CI: python · python-min · differential · frontend ─► e2e · data-integrity · security · docker
push to main ─────────────► same checks ─► deploy-staging (only if every check passed and
                                            vars.STAGING_DEPLOY_ENABLED == 'true')
                                            └─ deploys THIS run's frontend artifact as a Vercel preview
                                               deployment (protected by Vercel Authentication), then smoke-tests it
push to main ─────────────► Vercel GitHub integration (unchanged): public production site
```

- **Build once:** the `frontend` job builds `frontend/dist` and stamps `version.json`. That artifact is what the
  E2E job tests and what staging deploys; nothing is rebuilt for deployment.
- **Production is untouched:** it is still deployed by Vercel's GitHub integration from `main`. This workflow
  never passes `--prod`.
  Vercel's own build stamps `/version.json` with its commit (`frontend/vite.config.ts`), so the smoke test can check
  which commit production serves. Releases: `docs/operations/RELEASE.md`.
- **Zero-cost hosting (prepared):** the `deploy-cloudflare` job deploys the same artifact to a non-production
  Cloudflare Pages alias once `CLOUDFLARE_PAGES_PROJECT` is set (production only after an approved cutover). See [`docs/deployment/`](../deployment/DEPLOYMENT_GUIDE.md).

## 2. GitHub Actions checks (`.github/workflows/ci.yml`)

| Job name | What it checks | Required by the `main` ruleset |
|---|---|---|
| `Python tests (204)` | install with extras, byte-compile, import every module, `unittest` suite, tests leave the tree clean | **yes** (name kept byte-identical; "204" is historical) |
| `Frontend tests, typecheck, build` | `npm ci`, Vitest, `tsc`, production build, `version.json`, deploy allowlist, tree clean; uploads `frontend-dist` | **yes** |
| `Python tests (3.10 minimum)` | the suite on the declared minimum Python | recommended |
| `BankOps differential (historical versions unchanged)` | pull requests only: `scripts/bankops_differential.py` grades a fixed corpus (environments 0.1–0.6 × graders 0.2.0–0.8.0 × 8 scripted policies × 5 fault worlds; 6,440 episodes including recorded refusals, plus `grading.aggregate` of each of the 42 environment/grader cohorts: 6,482 rows) on the base commit and on the head, and fails on any type-aware difference. It does not cover the model adapter (no provider is called). New versions are not in the corpus; historical ones must never change (rule D3) | recommended |
| `Frontend E2E (Playwright)` | Chromium against the built artifact (`vite preview`) | recommended |
| `Protected data integrity` | `scripts/check_protected_data.py` against `data-integrity/protected-data.sha256` | recommended |
| `Security scan` | gitleaks (history + tree, redacted), pip-audit (blocking), npm audit (critical production advisories block; the rest are warnings) | recommended |
| `Docker build and container smoke` | builds both images, health-checked container, smoke test, offline harness run | recommended |
| `Deploy to private staging` | push to `main` only; see section 6 | no |

Standards: workflow token is `contents: read`; actions are pinned to commit SHAs (Dependabot updates them);
every job has a timeout; PR runs cancel superseded runs; staging deploys are serialised and never cancelled.

**Adding the recommended checks to the ruleset** (after their first green run on `main`; the pull-request-only
`BankOps differential` never runs on `main`, so add it after its first green pull-request run): Settings → Rules →
Rulesets → "main protection" → Require status checks → add the job names above exactly as written.

## 3. Protected historical data

`data-integrity/protected-data.sha256` records the SHA-256 of 46 committed files: `results/**` (raw experiment
results), `frontend/public/data/**` (published exports), `docs/experiments/**` (reports), `data/bank.json` and
`src/minilab/tasks.py` (benchmark dataset). The check hashes the committed bytes, so Linux CI and Windows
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

## 6. Private staging

**Where:** Vercel, in the existing project (`crystalknifes-projects/agent-reliability-lab`). Every deployment URL
(`*-crystalknifes-projects.vercel.app`) is protected by Vercel Authentication. Unauthenticated requests are
redirected to Vercel SSO; this was verified on 2026-12-01. Only the production domain is public. HTTPS, logs and
deployment history come from Vercel. There are no new accounts and no cost.

**Flow:** on each push to `main`, once every check passes, `deploy-staging` runs these steps:
1. It skips if `main` has already moved on, so a stale commit is never deployed.
2. It checks that the required secrets exist.
3. It downloads this run's `frontend-dist` and re-runs the allowlist check.
4. It packages the artifact for Vercel's Build Output API and runs `vercel deploy --prebuilt`. That creates a
   **preview** deployment; production is never targeted.
5. It smoke-tests the deployment:
   - an unauthenticated request must be refused;
   - the app shell, the deep-route fallback, `data/manifest.json` and every referenced asset must load;
   - `version.json` must report this commit;
   - the bundles must contain no credential-shaped strings.

A failed step fails the job (red), and earlier deployments are left untouched. The URL of each staging deployment
is recorded in GitHub → Environments → `staging`.

**What staging exposes:** the same content as the public production site, including the trajectory exports already
published there, but behind authentication. Internal evidence folders cannot ship, because the deploy allowlist
permits only `index.html`, `version.json`, `assets/*` and `data/*.json`.

### Secrets setup (names only; values never go in the repository or chat)

| Where | Name | Purpose |
|---|---|---|
| GitHub → Settings → Environments → **`staging`** (deployment branches: `main` only) | `VERCEL_TOKEN` | Vercel access token (Account Settings → Tokens; scope to the team; set an expiry) |
| same environment | `VERCEL_ORG_ID` | Vercel team ID (Team Settings → General) |
| same environment | `VERCEL_PROJECT_ID` | Project ID (Project Settings → General) |
| same environment | `VERCEL_AUTOMATION_BYPASS_SECRET` | Project Settings → Deployment Protection → *Protection Bypass for Automation*; lets the smoke test through Vercel Authentication |
| GitHub → Settings → Variables → Actions (repository) | `STAGING_DEPLOY_ENABLED` | set to `true` to turn staging deployment on |

Keep Vercel **Deployment Protection** on Standard Protection, which is the current setting. The smoke test fails if staging ever
answers unauthenticated requests.

## 7. Rollback

- **Bad change:** revert it on `main` through a PR. The revert passes CI and deploys a new staging deployment.
- **Immediate:** Vercel deployments are immutable. The previous staging deployment stays reachable at its own URL
  (GitHub → Environments → `staging` → deployment history). Nothing needs to be restored.
- **Production:** unchanged by this pipeline; use Vercel's dashboard (Instant Rollback) as before.

## 8. Health and version endpoints

| Endpoint | Where | Meaning |
|---|---|---|
| `/healthz` | container | nginx is serving (used by the Docker `HEALTHCHECK` and `compose up --wait`) |
| `/version.json` | container and Vercel | `{"service","commit","built_at", …}` of the deployed build |

## 9. Environment variables

| Name | Used by | Purpose |
|---|---|---|
| `GIT_SHA` | compose | image tag and `version.json` commit (default `dev`) |
| `FRONTEND_PORT` | compose | host port, bound to 127.0.0.1 (default 8080) |
| `E2E_BASE_URL` | Playwright | test an already-running site instead of `vite preview` |
| `SMOKE_BYPASS_SECRET`, `SMOKE_EXPECT_PRIVATE`, `SMOKE_HEALTHZ` | `scripts/ci/smoke_static_site.sh` | bypass header (never printed), require privacy, check `/healthz` |
| `STAGING_DEPLOY_ENABLED` | workflow (repository variable) | turn staging deployment on |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `OMNIROUTE_API_KEY`, `LOCAL_API_KEY`, `OPENAI_API_KEY` | harness model adapters | real-model runs only; pass at `docker run -e …` time. CI never uses them, and they are never built into images |

## 10. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Protected data integrity` fails with `modified:` | A protected file changed. Revert it, or for an approved change run `--write` and commit the manifest in the same PR. |
| `unlisted:` | A new file under `results/`, `frontend/public/data/` or `docs/experiments/`. Add it via `--write` once approved. |
| Tree-clean step fails | A test or build wrote into the repository. Make it write to a temporary directory. |
| `npm audit` warnings | Known advisories. Only critical advisories in production dependencies block. |
| `deploy-staging` skipped | `STAGING_DEPLOY_ENABLED` not `true`, the event is not a push to `main`, or a check failed. |
| "staging secrets missing" | Configure the `staging` environment secrets (section 6). |
| Smoke: "unauthenticated request was NOT refused" | Vercel Deployment Protection was weakened. Restore Standard Protection; the deployment must be treated as public. |
| Python import errors locally | Set `PYTHONPATH=src`; an editable install of another checkout may shadow this one. |
