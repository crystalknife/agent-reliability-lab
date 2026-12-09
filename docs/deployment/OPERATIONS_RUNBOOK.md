# Operations runbook

For the Cloudflare Pages deployment. There are no servers to watch: operations means checking deployments, keeping
the token healthy and keeping backups current.

## Is production healthy?

```bash
curl -s https://<host>/version.json                         # which commit is live
git rev-parse origin/main                                    # which commit should be
bash scripts/ci/smoke_static_site.sh https://<host> "$(git rev-parse origin/main)"
```

The same smoke test gates every production deployment, so a green **Deploy to Cloudflare Pages (production)** job on
the latest `main` run means production was verified at that moment.

## Routine

| When | Task |
|---|---|
| Each deployment | Read the job summary; a red deploy job means production was rolled back or not changed |
| Monthly | Encrypted repository bundle ([`BACKUP_AND_RESTORE.md`](BACKUP_AND_RESTORE.md)); check Cloudflare **Billing** still shows the Free plan and no payment method |
| Each release | Bundle; confirm the release's dataset archive and SHA-256 |
| Before the token expires (or yearly) | [Rotate the API token](#rotate-the-api-token) |
| When Dependabot or you bump Wrangler | Read its release notes; update the pin in both Cloudflare jobs and in these docs together |

## Incidents

| Symptom | Action |
|---|---|
| Deploy job red with "Deployment rolled back" | Production is on the previous version. Read the failed smoke lines; fix through a pull request. |
| Deploy job red with "Rollback not verified" | Roll back by hand to a known-good deployment ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md#2-manual-from-the-dashboard-fastest)), then smoke-test. |
| "Cloudflare Pages API: CLOUDFLARE_… is missing or malformed" | A secret or the variable is unset or wrong ([`ENVIRONMENT_VARIABLES.md`](ENVIRONMENT_VARIABLES.md)). |
| "HTTP 401" or "HTTP 403" from the API, or Wrangler authentication errors | Token expired, revoked or under-scoped: rotate it. |
| Site down while GitHub and the job are fine | Check <https://www.cloudflarestatus.com/>. Vercel still serves the site until cutover. |
| Deploy job skipped | Expected when `CLOUDFLARE_PAGES_PROJECT` is unset, on non-`main` refs, or when `main` moved on (stale guard). |
| Suspected token leak | Revoke the token in Cloudflare at once, check **Deployments** for unknown entries and roll back if needed, then rotate. |

## Rotate the API token

1. Cloudflare: create a new token with the same single permission ([`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md#3-create-a-scoped-api-token)).
2. `gh secret set CLOUDFLARE_API_TOKEN --repo crystalknife/agent-reliability-lab` (paste at the prompt).
3. Run CI on `main` (`gh workflow run ci.yml --ref main`) and confirm the deploy job passes.
4. Cloudflare: delete the old token.

## Logs and observability

- Deployment history: Cloudflare **Deployments** (commit, time, status) and the GitHub Actions runs.
- What is live: `/version.json` (commit, CI run id, build time).
- There are no server logs on a static host. Cloudflare Web Analytics could add visitor counts, but it inserts a
  script and is not enabled; decide on privacy grounds before adding it.
