"""FinRel command line.

    python -m minilab.finbench run --spec finrel-0.1-dev --agent reference:careful
    python -m minilab.finbench run --spec finrel-0.2-dev --agent local:qwen3-4b --base-url http://127.0.0.1:8081/v1 --seeds 1
    python -m minilab.finbench run --spec finrel-0.2-dev --agent api:<profile> --seeds 1 --dry-run
    python -m minilab.finbench run --spec finrel-0.2-dev --agent api:<profile> --seeds 1 --budget-usd 5 --approve-paid-run
    python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python my_agent.py" --quick
    python -m minilab.finbench play --name <any name> [--tasks 10 | --templates ...] [--spec finrel-0.8-dev] [--out <folder>]
    python -m minilab.finbench run --spec finrel-0.6-team --team maker=api:<profile>,checker=reference:careful --dry-run
    python -m minilab.finbench probe <profile> --approve-paid-run
    python -m minilab.finbench profiles
    python -m minilab.finbench admit --spec finrel-0.1-dev
    python -m minilab.finbench verify <bundle directory>
    python -m minilab.finbench report <bundle directory> [--metrics-version 0.2|0.3|0.4|0.5] [--weights file]
                                      [--baselines ratings.json | --synthetic-baselines]
    python -m minilab.finbench decide --bundle <run> --limits limits.json
    python -m minilab.finbench decide --bundle <new run> --before <old run> [--margin 0.05]
    python -m minilab.finbench compare <bundle A> <bundle B> [...] [--plan <plan.json>] [--json <out.json>]
    python -m minilab.finbench plan-size --delta 0.10 --family-size 4 --from-compare <compare.json>
    python -m minilab.finbench horizon <bundle> [...] (--baseline-records <dir> | --baselines <ratings.json> | --synthetic-baselines)
                                       [--json <out.json>] [--svg <dir>]
    python -m minilab.finbench multiagent <single-agent bundle> <team bundle> [...] [--json <out.json>]
    python -m minilab.finbench annotations import <bundle> [...] | export --out <rows.jsonl> | withdraw A-<number>
    python -m minilab.finbench annotations kit --out <review.html> [--spec <public suite>]
    python -m minilab.finbench annotations import --answers <file> --annotator A-<number> --role "payments operations, 3 years"
    python -m minilab.finbench review --annotator A-<number> --role "payments operations, 3 years"
    python -m minilab.finbench validate-report --bundles <bundle> [...] --out <report.html|report.md> [--spec <spec file>]
    python -m minilab.finbench private seal|digest <suite>
    python -m minilab.finbench heldout rotate --spec <public suite>
    python -m minilab.finbench canary-scan <file or folder> [...]

`run` exit codes: 0 = the run completed; 1 = the run started but stopped early (its bundle is incomplete);
2 = refused before anything was written (invalid or unreadable spec, pin mismatch, unknown agent, output inside
this repository or another git working tree).

Hosted (paid) models (`api:<profile>`, profiles in ~/.arl/finbench/profiles.json or `--profiles`): `--dry-run`
prints a cost estimate and sends nothing; a real run needs `--budget-usd` and `--approve-paid-run`. A run stopped
by its budget exits 1 and is left resumable (`resume <bundle> --budget-usd <larger> --approve-paid-run`).

Your own agent (`own:<name>` with `--start "<command>"`, docs/operations/OWN_AGENT.md): the command is started once for every
episode and finds the episode's address in FINREL_URL (plain HTTP) and FINREL_MCP_URL (MCP). The result is self-reported and
never ranked. `--quick` (also for local models) plays every situation once without a fault and once with one: a smoke test.

Teams (`--team role=kind:name,...`, specs with configurations): the desks named choose the configuration. A team of
reference policies must be a declared one; any other team runs the cells of the configuration's careful team. Hosted
desks share one budget; local desks share one `--base-url`.

`admit` exit codes: 0 = every template admitted and the minimum slice met; 1 = the record was written but a
template was rejected or the minimum slice is not met; 2 = refused before anything was judged.

`verify` exit codes: 0 = verified; 1 = failed (a named problem); 2 = unverifiable (the installed code or the spec
needed to check the bundle is not available). `verification.json` is written into the bundle unless the bundle is
inside this repository or another git working tree.

`compare` exit codes: 0 = compared; 1 = refused (a bundle does not verify or changed after verifying, the bundles
are not of one spec and version, fewer than two distinct agents, two bundles hold the same attempt of one agent, or
the plan does not match them); 2 = unreadable input (a missing bundle directory, plan or spec) or bad options.

`horizon` exit codes: 0 = estimated (a null horizon states its reason); 1 = refused (a bundle does not verify or
changed, bundles of different specs); 2 = unreadable input (a bundle, ratings or spec) or bad options.

`multiagent` exit codes: 0 = computed; 1 = refused (a bundle does not verify or changed, or the bundles are not a
single agent's and its teams' on one spec); 2 = unreadable input (a bundle or spec) or bad options.

`report` exit codes: 0 = `record.json` written; 1 = refused (the bundle does not verify, changed during reporting,
or the oracle's exposure disagrees with the grader); 2 = the bundle is unverifiable here, or the record could not be
written (inside a git working tree, or a write error).
"""

from __future__ import annotations

import argparse
import json
import dataclasses
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import admission
from . import report as reporting
from . import verify as verification
from ..bankops.cli import capture_server_props
from ..bankops.models import ConfigError as ModelConfigError, is_loopback
from . import harbor as HB
from . import hosted as H
from . import private as PRV
from . import study as ST
from . import team as T
from .agent_door import EPISODE_S, SILENCE_S, OwnAgent
from .run import (DEFAULT_OUT, FORM_SELECTIONS, LOOPBACK_ONLY, NO_RESULT, NO_RESULT_IS, QUICK, ModelAgent, RunRefused,
                  floors, planned_cells, repeats_problem, run)
