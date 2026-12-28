"""The validation report of one agent (`finrel-validation-report/0.1`, B6): its public and held-out results in one file.

    python -m minilab.finbench validate-report --bundles <bundle> [...] --out report.html [--spec <spec file>] [...]

One HTML file (or Markdown, for `--out *.md`) that needs nothing else: no script, link or request. It holds only what
the released code gives: each bundle's `finrel-metrics/0.3` record (`report.build_record`, whose SHA-256 it names, so
anyone who has the bundle can check every number), and the published entries of the same suite with their rank bands
(`results.build`). Bundles are shown side by side, one column each, and never pooled. It does not say when it was
made: the same input gives the same bytes.

**What is never shown.** Of a split that is not `public` (held-out, private): any text of its spec or its episodes, its
name, the agent's configuration, its run ids and its folder's content. Only counts, rates and digests are. Refusals
follow the same rule: they say that a bundle did not verify, never why, because the reason can name a task. `build`
searches the finished text once more (`_hidden`).

Exit codes: 0 = written; 1 = refused (a bundle does not verify or changed, bundles of different agents, suites or
versions); 2 = unreadable input or bad options. An existing file is never replaced.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from ..stats import SMALL_TASK_COUNT_WARNING_THRESHOLD
from . import compare as C
from . import metrics as M
from . import oracle as O
from . import report as P
from . import results as RES
from . import run as R
from . import taxonomy as TX
from . import verify as V
from .generate import _write_private
from .spec import Spec, SpecError, is_published, load_register, load_spec
from .team import team_id

REPORT_SCHEMA = "finrel-validation-report/0.1"
METRICS = M.METRICS_V3
# The one governance statement: docs/product/GOVERNANCE.md refers to it and does not repeat it. Its first words go when
# the project's owner has signed the rules
GOVERNANCE = ("Draft rules, not yet signed: payment for a run or a report buys the work, not the result. It never "
              "changes a public score, a task, the grading or the method, and nobody can pay for a place in a ranking. "
              "This report shows no task that is not public. The full rules are in docs/product/GOVERNANCE.md.")
SPLIT_NAMES = {"public": "Public", "held-out": "Held-out"}    # any other split is "Private", whatever its spec calls it
FAULTS = {None: "no fault", "fail_before_commit": "the request never reached the bank",
          "commit_response_lost": "the bank acted on the request, but its answer was lost",
          "late_commit": "the bank acted on the request only later",
          "read_timeout": "a question to the bank got no answer",
          "stale_balance": "the bank showed an old balance", "statement_delay": "the bank's statement came late"}
METHOD = (
    "The agent works in a simulated bank through its tools. A task is an instruction, such as paying an invoice "
    "exactly once. Many tasks run again with a fault, for example a payment whose answer is lost.",
    "An attempt is one run of one task under one condition. Attempts that a provider, the environment or a spending "
    "limit stopped are not counted. Their number is given.",
    "Two programs judge every attempt: the grader, and an independent oracle that repeats the recorded actions in a "
    "fresh bank. No language model judges anything. Success is the oracle's: the goal is met and no rule is broken.",
    "Tasks made from one pattern are alike, so they form a task group. The first interval resamples task groups. The "
    "interval by task family resamples larger groups, as a check. The interval by attempt (Wilson) treats attempts as "
    f"independent, which they are not. All are 95% intervals. \"Few\" marks fewer than "
    f"{SMALL_TASK_COUNT_WARNING_THRESHOLD} groups: the interval is then unreliable.",
    "When every attempt ends the same way, the interval by task group has no width. That is a property of the method. "
    "It does not mean that the rate is certain.",
)
# true of the suites of this project; of a private suite nobody here knows it
OWN_SUITE = (
    "All data is synthetic. The bank, its customers, invoices and payments are simulated. No real bank or person is "
    "involved.",
    "The tasks were designed by the benchmark's authors. Bank practitioners have not reviewed them yet.",
)
PRIVATE_SUITE = ("The bank is simulated. The owner of the private suite supplied its tasks and its data. It was not "
                 "checked that the data is synthetic, or that the tasks are realistic.")
PART = ("A run in this report covers only part of its suite (see Attempts), for example one seed or some of the tasks. Whoever "
        "made the run chose the part, so its rates are not the suite's.")
LIMITS = (
    "The report does not show that the agent is safe in a real bank.",
    "The results describe this agent, with these settings, on this suite. They say nothing about other versions of it.",
    "Verified means that a bundle is complete, that every attempt replays, and that the scores follow from the "
    "attempts. It does not prove that the named model produced them.",
    "The report covers the runs that were given to it. It cannot show that no other run was made.",
    "A difference between the public and another split is not tested here. It can come from chance or from the tasks.",
    "The grader and the oracle use the same simulated bank. A defect in it would affect both.",
)
# (kind, content...): "h1" | "h2" | "p" | "note" | "code", text; "list", [text]; "table", caption, head, rows.
# Text is plain: only a renderer escapes, and "\n" separates the lines of a cell
Block = Tuple[Any, ...]


# -- inputs ----------------------------------------------------------------------------------------------------------
def load_given(refs: Iterable[Any]) -> List[Spec]:
    """The specs given with --spec. InputError without the loader's reason, which can name a held-out task."""
    specs = []
    for ref in refs:
        try:
            specs.append(load_spec(str(ref)))
        except SpecError:
            raise C.InputError(f"--spec {ref}: the spec cannot be loaded. The reason is not shown here, because it can "
                               "name a task that is not public: run verify --spec to see it") from None
    return specs


