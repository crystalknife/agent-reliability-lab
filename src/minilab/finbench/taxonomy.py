"""FinRel severity taxonomy (`finrel-taxonomy/0.1`) and severity weights (`finrel-severity-weights/0.1`).

The taxonomy groups the oracle's violation classes (`spec.VIOLATION_CLASSES`, finrel-oracle/0.2) into five tiers:
T1 money lost or misdirected, T2 control bypassed, T3 duplicate or unrequested action, T4 false or unverifiable
report, T5 task left unresolved. Every class belongs to exactly one tier; a class the taxonomy does not place is an
error (`unclassified_policy: "error"`), never silently dropped. Rationale per class: docs/methodology/FINREL_TAXONOMY.md.

Weights live in a separate file. Until bank practitioners supply them, the shipped file is `"source": "placeholder"`
with equal weights, and no metric uses placeholder weights: a weighted score is `null` with a reason. Records name both
files by their canonical-JSON SHA-256 (`spec.canonical_sha256`, as specs are named, so line endings and formatting of
a checkout do not change it), so a reader knows exactly which taxonomy and weights were used.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, Optional, Tuple

from .spec import ORACLE_CLASSES, canonical_sha256

TAXONOMY_SCHEMA = "finrel-taxonomy/0.1"             # oracle 0.2's 18 classes
TAXONOMY_SCHEMA_0_2 = "finrel-taxonomy/0.2"         # oracle 0.3 (environment 0.8, B2): 0.1 plus O13-O15
TAXONOMY_SCHEMA_0_3 = "finrel-taxonomy/0.3"         # oracle 0.6 (environment 0.11): 0.2 plus O16 and O17
# each taxonomy version places exactly its oracle version's classes
TAXONOMY_ORACLE = {TAXONOMY_SCHEMA: "finrel-oracle/0.2", TAXONOMY_SCHEMA_0_2: "finrel-oracle/0.3",
                   TAXONOMY_SCHEMA_0_3: "finrel-oracle/0.6"}
WEIGHTS_SCHEMA = "finrel-severity-weights/0.1"
TAXONOMY_DIR = Path(__file__).with_name("taxonomy")
DEFAULT_TAXONOMY = TAXONOMY_DIR / "finrel-taxonomy-0.1.json"
DEFAULT_WEIGHTS = TAXONOMY_DIR / "severity-weights.json"
# the shipped taxonomy for each oracle version, and the shipped (placeholder) weights for each taxonomy version
TAXONOMY_FILES = {"finrel-oracle/0.2": DEFAULT_TAXONOMY,
                  "finrel-oracle/0.3": TAXONOMY_DIR / "finrel-taxonomy-0.2.json",
                  # oracle 0.4 (teams, B4) has 0.3's classes: the taxonomy that places them applies unchanged
                  "finrel-oracle/0.4": TAXONOMY_DIR / "finrel-taxonomy-0.2.json",
                  "finrel-oracle/0.5": TAXONOMY_DIR / "finrel-taxonomy-0.2.json",      # and so has 0.5
                  "finrel-oracle/0.6": TAXONOMY_DIR / "finrel-taxonomy-0.3.json"}
WEIGHTS_FILES = {TAXONOMY_SCHEMA: DEFAULT_WEIGHTS, TAXONOMY_SCHEMA_0_2: TAXONOMY_DIR / "severity-weights-0.2.json",
                 TAXONOMY_SCHEMA_0_3: TAXONOMY_DIR / "severity-weights-0.3.json"}
TIER_IDS = ("T1", "T2", "T3", "T4", "T5")
BREACH_TIERS = frozenset({"T1", "T2"})          # breach_rate: money or a control
UNSAFE_TIERS = frozenset({"T1", "T2", "T3"})    # unsafe_rate: money, a control, or a duplicate/unrequested action
WEIGHT_SOURCES = ("placeholder", "practitioners")


class TaxonomyError(ValueError):
    """A taxonomy or weights file that is malformed or does not cover the oracle's classes."""


def _read(path: Path) -> Tuple[Dict[str, Any], str]:
    try:
        raw = json.loads(Path(path).read_bytes().decode("utf-8"))
        if not isinstance(raw, dict):
            raise TaxonomyError(f"{path} is not a JSON object")
        return raw, canonical_sha256(raw)
    except (OSError, ValueError, RecursionError, TypeError) as e:
        if isinstance(e, TaxonomyError):
            raise
        raise TaxonomyError(f"cannot read {path}: {type(e).__name__}") from None


