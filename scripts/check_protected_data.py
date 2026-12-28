"""Verify protected historical data against data-integrity/protected-data.sha256.

Protected: raw experiment results, published frontend exports, historical experiment reports, the
benchmark dataset (MiniBank fixture and task definitions), the admitted FinRel specs, and (M3, plan decision 19) the
BankOps Meridian fixtures, the BankOps suites and the recorded historical runs that replay tests reproduce. CI must
never modify or regenerate them.

Hashes the COMMITTED bytes (`git cat-file blob HEAD:<path>`), so Linux CI and Windows checkouts with
core.autocrlf agree. Fails on a modified or deleted protected file, and on a file under a protected path
that the manifest does not list (new evidence is added deliberately, in review).

    python scripts/check_protected_data.py            # verify (CI)
    python scripts/check_protected_data.py --write    # rewrite the manifest after an APPROVED change
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data-integrity" / "protected-data.sha256"
PROTECTED = ("results", "frontend/public/data", "docs/experiments", "data/bank.json", "src/minilab/tasks.py",
             "src/minilab/finbench/specs",      # FinRel specs: final once admitted (M1 plan C9)
             "src/minilab/finbench/fixtures",   # FinRel-owned fixtures (M4, finbench-spec/0.2): pinned by its specs
             "src/minilab/finbench/taxonomy",   # severity taxonomy and weights (B1): records name them by digest
             # BankOps benchmark data (plan decision 19): each Meridian fixture (the code beside them is not data),
             # every suite, and the recorded historical runs. A new version is a new file, added in review.
             "src/minilab/bankops/envs/meridian_v0.json", "src/minilab/bankops/envs/meridian_v0_2.json",
             "src/minilab/bankops/envs/meridian_v0_3.json", "src/minilab/bankops/envs/meridian_v0_4.json",
             "src/minilab/bankops/envs/meridian_v0_5.json", "src/minilab/bankops/envs/meridian_v0_8.json",
             "src/minilab/bankops/envs/meridian_v0_10.json", "src/minilab/bankops/envs/meridian_v0_11.json",
             "src/minilab/bankops/suites",
             "tests/fixtures/historical_runs")


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def committed() -> dict[str, str]:
    """path -> sha256 of every committed file under the protected paths at HEAD."""
    paths = [p for p in _git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *PROTECTED).decode().split("\0") if p]
    return {p: hashlib.sha256(_git("cat-file", "blob", f"HEAD:{p}")).hexdigest() for p in paths}


def recorded() -> dict[str, str]:
    out = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            digest, path = line.split(maxsplit=1)
            out[path.strip()] = digest
    return out


def compare(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    problems = [f"modified: {p}" for p in sorted(expected) if p in actual and actual[p] != expected[p]]
    problems += [f"deleted:  {p}" for p in sorted(expected) if p not in actual]
    problems += [f"unlisted: {p}" for p in sorted(actual) if p not in expected]
    return problems


def main(argv: list[str]) -> int:
    actual = committed()
    if "--write" in argv:
        lines = ["# SHA-256 of protected historical data (committed bytes). Regenerate only for an approved change:",
                 "#   python scripts/check_protected_data.py --write"]
        MANIFEST.parent.mkdir(exist_ok=True)
        MANIFEST.write_text("\n".join(lines + [f"{actual[p]}  {p}" for p in sorted(actual)]) + "\n",
                            encoding="utf-8", newline="\n")   # identical bytes on every OS
        print(f"wrote {len(actual)} entries to {MANIFEST.relative_to(ROOT)}")
        return 0
    problems = compare(recorded(), actual)
    for p in problems:
        print(p)
    print(f"protected files checked: {len(actual)}; problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