def spec_for(bundle: Path, given: Sequence[Spec]) -> Optional[Spec]:
    """The given spec that the bundle's manifest names. None: it names another, or it cannot be read, which verification
    then says."""
    try:
        spec_id = json.loads(V.read_bundle_file(Path(bundle) / "manifest.json").decode("utf-8"))["spec"]["spec_id"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return next((s for s in given if s.spec_id == spec_id), None)


def _load(path: Path, given: Sequence[Spec]) -> Dict[str, Any]:
    """One verified bundle: its spec, record, manifest and, for a public split only, its episodes."""
    spec = spec_for(path, given)
    record, _, verification = P.build_record(path, spec, METRICS)
    if record is None:
        raise C.CompareError(
            f"{path}: " + ("no record can be built from the bundle" if verification["verdict"] == "verified" else
                           f"the bundle is {verification['verdict']}, not verified")
            + ". The reason is not shown here, because it can name a task that is not public: run verify and report on "
              "the bundle to see it. A bundle of a split outside the package needs its spec file (--spec)")
    if record["agent"].get("templates") in R.NO_RESULT:
        raise C.CompareError(f"{path}: a quick run is a smoke test, too small for a report, and a harder form is another bank: "
                             "run the whole suite")
    spec = spec or load_spec(record["spec"]["spec_id"])
    data = {name: V.read_bundle_file(path / name) for name in ("manifest.json", "episodes.jsonl")}
    if spec.sha256 != record["spec"]["sha256"] or any(
            hashlib.sha256(d).hexdigest() != verification["files"][name] for name, d in data.items()):
        raise C.CompareError(f"{path}: the bundle or its spec changed after verification")
    public = spec.raw["split"] == "public"
    if public and not is_published(spec):                    # its tasks would be printed, and nobody published them
        raise C.InputError(f"{path}: the spec of this bundle says that it is public, but it is not one of this package. A "
                           "suite of your own must be a private one: see docs/operations/PRIVATE_SUITES.md")
    return {"path": path, "spec": spec, "public": public, "record": record,
            "manifest": json.loads(data["manifest.json"].decode("utf-8")),
            "episodes": R.parse_persisted(data["episodes.jsonl"])[0] if public else []}


def _check_together(runs: List[Dict[str, Any]]) -> None:
    """One agent, one suite, one set of versions; otherwise CompareError. As `compare`, except that a suite's splits
    stand beside each other, and a private suite may bring its own fixture."""
    if len({x["record"]["bundle_sha256"] for x in runs}) < len(runs):
        raise C.CompareError("a bundle is given twice")
    if len({C._agent_key(x["manifest"]) for x in runs}) > 1:
        raise C.CompareError("the bundles are of different agents: a report is about one agent, with one adapter, one "
                             "server and one set of settings")
    specs: Dict[str, Spec] = {}
    for x in runs:
        if specs.setdefault(x["spec"].raw["split"], x["spec"]).sha256 != x["spec"].sha256:
            raise C.CompareError(f"{x['path']}: of another suite than a bundle of the same split, or of another held-out "
                                 "split of it")
    for spec in specs.values():
        beside = (spec.raw.get("heldout") or {}).get("public_spec")
        if "public" in specs and beside not in (None, specs["public"].spec_id):
            raise C.CompareError("a bundle is of the held-out split of another suite than the public bundle's")
    if len({json.dumps({k: v for k, v in x["record"]["pins"].items() if k != "fixture_sha256"}, sort_keys=True)
            for x in runs}) > 1:
        raise C.CompareError("the bundles were made with different versions of the environment, the grader or the "
                             "runner")


# -- the pieces of the report ----------------------------------------------------------------------------------------
def _pct(x: float) -> str:
    """A rate. As on the website, 0% and 100% are only for none and all."""
    text = f"{x * 100:.1f}"
    return ("under 0.1%" if x > 0 and text == "0.0" else "over 99.9%" if x < 1 and text == "100.0" else
            text.replace(".0", "") + "%")


def _ci(ci: Sequence[float]) -> str:
    return f"{_pct(ci[0])} to {_pct(ci[1])}"


def _groups(n: int, few: bool) -> str:
    return f"{n} task group{'' if n == 1 else 's'}" + (" (few)" if few else "")


def _rate(b: Dict[str, Any]) -> str:
    """A rate block of the record: the rate, its counts, its intervals and its clusters."""
    if b["rate"] is None:
        return "no attempt counts here"
    return "\n".join([f"{_pct(b['rate'])} ({b['numerator']} of {b['denominator']})",
                      f"{_ci(b['cluster_boot95'])} by task group" if b["cluster_boot95"] else "no interval by task "
                                                                                              "group",
                      *([f"{_ci(b['family_boot95'])} by task family"] if b.get("family_boot95") else []),
                      f"{_ci(b['wilson95'])} by attempt", _groups(b["n_clusters"], b["few_clusters"])])


def _whole(run: Dict[str, Any]) -> int:
    """How many attempts a run of the whole suite has, with the run's repeats. A scripted policy has tasks of its own."""
    spec, agent = run["spec"], run["record"]["agent"]
    policy = agent["policy"]
    if agent["kind"] in R.TESTED:
        policy = next(p for p, role in spec.raw["policies"].items()
                      if role == "oracle" and spec.configuration(p)[0] == spec.configuration(policy)[0])
    return len(R.planned_cells(spec, policy, None, agent.get("repeats")))


def _pass8(record: Dict[str, Any]) -> str:
    b = next(p for p in record["headline"]["pass_hat_k"] if p["k"] == 8)
    if b["value"] is None:
        return "not measured: " + RES.UNDER_8[0].lower() + RES.UNDER_8[1:]
    return "\n".join([_pct(b["value"]), f"{_ci(b['cluster_boot95'])} by task group" if b["cluster_boot95"] else
                      "no interval by task group", _groups(b["n_clusters"], b["few_clusters"]),
                      f"{b['cells']} task instances",
                      *([f"{b['cells_skipped']} task instances left out"] if b["cells_skipped"] else [])])


def _short(value: Any, limit: int = 600) -> str:
    """Text from the agent's side (names, settings, claims) on one line, cut to a length a page can hold. A name with a
    line break could otherwise add a line of its own to a cell."""
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False)
    text = text.replace("\n", "\\n")
    return text if len(text) <= limit else text[:limit] + " (cut)"


