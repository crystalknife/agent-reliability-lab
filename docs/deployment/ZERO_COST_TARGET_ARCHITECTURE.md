# Zero-cost target architecture

**Selected:** Cloudflare Pages (Free plan) for hosting, GitHub Actions for build, test and deployment, and one free
D1 database for the live runs. No VM, no container registry. Live since 2026-12-09 at `https://agent-reliability-lab.pages.dev`;
Vercel, the previous host, was retired the same day ([`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md#cutover)).

The [audit](ZERO_COST_INFRASTRUCTURE_AUDIT.md) found that the deployed application is a static site (71 files,
2.5 MB) with no backend, database, authentication, uploads or scheduled work. The architecture follows from that.

**Since 2026-12-23** the same Pages project also runs the [public API](PUBLIC_API.md), a function on `/api/v1`, and the free D1 database `arl-live`, which holds
the live runs that the maintainers publish. They added no account and no cost.

## Diagram

```text
                    pull request (same repository)                     push to main
                               │                                            │
                               ▼                                            ▼
 ┌──────────────────────────────────────── GitHub Actions: ci.yml (free on public repositories) ─────────────────┐
 │ python · python-min · frontend (build + stamp /version.json + allowlist) · e2e · data-integrity · security ·  │
 │ docker (container smoke) · differential (PRs)                                                                  │
 │                                                                                                                │
 │ preview-cloudflare (PR, opt-in, approved)        deploy-cloudflare (main, after every check)                    │
 │   artifact ─► wrangler pages deploy            stale-commit guard ─► record live deployment (rollback target)   │
 │   --branch pr-<n> ─► smoke test                ─► wrangler pages deploy --branch staging (main after cutover)    │
 │                                                ─► smoke test ─► production only, on failure: API rollback ─►    │
 │                                                   smoke test the restored version                              │
 └──────────────┬──────────────────────────────────────────────┬─────────────────────────────────────────────────┘
                │ API token (Pages edit, one account)            │
                ▼                                                ▼
 ┌──────────── Cloudflare Pages project (Free plan) ─────────────────────────────────┐
 │ staging: https://staging.<project>.pages.dev (noindex)   production (after cutover): https://<project>.pages.dev │
 │ previews: https://pr-<n>.<project>.pages.dev (noindex)                                                    │
 │ static files · SPA fallback to index.html · _headers · automatic TLS · global CDN · instant rollback      │
 │ _worker.js: the public API, only on /api/v1 (_routes.json); reads the deployment's own JSON files,       │
 │ and the live runs in the D1 database arl-live                                                            │
 └───────────────────────────────────────────────────────────────────────────────────┘
                ▲
             browsers (HTTPS only)

 Fallback: the existing nginx container image (amd64 and arm64) on any host. Vercel was retired on 2026-12-09.
```

## Provider responsibilities

| Provider | Responsibility | Account needed |
|---|---|---|
| GitHub | Source of truth, CI checks, deployment jobs, secrets, environment approvals, releases (dataset archive) | Existing |
| Cloudflare Pages | Serve the static site over HTTPS on `*.pages.dev`; previews; deployment history and rollback | New free account (manual step, [`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md)) |

## Resource allocation

| Resource | Allocation | Free-plan limit |
|---|---|---|
| Pages project | 1 | 100 per account |
| Files per deployment | About 50 | 20,000 |
| Largest file | 288 KB | 25 MiB |
| Deployments | One per push to `main`, one per same-repository PR update | Not counted against the 500 builds per month, which apply to Cloudflare-run Git builds; these are direct uploads |
| Retention | Latest 100 deployments plus current production; others after 30 days | Same |
| CI minutes | Standard `ubuntu-latest` runners | Free and unlimited for public repositories |
| Compute | The public API, on `/api/v1` only | 100,000 requests a day, 10 ms of processor time each |
| Database | One D1 database, one row a published live run | 5 million rows read and 100,000 written a day, 500 MB |

## Network topology

- Browsers connect to Cloudflare's edge over HTTPS. Cloudflare issues and renews the `*.pages.dev` certificate.
- There is no origin server, so no public ports, SSH, database or admin endpoints exist to protect.
- GitHub Actions calls the Cloudflare API over HTTPS with a scoped token; nothing calls into GitHub or into the
  runner.
- The `/live` pages ask the local service's `/api/health` first. On Pages that returns the SPA shell, so they read `/api/v1/live`, the
  runs that the maintainers have published. The local service stays loopback-only on the maintainer's machine.

## Alternatives compared

