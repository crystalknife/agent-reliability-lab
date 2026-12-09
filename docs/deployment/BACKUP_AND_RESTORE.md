# Backup and restore

There is **no database and no runtime data** to back up: the site is built entirely from the git repository. What
must survive is the repository, the release assets, and the maintainer's private benchmark material.

## What lives where

| Data | Primary copy | Second copy | Restore by |
|---|---|---|---|
| Source, published results, data exports, docs | GitHub (`crystalknife/agent-reliability-lab`) | Every clone; the encrypted bundle below | Clone and rebuild |
| Public dataset archive | GitHub Release assets (SHA-256 in the release notes) | Rebuildable with `scripts/package_finrel_dataset.py` from the tagged commit | Re-download, or re-package and compare the digest |
| Deployed site | Cloudflare Pages: the current production deployment plus the 100 most recent deployments (others deleted after 30 days) | Vercel production (until retired); any commit can be rebuilt | Roll back ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md)), or redeploy from git |
| Held-out seeds, admission records, raw run bundles | The maintainer's private store outside the repository (`~/.arl/`) | The maintainer's private off-machine copy | Never published; out of scope for hosting, listed so it is not forgotten |

## Restore the site from git (tested)

Any commit rebuilds the identical site. Test on 2026-12-09: a fresh `npm run build` of `bd51f74` was compared file by
file with production (`agent-reliability-minilab.vercel.app`, serving `bd51f74`). All 71 files are byte-identical;
3 text files only matched after normalising line endings, because the Windows checkout used `core.autocrlf=true`
(CI builds on Linux with LF, which is what deploys).

```bash
git clone https://github.com/crystalknife/agent-reliability-lab.git && cd agent-reliability-lab
git checkout <commit>
cd frontend && npm ci && npm run build      # then deploy through CI, or: npx wrangler@4.172.1 pages deploy dist ...
```

## Encrypted off-platform copy of the repository (tested)

Protects against losing the GitHub account. Run it monthly and after each release; keep the file off GitHub (for
example on an external drive or a personal cloud drive) and the passphrase in a password manager.

```bash
git fetch --all --tags
git bundle create arl-$(date +%F).bundle --all
git bundle verify arl-$(date +%F).bundle
gpg --symmetric --cipher-algo AES256 -o arl-$(date +%F).bundle.gpg arl-$(date +%F).bundle   # prompts for a passphrase
rm arl-$(date +%F).bundle
```

Restore:

```bash
gpg -d -o arl.bundle arl-<date>.bundle.gpg
git clone arl.bundle agent-reliability-lab && cd agent-reliability-lab && git fsck
```

Test on 2026-12-09: the bundle (`--all`) verified, was encrypted with AES-256, decrypted, cloned, and checked out at
`bd51f74` with all tags (`v1.0.0`, `v1.0.1`, `exp004-execution`); `git fsck` reported no errors (one dangling
commit, which is harmless). The encrypted bundle was 1.5 MB.

Retention: keep the last 3 monthly bundles and the bundle made at each release.

## Not claimed

The private store (`~/.arl/`) is the maintainer's responsibility and its backup was not tested here. A backup that
has not been restored is not counted as a backup.