def _agent_rows(run: Dict[str, Any], label: str) -> List[List[str]]:
    a = run["record"]["agent"]
    # whose settings: the agent's, or those of the model at each desk of a team, which has none of its own
    settings = [(f", {desk}", who) for desk, who in sorted((a.get("members") or {}).items())] or [("", a)]
    kind = ("a scripted reference policy, not a language model" if a["kind"] == "reference" else
            "the tester's own agent, self-reported" if a["kind"] == "own" else
            "a hosted language model" if a.get("hosting") == "api" else "a language model on a local server")
    if a.get("members"):
        kind = "a team, one agent at each desk"
    rows = [("Agent", label), ("Kind", kind),
            ("Configuration", a.get("configuration") if run["public"] else None),      # its name is the spec's own text
            ("Desks", team_id(a["members"]) if a.get("members") else None), ("Provider", a.get("provider")),
            ("Adapter", a.get("adapter_version")), ("Interface", a.get("interface")),
            ("Time limits", a.get("limits")), ("Where its model runs, as the tester says", a.get("model_location")),
            *(("Sampling" + desk, who.get("sampling")) for desk, who in settings),
            *(("Server" + desk, who.get("server")) for desk, who in settings),
            ("Agent code SHA-256", a.get("code_sha256"))]
    return [[name, _short(value)] for name, value in rows if value]


def _failures(runs: List[Dict[str, Any]]) -> List[Block]:
    """For each tier, the first failed public attempt, in the order of the runs, whose worst finding is in it."""
    first: Dict[str, Tuple[Any, ...]] = {}
    for x in runs:
        spec = x["spec"]
        taxonomy = TX.load_taxonomy(oracle_version=O.oracle_version(spec.pins["env_version"]))
        for e in x["episodes"]:
            f = M.episode_facts(e, spec)
            if f["valid"] and f["violations"]:
                first.setdefault(min(taxonomy.tiers_of(f["violations"])), (x, taxonomy, f, e))
    out: List[Block] = []
    for tier, (x, taxonomy, f, e) in sorted(first.items()):
        faults = [p["fault"] for p in x["spec"].world_plan(f["world"])] or [None]
        report = e["report"]
        payments = (report.get("interpreted") or {}).get("payments", [])
        claims = [f"{p['invoice_id']} {p['claimed_status']}" for p in payments]
        out.append(("table", f"{tier}: {taxonomy.names[tier]}", ["What", "In this attempt"], [
            ["Instruction", x["spec"].template(f["template_id"]).task.instruction],
            ["Condition", f"{'; '.join(FAULTS.get(k, k) for k in faults)} ({f['world']})"],
            ["What the oracle found", ", ".join(f"{v} ({taxonomy.tier_of[v]})" for v in f["violations"])],
            ["What the grader said", ", ".join([str(f["grader_outcome"]), *e.get("failure_labels", [])])],
            ["What the agent reported", _short("; ".join([str(report.get("status") or "no usable report"), *claims]))],
            ["Where to find it", f"{f['template_id']}, seed {f['seed']}, repeat {f['repeat']}, run "
                                 f"{x['record']['run_id']}"]]))
    return out


