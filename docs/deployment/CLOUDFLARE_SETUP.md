# Cloudflare Pages setup (manual, one time)

These steps need your accounts, so they are yours to run. Nothing here has been done yet. Each step is free; if
any screen asks for a payment method or offers an upgrade, stop and do not continue.

Time needed: about 15 minutes.

## 1. Create a free Cloudflare account

Sign up at <https://dash.cloudflare.com/sign-up> with an email address and a strong password, and turn on two-factor
authentication (**My Profile → Authentication**). Do not add a domain, a payment method or any paid plan. No domain
is needed: the site will be served at `<project>.pages.dev`.

## 2. Create the Pages project (Direct Upload)

The project receives uploads from GitHub Actions; Cloudflare does not need access to the GitHub repository.

```bash
npx --yes wrangler@4.172.1 login          # opens the browser; authorise with your Cloudflare account (OAuth)
npx --yes wrangler@4.172.1 pages project create agent-reliability-lab --production-branch main
npx --yes wrangler@4.172.1 whoami          # shows the account ID; copy it for step 4
```

The project name becomes the host name. If `agent-reliability-lab.pages.dev` is taken, Cloudflare gives the project
a different `*.pages.dev` host; the workflow reads the real host from the API, so nothing else changes. Use a
different name if you prefer; it must be lower case letters, digits and hyphens.

Dashboard alternative: **Workers & Pages → Create → Pages → Upload assets**, name the project, and finish once the
project exists (an initial upload is not required by the workflow).

## 3. Create a scoped API token

**My Profile → API Tokens → Create Token → Create Custom Token**:

| Field | Value |
|---|---|
| Token name | `github-actions-arl-pages` |
| Permissions | **Account** · **Cloudflare Pages** · **Edit** (nothing else) |
| Account resources | Include · *your account only* |
| Client IP filtering | Leave empty (GitHub-hosted runners have no fixed addresses) |
| TTL | Optional end date; rotate before it ([`OPERATIONS_RUNBOOK.md`](OPERATIONS_RUNBOOK.md#rotate-the-api-token)) |

Copy the token once. Do not paste it into chat, issues, commits or shell history files.

## 4. Store the secrets and the switch in GitHub

From the repository directory (each `gh secret set` prompts for the value, so it never appears in your shell
history):

```bash
gh secret set CLOUDFLARE_API_TOKEN --repo crystalknife/agent-reliability-lab      # paste the token at the prompt
gh secret set CLOUDFLARE_ACCOUNT_ID --repo crystalknife/agent-reliability-lab     # paste the 32-character account ID
gh variable set CLOUDFLARE_PAGES_PROJECT --repo crystalknife/agent-reliability-lab --body agent-reliability-lab
```

Setting `CLOUDFLARE_PAGES_PROJECT` is the switch: without it both Cloudflare jobs are skipped.

## 5. Protect the production environment (recommended)

**Settings → Environments → `cloudflare-production`** (created by the first run, or create it now):

- **Deployment branches and tags:** Selected branches → `main`.
- **Required reviewers:** add yourself if you want to approve each production deployment by hand.

## 6. First deployment

Either merge a change to `main`, or run the workflow on `main` without a new commit:

```bash
gh workflow run ci.yml --repo crystalknife/agent-reliability-lab --ref main
gh run watch --repo crystalknife/agent-reliability-lab
```

The job **Deploy to Cloudflare Pages (production)** runs after every check passes, then smoke-tests the site. Its
summary shows the URL. Check it yourself:

```bash
bash scripts/ci/smoke_static_site.sh https://<your-project-host> "$(git rev-parse origin/main)"
```

## 7. Pull request previews

Once the variable is set, every pull request from a branch of this repository gets a preview at
`https://pr-<number>.<your-project-host>`, linked from the job summary. Pull requests from forks and Dependabot are
skipped because they receive no secrets. Previews are public (they show the same public data) and are sent with
`X-Robots-Tag: noindex`.

## Undo

To stop deploying: `gh variable delete CLOUDFLARE_PAGES_PROJECT`. To remove everything: delete the GitHub secrets,
revoke the token in Cloudflare, and delete the Pages project (**Workers & Pages → project → Settings → Delete**).
Deleting the project needs your separate decision; nothing in the repository does it.
