"""FinRel review page (B6): one annotator labels episodes, reviews whether tasks are realistic and submits severity
weights, on 127.0.0.1 only. Everything is written to the annotation store (`finbench.annotations`).

    python -m minilab.finbench review --annotator A-007 --role "payments operations, 3 years"

- `session`: what one annotator is shown and may save; the verdict of an episode only after their label of it is saved;
- `server`: the page and its API on the shared hardened loopback server (`finbench.local_page`);
- `page`: the page itself.
"""