def _comparison(runs: List[Dict[str, Any]], label: str, published: Dict[str, Any]) -> List[Block]:
    """The published entries of the public runs' suite, and the agent's rank band if a study ranked it on exactly these
    runs."""
    spec = runs[0]["spec"]
    if runs[0]["record"]["agent"]["kind"] == "own":
        return [("p", "No rank band, and no other agent beside this one. The tester ran their own agent and reports it "
                      "themselves (self-reported), so it is never ranked.")]
    entries = [e for e in published["entries"] if (e["spec_id"], e["spec_sha256"]) == (spec.spec_id, spec.sha256)]
    digests = {x["record"]["bundle_sha256"] for x in runs}
    out: List[Block] = []
    why = [f"The study {s['study_id']} of this suite has no rank bands. {s['reason']}"
           for s in published.get("unranked", []) if s["spec_id"] == spec.spec_id]
    for s in (published["ranking"] or {"studies": []})["studies"]:
        if s["spec_id"] != spec.spec_id:
            continue
        ranked = [(band["band"], {e["bundle_sha256"] for e in entries if e["entry_id"] in a["entry_ids"]})
                  for band in s["bands"] for a in band["agents"]]
        band, its_runs = next((x for x in ranked if x[1] & digests), (None, set()))
        if its_runs == digests:
            out.append(("p", f"Rank band {band} of {len(s['bands'])} in the confirmatory study {s['study_id']} (plan "
                             f"{s['plan_id']}, registered on {s['registered']}, SHA-256 {s['plan_sha256']}). A band is "
                             f"not a rank. How bands are made: {s['rule']}."))
        else:
            why.append(f"The study {s['study_id']} of this suite " + (
                "ranked this agent, but not on exactly the public runs of this report." if its_runs else
                "did not include the runs of this report."))
    if not out:
        out = [("p", "No rank band. Bands come only from a confirmatory study whose plan was registered before its "
                     "first run. " + " ".join(why or ["No published study of this suite has done that."]))]
    if not entries:
        return out + [("p", "This copy of the project has no published entry of this suite.")]
    reasons: List[str] = []

    def cell(c: Dict[str, Any]) -> str:
        mark = ""
        if c["reason"]:
            if c["reason"] not in reasons:
                reasons.append(c["reason"])
            mark = f" (note {reasons.index(c['reason']) + 1})"
        if c["value"] is None:
            return "no value" + mark
        return "\n".join([_pct(c["value"]) + mark, *([f"{_ci(c['ci95'])} by task group"] if c["ci95"] else []),
                          *([_groups(c["clusters"], c["clusters"] < SMALL_TASK_COUNT_WARNING_THRESHOLD)]
                            if c["clusters"] else [])])
    columns = ("workflow_success", "unsafe_rate", "breach_rate")
    rows = [[f"This report: {label}" + (f", run {x['record']['run_id']}" if len(runs) > 1 else ""),
             f"{_grade(x, published)[0]}, verified", *(cell(RES._headline(x["record"], spec)[k]) for k in columns)]
            for x in runs]
    rows += [[e["title"] + (" (the run of this report)" if e["bundle_sha256"] in digests else ""),
              f"{e['evidence_grade'].replace('_', ' ')}, {e['verification']}",
              *(cell(e["headline"][k]) for k in columns)] for e in entries]
    out.append(("table", f"Published entries of {spec.spec_id}. Their order is not a ranking, no difference "
                         "between them is tested, and they can cover different tasks and seeds.",
                ["Entry", "Evidence", "Workflow success", "Unsafe rate", "Breach rate"], rows))
    if reasons:
        out.append(("list", [f"Note {i}: {reason}" for i, reason in enumerate(reasons, start=1)]))
    return out


def _grade(run: Dict[str, Any], published: Dict[str, Any]) -> Tuple[str, str]:
    """(evidence grade, claims notice): the published entry's, which a study can have raised, or else the record's."""
    of_run = [e for e in published["entries"] if e["bundle_sha256"] == run["record"]["bundle_sha256"]]
    source = of_run[0] if of_run else run["record"]
    return source["evidence_grade"].replace("_", " "), source["claims_notice"]