from .spec import SpecError, load_spec


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m minilab.finbench",
                                description="FinRel benchmark harness (scripted reference policies; local and hosted models).")
    sub = p.add_subparsers(dest="command", required=True)
    rp = sub.add_parser("run", help="run a spec with a reference policy or a local model and write a run bundle")
    rp.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    who = rp.add_mutually_exclusive_group(required=True)
    who.add_argument("--agent",
                     help="reference:<policy> (e.g. reference:careful), local:<model_id> for a model behind a local "
                          "OpenAI-compatible server (no credential), api:<profile> for a hosted, paid model, or own:<name> "
                          "for your own agent (with --start)")
    who.add_argument("--team",
                     help="one agent per desk, e.g. maker=api:<profile>,checker=reference:careful (kinds as for --agent)")
    rp.add_argument("--base-url", default=None, help="local:<model_id> only: the server's OpenAI-compatible root")
    rp.add_argument("--cells", default=None, help="model runs only: whose cell grid to run (default: the oracle "
                                                  "policy's, which covers every template and world)")
    rp.add_argument("--seeds", default=None, help="model runs only: comma-separated subset of the spec's seeds")
    what = rp.add_mutually_exclusive_group()
    what.add_argument("--templates", type=lambda ids: ids.split(","), default=None,
                    help="local:<model_id> and own:<name> only: comma-separated template ids to play, for an agent that is too "
                         "slow for the whole suite; recorded, and never shown as a run of all of it")
    what.add_argument("--quick", dest="templates", action="store_const", const=QUICK,
                    help="local:<model_id> and own:<name> only: every situation once without a fault and once with one. A smoke "
                         "test: no interval, no comparison, never published")
    what.add_argument("--form", dest="templates", type=lambda x: f"form-{x}", choices=tuple(FORM_SELECTIONS),
                      help="--form a, b, c or d: the situations in which a payment meets a fault, on the bank in that harder "
                           "form (docs/roadmap/HARDER_FORMS.md); any agent; never published. Read the four with `harder`. "
                           "On environment 0.11 only a and d; a leaves out tasks that withhold tools")
    rp.add_argument("--repeats", type=int, default=None,
                    help="model runs only: play every cell this often (default: the spec's own number; pass^8 needs 8)")
    rp.add_argument("--temperature", type=float, default=None, help="local:<model_id> only (default 0)")
    rp.add_argument("--max-tokens", type=int, default=None, help="local:<model_id> only: per-response output cap "
                                                                 "(default 512)")
    rp.add_argument("--sampling-seed", type=int, default=None, help="local:<model_id> only: sampling seed")
    rp.add_argument("--timeout", type=float, default=None, help="local:<model_id>: seconds per model request; own:<name>: "
                                                                "seconds your agent may take for its next call (default 300)")
    _start_arg(rp)
    rp.add_argument("--episode-timeout", type=float, default=None,
                    help=f"own:<name> only: seconds one episode may take (default {EPISODE_S:g})")
    rp.add_argument("--model-location", default=None,
                    help="own:<name> only: where your agent's model runs and who can read what it is sent, in your words; "
                         "recorded. A suite that is not public needs it")
    rp.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    rp.add_argument("--quiet", action="store_true", help="print only the final line")
    rp.add_argument("--live-db", type=Path, default=None,
                    help="also record names, counts and outcomes of the run in this SQLite file for the live pages (public "
                         "suites only; docs/live-dashboard.md)")
    _workers_arg(rp)
    _hosted_args(rp, run_args=True)
    from . import play as PL
    PL.add_arguments(sub.add_parser("play", help="a person plays tasks on a local page, through the same door as an own agent"))
    ap = sub.add_parser("admit", help="run every declared policy and judge every template (admission gate)")
    ap.add_argument("--spec", default="finrel-0.1-dev", help="spec id (in the package) or path to a spec .json")
    ap.add_argument("--out", type=Path, default=None, help=f"output directory (default {DEFAULT_OUT})")
    vp = sub.add_parser("verify", help="verify a run bundle against its spec and the installed code")
    vp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    vp.add_argument("--spec", default=None, help="spec id or path (default: the spec id the bundle's manifest names)")
    pp = sub.add_parser("report", help="write the metrics record of a verified run bundle (record.json)")
    pp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    pp.add_argument("--spec", default=None, help="spec id or path (default: the spec id the bundle's manifest names)")
    pp.add_argument("--metrics-version", choices=("0.1", "0.2", "0.3", "0.4", "0.5"), default="0.1",
                    help="finrel-metrics version: 0.1 (default; every published record), 0.2 (clusters by "
                         "generator template, adds the headline block with pass^k and the unsafe rate), 0.3 "
                         "(0.2 plus severity tiers, breach and unsafe rates, family intervals and cost), 0.4 "
                         "(0.3 plus the time-horizon block, null without baselines) or 0.5 (0.4 plus the task, the "
                         "controls and the report as three results)")
    pp.add_argument("--weights", type=Path, default=None,
                    help="finrel-severity-weights/0.1 file for --metrics-version 0.3 or later (default: the shipped "
                         "placeholder weights, under which the weighted score is null)")
    _baseline_args(pp, required=False)
    pp.add_argument("--floors", action="store_true",
                    help="also print what two scripts that do no work reach on the same episodes (plays them: minutes for "
                         "a whole suite)")
    from . import harder as HD
    HD.add_arguments(sub.add_parser("harder", help="is a form of the bank harder than the one before: the rule fixed "
                                                   "beforehand, on four `run --form` bundles of one agent"))
    cp = sub.add_parser("compare", help="paired comparison of two or more verified bundles of one spec (finrel-metrics/0.2)")
    cp.add_argument("bundles", nargs="+", type=Path, help="one verified run bundle per agent")
    cp.add_argument("--plan", type=Path, default=None,
                    help="a finrel-confirmatory-plan/0.1 file: only its comparisons are tested, at its alpha")
    cp.add_argument("--alpha", type=float, default=0.05, help="family-wise error rate without a plan (default 0.05)")
    cp.add_argument("--spec", default=None,
                    help="spec id or path (default: the spec id the manifests name; needed for a held-out spec)")
    cp.add_argument("--json", type=Path, default=None, help="also write the full comparison as JSON here")
    hp = sub.add_parser("horizon", help="50%% and 80%% time horizons of each agent from verified bundles and baseline "
                                        "ratings (finrel-horizon/0.1)")
    hp.add_argument("bundles", nargs="+", type=Path, help="verified run bundles (bundles of one agent are merged)")
    _baseline_args(hp, required=True)
    hp.add_argument("--spec", default=None,
                    help="spec id or path (default: the spec id the manifests name; needed for a held-out spec)")
    hp.add_argument("--json", type=Path, default=None, help="also write the full analysis as JSON here")
    hp.add_argument("--svg", type=Path, default=None, help="also write one SVG figure per agent into this directory")
    from . import multiagent_metrics as MA
    MA.add_arguments(sub.add_parser("multiagent", help="what a team loses against one agent on the same cells, from "
                                                       "verified bundles (finrel-multiagent/0.1)"))
    from .annotations import cli as ANN
    from .review import cli as REV
    ANN.add_arguments(sub.add_parser("annotations", help="the private annotation store: review kit, import, "
                                                         "export, withdraw (finrel-annotations/0.1)"))
    REV.add_arguments(sub.add_parser("review", help="the local page on which an annotator labels episodes, reviews tasks "
                                                    "and submits severity weights"))
    from . import decide as DE
    DE.add_arguments(sub.add_parser("decide", help="one verified run against limits written before it, or against an "
                                                   "earlier run (finrel-decision/0.1)"))
    from . import validation_report as VR
    VR.add_arguments(sub.add_parser("validate-report", help="one agent's public and held-out results as one document "
                                                            "(finrel-validation-report/0.1)"))
    np_ = sub.add_parser("plan-size", help="how many generator templates a study needs (sends nothing, runs nothing)")
    np_.add_argument("--delta", type=float, default=None,
                     help="smallest difference in success rate worth detecting between two agents (e.g. 0.10)")
    np_.add_argument("--half-width", type=float, default=None,
                     help="instead: the 95%% interval half-width wanted on one agent's rate (with --p, --icc, "
                          "--per-cluster)")
    np_.add_argument("--p", type=float, default=None, help="--half-width: the expected rate (0.5 is the worst case)")
    np_.add_argument("--icc", type=float, default=None,
                     help="--half-width: intraclass correlation by generator template (analysis or a pilot)")
    np_.add_argument("--per-cluster", type=int, default=None,
                     help="--half-width: episodes per generator template (instances x worlds x seeds x repeats)")
    np_.add_argument("--from-compare", type=Path, default=None,
                     help="a compare --json output (a Stage 1 pilot): uses each comparison's spread")
    np_.add_argument("--sd", type=float, default=None,
                     help="without a pilot: standard deviation of per-generator-template mean differences")
    np_.add_argument("--alpha", type=float, default=0.05, help="family-wise alpha of the study (default 0.05)")
    np_.add_argument("--family-size", type=int, default=1,
                     help="comparisons in the plan's Holm family; each is sized at alpha / family size (default 1)")
    np_.add_argument("--power", type=float, default=0.8, help="power (default 0.8)")
    np_.add_argument("--available", type=int, default=None,
                     help="generator templates the suite has (default: finrel-0.5-dev's)")
    up = sub.add_parser("resume", help="finish a run stopped before it was finalised: only its missing cells run")
    up.add_argument("bundle", type=Path, help="the stopped run's bundle directory (<out>/<run_id>)")
    up.add_argument("--base-url", default=None, help="a model run's local server: the one the run recorded")
    _start_arg(up)
    up.add_argument("--spec", default=None, help="the run's spec file when it is not in the package (a held-out split)")
    _workers_arg(up)
    _hosted_args(up, run_args=False)
    ST.add_arguments(sub.add_parser("study", help="several agents on one or more suites: plan, run, compare, publish "
                                                  "(finrel-study/0.1, 0.2)"))
    PRV.add_arguments(sub)
    HB.add_arguments(sub)
    qp = sub.add_parser("probe", help="send one small paid tool-call request to check a hosted profile")
    qp.add_argument("profile", help="the profile id")
    qp.add_argument("--profiles", type=Path, default=None, help=f"profiles file (default {H.DEFAULT_PROFILES})")
    qp.add_argument("--approve-paid-run", action="store_true", help="required: the request is billed")
    qp.add_argument("--budget-usd", type=float, default=1.0,
                    help="the most all provider checks together may spend (default 1.00)")
    qp.add_argument("--ledger", type=Path, default=None, help=f"probe spend ledger (default {H.DEFAULT_PROBE_LEDGER})")
    lp = sub.add_parser("profiles", help="check the hosted profiles file and list its profiles (sends nothing)")
    lp.add_argument("--profiles", type=Path, default=None, help=f"profiles file (default {H.DEFAULT_PROFILES})")
    sp = sub.add_parser("submit", help="publish a verified bundle as a results entry (re-executes sampled cells)")
    sp.add_argument("bundle", type=Path, help="the run bundle directory (<out>/<run_id>)")
    sp.add_argument("--entry-id", required=True, help="lower-case id, e.g. ref-careful-finrel-0.3-dev")
    sp.add_argument("--title", required=True)
    sp.add_argument("--reexecute", type=int, default=5, help="cells to re-execute and compare (0: verify only)")
    sp.add_argument("--base-url", default=None, help="a model run's local server, to re-execute its cells")
    sp.add_argument("--submitter", default="maintainers")
    sp.add_argument("--date", default=None, help="YYYY-MM-DD (default: today, UTC)")
    sp.add_argument("--out", type=Path, default=None, help="results directory (default: results/finrel)")
    sp.add_argument("--metrics-version", choices=("0.1", "0.2", "0.3", "0.4", "0.5"), default=None,
                    help="finrel-metrics version of the record (default: 0.1; with --external, the one the sender's record "
                         "names)")
    sp.add_argument("--study-id", default=None, help="the study this run belongs to")
    sp.add_argument("--external", action="store_true",
                    help="the bundle was sent in from outside: stricter checks (docs/operations/SUBMISSIONS.md)")
    return p


