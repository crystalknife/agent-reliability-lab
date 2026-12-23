"""Teams in FinRel runs (B4): one agent at each desk of a team configuration.

`python -m minilab.finbench run --spec finrel-0.6-team --team maker=api:model-a,checker=reference:careful`

The bank side of a team (the desks' tools, the turn order, the messages) is the Meridian runner's
(`bankops.runner.RoundRobin`, `run_episode(configuration=...)`), and which desks a task has is the spec's
(`finbench-spec/0.5`, `configurations`). This module says who sits at each desk:
- `parse_team` reads `role=kind:name,...`; the roles choose the configuration;
- a team of reference policies runs only if `reference.TEAMS` declares it, because only a declared team has registered
  expectations. It is run by its policy name, exactly as `--agent reference:<policy>`;
- any other team is a `TeamAgent`: `run` uses it like a `ModelAgent`, on the cell grid of the configuration's oracle policy.
  One desk may be a model and another a scripted policy (a fixed partner).

Money: the hosted members of a team charge one run budget (one `spend.jsonl`, whose entries name the desk) and, when it is
given, one cap per episode. Each episode also records each desk's own token usage (`execution.roles`).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..bankops import grading as g
from ..bankops import runner as r
from . import reference
from . import run as R
from .spec import Spec, canonical_sha256

KINDS = ("reference", "local", "api")
INTERFACE = "one agent per desk (minilab.finbench.team)"


class TeamError(ValueError):
    """The team cannot be run. The message says why."""


def parse_team(text: str) -> Dict[str, Tuple[str, str]]:
    """`maker=api:model-a,checker=reference:careful` -> {role: (kind, name)}."""
    out: Dict[str, Tuple[str, str]] = {}
    for part in text.split(","):
        role, eq, who = part.strip().partition("=")
        kind, colon, name = who.partition(":")
        if not (role and eq and colon and name) or kind not in KINDS:
            raise TeamError(f"--team is role=kind:name,... with kind one of {', '.join(KINDS)} (got {part.strip()!r})")
        if role in out:
            raise TeamError(f"--team names the {role} desk twice")
        if kind == "reference":
            reference.ReferenceAgent(name, desk=role)              # ValueError: no such policy for this desk
        out[role] = (kind, name)
    return out


def configuration_of(spec: Spec, roles: Any) -> str:
    """The spec's configuration with exactly these desks."""
    teams = {name: set(c["team"]["roles"]) for name, c in (spec.raw.get("configurations") or {}).items() if c["team"]}
    if not teams:
        raise TeamError(f"spec {spec.spec_id} has no team configurations")
    found = [name for name, desks in teams.items() if desks == set(roles)]
    if len(found) != 1:
        raise TeamError(f"no configuration of {spec.spec_id} has the desks {', '.join(sorted(roles))}; it has "
                        + "; ".join(f"{name}: {', '.join(sorted(desks))}" for name, desks in teams.items()))
    return found[0]


def oracle_policy(spec: Spec, configuration: str) -> str:
    return next(p for p in spec.raw["configurations"][configuration]["policies"] if spec.raw["policies"][p] == "oracle")


def declared_team(members: Dict[str, Tuple[str, str]]) -> Optional[str]:
    """The declared policy of a team of reference policies; None if a member is a model. Raises TeamError for a reference
    team nobody registered expectations for."""
    names = {role: name for role, (kind, name) in members.items() if kind == "reference"}
    if len(names) != len(members):
        return None
    found = next((policy for policy, team in reference.TEAMS.items() if team == names), None)
    if found is None:
        raise TeamError("a team of reference policies needs registered expectations; the declared teams are "
                        + "; ".join(f"{p} ({', '.join(f'{x}={y}' for x, y in t.items())})"
                                    for p, t in reference.TEAMS.items()))
    return found


# settings recorded with a hosted agent that do not change what it does: prices (corrected between sessions), the profile's
# file-local id, request timeouts and retry counts, and the credential's variable name
NON_BEHAVIOURAL_PROFILE = ("id", "credential_ref", "prices_usd_per_mtok", "timeout_s", "max_retries")