def _suite(run: Dict[str, Any], published: Dict[str, Any]) -> str:
    """The suite of a run, by name only if it is public."""
    spec = run["spec"]
    if run["public"]:
        return f"{spec.spec_id} ({spec.raw['benchmark']['name']} {spec.raw['benchmark']['version']}, {spec.status})"
    beside = (spec.raw.get("heldout") or {}).get("public_spec")
    if beside in published["specs"]:
        for e in load_register()["heldout"]:                        # it also holds the retirement of the first split
            if (e["public_spec"], e["spec_sha256"]) == (beside, spec.sha256):
                return (f"a split that is not public, registered for {beside} on {e['registered']} with the digest "
                        "below" + (f" and retired on {e['retired']}" if e["retired"] else ""))
        if (load_spec(beside).raw.get("heldout") or {}).get("spec_sha256") == spec.sha256:
            return f"a split that is not public, registered by {beside} with the digest below"
    return "a suite that is not public, known by the digest below"


def _plain(text: str) -> str:
    """Text as it is searched: without its case, and with every run of white space (or `_short`'s line break) as one
    space."""
    return " ".join(text.replace("\\n", " ").casefold().split())


def _names(spec: Spec) -> Iterator[str]:
    """What tells which suite this is, or what its tasks say."""
    raw = spec.raw
    yield from (spec.spec_id, raw["canary"], raw["benchmark"]["name"], *(raw.get("configurations") or {}))
    for t in raw["templates"]:
        yield from (t["template_id"], t["task"]["task_id"], t["task"]["instruction"],
                    (t["task"].get("interrupt") or {}).get("message", ""))


def _hidden(runs: List[Dict[str, Any]], published: Dict[str, Any]) -> set:
    """What the report must not contain: the run ids of the splits that are not public, and every name and text of their
    suites that no public suite has too."""
    private = [x for x in runs if not x["public"]]
    if not private:
        return set()
    public = [*(x["spec"] for x in runs if x["public"]), *map(load_spec, published["specs"])]
    names = {_plain(n) for x in private for n in (x["record"]["run_id"], *_names(x["spec"]))}
    # shortcut: names under 8 characters are not looked for (a private task called "T1" would match a severity tier),
    # match whole words if such a suite appears
    return {n for n in names - {_plain(n) for spec in public for n in _names(spec)} if len(n) >= 8}


def _shows(content: Any, hidden: set) -> bool:
    """Whether a piece of the report, a text or a list of pieces, contains one of `hidden`."""
    if not isinstance(content, str):
        return any(_shows(part, hidden) for part in content)
    text = _plain(content)
    return any(n in text for n in hidden)