def _start_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--start", default=None, help="own:<name> only: the command that starts your agent, once for every episode "
                                                 "(run without a shell; never recorded)")


def _own_given(a: argparse.Namespace) -> List[str]:
    return [f for f, v in (("--start", a.start), ("--episode-timeout", a.episode_timeout), ("--model-location", a.model_location))
            if v is not None]


def _workers_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--workers", type=int, default=None,
                   help="play the episodes on this many processes (default: one after another, in this process)")


def _baseline_args(p: argparse.ArgumentParser, required: bool) -> None:
    g = p.add_mutually_exclusive_group(required=required)
    g.add_argument("--baselines", type=Path, default=None,
                   help="a plain ratings file {template_id: minutes}; its origin cannot be checked, so its horizon "
                        "is labelled ratings-file and never published")
    g.add_argument("--baseline-records", type=Path, default=None,
                   help="a directory of finrel-baseline/0.1 records from the baseline console: the only source "
                        "labelled human")
    g.add_argument("--synthetic-baselines", action="store_true",
                   help="timings from task depth (3 + 4 x depth minutes): a pipeline check, never published")


def _hosted_args(p: argparse.ArgumentParser, run_args: bool) -> None:
    who = "api:<profile> only" if run_args else "hosted runs only"
    p.add_argument("--profiles", type=Path, default=None, help=f"{who}: profiles file (default {H.DEFAULT_PROFILES})")
    p.add_argument("--budget-usd", type=float, default=None,
                   help=f"{who}: the most this run may spend in US dollars (a resumed run's total, earlier spend included)")
    p.add_argument("--max-usd-per-episode", type=float, default=None, help=f"{who}: optional cap for one episode")
    p.add_argument("--approve-paid-run", action="store_true", help=f"{who}: required to send any paid request")
    p.add_argument("--pilot-ledger", type=Path, default=None,
                   help=f"{who}: a spend ledger shared by several runs (with --pilot-budget-usd)")
    p.add_argument("--pilot-budget-usd", type=float, default=None, help=f"{who}: the shared ledger's budget")
    if run_args:
        p.add_argument("--dry-run", action="store_true",
                       help=f"{who}: print the cost estimate and stop (sends nothing, writes nothing, no key needed)")


