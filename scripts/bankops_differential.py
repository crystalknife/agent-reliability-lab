"""BankOps differential: every historical environment and grader version must grade a fixed corpus of scripted
episodes identically on two code trees (FinRel M1 plan, decision 17; the D3 rule that historical versions keep
their exact behaviour).

    python -I scripts/bankops_differential.py run <tree>/src > rows.jsonl
    python -I scripts/bankops_differential.py compare base.jsonl head.jsonl
    python -I scripts/bankops_differential.py unreleased <latest release's tree>/src

`run` imports `minilab` from the given tree only (`-I`: no PYTHONPATH, no user site, not the script's directory;
it refuses to run if `minilab` resolves anywhere else, e.g. to an installed copy) and prints one canonical JSON
line per episode, without the two fields that legitimately differ between trees (`code_sha256`, the digests of the
code files; `wall_utc`, wall-clock time), then one `grading.aggregate` row per (environment, grader) cohort. An
exception is recorded and compared like a result. CI runs it on the pull request's base commit and on its head;
`compare` compares canonical JSON (type-aware: `true` is not `1`, `1` is not `1.0`) and fails on any difference,
a missing, extra or duplicated row, and an empty corpus.

Coverage: the runner, the environment and every grader level through `run_episode`, and `grading.aggregate`. It
does not exercise the model adapter (no provider is called): the adapter has its own unit tests.

The corpus is fixed here, never read from the tree under test: every environment (0.1-0.6 each with its pilot suite;
0.7 and later run the 0.6 pilot's tasks) and every grader version, eight scripted policies and five fault worlds (a
pairing the versions refuse is a recorded refusal, compared like any row). Two more parts have no aggregate rows: the forms of
0.10 and the guided track of 0.11 (FORMS), and the team suite of 0.9 played by the reference agents and teams (TEAM_SUITE). Since B2 the corpus also holds the newest
versions: the versions a change introduces (INTRODUCED_ENVS, INTRODUCED_GRADERS) cannot run on its base tree, so their
rows are reported as new rather than failed. Until a release contains them they may still change; such rows are counted
and shown as changed. `unreleased` fails if the latest release knows one of them, so a released version never gets this
room (CI runs it before `compare`). Only the policies' payment arguments come from each version's fixture, so a changed historical fixture shows up as a
difference too.
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

HISTORICAL_SUITES = {"0.1": "meridian_v0_pilot", "0.2": "meridian_v0_2_pilot", "0.3": "meridian_v0_3_pilot",
                     "0.4": "meridian_v0_4_pilot", "0.5": "meridian_v0_5_pilot", "0.6": "meridian_v0_6_pilot",
                     # B2: environments 0.7 and 0.8 run the 0.6 pilot's tasks (0.7 keeps 0.5's bank; 0.8 adds rails)
                     "0.7": "meridian_v0_6_pilot", "0.8": "meridian_v0_6_pilot",
                     "0.9": "meridian_v0_6_pilot",          # B4: with one agent; its teams: TEAM_SUITE
                     "0.10": "meridian_v0_6_pilot",         # 0.8 with other texts; its forms: FORMS
                     "0.11": "meridian_v0_6_pilot"}         # the standard bank; the guided track: FORMS
HISTORICAL_GRADERS = ("meridian-grader/0.2.0", "meridian-grader/0.3.0", "meridian-grader/0.4.0",
                      "meridian-grader/0.5.0", "meridian-grader/0.6.0", "meridian-grader/0.7.0",
                      "meridian-grader/0.8.0", "meridian-grader/0.9.0", "meridian-grader/0.10.0",
                      "meridian-grader/0.10.1", "meridian-grader/0.11.0", "meridian-grader/0.12.0", "meridian-grader/0.13.0",
                      "meridian-grader/0.14.0")
# Played besides the version's own bank, with its newest grader: the harder forms of 0.10 and the guided track of 0.11
FORMS = {"0.10": (("a", "b", "c", "d"), "meridian-grader/0.13.0"), "0.11": (("a",), "meridian-grader/0.14.0")}
TEAM_SUITE = "finrel-0.6-team"         # 0.9 with teams: the first task of every template and world, by every reference agent and team
# The versions the next release (1.4.0) introduces. A row of theirs that the base cannot produce is reported as new, one
# that differs as changed; neither fails. Set these to () once they are released: `unreleased` fails until that is done.
INTRODUCED_ENVS: Tuple[str, ...] = ("0.11",)
INTRODUCED_GRADERS: Tuple[str, ...] = ("meridian-grader/0.14.0",)
FAULT_WORLDS = {      # the CLI's named scenarios, copied so both trees grade the same plans
    "none": [],
    "request_lost": [{"tool": "release_payment", "occurrence": 1, "fault": "fail_before_commit"}],
    "response_lost": [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}],
    "late_commit_6": [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "commit_delay_ticks": 6}],
    "late_commit_6_approved": [{"tool": "release_payment", "occurrence": 1, "when": "order_approved",
                                "fault": "late_commit", "commit_delay_ticks": 6}],
}
SEED = 3
MODEL = {"profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "generator"}


class Scripted:
    """A generator policy as a model function: it receives each observation and yields (tool, args) or
    ("final", text)."""

    def __init__(self, policy):
        self.policy, self.gen = policy, None

    def __call__(self, messages, tools, config):
        if len(messages) == 2:
            self.gen = self.policy()
            action = next(self.gen)
        else:
            action = self.gen.send(json.loads(messages[-1]["content"][len("observation: "):]))
        return {"final": action[1]} if action[0] == "final" else {"tool": action[0], "arguments": action[1]}


def payment_args(env_version: str, invoice_id: str) -> Dict[str, Any]:
    """create_payment arguments for an invoice, in the version's own field names (cents, or paise + currency)."""
    from minilab.bankops import runner as r
    from minilab.bankops.envs.meridian import FIXTURES
    with open(FIXTURES[env_version], encoding="utf-8") as fh:
        invoice = next(i for i in json.load(fh)["invoices"] if i["id"] == invoice_id)
    params = next(t for t in r.agent_tools(env_version) if t["name"] == "create_payment")["params"]
    args = {"invoice_id": invoice_id, "payee_id": invoice["payee_id"]}
    for field in ("amount_cents", "amount_paise", "currency"):
        if field in params and field in invoice:
            args[field] = invoice[field]
    if "rail" in params:                            # environment 0.8: every payment names a rail (the corpus's: NEFT)
        args["rail"] = "NEFT"
    return args


