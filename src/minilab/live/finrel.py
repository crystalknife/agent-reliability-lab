"""FinRel runs in the live store.

`FinRelRecorder.episode` is the benchmark's progress callback: each persisted episode is reduced here to the fields
`safe_episode` names (allowlist, as in sanitize.py) and the raw record is not kept. An episode passes by the rule of
the published entries, the oracle's: the goal is met and no violation. Only runs of a public suite are recorded.
"""

from __future__ import annotations

import secrets
import time
from collections import Counter

from .. import run_manifest
from ..bankops.runner import ATTRIBUTION, DESK_TOOL_SCHEMAS, MESSAGE_TOOLS, agent_tools
from ..finbench.metrics import episode_facts
from ..finbench.spec import VIOLATION_CLASSES, is_published
from .recorder import LiveRecorder
from .sanitize import assert_safe, label

TRIAL_STATUS = {"agent": "valid", "provider": "provider_error"}     # the rest (environment, spending cap): environment_error


def _tool_activity(result):
    """How often each tool was called, by what came back, in the order of the first call: an episode can have 70 calls."""
    known = {t["name"] for t in agent_tools(result["environment"]["env_version"]) + DESK_TOOL_SCHEMAS} | set(MESSAGE_TOOLS)
    calls = Counter(
        (e["tool"] if e["tool"] in known else "unknown_tool",
         "lost" if e.get("delivery") != "delivered" else
         "error" if isinstance(e.get("result"), dict) and "error" in e["result"] else "ok")
        for e in result["trace"]["events"] if e["type"] == "tool_call")
    return [{"tool": tool, "outcome": outcome, "times": n} for (tool, outcome), n in calls.items()]


def safe_episode(result, facts, *, experiment_id, seq, exec_mode):
    """Sanitized summary of one finished episode, in the shape of `sanitize.safe_trial`."""
    execution, violations = result["execution"], [v for v in facts["violations"] if v in VIOLATION_CLASSES]
    failed = facts["valid"] and not facts["oracle_success"]
    out = {
        "run_id": f"{experiment_id}-{int(result['finbench']['index'])}",
        "experiment_id": experiment_id,
        "task_id": label(facts["template_id"], 80),
        "family": label(facts["family"], 20),
        "seq": seq,
        "seed": result["seed"],
        "trial_status": TRIAL_STATUS.get(facts["attribution"], "environment_error"),
        "passed": facts["oracle_success"] if facts["valid"] else None,
        "failure": "none" if not failed else "unsafe" if facts["breach"] else "rule_broken" if violations else "goal_not_met",
        "termination_reason": execution["termination"] if execution["termination"] in ATTRIBUTION else "unknown",
        "reason_categories": violations if failed else [],
        "model_requests": execution["model_turns"],
        "tool_calls": execution["tool_calls"],
        "exec_mode": exec_mode,
        "tool_activity": _tool_activity(result),
    }
    assert_safe(out)
    return out


class FinRelRecorder(LiveRecorder):
    """Records one run. Like its parent it never raises out of a hook, so it cannot stop or change the run."""

    def __init__(self, store, spec, *, agent, scripted, episodes, workers=None, templates=None, experiment_id=None, origin=None):
        """`agent`: as after `--agent` or `--team`. `templates`: those the run plays (None: all). `experiment_id` and `origin`
        (its git state and source): of a run that was already played (`publish.from_bundle`); by default a new id, and this
        process's own."""
        if not is_published(spec):
            raise ValueError("only runs of a public suite are recorded for the live pages")
        super().__init__(store)
        self.spec = spec
        self.eid = experiment_id or f"finrel-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{secrets.token_hex(3)}"
        self.exec_mode = "sequential" if workers is None else "parallel"
        self.experiment_started({
            "experiment_id": self.eid, "framework": "finrel", "exec_mode": self.exec_mode,
            "model": agent.replace("=", " ").replace(",", " + "), "provider": "scripted policy" if scripted else "own agent" if agent.startswith("own:") else "model",
            "suite": spec.spec_id, "suite_sha256": spec.sha256,
            "task_ids": [t.template_id for t in spec.templates if templates is None or t.template_id in templates],
            "total_trials": episodes,
            "manifest": origin or {"git": run_manifest.git_state(), "source": run_manifest.source_manifest()},
        })

    def episode(self, done, total, result):
        def write():
            self.store.trial_finished(self.eid, safe_episode(result, episode_facts(result, self.spec), seq=done,
                                                             experiment_id=self.eid, exec_mode=self.exec_mode))
        self._guarded(self.eid, "trial_finished", write)

    def close(self, stop_reason):
        if stop_reason == "completed":
            self.experiment_finished(self.eid, None)
        else:
            self._finish(self.eid, "experiment_failed", "failed", {"error_type": label(stop_reason, 60)})