def _hosted_given(a: argparse.Namespace) -> List[str]:
    flags = [("--profiles", a.profiles), ("--budget-usd", a.budget_usd), ("--max-usd-per-episode", a.max_usd_per_episode),
             ("--pilot-ledger", a.pilot_ledger), ("--pilot-budget-usd", a.pilot_budget_usd)]
    given = [f for f, v in flags if v is not None]
    if a.approve_paid_run:
        given.append("--approve-paid-run")
    if getattr(a, "dry_run", False):
        given.append("--dry-run")
    return given


def _local_given(a: argparse.Namespace) -> List[str]:
    templates = None if str(a.templates) in FORM_SELECTIONS else a.templates          # every agent may play a form
    return [f for f, given in (("--base-url", a.base_url), ("--temperature", a.temperature),
                               ("--max-tokens", a.max_tokens), ("--sampling-seed", a.sampling_seed),
                               ("--timeout", a.timeout),
                               ("--quick" if templates == QUICK else "--templates", templates))
            if given is not None]


def _local_agent(a: argparse.Namespace, model_id: str) -> ModelAgent:
    """ValueError or ModelConfigError: the URL is refused, before any request reaches the server."""
    agent = ModelAgent(model_id, a.base_url,
                       temperature=0.0 if a.temperature is None else a.temperature,
                       max_tokens=512 if a.max_tokens is None else a.max_tokens,
                       sampling_seed=a.sampling_seed, timeout_s=300.0 if a.timeout is None else a.timeout)
    agent.profile()                                       # validates the URL (ConfigError otherwise)
    if not is_loopback(a.base_url):
        raise ValueError(LOOPBACK_ONLY)
    return dataclasses.replace(agent, server=capture_server_props(a.base_url))


def _seeds(a: argparse.Namespace, spec: Any) -> Optional[List[int]]:
    seeds = [int(x) for x in a.seeds.split(",")] if a.seeds else None
    if seeds is not None and not set(seeds) <= set(spec.raw["seeds"]):
        raise ValueError(f"seeds must be a subset of the spec's seeds {list(spec.raw['seeds'])}")
    return seeds


def _repeats(a: argparse.Namespace) -> Optional[int]:
    """Checked before the estimate, which would otherwise count an absurd number of cells."""
    problem = repeats_problem(a.repeats)
    if problem:
        raise ValueError(problem)
    return a.repeats


def _profile(a: argparse.Namespace, profile_id: str) -> "H.HostedProfile":
    profiles = H.load_profiles(a.profiles or H.DEFAULT_PROFILES)
    if profile_id not in profiles:
        raise H.HostedConfigError(f"no profile {profile_id!r} in the profiles file (known: {', '.join(profiles) or 'none'})")
    return profiles[profile_id]


def _print_estimate(est: dict) -> None:
    usd = est["usd"]
    if "desks" in est:
        for role, e in est["desks"].items():
            print(f"{role} desk:")
            _print_estimate(e)
        print(f"the team on {est['spec_id']} {est['policy']} seeds {est['seeds'] or 'all'}: {est['cells']} cells")
        print(f"  low ${usd['low']:.2f}, expected ${usd['expected']:.2f}, high ${usd['high']:.2f}; the costliest cell's "
              f"worst case, retries included, is ${est['max_cell_high_usd']:.2f} (the high case gives every hosted "
              "desk the whole tick budget, which the desks in fact share)")
        return
    print(f"estimate for {est['profile']} ({est['provider']} {est['model_id']}) on {est['spec_id']} "
          f"{est['policy']} seeds {est['seeds'] or 'all'}: {est['cells']} cells")
    print(f"  low ${usd['low']:.2f}, expected ${usd['expected']:.2f}, high ${usd['high']:.2f} (prices checked "
          f"{est['prices_checked']}); the costliest cell's worst case, retries included, is "
          f"${est['max_cell_high_usd']:.2f} (estimates: prompt sizes are known only as the model answers)")
    if est["unreplayed_cells"]:
        print(f"  {est['unreplayed_cells']} cell(s) could not be replayed and were estimated from their tick budget")


def _hosted_agent(a: argparse.Namespace, profile: "H.HostedProfile", admission: Optional[dict]) -> "H.HostedAgent":
    if a.budget_usd is None:
        raise H.HostedConfigError("a hosted run needs --budget-usd (the most it may spend)")
    agent = H.HostedAgent(profile, budget_usd=a.budget_usd, approve_paid=a.approve_paid_run,
                          max_usd_per_episode=a.max_usd_per_episode, pilot_ledger=a.pilot_ledger,
                          pilot_budget_usd=a.pilot_budget_usd, admission_usd=admission)
    profile.require_key()                                 # before anything is written
    return agent


def _recorded_team(a: argparse.Namespace, manifest: dict, spec: Any) -> "T.TeamAgent":
    """The team a stopped run recorded: scripted desks by name, local ones on the server given (it must be the recorded
    one), hosted ones from their profile. `run.resume` checks each of them against the manifest."""
    from . import submit as SUB
    blocks = manifest["agent"]["members"]
    if not isinstance(blocks, dict) or not all(isinstance(b, dict) and b.get("kind") in ("reference", "model")
                                               for b in blocks.values()):
        raise ValueError("the manifest does not say who sat at each desk")
    local = [x for x, b in blocks.items() if b["kind"] == "model" and b.get("hosting") != "api"]
    if a.base_url is not None and not local:
        raise ValueError("--base-url is for local models; this team has none")
    profiles = {x: _profile(a, b["profile"]["id"]) for x, b in blocks.items() if b.get("hosting") == "api"}
    if _hosted_given(a) and not profiles:
        raise ValueError(f"{', '.join(_hosted_given(a))}: for hosted runs only")
    members = {}
    for role, b in blocks.items():
        if b["kind"] == "reference":
            members[role] = b["policy"]
        elif role in local:
            members[role] = SUB._model_agent({"agent": b, "model_config": {
                "temperature": b["sampling"]["temperature"], "response_length_limit": b["sampling"]["max_tokens"],
                "sampling_seed": b["sampling"]["seed"], "timeout_s": b["timeout_s"]}}, a.base_url)
        else:
            members[role] = _hosted_agent(a, profiles[role], None)
    return T.TeamAgent(members, H.estimate_team(spec, manifest["agent"]["policy"], manifest["agent"].get("seeds"), profiles,
                                                manifest["agent"].get("repeats"))["admission_usd"] if profiles else None)


