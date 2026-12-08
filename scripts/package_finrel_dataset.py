"""Package the FinRel public dataset (M6): a deterministic zip of the public split.

    python scripts/package_finrel_dataset.py --out dist/

Contents, under `finrel-public-<versions>/`:
- `README.md`: the dataset card (`docs/methodology/FINREL_DATASET_CARD.md`);
- `LICENSE-DATA`: CC BY 4.0;
- `specs/<spec_id>.json`: every spec shipped in the package with `split: public` (a held-out spec is never in the
  package, and would be refused here);
- `fixtures/<file>`: each fixture those specs pin (a FinRel fixture, or the Meridian fixture of the pinned
  environment version), checked against the spec's `fixture_sha256` pin;
- `SHA256SUMS`: the SHA-256 of every file above.

Deterministic: entries sorted, a fixed timestamp (1980-01-01), fixed permissions and compression, LF line endings,
so the same tree gives the same bytes on every platform. Prints the archive's path and SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from minilab.bankops.envs.meridian import FIXTURES, MeridianEnv  # noqa: E402
from minilab.finbench import spec as S  # noqa: E402

CARD = ROOT / "docs" / "methodology" / "FINREL_DATASET_CARD.md"
LICENSE_DATA = ROOT / "LICENSE-DATA"
EPOCH = (1980, 1, 1, 0, 0, 0)


def _text(path: Path) -> bytes:
    """A text file's bytes with LF line endings (a Windows checkout may have CRLF)."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def collect() -> Dict[str, bytes]:
    """name in the archive -> bytes. Refuses anything that is not public, or a fixture that does not match its pin."""
    specs = sorted(S.SPEC_DIR.glob("*.json"))
    files: Dict[str, bytes] = {"README.md": _text(CARD), "LICENSE-DATA": _text(LICENSE_DATA)}
    versions: List[str] = []
    for path in specs:
        spec = S.load_spec(str(path))
        if spec.raw["split"] != "public":
            raise SystemExit(f"refused: {path.name} is not a public spec")
        files[f"specs/{path.name}"] = _text(path)
        versions.append(spec.raw["benchmark"]["version"])
        fixture = (S.FIXTURE_DIR / spec.raw["fixture"]) if spec.raw.get("fixture") else FIXTURES[spec.pins["env_version"]]
        digest = MeridianEnv(json.loads(fixture.read_text(encoding="utf-8")), version=spec.pins["env_version"]).fixture_sha256
        if digest != spec.pins["fixture_sha256"]:
            raise SystemExit(f"refused: {fixture.name} does not match {spec.spec_id}'s fixture pin")
        files[f"fixtures/{fixture.name}"] = _text(fixture)
    sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))
    files["SHA256SUMS"] = sums.encode("utf-8")
    files["__versions__"] = "-".join(sorted(set(versions))).encode()
    return files


def build(files: Dict[str, bytes]) -> bytes:
    prefix = f"finrel-public-{files['__versions__'].decode()}/"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in sorted(n for n in files if n != "__versions__"):
            info = zipfile.ZipInfo(prefix + name, date_time=EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3                     # Unix, on every platform
            z.writestr(info, files[name], compresslevel=9)
    return buf.getvalue()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True, help="output directory")
    a = ap.parse_args(argv)
    files = collect()
    data = build(files)
    a.out.mkdir(parents=True, exist_ok=True)
    target = a.out / f"finrel-public-{files['__versions__'].decode()}.zip"
    target.write_bytes(data)
    print(f"{target} sha256 {hashlib.sha256(data).hexdigest()} ({len(files) - 1} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