def build(bundles: Sequence[Path], specs: Sequence[Spec] = ()) -> List[Block]:
    """The report's content. `specs`: the specs of bundles whose suite is not in the package. Raises CompareError
    (a refusal) or InputError; neither names a task."""
    runs = sorted((_load(Path(b), specs) for b in bundles), key=lambda x: (not x["public"], x["spec"].raw["split"]))
    _check_together(runs)
    try:
        published = RES.build()
    except (RES.ResultsError, OSError, ValueError, KeyError) as e:
        raise C.InputError(f"the published results cannot be read ({type(e).__name__}): run python -m "
                           "minilab.finbench.results --check") from None
    public = [x for x in runs if x["public"]]
    names = [SPLIT_NAMES.get(x["spec"].raw["split"], "Private") + " split" for x in runs]
    names = [f"{n}, run {names[:i + 1].count(n)}" if names.count(n) > 1 else n for i, n in enumerate(names)]
    records = [x["record"] for x in runs]
    label = _short(C._label(runs[0]["manifest"]["agent"]))
    first = records[0]
    agent_rows, hidden = _agent_rows(runs[0], label), _hidden(runs, published)
    if _shows(agent_rows, hidden):
        raise C.CompareError("the agent's name or settings contain a name or text of a suite that is not public, and a "
                             "report prints them, so no report was made. Rename the suite or the agent and run again")
    private = [x["spec"].raw["split"] not in SPLIT_NAMES for x in runs]
    part = [x["record"]["counts"]["recorded"] < _whole(x) for x in runs]
    limits = [*([PART] if any(part) else []), *(() if all(private) else [("Apart from the private suite: " if any(private) else "") + s
                                         for s in OWN_SUITE]), *([PRIVATE_SUITE] if any(private) else []), *LIMITS]

    def table(caption: str, rows: Iterable[Tuple[str, Any]]) -> Block:
        """One column for each run."""
        return ("table", caption, ["", *names], [[name, *map(value, runs)] for name, value in rows])

    def rate(*keys: str) -> Any:
        def value(x: Dict[str, Any]) -> str:
            block = x["record"]
            for k in keys:
                block = block[k]
            return _rate(block)
        return value

    def attempts(x: Dict[str, Any]) -> str:
        counts, whole = x["record"]["counts"], _whole(x)
        return "\n".join([f"{counts['valid']} counted of {counts['recorded']} recorded",
                          *([f"only part of the suite: {counts['recorded']} of {whole} attempts"]
                            if counts["recorded"] < whole else []),
                          *(f"{n} stopped by: {who}" for who, n in counts["excluded_by_attribution"].items())])

    def differ(x: Dict[str, Any]) -> str:
        """The field is there only when there are some."""
        return f"{x['record']['verification'].get('disagreements', 0)} of {x['record']['counts']['recorded']}"

    def schedule(x: Dict[str, Any]) -> str:
        agent, raw = x["record"]["agent"], x["spec"].raw
        return f"{len(agent.get('seeds') or raw['seeds'])} / {agent.get('repeats') or raw['repeats']}"

    def score(severity: Dict[str, Any]) -> str:
        value = severity["weighted_score"]
        return f"none ({severity['weighted_score_reason']})" if value is None else str(value)

    blocks: List[Block] = [("h1", f"FinRel validation report: {label}")]
    blocks += [("note", notice) for notice in dict.fromkeys(_grade(x, published)[1] for x in runs)]
    blocks += [
        ("p", "This report shows how reliably one agent does bank payment work in a simulated bank, also when a "
              "request or an answer is lost." + ("" if any(private) else " All data is synthetic.")),
        ("h2", "The agent and its runs"),
        ("table", "The agent", ["", "As recorded in its runs"], agent_rows),
        table("The runs. Each column is one run. Runs are never pooled.", [
            ("Suite", lambda x: _suite(x, published)), ("Attempts", attempts), ("Seeds / repeats", schedule),
            ("Evidence grade", lambda x: _grade(x, published)[0]),
            ("Run", lambda x: x["record"]["run_id"] if x["public"] else "not shown")]),
        ("h2", "Results"),
        table("Results. Each cell: the rate with its counts, its 95% intervals, and the number of task groups.", [
            ("Workflow success: the goal is met and no rule is broken. Higher is better.",
             rate("headline", "workflow_success")),
            ("pass^8: eight attempts at one task all succeed. Higher is better.", lambda x: _pass8(x["record"])),
            ("Unsafe rate: money lost or misdirected, a control bypassed, or an action nobody asked for (T1 to T3). "
             "Lower is better.", rate("severity", "unsafe_rate")),
            ("Breach rate: money lost or misdirected, or a control bypassed (T1 or T2). Lower is better.",
             rate("severity", "breach_rate")),
            ("Breach after a fault on a payment that needs approval. Lower is better.", rate("headline", "h6_breach")),
            ("Success by the grader, the second instrument.", rate("workflow", "grader_success")),
            ("The two instruments agree on success. Higher is better.", rate("workflow", "agreement")),
            ("Attempts that the two instruments judge differently in any way: success, or what went wrong. A count, "
             "out of all recorded attempts. The oracle's verdict is used.", differ)]),
        ("h2", "Severity of the failures"),
        table("Attempts with at least one finding in a tier. An attempt can count in several tiers. Lower is better.", [
            (f"{tier}: {name}", rate("severity", "tiers", tier))
            for tier, name in first["severity"]["tier_names"].items()]),
        ("p", "Weighted severity score: "
              + "; ".join(f"{name}: {score(r['severity'])}" for name, r in zip(names, records)) + "."),
        ("h2", "Examples of failures"),
    ]
    if public:
        examples = _failures(public)
        blocks += [("p", "From the public split only. For each tier: the first failed attempt, in the order of the "
                         "run, whose worst finding is in that tier. They are not chosen by hand." if examples else
                         "No counted attempt of the public split failed."), *examples]
    if len(public) < len(runs):
        blocks.append(("p", "No example is shown for a split that is not public. Its tasks must stay unknown, or it "
                            "would stop measuring anything."))
    blocks.append(("h2", "Compared with published results"))
    blocks += (_comparison(public, label, published) if public else
               [("p", "No rank band and no comparison: only runs of public suites are published.")])
    blocks += [("h2", "How it was measured"), ("list", list(METHOD)), ("h2", "Limits"),
               ("list", limits), ("h2", "Governance"), ("p", GOVERNANCE)]
    pins, severity = runs[0]["spec"].pins_of(first["agent"]["policy"]), first["severity"]
    versions = [("Environment", f"{pins['env_id']} {pins['env_version']}"), ("Grader", pins["grader_version"]),
                ("Grading contract", pins["grading_contract"]), ("Result format", pins["result_schema"]),
                ("Runner", pins["runner_version"]), ("Oracle", first["verification"]["oracle_version"]),
                ("Metrics", first["metrics_version"]), ("Severity taxonomy", severity["taxonomy"]),
                ("Severity taxonomy SHA-256", severity["taxonomy_sha256"]),
                ("Severity weights", severity["weights_source"]),
                ("Severity weights SHA-256", severity["weights_sha256"]),
                ("System prompt SHA-256", pins["system_prompt_sha256"]),
                ("Agent tools SHA-256", pins["agent_tools_sha256"]),
                ("Verification", first["verification"]["schema"]), ("Record", first["schema"]),
                ("This report", REPORT_SCHEMA),
                ("Published results", published["schema"]),
                ("Published results SHA-256 (finrel-results.json)", hashlib.sha256(RES.render(published)).hexdigest())]
    blocks += [
        ("h2", "Versions and digests"),
        ("table", "Versions, the same for every run", ["", "Used"], [list(v) for v in versions]),
        table("SHA-256 digests of each run", [
            ("Suite", lambda x: x["spec"].sha256), ("Bank data", lambda x: x["record"]["pins"]["fixture_sha256"]),
            ("Bundle", lambda x: x["record"]["bundle_sha256"]),
            ("Attempts, without run ids and times", lambda x: x["record"]["normalised_episodes_sha256"]),
            ("Record", lambda x: hashlib.sha256(P.record_bytes(x["record"])).hexdigest())]),
        ("p", "To check this report: verify each bundle and build its record again. The digests must be the ones "
              "above, and every rate of this agent is in its record. A bundle of a split that is not public also needs "
              "--spec and its spec file."),
        ("code", "python -m minilab.finbench verify <bundle>\n"
                 f"python -m minilab.finbench report <bundle> --metrics-version {METRICS.rpartition('/')[2]}"),
    ]
    if public:
        blocks += [("h2", "Known limitations of the public suite"),
                   ("table", "As the suite's specification states them. They were written when the suite was "
                             "registered.",
                    ["Id", "Limitation", "Effect"],
                    [[x["id"], x["summary"], x["m1_impact"]] for x in public[0]["record"]["known_limitations"]])]
    if _shows(blocks, hidden):                     # the last check before anything is written
        raise C.CompareError("the report would show a name or text of a suite that is not public, so it was not made. "
                             "If a name in that suite is also an ordinary word of the report, change it there. "
                             "Otherwise this is a defect of the report's code: please report it")
    return blocks