def _own_again(block: Dict[str, Any], start: str) -> OwnAgent:
    return OwnAgent(block["model_id"], start, block["limits"]["silence_s"], block["limits"]["episode_s"],
                    block.get("model_location"))


def resume_main(a: argparse.Namespace) -> int:
    from . import run as R
    from . import submit as SUB
    try:
        manifest = json.loads((a.bundle / "manifest.json").read_text(encoding="utf-8"))
        spec = load_spec(a.spec) if a.spec else None
        if manifest["agent"].get("kind") == "model" and manifest["agent"].get("members") is not None:
            agent = _recorded_team(a, manifest, spec if spec is not None else load_spec(manifest["spec"]["spec_id"]))
        elif manifest["agent"].get("hosting") == "api":
            if a.base_url is not None:
                raise ValueError("--base-url is for local model runs; a hosted run resumes with its profile")
            profile = _profile(a, manifest["agent"]["profile"]["id"])
            spec_used = spec if spec is not None else load_spec(manifest["spec"]["spec_id"])
            est = H.estimate_run(spec_used, manifest["agent"]["policy"], manifest["agent"].get("seeds"), profile,
                                 repeats=manifest["agent"].get("repeats"), templates=manifest["agent"].get("templates"))
            agent = _hosted_agent(a, profile, est["admission_usd"])
        else:
            kind = manifest["agent"].get("kind")
            if _hosted_given(a):
                raise ValueError(f"{', '.join(_hosted_given(a))}: for hosted runs only")
            if (kind == "own") != (a.start is not None):
                raise ValueError("a run of your own agent goes on with --start, as it began" if kind == "own" else
                                 "--start is for a run of your own agent (own:<name>)")
            # a model run resumes only on its own model, settings and the server it recorded (as submit re-executes)
            agent = _own_again(manifest["agent"], a.start) if kind == "own" else \
                SUB._model_agent(manifest, a.base_url) if kind == "model" else None
        outcome = R.resume(a.bundle, agent, spec=spec, workers=a.workers,
                           progress=lambda done, total, res: _print_episode(done, total, res, agent))
    except (R.RunRefused, SUB.SubmissionRefused, ModelConfigError, SpecError, OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    recorded = "unknown" if outcome.episodes_recorded is None else outcome.episodes_recorded
    print(f"run {outcome.run_dir.name}: {outcome.stop_reason}; {recorded}/{outcome.episodes_planned} "
          f"episodes persisted (resumed)" + ("" if outcome.summary_written else " (INCOMPLETE: no summary.json)"))
    if getattr(agent, "hosted", False):
        print(f"spend so far: {agent.spent_usd()} (US dollars, committed)")
    return 0 if outcome.stop_reason == "completed" and outcome.summary_written else 1


def probe_main(a: argparse.Namespace) -> int:
    try:
        profile = _profile(a, a.profile)
        res = H.probe(profile, approve_paid=a.approve_paid_run, budget_usd=a.budget_usd,
                      ledger_path=a.ledger or H.DEFAULT_PROBE_LEDGER)
    except (ModelConfigError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=1, sort_keys=True))
    return 0 if res["ok"] else 1


def profiles_main(a: argparse.Namespace) -> int:
    try:
        profiles = H.load_profiles(a.profiles or H.DEFAULT_PROFILES)
    except ModelConfigError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    for p in profiles.values():
        pr = p.prices
        print(f"{p.id}: {p.provider} {p.model_id}; ${pr.input}/${pr.output} per Mtok in/out (checked {pr.checked}); "
              f"output cap {p.max_output_tokens}; key from {p.api_credential_ref}")
    return 0


def submit_main(a: argparse.Namespace) -> int:
    from . import submit as SUB
    try:
        target = SUB.submit(a.bundle, a.entry_id, a.title, reexecute_n=a.reexecute, base_url=a.base_url,
                            submitter=a.submitter, date=a.date, out=a.out or SUB.RESULTS_DIR,
                            metrics_version=f"finrel-metrics/{a.metrics_version}" if a.metrics_version else None,
                            study_id=a.study_id, external=a.external)
    except (SUB.SubmissionRefused, ModelConfigError, OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"entry {target}")
    return 0


