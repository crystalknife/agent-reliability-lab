"""Deployment allowlist for the static frontend artifact (frontend/dist).

Only the files the site needs may ship: index.html, version.json, _headers (Cloudflare Pages response headers),
_worker.js and _routes.json (the public API and the addresses it answers), hashed assets, the committed data exports, and
the same page and assets once more for the bank practitioners' review (review/).
Anything else (evidence folders, env files, source maps, archives) fails the build, as does any
credential-shaped string in a text file.

    python scripts/ci/check_deploy_artifact.py frontend/dist
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ALLOWED = re.compile(r"^((review/)?index\.html|version\.json|_headers|_worker\.js|_routes\.json"
                     r"|(review/)?assets/[\w.-]+\.(js|css|woff2?|svg|png|ico|webp)|data/[\w.-]+\.json)$")
SECRET = re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{30,}"
                    rb"|gsk_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[abp]-[A-Za-z0-9-]{10,}")
TEXT = (".html", ".js", ".css", ".json", ".svg")


def problems(root: Path) -> list[str]:
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not (root / "index.html").is_file():
        return ["index.html missing"]
    out = []
    for p in files:
        rel = p.relative_to(root).as_posix()
        if not ALLOWED.match(rel):
            out.append(f"not allowlisted: {rel}")
        elif (p.suffix in TEXT or rel == "_headers") and SECRET.search(p.read_bytes()):
            out.append(f"credential-shaped string: {rel}")
    return out


def main(argv: list[str]) -> int:
    root = Path(argv[0] if argv else "frontend/dist")
    found = problems(root)
    for line in found:
        print(line)
    print(f"artifact {root}: {sum(1 for p in root.rglob('*') if p.is_file())} files; problems: {len(found)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
