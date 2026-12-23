# Cloudflare Pages setup (manual, one time)

**Done on 2026-12-09** by the owner; kept for a new account or a fork. These steps need the owner's accounts. Each step is free; if
any screen asks for a payment method or offers an upgrade, stop and do not continue.

Time needed: about 15 minutes.

## 1. Create a free Cloudflare account

Sign up at <https://dash.cloudflare.com/sign-up> with an email address and a strong password, and turn on two-factor
authentication (**My Profile → Authentication**). Do not add a domain, a payment method or any paid plan. No domain
is needed: the site will be served at `<project>.pages.dev`.

## 2. Create the Pages project (Direct Upload)

The project receives uploads from GitHub Actions; Cloudflare does not need access to the GitHub repository.

Sign up or sign in to the dashboard first; `wrangler login` waits only about two minutes for the browser.

```bash
npx --yes wrangler@4.172.1 login          # opens the browser; click Allow
cd "$(mktemp -d)"                          # an EMPTY folder: see the warning below
npx --yes wrangler@4.172.1 pages project create agent-reliability-lab --production-branch main --force
npx --yes wrangler@4.172.1 whoami          # shows the account ID; copy it for step 5
```

> [!WARNING]
> Without `--force`, Wrangler 4.172 does not create a Pages project. It hands the command to Cloudflare Workers
> automatic setup, which writes a `wrangler.jsonc` into the current folder, edits `.gitignore`, sets the account's
> `workers.dev` subdomain from the folder name, and **publishes the folder as a Worker**. That happened during this
> setup on 2026-12-09, run inside the repository. The stray Worker was deleted at once, and nothing private was
> exposed (only public repository files, the public build and public npm packages). `--force` creates a classic
> Pages project; once it exists, `wrangler pages deploy` (used by CI) goes straight to it, as Wrangler confirmed.

The project name becomes the host name. If `agent-reliability-lab.pages.dev` is taken, Cloudflare gives the project
a different `*.pages.dev` host; the workflow reads the real host from the API, so nothing else changes. Use a
different name if you prefer; it must be lower case letters, digits and hyphens.

Dashboard alternative: **Workers & Pages → Create → Pages → Upload assets**, name the project, and finish once the
project exists (an initial upload is not required by the workflow).

**Done on 2026-12-09:** account created, project `agent-reliability-lab` (`https://agent-reliability-lab.pages.dev`),
token `github-actions-arl-pages` (Account · Cloudflare Pages · Edit) stored as the `cloudflare` environment secret,
`CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_PAGES_PROJECT` set. The token was moved from the clipboard into GitHub without
being displayed, after a check against the Pages API.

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

## 4. Create the GitHub environment and store the token in it

The token lives in a GitHub **environment** limited to `main`, so pull request runs can never read it. Run from any
directory (`gh secret set` prompts for the value, so it never appears in your shell history):

```bash
R=crystalknife/agent-reliability-lab
gh api -X PUT "repos/$R/environments/cloudflare" --input - <<'JSON'
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
gh api -X POST "repos/$R/environments/cloudflare/deployment-branch-policies" -f name=main -f type=branch
gh secret set CLOUDFLARE_API_TOKEN --env cloudflare --repo "$R"          # paste the token at the prompt
```

Optional: **Settings → Environments → `cloudflare` → Required reviewers** to approve each deployment by hand.

## 5. Set the variables

```bash
R=crystalknife/agent-reliability-lab
gh variable set CLOUDFLARE_ACCOUNT_ID --repo "$R" --body <32-character account ID from step 2>
gh variable set CLOUDFLARE_PAGES_PROJECT --repo "$R" --body <the project name you created in step 2>
```

`CLOUDFLARE_PAGES_PROJECT` is the switch: without it the Cloudflare jobs are skipped. With it, `main` deploys to the
non-production alias `https://staging.<your-project-host>`. Production needs a third variable,
`CLOUDFLARE_PRODUCTION_ENABLED=true`, which belongs to the approved cutover
([`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md#cutover)), not to this setup.

## 6. First deployment

Either merge a change to `main`, or run the workflow on `main` without a new commit:

```bash
gh workflow run ci.yml --repo crystalknife/agent-reliability-lab --ref main
gh run watch --repo crystalknife/agent-reliability-lab
```

The job **Deploy to Cloudflare Pages** runs after every check passes, deploys, then smoke-tests. Its summary shows the
URL. Check it yourself:

```bash
bash scripts/ci/smoke_static_site.sh https://staging.<your-project-host> "$(git rev-parse origin/main)"
```

## 7. Pull request previews (optional; read the warning first)

Cloudflare tokens cannot be limited to preview branches, so a token given to pull request runs could deploy
production ([`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md#previews)). If you still want previews, use a second
environment with **required reviewers**, so each preview waits for your approval before it gets the token:

```bash
R=crystalknife/agent-reliability-lab
gh api -X PUT "repos/$R/environments/cloudflare-preview"     # then add yourself under Required reviewers in Settings
gh secret set CLOUDFLARE_API_TOKEN --env cloudflare-preview --repo "$R"
gh variable set CLOUDFLARE_PREVIEWS_ENABLED --repo "$R" --body true
```

Pull requests from forks and Dependabot are always skipped. Previews are public (the same public data) and are sent
with `X-Robots-Tag: noindex`.

## Undo

To stop deploying: `gh variable delete CLOUDFLARE_PAGES_PROJECT` (and `CLOUDFLARE_PREVIEWS_ENABLED`). To remove
everything: delete the environment secrets, revoke the token in Cloudflare, and delete the Pages project
(**Workers & Pages → project → Settings → Delete**). Deleting the project needs your separate decision; nothing in
the repository does it.
