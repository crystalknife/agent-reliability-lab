# Releasing

A release is a tag on `main`, a GitHub release carrying the public dataset archive, and the production site that
CI deploys `main` to Cloudflare Pages ([`docs/deployment/`](../deployment/DEPLOYMENT_GUIDE.md)). Releases need the owner's approval (see `docs/roadmap/V1.md`).

## 1. Preconditions on `main`
- Every CI job of the push run on `main` is green on the commit to tag: the tests, the FinRel run/verify/report step
  in the harness container, the results check and the protected-data check. The differential runs on pull requests
  only, so its evidence is the passing differential of each pull request merged since the previous release.
- `CHANGELOG.md` has a section for the version, and `docs/roadmap/V1.md` (or its successor) says what is in it.
- The version is the same in `pyproject.toml`, `CITATION.cff` (with the date), `frontend/package.json` and its lock file, the
  supported versions of `SECURITY.md`, and the install links of `README.md` and `frontend/src/pages/Docs.tsx`.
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

## 3. The package
```bash
git -c core.autocrlf=false archive --prefix=src-tree/ <commit> | tar x -C <new empty folder>   # the committed bytes, also on Windows
pip wheel --no-deps -w dist/ <new empty folder>/src-tree
```
It gives `finrel-X.Y.Z-py3-none-any.whl`: FinRel with every public suite, imported as `minilab`. Install it into a new environment outside
the repository, then `run`, `verify` and `report` one suite with it.

## 4. Tag and release
```bash
git tag -a vX.Y.Z -m "vX.Y.Z" <commit> && git push origin vX.Y.Z
gh release create vX.Y.Z dist/finrel-public-*.zip dist/finrel-X.Y.Z-py3-none-any.whl --title "vX.Y.Z" --notes-file <the CHANGELOG section>
```
The release notes state the SHA-256 of both files. The install links of the README and the site work from this moment. Then put the new
wheel and its SHA-256 into cell 2 of `notebooks/finrel_free_gpu.ipynb`, which installs a fixed release, and into `docs/operations/FREE_GPU.md`.

## 5. PyPI (optional; the owner's account)
**Not set up yet.** Until then the package is installed from the release. Once, on <https://pypi.org>, signed in as the owner, under
**Your account → Publishing → Add a new pending publisher** (GitHub):

| Field | Value |
|---|---|
| PyPI project name | `finrel` |
| Owner, repository | `crystalknife`, `agent-reliability-lab` |
| Workflow name | `pypi.yml` |
| Environment name | `pypi` |

And on GitHub, **Settings → Environments → New environment** `pypi`, with `main` as the only deployment branch. There is no password or
token to store. A pending publisher does not reserve the name: until the first upload somebody else can take it.

Then, for each release, **Actions → Publish to PyPI → Run workflow** with the tag. It takes the wheel of the GitHub release, plays a suite
with it, and uploads that same file: PyPI must show the SHA-256 of the release notes. A version on PyPI can be withdrawn but never replaced.

## 6. Production
CI deploys `main` to Cloudflare Pages after every check passes, and stamps `/version.json` with the deployed commit,
so the smoke test can confirm that production serves the released commit:

```bash
bash scripts/ci/smoke_static_site.sh https://agent-reliability-lab.pages.dev <commit>
```

The Python engine is a command-line tool and its container image (`docker compose`); neither is hosted.
