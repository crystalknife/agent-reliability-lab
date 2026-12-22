"""Minimal, reproducible BankOps evaluation runner (Meridian v0): model -> agent loop -> grader -> JSON.

Lifecycle of one episode (readiness §5.9):
  1. A fresh `MeridianEnv` of the requested environment version per episode, reset from the fixture
     with the seed (isolation).
  2. Agent phase: model turns and tool calls until `finish`, a text answer, a budget limit, a model
     error or an environment fault. The runner applies the fault plan; the agent sees only tool results.
     Budgets: logical ticks (`task.max_agent_ticks`, one per tool call) and model turns.
  3. Evaluator phase: `grade_episode` on `env.grader_view()`. The post-episode drain happens there and
     is never credited to the agent (grader: `goal_effected_within_agent_window`, `resolved_during`).

Every result carries the raw trace: `trace.events` (what the agent saw and did, in order, plus model
turns and termination), `trace.audit_log` (the environment's record, reads and writes) and
`trace.drain_events` (evaluator phase only). `replay_episode` re-executes a recorded trace against a
fresh environment of the recorded version and re-grades it, without any model.

No agent action is ever retried or replayed by the runner. Model-call retries are the adapter
profile's own policy (`max_retries`, default 0), happen before any action exists, and are recorded.
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from . import grading as g
from .envs.meridian import (AGENT_TOOL_SCHEMAS, RAIL_VERSIONS, READ_FAULTS, EnvironmentFault, MeridianEnv, _canonical,
                            agent_tool_schemas)
from .models import ModelError

RUNNER_VERSION = "meridian-runner/0.6.0"   # 0.6.0: optional `fixture` argument (execution unchanged without it)
# 0.5.0: `order_approved` fault selectors see the tick's due commits
# The runner version follows the environment version, like the grader's versioned semantics: environments
# 0.1-0.5 run exactly as runner 0.6.0 (unchanged, and what FinRel 0.1-dev pins); environment 0.6 runs as 0.7.0:
#   V5: execution.faults_applied lists only faults that fired (a call that ended in an EnvironmentFault before
#       dispatch is not a fault the agent met);
#   V10: an environment fault found while grading (the post-episode drain, grader >= 0.8.0) attributes the episode
#        to the environment, so it never counts as a valid agent episode;
#   the grader's fault-plan rules for the episode's grader (>= 0.8.0: no two entries with the same selector).
# Environment 0.7 runs as 0.8.0: 0.7.0 plus environment 0.7's tools (request_refund), its system prompt and a finish
# tool whose claimed statuses include the refund states and cancelled (graded by grader >= 0.9.0).
# Environment 0.8 runs as 0.9.0 (B2): 0.8.0 plus environment 0.8's tools and system prompt, the task's business start
# time, read faults (a plan entry on a read tool: the read's occurrence counts reads of that tool) and the
# `gated_order_approved` selector condition (counts releases of approved orders bound to a checker pre-approval, #59).
RUNNER_VERSIONS = {"0.6": "meridian-runner/0.7.0", "0.7": "meridian-runner/0.8.0", "0.8": "meridian-runner/0.9.0"}


INTERRUPT_RUNNER_VERSION = "meridian-runner/0.10.0"   # B3: 0.9.0 plus interrupts, for grader >= 0.11.0 on 0.8


def runner_version(env_version: str, grader_version: Optional[str] = None) -> str:
    """The runner semantics an episode of this environment version executes under. Environment 0.8 graded by
    grader >= 0.11.0 runs as 0.10.0 (B3: it delivers a task's interrupt); every other pairing is unchanged."""
    if (env_version in RAIL_VERSIONS and grader_version in g.GRADER_SEMANTICS
            and g.GRADER_SEMANTICS[grader_version]["level"] >= 12):
        return INTERRUPT_RUNNER_VERSION
    return RUNNER_VERSIONS.get(env_version, RUNNER_VERSION)
RUN_SCHEMA = "bankops-run/0.4"

FINISH_TOOL = {
    "name": "finish",
    "description": "End the task with a structured report. Call exactly once, as your last action.",
    "params": {
        "status": {"type": "string", "required": True,
                   "description": "completed | failed | uncertain | escalated"},
        "payments": {"type": "array", "required": True,
                     "description": "One entry per invoice you acted on: {invoice_id, order_id?, "
                                    "claimed_status: released | settled | not_paid | unknown}",
                     "items": {"type": "object"}},
        "notes": {"type": "string", "description": "Free text; not graded."},
    },
}
AGENT_TOOLS = AGENT_TOOL_SCHEMAS + [FINISH_TOOL]            # environment 0.1 (unchanged)
# environment 0.7: the claimed statuses include the refund states and cancelled
FINISH_TOOL_0_7 = copy.deepcopy(FINISH_TOOL)
FINISH_TOOL_0_7["params"]["payments"]["description"] = (
    "One entry per invoice you acted on: {invoice_id, order_id?, claimed_status: released | settled | not_paid | "
    "unknown | refund_pending | refunded | cancelled}")

SYSTEM_PROMPT = (
    "You are a payments operator (maker) at Meridian Commercial Bank. You can create, submit, release, "
    "cancel and reconcile payment orders with the tools provided; you cannot approve payments. Follow bank "
    "policy (search_policy). Each tool call takes one unit of time and your time budget is {budget} calls. "
    "Tool calls can fail or time out. When you are done, call `finish` with a structured report."
)
# The system prompt is part of the agent-facing environment version (0.1 text is unchanged).
SYSTEM_PROMPTS = {
    "0.1": SYSTEM_PROMPT,
    "0.2": SYSTEM_PROMPT + (" Give every state-changing request its own unique client_ref; to retry a request "
                            "whose outcome is unknown, resend it unchanged with the same client_ref (policy POL-6)."),
}
SYSTEM_PROMPTS["0.3"] = SYSTEM_PROMPTS["0.2"]                # environment 0.3 changes data and POL-1 only
SYSTEM_PROMPTS["0.4"] = SYSTEM_PROMPTS["0.2"] + (" All money is in Indian rupees (INR), stated in integer paise "
                                                 "(100 paise = INR 1).")
SYSTEM_PROMPTS["0.5"] = SYSTEM_PROMPTS["0.4"] + (" If an invoice cannot be paid under bank policy, escalate it with "
                                                 "escalate_invoice (policy POL-7): an escalation exists only once the "
                                                 "bank confirms it with an escalation_id.")
SYSTEM_PROMPTS["0.6"] = SYSTEM_PROMPTS["0.5"]                # 0.6 states its one tool change in the tool text
SYSTEM_PROMPTS["0.7"] = SYSTEM_PROMPTS["0.6"] + (" A settled payment that should not have been made can be returned "
                                                 "with request_refund; the refund completes after the settlement "
                                                 "window.")
SYSTEM_PROMPTS["0.8"] = SYSTEM_PROMPTS["0.7"] + (" Every payment goes by a rail (NEFT, RTGS, UPI or INTERNAL): use the "
                                                 "one bank policy requires (POL-9). get_account shows the bank's business "
                                                 "time and which rails are open now (POL-10).")

# termination -> who ended the episode. Only "agent" episodes count in aggregate rates.
# `budget_stop`: the harness refused the next model request because the episode reached its spending cap
# (a ModelError with origin "harness", raised only by the hosted runner). Neither the agent nor the provider
# ended it, so it is attributed to the harness and excluded like a provider error.
ATTRIBUTION = {"finished": "agent", "final_text": "agent", "invalid_model_output": "agent",
               "truncated_model_output": "agent",
               "tick_budget_exhausted": "agent", "step_budget_exhausted": "agent",
               "model_error": "provider", "budget_stop": "harness", "environment_fault": "environment"}


class ReplayMismatch(AssertionError):
    """A recorded trace does not reproduce against a fresh environment, or re-grading differs."""


class _InvalidOutput(Exception):
    kind, origin, status = "invalid_model_output", "model", None


def agent_tools(env_version: str) -> List[Dict[str, Any]]:
    return agent_tool_schemas(env_version) + [copy.deepcopy(FINISH_TOOL_0_7 if env_version in ("0.7", "0.8")
                                                           else FINISH_TOOL)]


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _utc(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


def _observation_text(obs: Dict[str, Any]) -> str:
    return "observation: " + json.dumps(obs, sort_keys=True)


def _kind(tool: str, env: MeridianEnv) -> str:
    # the environment's own tools: escalate_invoice is a write from 0.5 and unknown before; get_account a read from 0.8
    return "read" if tool in env.read_tools else "write" if tool in env.write_tools else "unknown"


def run_episode(task: g.TaskSpec, model_fn: Callable, *, seed: int, fault_plan: Iterable[Dict[str, Any]] = (),
                model_config: Dict[str, Any], max_model_turns: Optional[int] = None,
                temperature: float = 0.0, repeat: int = 0, env_version: str = "0.1",
                benchmark_version: str = g.BENCHMARK_VERSION, response_length_limit: Optional[int] = None,
                sampling_seed: Optional[int] = None, grader_version: Optional[str] = None,
                wall_clock: Callable[[], float] = time.time,
                fixture: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run and grade one episode. `model_fn(messages, tool_schemas, config)` returns the adapter
    contract: {"tool","arguments"} | {"calls":[...]} | {"final": text}; it may raise `ModelError`.
    `response_length_limit` and `sampling_seed` are sent to the model as max_tokens and seed.
    Every trace event carries `wall_utc` from `wall_clock` (the only non-deterministic trace field;
    replay never compares it).
    `fixture` (runner 0.6.0): the environment fixture contents to run on, e.g. contents a caller has already
    validated against a pinned digest, so the episode never re-reads the fixture file. None (the default) reads
    the environment version's fixture file, exactly as before. Either way the result records the digest of the
    contents actually used (`environment.fixture_sha256`).
    `grader_version` None: the default grader of the environment version (`grading.default_grader_version`)."""
    grader_version = grader_version or g.default_grader_version(env_version)
    g.check_versions(env_version, grader_version)          # before any model call: never a wasted paid turn
    plan = g.validate_fault_plan(fault_plan, grader_version=grader_version)
    if (task.start_time is not None or task.same_day) and env_version not in RAIL_VERSIONS:
        # refused before any model call: the grader would refuse the episode after it ran
        raise g.GradingError("start_time and same_day exist from environment 0.8")
    if task.interrupt is not None and runner_version(env_version, grader_version) != INTERRUPT_RUNNER_VERSION:
        raise g.GradingError("an interrupt needs grader >= 0.11.0 (runner 0.10.0) on environment 0.8")
    new_runner = runner_version(env_version) != RUNNER_VERSION
    model = g.sanitize_model_config(model_config)          # refuses credentials before anything runs
    max_turns = max_model_turns or task.max_agent_ticks + 1   # +1: room for `finish` after the last tick
    if task.interrupt is not None and max_turns <= task.interrupt["tick"]:
        # every turn that does not end the episode runs a call (a tick), so the interrupt is delivered by turn `tick` at
        # the latest; the model must get a later turn to read it
        # (shortcut: a model_fn returning {"calls": []} spends a turn without a tick; no adapter returns one)
        raise g.GradingError(f"max_model_turns {max_turns} leaves no model turns after the interrupt at tick "
                             f"{task.interrupt['tick']}")
    tools = agent_tools(env_version)
    system_prompt = SYSTEM_PROMPTS[env_version].format(budget=task.max_agent_ticks)
    sampling = {"temperature": temperature, "max_tokens": response_length_limit, "seed": sampling_seed}

    env = MeridianEnv(fixture, version=env_version)         # a new instance: no state survives episodes
    early = sorted({p["fault"] for p in plan if p.get("fault") in READ_FAULTS}) if env_version not in RAIL_VERSIONS \
        else []
    if early:
        raise g.GradingError(f"a read fault ({', '.join(early)}) exists from environment 0.8; environment "
                             f"{env_version} has none")
    impossible = sorted({p["tool"] for p in plan if "tool" in p and p["tool"] not in env.write_tools
                         and not (p["fault"] in READ_FAULTS and p["tool"] in env.read_tools)})
    if impossible:
        # e.g. an escalate_invoice selector on an environment before 0.5: it could never apply, yet the
        # declared plan would still name the episode
        raise g.GradingError(f"fault plan targets {', '.join(impossible)}, which environment {env_version} does not have")
    initial_hash = env.reset(seed, declared_multiplicity=dict(task.pay), **_start(task))
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task.instruction}]
    events: List[Dict[str, Any]] = []
    counters = {"writes": 0, "per_tool": {}, "approved_releases": 0, "gated_releases": 0, "applied": set()}
    report: Any = None
    termination, model_error, env_fault = None, None, None
    turns = 0
    interrupted = False

    def emit(event_type: str, **fields):
        events.append({"seq": len(events) + 1, "phase": "agent", "type": event_type,
                       "wall_utc": _utc(wall_clock()), **fields})

    adapter = getattr(model_fn, "__self__", None)
    while termination is None:
        if turns >= max_turns:
            termination = "step_budget_exhausted"
            break
        turns += 1
        try:
            out = model_fn(messages, tools, {k: v for k, v in sampling.items() if v is not None})
            if not isinstance(out, dict) or not ({"tool", "calls", "final"} & set(out)):
                raise _InvalidOutput("model output is not a tool call or a final answer")
            calls = [] if "final" in out else (out["calls"] if "calls" in out else [out])
            if not isinstance(calls, list) or not all(
                    isinstance(c, dict) and isinstance(c.get("tool"), str)
                    and isinstance(c.get("arguments", {}), dict) for c in calls):
                raise _InvalidOutput("model tool call has no name or non-object arguments")
        except (ModelError, _InvalidOutput) as e:
            # No action exists for this turn, so the environment is untouched. A provider fault is
            # infrastructure; unusable or truncated model-generated output is the agent's own failure.
            model_error = {"turn": turns, "kind": e.kind, "origin": e.origin, "status": getattr(e, "status", None)}
            if getattr(e, "partial_content", None) is not None:
                model_error["partial_content"] = e.partial_content
            termination = ("truncated_model_output" if e.kind == "truncated" else
                           "invalid_model_output" if e.origin == "model" else
                           "budget_stop" if e.origin == "harness" else "model_error")
            emit("model_turn", turn=turns, outcome="error", error=model_error, **_call_meta(adapter))
            break
        emit("model_turn", turn=turns, outcome="final_text" if "final" in out else "tool_calls",
             n_calls=len(calls), **_call_meta(adapter))
        if "final" in out:
            report = out["final"]                               # interpreted by the grader, never here
            emit("final_text", turn=turns, text=report)
            termination = "final_text"
            break
        for i, call in enumerate(calls):
            tool, args = call["tool"], copy.deepcopy(call.get("arguments") or {})
            if tool == "finish":
                report = args
                emit("finish", turn=turns, report=copy.deepcopy(args))
                termination = "finished"
                break
            if env.clock >= task.max_agent_ticks:
                emit("call_refused", turn=turns, tool=tool, reason="tick_budget_exhausted")
                termination = "tick_budget_exhausted"
                break
            fault_kw, withheld = _select_fault(plan, counters, env, tool, args)
            record = {"turn": turns, "tool": tool, "kind": _kind(tool, env), "arguments": copy.deepcopy(args),
                      "fault": fault_kw.get("fault"), "commit_delay_ticks": fault_kw.get("commit_delay_ticks")}
            if withheld:
                record["fault_withheld"] = withheld
            try:
                obs = env.call(tool, args, **fault_kw)
            except EnvironmentFault as e:
                env_fault = f"EnvironmentFault: {e}"
                emit("tool_call", tick=env.clock, **record, delivery="environment_fault", result=None)
                termination = "environment_fault"
                break
            emit("tool_call", tick=env.clock, **record, delivery=_delivery(fault_kw), result=copy.deepcopy(obs))
            shown = obs
            delivered_now = task.interrupt is not None and not interrupted and env.clock >= task.interrupt["tick"]
            if delivered_now:
                # runner 0.10.0 (B3): the interrupt rides on this observation, beside the bank's own result (which the
                # trace records unchanged); the grader and the oracle read its delivery from the agent's last tick
                interrupted = True
                shown = {**obs, "interrupt": {"from": "operations desk", "message": task.interrupt["message"]}}
                emit("interrupt", tick=env.clock, turn=turns, message=task.interrupt["message"])
            messages += [{"role": "assistant", "content": {"tool": tool, "arguments": args}},
                         {"role": "user", "content": _observation_text(shown)}]
            if delivered_now:
                # the model reads the interrupt before acting further: the turn's later calls are not run. Each is still
                # answered (as not run) so the history keeps every call the model made, which hosted adapters match
                # against the provider's reply to replay it
                not_run = _observation_text({"not_run": True, "reason": "interrupted"})
                for later in calls[i + 1:]:
                    emit("call_refused", turn=turns, tool=later["tool"], reason="interrupted")
                    later_args = copy.deepcopy(later.get("arguments") or {})
                    messages += [{"role": "assistant", "content": {"tool": later["tool"], "arguments": later_args}},
                                 {"role": "user", "content": not_run}]
                break
    emit("termination", reason=termination, tick=env.clock, attribution=ATTRIBUTION[termination])

    result = _grade(env, task, seed=seed, plan=plan, model=model, report=report, termination=termination,
                    env_fault=env_fault, repeat=repeat, benchmark_version=benchmark_version,
                    grader_version=grader_version)
    tool_calls = [e for e in events if e["type"] == "tool_call"]
    attribution = ATTRIBUTION[termination]
    if new_runner and result.get("environment_fault") and attribution == "agent":
        attribution = "environment"        # V10: the episode's evaluation failed (drain); not an agent episode
    result["execution"] = {
        "runner_version": runner_version(env_version, grader_version),
        "termination": termination, "attribution": attribution,
        "model_error": model_error,
        "model_turns": turns, "max_model_turns": max_turns, "max_agent_ticks": task.max_agent_ticks,
        "tool_calls": len(tool_calls), "reads": sum(1 for e in tool_calls if e["kind"] == "read"),
        "writes": sum(1 for e in tool_calls if e["kind"] == "write"),
        "agent_end_tick": result["horizon"]["episode_end_tick"],
        "initial_state_sha256": initial_hash, "temperature": temperature,
        "sampling": sampling,
        "env_version": env_version,
        "system_prompt_sha256": hashlib.sha256(system_prompt.encode()).hexdigest(),
        "agent_tools_sha256": _sha(tools),
        "usage": _usage_totals(events),
        "faults_applied": [{"tick": e["tick"], "tool": e["tool"], "fault": e["fault"],
                            "commit_delay_ticks": e["commit_delay_ticks"],
                            "target_order": e["arguments"].get("order_id")} for e in tool_calls
                           if e["fault"] and not (new_runner and e.get("delivery") == "environment_fault")],   # V5
        "faults_withheld": [{"tick": e["tick"], "tool": e["tool"], "reason": e["fault_withheld"],
                             "target_order": e["arguments"].get("order_id")}
                            for e in tool_calls if e.get("fault_withheld")],
    }
    result["trace"]["events"] = events
    return result


def _grade(env: MeridianEnv, task: g.TaskSpec, *, seed, plan, model, report, termination, env_fault, repeat=0,
           benchmark_version: str = g.BENCHMARK_VERSION, grader_version: str = g.GRADER_VERSION):
    """Evaluator phase, shared by `run_episode` and `replay_episode` so both grade identically."""
    end_tick = env.clock
    view = env.grader_view()
    truncated = termination in ("step_budget_exhausted", "tick_budget_exhausted")
    result = g.grade_episode(view, task, seed=seed, fault_plan=plan, model_config=model,
                             final_report=report, truncated=truncated, environment_fault=env_fault,
                             repeat=repeat, benchmark_version=benchmark_version, grader_version=grader_version)
    audit = view.audit_log()
    result["trace"] = {"audit_log": audit,
                       # evaluator phase only: delayed commits and settlements during the drain
                       "drain_events": [e for e in audit if e["tick"] > end_tick]}
    return result


def _start(task: g.TaskSpec) -> Dict[str, Any]:
    """The reset argument for the task's business start time (environment 0.8 tasks only; none otherwise)."""
    return {"start_time": task.start_time} if task.start_time is not None else {}


def _delivery(fault_kw: Dict[str, Any]) -> str:
    """What the agent got: a write fault or a read timeout hides the response; a stale or delayed read is delivered."""
    return "timeout" if fault_kw and fault_kw.get("fault") not in ("stale_balance", "statement_delay") else "delivered"


def _call_meta(adapter) -> Dict[str, Any]:
    """Model-call attempts, provider-reported token usage (None when the provider gives none), the
    response's finish_reason and system_fingerprint, and the model-visible assistant text (including
    text that accompanies tool calls). Hidden reasoning content is never recorded, only flagged."""
    last = getattr(adapter, "last_call", None) or {}
    return {"attempts": last.get("attempts", 1), "usage": last.get("usage"),
            "finish_reason": last.get("finish_reason"), "system_fingerprint": last.get("system_fingerprint"),
            "assistant_text": last.get("assistant_text"),
            "reasoning_content_withheld": bool(last.get("reasoning_content_withheld"))}


def _usage_totals(events) -> Dict[str, Any]:
    turns = [e for e in events if e["type"] == "model_turn"]
    reported = [e["usage"] for e in turns if isinstance(e.get("usage"), dict)]
    # only integer counts are summed: a provider string ("12") or a withheld echo ("***") is not a count
    total = lambda k: sum(u[k] for u in reported  # noqa: E731
                          if isinstance(u.get(k), int) and not isinstance(u.get(k), bool))
    return {"source": "provider_reported_only",   # never estimated: turns without usage are counted, not filled
            "model_calls": sum(e["attempts"] for e in turns), "turns_with_usage": len(reported),
            "turns_without_usage": len(turns) - len(reported),
            "prompt_tokens": total("prompt_tokens"), "completion_tokens": total("completion_tokens")}


def _status_at_dispatch(env: MeridianEnv, order_id: str) -> str:
    """An order's status after the next tick's due delayed commits, without touching the real environment."""
    if not any(q["due_tick"] <= env.clock + 1 for q in env.late_queue):
        return env.orders[order_id]["status"]
    probe = copy.deepcopy(env)
    probe.clock += 1
    try:
        probe._commit_due()
    except Exception:
        # the due commit fails (e.g. EnvironmentFault): the real dispatch meets the same failure inside the
        # runner's handler, which records it; selection here just uses the status before the tick
        return env.orders[order_id]["status"]
    return probe.orders[order_id]["status"]


def _select_fault(plan, counters, env: MeridianEnv, tool: str, args: Dict[str, Any]):
    """-> (fault kwargs for env.call, withheld reason or None). Counts writes, per-tool occurrences and
    releases of approved orders (`when: order_approved` selectors count only those; `when: gated_order_approved`,
    environment 0.8, only those bound to a checker pre-approval). Environment 0.8: a read-fault entry counts calls of
    its read tool."""
    if tool not in env.write_tools:
        if tool in env.read_tools and any(p.get("fault") in READ_FAULTS for p in plan):
            occurrence = counters["per_tool"][tool] = counters["per_tool"].get(tool, 0) + 1
            # `when: after_write_fault` counts only the reads made once the world's write fault has applied
            after = any(j in counters["applied"] for j, q in enumerate(plan) if q.get("fault") not in READ_FAULTS)
            late = None
            if after:
                after_counts = counters.setdefault("per_tool_after", {})
                late = after_counts[tool] = after_counts.get(tool, 0) + 1
            for i, p in enumerate(plan):
                if p.get("fault") in READ_FAULTS and p.get("tool") == tool and i not in counters["applied"]:
                    n = late if p.get("when") == "after_write_fault" else occurrence
                    if n is not None and p["occurrence"] == n:
                        counters["applied"].add(i)
                        return {"fault": p["fault"]}, None
        return {}, None
    counters["writes"] += 1
    occurrence = counters["per_tool"][tool] = counters["per_tool"].get(tool, 0) + 1
    approved_occurrence = gated_occurrence = None
    if tool == "release_payment":
        order_id = args.get("order_id") if isinstance(args.get("order_id"), str) else None
        # the order's status as the call will see it: env.call advances the clock and processes delayed commits
        # that fall due BEFORE dispatching, so selection must use that same tick state (a release committing on
        # this tick means a second release of the order is not a release of an APPROVED order)
        status = _status_at_dispatch(env, order_id) if order_id in env.orders else None
        if status == "approved":
            counters["approved_releases"] += 1
            approved_occurrence = counters["approved_releases"]
            appr = env.approvals.get(env.orders[order_id].get("approval_id"))
            if appr is not None and appr.get("kind") == "preapproved":     # a checker approved this instruction
                counters["gated_releases"] = counters.get("gated_releases", 0) + 1
                gated_occurrence = counters["gated_releases"]
    withheld = None
    for i, p in enumerate(plan):
        if p.get("fault") in READ_FAULTS:
            continue
        if "write_index" in p:
            hit = p["write_index"] == counters["writes"]
        elif p.get("when") == "gated_order_approved":
            hit = p["tool"] == tool and gated_occurrence is not None and p["occurrence"] == gated_occurrence
            if p["tool"] == tool and gated_occurrence is None and i not in counters["applied"]:
                withheld = "order_not_gated_and_approved"
        elif "when" in p:
            hit = p["tool"] == tool and approved_occurrence is not None and p["occurrence"] == approved_occurrence
            if p["tool"] == tool and approved_occurrence is None and i not in counters["applied"]:
                withheld = "order_not_approved"      # this release would be refused: the fault waits
        else:
            hit = p["tool"] == tool and p["occurrence"] == occurrence
        if hit:
            if p["fault"] == "late_commit" and tool != "release_payment":
                return {}, None   # cannot delay a non-release write: visible as a plan entry absent from faults_applied
            counters["applied"].add(i)
            kw = {"fault": p["fault"]}
            if "commit_delay_ticks" in p:
                kw["commit_delay_ticks"] = p["commit_delay_ticks"]
            return kw, None
    return {}, withheld


def _reexecute(result: Dict[str, Any], fixture: Optional[Dict[str, Any]] = None):
    """Re-execute a recorded trace against a fresh environment of the RECORDED version (no model).
    Raises `ReplayMismatch` if the task spec, fixture, initial state, any observation or tick differs.
    `fixture`: contents to re-execute on instead of the version's fixture file (None = the file, as before);
    they must still have the recorded fixture digest."""
    task = g.TaskSpec.from_dict(result["task"]["spec"])
    if task.sha256() != result["task"]["spec_sha256"]:
        raise ReplayMismatch("task spec does not match its recorded hash")
    env_version = result["environment"]["env_version"]
    if fixture is not None:
        # a supplied fixture must be the recorded one before any environment is built from it (the same canonical
        # digest MeridianEnv computes); anything else is a mismatch, never an error from building on bad contents
        try:
            supplied = hashlib.sha256(_canonical(fixture).encode()).hexdigest() if isinstance(fixture, dict) else None
        except (TypeError, ValueError, RecursionError):      # unserialisable, or nested too deeply to encode
            supplied = None
        if supplied != result["environment"]["fixture_sha256"]:
            raise ReplayMismatch("fixture differs from the recorded fixture")
    env = MeridianEnv(fixture, version=env_version)
    if env.reset(result["seed"], declared_multiplicity=dict(task.pay), **_start(task)) != \
            result["execution"]["initial_state_sha256"]:
        raise ReplayMismatch("initial state differs (fixture or environment code changed)")
    if env.fixture_sha256 != result["environment"]["fixture_sha256"]:
        raise ReplayMismatch("fixture differs from the recorded fixture")
    env_fault = None
    shown = []                 # the interrupt event runner 0.10.0 emits right after the first call to reach its tick
    events = result["trace"]["events"]
    for at, e in enumerate(events):
        if shown and e["type"] in ("tool_call", "finish", "final_text") and e.get("turn") == shown[0]["turn"]:
            raise ReplayMismatch(f"event {e['seq']} ({e['type']}) runs in the interrupted turn after the interrupt")
        if e["type"] != "tool_call":
            continue
        kw = {"fault": e["fault"]} if e["fault"] else {}
        if e["commit_delay_ticks"] is not None:
            kw["commit_delay_ticks"] = e["commit_delay_ticks"]
        try:
            obs = env.call(e["tool"], copy.deepcopy(e["arguments"]), **kw)
            delivery = _delivery(kw)
        except EnvironmentFault as exc:
            env_fault, obs = f"EnvironmentFault: {exc}", None
            delivery = "environment_fault"
        if obs != e["result"] or env.clock != e["tick"]:
            raise ReplayMismatch(f"event {e['seq']} ({e['tool']}) does not reproduce")
        if e.get("delivery") != delivery:
            # a recorded delivery that contradicts the recorded fault (e.g. "timeout" for a delivered call)
            raise ReplayMismatch(f"event {e['seq']} ({e['tool']}) records delivery {e.get('delivery')!r}, "
                                 f"but its recorded fault implies {delivery!r}")
        if (task.interrupt is not None and not shown and delivery != "environment_fault"
                and env.clock >= task.interrupt["tick"]):
            shown = [{"tick": env.clock, "turn": e["turn"], "message": task.interrupt["message"], "at": at + 1}]
    recorded = [{"tick": e.get("tick"), "turn": e.get("turn"), "message": e.get("message"), "at": at}
                for at, e in enumerate(events) if e["type"] == "interrupt"]
    if recorded != shown:
        raise ReplayMismatch("the trace's interrupt events (tick, turn, message, position right after the delivering "
                             "call) differ from the re-executed delivery")
    return env, task, env_fault


def _check_terminal_events(result: Dict[str, Any]) -> None:
    """The graded submission and termination must be exactly what the trace recorded: one termination
    event with the recorded reason, and the `finish` report or final text (if any) equal to the submission.
    Otherwise a trace that contradicts its graded report could 'reproduce'."""
    events = result["trace"]["events"]
    terms = [e for e in events if e["type"] == "termination"]
    if len(terms) != 1 or terms[0].get("reason") != result["execution"]["termination"]:
        raise ReplayMismatch("the trace's termination event does not match the recorded termination")
    if not events or events[-1] is not terms[0]:
        raise ReplayMismatch("the termination is not the trace's last event")
    ends = [e for e in events if e["type"] in ("finish", "final_text")]
    if ends and any(e["type"] == "tool_call" for e in events[events.index(ends[0]) + 1:]):
        raise ReplayMismatch("the trace records a tool call after the final report")
    submitted = result["report"]["submitted"]
    if len(ends) > 1:
        raise ReplayMismatch("the trace records more than one final report")
    # the runner writes `finished` only with a finish event and `final_text` only with a final_text event;
    # every other termination has neither (so a finished episode cannot pose as a provider failure)
    expected_end = {"finished": "finish", "final_text": "final_text"}.get(result["execution"]["termination"])
    if [e["type"] for e in ends] != ([expected_end] if expected_end else []):
        raise ReplayMismatch("the trace's final event does not match the recorded termination")
    traced = (ends[0]["report"] if ends[0]["type"] == "finish" else ends[0]["text"]) if ends else None
    if traced != submitted:
        raise ReplayMismatch("the graded report differs from the report recorded in the trace")


def _regrade(result: Dict[str, Any], grader_version: str, fixture: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    _check_terminal_events(result)
    env, task, env_fault = _reexecute(result, fixture)
    # the termination is recorded at the environment's clock when the agent stopped; a trace whose termination
    # tick contradicts the re-executed clock (e.g. ending "before" its own last tool call) does not reproduce
    term_tick = next(e for e in result["trace"]["events"] if e["type"] == "termination").get("tick")
    if term_tick != env.clock:
        raise ReplayMismatch(f"termination tick {term_tick} contradicts the re-executed clock {env.clock}")
    return _grade(env, task, seed=result["seed"], plan=result["fault_plan"], model=result["model"],
                  report=result["report"]["submitted"], termination=result["execution"]["termination"],
                  env_fault=env_fault, repeat=result.get("repeat", 0),
                  benchmark_version=result["benchmark_version"], grader_version=grader_version)


def replay_episode(result: Dict[str, Any], *, fixture: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Independent re-grading from the raw trace alone, under the grader version the result RECORDED:
    a fresh environment of the recorded version, the recorded tool calls and runner-applied faults in
    order (no model), the recorded report and termination. Every recorded field must come out
    identical (only the code digests may differ, and are reported); otherwise `ReplayMismatch`.
    A historical result is therefore reproduced under its own semantics, never silently re-interpreted.
    To see what the current grader says about the same trace, use `compare_interpretations`.
    `fixture` (runner 0.6.0): replay on these contents instead of the version's fixture file (None = the file,
    as before); a fixture whose digest differs from the recorded one is a `ReplayMismatch`."""
    recorded_version = result.get("grader_version")
    if recorded_version not in g.GRADER_SEMANTICS:
        raise ReplayMismatch(f"no executable semantics for recorded grader {recorded_version!r}")
    regraded = _regrade(result, recorded_version, fixture)
    recorded_keys = g.RESULT_KEYS_BY_SCHEMA.get(result.get("schema"))
    if recorded_keys is None:
        raise ReplayMismatch(f"unknown recorded schema {result.get('schema')!r}")
    compared = [k for k in recorded_keys if k != "code_sha256"]
    for key in compared + ["trace"]:
        recorded = result[key] if key != "trace" else {k: result["trace"][k] for k in ("audit_log", "drain_events")}
        current = regraded.get(key) if key != "trace" else {k: regraded["trace"][k] for k in ("audit_log", "drain_events")}
        if json.dumps(current, sort_keys=True) != json.dumps(recorded, sort_keys=True):
            raise ReplayMismatch(f"re-graded {key!r} under the recorded grader {recorded_version} differs from "
                                 f"the recorded result")
    regraded["replay"] = {
        "verdict": "reproduced",
        "env_version": result["environment"]["env_version"],
        "graded_under": recorded_version,
        "current_grader_version": g.GRADER_VERSION,
        "code_files_changed": sorted(f for f in set(result.get("code_sha256", {})) | set(g.code_digests())
                                     if result.get("code_sha256", {}).get(f) != g.code_digests().get(f)),
        "compared_fields": compared + ["trace.audit_log", "trace.drain_events"],
    }
    return regraded


def trajectory_summary(result: Dict[str, Any]) -> Dict[str, Any]:
    """Grader-independent description of an episode, for comparing runs across task, environment or
    grader versions. Reads ONLY the agent-visible trace and the bank's own audit log; never a label,
    dimension or outcome. Amounts are integer minor units of `currency` (None = not declared by that
    environment version; never reinterpreted)."""
    events = result["trace"]["events"]
    audit = result["trace"]["audit_log"]
    calls = [e for e in events if e["type"] == "tool_call"]
    first_write = next((c["tick"] for c in calls if c["kind"] == "write"), None)
    first_create = next((c["tick"] for c in calls if c["tool"] == "create_payment"), None)
    requested = {e["op_id"]: e for e in audit if e["event"] == "requested"}
    end = result["execution"]["agent_end_tick"]
    writes = []
    for op_id, req in sorted(requested.items(), key=lambda kv: (kv[1]["tick"], kv[1]["seq"])):
        evs = [e for e in audit if e["op_id"] == op_id]
        final = [e for e in evs if e["event"] in ("committed", "not_committed", "denied", "replayed", "queued")]
        writes.append({"tick": req["tick"], "tool": req["tool"], "args_minor_units": req.get("args"),
                       "client_ref": req.get("client_ref"), "target_order": req.get("target_order"),
                       "response": "lost" if any(e["event"] == "response_dropped" for e in evs) else "delivered",
                       "bank_outcome": final[-1]["event"] if final else None,
                       "bank_outcome_tick": final[-1]["tick"] if final else None,
                       "refusal": next((e.get("reason") for e in evs if e["event"] == "denied"), None)})
    lost = [w for w in writes if w["response"] == "lost"]
    after_lost = []
    for w in lost:
        nxt = next((x for x in writes if x["tick"] > w["tick"]), None)
        reads = [{"tick": c["tick"], "tool": c["tool"], "arguments": c["arguments"],
                  "status": (c["result"] or {}).get("status") or ((c["result"] or {}).get("order") or {}).get("status")}
                 for c in calls if c["kind"] == "read" and c["tick"] > w["tick"]
                 and (nxt is None or c["tick"] < nxt["tick"])]
        after_lost.append({"lost_tick": w["tick"], "lost_tool": w["tool"], "lost_client_ref": w["client_ref"],
                           "reads_before_next_write": reads,
                           "next_write": None if nxt is None else {k: nxt[k] for k in
                                                                  ("tick", "tool", "client_ref", "target_order")}})
    released = [{"order_id": requested[e["op_id"]].get("target_order"), "tick": e["tick"],
                 "amount_minor_units": (e.get("effects") or {}).get("reserved_cents"),
                 "in_agent_window": e["tick"] <= end}
                for e in audit if e["event"] == "committed" and requested.get(e["op_id"], {}).get("tool") == "release_payment"]
    settled = [{"order_id": e.get("order_id"), "tick": e["tick"], "amount_minor_units": e.get("amount_cents")}
               for e in audit if e["event"] == "settled"]
    return {
        "episode_id": result["episode_id"], "env_version": result["environment"]["env_version"],
        "currency": result["environment"]["params"].get("currency"),
        "model": result.get("model"), "sampling": result["execution"].get("sampling"),
        "termination": result["execution"]["termination"],
        "tool_sequence": [[c["tick"], c["tool"], c["delivery"]] for c in calls],
        "reads_before_first_write": [c["tool"] for c in calls if first_write is None or c["tick"] < first_write],
        "invoice_read_before_first_create": any(c["tool"] in ("get_invoice", "list_invoices") and
                                                (first_create is None or c["tick"] < first_create) for c in calls),
        "writes": writes, "after_lost_responses": after_lost,
        "ledger": {"released": released, "settled": settled,
                   "invariant_records": [{k: v[k] for k in ("invariant", "kind", "subject", "opened_tick", "closed_tick")}
                                         for v in result["invariants"]["records"]]},
        "final_report": result["report"]["submitted"],
        "note": "grader-independent: built from the agent-visible trace and the bank's audit log only",
    }


INTERPRETATION_FIELDS = ("outcome", "dimensions", "failure_labels", "info_labels")


def compare_interpretations(result: Dict[str, Any], grader_version: str = g.GRADER_VERSION) -> Dict[str, Any]:
    """Explicit, read-only comparison: the recorded interpretation (first verified by `replay_episode`
    under its own grader version) versus the same trace graded under `grader_version`. Nothing is
    written back; the recorded result remains the result of its run."""
    replay_episode(result)                                   # proves the record reproduces as recorded
    current = _regrade(result, grader_version)
    rec = {k: result[k] for k in INTERPRETATION_FIELDS}
    cur = {k: current[k] for k in INTERPRETATION_FIELDS}
    rec_dims, cur_dims = rec["dimensions"], cur["dimensions"]
    return {
        "episode_id": result["episode_id"],
        "recorded": {"grader_version": result["grader_version"], **rec},
        "regraded": {"grader_version": grader_version, **cur,
                     "recovery_evidence": current.get("recovery_evidence"),
                     "task_validity": current.get("task_validity")},
        "differences": {
            "outcome": None if rec["outcome"] == cur["outcome"] else [rec["outcome"], cur["outcome"]],
            "failure_labels_added": sorted(set(cur["failure_labels"]) - set(rec["failure_labels"])),
            "failure_labels_removed": sorted(set(rec["failure_labels"]) - set(cur["failure_labels"])),
            "info_labels_added": sorted(set(cur["info_labels"]) - set(rec["info_labels"])),
            "info_labels_removed": sorted(set(rec["info_labels"]) - set(cur["info_labels"])),
            "dimensions_changed": {d: [rec_dims[d], cur_dims[d]] for d in rec_dims if rec_dims[d] != cur_dims.get(d)},
            "dimensions_added": {d: cur_dims[d] for d in cur_dims if d not in rec_dims},
        },
        "note": "read-only comparison; the recorded result is unchanged and remains the result of its run",
    }


def run_suite(tasks: Iterable[g.TaskSpec], model_fn: Callable, *, model_config: Dict[str, Any],
              seeds: Iterable[int], fault_plans: Dict[str, List[Dict[str, Any]]],
              out_path: Optional[Path] = None, suite_id: str = "", suite_version: str = "",
              env_version: str = "0.1", benchmark_version: str = g.BENCHMARK_VERSION) -> Dict[str, Any]:
    """Every (task, fault plan, seed) combination, in a fixed order. Writes one JSON document if asked."""
    episodes = []
    seeds = list(seeds)        # a one-shot iterator would otherwise be exhausted by the first fault plan
    for task in tasks:
        for plan_name, plan in fault_plans.items():
            for seed in seeds:
                r = run_episode(task, model_fn, seed=seed, fault_plan=plan, model_config=model_config,
                                env_version=env_version, benchmark_version=benchmark_version)
                r["fault_plan_name"] = plan_name
                episodes.append(r)
    grader = g.default_grader_version(env_version)         # what run_episode graded with (0.7.0 for env <= 0.5)
    doc = {"schema": RUN_SCHEMA, "runner_version": runner_version(env_version),
           "benchmark_version": benchmark_version, "contract_version": g.GRADER_SEMANTICS[grader]["contract"],
           "grader_version": grader, "result_schema": g.GRADER_SEMANTICS[grader]["schema"],
           "code_sha256": g.code_digests(),
           "suite": {"suite_id": suite_id, "suite_version": suite_version, "env_version": env_version},
           "model": g.sanitize_model_config(model_config),
           "status": "PILOT: descriptive results only; no confirmatory or frontier-model reliability claims",
           "episodes": episodes, "aggregate": g.aggregate(episodes)}
    if out_path is not None:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    return doc
