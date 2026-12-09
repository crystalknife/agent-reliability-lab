## Summary

<!-- What changes, and why. Link the issue if there is one. -->

## Checks

- [ ] `python -m unittest discover -s tests` passes
- [ ] `python -m minilab.finbench.results --check` and `python -I scripts/check_protected_data.py` pass
- [ ] Frontend: `npm test && npm run typecheck && npm run build` pass (if `frontend/` changed)
- [ ] Documentation and `CHANGELOG.md` updated for user-visible changes

## Historical evidence

<!-- Which protected files (results, exports, experiment reports, specs, fixtures, suites) change, and why.
     Write "None" if no protected file changes. -->

## Benchmark comparability

<!-- Does this change scoring, task definitions, metrics or statistics? If so, do earlier results stay comparable,
     and how is the change versioned? Write "No effect on scores" otherwise. -->