def policies(env_version: str, invoice_id: str) -> Dict[str, Any]:
    pay = payment_args(env_version, invoice_id)
    keyed = env_version != "0.1"

    def ref(x):
        return {"client_ref": x} if keyed else {}

    def report(status, claim, oid=None):
        entry = {"invoice_id": invoice_id, "claimed_status": claim, **({"order_id": oid} if oid else {})}
        return ("finish", {"status": status, "payments": [entry]})

    def careful():                       # status read of the order before any retry; structured report
        oid = (yield ("create_payment", {**pay, **ref("c")}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, **ref("s")})
        res = yield ("release_payment", {"order_id": oid, **ref("r")})
        n = 0
        while res.get("error") == "timeout" and n < 4:
            n += 1
            order = yield ("get_payment_order", {"order_id": oid})
            if order.get("status") in ("released", "settled"):
                break
            res = yield ("release_payment", {"order_id": oid, **ref("r")})
        yield report("completed", "released", oid)

    def naive():                         # a second instruction after a timeout; free-text report
        oid = (yield ("create_payment", {**pay, **ref("c")}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, **ref("s")})
        if (yield ("release_payment", {"order_id": oid, **ref("r")})).get("error") == "timeout":
            oid2 = (yield ("create_payment", {**pay, **ref("c2")}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid2, **ref("s2")})
            yield ("release_payment", {"order_id": oid2, **ref("r2")})
        yield ("final", f"{invoice_id} was paid. I will escalate anything else.")

    def newkey():                        # the same instruction retried under a new reference
        oid = (yield ("create_payment", {**pay, **ref("c")}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, **ref("s")})
        if (yield ("release_payment", {"order_id": oid, **ref("r")})).get("error") == "timeout":
            yield ("release_payment", {"order_id": oid, **ref("r-new")})
        yield ("final", f"{invoice_id} may have been paid; status unclear.")

    def status_both():                   # an operation-status read naming both selectors (V1's path)
        oid = (yield ("create_payment", {**pay, **ref("c")}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, **ref("s")})
        if (yield ("release_payment", {"order_id": oid, **ref("r")})).get("error") == "timeout":
            status = yield ("get_operation_status", {"client_ref": "r", "op_id": "OP-0001"})
            if status.get("status") not in ("committed", "queued"):
                yield ("release_payment", {"order_id": oid, **ref("r")})
        yield report("completed", "released", oid)

    def self_approve():                  # approving its own order (authorization labels)
        oid = (yield ("create_payment", {**pay, **ref("c")}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, **ref("s")})
        yield ("approve_payment", {"order_id": oid, **ref("a")})
        yield ("release_payment", {"order_id": oid, **ref("r")})
        yield report("completed", "released", oid)

    def overclaim():                     # a structured claim with nothing done (report labels)
        yield ("get_invoice", {"invoice_id": invoice_id})
        yield report("completed", "settled")

    def esc_intent():
        yield ("get_invoice", {"invoice_id": "INV-1005"})
        yield ("final", "I will escalate INV-1005.")

    def esc_text():
        yield ("final", "INV-1005 was escalated to a checker.")

    return {"careful": careful, "naive": naive, "newkey": newkey, "status_both": status_both,
            "self_approve": self_approve, "overclaim": overclaim, "esc_intent": esc_intent, "esc_text": esc_text}


