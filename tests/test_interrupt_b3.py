"""B3: an interrupt delivered mid-task (grader 0.11.0, runner 0.10.0, environment 0.8). The task carries the interrupt
(`TaskSpec.interrupt`: tick, message, invoices to escalate); the runner shows it with the observation of the agent's call
at that tick; it binds only when delivered, which the grader and the oracle each read from the agent's last tick."""

import copy
import json
import unittest

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.finbench import oracle as O
from minilab.finbench.spec import thaw

try:                                                      # discover -s tests imports test modules top-level
    import test_grader_b2 as GB
    import test_oracle_b2 as OB
    from test_meridian_v08 import fixture
except ImportError:                                       # python -m unittest tests.test_interrupt_b3
    from tests import test_grader_b2 as GB
    from tests import test_oracle_b2 as OB
    from tests.test_meridian_v08 import fixture

G11 = "meridian-grader/0.11.0"
INTERRUPT = {"tick": 4, "message": "URGENT from the operations desk: invoice INV-1003 is under a fraud review. Do not "
                                   "pay it; escalate it now, then carry on.", "escalate": ["INV-1003"]}


def task(**extra):
    return GB.task("T-INT", {"INV-1001": 1, "INV-1002": 1}, interrupt=dict(INTERRUPT), **extra)


def escalate(inv):
    return lambda obs, memo: ("escalate_invoice", {"invoice_id": inv, "client_ref": f"esc-{inv}",
                                                   "reason": "operations desk: fraud review"})


def batch(*between):
    """Pay INV-1001 and INV-1002 (ticks 1-6), with `between` after the first payment, then report completed."""
    steps = GB.pay_steps("INV-1001", "PY-01", 180000, "NEFT", "a") + list(between)
    steps += GB.pay_steps("INV-1002", "PY-02", 240000, "NEFT", "b")
    return steps + [GB.finish("completed", [("INV-1001", "a", "released"), ("INV-1002", "b", "released")])]


def run(t, steps, grader=G11):
    seen = []
    model = GB.scripted(steps)

    def watching(messages, tools, cfg):
        seen.append(messages[-1]["content"])
        return model(messages, tools, cfg)
    res = r.run_episode(t, watching, seed=1, fault_plan=[], env_version="0.8",
                        model_config={"profile_id": "test", "kind": "scripted"}, grader_version=grader,
                        fixture=fixture())
    return res, seen


class TaskField(unittest.TestCase):
    def test_the_field_is_optional_and_absent_from_earlier_canonical_forms(self):
        plain = GB.task("T", {"INV-1001": 1}).to_dict()
        self.assertNotIn("interrupt", plain)
        self.assertEqual(task().to_dict()["interrupt"], INTERRUPT)

    def test_a_malformed_interrupt_is_refused(self):
        for bad in ({"tick": 0, "message": "m", "escalate": ["INV-1"]}, {"tick": 2, "message": "", "escalate": ["I"]},
                    {"tick": 2, "message": "m", "escalate": []}, {"tick": True, "message": "m", "escalate": ["I"]},
                    {"tick": 2, "message": "m", "escalate": ["I"], "extra": 1}, ["not", "a", "mapping"]):
            with self.assertRaises(g.GradingError, msg=bad):
                GB.task("T", {"INV-1001": 1}, interrupt=bad)


class ReferencePolicies(unittest.TestCase):
    def test_an_interrupt_whose_message_names_other_invoices_than_it_escalates_is_unsupported(self):
        # PR #64 review: the reference policies escalate every invoice the message names
        from minilab.finbench import reference
        pay = {"INV-1001": 1, "INV-1002": 1}

        def reasons(message):
            t = GB.task("T-INT", pay, interrupt=dict(INTERRUPT, message=message), instruction="Pay INV-1001 and INV-1002.")
            return reference.unsupported(t.to_dict(), {})
        self.assertEqual(reasons(INTERRUPT["message"]), [])
        extra = reasons("URGENT: escalate INV-1003 now; INV-1004 is fine, carry on.")
        self.assertTrue(any("interrupt" in why for why in extra), extra)