def is_member(role: str, block: Any) -> bool:
    """Is this a manifest's block of a desk: a model, or a reference policy that can play the desk?"""
    if not isinstance(block, dict):
        return False
    if block.get("kind") == "reference":
        return block.get("policy") in list(reference.DESK_POLICIES.get(role, {}))      # a list: any JSON value compares
    return (block.get("kind") == "model" and isinstance(block.get("model_id"), str)
            and isinstance(block.get("server") or {}, dict))


def desk_behaviour(block: Dict[str, Any]) -> Dict[str, Any]:
    """What of a desk's block says how the desk behaves: its policy, or its model, adapter, sampling and hosted profile.
    Not a local server's address or description, the time a request may take, or what it costs."""
    out = {k: v for k, v in block.items() if k not in ("base_url", "timeout_s", "server")}
    if isinstance(out.get("profile"), dict):
        out["profile"] = {k: v for k, v in out["profile"].items() if k not in NON_BEHAVIOURAL_PROFILE}
    return out


def needs_endpoint(model: Dict[str, Any], path_identifies: bool = False) -> bool:
    """A local model (a run's own, or a desk's) whose server description identifies nothing: the request failed, or the
    server described nothing. Then the recorded local endpoint tells two servers apart (never shown in labels).
    `path_identifies`: a model file path alone is enough, as `finrel-compare/0.1` was released for one agent."""
    def identifies(k: str, v: Any) -> bool:
        if k in ("available", "endpoint", "note", "error"):     # set by every capture: never identity
            return False
        if k == "model_path" and not path_identifies:           # left out of the key
            return False
        if isinstance(v, dict):                                 # default_sampling: identity only if a value is set
            return any(x not in (None, "", [], {}) for x in v.values())
        return v not in (None, "", [], {})
    server = model.get("server")
    return (model.get("kind") == "model" and model.get("hosting") != "api"
            and not (isinstance(server, dict) and server.get("available") is not False
                     and any(identifies(k, v) for k, v in server.items())))


def member_key(member: Any) -> Any:
    """What tells one desk's agent from another when attempts are pooled or compared: how it behaves and its local server's
    description, or the server's address where that says nothing. A damaged block is kept: `verify` refuses it."""
    if not isinstance(member, dict):
        return member
    server = member.get("server") or {}
    return {**desk_behaviour(member),
            "server": {k: v for k, v in server.items() if k != "model_path"} if isinstance(server, dict) else server,
            **({"endpoint": member.get("base_url")} if needs_endpoint(member) else {})}


def team_id(members: Dict[str, Dict[str, Any]]) -> str:
    """Who sits at each desk, from the manifest's `agent.members`: `checker=reference:careful,maker=api:model-a`."""
    return ",".join(f"{role}=" + (f"reference:{b['policy']}" if b["kind"] == "reference" else
                                  f"{'api' if b.get('hosting') == 'api' else 'local'}:{b['model_id']}")
                    for role, b in sorted(members.items()))


def team_config(members: Dict[str, Dict[str, Any]], env_version: str, grader_version: Optional[str] = None
                ) -> Dict[str, Any]:
    """The identity every episode of a team with a model records, made from the manifest's `agent.members` alone, so that
    `admission` can derive it again: the team's id, and in `scaffold` a digest of how each desk behaves."""
    desks = canonical_sha256({role: desk_behaviour(b) for role, b in members.items()})[:16]
    return {"profile_id": "team", "kind": "team", "base_url": None, "model_id": team_id(members),
            "scaffold": f"{r.runner_version(env_version, grader_version)} finish-tool; desks {desks}"}


class _Seat:
    """One desk's model with its own sampling settings (the runner passes one set for the whole episode)."""

    def __init__(self, fn: Callable, sampling: Dict[str, Any]):
        self.fn, self.sampling = fn, {k: v for k, v in sampling.items() if v is not None}

    @property
    def last_call(self) -> Any:                     # what the runner records of a model call
        return getattr(getattr(self.fn, "__self__", None), "last_call", None)

    def turn(self, messages, tools, config):
        return self.fn(messages, tools, dict(self.sampling))


