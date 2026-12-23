"""`python -m minilab.finbench review`: open the review page for one annotator (loopback only, offline)."""

from __future__ import annotations

import argparse
import sqlite3
import sys

from ..annotations.cli import add_store_argument, open_store
from ..annotations.store import RecordError
from .session import Review


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--annotator", required=True, help="pseudonymous id: A- and digits, e.g. A-007 (never a name)")
    p.add_argument("--role", required=True, help="'<function>, <N> years', e.g. 'payments operations, 3 years'")
    add_store_argument(p)
    p.add_argument("--port", type=int, default=8781)


def review_main(a: argparse.Namespace) -> int:
    """Exit codes: 0 = closed; 2 = refused (identity, store or port)."""
    # here, not above: every finbench command builds this parser, and only this one may load a web server
    from ..local_page import BIND
    from .server import ReviewServer
    try:
        review = Review(a.store, a.annotator, a.role)        # who, before the store is touched
        review.store = open_store(a.store)
        server = ReviewServer((BIND, a.port), review)
    except (RecordError, sqlite3.Error, OSError, OverflowError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    # the token only ever appears here, in the fragment that the browser keeps to itself
    print(f"Review page for {a.annotator}: open http://{BIND}:{server.server_address[1]}/#{server.token} in a browser "
          "on this computer (the whole address). Ctrl+C closes it; everything saved is kept.", flush=True)
    server.serve_until_ctrl_c()
    return 0
