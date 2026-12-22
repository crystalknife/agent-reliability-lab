"""FinRel human baseline console (B3): a human operator plays one spec instance on the Meridian tools, through the
same runner, grader and oracle as a model run, and the attempt becomes one `finrel-baseline/0.1` record.

    python -m minilab.finbench.baseline --spec finrel-0.6-dev --template <template_id> --baseliner B-007 \
        --role "payments operations, 3 years"

- `session`: one attempt, driving the real `run_episode` with the operator's actions as the model function;
- `server`: the loopback-only page and API (standard library HTTP server, inline page, no external assets);
- `store`: record validation, owner-only storage outside git, and ratings (METR's rule).

See docs/operations/BASELINE_PROTOCOL.md.
"""
