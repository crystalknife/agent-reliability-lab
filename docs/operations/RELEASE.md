# Releasing

A release is a tag on `main`, a GitHub release carrying the public dataset archive, and the production site that
CI deploys `main` to Cloudflare Pages ([`docs/deployment/`](../deployment/DEPLOYMENT_GUIDE.md)). Releases need the owner's approval (see `docs/roadmap/V1.md`).

## 1. Preconditions on `main`
- Every CI job of the push run on `main` is green on the commit to tag: the tests, the FinRel run/verify/report step
  in the harness container, the results check and the protected-data check. The differential runs on pull requests
  only, so its evidence is the passing differential of each pull request merged since the previous release.
- `CHANGELOG.md` has a section for the version, and `docs/roadmap/V1.md` (or its successor) says what is in it.
- Locally, on a clean checkout of that commit:

```bash
pip install -e ".[openai,gemini,langchain]"     # the provider extras the tests import, as CI installs them
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m minilab.finbench.results --check
python -I scripts/check_protected_data.py
(cd frontend && npm ci && npm test && npm run typecheck && npm run build)
```

## 2. The dataset archive
```bash
PYTHONPATH=src python scripts/package_finrel_dataset.py --out dist/
```
It packages every public spec, the fixtures they pin (each checked against its pin), the data licence and the dataset
card, with `SHA256SUMS`, deterministically: rebuilding it from the same commit gives the same bytes. It refuses any
held-out spec. Held-out specs, their seed and their admission records never leave `~/.arl/finrel/` and its backup.

## 3. Tag and release
```bash
git tag -a vX.Y.Z -m "vX.Y.Z" <commit> && git push origin vX.Y.Z
gh release create vX.Y.Z dist/finrel-public-*.zip --title "vX.Y.Z" --notes-file <the CHANGELOG section>
```
The release notes state the archive's SHA-256, as printed by the packager.

## 4. Production
CI deploys `main` to Cloudflare Pages after every check passes, and stamps `/version.json` with the deployed commit,
so the smoke test can confirm that production serves the released commit:

```bash
bash scripts/ci/smoke_static_site.sh https://agent-reliability-lab.pages.dev <commit>
```

The Python engine is a command-line tool and its container image (`docker compose`); neither is hosted.
