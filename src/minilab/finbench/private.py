"""The private tier (B6): suites that stay with their owner, new held-out splits, and contamination checks.

    python -m minilab.finbench private seal SUITE               # check a private suite and seal it; again after a change
    python -m minilab.finbench private digest SUITE             # what could be registered about it; publishes nothing
    python -m minilab.finbench heldout rotate --spec PUBLIC_ID   # a new secret held-out split; retires the one before it
    python -m minilab.finbench canary-scan PATH...              # where a corpus or a model's output shows a suite's canary

**A private suite** is a `finbench-spec/0.6` spec in a folder of its owner's, `~/.arl/private/<suite>/<suite>.json` or any other
outside git and the package, with the fixture it names beside it. SUITE is its id or its path, here and as `--spec` of every
other command. `seal` writes `private-suite.json` with the SHA-256 of the files; an unsealed or changed suite does not load. The
manifest and the record of its runs say `private`, and `submit`, `results` and `study publish` refuse them.

**A held-out split** is one owner's secret, and a released public spec that registers it never changes. `rotate` therefore writes
to `register.json`: digests, counts, dates and states. It draws the new split from a new seed, among the bindings that neither
the public split nor any earlier held-out split has used, and registers it only if admission admits every instance.
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import itertools
import json
import os
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Tuple

from . import admission as A
from . import generate as G
from . import spec as S
from . import verify as V
from .run import RunRefused

HELDOUT_DIR = Path.home() / ".arl" / "finrel"
COMMANDS = ("private", "heldout", "canary-scan")
PACKED = (".zst", ".zip", ".bz2", ".xz", ".7z", ".parquet", ".br", ".lzma", ".tar")  # a canary inside would not be seen
_GZIP = b"\x1f\x8b"
_PACKED_START = (_GZIP, b"PK\3\4", b"7z\xbc\xaf", b"\xfd7zXZ", b"BZh", b"\x28\xb5\x2f\xfd", b"\x04\x22\x4d\x18", b"Rar!",
                 b"PAR1", b"\x5d\0\0", b"PACK\0\0\0")                 # .docx and .xlsx are zip files; then lzma and git
_CANARY = re.compile(r"[A-Za-z0-9._-]{16,}")                         # other letters change with the case, encoding or JSON
_CHUNK = 1 << 20


class PrivateError(ValueError):
    """Refused. The message says why and never quotes an instance."""


def _today() -> str:
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


# -- private suites ----------------------------------------------------------------------------------------------------
def seal(ref: str) -> S.Spec:
    spec = S.load_spec(ref, candidate=True)
    if spec.raw["split"] != "private":
        raise PrivateError(f"{spec.spec_id} is not a private suite ({S.SPEC_SCHEMA_V6})")
    if spec.pin_mismatches:                                          # the fixture's own rules were then not checked
        raise PrivateError("the suite's pins do not match its fixture and the installed code: " + "; ".join(
            f"{k} pinned {want!r}, installed {have!r}" for k, want, have in spec.pin_mismatches))
    if not _CANARY.fullmatch(spec.raw["canary"]):
        raise PrivateError("the canary must be at least 16 ASCII letters, digits, '.', '_' or '-', or a scan could miss it")
    known = _canaries([])
    if spec.raw["canary"].casefold() in known:
        raise PrivateError("the suite needs a canary of its own: this one belongs to a public suite")
    if spec.spec_id.casefold() in {name.casefold() for names in known.values() for name in names}:
        raise PrivateError(f"{spec.spec_id} is the id of a public or held-out suite: give the private one another")
    marker = S.private_marker(spec.raw, spec.sha256, spec.path)
    V.publish(spec.path.parent / S.PRIVATE_MARKER, (json.dumps(marker, indent=2) + "\n").encode("utf-8"))
    return S.load_spec(str(spec.path))


def register_entry(spec: S.Spec) -> Dict[str, Any]:
    """Without the suite's name, which can say whose it is."""
    if spec.raw["split"] != "private":
        raise PrivateError(f"{spec.spec_id} is not a private suite")
    return {"spec_sha256": spec.sha256, "fixture_sha256": spec.pins["fixture_sha256"], "templates": len(spec.templates),
            "registered": _today()}