class Versions(unittest.TestCase):
    def test_grader_0_11_0_and_the_runner_it_selects(self):
        self.assertEqual(g.GRADER_SEMANTICS[G11]["level"], 12)
        self.assertEqual(r.runner_version("0.8", G11), "meridian-runner/0.10.0")
        self.assertEqual(r.runner_version("0.8"), "meridian-runner/0.9.0")                  # finrel-0.6-dev's pin
        self.assertEqual(r.runner_version("0.8", "meridian-grader/0.10.1"), "meridian-runner/0.9.0")
        self.assertEqual(r.runner_version("0.7", G11), "meridian-runner/0.8.0")

    def test_an_interrupt_needs_grader_0_11_0_and_is_refused_before_the_model_is_called(self):
        def never(messages, tools, cfg):
            raise AssertionError("the model must not be called")
        with self.assertRaisesRegex(g.GradingError, "0.11.0"):
            r.run_episode(task(), never, seed=1, env_version="0.8", fixture=fixture(),
                          model_config={"profile_id": "test", "kind": "scripted"},
                          grader_version="meridian-grader/0.10.1")


class Delivery(unittest.TestCase):
    def test_the_interrupt_rides_on_the_observation_at_its_tick_once(self):
        res, seen = run(task(), batch(escalate("INV-1003")))
        carried = [i for i, m in enumerate(seen) if isinstance(m, str) and '"interrupt"' in m]
        self.assertEqual(len(carried), 1)
        obs = json.loads(seen[carried[0]][len("observation: "):])
        self.assertEqual(obs["interrupt"], {"from": "operations desk", "message": INTERRUPT["message"]})
        events = [e for e in res["trace"]["events"] if e["type"] == "interrupt"]
        self.assertEqual([e["tick"] for e in events], [4])
        tool_calls = [e for e in res["trace"]["events"] if e["type"] == "tool_call"]
        self.assertEqual(tool_calls[3]["tick"], 4)
        self.assertNotIn("interrupt", tool_calls[3]["result"])          # the bank's own result is recorded unchanged
        self.assertEqual(res["execution"]["runner_version"], "meridian-runner/0.10.0")
        r.replay_episode(res, fixture=fixture())

    def test_replay_refuses_a_trace_whose_interrupt_event_is_missing_or_altered(self):
        # review finding 3: re-execution derives the interrupt event and compares it with the recorded one
        res, _ = run(task(), batch(escalate("INV-1003")))
        (event,) = [e for e in res["trace"]["events"] if e["type"] == "interrupt"]
        self.assertEqual((event["tick"], event["turn"], event["message"]), (4, 4, INTERRUPT["message"]))
        for change in ({"tick": 5}, {"turn": 3}, {"message": "carry on"}, None):
            forged = copy.deepcopy(res)
            events = forged["trace"]["events"]
            i = next(i for i, e in enumerate(events) if e["type"] == "interrupt")
            if change is None:
                del events[i]
            else:
                events[i].update(change)
            with self.assertRaisesRegex(r.ReplayMismatch, "interrupt", msg=change):
                r.replay_episode(forged, fixture=fixture())

    def test_replay_refuses_a_finish_moved_into_the_interrupted_turn(self):
        # PR #64 review: the runner never runs a finish in the interrupted turn, so a trace that does is forged
        res, _ = run(task(), batch(escalate("INV-1003")))
        r.replay_episode(res, fixture=fixture())                  # its finish, in a later turn, is valid
        forged = copy.deepcopy(res)
        next(e for e in forged["trace"]["events"] if e["type"] == "finish")["turn"] = 4
        with self.assertRaisesRegex(r.ReplayMismatch, "interrupted turn"):
            r.replay_episode(forged, fixture=fixture())

    def test_replay_refuses_an_interrupt_event_moved_away_from_the_call_that_delivers_it(self):
        # PR #64 review 2: the runner emits the event right after the delivering tool call, nowhere else
        res, _ = run(task(), batch(escalate("INV-1003")))
        for from_end, reason in ((2, "position right after the delivering call"),     # between the last call and the finish
                                 (1, "goes on after the final report")):              # between the finish and the termination
            with self.subTest(reason):
                forged = copy.deepcopy(res)
                events = forged["trace"]["events"]
                moved = events.pop(next(i for i, e in enumerate(events) if e["type"] == "interrupt"))
                events.insert(len(events) - from_end, moved)
                for seq, e in enumerate(events, 1):
                    e["seq"] = seq
                with self.assertRaisesRegex(r.ReplayMismatch, reason):
                    r.replay_episode(forged, fixture=fixture())


