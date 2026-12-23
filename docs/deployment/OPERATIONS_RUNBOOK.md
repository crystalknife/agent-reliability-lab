# Operations runbook

For the Cloudflare Pages deployment. There are no servers to watch: operations means checking deployments, keeping
the token healthy and keeping backups current.

## Is production healthy?

```bash
curl -s https://<host>/version.json                         # which commit is live
git rev-parse origin/main                                    # which commit should be
SMOKE_API=1 bash scripts/ci/smoke_static_site.sh https://<host> "$(git rev-parse origin/main)"
```

The deploy job runs the same checks, so a green **Deploy to Cloudflare Pages** job on the latest `main` run,
with its deploy, smoke and API steps actually run (not skipped by the stale-commit guard), means the target was verified
at that moment.

## Routine

| When | Task |
|---|---|
| Each deployment | Read the job summary. A red deploy job does **not** prove production is safe: it may have rolled back ("Deployment rolled back"), or the failed version may still be live ("Rollback failed", "Rollback not verified", "No rollback target" on the first production deployment). Check `/version.json` and follow [`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md) when in doubt |
| Monthly | Encrypted repository bundle, and an export of the live runs ([`BACKUP_AND_RESTORE.md`](BACKUP_AND_RESTORE.md)); check Cloudflare **Billing** still shows the Free plan and no payment method |
| Each release | Bundle; confirm the release's dataset archive and SHA-256 |
| Before the token expires (or yearly) | [Rotate the API token](#rotate-the-api-token) |
| When Dependabot or you bump Wrangler | Read its release notes; update the pin in both Cloudflare jobs and in these docs together |

## Incidents

| Symptom | Action |
|---|---|
| `/api/v1` does not answer with JSON while the site works, or the deploy job is red with "Public API not working" | Look at the number of calls today in Cloudflare (**Workers & Pages**, the project, **Metrics**). At 100,000, or with Cloudflare's error 1027, the free calls of the day are used up: wait until midnight UTC, it costs nothing, and never upgrade the plan for it. Otherwise it is a fault (error 1102 is a request over its processor time): read the function's error and the last deployment, and fix it through a pull request. The site needs no rollback for it |
| Deploy job red with "Deployment rolled back" | Production is on the previous version. Read the failed smoke lines; fix through a pull request. |
| Deploy job red with "Rollback failed", "Rollback not verified" or "No rollback target" | Roll back by hand to a known-good deployment ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md#2-manual-from-the-dashboard-fastest)), then smoke-test. |
| "Cloudflare Pages API: CLOUDFLARE_… is missing or malformed" | A secret or the variable is unset or wrong ([`ENVIRONMENT_VARIABLES.md`](ENVIRONMENT_VARIABLES.md)). |
| "HTTP 401" or "HTTP 403" from the API, or Wrangler authentication errors | Token expired, revoked or under-scoped: rotate it. |
| Site down while GitHub and the job are fine | Check <https://www.cloudflarestatus.com/>. There is no independent public fallback address; the site is down until Cloudflare recovers. The container image serves it locally ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md#5-platform-level-fallback)). |
| Deploy job skipped | Expected when `CLOUDFLARE_PAGES_PROJECT` is unset, on non-`main` refs, or when `main` moved on (stale guard). |
| Suspected token leak | Revoke the token in Cloudflare at once, check **Deployments** for unknown entries and roll back if needed, then rotate. |

## Rotate the API token

1. Cloudflare: create a new token with the same single permission ([`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md#3-create-a-scoped-api-token)).
2. Test the new token directly before anything depends on it:
   ```bash
   export CLOUDFLARE_ACCOUNT_ID=<account id> CLOUDFLARE_PAGES_PROJECT=<project>
   read -rs CLOUDFLARE_API_TOKEN && export CLOUDFLARE_API_TOKEN && python scripts/ci/cloudflare_pages.py current; unset CLOUDFLARE_API_TOKEN
   ```
3. `gh secret set CLOUDFLARE_API_TOKEN --env cloudflare --repo crystalknife/agent-reliability-lab` (and `--env cloudflare-preview` if previews are on).
4. Run CI on `main` (`gh workflow run ci.yml --ref main`) and confirm the **Deploy** step itself ran and passed. A green
   job whose deploy steps were skipped (because `main` moved on) proves nothing; run it again.
5. Cloudflare: delete the old token.

## Open follow-ups

- **`workers.dev` subdomain**: renamed from `arl-m2-diff` to `agent-reliability-lab` on 2026-12-09 (nothing uses it).
- **Vercel GitHub App** (optional, owner): the Vercel project is deleted, so the app no longer deploys anything. To
  remove it entirely: GitHub → Settings → Applications → Vercel → Configure → remove this repository or uninstall.
- **Token expiry**: rotate `github-actions-arl-pages` before the expiry date chosen when it was created.

## Logs and observability

- Deployment history: Cloudflare **Deployments** (commit, time, status) and the GitHub Actions runs.
- What is live: `/version.json` (commit, CI run id, build time).
- There are no server logs on a static host. Cloudflare Web Analytics could add visitor counts, but it inserts a
  script and is not enabled; decide on privacy grounds before adding it.