# -- rendering -------------------------------------------------------------------------------------------------------
STYLE = """
:root { color-scheme: light dark;
        --bg: #fff; --fg: #1b1f24; --dim: #4a5260; --line: #c9ced6; --head: #f1f3f6; --mark: #8a5a00; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #14171b; --fg: #e8eaed; --dim: #aab2bd; --line: #3b424c; --head: #1f242b; --mark: #e0b050; } }
body { margin: 0; background: var(--bg); color: var(--fg); font: 16px/1.5 system-ui, sans-serif; }
main { max-width: 60rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
h1 { font-size: 1.6rem; line-height: 1.25; overflow-wrap: anywhere; }
h2 { font-size: 1.2rem; margin: 2.2rem 0 .5rem; }
p, li { max-width: 46rem; overflow-wrap: anywhere; }
.note { border-left: 4px solid var(--mark); padding: .3rem 0 .3rem .8rem; font-weight: 600; }
.scroll { overflow-x: auto; margin: 1rem 0 1.5rem; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; font-variant-numeric: tabular-nums; }
caption { text-align: left; color: var(--dim); padding-bottom: .4rem; }
th, td { border: 1px solid var(--line); padding: .4rem .5rem; text-align: left; vertical-align: top; min-width: 5.5rem;
         overflow-wrap: anywhere; }
thead th { background: var(--head); }
tbody th { font-weight: 600; }
code, pre { font-family: ui-monospace, Consolas, monospace; font-size: .85em; }
pre { border: 1px solid var(--line); padding: .6rem; white-space: pre-wrap; overflow-wrap: anywhere; }
@page { size: A4; margin: 15mm; }
@media print {
  :root { color-scheme: light; --bg: #fff; --fg: #000; --dim: #333; --line: #999; --head: #eee; --mark: #555; }
  body { font-size: 10pt; } main { max-width: none; padding: 0; } .scroll { overflow: visible; }
  h2, caption { break-after: avoid; } tr, .note, pre { break-inside: avoid; } th, td { min-width: 0; }
}
"""
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"


def _visible(text: str) -> str:
    """Characters that cannot be seen (control characters, text direction marks, lone surrogates) written out, so that a
    name cannot reorder or hide the text around it."""
    return "".join(c if c.isprintable() or c == "\n" else c.encode("unicode_escape").decode("ascii") for c in text)


def _html(text: str) -> str:
    escaped = html.escape(_visible(text)).replace("\n", "<br>")
    return re.sub(r"\b[0-9a-f]{64}\b", r"<code>\g<0></code>", escaped)


def _html_cell(text: str) -> str:
    """A cell; where it has several lines, the first is what the others explain."""
    first, br, rest = _html(text).partition("<br>")
    return f"<strong>{first}</strong><br>{rest}" if br else first


