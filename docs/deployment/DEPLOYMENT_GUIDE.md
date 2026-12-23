# Deployment guide

How the site gets from a commit to Cloudflare Pages, and how the move off Vercel was staged (completed 2026-12-09). Architecture:
[`ZERO_COST_TARGET_ARCHITECTURE.md`](ZERO_COST_TARGET_ARCHITECTURE.md). One-time setup:
[`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md).

## Switches (repository variables)

| Variable | Unset (default) | Set |
|---|---|---|
| `CLOUDFLARE_PAGES_PROJECT` | Both Cloudflare jobs are skipped | `main` deploys to Cloudflare |
| `CLOUDFLARE_PRODUCTION_ENABLED` | `main` deploys to the **non-production** alias `https://staging.<host>` | `true`: `main` deploys **production** `https://<host>`, with automatic rollback. Set only at the approved cutover |
| `CLOUDFLARE_PREVIEWS_ENABLED` | No pull request previews | `true`: same-repository pull requests get `https://pr-<n>.<host>` (see the warning under [Previews](#previews)) |

Production is a separate, owner-approved switch. The repository's review rules (`.coderabbit.yaml`) allow only the
`deploy-cloudflare` job, behind this switch, to target production; the owner approved that cutover on 2026-12-09.

## What runs when

| Event | Jobs (`.github/workflows/ci.yml`) | Deploys |
|---|---|---|
| Push to `main`, or a manual run of CI on `main` (`gh workflow run ci.yml --ref main`) | every check; then **Deploy to Cloudflare Pages** | `staging.<host>`, or `<host>` once production is enabled |
| Pull request from a branch of this repository | every check; then **Cloudflare Pages preview** if previews are enabled | `pr-<n>.<host>` (never production) |
| Pull request from a fork, or from Dependabot | every check | Nothing (no secrets are given to these runs) |
| Any other branch | — | Nothing |

## The deploy job, step by step

1. **Waits for every check**: Python 3.13 and 3.10 tests, frontend tests, typecheck and build, Playwright E2E,
   protected data, security scan, Docker build and container smoke.
2. **Stale-commit guard** (`scripts/ci/staging_head_guard.sh`): if `main` has moved on, this run deploys nothing
   (the job is green but every deploy step shows as skipped); a failed lookup fails the job.
3. **Records the live production deployment** and the project's `pages.dev` host
   (`scripts/ci/cloudflare_pages.py current`). This is the rollback target.
4. **Chooses the target**: branch `staging` (alias `staging.<host>`), or branch `main` (production) when
   `CLOUDFLARE_PRODUCTION_ENABLED` is `true`. The job summary names the URL.
5. **Downloads the artifact built and tested in this run** and re-runs the allowlist and credential check
   (`scripts/ci/check_deploy_artifact.py`). The deployed bytes are the tested bytes; nothing is rebuilt.
6. **Deploys** with `wrangler pages deploy --branch <target> --commit-hash <sha>` (Wrangler pinned to an exact
   version; at most 8 minutes).
7. **Smoke-tests the target** (`scripts/ci/smoke_static_site.sh`): app shell, SPA fallback on a deep route, data
   manifest, `/version.json` commit equal to this run's commit, every asset, and a credential scan of the bundles.
   Up to six attempts, 10 s apart, at most 6 minutes.
8. **Production only, on failure after the deploy step:** rolls production back to the deployment recorded in step 3
   through the Cloudflare API, smoke-tests the restored version against its own commit, and **fails the job either
   way** (at most 10 minutes; the job limit of 30 minutes leaves room for it). If there is no earlier production
   deployment, or the rollback call fails, the job says so and production may be serving the failed version: follow
   [`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md). A failed staging deploy just fails the job; staging is not
   production.
9. **Checks the [public API](PUBLIC_API.md) last** (the same script with `SMOKE_API=1`): its commit, a refused address and a streamed
   episode. A failure makes the job red ("Public API not working") and rolls nothing back: the site works without the API, and
   visitors can use up its free calls of the day.

The API token is given only to the steps that call Cloudflare (3, 6, 8), from the `cloudflare` environment, whose
deployment branches are limited to `main`. Deployments run one at a time (`concurrency: cloudflare-deploy`) and are
never cancelled half-way.

## Versioning

Every deployment is immutable and carries its git commit: in Cloudflare's deployment list (`--commit-hash`) and in
`/version.json` (stamped by the CI frontend job). There is no container image or registry: the unit of deployment is
the static artifact of one commit.

## Previews

`preview-cloudflare` deploys the same tested artifact under the branch alias `pr-<number>` and smoke-tests it; Pages
serves previews with `X-Robots-Tag: noindex`.

**Warning.** Cloudflare API tokens cannot be limited to preview branches. The token this job receives could deploy
production, and a pull request controls the code the job runs (including the workflow file itself). Enable previews
only with **required reviewers** on the `cloudflare-preview` environment, so you approve each preview run before it
receives the token, and only for collaborators you trust.

## Cutover

| Stage | Status |
|---|---|
| 0. Repository | Done (PR #51, merged as `aaf8826`) |
| 1. Non-production endpoint | **Done 2026-12-09:** `staging.agent-reliability-lab.pages.dev` deployed by CI; every shipped file byte-identical to Vercel at `aaf8826` |
| 2. Cloudflare production | **Done 2026-12-09:** `CLOUDFLARE_PRODUCTION_ENABLED=true`; `https://agent-reliability-lab.pages.dev` passed the smoke test; rollback rehearsed |
| 3. Switch public links | **Done 2026-12-09:** README, `CITATION.cff`, `pyproject.toml`, the docs and the repository homepage point to `https://agent-reliability-lab.pages.dev` |
| 4. Retire Vercel | **Done 2026-12-09:** Vercel project removed; `frontend/vercel.json`, the Vite `vercelVersion()` plugin, the `deploy-staging` job and the smoke test's Vercel options removed |

All stages are complete. The stage notes below are kept as the record of how the move was done.

**Stage 0 (this branch):** workflow jobs, helper scripts, `_headers`, documentation.

**Stage 1, non-production endpoint** (after [`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md)): `main` deploys to
`https://staging.<host>`; the job's smoke test passes. Compare it with the old host, which served the same commit (Vercel at the time). This
checks every file the build ships, and fails on any download error:

```bash
set -euo pipefail
cd frontend && npm ci && npm run build && cd ..          # only to list the files the site ships
VERCEL=https://agent-reliability-minilab.vercel.app; CF=https://staging.<host>
for base in "$VERCEL" "$CF"; do curl -fsSL "$base/version.json" | python -c 'import json,sys; print(json.load(sys.stdin)["commit"])'; done
bad=0
while IFS= read -r f; do
  a=$(curl -fsSL "$VERCEL/$f" | sha256sum) && b=$(curl -fsSL "$CF/$f" | sha256sum) || { echo "FETCH FAILED $f"; bad=1; continue; }
  [ "$a" = "$b" ] || { echo "DIFFERENT $f"; bad=1; }
done < <(cd frontend/dist && find . -type f ! -name _headers ! -name version.json | sed 's|^\./||')
[ "$bad" = 0 ] && echo "every file identical"
```

Both commits printed must be equal before the file comparison means anything. `-L` matters: Pages answers
`/index.html` with a 308 redirect to `/` (clean URLs), so without it the check compares an empty body. Then open the main pages in a browser:
home, experiments, an experiment's trials, `/finrel`, and `/live` showing "no backend".

**Stage 2, Cloudflare production** (approval needed): update the `.coderabbit.yaml` rule, set
`CLOUDFLARE_PRODUCTION_ENABLED=true`, run CI on `main`, and check `https://<host>`. Run the
[rollback rehearsal](ROLLBACK_PROCEDURE.md#rehearsal) once two production deployments exist.

**Stage 3, switch the public links** (approval needed): change the live-site URL in `README.md`, `CITATION.cff`,
`pyproject.toml` (Homepage) and the repository homepage (`gh repo edit --homepage https://<host>/`). Nothing involves
DNS, because no custom domain exists.

**Stage 4, retire Vercel** (approval needed, and not before Stage 3 has run cleanly for a while): disconnect the
Vercel GitHub integration, then decide whether to keep the Vercel project as a cold fallback or delete it. Remove
`frontend/vercel.json`, the Vite `vercelVersion()` plugin and the `deploy-staging` job only after the project is gone.

After Stage 4, `agent-reliability-minilab.vercel.app` no longer serves the site; the Cloudflare address is the only one.
