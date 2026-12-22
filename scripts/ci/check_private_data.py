"""No private data is committed (B6): fails if a committed file is part of a private suite, a held-out or private spec, a
document about a run of one, a held-out seed, or a file with a digest that is registered as not public.

    python scripts/ci/check_private_data.py [<repository>]

It reads the blobs of HEAD, so it also sees what .gitignore hides and what a working tree has changed, and prints paths and
reasons, never contents. Standard library only: CI runs it before anything is installed.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
MARKER = "private-suite.json"
MARKER_SCHEMA = "finrel-private-suite/0.1"
REGISTER = "src/minilab/finbench/register.json"
HIDDEN = ("held-out", "private")
SEED = re.compile(rb"\s*[0-9a-fA-F]{64}\s*")


# shortcut: only the files of HEAD, not a file an earlier commit added and a later one removed; walk `git rev-list --objects`
# (and check out the full history in CI) when that has to be caught too
def committed(root: Path) -> Dict[str, bytes]:
    listed = subprocess.run(["git", "-C", str(root), "ls-tree", "-r", "-z", "HEAD"], check=True, capture_output=True).stdout
    entries = [line.split(b"\t", 1) for line in listed.split(b"\0") if line]
    blobs = [(name.decode("utf-8", "surrogateescape"), meta.split()[2]) for meta, name in entries if meta.split()[1] == b"blob"]
    out = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], check=True, capture_output=True,
                         input=b"".join(sha + b"\n" for _, sha in blobs)).stdout
    files, at = {}, 0
    for name, _ in blobs:
        end = out.index(b"\n", at)
        size = int(out[at:end].split()[2])
        files[name] = out[end + 1:end + 1 + size]
        at = end + 2 + size
    return files


def digest(doc: Any) -> str:
    """The package's canonical digest (`spec.canonical_sha256`)."""
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8", "surrogatepass")).hexdigest()


def _object(data: bytes) -> Optional[Dict[str, Any]]:
    """The file as a JSON object, whatever it is called."""
    if not data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{"):
        return None
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def _reason(data: bytes, doc: Optional[Dict[str, Any]], known: set) -> Optional[str]:
    if SEED.fullmatch(data):
        return "a held-out seed (its whole content is 64 hex digits)"
    if doc is None:
        return None
    if doc.get("split") in HIDDEN:
        return f"a {doc['split']} spec"
    about = doc["spec"] if isinstance(doc.get("spec"), dict) else {}
    if about.get("split") in HIDDEN:
        return f"about a run of a {about['split']} suite"
    if digest(doc) in known:
        return "its digest is registered as not public"
    if about.get("sha256") in known:
        return "about a suite whose digest is registered as not public"
    return None


def problems(root: Path) -> List[str]:
    files = committed(root)
    docs = {name: _object(data) for name, data in files.items()}
    known, marked = set(), set()
    for name, doc in docs.items():
        if doc is None:
            continue
        if name.rsplit("/", 1)[-1] == MARKER or doc.get("schema") == MARKER_SCHEMA:
            marked.add(name.rpartition("/")[0])
        registered: List[Any] = [doc.get("heldout")]                          # a public spec's
        if name == REGISTER:
            registered = [*doc["heldout"], *doc["private"]]
        known |= {e.get(k) for e in registered if isinstance(e, dict) for k in ("spec_sha256", "fixture_sha256")} - {None}
    found = []
    for name, data in sorted(files.items()):
        folder = next((m for m in sorted(marked) if not m or name.startswith(m + "/")), None)
        reason = (f"in a private suite's folder ({folder or '.'} holds its marker)" if folder is not None else
                  _reason(data, docs[name], known))
        if reason:
            found.append(f"{name}: {reason}")
    return found


def main(argv: List[str]) -> int:
    found = problems(Path(argv[0]) if argv else ROOT)
    for line in found:
        print(line.encode("ascii", "backslashreplace").decode("ascii"))
    print(f"{len(found)} private file(s) committed: remove them from the history, not only from the tree, and treat what they "
          "held as public" if found else "no private data is committed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