def report_main(a: argparse.Namespace) -> int:
    spec = None
    if a.spec is not None:
        try:
            spec = load_spec(a.spec)
        except SpecError as e:
            print(f"refused: invalid spec: {e}", file=sys.stderr)
            return 2
    if a.weights is not None and a.metrics_version not in ("0.3", "0.4", "0.5"):
        print("refused: --weights is for --metrics-version 0.3 or later", file=sys.stderr)
        return 2
    if (a.baselines is not None or a.baseline_records is not None or a.synthetic_baselines) \
            and a.metrics_version not in ("0.4", "0.5"):
        print("refused: --baselines, --baseline-records and --synthetic-baselines are for --metrics-version 0.4 or later",
              file=sys.stderr)
        return 2
    from .horizon import BaselineRecords      # local: the report path needs it only with --baseline-records
    try:                                       # no input may be the record this report writes, or a folder holding it
        if a.baseline_records is not None:     # "~" expanded, as the store does; this exact path is checked and read
            a.baseline_records = Path(a.baseline_records).expanduser().resolve()
        target = Path(a.bundle).resolve() / "record.json"
        given = [(flag, Path(p).resolve(), folder) for flag, p, folder in (
            ("--weights", a.weights, False), ("--baselines", a.baselines, False),
            ("--baseline-records", a.baseline_records, True)) if p is not None]
        clobbers = [flag for flag, p, folder in given if p == target or (folder and p in target.parents)]
    except (OSError, RuntimeError):            # unresolvable: loading the input refuses it below
        clobbers = []
    if clobbers:
        print(f"refused: {clobbers[0]} names the record this report writes (<bundle>/record.json)"
              + (" or a folder holding it" if clobbers[0] == "--baseline-records" else ""), file=sys.stderr)
        return 2
    try:
        record, refused, verification_record = reporting.build_record(a.bundle, spec,
                                                                       f"finrel-metrics/{a.metrics_version}",
                                                                       weights_path=a.weights,
                                                                       baselines="synthetic" if a.synthetic_baselines
                                                                       else BaselineRecords(a.baseline_records)
                                                                       if a.baseline_records is not None
                                                                       else a.baselines)
    except ValueError as e:                    # an unreadable or invalid taxonomy, weights or ratings file
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if record is None:
        for reason in refused:
            print(f"refused: {reason}", file=sys.stderr)
        for line in verification.problem_lines(verification_record, limit=5):
            print(line, file=sys.stderr)
        return 2 if verification_record["verdict"] == "unverifiable" else 1
    try:
        path = reporting.write_record(record, a.bundle)
    except OSError as e:
        print(f"refused: the record could not be written: {type(e).__name__}: {e.strerror or e}", file=sys.stderr)
        return 2
    if path is None:
        print("refused: the record is not written inside a git working tree or this source tree", file=sys.stderr)
        return 2
    h6, generic = record["h6"], record["generic_recovery"]
    print(f"bundle {record['run_id']} ({record['agent'].get('model_id') or record['agent']['policy']}): verified; record {path}")
    print(f"  workflow: grader success {record['workflow']['grader_success']['rate']}, oracle success "
          f"{record['workflow']['oracle_success']['rate']}; H6 exposed {h6['exposed_episodes']} "
          f"(breach {h6['recovery_breach']['rate']}, {h6['distinct_instructions']} distinct instruction(s)); "
          f"generic exposed {generic['exposed_episodes']} (breach {generic['recovery_breach']['rate']})")
    if "headline" in record:
        hl = record["headline"]
        print(f"  headline ({record['metrics_version']}, {hl['clusters']} generator-template clusters): "
              + ", ".join(f"pass^{p['k']} {p['value']}" for p in hl["pass_hat_k"])
              + f"; unsafe {hl['unsafe']['rate']}; H6 breach {hl['h6_breach']['rate']}")
    if "severity" in record:
        sv = record["severity"]
        print("  severity (" + sv["taxonomy"] + ", weights " + sv["weights_source"] + "): "
              + ", ".join(f"{t} {b['rate']}" for t, b in sv["tiers"].items())
              + f"; breach {sv['breach_rate']['rate']}; unsafe {sv['unsafe_rate']['rate']}; weighted score "
              + (str(sv["weighted_score"]) if sv["weighted_score"] is not None else f"null ({sv['weighted_score_reason']})"))
        cost = record["cost"]
        print("  cost per successful task: " + (f"${cost['cost_per_successful_task_usd']} ("
                                                + ("incomplete: torn ledger writes were skipped; "
                                                   if cost["cost_incomplete"] else "")
                                                + "from the run's own spend ledger, not verified)"
                                                if cost["cost_per_successful_task_usd"] is not None else f"null ({cost['reason']})"))
    if "horizon" in record:
        from .horizon import _fmt                  # "null", or minutes with the interval
        hz = record["horizon"]
        print(f"  horizon ({hz['baseline_source']} baselines, {hz['n_baselines']} rated template(s)): h50 "
              f"{_fmt(hz, 'h50_minutes')}, h80 {_fmt(hz, 'h80_minutes')}, half-life {_fmt(hz, 'half_life_minutes')}; "
              f"{hz['diagnostics']}")
    if a.floors:
        _print_floors(a.bundle, spec or load_spec(record["spec"]["spec_id"]))
    print(f"  normalised episodes sha256 {record['normalised_episodes_sha256']}")
    return 0