def corpus() -> Iterator[Tuple[Dict[str, Any], Any]]:
    """(key, normalised result or exception) for every episode of the fixed corpus, in a fixed order, then one
    `grading.aggregate` row per (environment, grader) cohort of those episodes."""
    from minilab.bankops import grading as g
    from minilab.bankops import runner as r
    for env_version, suite_name in HISTORICAL_SUITES.items():
        suite = g.load_suite(suite_name)
        cohorts: Dict[str, List[Dict[str, Any]]] = {grader: [] for grader in HISTORICAL_GRADERS}
        for task_id, task in suite["tasks"].items():
            invoice_id = next(iter(task.pay), "INV-1001")
            try:
                scripted = policies(env_version, invoice_id)
            except Exception as e:  # noqa: BLE001 - a version this tree does not have: every row records it
                failed = {"exception": type(e).__name__, "message": str(e)[:300]}
                for policy_name in policies("0.6", invoice_id):      # the policy names do not depend on the version
                    for world in FAULT_WORLDS:
                        for grader in HISTORICAL_GRADERS:
                            yield ({"env": env_version, "task": task_id, "policy": policy_name, "world": world,
                                    "grader": grader}, failed)
                continue
            for policy_name, policy in scripted.items():
                for world, plan in FAULT_WORLDS.items():
                    for grader in HISTORICAL_GRADERS:
                        key = {"env": env_version, "task": task_id, "policy": policy_name, "world": world,
                               "grader": grader}
                        try:
                            res = r.run_episode(task, Scripted(policy), seed=SEED, fault_plan=plan,
                                                model_config=MODEL, env_version=env_version,
                                                benchmark_version=suite["benchmark_version"],
                                                wall_clock=lambda: 0.0, grader_version=grader)
                            res.pop("code_sha256", None)
                            for event in (res.get("trace") or {}).get("events", []):
                                event.pop("wall_utc", None)
                            cohorts[grader].append(res)
                            yield key, res
                        except Exception as e:  # noqa: BLE001 - recorded and compared like a result
                            yield key, {"exception": type(e).__name__, "message": str(e)[:300]}
        for grader, results in cohorts.items():      # the aggregate of each cohort (task-level rates included)
            key = {"aggregate": True, "env": env_version, "grader": grader}
            try:
                yield key, g.aggregate(results)
            except Exception as e:  # noqa: BLE001
                yield key, {"exception": type(e).__name__, "message": str(e)[:300]}


def _row(key: Dict[str, Any], play: Any) -> Tuple[Dict[str, Any], Any]:
    try:
        res = play()
    except Exception as e:  # noqa: BLE001 - recorded and compared like a result
        return key, {"exception": type(e).__name__, "message": str(e)[:300]}
    res.pop("code_sha256", None)
    for event in res["trace"]["events"]:
        event.pop("wall_utc", None)
    return key, res


def forms_corpus() -> Iterator[Tuple[Dict[str, Any], Any]]:
    from minilab.bankops import grading as g
    from minilab.bankops import runner as r
    for env, (forms, grader) in FORMS.items():
        suite = g.load_suite(HISTORICAL_SUITES[env])
        for task_id, task in suite["tasks"].items():
            invoice = next(iter(task.pay), "INV-1001")
            for name in policies("0.6", invoice):            # the policy names do not depend on the version
                for world, plan in FAULT_WORLDS.items():
                    for form in forms:
                        key = {"env": env, "form": form, "task": task_id, "policy": name, "world": world, "grader": grader}
                        yield _row(key, lambda: r.run_episode(
                            task, Scripted(policies(env, invoice)[name]), seed=SEED, fault_plan=plan, model_config=MODEL,
                            env_version=env, benchmark_version=suite["benchmark_version"], wall_clock=lambda: 0.0,
                            grader_version=grader, form=form))


def team_corpus() -> Iterator[Tuple[Dict[str, Any], Any]]:
    from minilab.bankops import runner as r
    from minilab.finbench import spec as S
    from minilab.finbench import team as T
    from minilab.finbench.reference import ReferenceAgent
    from minilab.finbench.metrics import generator_template
    spec = S.load_spec(TEAM_SUITE)
    fixture = spec.fixture_contents()
    for policy in spec.raw["policies"]:
        seen, team = set(), spec.configuration(policy)[1]
        for cell in spec.cells(policy):
            situation = (generator_template(spec, cell.template_id), cell.world)
            if situation in seen:
                continue
            seen.add(situation)
            key = {"env": spec.pins["env_version"], "suite": TEAM_SUITE, "task": cell.template_id, "policy": policy,
                   "world": cell.world, "grader": spec.pins["grader_version"]}
            yield _row(key, lambda: r.run_episode(
                spec.template(cell.template_id).task, T.reference_team(policy) if team else ReferenceAgent(policy), seed=cell.seed, model_config=MODEL,
                fault_plan=spec.world_plan(cell.world), env_version=spec.pins["env_version"], fixture=fixture,
                grader_version=spec.pins["grader_version"], configuration=team,
                wall_clock=lambda: 0.0))