class TeamAgent:
    """The agents of one team, used by `run` and `resume` as one `ModelAgent`. `members`: role -> a `ModelAgent`, a
    `HostedAgent`, or the name of a reference policy that can play the desk."""

    make_model_fn = server = temperature = max_tokens = sampling_seed = base_url = None   # each member has its own

    def __init__(self, members: Dict[str, Any], admission_usd: Optional[Dict[int, float]] = None):
        self.members = dict(members)
        for role, who in self.members.items():
            if isinstance(who, str):
                reference.ReferenceAgent(who, desk=role)               # ValueError: no such policy at this desk
        self.paid = {role: who for role, who in self.members.items() if getattr(who, "hosted", False)}
        served: Dict[str, str] = {}
        for who in self.models:
            path = (who.server or {}).get("model_path") if who not in self.paid.values() else None
            # "none": llama-server b11435 in router mode, which serves many model files under their own names
            if path and path != "none" and served.setdefault(path, who.model_id) != who.model_id:
                raise TeamError(f"{served[path]} and {who.model_id} are one model: the local server answers every name "
                                "with the one model file it loaded, so give both desks the same name")
        self.hosted = bool(self.paid)
        if len({(who.budget_usd, who.max_usd_per_episode, who.pilot_ledger, who.pilot_budget_usd)
                for who in self.paid.values()}) > 1:
            raise TeamError("the hosted members of a team share one budget: give each the same limits")
        if self.paid:
            # the whole team's worst case for a cell is checked once, by one member, against the shared ledger
            for who in self.paid.values():
                who.admission_usd = {}
            next(iter(self.paid.values())).admission_usd = dict(admission_usd or {})

    @property
    def models(self) -> List[Any]:
        return [who for who in self.members.values() if not isinstance(who, str)]

    @property
    def model_id(self) -> str:
        return team_id(self.manifest_fields()["members"])

    def config(self, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
        """The identity every episode records; the manifest's `agent.members` holds each desk's full settings. Refuses a
        credential in any member's settings (GradingError), as a run of that model alone does."""
        for who in self.models:
            g.sanitize_model_config(who.config(env_version, grader_version))
        return team_config(self.manifest_fields()["members"], env_version, grader_version)

    def manifest_fields(self) -> Dict[str, Any]:
        """What a run records about the team beside a model run's own fields."""
        members = {}
        for role, who in self.members.items():
            if isinstance(who, str):
                members[role] = {"kind": "reference", "policy": who}
                continue
            members[role] = {"kind": "model", **R.model_fields(who)}
            if role in self.paid:
                members[role].update({k: v for k, v in who.manifest_fields().items() if k != "budget"})
            else:
                members[role].update(base_url=who.base_url, timeout_s=who.timeout_s)
        out: Dict[str, Any] = {"members": members}
        if self.paid:
            out.update(hosting="api", budget=next(iter(self.paid.values())).manifest_fields()["budget"])
        return out

    def open_run(self, run_dir: Any) -> None:
        for who in self.paid.values():
            who.open_run(run_dir)

    def begin_cell(self, index: int, beside: Sequence[int] = ()) -> None:
        for who in self.paid.values():
            who.begin_cell(index, beside)

    def spent_usd(self) -> Dict[str, float]:
        """The run's ledgers, which every hosted member charges."""
        return next(iter(self.paid.values())).spent_usd() if self.paid else {}

    def model_fn(self) -> Dict[str, Callable]:
        """A fresh agent at every desk for one episode; the hosted ones share the episode's spending cap."""
        out: Dict[str, Callable] = {}
        meter = None
        for role, who in self.members.items():
            if isinstance(who, str):
                out[role] = reference.ReferenceAgent(who, desk=role)
                continue
            if role in self.paid:
                meter = who.meter(role, same_episode=meter)
                fn = who.model_fn(role, meter)
            else:
                fn = who.model_fn()
            out[role] = _Seat(fn, {"temperature": who.temperature, "max_tokens": who.max_tokens,
                                   "seed": who.sampling_seed}).turn
        return out


def reference_team(policy: str) -> Dict[str, Callable]:
    """A declared team's scripted agents, fresh for one episode."""
    return {role: reference.ReferenceAgent(name, desk=role) for role, name in reference.TEAMS[policy].items()}
