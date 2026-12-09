# Zero-cost infrastructure audit

> [!NOTE]
> This is the audit as of 2026-12-09, before the move. Since then the site runs on Cloudflare Pages and Vercel is
> retired; see [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md#cutover) for the current state.

Audited 2026-12-09 at `bd51f74`, the production commit served by Vercel (`/version.json`). Every statement below comes
from the repository or a check run on that date. Provider terms were read from the providers' own documentation on
that date (see [`COST_AND_FREE_TIER_LIMITS.md`](COST_AND_FREE_TIER_LIMITS.md)).

## Summary

The deployed application is a **static single-page site**: 71 files, 2.5 MB, no server-side code. It needs a static
host with SPA fallback, response headers and TLS. It does **not** need a VM, a database, a cache, a queue, a
scheduler, authentication, object storage or a container runtime in production. The recommended replacement for
Vercel is therefore Cloudflare Pages (Free plan) deployed from the existing GitHub Actions pipeline. An Oracle Cloud VM
running PostgreSQL would add cost risk and operating work while hosting nothing the application uses.

## Existing architecture

| Component | What it is | Where it runs today | Needed in production hosting? |
|---|---|---|---|
| Observatory frontend (`frontend/`) | React 19 + TypeScript SPA, Vite 7, react-router 7 (client-side routes), Tailwind 4 | Vercel (GitHub integration builds `main`) | **Yes**, the only public component |
| Published data (`frontend/public/data/*.json`) | Experiment rows and trajectories, task catalogue, `finrel-results.json`; committed and protected by `data-integrity/` | Shipped inside the static build | Yes, as static files |
| Live runs dashboard API (`src/minilab/live/server.py`) | `http.server` + SQLite (`~/.arl/live/runs.sqlite`), JSON and Server-Sent Events | Maintainer's machine only | **No.** It has no authentication and refuses any non-loopback bind (`LOOPBACK_BINDS`); [`docs/live-dashboard.md`](../live-dashboard.md) says "Not deployed". On a static host the `/live` pages detect that there is no backend (`frontend/src/live/api.ts`). |
| Evaluation harness (`minilab.runner`, `minilab.finbench`, `minilab.bankops`) | Python batch CLIs; local models through a loopback OpenAI-compatible server | Maintainer's machine; CI runs scripted (offline) agents | No. A batch tool, not a service |
| Docker images (`docker/`, `compose.yaml`) | `frontend.Dockerfile` (static build served by unprivileged nginx on 8080, `/healthz`); `harness.Dockerfile` (offline evaluation) | CI (build plus container smoke test); local staging-like runs | Optional self-hosting fallback only |
| CI/CD (`.github/workflows/ci.yml`) | Python 3.13 and 3.10 tests, frontend tests/typecheck/build, Playwright E2E, protected-data check, security scan, Docker smoke, BankOps differential (PRs); opt-in private staging deploy to Vercel | GitHub-hosted runners (public repository) | Yes: builds and deploys |
| Releases | Tags and the public dataset archive with SHA-256 ([`docs/operations/RELEASE.md`](../operations/RELEASE.md)) | GitHub Releases | Unchanged |

## Requirement checklist

| # | Concern | Finding |
|---|---|---|
| 1 | Frontend framework, build, routing | Vite static build to `frontend/dist`; absolute base `/`; client-side routes need a fallback to `index.html` with status 200. Largest file 288 KB (Pages limit 25 MiB); 71 files (limit 20,000). |
| 2 | Backend frameworks, APIs | None deployed. Only the loopback-only live API described above. |
| 3 | Dockerfiles and Compose | Two images and `compose.yaml` (loopback port, read-only root, `cap_drop: ALL`, `no-new-privileges`, memory and CPU limits, health check). Base images pinned by digest. |
| 4 | PostgreSQL, migrations, pgvector | **None.** No SQL database, no embeddings, no vector search anywhere in the code. |
| 5 | Redis, queues, workers, schedulers | **None.** |
| 6 | Authentication, OAuth, SSO, callbacks | **None.** The site is public and anonymous; no cookies, no sessions. |
| 7 | Uploads, persistent storage, generated artifacts | No uploads. No runtime storage. Generated artifacts (records, exports) are committed through reviewed pull requests; run bundles stay on the maintainer's machine by design. |
| 8 | Environment variables and secrets | No runtime variables. Build: none required. Deployment: one Cloudflare API token and account ID (GitHub secrets). Model-provider keys exist only for local harness runs. See [`ENVIRONMENT_VARIABLES.md`](ENVIRONMENT_VARIABLES.md). |
| 9 | WebSocket, streaming, long-running connections | None in production. Server-Sent Events only in the local live API. |
| 10 | Vercel configuration | `frontend/vercel.json`: one SPA rewrite. Production is built by Vercel's GitHub integration; a Vite plugin stamps `/version.json` from Vercel's commit variables. The CI `deploy-staging` job (opt-in) uploads protected previews. |
| 11 | GitHub Actions | One workflow, `ci.yml`; actions pinned to commit SHAs; required checks "Python tests (204)" and "Frontend tests, typecheck, build" on the `main` ruleset. |
| 12 | Monitoring, logging, health checks | `scripts/ci/smoke_static_site.sh` (app shell, SPA fallback, data, `/version.json` commit, assets, credential scan); nginx JSON access logs and `/healthz` in the container image. No server logs exist on a static host. |

## Deployment dependency map

```text
 git (GitHub, main) ──► GitHub Actions (all checks) ──► frontend/dist artifact (allowlisted, stamped)
                                                         │
                                                         ├─► static host: HTML, JS, CSS, JSON (CDN + TLS)   ◄── browsers
                                                         └─► container image (fallback / local staging)

 needs persistent compute ........ nothing
 needs persistent storage ........ nothing at runtime (git and GitHub Releases hold everything)
 needs scheduled execution ....... nothing
 needs server-side processing .... nothing
```

## Runtime and resource requirements

| Resource | Requirement |
|---|---|
| Compute at request time | None (static files) |
| Storage | 2.5 MB per deployment |
| Bandwidth | Proportional to visitors; each full visit loads well under 1 MB of JS/CSS plus the JSON an experiment page needs |
| Build | One Node 24 build per CI run (about a minute on a GitHub-hosted runner) |
| TLS, CDN, SPA fallback, response headers | Required |

## ARM64 compatibility

The selected host runs no customer compute, so the target needs no ARM64 support. For the self-hosting fallback
(for example an Ampere A1 VM), both images were built for `linux/arm64` and tested; results are in
[`ZERO_COST_TARGET_ARCHITECTURE.md`](ZERO_COST_TARGET_ARCHITECTURE.md#arm64-results). The Python harness is pure
standard library; the frontend build uses Node and esbuild/rollup binaries that ship for arm64.

## Candidate free hosts

| Option | Fit |
|---|---|
| **Cloudflare Pages (Free)** | Static hosting with SPA fallback by default, `_headers` file, automatic TLS on `*.pages.dev`, preview deployments with `noindex`, instant rollback. Direct upload from CI. |
| GitHub Pages | No extra account, but no custom response headers and no SPA fallback (a `404.html` trick serves deep links with status 404), no preview deployments. |
| Oracle Cloud Always Free (Ampere A1) | Runs the existing nginx image, but the VM would be idle by Oracle's definition and may be reclaimed; requires patching, firewall, TLS and backup work; sign-up asks for a payment card. Nothing in the application needs it. |
| Vercel Hobby (current) | Already free; kept running and untouched as the rollback option. |

## Migration risks

| Risk | Mitigation |
|---|---|
| Behaviour differs between hosts (routing, headers, caching) | The same smoke test gates every host; local Pages emulation (`wrangler pages dev`) passed it, and headers were checked. |
| A broken deploy reaches production | Until the approved cutover, `main` deploys only to a non-production `staging` alias. After it, only the artifact that passed every check in the same run is deployed; production is smoke-tested and, when an earlier production deployment exists, rolled back automatically. A first deployment or a failed rollback call can leave the broken version live, so the job then fails with an explicit error and the operator checks production ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md)). |
| Free-tier terms change | Recorded with dates in [`COST_AND_FREE_TIER_LIMITS.md`](COST_AND_FREE_TIER_LIMITS.md); Vercel and the container image remain fallbacks. |
| API token leak | Token scoped to Pages edit on one account; a GitHub environment secret limited to `main`, given only to the steps that call Cloudflare; never printed; rotation documented. |
| Links in the README, citation and repository homepage point at Vercel | Changed only at cutover, with your approval. |

## Recommendation

Cloudflare Pages for hosting, GitHub Actions for build, test and deployment, and Vercel kept live until the cutover is
approved. Details: [`ZERO_COST_TARGET_ARCHITECTURE.md`](ZERO_COST_TARGET_ARCHITECTURE.md).