# -- held-out rotation -------------------------------------------------------------------------------------------------
def _earlier(folder: Path, split: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The templates of a split made before, from its registered file under `folder`."""
    for path in sorted(folder.rglob(f"{split['spec_id']}.json")):
        try:
            spec = S.load_spec(str(path))
        except S.SpecError:                                          # a candidate form, or another registration's file
            continue
        if spec.sha256 == split["spec_sha256"]:
            return S.thaw(spec.raw["templates"])
    raise PrivateError(f"{split['spec_id']} (sha256 {split['spec_sha256']}) is not found under {folder}: without every earlier "
                       "split nobody can tell that the new one is disjoint. Take it from the backup. Only a suite's first split "
                       "can also be written again from its seed and admission record (`python -m minilab.finbench.generate "
                       "heldout`)")


def rotate(public_id: str, folder: Path, say: Callable[[str], None] = print) -> Path:
    """Make, admit and register the next held-out split of a public suite. -> its spec file. Its seed, its admission and the spec
    go to a new folder `<folder>/<its id>/`; nothing in it is ever replaced, and an attempt that fails registers nothing."""
    suite = next((k for k, c in G.SUITES.items() if c["public"] == public_id and c["heldout"]), None)
    public = S.load_spec(public_id) if suite is not None else None
    if public is None or public.raw.get("heldout") is None:
        raise PrivateError(f"{public_id} is not the id of a public suite with a held-out split")
    if public.pin_mismatches:
        raise PrivateError(f"the installed code does not match the pins of {public_id}: the split could not be admitted")
    own, today = S.thaw(public.raw["heldout"]), _today()
    registered = [e for e in S.load_register()["heldout"] if e["public_spec"] == public_id]
    splits = list(registered)
    if own["spec_id"] not in {e["spec_id"] for e in splits}:
        splits.insert(0, {"public_spec": public_id, **own, "registered": public.raw["pre_registration"]["registered"],
                          "state": "active", "retired": None})
    left = {s["id"]: (G.capacity(s) - s["public"] - len(splits) * s["heldout"], s["heldout"])
            for s in G.SUITES[suite]["shapes"]}
    short = sorted(name for name, (free, need) in left.items() if free < need)
    if short:
        raise PrivateError(f"the fixture has too few unused invoices for another split of {', '.join(short)}: this suite cannot "
                           "be rotated again. A new suite version with larger pools can")
    number = len(splits) + 1
    new_id = f"{own['spec_id']}-{number}"
    home = Path(folder).expanduser().resolve() / new_id
    if S._in_git_tree(home) or home.is_relative_to(Path(__file__).resolve().parent):
        raise PrivateError("a held-out split is never stored inside the package or a git working tree (R4)")
    if home.exists():
        raise PrivateError(f"{home} exists: an earlier attempt's seed is never overwritten. If the split was not registered, "
                           "move the folder away and rotate again")
    earlier = [t for e in splits for t in _earlier(home.parent, e)]

    raw = G.build_spec("held-out", G.init_seed(home / "seed"), {"public_spec": public_id}, suite=suite, earlier=earlier,
                       number=number)
    whole = sorted(name for name, (free, need) in left.items() if free == need)
    raw["pre_registration"]["registered"] = today
    raw["disclosures"].append(
        f"Held-out split {number} of {public_id}, made on {today} with a new secret seed and registered in the package's "
        f"register.json, not in the public spec. It shares no binding and no task with the public split or the {len(splits)} "
        "held-out split(s) before it." + (
            f" For {len(whole)} generator templates it is all that was left, so whoever knows the public and every earlier "
            f"split can work out these instances: {', '.join(whole)}." if whole else ""))
    path = home / f"{new_id}.json"
    say(f"admitting {new_id} ({len(raw['templates'])} templates): every policy runs, which can take many minutes")
    record = A.admit(S.validate(raw, path, candidate=True), home / "admission")
    kept = A.write_record(record, home)
    if record["rejected"] or record["interrupted"] or not record["minimum_slice"]["met"]:
        raise PrivateError(f"{new_id} is not registered: {len(record['rejected'])} template(s) rejected, minimum slice "
                           f"{'met' if record['minimum_slice']['met'] else 'not met'}"
                           f"{', interrupted' if record['interrupted'] else ''}. See {kept}; the split before it stays active")
    G._admitted(raw, kept, judged=raw)
    new = S.validate(raw, path, candidate=True)
    G._write_private(path, G.spec_bytes(raw))
    retired = [e if e["state"] == "retired" else {**e, "state": "retired", "retired": today} for e in splits]
    register = S.load_register()                                     # again: admission took minutes, and others write it too
    if [e for e in register["heldout"] if e["public_spec"] == public_id] != registered:
        raise PrivateError(f"{new_id} is not registered: the entries of {public_id} in {S.REGISTER} changed during its "
                           f"admission. Check them, move {home} away and rotate again if a new split is still wanted")
    register["heldout"] = [e for e in register["heldout"] if e["public_spec"] != public_id] + retired + [
        {"public_spec": public_id, "spec_id": new_id, "spec_sha256": new.sha256, "templates": len(new.templates),
         "generator": G.GENERATOR, "registered": today, "state": "active", "retired": None}]
    data = json.dumps(register, indent=2) + "\n"
    # shortcut: no lock, so of two rotations that write in the same few milliseconds one entry is lost (git shows it, and the
    # printed split is not in the register); lock the file when several owners share one installation
    try:
        mode = S.REGISTER.stat().st_mode
        V.publish(S.REGISTER, data.encode("utf-8"))                  # through a file only this user can read
        os.chmod(S.REGISTER, mode)
    except OSError as e:
        raise PrivateError(f"{path} is ready, but {S.REGISTER} cannot be written ({type(e).__name__}). Put this in it:\n"
                           + data) from None
    S.load_spec(str(path))                                           # it loads as anyone with the file will load it
    say(f"{new_id}: {len(new.templates)} templates, all admitted, sha256 {new.sha256}")
    say(f"retired on {today}: " + ", ".join(e["spec_id"] for e in splits if e["state"] == "active"))
    if whole:
        say(f"note: for {len(whole)} of {len(left)} generator templates this split is all that was left. Keep the earlier "
            "splits secret, because together with the public one they give these instances away. The suite cannot be rotated again")
    say(f"back up the whole folder {home} (its seed alone does not bring the split back), and commit {S.REGISTER}")
    return path


# -- contamination -----------------------------------------------------------------------------------------------------
def _canaries(private: Iterable[S.Spec]) -> Dict[str, List[str]]:
    """canary (case folded) -> the suites that carry it. A held-out split has its public suite's."""
    out: Dict[str, List[str]] = {}
    splits = S.load_register()["heldout"]
    for spec in [*(S.load_spec(str(p)) for p in sorted(S.SPEC_DIR.glob("*.json"))), *private]:
        names = [spec.spec_id, *([spec.raw["heldout"]["spec_id"]] if spec.raw.get("heldout") else []),
                 *(e["spec_id"] for e in splits if e["public_spec"] == spec.spec_id)]
        known = out.setdefault(spec.raw["canary"].casefold(), [])
        known += [n for n in names if n not in known]
    return out


def _own_files() -> List[Path]:
    """The .json files in the folders of `PRIVATE_DIR`. Not `glob`, which passes over a folder that cannot be listed, such as a
    link to a drive that is not there."""
    try:
        inside = [S.PRIVATE_DIR / n for n in os.listdir(S.PRIVATE_DIR)] if os.path.lexists(S.PRIVATE_DIR) else []
        return sorted(folder / n for folder in inside if not folder.is_file() for n in os.listdir(folder)
                      if n.lower().endswith(".json"))
    except OSError as e:
        raise S.SpecError(f"{e.filename} cannot be read ({type(e).__name__}), and it could hold a private suite") from None


def canaries(paths: Iterable[Path] = ()) -> Dict[str, List[str]]:
    """Of the package's suites, of every private suite in a folder of `PRIVATE_DIR`, whatever its file is called, and of those
    at `paths`. SpecError if one of them cannot be read: a scan that leaves out a suite would call its leak clean."""
    own = []
    for path in _own_files():
        try:
            raw = json.loads(path.read_bytes())
        except (OSError, ValueError, RecursionError) as e:
            raise S.SpecError(f"{path} cannot be read ({type(e).__name__}), and it could be a private suite") from None
        if isinstance(raw, dict) and str(raw.get("schema")).startswith("finbench-spec/"):
            own.append(path)
    return _canaries(S.load_spec(str(p)) for p in [*own, *paths])


def _zlib(start: bytes) -> bool:
    """Whether a file that starts like this is a zlib stream. Its header can be two letters of a text, so it is tried."""
    try:
        zlib.decompressobj().decompress(start)
    except zlib.error:
        return False
    return len(start) > 1


def scan(path: Path, known: Dict[str, List[str]]) -> Iterator[Tuple[int, List[str]]]:
    """(line, suites) for every line of a text file (or a gzip of one) that holds a canary. Read in parts, because a corpus can
    have lines longer than the memory. PrivateError for what would look clean because it is not text."""
    if path.is_dir():
        raise PrivateError("a link to a folder: name its target to check it")
    # a UTF-16 text (Windows tools write it) has a zero byte between the letters, UTF-32 has three. The longest first: one can
    # begin another
    pattern = re.compile(b"|".join(b"\0{0,3}".join(re.escape(bytes([b])) for b in c.encode("utf-8"))
                                   for c in sorted(known, key=len, reverse=True)), re.I)
    keep = 4 * max(len(c.encode("utf-8")) for c in known)
    suffix = path.suffix.lower()
    with open(path, "rb") as plain, (
            gzip.GzipFile(fileobj=plain) if suffix == ".gz" or plain.peek(2)[:2] == _GZIP else plain) as fh:
        seen, line, rest = set(), 1, fh.read(1024)
        if (suffix in PACKED or rest.startswith(_PACKED_START) or _zlib(rest) or rest[257:262] == b"ustar"     # a tar's header
                or b"%PDF-" in rest):                                # a reader accepts it anywhere in the first 1,024 bytes
            raise PrivateError("a packed file: unpack it first")
        for part in itertools.chain([b""], iter(lambda: fh.read(_CHUNK), b"")):          # a small file is in `rest` already
            data = rest + part
            for m in pattern.finditer(data):
                hit = (line + data.count(b"\n", 0, m.start()), m.group().replace(b"\0", b"").decode("utf-8").casefold())
                if hit not in seen:                                  # the end of a part is looked at twice
                    seen.add(hit)
                    yield hit[0], known[hit[1]]
            cut = max(0, len(data) - keep)
            line, rest = line + data.count(b"\n", 0, cut), data[cut:]


def _files(path: Path, unread: List[OSError]) -> Iterator[Path]:
    """`unread` gets the error of every folder that cannot be listed."""
    if not path.is_dir():
        yield path
        return
    for folder, inside, names in os.walk(path, onerror=unread.append):
        inside.sort()
        linked = [n for n in inside if os.path.islink(os.path.join(folder, n))]        # which os.walk does not enter
        yield from (Path(folder) / n for n in sorted(names + linked))


def scan_main(a: argparse.Namespace) -> int:
    """Exit codes: 0 no canary, 1 found, 2 something could not be checked."""
    if hasattr(sys.stdout, "reconfigure"):                           # a path the console has no letters for is a finding too
        sys.stdout.reconfigure(errors="backslashreplace")
    known, found, unread = canaries(a.spec or ()), 0, 0
    folders: List[OSError] = []
    for root in a.paths:
        for path in _files(root, folders):
            try:
                for line, suites in scan(path, known):
                    print(f"{path}:{line}: canary of {', '.join(suites)}")
                    found += 1
            except (OSError, EOFError, ValueError, zlib.error) as e:
                print(f"not checked: {path}: {e if isinstance(e, PrivateError) else type(e).__name__}", file=sys.stderr)
                unread += 1
    for error in folders:
        print(f"not checked: {error.filename}: {type(error).__name__}", file=sys.stderr)
    unread += len(folders)
    print(f"{found} canary line(s) found; {len(known)} canaries of {len({n for names in known.values() for n in names})} suites"
          + (f"; {unread} file(s) or folder(s) NOT checked" if unread else ""))
    return 2 if unread else 1 if found else 0


# -- command line ------------------------------------------------------------------------------------------------------
def add_arguments(sub: Any) -> None:
    """Registers `COMMANDS` on the CLI's subparsers."""
    p = sub.add_parser("private", help="seal a private suite, or print its digest").add_subparsers(dest="action", required=True)
    for name, text in (("seal", "check a private suite and write its marker (again after every change)"),
                       ("digest", "print its digest and size, and the register line for an owner who wants to publish them")):
        p.add_parser(name, help=text).add_argument("suite", help="the id of a suite in ~/.arl/private, or the path of its spec")
    h = sub.add_parser("heldout", help="held-out splits").add_subparsers(dest="action", required=True)
    rp = h.add_parser("rotate", help="make, admit and register a new secret held-out split, and retire the one before it")
    rp.add_argument("--spec", required=True, help="the public suite's id")
    rp.add_argument("--dir", type=Path, default=None, help="the folder that holds every earlier split; the new one gets a "
                                                           f"folder of its own in it (default {HELDOUT_DIR})")
    cp = sub.add_parser("canary-scan", help="look for the canaries of public, held-out and private suites in text files")
    cp.add_argument("paths", nargs="+", type=Path, help="files and folders: a corpus, or run bundles (.gz files are read too)")
    cp.add_argument("--spec", action="append", type=Path, help="a private suite outside ~/.arl/private (may be repeated)")


def main(a: argparse.Namespace) -> int:
    try:
        if a.command == "canary-scan":
            return scan_main(a)
        if a.command == "heldout":
            rotate(a.spec, a.dir or HELDOUT_DIR)
            return 0
        spec = seal(a.suite) if a.action == "seal" else S.load_spec(a.suite)
        entry = register_entry(spec)
        print(f"{spec.spec_id}: {len(spec.templates)} templates, sha256 {spec.sha256}"
              + (f"; sealed in {spec.path.parent / S.PRIVATE_MARKER}" if a.action == "seal" else ""))
        if a.action == "digest":
            print(f"nothing is published. To register it, add this line to the list `private` in {S.REGISTER} and commit it:")
            print(json.dumps(entry))
        return 0
    except (PrivateError, S.SpecError, RunRefused, OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