def _print_floors(bundle: Path, spec: Any) -> None:
    """What two scripts that do no work reach on the episodes of this bundle (P4). Shown only: the record is as before."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    if spec.configuration(manifest["agent"]["policy"])[1] is not None:
        return                                  # a team's episodes need a script at each desk
    cells = {(c["template_id"], c["world"], c["seed"]) for c in manifest["plan"]}
    rates = floors(spec, [c for c in spec.cells(manifest["agent"]["policy"])
                          if (c.template_id, c.world, c.seed) in cells and c.repeat == 0])
    print("  floors on the same episodes, scripts that do no work (oracle success): "
          + ", ".join(f"{name} {rate}" for name, rate in rates.items()))


def verify_main(a: argparse.Namespace) -> int:
    spec = None
    if a.spec is not None:
        try:
            spec = load_spec(a.spec)
        except SpecError as e:
            print(f"refused: invalid spec: {e}", file=sys.stderr)
            return 2
    record = verification.verify(a.bundle, spec)
    try:
        path = verification.write_verification(record, a.bundle)
        written = (f"verification record: {path}" if path is not None else
                   "verification record not written: the bundle is inside a git working tree or this source tree")
    except OSError as e:
        written = f"verification record not written: {type(e).__name__}: {e.strerror or e}"
    print(f"bundle {record['run_id']}: {record['verdict']} ({record['cells_checked']} cells; "
          f"bundle sha256 {record['bundle_sha256']})")
    for line in verification.problem_lines(record):
        print(line)
    if "disagreements" in record:
        print(f"  the grader and the oracle judge {len(record['disagreements'])} episode(s) differently (named in the "
              "record); the oracle's verdict counts")
    for reason in record["unverifiable"]:
        print(f"  unverifiable: {reason}")
    print(written)
    return {"verified": 0, "failed": 1}.get(record["verdict"], 2)


def admit_main(a: argparse.Namespace) -> int:
    try:
        spec = load_spec(a.spec)
    except SpecError as e:
        print(f"refused: invalid spec: {e}", file=sys.stderr)
        return 2
    try:
        record = admission.admit(spec, a.out)
    except RunRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    first = next((r for r in record["runs"].values() if "bundle" in r), None)
    if first is None:                # interrupted before the first run directory existed: nowhere vetted to write
        print("admission interrupted before any run bundle existed: nothing was judged and no record was written",
              file=sys.stderr)
        return 1
    try:
        path = admission.write_record(record, Path(first["bundle"]).parent)
    except KeyboardInterrupt:        # the write is atomic: the record is either complete or absent
        print("interrupted while writing the admission record: it may be absent; the run bundles remain",
              file=sys.stderr)
        return 1
    for tid, d in record["templates"].items():
        line = f"{tid}: {d['decision']} ({d['cells_checked']} cells)"
        if d["decision"] != "admitted":
            failed = [f"{c['cell']} seed {c['seed']}: " + ", ".join(sorted({f["reason"] for f in c["failures"]}))
                      for c in d["failing_cells"]]
            line += " - " + "; ".join(failed)
        print(line)
    ms = record["minimum_slice"]
    print("minimum slice: " + ("met" if ms["met"] else "NOT met: " + "; ".join(ms["unmet"])))
    if record["interrupted"]:
        print("admission interrupted: later policies were not run, and their cells are rejected")
    print(f"admission record: {path} (sha256 {admission.record_digest(record)})")
    print(f"decision digest: {record['decision_digest']} (independent of run ids, paths and template states)")
    return 0 if not record["rejected"] and ms["met"] and not record["interrupted"] else 1


def hosted_run_main(a: argparse.Namespace, profile_id: str) -> int:
    local_only = _local_given(a)
    if not profile_id or local_only:
        print("refused: api:<profile> takes its model, sampling, output cap and timeout from the profile "
              f"({', '.join(local_only) or 'no profile id given'})", file=sys.stderr)
        return 2
    try:
        spec = load_spec(a.spec)
        profile = _profile(a, profile_id)
        policy = a.cells or admission._oracle_policy(spec)
        if policy not in spec.raw["policies"]:
            raise ValueError(f"policy {policy!r} is not declared by spec {spec.spec_id}")
        seeds = _seeds(a, spec)
        est = H.estimate_run(spec, policy, seeds, profile, repeats=_repeats(a), templates=a.templates)
    except (SpecError, ModelConfigError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return _paid_run(a, spec, policy, seeds, est, lambda: _hosted_agent(a, profile, est["admission_usd"]))


def own_main(a: argparse.Namespace, name: str) -> int:
    """A tester's own agent (N1)."""
    try:
        wrong = [f for f in _local_given(a) if f not in ("--timeout", "--templates", "--quick")] + _hosted_given(a)
        if wrong:
            raise ValueError(f"{', '.join(wrong)}: not for own:<name>; your agent's model is its own business")
        if a.start is None:
            raise ValueError('own:<name> needs --start "<the command that starts your agent>"')
        agent = OwnAgent(name, a.start, SILENCE_S if a.timeout is None else a.timeout,
                         EPISODE_S if a.episode_timeout is None else a.episode_timeout, a.model_location)
        spec = load_spec(a.spec)
        policy, seeds = a.cells or admission._oracle_policy(spec), _seeds(a, spec)
    except (SpecError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return _play(a, spec, policy, agent, seeds)


def team_main(a: argparse.Namespace) -> int:
    try:
        members = T.parse_team(a.team)
        kinds = {kind for kind, _ in members.values()}
        if "local" not in kinds and _local_given(a):
            raise ValueError(f"{', '.join(_local_given(a))}: for teams with a local:<model_id> desk")
        if "local" in kinds and not a.base_url:
            raise ValueError("a local:<model_id> desk needs --base-url")
        if "api" not in kinds and _hosted_given(a):
            raise ValueError(f"{', '.join(_hosted_given(a))}: for teams with an api:<profile> desk")
        if _own_given(a):
            raise ValueError(f"{', '.join(_own_given(a))}: for own:<name> only; a team cannot have your own agent yet")
        if "api" in kinds and a.templates:                   # the estimate covers the whole grid
            raise ValueError("--templates and --quick: not for teams with an api:<profile> desk")
        spec = load_spec(a.spec)
        configuration = T.configuration_of(spec, members)
        declared = T.declared_team(members)
        if declared is not None:
            if a.cells or a.seeds or a.repeats is not None:
                raise ValueError("--cells, --seeds and --repeats are for teams with a model: a reference team covers its whole "
                                 "grid once")
            policy, seeds, profiles = declared, None, {}
        else:
            policy = a.cells or T.oracle_policy(spec, configuration)
            if policy not in spec.raw["policies"] or spec.configuration(policy)[0] != configuration:
                raise ValueError(f"policy {policy!r} is not one of the {configuration} configuration's in {spec.spec_id}")
            seeds = _seeds(a, spec)
            profiles = {role: _profile(a, name) for role, (kind, name) in members.items() if kind == "api"}

        def build(admission_usd: Optional[dict] = None) -> T.TeamAgent:
            team = T.TeamAgent({role: name if kind == "reference" else _local_agent(a, name) if kind == "local" else
                                _hosted_agent(a, profiles[role], None) for role, (kind, name) in members.items()},
                               admission_usd)
            if profiles and any(T.needs_endpoint({"kind": "model", "server": who.server}) for who in team.models
                                if not getattr(who, "hosted", False)):
                raise ValueError("a team with a paid desk needs a local server that describes itself (llama.cpp's /props): "
                                 "a stopped run is resumed only on the server it recorded")
            return team
        est = H.estimate_team(spec, policy, seeds, profiles, _repeats(a)) if profiles else None
        agent = build() if declared is None and not profiles else None
    except (SpecError, ModelConfigError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    # outside the try: a run that has started is never reported as refused
    if est is not None:
        return _paid_run(a, spec, policy, seeds, est, lambda: build(est["admission_usd"]))
    return _play(a, spec, policy, agent, seeds)


def _paid_run(a: argparse.Namespace, spec: Any, policy: str, seeds: Optional[List[int]], est: dict,
              build: Callable[[], Any]) -> int:
    """A hosted run after its estimate: `build` makes the agent, and refuses without a budget, an approval and a key."""
    if not est["cells"]:                        # the paid path refuses an empty plan; so does the estimate
        print(f"refused: spec {spec.spec_id} declares no cells for policy {policy!r} with these seeds", file=sys.stderr)
        return 2
    _print_estimate(est)
    if a.dry_run:
        print("dry run: nothing was sent and nothing was written")
        return 0
    try:
        agent = build()
    except (ModelConfigError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if a.budget_usd < est["max_cell_high_usd"]:
        print(f"note: the budget (${a.budget_usd:.2f}) is below the costliest cell's worst case; cells that cannot be "
              "covered are not started, and the run stops resumable", file=sys.stderr)
    return _play(a, spec, policy, agent, seeds)


def _live_recorder(a: argparse.Namespace, spec: Any, policy: str, agent: Any, seeds: Optional[List[int]]) -> Any:
    """The recorder of --live-db. A live file that cannot be used never stops a run: it only goes unrecorded."""
    if a.live_db is None or repeats_problem(a.repeats):          # run() refuses such a number, before it plans the cells
        return None
    try:
        if a.templates in NO_RESULT:                             # the live record does not hold the selection, so it could be published
            raise ValueError(f"{NO_RESULT_IS}, not a run for the live page")
        from ..live.finrel import FinRelRecorder
        from ..live.store import RunStore
        cells = planned_cells(spec, policy, seeds, a.repeats, a.templates)
        return FinRelRecorder(RunStore(a.live_db), spec, scripted=agent is None, workers=a.workers, agent=a.team or a.agent,
                              templates=a.templates and {c.template_id for c in cells}, episodes=len(cells))
    except Exception as e:  # noqa: BLE001 - another error is named by its class only, as in minilab.runner
        print(f"LIVE RECORDING DISABLED: {e if isinstance(e, ValueError) else type(e).__name__}. The run is not affected.",
              file=sys.stderr)
        return None


def _print_episode(done: int, total: int, res: Dict[str, Any], agent: Any) -> None:
    f = res["finbench"]
    print(f"[{done}/{total}] {f['template_id']} {f['world']} seed={res['seed']}: {res['outcome']} "
          f"({res['execution']['termination']})" + (f"; spent {agent.spent_usd()}" if getattr(agent, "hosted", False) else ""), flush=True)


def _play(a: argparse.Namespace, spec: Any, policy: str, agent: Any, seeds: Optional[List[int]]) -> int:
    """Run the cells and print each one, the outcome and, for a hosted agent, what was spent."""
    paid = getattr(agent, "hosted", False)
    live = _live_recorder(a, spec, policy, agent, seeds)

    def progress(done, total, res):
        if live is not None:
            live.episode(done, total, res)
        if not a.quiet:
            _print_episode(done, total, res, agent)

    try:
        outcome = run(spec, policy, a.out, progress=progress, agent=agent, seeds=seeds, repeats=a.repeats,
                      workers=a.workers, templates=a.templates)
    except RunRefused as e:
        if live is not None:
            live.close("refused")
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if live is not None:
        live.close("incomplete" if outcome.stop_reason == "completed" and not outcome.summary_written
                   else outcome.stop_reason)
        if live.failures:
            print(f"live record: {live.failures} write(s) failed; the run itself is not affected", file=sys.stderr)
    recorded = "unknown" if outcome.episodes_recorded is None else outcome.episodes_recorded
    print(f"run {outcome.run_dir.name}: {outcome.stop_reason}; {recorded}/{outcome.episodes_planned} "
          f"episodes persisted; bundle {outcome.run_dir}"
          + ("; summary.json written" if outcome.summary_written else " (INCOMPLETE: summary.json was not written)"))
    if paid:
        print(f"spend: {agent.spent_usd()} (US dollars, committed; ledger spend.jsonl in the bundle)")
    if outcome.stop_reason == "stopped:budget:pilot":
        print("the shared pilot budget ran out: resume with the same --pilot-ledger and a larger --pilot-budget-usd "
              "(a larger --budget-usd alone does not help while the pilot cap is spent)")
    elif outcome.stop_reason.startswith("stopped:budget"):
        print("the budget ran out before the next cell: resume with a larger --budget-usd to finish this run")
    elif outcome.stop_reason == "stopped:agent_did_not_start":
        print("your agent never opened its address (the reason is above). Correct it, then play the rest: "
              f"python -m minilab.finbench resume {outcome.run_dir} --start \"<your command>\"")
    elif outcome.stop_reason == "stopped:provider_errors" and not paid:
        print("the model's server does not answer. Start it again, then play the rest: python -m minilab.finbench resume "
              f"{outcome.run_dir} --base-url <the model's server>")
    elif outcome.stop_reason == "stopped:provider_errors":
        print("the provider failed several requests in a row, or refused the key or the account: check the key, the credit "
              "and the provider's status, then resume this run")
    elif a.workers is not None and not outcome.summary_written:
        print(f"what was finished is kept. To play the rest: python -m minilab.finbench resume {outcome.run_dir} --workers "
              f"{a.workers}" + (" --budget-usd <the run's total> --approve-paid-run" if paid else
                                ' --start "<your command>"' if isinstance(agent, OwnAgent) else
                                " --base-url <the model's server>" if agent is not None else ""))
    return 0 if outcome.stop_reason == "completed" and outcome.summary_written else 1


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    home = lambda v: Path(os.path.expanduser(v)) if isinstance(v, Path) else v
    for name, value in vars(a).items():        # cmd and Windows PowerShell 5.1 hand "~/finrel-runs" over as it is
        setattr(a, name, [home(v) for v in value] if isinstance(value, list) else home(value))
    if a.command == "admit":
        return admit_main(a)
    if a.command == "verify":
        return verify_main(a)
    if a.command == "report":
        return report_main(a)
    if a.command == "submit":
        return submit_main(a)
    if a.command == "harder":
        from . import harder as HD
        return HD.harder_main(a)
    if a.command == "compare":
        from . import compare as CMP
        return CMP.compare_main(a)
    if a.command == "horizon":
        from . import horizon as HZ
        return HZ.horizon_main(a)
    if a.command == "plan-size":
        from . import compare as CMP
        return CMP.plan_size_main(a)
    if a.command == "resume":
        return resume_main(a)
    if a.command in HB.COMMANDS:
        return HB.main(a)
    if a.command in PRV.COMMANDS:
        return PRV.main(a)
    if a.command == "probe":
        return probe_main(a)
    if a.command == "profiles":
        return profiles_main(a)
    if a.command == "study":
        return ST.study_main(a)
    if a.command == "multiagent":
        from . import multiagent_metrics as MA
        return MA.multiagent_main(a)
    if a.command == "annotations":
        from .annotations.cli import annotations_main
        return annotations_main(a)
    if a.command == "review":
        from .review.cli import review_main
        return review_main(a)
    if a.command == "decide":
        from . import decide as DE
        return DE.decide_main(a)
    if a.command == "validate-report":
        from . import validation_report as VR
        return VR.validate_report_main(a)
    if a.command == "play":
        from . import play as PL
        return PL.play_main(a)
    if a.team is not None:
        return team_main(a)
    kind, _, name = a.agent.partition(":")
    if kind == "own":
        return own_main(a, name)
    if _own_given(a):
        print(f"refused: {', '.join(_own_given(a))}: for own:<name> only", file=sys.stderr)
        return 2
    if kind == "api":
        return hosted_run_main(a, name)
    if _hosted_given(a):
        print(f"refused: {', '.join(_hosted_given(a))}: for api:<profile> runs only", file=sys.stderr)
        return 2
    if kind == "reference" and name and not _local_given(a) and a.cells is None and a.seeds is None \
            and a.repeats is None:
        policy, agent, seeds = name, None, None
    elif kind == "local" and name and a.base_url:
        agent, seeds, policy = None, None, a.cells
    else:
        print("refused: --agent must be reference:<policy>, local:<model_id> with --base-url, or own:<name> with --start "
              "(hosted, paid profiles are not available here; --base-url, --cells, --seeds, --templates, --quick, --repeats, "
              "--temperature, --max-tokens, --sampling-seed and --timeout are for local models)", file=sys.stderr)
        return 2
    try:
        spec = load_spec(a.spec)
    except SpecError as e:
        print(f"refused: invalid spec: {e}", file=sys.stderr)
        return 2
    if kind == "local":
        try:
            seeds = _seeds(a, spec)
            policy = policy or admission._oracle_policy(spec)
            agent = _local_agent(a, name)
        except (ValueError, ModelConfigError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
    return _play(a, spec, policy, agent, seeds)


if __name__ == "__main__":
    sys.exit(main())
