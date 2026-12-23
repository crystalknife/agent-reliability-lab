# Cost and free-tier limits

**Expected recurring hosting cost: ₹0.** This is a target based on the providers' published terms on 2026-12-09, not
a guarantee: providers can change terms, and an account can be offered paid upgrades. Never accept one.

## Selected services

| | Cloudflare Pages | GitHub Actions | GitHub (repository, releases) |
|---|---|---|---|
| Free tier | Free plan | Standard GitHub-hosted runners on a public repository | Free plan, public repository |
| Allowance used here | 1 project; about 50 files per deployment; the [public API](PUBLIC_API.md) on `/api/v1`; one deployment per push to `main`, plus one per same-repository PR update if previews are enabled | The existing CI jobs plus two short deploy jobs | Existing |
| Published limits | 20,000 files per site; 25 MiB per file; 100 projects per account; 500 Git builds per month (these are Cloudflare-run builds; this project uses direct uploads from CI); deployments kept 30 days, always the latest 100 plus current production | "Free and unlimited on public repositories" for standard runners; larger runners are billed | — |
| Bandwidth and requests | Static asset requests are free and unlimited. Functions (the public API): 100,000 requests a day for the account, 10 ms of processor time each, reset at midnight UTC | — | — |
| Payment card required | Not expected for the Free plan; **confirm at sign-up, and do not add one** | No | No |
| Can it generate charges? | Only if you subscribe to a paid plan or add-on (Workers Paid, R2, Argo, …). This project uses none. Over the free quota, function requests are refused, not billed | Only for larger runners or private-repository minutes; neither is used | No |
| Reclamation or suspension | None published for inactive Pages projects; abuse rules apply | Only *scheduled* workflows are disabled after 60 days without repository activity; `ci.yml` has no schedule | — |
| Operational limits | Server-side code only within the function limits above; headers limited to 100 rules; new accounts are limited in project creation for the first 48 hours | 6-hour job limit; concurrency limits per account | — |

Sources (read 2026-12-09): Cloudflare Pages [limits](https://developers.cloudflare.com/pages/platform/limits/),
[serving](https://developers.cloudflare.com/pages/configuration/serving-pages/) and
[rollbacks](https://developers.cloudflare.com/pages/configuration/rollbacks/);
(read 2026-12-23) [Functions pricing](https://developers.cloudflare.com/pages/functions/pricing/) and
[Workers limits](https://developers.cloudflare.com/workers/platform/limits/);
GitHub [Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage) and
[hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).

## Classification

| Class | Items |
|---|---|
| Truly free (no metered limit that this project can reach) | Pages static requests and bandwidth; `*.pages.dev` TLS; standard Actions runners on a public repository |
| Free with usage limits | Public API requests (Functions); the live runs' database (D1); Pages files, file size, projects, deployment retention; Actions job duration and concurrency |
| Requires a payment method | None of the selected services. Oracle Cloud sign-up asks for a card (community reports), one reason it was not selected |
| Not available without payment | Pages limits above 20,000 files per site; Workers usage beyond the free quota (never enabled); GitHub larger runners (not used) |

## Hard rules for this project

No domain purchases, no paid upgrades, no Oracle Pay As You Go, no paid databases, load balancers, instances or
storage, no paid CI runners or registries, no paid model or API usage. If something cannot be done for ₹0, it is
reported as a limitation, not paid for.

## Limitations of a strict ₹0 deployment

- **No custom domain.** The site lives at `agent-reliability-lab.pages.dev`. A custom domain
  would need a purchase.
- **The API shares 100,000 calls a day.** One client can use them up; the site stays up without them.
- **Live runs share the free database's daily limits**: 5 million rows read and 100,000 written a day, 500 MB. Above them it answers with
  errors and does not bill ([PUBLIC_API.md](PUBLIC_API.md#limits)). Visitor accounts would need their own zero-cost analysis.
- **Terms can change.** The fallback is the container image on any host (Vercel was retired on 2026-12-09).
