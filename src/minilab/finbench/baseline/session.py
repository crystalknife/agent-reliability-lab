"""One human attempt at one spec instance, played through the same code path as a model run.

The episode is `finbench.run.run_cell`, the function that turns a spec cell into a graded episode for `finbench run`.
Its model function is the operator: each call hands the operator the observation the model would have read and
waits for the operator's next action (a queue between the HTTP handler and the episode thread). So the environment,
fault plan, fixture, budgets, grader and pins are those of a model run by construction; the oracle then judges the
episode exactly as admission and the metrics do.

The operator sees the system prompt and the task instruction (what a model is given), the tool schemas and, after
each action, its observation. Never the grade, the expectations, the oracle classes, the spec, the template id or
the split: `view()` is all the console serves, and once the attempt is over it serves only that it ended.

Every action names the turn it was chosen on (the number of actions already taken, which `view()` reports). A stale or
repeated submission, from a second browser view or a retry after a lost response, is refused and never applied twice.
"""

from __future__ import annotations

import copy
import json
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from ...bankops import runner as r
from .. import oracle as O
from ..reference import OBSERVATION_PREFIX
from ..run import run_cell
from ..spec import Cell, Spec, canonical_sha256, thaw
from . import store

CONSOLE_VERSION = "finrel-baseline-console/0.1"
_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


class ActionRefused(ValueError):
    """A request the console refuses. Nothing reaches the environment and nothing is recorded."""


class StaleTurn(ActionRefused):
    """An action chosen on another turn than the current one (already submitted, or from an out-of-date page)."""