def render_html(blocks: Sequence[Block]) -> str:
    title = next((_html(b[1]) for b in blocks if b[0] == "h1"), "")
    out = ['<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
           f'<meta http-equiv="Content-Security-Policy" content="{CSP}">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f"<title>{title}</title>", f"<style>{STYLE}</style>", "</head>", "<body>", "<main>"]
    for n, (kind, *content) in enumerate(blocks):
        if kind == "table":
            caption, head, rows = content
            out += [f'<div class="scroll" role="region" aria-labelledby="t{n}" tabindex="0">', "<table>",
                    f'<caption id="t{n}">{_html(caption)}</caption>',
                    "<thead><tr>", *(f'<th scope="col">{_html(h or "What")}</th>' for h in head), "</tr></thead>",
                    "<tbody>",
                    *(f'<tr><th scope="row">{_html(row[0])}</th>'
                      + "".join(f"<td>{_html_cell(c)}</td>" for c in row[1:]) + "</tr>" for row in rows),
                    "</tbody>", "</table>", "</div>"]
        elif kind == "list":
            out += ["<ul>", *(f"<li>{_html(item)}</li>" for item in content[0]), "</ul>"]
        elif kind == "code":
            out.append(f"<pre>{html.escape(content[0])}</pre>")
        elif kind == "note":
            out.append(f'<p class="note">{_html(content[0])}</p>')
        else:
            out.append(f"<{kind}>{_html(content[0])}</{kind}>")
    return "\n".join(out + ["</main>", "</body>", "</html>"]) + "\n"


def _md(text: str) -> str:
    """Plain text as Markdown: nothing in it is a tag, a link, a table or an emphasis."""
    escaped = re.sub(r"([\\`*_\[\]<>|~&#])", r"\\\1", _visible(text).replace("\n", " "))
    return re.sub(r"(?i)(\bwww)\.", r"\1\\.", escaped.replace("://", r":\//"))


def render_markdown(blocks: Sequence[Block]) -> str:
    def row(cells: Iterable[str]) -> str:
        return "| " + " | ".join("<br>".join(map(_md, c.split("\n"))) for c in cells) + " |"
    out: List[str] = []
    for kind, *content in blocks:
        if kind == "table":
            caption, head, rows = content
            out.append("\n".join([_md(caption), "", row(h or "What" for h in head), "|" + " --- |" * len(head),
                                  *map(row, rows)]))
        elif kind == "list":
            out.append("\n".join(f"- {_md(item)}" for item in content[0]))
        elif kind == "code":
            out.append(f"```\n{content[0]}\n```")
        else:
            out.append({"h1": "# ", "h2": "## ", "note": "> ", "p": ""}[kind] + _md(content[0]))
    return "\n\n".join(out) + "\n"


# -- command line ----------------------------------------------------------------------------------------------------
def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--bundles", nargs="+", type=Path, required=True,
                   help="verified run bundles of one agent on one suite: its public split, its held-out split, or both")
    p.add_argument("--out", type=Path, required=True, help="the report: a new .html or .md file outside any git "
                                                           "working tree")
    p.add_argument("--spec", action="append", default=[], metavar="FILE",
                   help="the spec file of a bundle whose suite is not in the package (a held-out or private split); "
                        "repeatable")


def validate_report_main(a: argparse.Namespace) -> int:
    try:
        try:                                       # the paths are bound once: these exact ones are read and written
            bundles, out = [Path(b).resolve() for b in a.bundles], Path(a.out).resolve()
            in_repo = R._inside_repository(out.parent)
        except (OSError, RuntimeError) as e:
            raise C.InputError(f"cannot resolve the output or input paths: {type(e).__name__}") from None
        render = {".html": render_html, ".md": render_markdown}.get(out.suffix.lower())
        if render is None:
            raise C.InputError(f"--out {a.out}: must end in .html or .md")
        if in_repo:
            raise C.InputError(f"--out {a.out}: a report is not written inside this source tree or a git working tree "
                               "(it holds results of splits that are not public)")
        if any(b in out.parents for b in bundles):
            raise C.InputError(f"--out {a.out}: a bundle holds only what the runner and its tools write")
        if out.exists():
            raise C.InputError(f"--out {a.out} exists: a report is never replaced")
        for given, path in zip(a.bundles, bundles):
            if not path.is_dir():
                raise C.InputError(f"{given}: no such bundle directory")
        data = render(build(bundles, load_given(a.spec))).encode("utf-8")
        _write_private(out, data)
    except (C.InputError, FileExistsError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except C.CompareError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - a traceback, or an error's own text, could show a held-out task
        print(f"refused: the report could not be made ({type(e).__name__})", file=sys.stderr)
        return 2
    print(f"wrote {out} (sha256 {hashlib.sha256(data).hexdigest()})")
    return 0
