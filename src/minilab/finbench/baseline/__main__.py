"""Run one human baseline attempt in the local console (loopback only, offline).

    python -m minilab.finbench.baseline --spec finrel-0.6-dev --template FR6-F1-PAY-01@1 \\
        --baseliner B-007 --role "payments operations, 3 years"
    python -m minilab.finbench.baseline --practice --spec finrel-0.6-dev --template FR6-F1-PAY-01@1
    python -m minilab.finbench.baseline --withdraw B-007

Open the printed address, with its #token, in a browser on this computer. The token is printed only here and is
needed by every API request. The record and its action log are written at the finish (default
~/.arl/finrel/baselines/); Ctrl+C closes the console. See docs/operations/BASELINE_PROTOCOL.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..run import _lock_bundle, _unlock_bundle
from ..spec import load_spec
from . import store
from .server import BIND, ConsoleServer
from .session import Session


def profile_warning(out: Path, home: Path, windows: bool) -> Optional[str]:
    """On Windows the records only inherit their folder's permissions (no 0600): outside the user profile, other
    accounts on the PC may be able to read them."""
    if windows and not out.is_relative_to(home):
        return (f"warning: {out} is outside your user profile ({home}). On Windows the records only inherit this "
                "folder's permissions, which may let other accounts read them: keep --out inside your profile.")
    return None


def save_or_show(record: Dict[str, Any], actions: Dict[str, Any], out: Path) -> None:
    """Save a finished attempt. If the store refuses it or the disk fails, keep it in an owner-only `.unsaved` file
    under the participant's prefix (withdrawal removes it); if even that fails, show only the record, never the action
    log, which is then lost."""
    try:
        path = store.save(record, actions, out)
    except (OSError, ValueError) as e:
        reason = f"{type(e).__name__}: {e}"
        pending = store.pending_of(record, actions, out) if isinstance(e, OSError) else None
        if pending is not None:            # durable already: recovery completes it, no second copy is needed
            print(f"The attempt was NOT completed ({reason}). It is kept, owner-only, in {pending}; the next console "
                  "start on this records folder completes it.", file=sys.stderr)
            return
        try:
            kept = store.keep_unsaved(record, actions, out, reason)
        except (OSError, ValueError) as e2:
            print(f"The attempt was NOT saved ({reason}), and could not be kept ({type(e2).__name__}: {e2}). Its "
                  "action log is lost. The record was:", file=sys.stderr)
            print(json.dumps(record, indent=1, sort_keys=True), file=sys.stderr)
            return
        print(f"The attempt was NOT saved ({reason}). It is kept, owner-only, in {kept} for you to review; it is not a "
              "record, and withdrawing the participant deletes it.", file=sys.stderr)
        return
    print(f"Attempt recorded: {path}\nPress Ctrl+C to close the console.")
    leftovers = sorted(p.name for p in out.glob(f".{record['baseliner']}_*.tmp"))
    if leftovers:                          # a staged copy whose removal failed: visible, and withdrawal covers it
        print(f"warning: staged copies could not be removed: {', '.join(leftovers)}. The next console start removes "
              "them; --withdraw deletes them too.", file=sys.stderr)


def _report_recovery(report: Dict[str, List[Any]]) -> None:
    for path in report["completed"]:
        print(f"Recovered: completed the save of {path.name}, which a console had stopped before finishing.")
    for path in report["removed"]:
        print(f"Removed a staged copy that a write left behind: {path.name}")
    for problem in report["problems"]:
        print(f"Needs your attention: {problem}", file=sys.stderr)


def _withdraw(baseliner: str, out: Path) -> int:
    try:
        report = store.withdraw(baseliner, out)
    except store.RecordError as e:
        raise SystemExit(f"refused: {e}") from None
    for path in report["deleted"]:
        print(f"deleted {path.name}")
    for path, why in report["failed"]:
        print(f"could NOT delete {path.name} ({why}): delete it by hand", file=sys.stderr)
    if not report["deleted"] and not report["failed"]:
        print(f"no files of {baseliner} in {out}")
    return 1 if report["failed"] else 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m minilab.finbench.baseline",
                                 description="FinRel human baseline console: one attempt at one spec instance, on "
                                             "127.0.0.1 only. Nothing leaves this computer.")
    ap.add_argument("--spec", help="a spec id (e.g. finrel-0.6-dev) or the path of a held-out spec file")
    ap.add_argument("--template", help="the instance (template id) to attempt")
    ap.add_argument("--world", default=None, help="the template's world (default: none)")
    ap.add_argument("--seed", type=int, default=None, help="one of the spec's seeds (default: its first)")
    ap.add_argument("--baseliner", help="pseudonymous id: B- and digits, e.g. B-007 (recorded attempts)")
    ap.add_argument("--role", help="'<function>, <N> years', e.g. 'payments operations, 3 years' (recorded attempts)")
    ap.add_argument("--practice", action="store_true", help="a practice attempt: graded, never recorded")
    ap.add_argument("--out", type=Path, default=store.DEFAULT_DIR,
                    help=f"record directory, outside every git working tree (default: {store.DEFAULT_DIR})")
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--withdraw", metavar="B-ID",
                    help="delete every file of this participant from the records folder (--out), then exit")
    a = ap.parse_args(argv)
    if a.withdraw is None and not (a.spec and a.template):
        ap.error("--spec and --template are required (or --withdraw B-<id>)")
    if a.withdraw is None and a.practice:
        return _console(a, None)
    if a.withdraw is None:                   # refused before the spec loads and before anyone starts
        problems = store.identity_problems(a.baseliner, a.role)
        if problems:
            ap.error("; ".join(problems))
    try:
        out = store.check_directory(a.out)
    except store.RecordError as e:
        ap.error(str(e))
    warning = profile_warning(out, Path.home().resolve(), os.name == "nt")
    if warning:
        print(warning, file=sys.stderr)
    try:
        out.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = _lock_bundle(out)             # one console (or withdrawal) per records folder: recovery is safe
    except OSError:
        raise SystemExit(f"refused: another console or withdrawal is using {out} (or it cannot be locked); close it "
                         "first") from None
    try:
        if a.withdraw is not None:
            return _withdraw(a.withdraw, out)
        _report_recovery(store.recover(out))
        return _console(a, out)
    finally:
        _unlock_bundle(out, lock)


def _console(a: argparse.Namespace, out: Optional[Path]) -> int:
    try:
        session = Session(load_spec(a.spec), a.template, world=a.world, seed=a.seed, practice=a.practice,
                          baseliner=a.baseliner, role=a.role,
                          on_finish=None if out is None else (lambda rec, log: save_or_show(rec, log, out)))
    except ValueError as e:                  # SpecError is a ValueError
        raise SystemExit(f"refused: {e}") from None
    try:
        server = ConsoleServer((BIND, a.port), session)
    except OSError as e:
        raise SystemExit(f"cannot listen on {BIND}:{a.port} ({e.strerror or e}); is another console running?") from None
    # the token only ever appears here, on the owner's terminal, in the fragment the browser keeps to itself
    print(f"{'Practice' if a.practice else 'Recorded'} attempt ready: open "
          f"http://{BIND}:{server.server_address[1]}/#{server.token} in a browser on this computer (the whole "
          "address). Ctrl+C closes the console.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    if out is not None and session.record is None:
        print("Closed before the finish: nothing was recorded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