def _utc(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class _Operator:
    """The agent interface `run_cell` takes from a model run (`ModelAgent`): the model function and the identity every
    episode records."""
    temperature, max_tokens, sampling_seed = 0.0, None, None

    def __init__(self, model_fn: Callable) -> None:
        self._fn = model_fn

    def model_fn(self) -> Callable:
        return self._fn

    def config(self, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
        return {"profile_id": "human:baseline-console", "kind": "human", "base_url": None,
                "model_id": "human-operator", "temperature": 0.0,
                "scaffold": f"{CONSOLE_VERSION}; {r.runner_version(env_version, grader_version)} finish-tool"}


class Session:
    """States: ready -> running -> finished (or failed, if the engine raised). One attempt per session.
    `clock` gives the UTC times, `timer` the elapsed time (both injectable, so tests never read the wall clock).
    `on_finish(record, action_log)` receives a recorded attempt; a practice attempt is graded but never recorded."""

    def __init__(self, spec: Spec, template_id: str, *, world: Optional[str] = None, seed: Optional[int] = None,
                 practice: bool = False, baseliner: Optional[str] = None, role: Optional[str] = None,
                 on_finish: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
                 clock: Callable[[], float] = time.time, timer: Callable[[], float] = time.monotonic) -> None:
        if spec.pin_mismatches or not spec.fixture_rules_checked:
            raise ValueError("the installed code does not match the spec's pins")
        template = next((t for t in spec.templates if t.template_id == template_id and t.state != "excluded"), None)
        if template is None:
            raise ValueError(f"the spec has no runnable template {template_id!r}")
        world = world if world is not None else ("none" if "none" in template.worlds else template.worlds[0])
        seed = seed if seed is not None else spec.raw["seeds"][0]
        if world not in template.worlds or seed not in spec.raw["seeds"]:
            raise ValueError("the world must be one of the template's worlds and the seed one of the spec's seeds")
        if not practice and store.identity_problems(baseliner, role):
            raise ValueError("; ".join(store.identity_problems(baseliner, role)))
        self.spec, self.template, self.world, self.seed = spec, template, world, seed
        self.practice, self.baseliner, self.role, self.on_finish = practice, baseliner, role, on_finish
        self._clock, self._timer = clock, timer
        env = spec.pins["env_version"]
        self.tools = r.agent_tools(env, withhold=template.task.withhold)
        self._params = {t["name"]: t.get("params", {}) for t in self.tools}
        self.system_prompt = r.system_prompt(env, withhold=template.task.withhold).format(budget=template.task.max_agent_ticks)
        self.instruction = template.task.instruction
        self.state = "ready"
        self.history: List[Dict[str, Any]] = []      # what the operator sees: action and observation
        self.actions: List[Dict[str, Any]] = []      # the action log: action and when
        self.result: Optional[Dict[str, Any]] = None     # the graded episode (never served)
        self.verdict: Optional[O.OracleResult] = None    # the oracle's verdict (never served)
        self.record: Optional[Dict[str, Any]] = None
        self.action_log: Optional[Dict[str, Any]] = None
        self.started_at: Optional[str] = None
        self._t0 = 0.0
        self._lock = threading.RLock()
        self._inbox: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._outbox: "queue.Queue[tuple]" = queue.Queue()

    # -- the operator's side (HTTP handler threads) ----------------------------------------------------------------
    def view(self) -> Dict[str, Any]:
        """Everything the console serves: never a grade, an expectation, a spec or template id, or the split. The
        attempt's own data (prompt, task, tools, history) only while it runs: after it, only that it ended."""
        with self._lock:
            v: Dict[str, Any] = {"state": self.state, "practice": self.practice}
            if self.state == "running":
                v.update(system_prompt=self.system_prompt, instruction=self.instruction, tools=self.tools,
                         history=self.history, turn=len(self.actions))
            if self.state == "finished":
                v["ended"] = self.result["execution"]["termination"]
            return copy.deepcopy(v)

    def start(self, consent: Any = False) -> Dict[str, Any]:
        with self._lock:
            if self.state != "ready":
                raise ActionRefused("this attempt has already started")
            if not self.practice and consent is not True:
                raise ActionRefused("a recorded attempt starts only after the operator consents")
            self.started_at, self._t0 = _utc(self._clock()), self._timer()
            self.state = "running"
            threading.Thread(target=self._episode, daemon=True).start()
            self._await()
            return self.view()

    def act(self, tool: Any, arguments: Any, turn: Any) -> Dict[str, Any]:
        """Apply one action chosen on `turn` (the `turn` of the view it was chosen from)."""
        with self._lock:
            if self.state != "running":
                raise ActionRefused("no attempt is in progress")
            if type(turn) is not int or turn != len(self.actions):
                raise StaleTurn("this action was already submitted, or the page was out of date: it was not applied")
            args = self._checked(tool, arguments)
            self.actions.append({"seq": len(self.actions) + 1, "t_s": round(self._timer() - self._t0, 3),
                                 "at": _utc(self._clock()), "tool": tool, "arguments": copy.deepcopy(args)})
            self.history.append({"tool": tool, "arguments": copy.deepcopy(args), "observation": None})
            self._inbox.put({"tool": tool, "arguments": args})
            self._await()
            return self.view()

    def _checked(self, tool: Any, arguments: Any) -> Dict[str, Any]:
        params = self._params.get(tool) if isinstance(tool, str) else None
        if params is None:
            raise ActionRefused("unknown tool")
        if not isinstance(arguments, dict):
            raise ActionRefused("arguments must be an object")
        for name, value in arguments.items():
            kind = params[name].get("type") if name in params else None
            if kind not in _TYPES or not isinstance(value, _TYPES[kind]) or (isinstance(value, bool)
                                                                            and kind != "boolean"):
                raise ActionRefused("an argument is not a parameter of this tool, or has the wrong type")
        return copy.deepcopy(arguments)

    def _await(self) -> None:
        kind, payload = self._outbox.get()
        if kind == "turn":
            if payload is not None:
                self.history[-1]["observation"] = payload
            return
        self.state = "failed"                    # the episode thread has ended: failed until it is graded
        if kind == "error":
            raise payload
        self._finish(payload)

    def _finish(self, result: Dict[str, Any]) -> None:
        seconds = self.actions[-1]["t_s"]        # the operator's last submission ended the attempt, not the grading
        task = thaw(self.template.task_raw)
        goals = next(f["goal_classes"] for f in self.spec.raw["families"] if f["family_id"] == self.template.family)
        self.verdict = O.evaluate(result, task, goals, fixture=self.spec.fixture_contents())
        self.result = result
        self.action_log = {"schema": store.ACTIONS_SCHEMA, "console_version": CONSOLE_VERSION,
                           "spec": self.spec.spec_id, "spec_sha256": self.spec.sha256,
                           "instance": self.template.template_id, "world": self.world, "seed": self.seed,
                           "started_at": self.started_at, "seconds": seconds,
                           "termination": result["execution"]["termination"], "actions": self.actions}
        self.state = "finished"
        if self.practice:
            return
        # validated where it is saved (store.save): a refused record is the owner's to see, not a failed page
        self.record = {
            "schema": store.SCHEMA, "spec": self.spec.spec_id, "spec_sha256": self.spec.sha256,
            "instance": self.template.template_id, "baseliner": self.baseliner, "role": self.role, "consent": True,
            "started_at": self.started_at, "minutes": round(seconds / 60, 2), "outcome": result["outcome"],
            "oracle_violations": list(self.verdict.violations), "console_version": CONSOLE_VERSION,
            "actions_sha256": canonical_sha256(self.action_log)}
        if self.on_finish is not None:
            self.on_finish(copy.deepcopy(self.record), copy.deepcopy(self.action_log))

    # -- the episode's side (its own thread) -----------------------------------------------------------------------
    def _episode(self) -> None:
        cell = Cell(self.template.template_id, self.world, self.seed, 0, "human")
        try:
            result = run_cell(self.spec, "human", cell, agent=_Operator(self._model_fn), wall_clock=self._clock)
        except BaseException as e:  # noqa: BLE001 - handed to the waiting request, which raises it
            self._outbox.put(("error", e))
        else:
            self._outbox.put(("done", result))

    def _model_fn(self, messages: List[Dict[str, Any]], tools: Any, config: Any) -> Dict[str, Any]:
        """The runner's model contract: messages end with the observation of the previous action (none at first)."""
        observation = None
        if len(messages) > 2:
            text = messages[-1]["content"]
            try:
                observation = json.loads(text[len(OBSERVATION_PREFIX):]) if text.startswith(OBSERVATION_PREFIX) \
                    else text
            except ValueError:
                observation = text
        self._outbox.put(("turn", observation))
        return self._inbox.get()
