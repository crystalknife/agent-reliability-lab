# Oracle Cloud: not used (and when it would be)

**Decision (2026-12-09): no Oracle Cloud resources.** The application deployed today is a static site, so there is
nothing for a VM to run ([`ZERO_COST_INFRASTRUCTURE_AUDIT.md`](ZERO_COST_INFRASTRUCTURE_AUDIT.md)). Do not create an
Oracle account or instance for this project.

## Why not

| Fact (Oracle's Always Free documentation, read 2026-12-09) | Consequence here |
|---|---|
| Ampere A1: the first 1,500 OCPU hours and 9,000 GB hours a month are free, "equivalent to 2 OCPUs and 12 GB of memory" for Always Free tenancies | Plenty for nginx, but far more than 2.5 MB of static files need |
| Idle Always Free instances may be reclaimed if, over 7 days, 95th-percentile CPU, network and memory (A1) utilisation are all below 20% | A VM serving a small static site would be idle by this definition and could be reclaimed |
| Always Free block volume storage totals 200 GB; boot volumes default to 47 GB | Not a constraint |
| Sign-up asks for a payment card (community reports; not confirmed on an Oracle page) | A card on file creates a path to charges if the account is ever upgraded to Pay As You Go |

A VM would also bring work the static host removes: OS patching, SSH key handling, firewall rules, TLS issuance (which
needs a host name pointing at the VM, and no domain may be bought), monitoring and backups.

## When to revisit

Only if the project deploys a real server-side component, for example the live runs dashboard made multi-user. That
first needs authentication added to `minilab.live.server`, which today refuses any non-loopback bind and must not be
put behind a public proxy ([`docs/live-dashboard.md`](../live-dashboard.md)).

## If it is ever needed: checklist (not executed, not tested on Oracle)

Every step that creates a resource needs your explicit approval first.

1. Create the tenancy in a home region with A1 capacity; never upgrade to Pay As You Go. Create a budget with an
   alert at ₹1 (**Billing → Budgets**) so any charge is visible at once.
2. Create one `VM.Standard.A1.Flex` instance (labelled **Always Free-eligible**), Ubuntu or Oracle Linux arm64,
   SSH key authentication only, in a VCN whose security list allows inbound 22 from your address only and 80/443
   from anywhere.
3. Install Docker Engine and the Compose plugin; clone the repository; run the existing images, which are verified on
   arm64 ([`ZERO_COST_TARGET_ARCHITECTURE.md`](ZERO_COST_TARGET_ARCHITECTURE.md#arm64-results)):
   `GIT_SHA=$(git rev-parse HEAD) docker compose up -d --wait frontend` (bound to 127.0.0.1:8080).
   **Host name: none exists yet.** Steps 4 and 5 need a public host name pointing at the VM, and no domain may be
   bought. Before going further, decide on a free host name and record it here (for example a free subdomain service,
   whose terms must be checked against [`COST_AND_FREE_TIER_LIMITS.md`](COST_AND_FREE_TIER_LIMITS.md)). Without one,
   this checklist gives no public fallback; use the container locally instead ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md#5-platform-level-fallback)).
4. Put Caddy in front for automatic Let's Encrypt TLS for that host name, proxying to 127.0.0.1:8080.
5. Run `SMOKE_HEALTHZ=1 bash scripts/ci/smoke_static_site.sh https://<host> <commit>`.
6. Keep the reclamation rule in mind: a mostly idle VM can be reclaimed, so it is never the only copy of anything.
