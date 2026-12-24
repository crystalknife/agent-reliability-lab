"""`python -m minilab.finbench annotations kit|import|export|withdraw`. Exit codes: 0 = done; 1 = refused (a bundle that is
not verified or changed; what was imported before it stays); 2 = bad input, or a store or file that cannot be used."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

from ..baseline.store import profile_warning
from ..generate import _write_private
from ..spec import is_published
from ..validation_report import load_given, spec_for
from . import export as E
from . import imports as I
from . import store as S


def add_store_argument(p: argparse.ArgumentParser) -> None:
    p.add_argument("--store", type=Path, default=S.DEFAULT_STORE,
                   help=f"the annotation store, outside every git working tree (default {S.DEFAULT_STORE})")


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="action", required=True)
    kp = sub.add_parser("kit", help="write the review page for bank practitioners: one HTML file to send (PRACTITIONER_REVIEW.md)")
    kp.add_argument("--out", type=Path, required=True, help="the file to write; an existing file is never replaced")
    # 0.8-dev has the tasks of 0.7-dev, which has every generator template of 0.6-dev and seven more: one review covers all three
    kp.add_argument("--spec", default="finrel-0.8-dev", help="a public suite of this package (default finrel-0.8-dev)")
    ip = sub.add_parser("import", help="add verified run bundles, human baseline records and practitioners' answers to the store")
    ip.add_argument("bundles", nargs="*", type=Path, help="run bundle directories; one already there adds nothing")
    ip.add_argument("--spec", default=None,
                    help="spec id or path, used for the bundles whose manifest names it (needed for a held-out or "
                         "private spec; default: the spec id each manifest names)")
    ip.add_argument("--baseline-records", type=Path, default=None,
                    help="also a directory of finrel-baseline/0.1 records from the baseline console")
    ip.add_argument("--answers", type=Path, default=None,
                    help="also the answers file that one practitioner sent back (needs --annotator and --role)")
    ip.add_argument("--annotator", default=None, help="with --answers: whose they are, A- and digits, e.g. A-007 (never a name)")
    ip.add_argument("--role", default=None, help="with --answers: '<function>, <N> years', e.g. 'payments operations, 3 years'")
    ep = sub.add_parser("export", help="write every row as JSON lines (without what agents did and task texts)")
    ep.add_argument("--out", type=Path, required=True, help="the file to write; an existing file is never replaced")
    ep.add_argument("--with-notes", action="store_true", help="include the free-text notes")
    wp = sub.add_parser("withdraw", help="delete every row of one annotator (A-...) or baseliner (B-...)")
    wp.add_argument("person", help="the participant number, e.g. A-007")
    for each in (ip, ep, wp):
        add_store_argument(each)


def open_store(path: Path, create: bool = False) -> Path:
    where = S.prepare(path, create=create)
    warning = profile_warning(where.parent, Path.home().resolve(), os.name == "nt")
    if warning:
        print(warning, file=sys.stderr)
    return where


def annotations_main(a: argparse.Namespace) -> int:
    try:
        if a.action == "import":
            return _import(a)
        if a.action == "kit":
            return _kit(a)
        store = open_store(a.store)
        if a.action == "withdraw":
            for table, n in S.withdraw(store, a.person).items():
                print(f"deleted {n} {table[:-1]}{'' if n == 1 else 's'} of {a.person}")
            print("Files exported earlier and backups of the store still hold these rows: delete them, then make a new "
                  "backup."
                  + (" The records folder of the baseline console holds them too: withdraw there as well."
                     if a.person.startswith("B-") else ""))
            return 0
        count = E.export(store, a.out, notes=a.with_notes)
    except (OSError, ValueError, sqlite3.Error) as e:             # RecordError and InputError are ValueErrors
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"wrote {a.out}: " + ", ".join(f"{count.get(k, 0)} {k}s" for k in ("run", "episode", "annotation", "judgment",
                                                                          "baseline")))
    left = count.get("notes_left_out", 0)
    if left:
        print(f"{left} note{'' if left == 1 else 's'} left out (--with-notes includes them; read them first)")
    if count.get("not_public"):
        print(f"{count['not_public']} run(s) are not of a public split: keep this file as private as the store")
    return 0


def _import(a: argparse.Namespace) -> int:
    if not a.bundles and a.baseline_records is None and a.answers is None:
        raise S.RecordError("give at least one bundle, --baseline-records or --answers")
    specs = load_given([a.spec] if a.spec else [])
    store = open_store(a.store, create=True)
    for bundle in a.bundles:
        try:
            added = I.import_bundle(bundle, store, spec_for(bundle, specs))
        except S.RecordError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        print(f"{bundle}: " + (f"{added['episodes']} episodes added" if added["episodes"] else "already in the store"))
    if a.baseline_records is not None:
        print(f"{I.import_baselines(a.baseline_records, store)} baseline records added")
    if a.answers is not None:
        n = I.import_answers(a.answers, store, a.annotator, a.role)
        print(f"{a.answers}: {n['added']} answers added, {n['corrected']} corrected, {n['unchanged']} already in the store, for "
              f"{a.annotator} ({a.role})")
        if n["corrected"]:
            print(f"{a.annotator} had answered these differently. If this file is another person's, withdraw {a.annotator} and "
                  "import each file under its own number")
    return 0


def _kit(a: argparse.Namespace) -> int:
    from ..review import kit               # here, not above: only this action needs the page, which loads a web server's module
    (spec,) = load_given([a.spec])
    if not is_published(spec):
        raise S.RecordError("the kit is sent to people outside: only for a public suite of this package")
    page = kit.page(spec)
    _write_private(a.out, page)
    print(f"wrote {a.out}: {page.count(b'data-task=')} tasks of {spec.spec_id}, {len(page) // 1024} kB. Send this file")
    return 0
