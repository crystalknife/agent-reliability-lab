"""FinRel analysis helpers (`finrel-analysis/0.1`, M5): consistency and clustering statistics over persisted episodes.

They complement `metrics.py` (rates with Wilson and cluster-bootstrap intervals, the H6 and generic recovery
contrasts), which writes the record. These helpers read a bundle's episodes directly and change no record format.

- `pass_hat_k`: the probability that k independent attempts at the same cell (template, world, seed) all succeed,
  estimated per cell without bias as C(c, k) / C(n, k) from n attempts with c successes (the pass^k of
  tau-bench), then averaged over the cells that have at least k attempts. It needs repeated attempts: a run with
  `repeats` >= k, or several runs of the same model merged.
- `icc_oneway`: the intraclass correlation ICC(1) of a 0/1 outcome clustered by template (one-way ANOVA, unbalanced
  groups). It tells how much of the variation lies between templates, which sizes how many templates a study needs.

With deterministic reference policies every attempt of a cell is identical: pass^k equals pass^1, and the ICC
only describes the suite's design. Neither is a statistical claim about a model on its own.

    python -m minilab.finbench.analysis <bundle> [<bundle> ...]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import run as R
from .spec import SpecError, load_spec
from .team import member_key

ANALYSIS_VERSION = "finrel-analysis/0.1"


def pass_hat_k(attempts: Dict[Any, Sequence[bool]], k: int) -> Dict[str, Any]:
    """pass^k over cells: {k, cells (with at least k attempts), cells_skipped, value (None without cells)}."""
    if not (isinstance(k, int) and k >= 1):
        raise ValueError("k must be a positive integer")
    per_cell = []
    skipped = 0
    for outcomes in attempts.values():
        n, c = len(outcomes), sum(1 for o in outcomes if o)
        if n < k:
            skipped += 1
            continue
        per_cell.append(math.comb(c, k) / math.comb(n, k))
    value = sum(per_cell) / len(per_cell) if per_cell else None
    return {"k": k, "cells": len(per_cell), "cells_skipped": skipped,
            "value": None if value is None else round(value, 6)}


def icc_oneway(groups: Dict[Any, Sequence[float]]) -> Optional[float]:
    """ICC(1) from a one-way ANOVA with unequal group sizes; None when it is undefined (fewer than two groups, no
    replication within groups, or no variance at all)."""
    data = [list(map(float, v)) for v in groups.values() if len(v) > 0]
    g = len(data)
    n_total = sum(len(v) for v in data)
    if g < 2 or n_total <= g:
        return None
    grand = sum(sum(v) for v in data) / n_total
    ss_between = sum(len(v) * (sum(v) / len(v) - grand) ** 2 for v in data)
    ss_within = sum(sum((x - sum(v) / len(v)) ** 2 for x in v) for v in data)
    ms_between = ss_between / (g - 1)
    ms_within = ss_within / (n_total - g)
    k0 = (n_total - sum(len(v) ** 2 for v in data) / n_total) / (g - 1)
    denominator = ms_between + (k0 - 1) * ms_within
    if denominator == 0:
        return None
    return round((ms_between - ms_within) / denominator, 6)


def _success(episode: Dict[str, Any]) -> bool:
    return episode.get("outcome") == "success"


def _cell(episode: Dict[str, Any]) -> Tuple[str, str, int]:
    f = episode.get("finbench") or {}
    return f.get("template_id"), f.get("world"), episode.get("seed")


def summarise(episodes: Iterable[Dict[str, Any]], ks: Sequence[int] = (1, 2, 4),
              generator_templates: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """pass^k (grader outcome `success`) for each k, and the ICC of success by template (and by generator template,
    when `generator_templates` maps template ids to it), over valid episodes (those the run attributes to the agent:
    provider and environment failures are excluded). A repeated observation (the same run and episode twice) is
    refused: it is not another attempt."""
    by_cell: Dict[Tuple[str, str, int], List[bool]] = defaultdict(list)
    by_template: Dict[str, List[float]] = defaultdict(list)
    seen = set()
    excluded = 0
    for e in episodes:
        # one planned observation of one run: (run id, plan index). Two worlds with identical fault plans share an
        # episode id but not an index; the same bundle passed twice repeats both
        identity = ((e.get("finbench") or {}).get("run_id"), (e.get("finbench") or {}).get("index"))
        if identity in seen:
            raise ValueError(f"observation {identity[1]} of run {identity[0]} appears twice: one attempt is counted once")
        seen.add(identity)
        if R._attribution(e) != "agent":
            excluded += 1
            continue
        ok = _success(e)
        by_cell[_cell(e)].append(ok)
        by_template[_cell(e)[0]].append(1.0 if ok else 0.0)
    out = {"schema": ANALYSIS_VERSION, "episodes": sum(len(v) for v in by_cell.values()),
           "excluded_by_attribution": excluded, "pass_hat_k": [pass_hat_k(by_cell, k) for k in ks],
           "icc_success_by_template": icc_oneway(by_template), "templates": len(by_template)}
    if generator_templates:
        by_generator: Dict[str, List[float]] = defaultdict(list)
        for template, values in by_template.items():
            by_generator[generator_templates.get(template, template)].extend(values)
        out.update(icc_success_by_generator_template=icc_oneway(by_generator), generator_templates=len(by_generator))
    return out


def cohort_key(manifest: Dict[str, Any]) -> str:
    """What must be equal for attempts to be pooled: the spec and its digest, the pins and the agent's identity (kind,
    policy, model and adapter, sampling including its seed, the server's description, the code digest). Not the run
    id, and not the seeds, templates or repeats selected: the cells themselves say which were run."""
    agent = dict(manifest.get("agent") or {})
    agent.pop("seeds", None)                  # the grid selection: default seeds and the same list run the same grid
    agent.pop("repeats", None)
    agent.pop("templates", None)
    server = agent.pop("server", None) or {}
    if isinstance(server, dict):                         # else it is damaged: `verify` refuses it
        server = {k: v for k, v in server.items() if k != "model_path"}
    if isinstance(agent.get("members"), dict):           # a team (B4): the same at every desk
        agent["members"] = {desk: member_key(who) for desk, who in agent["members"].items()}
    return json.dumps({"spec": manifest.get("spec"), "pins": manifest.get("pins"), "agent": agent, "server": server},
                      sort_keys=True)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m minilab.finbench.analysis", description=__doc__.split("\n")[0])
    ap.add_argument("bundles", nargs="+", type=Path, help="run bundles of the same spec and agent (merged)")
    ap.add_argument("--k", type=int, action="append", default=None, help="k for pass^k (repeatable; default 1, 2, 4)")
    a = ap.parse_args(argv)
    episodes: List[Dict[str, Any]] = []
    cohort = None
    for bundle in a.bundles:
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        if manifest["agent"].get("templates") in R.NO_RESULT:
            print(f"refused: {bundle}: {R.NO_RESULT_IS}; neither is pooled with other attempts", file=sys.stderr)
            return 2
        if cohort is None:
            cohort, spec_id = cohort_key(manifest), manifest["spec"]["spec_id"]
        elif cohort_key(manifest) != cohort:
            print(f"refused: {bundle} is another spec, version or agent than the first bundle; attempts of different "
                  "setups are never pooled", file=sys.stderr)
            return 2
        records, integrity = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
        if any(integrity.values()):
            print(f"refused: {bundle} has persistence problems: {integrity}", file=sys.stderr)
            return 2
        episodes += records
    try:
        spec = load_spec(spec_id)
        generators = {t["template_id"]: t["provenance"]["template"] for t in spec.raw["templates"]
                      if t["provenance"]["kind"] == "generated"}
    except SpecError:
        generators = {}
    try:
        print(json.dumps(summarise(episodes, a.k or (1, 2, 4), generators), indent=2, sort_keys=True))
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