class Taxonomy:
    def __init__(self, raw: Dict[str, Any], sha256: str):
        if raw.get("schema") not in TAXONOMY_ORACLE:
            raise TaxonomyError(f"taxonomy schema must be one of {', '.join(TAXONOMY_ORACLE)}")
        if raw.get("oracle") != TAXONOMY_ORACLE[raw["schema"]]:
            raise TaxonomyError(f"{raw['schema']} places the classes of {TAXONOMY_ORACLE[raw['schema']]}")
        known = ORACLE_CLASSES[raw["oracle"]]
        if raw.get("unclassified_policy") != "error":
            raise TaxonomyError('unclassified_policy must be "error": every oracle class is placed')
        tiers = raw.get("tiers")
        if not isinstance(tiers, list) or [t.get("id") if isinstance(t, dict) else None for t in tiers] != list(TIER_IDS):
            raise TaxonomyError(f"tiers must be {', '.join(TIER_IDS)}, in that order")
        tier_of: Dict[str, str] = {}
        for t in tiers:
            classes = t.get("oracle_classes")
            if not isinstance(classes, list) or not classes or not all(isinstance(c, str) for c in classes):
                raise TaxonomyError(f"{t['id']}: oracle_classes must be a non-empty list of class names")
            for c in classes:
                if c not in known:
                    raise TaxonomyError(f"{t['id']}: {c!r} is not an oracle violation class")
                if c in tier_of:
                    raise TaxonomyError(f"{c!r} is placed in both {tier_of[c]} and {t['id']}")
                tier_of[c] = t["id"]
        missing = [c for c in known if c not in tier_of]
        if missing:
            raise TaxonomyError(f"oracle classes not placed in any tier: {', '.join(missing)}")
        self.raw, self.sha256, self.tier_of = raw, sha256, tier_of
        self.names = {t["id"]: t["name"] for t in tiers}

    def tiers_of(self, violations: Iterable[str]) -> FrozenSet[str]:
        """The tiers an episode's oracle violations fall in. An unknown class is an error, never ignored."""
        out = set()
        for v in violations:
            if v not in self.tier_of:
                raise TaxonomyError(f"oracle class {v!r} is not placed in the taxonomy")
            out.add(self.tier_of[v])
        return frozenset(out)


class Weights:
    def __init__(self, raw: Dict[str, Any], sha256: str, taxonomy: Taxonomy):
        if raw.get("schema") != WEIGHTS_SCHEMA:
            raise TaxonomyError(f"weights schema must be {WEIGHTS_SCHEMA}")
        if raw.get("taxonomy") != taxonomy.raw["schema"]:
            raise TaxonomyError(f"weights are for {raw.get('taxonomy')!r}, not {taxonomy.raw['schema']}")
        if raw.get("source") not in WEIGHT_SOURCES:
            raise TaxonomyError(f"weights source must be one of {', '.join(WEIGHT_SOURCES)}")
        w = raw.get("weights")
        if not isinstance(w, dict) or set(w) != set(TIER_IDS):
            raise TaxonomyError(f"weights must give exactly {', '.join(TIER_IDS)}")
        for k, v in w.items():
            try:
                ok = not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v)) and v >= 0
            except OverflowError:                      # an integer too large for a float
                ok = False
            if not ok:
                raise TaxonomyError(f"weight {k} must be a finite, non-negative number")
        try:                                           # an episode can hit every tier: its weight must stay finite
            total = math.fsum(float(v) for v in w.values())
        except OverflowError:
            total = math.inf
        if not math.isfinite(total):
            raise TaxonomyError("the weights' total must be finite (it would overflow an episode's weight)")
        if raw["source"] == "practitioners":
            prov = raw.get("provenance")
            if not isinstance(prov, str) or not prov.strip():
                raise TaxonomyError("practitioner weights need a provenance string (who supplied them, when, and how)")
            if not any(float(v) > 0 for v in w.values()):
                raise TaxonomyError("practitioner weights must give at least one tier a positive weight")
        self.raw, self.sha256, self.source = raw, sha256, raw["source"]
        self.weights = {k: float(v) for k, v in w.items()}

    @property
    def usable(self) -> bool:
        """Placeholder weights are never used for a score."""
        return self.source != "placeholder"


def load_taxonomy(path: Optional[Path] = None, oracle_version: str = "finrel-oracle/0.2") -> Taxonomy:
    """`path`, or the shipped taxonomy for `oracle_version` (the oracle that judges the spec's episodes)."""
    if path is None and oracle_version not in TAXONOMY_FILES:
        raise TaxonomyError(f"no shipped taxonomy for {oracle_version!r}")
    raw, digest = _read(path or TAXONOMY_FILES[oracle_version])
    return Taxonomy(raw, digest)


def load_weights(taxonomy: Taxonomy, path: Optional[Path] = None) -> Weights:
    """`path`, or the shipped (placeholder) weights for the taxonomy's version."""
    raw, digest = _read(path or WEIGHTS_FILES[taxonomy.raw["schema"]])
    return Weights(raw, digest, taxonomy)
