"""Export the questions of the review kit for the review site (docs/roadmap/REVIEW_SITE.md).

Everything comes from the code that makes the kit's one-file page, `minilab.finbench.review.kit`: the site cannot tell a
practitioner another story than the kit, or than the one that is graded. Nothing is written here for one task.

Usage: python scripts/export_review.py [--check]     (writes or checks frontend/review/content.json)
"""

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minilab.finbench import spec as S  # noqa: E402
from minilab.finbench.annotations.store import MAX_NOTE, TAXONOMIES  # noqa: E402
from minilab.finbench.review import kit  # noqa: E402

SPEC = "finrel-0.7-dev"          # the kit's default suite (PK-1)
OUT = ROOT / "frontend" / "review" / "content.json"


def text(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def build() -> dict:
    spec = S.load_spec(SPEC)
    if spec.pin_mismatches:
        raise SystemExit(f"the installed code does not match the pins of {SPEC}: {', '.join(k for k, *_ in spec.pin_mismatches)}")
    env, made = kit.bank(spec), kit.sections(spec)
    return {
        "schema": "finrel-review-content/0.1", "spec_id": spec.spec_id, "spec_sha256": spec.sha256,
        "bank": text(made["bank"]), "help": text(made["help"]), "weigh": text(kit.WEIGH), "minutes": made["minutes"],
        "rules": [{"id": k, "name": name, "text": rule} for k, (name, rule) in kit.rules(env).items()],
        "policies": [{"id": p["id"], "text": p["text"]} for p in env.policies],
        "short": len(made["short"]),
        "tasks": [{"id": t.template_id, "family": t.family, "title": kit.title(spec, t), **kit.describe(env, spec, t)}
                  for t in made["short"] + made["rest"]],
        "taxonomy": kit.WEIGHTS_TAXONOMY,
        "tiers": [{"id": t["id"], "name": t["name"], "classes": list(t["classes"].values())}
                  for t in kit._tiers(TAXONOMIES[kit.WEIGHTS_TAXONOMY])],
        "max_note": MAX_NOTE}


def main(argv: "list[str]") -> int:
    data = (json.dumps(build(), ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    if argv == ["--check"]:
        same = OUT.is_file() and OUT.read_bytes().replace(b"\r\n", b"\n") == data
        print("content.json is current" if same else "content.json is out of date: run python scripts/export_review.py")
        return 0 if same else 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(data)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
