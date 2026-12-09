# Deployment guide

How the site gets from a commit to Cloudflare Pages, and how the move off Vercel is staged. Architecture:
[`ZERO_COST_TARGET_ARCHITECTURE.md`](ZERO_COST_TARGET_ARCHITECTURE.md). One-time setup:
[`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md).

## What runs when

| Event | Jobs (`.github/workflows/ci.yml`) | Deploys |
|---|---|---|
| Pull request from a branch of this repository | every check; then **Cloudflare Pages preview** | `https://pr-<n>.<host>` (never production) |
| Pull request from a fork, or from Dependabot | every check | Nothing (no secrets are given to these runs) |
| Push to `main` | every check; then **Deploy to Cloudflare Pages (production)** (and, if enabled, the Vercel staging job) | `https://<host>` |
| Manual run of CI on `main` (`gh workflow run ci.yml --ref main`) | same as a push | `https://<host>` |
| Any other branch | — | Nothing |

Both Cloudflare jobs are skipped until the repository variable `CLOUDFLARE_PAGES_PROJECT` is set.

## The production job, step by step

1. **Waits for every check**: Python 3.13 and 3.10 tests, frontend tests, typecheck and build, Playwright E2E,
   protected data, security scan, Docker build and container smoke.
2. **Stale-commit guard** (`scripts/ci/staging_head_guard.sh`): if `main` has moved on, this run deploys nothing;
   a failed lookup fails the job.
3. **Records the live production deployment** (`scripts/ci/cloudflare_pages.py current`): its id, commit and the
   project's `pages.dev` host. This is the rollback target.
4. **Downloads the artifact built and tested in this run** and re-runs the allowlist and credential check
   (`scripts/ci/check_deploy_artifact.py`). The deployed bytes are the tested bytes; nothing is rebuilt.
5. **Deploys** with `wrangler pages deploy --branch main --commit-hash <sha>` (Wrangler pinned to an exact version).
6. **Smoke-tests production** (`scripts/ci/smoke_static_site.sh`): app shell, SPA fallback on a deep route, data
   manifest, `/version.json` commit equal to this run's commit, every asset, and a credential scan of the bundles.
   Up to six attempts, 10 s apart, while the new deployment propagates.
7. **On failure after the deploy step**, rolls production back to the deployment recorded in step 3 through the
   Cloudflare API, smoke-tests the restored version against its own commit, and **fails the job either way**. A
   failed deployment is never reported as successful.

Deployments run one at a time (`concurrency: cloudflare-production`) and are never cancelled half-way.

## Versioning

Every deployment is immutable and carries its git commit: in Cloudflare's deployment list (`--commit-hash`) and in
`/version.json` (stamped by the CI frontend job). There is no container image or registry: the unit of deployment is
the static artifact of one commit.

## Previews

`preview-cloudflare` deploys the same tested artifact under the branch alias `pr-<number>` and smoke-tests it. Pages
serves previews with `X-Robots-Tag: noindex`. A preview can never become production: production comes only from the
production job on `main`.

## Cutover

**Nothing below has been done.** Each numbered step changes a public link or platform and needs your separate
approval.

Stage 0, prepared in this branch: workflow jobs, helper scripts, `_headers`, documentation.

Stage 1, parallel run (after [`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md)):
- the first production deploy to `<host>`; the job's smoke test passes;
- compare with Vercel: both serve the same `/version.json` commit, and every file is byte-identical:
  ```bash
  for f in index.html data/manifest.json data/finrel-results.json; do
    diff <(curl -s https://agent-reliability-minilab.vercel.app/$f) <(curl -s https://<host>/$f) && echo "same $f"
  done
  ```
- open the main pages in a browser (home, experiments, an experiment's trials, `/finrel`, `/live` showing "no
  backend");
- test rollback once on purpose ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md#rehearsal)).

Stage 2, switch the public links (approval needed): change the live-site URL in `README.md`, `CITATION.cff`,
`pyproject.toml` (Homepage), `frontend/README.md` if present, and the repository homepage
(`gh repo edit --homepage https://<host>/`). Nothing involves DNS, because no custom domain exists.

Stage 3, retire Vercel (approval needed, and not before Stage 2 has run cleanly for a while): disconnect the Vercel
GitHub integration, then decide whether to keep the Vercel project as a cold fallback or delete it. Remove
`frontend/vercel.json`, the Vite `vercelVersion()` plugin and the `deploy-staging` job only after the project is gone.

Until Stage 3, Vercel keeps serving `agent-reliability-minilab.vercel.app` from `main`, exactly as today.
