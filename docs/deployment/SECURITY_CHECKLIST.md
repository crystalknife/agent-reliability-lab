# Deployment security checklist

Review of the zero-cost deployment (2026-12-09). "N/A" means the selected architecture has no such component; it is
listed so the absence is deliberate, not overlooked.

| Area | Status | Control |
|---|---|---|
| SSH keys | N/A | No servers, so no SSH. |
| Cloud firewall | N/A | No origin server and no open ports; Cloudflare serves static files and one function (the public API). |
| Least privilege | ✅ | Cloudflare token: *Account · Cloudflare Pages · Edit* on one account, nothing else. Workflow `permissions: contents: read`. The Cloudflare jobs check out code with `persist-credentials: false`. |
| Who can deploy | ✅ | Only the `deploy-cloudflare` job, only on `main` (push or manual run), only after every check, only if the commit is still the head of `main`; it deploys production since the owner's cutover of 2026-12-09, and only the `staging` alias when that switch is off. The token is an environment secret of `cloudflare`, whose deployment branches are limited to `main`, so pull request runs cannot read it; it is given only to the steps that call Cloudflare. Optional required reviewers on that environment. |
| Pull request previews | ⚠️ off by default | Cloudflare tokens cannot be limited to preview branches, so a preview token could deploy production, and a pull request controls the code its job runs. Previews are a separate opt-in (`CLOUDFLARE_PREVIEWS_ENABLED`) using the `cloudflare-preview` environment, which must have required reviewers. Forks and Dependabot are always skipped. |
| Database isolation | ✅ | One D1 database, reachable only through the API's function (a binding, no address and no password). It holds only live runs of public tasks: names, counts and outcomes. |
| Secret storage | ✅ | GitHub Actions secrets; never in git, images or the frontend bundle. `check_deploy_artifact.py` fails any artifact containing a credential-shaped string (including `_headers`); the smoke test scans the deployed bundles too. |
| Secret exposure in logs | ✅ | `cloudflare_pages.py` never prints the token or API response bodies (tested); Wrangler reads the token from the environment; GitHub masks secrets. |
| Secret rotation | ✅ documented | [`OPERATIONS_RUNBOOK.md`](OPERATIONS_RUNBOOK.md#rotate-the-api-token); give the token an expiry date. |
| CORS | ✅ accepted | Pages adds `Access-Control-Allow-Origin: *`. The site serves public CC BY 4.0 data and has no credentials or cookies, so cross-origin reads expose nothing private. |
| Public API | ✅ | `/api/v1` ([`PUBLIC_API.md`](PUBLIC_API.md)) answers `GET`, `HEAD` and `OPTIONS`; only a live run can also be written (`PUT`, `DELETE`), with the maintainer's key, of which the site has the SHA-256 only. The site itself checks what is sent: the suite's digest against the published suites, each field against a list, and all of it for paths, keys, long texts and size. Live runs, of public tasks only, are the only thing stored. An id is looked up in the published data and never becomes part of a path. Unknown filters and values are refused. An internal error is logged at Cloudflare and answered without its reason. All tested (`worker.test.ts`). |
| CSRF | N/A | No sessions or cookies. The only writes (a live run) need the maintainer's key in a header, which a browser never sends by itself. |
| Authentication callbacks | N/A | No sign-in for visitors. Publishing a live run needs the maintainer's key; the local dashboard has no authentication and stays loopback-only. |
| TLS | ✅ | Automatic certificates on `*.pages.dev`. The `.dev` top-level domain is on the browsers' HSTS preload list, so browsers only connect over HTTPS. |
| Security headers | ✅ | `_headers`: `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` (verified locally with `wrangler pages dev`). Same set as the nginx image. The API sets them itself, because `_headers` does not apply to functions. No CSP yet, as on every host today. |
| Container privileges | ✅ (fallback only) | The nginx image runs as uid 101 with a read-only root, `cap_drop: ALL`, `no-new-privileges`, memory and CPU limits, port bound to 127.0.0.1 (`compose.yaml`). Verified on arm64. |
| Public storage exposure | ✅ | Only allowlisted files ship (`index.html`, `version.json`, `_headers`, `_worker.js`, `_routes.json`, hashed assets, `data/*.json`). Pages consumes `_headers` and `_worker.js` and does not serve them. Previews are public by design, with `noindex`. |
| Backup encryption | ✅ | Repository bundles encrypted with AES-256 (GnuPG) before leaving the machine ([`BACKUP_AND_RESTORE.md`](BACKUP_AND_RESTORE.md)). |
| Dependency vulnerabilities | ✅ | Existing CI: `pip-audit` (blocking), `npm audit` (blocking on critical production advisories), gitleaks. Actions pinned to commit SHAs; Wrangler pinned to an exact version (`4.172.1`). |
| Supply chain of Wrangler | ⚠️ accepted | `npx --yes wrangler@4.172.1` downloads from npm in the deploy jobs, without a lockfile hash. It handles the token, so update the pin only deliberately and read the release notes. |
| Rate limiting | ⚠️ accepted | Static files are unlimited. The public API has only the account's daily quota, so one client can use it up; the API then pauses until midnight UTC, the site stays up and nothing is billed. |
| Log redaction | ✅ | No server logs are kept; the API logs only internal errors, never a visitor's data. The fallback nginx image logs method, path, status and timing only (no query strings, headers or bodies). |
| Tenant isolation | N/A | Single public site, no tenants. |
| Never exposed | ✅ | No PostgreSQL, Redis, admin ports, Docker daemon API or private monitoring exist. The live API refuses non-loopback binds. |

## Residual risks

- A leaked token allows publishing or rolling back the site (not reading other account data). Response: revoke in
  Cloudflare, roll back, rotate ([`OPERATIONS_RUNBOOK.md`](OPERATIONS_RUNBOOK.md)).
- Anyone with write access to the repository can change the workflow and therefore use the secrets. This is the same
  trust model as any workflow that uses secrets; protect `main` and keep collaborators few.
