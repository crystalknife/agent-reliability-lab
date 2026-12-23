# Rollback procedure

Every Cloudflare Pages deployment is immutable and stays available for rollback while it is one of the project's 100
most recent deployments or less than 30 days old (the current production deployment is always kept). Preview
deployments cannot be rollback targets.

## 1. Automatic (in CI, production only)

When `CLOUDFLARE_PRODUCTION_ENABLED` is `true` and production fails its smoke test after a deploy, the
`deploy-cloudflare` job:

1. restores the deployment that was live before the run started (`scripts/ci/cloudflare_pages.py rollback <id>`);
2. smoke-tests production again, expecting that deployment's commit in `/version.json`;
3. fails the run, with a "Deployment rolled back" error and a line in the job summary, or "Rollback not verified" if
   the restored site also fails.

No automatic rollback happens:
- when only the public API does not answer: the job fails with "Public API not working" and the site stays live;
- on the first production deployment: there is nothing to return to, so the job fails with "No rollback target" and
  the failed version may be live;
- when the rollback API call fails: the job fails with "Rollback failed" and the failed version may be live;
- when the deploy step never ran;
- for the non-production `staging` alias (a failed staging deploy just fails the job).

In the first two cases, use method 2 or 3 below, or fix forward.

## 2. Manual, from the dashboard (fastest)

**Workers & Pages → your project → Deployments → All deployments → ⋯ on a production deployment → Rollback to this
deployment → confirm.** Then check:

```bash
bash scripts/ci/smoke_static_site.sh https://<host> <commit of that deployment>
```

## 3. Manual, from a terminal

```bash
export CLOUDFLARE_ACCOUNT_ID=<account id> CLOUDFLARE_PAGES_PROJECT=<project>
read -rs CLOUDFLARE_API_TOKEN && export CLOUDFLARE_API_TOKEN       # paste the token; nothing is echoed
npx --yes wrangler@4.172.1 pages deployment list --project-name "$CLOUDFLARE_PAGES_PROJECT" --environment production
python scripts/ci/cloudflare_pages.py rollback <deployment id>
python scripts/ci/cloudflare_pages.py current                       # confirms the id and commit now live
unset CLOUDFLARE_API_TOKEN
```

## 4. A rollback that sticks

A rollback is overwritten by the next push to `main`. If the bad change is in `main`, revert it with a pull request
(`git revert <sha>`); the normal pipeline then deploys the fix. To pause deployments meanwhile, unset the switch:
`gh variable delete CLOUDFLARE_PAGES_PROJECT` (set it again afterwards).

## 5. Platform-level fallback

Vercel was retired on 2026-12-09, so there is **no second live host and no independent public fallback address**.
`*.pages.dev` runs on Cloudflare too, and the no-purchase rule means there is no custom domain to point elsewhere. During
a long Cloudflare outage the public site is down. What remains available:

- **Locally**, at once: build and run the container image for the commit production was serving. Take it from the last
  known `/version.json` or the Cloudflare deployment list, since production may have been rolled back to an older
  commit than your checkout:
  ```bash
  git worktree add --detach ../arl-live <commit> && cd ../arl-live
  GIT_SHA=<commit> docker compose up -d --wait frontend     # then open http://127.0.0.1:8080
  ```
  This is a fresh build of that commit, not the original deployment artifact; builds are reproducible from git
  ([`BACKUP_AND_RESTORE.md`](BACKUP_AND_RESTORE.md)). It is visible only on this machine.
- **Publicly**, only after a decision: a host plus a host name that the no-purchase rule allows. None is set up. The
  [Oracle checklist](ORACLE_CLOUD_SETUP.md#if-it-is-ever-needed-checklist-not-executed-not-tested-on-oracle) covers the host
  but not the name; see its note before step 4.

## Rehearsal

Run once after the first two production deployments exist, and record the result in the runbook:

1. Note the current deployment: `python scripts/ci/cloudflare_pages.py current`.
2. Roll back to the previous production deployment (dashboard or step 3).
3. Smoke-test with the previous commit; then roll forward again to the newest deployment and smoke-test.

Status: **rehearsed on 2026-12-09 against real Cloudflare production**, with `scripts/ci/cloudflare_pages.py`.
Two production deployments of `aaf8826` existed, told apart by the CI run id in `/version.json`: `572693c3` (run
48307897504) and `dbc44c92` (run 48309315237, live). Rolling back to `572693c3` took effect (the live run id
switched) and passed the smoke test; rolling forward to `dbc44c92` did the same, and `current` reported the expected
deployment after each step. The API calls are also covered by unit tests against a local fake
(`tests/test_cloudflare_pages.py`).
