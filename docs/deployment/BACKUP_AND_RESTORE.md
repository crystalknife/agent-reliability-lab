# Backup and restore

The site is built entirely from the git repository. Its one database, the free D1 database `arl-live`, holds only what the live pages
show; no published result depends on it. What
must survive is the repository, the release assets, and the maintainer's private benchmark material.

## What lives where

| Data | Primary copy | Second copy | Restore by |
|---|---|---|---|
| Source, published results, data exports, docs | GitHub (`crystalknife/agent-reliability-lab`) | Every clone; the encrypted bundle below | Clone and rebuild |
| Public dataset archive | GitHub Release assets (SHA-256 in the release notes) | Rebuildable with `scripts/package_finrel_dataset.py` from the tagged commit | Re-download, or re-package and compare the digest |
| Deployed site | Cloudflare Pages: the current production deployment plus the 100 most recent deployments (others deleted after 30 days) | Any commit can be rebuilt from git | Roll back ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md)), or redeploy from git |
| Runs shown on `/live` | Cloudflare D1 (`arl-live`): names, counts and outcomes | Cloudflare's own history of the last 7 days, and the monthly export | [The live runs](#the-live-runs-database) |
| Held-out seeds, admission records, raw run bundles | The maintainer's private store outside the repository (`~/.arl/`) | The maintainer's private off-machine copy | Never published; out of scope for hosting, listed so it is not forgotten |

## Restore the site from git (tested)

Any commit rebuilds the identical site. Test on 2026-12-09: a fresh `npm run build` of `bd51f74` was compared file by
file with production (`agent-reliability-minilab.vercel.app`, serving `bd51f74`). All 71 files are byte-identical;
3 text files only matched after normalising line endings, because the Windows checkout used `core.autocrlf=true`
(CI builds on Linux with LF, which is what deploys).

```bash
git clone https://github.com/crystalknife/agent-reliability-lab.git && cd agent-reliability-lab
git checkout <commit>
cd frontend && npm ci && npm run build
# stamp /version.json exactly as CI does, so the smoke test and operators can see which commit is served
printf '{"service":"arl-frontend","commit":"%s","ref":"manual-restore","run_id":"","built_at":"%s"}\n' \
  "$(git rev-parse HEAD)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > dist/version.json
python ../scripts/ci/check_deploy_artifact.py dist
npx --yes wrangler@4.172.1 pages deploy dist --project-name <project> --branch staging --commit-hash "$(git rev-parse HEAD)"
```

CI deploys only the current head of `main` (its stale-commit guard skips anything else), so it cannot restore an older
commit. To bring back an older version of the site, in order of preference:

1. **Roll back** to that commit's deployment if Cloudflare still holds it ([`ROLLBACK_PROCEDURE.md`](ROLLBACK_PROCEDURE.md)).
2. **Make its site code the head of `main`** through a reviewed pull request: restore the frontend code, but keep at
   head the protected data exports, the response headers (`frontend/public/_headers`, which older commits lack), and
   `.github/` and `scripts/` so the deploy job still exists:
   `git restore --source=<commit> --staged --worktree -- frontend/ ':!frontend/public/data' ':!frontend/public/_headers'`
   (this also deletes code files the old commit did not have). CI then deploys it. Files under `frontend/public/data/` are protected
   (`data-integrity/protected-data.sha256`): a restore that changes or deletes one fails the **Protected data
   integrity** check, so the deploy job never runs. Changing them is a separate, reasoned protected-data change
   ([`CONTRIBUTING.md`](../../CONTRIBUTING.md#rules-that-keep-results-valid)); otherwise use option 1 or 3.
3. **Upload it by hand** as above. The command deploys to the non-production `staging` alias; use `--branch main` only
   when production is enabled and the owner approves, and expect the next push to `main` to replace it.

## The live runs database

Cloudflare can take the database back to any minute of the last 7 days (`npx wrangler@4.172.1 d1 time-travel restore arl-live
--timestamp=<time>`). For longer, export it once a month and keep the file with the encrypted copy below. *From Cloudflare's
documentation; not tried on `arl-live` yet.*

```bash
npx wrangler@4.172.1 d1 export arl-live --remote --output=arl-live-$(date +%F).sql
npx wrangler@4.172.1 d1 execute arl-live --remote --file=<export>.sql          # into a new, empty database
```

**Restore from an export, not by publishing the runs again.** The export also holds the empty rows of the runs that were taken down. A
database without them would accept such a run again. Also, a run played by the workflow `Live run` leaves no copy outside the database when it
succeeds: neither its live record (`--live-db`) nor its bundle, and publishing needs one of them.

## Encrypted off-platform copy of the repository (tested)

Protects against losing the GitHub account. Run it monthly and after each release; keep the files off GitHub (for
example on an external drive or a personal cloud drive) and the passphrase in a password manager. A bundle holds git
objects, branches and tags, but not GitHub release notes or assets, so save those beside it: they carry the published
SHA-256 of each dataset archive, which is how a re-packaged archive is checked.

```bash
set -euo pipefail
git fetch --all --tags
git bundle create arl-$(date +%F).bundle --all
git bundle verify arl-$(date +%F).bundle
gpg --symmetric --cipher-algo AES256 -o arl-$(date +%F).bundle.gpg arl-$(date +%F).bundle   # prompts for a passphrase
rm arl-$(date +%F).bundle
# release notes (with the published SHA-256) and the assets themselves, for every release
for t in $(gh release list --repo crystalknife/agent-reliability-lab --limit 10000 --json tagName -q '.[].tagName'); do
  mkdir -p "releases/$t"
  gh release view "$t" --repo crystalknife/agent-reliability-lab --json tagName,name,body,assets > "releases/$t/release.json"
  python -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["tagName"]==sys.argv[2] and d["body"], "empty release metadata"' "releases/$t/release.json" "$t"
  # releases without assets have nothing to download (gh would fail)
  python -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["assets"] else 1)' "releases/$t/release.json" &&
    gh release download "$t" --repo crystalknife/agent-reliability-lab --dir "releases/$t" --skip-existing
done
```

Without GitHub, check a dataset archive against the saved digest: `sha256sum <archive>` must equal the SHA-256 in
`releases/<tag>/release.json` (a re-packaged archive from the tagged commit must match it too).

Restore:

```bash
gpg -d -o arl.bundle arl-<date>.bundle.gpg
git clone arl.bundle agent-reliability-lab && cd agent-reliability-lab && git fsck
```

Test on 2026-12-09: the bundle (`--all`) verified, was encrypted with AES-256, decrypted, cloned, and checked out at
`bd51f74` with all tags (`v1.0.0`, `v1.0.1`, `exp004-execution`); `git fsck` reported no errors (one dangling
commit, which is harmless). The encrypted bundle was 1.5 MB. The release loop saved `v1.0.0` and `v1.0.1` (notes and
dataset archive); each archive's SHA-256 matched the digest in its saved notes.

Retention: keep the last 3 monthly bundles and the bundle made at each release.

## Not claimed

The private store (`~/.arl/`) is the maintainer's responsibility and its backup was not tested here. A backup that
has not been restored is not counted as a backup.
