"""No private data is committed (B6): fails if a committed file is part of a private suite, holds a held-out or private spec or a
held-out seed, has a digest that is registered as not public, or is about a suite that is not committed here.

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
from typing import Any, Dict, Iterator, List, Optional

ROOT = Path(__file__).resolve().parents[2]
MARKER = "private-suite.json"
MARKER_SCHEMA = "finrel-private-suite/0.1"
REGISTER = "src/minilab/finbench/register.json"
HIDDEN = ("held-out", "private")
TOO_DEEP = object()
# the whole file (after its byte order mark), or beside the word: seed=..., "seed": "...", seed-2: 0x..., a comment and then the
# seed. Not NAME_SEED1 = "...": the digest of a public seed's state is written like this
SEED = re.compile(rb"\A(\xef\xbb\xbf|\xff\xfe|\xfe\xff)?\s*[0-9a-f]{64}\s*\Z"
                  rb"|seed[a-z_]{0,16}(?:[-_ ]\d{1,3})?\W{1,16}(?:0x|b['\"])?[0-9a-f]{64}(?![0-9a-f])", re.I)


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


def _json(data: bytes) -> Any:
    """The file as JSON, whatever it is called, in any encoding of Unicode; None: it is not JSON; `TOO_DEEP`: nobody can tell."""
    try:
        return json.loads(data)
    except ValueError:
        return None
    except RecursionError:
        return TOO_DEEP


def _objects(doc: Any) -> Iterator[Dict[str, Any]]:
    """Every object of a JSON document, at any depth."""
    left = [doc]
    while left:
        x = left.pop()
        if isinstance(x, dict):
            yield x
            left += x.values()
        elif isinstance(x, list):
            left += x


def _reason(data: bytes, doc: Any, known: set, public: Dict[str, Any], hashes: set) -> Optional[str]:
    """`known`: the digests registered as not public. `public`: digest -> id of every committed public spec. `hashes`: of the
    committed files."""
    if SEED.search(data.replace(b"\0", b"")):                         # UTF-16 has a zero byte between the digits
        return "a held-out seed (64 hex digits, alone or beside the word seed)"
    if doc is TOO_DEEP:
        return "JSON that is nested too deeply to be checked"
    if digest(doc) in known:
        return "its digest is registered as not public"
    for x in _objects(doc):
        if x.get("split") in HIDDEN:
            return f"a {x['split']} spec, or about a run of one"
        about = [x["spec"]["sha256"]] if isinstance(x.get("spec"), dict) and "sha256" in x["spec"] else []
        if x.get("instance") is not None and x.get("spec_sha256") is not None:       # an attempt of a person, or its judgment
            about.append(x["spec_sha256"])
        if x.get("suite_sha256") is not None:                                        # a run as the live pages show it
            about.append(x["suite_sha256"])
        if any(str(sha) not in public for sha in about):
            return "about a suite that is not public (its digest is no committed public spec's)"
        if str(x.get("schema")).startswith("finrel-study/") and isinstance(x.get("specs"), list) and not (
                {str(s) for s in x["specs"]} <= set(public.values())):
            return "a study of a suite that is not a committed public spec"
        if "manifest_sha256" in x and str(x["manifest_sha256"]) not in hashes:
            return "the summary of a run whose manifest is not committed, so nothing shows that its suite is public"
    return None


def problems(root: Path) -> List[str]:
    files = committed(root)
    docs = {name: _json(data) for name, data in files.items()}
    known, marked = set(), set()
    for name, doc in docs.items():
        if name.rsplit("/", 1)[-1] == MARKER or isinstance(doc, dict) and doc.get("schema") == MARKER_SCHEMA:
            marked.add(name.rpartition("/")[0])
        if not isinstance(doc, dict):
            continue
        registered: List[Any] = [doc.get("heldout")]                          # a public spec's
        if name == REGISTER:
            registered = [*doc["heldout"], *doc["private"]]
        known |= {e.get(k) for e in registered if isinstance(e, dict) for k in ("spec_sha256", "fixture_sha256")} - {None}
    public = {digest(d): str(d.get("spec_id")) for d in docs.values() if isinstance(d, dict) and d.get("split") == "public"}
    hashes = {hashlib.sha256(data).hexdigest() for data in files.values()}
    found = []
    for name, data in sorted(files.items()):
        folder = next((m for m in sorted(marked) if not m or name.startswith(m + "/")), None)
        reason = (f"in a private suite's folder ({folder or '.'} holds its marker)" if folder is not None else
                  _reason(data, docs[name], known, public, hashes))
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
