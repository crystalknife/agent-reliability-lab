# Contributing to Agent Reliability Lab

Thank you for your interest in improving Agent Reliability Lab. This guide covers the development setup, the checks a
pull request must pass, and the rules that keep benchmark results valid. Please also read the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report a bug** or a benchmark-validity problem (a task that rewards the wrong behaviour, a grader/oracle
  disagreement, a result that does not reproduce): open an issue with the bug template.
- **Propose a feature or a new task family**: open an issue with the feature template first, so the design (and, for
  benchmark changes, the versioning) can be agreed before code is written.
- **Improve the documentation**: corrections and clarifications are always welcome.
- **Security issues** go through private reporting, never public issues: see [`SECURITY.md`](SECURITY.md).

## Development setup

```bash
git clone https://github.com/crystalknife/agent-reliability-lab.git
cd agent-reliability-lab
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[openai,gemini,langchain]"             # the extras the full test suite imports
export PYTHONPATH=src                                   # Windows: $env:PYTHONPATH = "src"
```

The frontend (optional) needs Node.js 24 (the version CI uses):

```bash
cd frontend && npm ci && npm run dev
```

## Checks

Run these before opening a pull request. CI runs them all, plus a Docker build and smoke test, Playwright end-to-end
tests, a security scan and, on pull requests, the BankOps differential.

```bash
python -m unittest discover -s tests                     # Python tests
python -m minilab.finbench.results --check               # the published results file matches its entries
python -I scripts/check_protected_data.py                # protected historical data is unchanged (reads commits)
python -I scripts/ci/check_private_data.py               # no private suite or held-out data is committed (reads commits)
(cd frontend && npm test && npm run typecheck && npm run build)
```

## Rules that keep results valid

These rules protect the comparability and integrity of published evidence. Pull requests that break them are not
merged.

1. **Historical versions never change behaviour.** A change to environment, grader, runner or fixture semantics ships
   as a **new version** (for example environment 0.8, grader 0.10.0). The differential
   (`scripts/bankops_differential.py`) must show every historical version grading identically.
2. **Expectations are registered before results.** A new or changed FinRel suite is committed and pushed with its
   pre-registered expectations *before* any admission run. Expectations are never edited to make a run pass, and the
   admission bar is never lowered.
3. **Protected data changes only with a stated reason.** Files listed in `data-integrity/protected-data.sha256`
   (results, exports, experiment reports, specs, fixtures, suites) change only when the pull request explains why.
   Regenerate the manifest with `python -I scripts/check_protected_data.py --write` *after* committing the change
   (it hashes committed files).
4. **No raw model text, credentials or held-out instances in new commits.** For FinRel, only records and written
   reports are committed, and the FinRel runner refuses to write a run bundle inside a git working tree. The MiniLab
   runner writes to `results/` by default, so pass `--results` and `--trajectories` paths outside the repository for
   your own runs.
5. **No rankings from pilot evidence.** Results carry their evidence grade (`harness_validation`, `pilot`); a model
   ranking needs a pre-registered confirmatory study.

## Pull requests

- Branch from `main` and keep each pull request focused on one change.
- Write commit messages that say what changed and why; reference the issue if there is one.
- Add or update tests for new behaviour, and update the documentation it affects (the READMEs, `docs/`, and
  `CHANGELOG.md` for user-visible changes).
- Fill in the pull request template. Two statements are required for changes that touch evidence or scoring:
  - **Historical evidence:** which protected files change, and why.
  - **Benchmark comparability:** whether earlier results stay comparable, and how the change is versioned.
- `main` is protected: a pull request merges once the required checks pass and review comments are resolved.

## Releases

Maintainers release by following [`docs/operations/RELEASE.md`](docs/operations/RELEASE.md): a tag on `main`, a
GitHub release with the public dataset archive and the installable package, and a production check.

## License of contributions

By contributing, you agree that your contributions are licensed under the repository's licences: code under
[Apache-2.0](LICENSE), and benchmark data and documentation under [CC BY 4.0](LICENSE-DATA).