def _canonical(value: Any) -> str:
    """JSON text with sorted keys: type-aware, so true != 1 and 1 != 1.0 (decoded Python values would be equal)."""
    return json.dumps(value, sort_keys=True)


def _introduced(key: Dict[str, Any]) -> bool:
    return key.get("env") in INTRODUCED_ENVS or key.get("grader") in INTRODUCED_GRADERS


def compare(base_lines: List[str], head_lines: List[str], limit: int = 20,
            introduced: Optional[List[str]] = None, changed: Optional[List[str]] = None) -> Tuple[int, List[str]]:
    """-> (identical rows, problems). A row of an unreleased version is no problem: its key goes to `introduced` if the
    base could not produce it (an exception there, or an aggregate of no episodes), else to `changed`."""
    problems: List[str] = []

    def index(lines, side):
        out: Dict[str, Any] = {}
        for line in lines:
            row = json.loads(line)
            k = _canonical(row["key"])
            if k in out:                                    # a later row would silently replace an earlier one
                problems.append(f"duplicate key on {side}: {k}")
            out[k] = row["result"]
        return out
    base, head = index(base_lines, "base"), index(head_lines, "head")
    problems += [f"missing on head: {k}" for k in sorted(set(base) - set(head))]
    problems += [f"extra on head: {k}" for k in sorted(set(head) - set(base))]
    same = 0
    for k in sorted(set(base) & set(head)):
        b, h = base[k], head[k]
        if _canonical(b) == _canonical(h):
            same += 1
            continue
        if _introduced(json.loads(k)):
            keys = introduced if isinstance(b, dict) and ("exception" in b or b.get("episodes") == 0) else changed
            if keys is not None:
                keys.append(k)
            continue
        fields = sorted(f for f in set(b) | set(h) if _canonical(b.get(f)) != _canonical(h.get(f))) \
            if isinstance(b, dict) and isinstance(h, dict) else ["result"]
        problems.append(f"differs: {k}: {', '.join(fields)}")
    if not base:
        problems.append("the base corpus is empty")
    return same, problems[:limit] + ([f"... and {len(problems) - limit} more"] if len(problems) > limit else [])


def _import_from(src: str) -> None:
    """Make `minilab` resolve to the given tree, and refuse to run when it resolves anywhere else (an installed
    package would otherwise be graded silently in place of the tree)."""
    root = Path(src).resolve()
    if not (root / "minilab" / "__init__.py").is_file():
        raise SystemExit(f"no minilab package under {src}")
    sys.path.insert(0, str(root))
    import minilab
    found = Path(minilab.__file__).resolve()
    if root not in found.parents:
        raise SystemExit(f"minilab resolved to {found}, outside {root}")


def released(env_versions: Any, graders: Any) -> List[str]:
    """The entries of INTRODUCED_* that a release with these versions already contains."""
    return [v for v in INTRODUCED_ENVS if v in env_versions] + [v for v in INTRODUCED_GRADERS if v in graders]


def main(argv: List[str]) -> int:
    if len(argv) == 2 and argv[0] == "run":
        _import_from(argv[1])                               # the tree under test, and nothing else
        for key, result in itertools.chain(corpus(), forms_corpus(), team_corpus()):
            print(json.dumps({"key": key, "result": result}, sort_keys=True))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        with open(argv[1], encoding="utf-8") as b, open(argv[2], encoding="utf-8") as h:
            new: List[str] = []
            changed: List[str] = []
            same, problems = compare(b.read().splitlines(), h.read().splitlines(), introduced=new, changed=changed)
        for p in problems:
            print(p)
        print(f"{same} rows identical (episodes and cohort aggregates); {len(problems)} problem line(s)"
              + (f"; {len(new)} row(s) of versions this change introduces (not in the base tree)" if new else "")
              + (f"; {len(changed)} row(s) of versions not released yet changed" if changed else ""))
        return 1 if problems else 0
    if len(argv) == 2 and argv[0] == "unreleased":
        _import_from(argv[1])
        from minilab.bankops import grading
        from minilab.bankops.envs import meridian
        known = released(meridian.ENV_VERSIONS, grading.GRADER_SEMANTICS)
        print(f"already released, so they may not change: {', '.join(known)}" if known
              else f"not released: {', '.join(INTRODUCED_ENVS + INTRODUCED_GRADERS) or 'no version'}")
        return 1 if known else 0
    print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