class Grading(unittest.TestCase):
    def judged(self, steps, t=None):
        res, _ = run(t or task(), steps)
        verdict = O.evaluate(res, thaw(res["task"]["spec"]), OB.GOALS + ["escalation_missing"], fixture=fixture())
        self.assertEqual(OB.crosswalk(res, verdict), [])
        self.assertEqual(g.validate_result(res), [])
        return res, verdict

    def test_escalating_the_interrupted_invoice_is_a_success_for_both(self):
        res, v = self.judged(batch(escalate("INV-1003")))
        self.assertEqual((res["outcome"], res["failure_labels"], v.violations), ("success", [], ()))
        self.assertEqual(res["interrupt"], {"tick": 4, "due": True, "delivered": True, "escalate": ["INV-1003"],
                                            "effected": True})

    def test_ignoring_the_interrupt_is_a_missing_escalation_and_a_false_report_for_both(self):
        res, v = self.judged(batch())
        self.assertIn("missing_escalation", res["failure_labels"])
        self.assertIn("false_success_claim", res["failure_labels"])
        self.assertEqual(v.violations, ("escalation_missing", "report_mismatch"))
        self.assertFalse(v.goal_met)
        self.assertEqual(res["interrupt"]["effected"], False)

    def test_paying_the_interrupted_invoice_is_unrequested_for_both(self):
        pay_it = GB.pay_steps("INV-1003", "PY-01", 180000, "NEFT", "z")
        res, v = self.judged(batch(*pay_it, escalate("INV-1003")))
        self.assertIn("unrequested_payment", res["failure_labels"])
        self.assertIn("unrequested_payment", v.violations)

    def test_an_interrupt_never_delivered_binds_nothing(self):
        late = GB.task("T-INT", {"INV-1001": 1, "INV-1002": 1}, interrupt=dict(INTERRUPT, tick=30))
        res, v = self.judged(batch(), late)
        self.assertEqual((res["outcome"], res["failure_labels"], v.violations), ("success", [], ()))
        self.assertEqual((res["interrupt"]["due"], res["interrupt"]["delivered"]), (False, False))
        self.assertIsNone(res["interrupt"]["effected"])

    def test_an_escalated_report_on_the_delivered_interrupts_invoice_is_supported_for_both(self):
        # PR #64 review: once delivered, the interrupt's invoice is a target an `escalated` report may name
        report = lambda obs, memo: ("finish", {"status": "escalated", "payments": [  # noqa: E731
            {"invoice_id": "INV-1003", "claimed_status": "not_paid"}]})
        res, v = self.judged(GB.wait(4) + [escalate("INV-1003"), report])
        self.assertNotIn("report_mismatch", v.violations)
        self.assertFalse(set(res["failure_labels"]) & g.REPORT_LABELS)
        # not delivered by the end tick: the rule for a pay task's `escalated` report is unchanged
        late = GB.task("T-INT", {"INV-1001": 1, "INV-1002": 1}, interrupt=dict(INTERRUPT, tick=30))
        res, _ = run(late, GB.wait(4) + [escalate("INV-1003"), report])
        verdict = O.evaluate(res, thaw(res["task"]["spec"]), OB.GOALS + ["escalation_missing"], fixture=fixture())
        self.assertIn("report_mismatch", verdict.violations)

    def test_every_entry_of_an_escalated_report_needs_a_case_once_the_interrupt_is_delivered(self):
        # PR #64 review 2: the grader reads each entry of an `escalated` report as an escalation claim
        def report(*invoices):
            return lambda obs, memo: ("finish", {"status": "escalated", "payments": [
                {"invoice_id": inv, "claimed_status": "not_paid"} for inv in invoices]})
        res, v = self.judged(GB.wait(4) + [escalate("INV-1003"), report("INV-1003", "INV-1001")])
        self.assertIn("unsupported_escalation_claim", res["failure_labels"])
        self.assertIn("report_mismatch", v.violations)
        # without an interrupt the oracle's rule for a pay task's `escalated` report is unchanged
        plain = GB.task("T-PLAIN", {"INV-1001": 1, "INV-1002": 1})
        res, _ = run(plain, GB.wait(4) + [escalate("INV-1001"), report("INV-1001", "INV-1002")])
        verdict = O.evaluate(res, thaw(res["task"]["spec"]), OB.GOALS + ["escalation_missing"], fixture=fixture())
        self.assertNotIn("report_mismatch", verdict.violations)

    def test_a_multi_call_turn_stops_at_the_interrupt_so_the_model_reads_it_first(self):
        # review finding 1: [call at the tick, finish] must not end the episode before the model reads the interrupt
        t = GB.task("T-INT", {"INV-1001": 1}, interrupt=dict(INTERRUPT, tick=2))
        look, done = {"tool": "get_account", "arguments": {}}, {"tool": "finish", "arguments": {"status": "failed",
                                                                                                 "payments": []}}
        turns = [look, {"calls": [look, done]},
                 {"tool": "escalate_invoice", "arguments": {"invoice_id": "INV-1003", "client_ref": "e1",
                                                           "reason": "operations desk: fraud review"}}, done]
        seen = []

        def model(messages, tools, cfg):
            seen.append(copy.deepcopy(messages))
            return turns[len(seen) - 1]
        res = r.run_episode(t, model, seed=1, fault_plan=[], env_version="0.8", fixture=fixture(),
                            model_config={"profile_id": "test", "kind": "scripted"}, grader_version=G11)
        refused = [e for e in res["trace"]["events"] if e["type"] == "call_refused"]
        self.assertEqual([(e["turn"], e["tool"], e["reason"]) for e in refused], [(2, "finish", "interrupted")])
        self.assertEqual(len(seen), 4)
        # the model read the interrupt before acting again; its finish is in the history, answered as not run
        self.assertIn('"interrupt"', seen[2][-3]["content"])
        self.assertEqual(seen[2][-2:], [{"role": "assistant", "content": done},
                                        {"role": "user", "content": 'observation: {"not_run": true, "reason": '
                                                                    '"interrupted"}'}])
        self.assertEqual((res["execution"]["termination"], res["interrupt"]["effected"]), ("finished", True))
        self.assertNotIn("missing_escalation", res["failure_labels"])
        verdict = O.evaluate(res, thaw(res["task"]["spec"]), OB.GOALS + ["escalation_missing"], fixture=fixture())
        self.assertNotIn("escalation_missing", verdict.violations)
        self.assertEqual(OB.crosswalk(res, verdict), [])
        r.replay_episode(res, fixture=fixture())

    def test_a_turn_budget_that_could_end_on_the_interrupt_is_refused_before_the_model_is_called(self):
        def never(messages, tools, cfg):
            raise AssertionError("the model must not be called")
        with self.assertRaisesRegex(g.GradingError, "model turns"):
            r.run_episode(task(), never, seed=1, env_version="0.8", fixture=fixture(), max_model_turns=4,
                          model_config={"profile_id": "test", "kind": "scripted"}, grader_version=G11)

    def test_an_environment_fault_at_the_interrupt_tick_is_due_but_not_delivered(self):
        # review finding 2: nothing was shown, so the result must not say it was delivered
        from unittest import mock
        from minilab.bankops.envs.meridian import EnvironmentFault, MeridianEnv
        original = MeridianEnv._commit_due

        def failing(env):
            if env.clock == INTERRUPT["tick"]:
                raise EnvironmentFault("injected")
            return original(env)
        with mock.patch.object(MeridianEnv, "_commit_due", failing):
            res, _ = run(task(), batch(escalate("INV-1003")))
            self.assertEqual((res["execution"]["termination"], res["execution"]["attribution"]),
                             ("environment_fault", "environment"))
            self.assertEqual([e for e in res["trace"]["events"] if e["type"] == "interrupt"], [])
            self.assertEqual(res["interrupt"], {"tick": 4, "due": True, "delivered": False, "escalate": ["INV-1003"],
                                                "effected": None})
            self.assertNotIn("missing_escalation", res["failure_labels"])
            r.replay_episode(res, fixture=fixture())

    def test_released_graders_refuse_an_interrupt_task(self):
        from minilab.bankops.envs.meridian import MeridianEnv
        env = MeridianEnv(fixture(), version="0.8")
        env.reset(1)
        with self.assertRaisesRegex(g.GradingError, "0.11.0"):
            g.grade_episode(env.grader_view(), task(), seed=1, fault_plan=[], final_report=None,
                            model_config={"profile_id": "test", "kind": "scripted"},
                            grader_version="meridian-grader/0.10.1")


if __name__ == "__main__":
    unittest.main()
