"""FinRel annotation store (`finrel-annotations/0.1`, B6): what people say about episodes and tasks, next to what the
grader and the oracle said, in one private SQLite file outside every git working tree.

    python -m minilab.finbench annotations import <bundle> [...] [--spec SPEC] [--baseline-records DIR] [--store FILE]
    python -m minilab.finbench annotations export --out rows.jsonl [--with-notes] [--store FILE]
    python -m minilab.finbench annotations withdraw A-007 [--store FILE]

- `store`: the tables, where the file may be, what people may write, corrections and withdrawal;
- `imports`: verified run bundles, and human baseline records (B3);
- `export`: every row as one line of JSON, free-text notes only when asked for;
- `finbench.review`: the local page on which people write.
"""