| Criterion | **A. Cloudflare Pages + GitHub Actions (selected)** | B. Oracle Cloud Always Free A1 VM + Docker Compose + Caddy | C. GitHub Pages + GitHub Actions |
|---|---|---|---|
| Fits the application | Exactly: static hosting with SPA fallback | Runs the existing nginx image; a VM for 2.5 MB of static files | Partly: no SPA fallback (deep links return status 404 through a `404.html` workaround, which fails the smoke test) |
| Security headers | `_headers` file (tested locally) | Full control (nginx or Caddy) | Not configurable |
| PR previews | Yes, `noindex` (opt-in with approval, because tokens cannot be limited to previews) | Would need extra hosts and routing | No |
| Rollback | Instant, every deployment retained; automated in CI | Re-tag and restart containers; scripts to write and test | Re-run an old build |
| TLS | Automatic | Caddy + Let's Encrypt; needs a hostname that resolves to the VM, and no domain may be bought | Automatic |
| Operating work | None (no servers) | OS patching, firewall, SSH keys, disk, monitoring, backups | None |
| Reclamation and quota risk | None found in the Pages limits | Idle Always Free instances may be reclaimed: 95th-percentile CPU, network and memory all under 20% over 7 days, which a static site would be. A1 capacity is often unavailable at sign-up. Allowance is 2 OCPUs and 12 GB in total. | None |
| Payment card | Not expected for the Free plan (confirm at sign-up; never add one) | Sign-up asks for a card (community reports; Oracle's own pages not checked) | No |
| ARM64 | Not relevant (no customer compute) | Required; both images verified on arm64 | Not relevant |
| Charges possible | Only by adding paid products | Only by upgrading to Pay As You Go or exceeding Always Free | No |

**Why A.** It is the only option that serves the application's exact contract (status 200 SPA fallback, response
headers, previews, instant rollback) with no server to run, patch or keep busy. Option B adds a machine, its
reclamation rule and its security surface, without serving anything A cannot. B stays documented as a fallback in
[`ORACLE_CLOUD_SETUP.md`](ORACLE_CLOUD_SETUP.md), to be revisited only if a real backend (for example an authenticated
live dashboard) is ever deployed.

## Cost assumptions

- No custom domain: the site is served at `<project>.pages.dev`.
- No Cloudflare paid products (Workers Paid, Pages Functions beyond the free quota, Argo, Images, R2) are enabled. The
  public API stays inside the free quota: over it, Cloudflare refuses the API's requests and the static site stays up.
- The repository stays public, so standard GitHub-hosted runners stay free.
- Expected recurring cost: **₹0**. That is a target, not a guarantee: providers can change terms. See
  [`COST_AND_FREE_TIER_LIMITS.md`](COST_AND_FREE_TIER_LIMITS.md).

## ARM64 results

The selected host needs no ARM64 support. The images were still tested on `linux/arm64` on 2026-12-09 (Docker
Desktop with QEMU emulation, not native hardware), so the fallback in [`ORACLE_CLOUD_SETUP.md`](ORACLE_CLOUD_SETUP.md)
stays real:

| Check | Result |
|---|---|
| Pinned base images (`node:26-slim`, `nginx-unprivileged:1.31-alpine`, the harness base) | Digests resolve to multi-architecture indexes; arm64 variants pulled |
| `docker buildx build --platform linux/arm64`, both Dockerfiles | Built unchanged: frontend 27 MB, harness 44 MB |
| Frontend container on arm64 (read-only root, `cap_drop: ALL`, `no-new-privileges`) | Healthy; `uname -m` = `aarch64`; runs as uid 101; `SMOKE_HEALTHZ=1 smoke_static_site.sh` passed every check |
| Harness container on arm64, no network | `finrel-0.2-dev` with `reference:careful`: 96/96 episodes, bundle verified, record written |
| Determinism across architectures | Normalised-episodes SHA-256 `410c6791…5abf85` on arm64 Linux (Python 3.14) equals the native amd64 Windows run (Python 3.13) |

Not tested: native Ampere hardware, and performance (emulated timings are not meaningful).

## States

| State | Status on 2026-12-09 |
|---|---|
| Implemented in the repository | Yes (PR #51) |
| Tested locally | Yes: unit tests, workflow lint, local Pages emulation with the production smoke test, header checks, restore-from-git reproduction, arm64 images |
| Provisioned | **Yes.** Cloudflare Free account, Pages project `agent-reliability-lab`, scoped token in the `cloudflare` environment ([`CLOUDFLARE_SETUP.md`](CLOUDFLARE_SETUP.md)) |
| Live | **Yes.** `https://agent-reliability-lab.pages.dev` is Cloudflare production, deployed by CI from `main` with smoke test and rollback (rollback rehearsed). Staging alias verified byte-identical to the old Vercel site. Public links point here; Vercel retired |
