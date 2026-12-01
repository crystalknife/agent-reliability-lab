"""Gate on `npm audit` results for the frontend.

Blocks only on CRITICAL advisories in production dependencies (code shipped to browsers). Everything else
(high in production, any severity in dev tooling) is reported as a visible warning and in the job summary,
so known issues stay visible without turning every PR red. Tighten the threshold once the backlog is fixed.

    npm audit --omit=dev --json > audit-prod.json; npm audit --json > audit-all.json
    python scripts/ci/npm_audit_gate.py audit-prod.json audit-all.json
"""

from __future__ import annotations

import json
import os
import sys

BLOCKING = {"critical"}


def advisories(path: str) -> dict[str, dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("vulnerabilities", {})


def main(prod_path: str, all_path: str) -> int:
    prod, every = advisories(prod_path), advisories(all_path)
    rows, blocking = [], []
    for name, v in sorted(every.items()):
        scope = "production" if name in prod else "dev only"
        rows.append(f"| {name} | {v['severity']} | {scope} | {'direct' if v.get('isDirect') else 'transitive'} "
                    f"| {'yes' if v.get('fixAvailable') else 'no'} |")
        if scope == "production" and v["severity"] in BLOCKING:
            blocking.append(name)
        else:
            print(f"::warning title=npm audit::{name}: {v['severity']} ({scope})")
    summary = ["### npm audit", "", f"Blocking: critical advisories in production dependencies. Found: {len(blocking)}.", ""]
    if rows:
        summary += ["| package | severity | scope | dependency | fix available |", "|---|---|---|---|---|", *rows]
    else:
        summary.append("No advisories.")
    text = "\n".join(summary) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text)
    for name in blocking:
        print(f"::error title=npm audit::{name}: critical advisory in a production dependency")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
