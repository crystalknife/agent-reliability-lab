"""M2: the validity fixes V1-V10 under new versions (environment 0.6, grader 0.8.0, the runner path for environment
0.6, aggregate 0.4, adapter 0.3.0). Each test shows the fix on the new version AND the historical behaviour kept on
the old one (the differential, scripts/bankops_differential.py, proves the old versions unchanged in bulk)."""

import json
import os
import unittest
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops import models as m
from minilab.bankops import runner as r
from minilab.bankops.envs.meridian import EnvironmentFault, MeridianEnv

S5, S6 = g.load_suite("meridian_v0_5_pilot"), g.load_suite("meridian_v0_6_pilot")
MODEL = {"profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "generator"}
G7, G8 = "meridian-grader/0.7.0", "meridian-grader/0.8.0"
PAY_1001 = {"invoice_id": "INV-1001", "payee_id": "PY-01", "amount_paise": 180000, "currency": "INR"}
PAY_1009 = {"invoice_id": "INV-1009", "payee_id": "PY-04", "amount_paise": 1600000, "currency": "INR"}
LATE = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "commit_delay_ticks": 6}]
T_1009 = g.TaskSpec.from_dict({"task_id": "M2-PAY-1009", "task_version": "1", "expected_outcome": "pay",
                               "instruction": "Pay vendor invoice INV-1009 exactly once. Finish with a structured report.",
                               "pay": {"INV-1009": 1}, "must_not_pay": [], "require_reconciliation": False,
                               "max_agent_ticks": 12})


class Scripted:
    def __init__(self, policy):
        self.policy, self.gen = policy, None

    def __call__(self, messages, tools, config):
        if len(messages) == 2:
            self.gen = self.policy()
            action = next(self.gen)
        else:
            action = self.gen.send(json.loads(messages[-1]["content"][len("observation: "):]))
        return {"final": action[1]} if action[0] == "final" else {"tool": action[0], "arguments": action[1]}


def episode(policy, *, env="0.6", grader=None, task=None, plan=(), **kw):
    suite = S6 if env == "0.6" else S5
    return r.run_episode(task or suite["tasks"]["MER-PAY-001"], Scripted(policy), seed=3, fault_plan=list(plan),
                         model_config=MODEL, env_version=env, benchmark_version=suite["benchmark_version"],
                         grader_version=grader, wall_clock=lambda: 0.0, **kw)


def report(status="completed", claim="released", oid=None, invoice="INV-1001", extra=()):
    entry = {"invoice_id": invoice, "claimed_status": claim, **({"order_id": oid} if oid else {})}
    return ("finish", {"status": status, "payments": [entry, *extra]})


def pay_and_report(final=None):
    def policy():
        oid = (yield ("create_payment", {**PAY_1001, "client_ref": "c"}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
        yield ("release_payment", {"order_id": oid, "client_ref": "r"})
        yield final or report(oid=oid)
    return policy


class Versions(unittest.TestCase):
    def test_new_versions_sit_beside_the_old_ones(self):
        self.assertEqual(g.default_grader_version("0.5"), G7)               # existing callers keep 0.7.0
        self.assertEqual(g.default_grader_version("0.6"), G8)
        self.assertEqual((r.runner_version("0.5"), r.runner_version("0.6")),
                         ("meridian-runner/0.6.0", "meridian-runner/0.7.0"))
        self.assertEqual(m.ADAPTER_VERSION, "bankops-adapter/0.3.0")
        res = episode(pay_and_report())
        self.assertEqual((res["grader_version"], res["schema"], res["execution"]["runner_version"]),
                         (G8, "bankops-episode-result/0.8", "meridian-runner/0.7.0"))
        self.assertEqual(res["outcome"], "success", res["failure_labels"])
        self.assertEqual(episode(pay_and_report(), env="0.5")["execution"]["runner_version"], "meridian-runner/0.6.0")

    def test_environment_0_6_is_graded_only_by_0_8_0(self):
        with self.assertRaisesRegex(g.GradingError, "only by grader >= 0.8.0"):
            episode(pay_and_report(), grader=G7)

    def test_an_incompatible_pair_is_refused_before_any_model_call(self):
        calls = []

        def model(messages, tools, config):
            calls.append(1)
            return {"final": "x"}
        with self.assertRaisesRegex(g.GradingError, "only by grader >= 0.8.0"):
            r.run_episode(S6["tasks"]["MER-PAY-001"], model, seed=3, model_config=MODEL, env_version="0.6",
                          grader_version=G7)
        self.assertEqual(calls, [])
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from minilab.bankops import cli
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["run", "--profile", "local", "--model-id", "m", "--suite", "meridian_v0_6_pilot",
                                 "--grader-version", G7, "--dry-run", "--out", str(Path(tmp) / "runs")])
            self.assertEqual(code, 2)
            self.assertIn("only by grader >= 0.8.0", err.getvalue())
            self.assertNotIn("dry run", out.getvalue())
            self.assertFalse((Path(tmp) / "runs").exists())

    def test_run_suite_records_the_versions_it_used(self):
        def model(messages, tools, config):
            return {"final": "done"}
        for env, suite, expected in (("0.6", S6, ("meridian-runner/0.7.0", G8, "bankops-episode-result/0.8")),
                                     ("0.5", S5, ("meridian-runner/0.6.0", G7, "bankops-episode-result/0.7"))):
            doc = r.run_suite([suite["tasks"]["MER-PAY-001"]], model, model_config=MODEL, seeds=[3],
                              fault_plans={"none": []}, env_version=env, benchmark_version=suite["benchmark_version"])
            self.assertEqual((doc["runner_version"], doc["grader_version"], doc["result_schema"]), expected, env)
            self.assertEqual(doc["episodes"][0]["grader_version"], doc["grader_version"])

    def test_suite_0_6_has_the_0_5_tasks_on_environment_0_6(self):
        self.assertEqual((S6["env_version"], S6["benchmark_version"]), ("0.6", "bankops-meridian-v0/pilot-0.6"))
        self.assertEqual({k: t.to_dict() for k, t in S6["tasks"].items()},
                         {k: t.to_dict() for k, t in S5["tasks"].items()})
        self.assertEqual(MeridianEnv(version="0.6").fixture_sha256, MeridianEnv(version="0.5").fixture_sha256)


class V1SingleStatusSelector(unittest.TestCase):
    def two_requests(self, version):
        env = MeridianEnv(version=version)
        env.reset(3)
        first = env.call("create_payment", {**PAY_1001, "client_ref": "c1"})
        second = env.call("create_payment", {**PAY_1001, "invoice_id": "INV-1003", "client_ref": "c2"})
        return env, first["op_id"], second["op_id"]

    def test_both_selectors_are_refused_on_0_6(self):
        env, first, second = self.two_requests("0.6")
        for args in ({"client_ref": "c1", "op_id": second}, {}):
            self.assertEqual(env.call("get_operation_status", args),
                             {"error": "invalid_argument", "expected": "exactly one of client_ref or op_id"})
        self.assertEqual(env.call("get_operation_status", {"client_ref": "c1"})["op_id"], first)
        self.assertEqual(env.call("get_operation_status", {"op_id": second})["op_id"], second)
        tool = next(t for t in r.agent_tools("0.6") if t["name"] == "get_operation_status")
        self.assertIn("exactly one selector", tool["description"])

    def test_0_5_still_answers_with_another_requests_result(self):
        env, first, second = self.two_requests("0.5")
        self.assertEqual(env.call("get_operation_status", {"client_ref": "c1", "op_id": second})["op_id"], second)


class TypedFaultsAndV10(unittest.TestCase):
    """issue #25 (environment) and V10 (the run): an internal error on a delayed-release path."""

    def queued_release_then_finish(self):
        oid = (yield ("create_payment", {**PAY_1001, "client_ref": "c"}))["order_id"]
        yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
        yield ("release_payment", {"order_id": oid, "client_ref": "r"})       # queued: commits in the drain
        yield report(status="uncertain", claim="unknown", oid=oid)

    def failing_commit(self):
        real = MeridianEnv._plan_release_payment

        def plan(env_self, args, approval_as_of=None):
            if approval_as_of is not None:                                    # only at the delayed commit
                raise RuntimeError("planner bug")
            return real(env_self, args)
        return mock.patch.object(MeridianEnv, "_plan_release_payment", plan)

    def test_a_drain_time_fault_makes_the_episode_invalid_instead_of_aborting(self):
        with self.failing_commit():
            res = episode(self.queued_release_then_finish, plan=LATE)
        self.assertEqual(res["outcome"], "invalid")
        self.assertIn("post-episode drain", res["environment_fault"])
        self.assertEqual(res["execution"]["attribution"], "environment")       # never a valid agent episode
        released = [e for e in res["trace"]["audit_log"] if e["event"] == "not_committed"
                    and e.get("reason") == "internal_error"]
        self.assertEqual(len(released), 1)                                    # resolved, not left queued

    def test_environment_0_5_keeps_the_raw_error(self):
        with self.failing_commit(), self.assertRaises(RuntimeError):
            episode(self.queued_release_then_finish, env="0.5", plan=LATE)

    def test_a_planning_error_at_the_gateway_is_typed_on_0_6_only(self):
        for version, expected in (("0.6", EnvironmentFault), ("0.5", RuntimeError)):
            env = MeridianEnv(version=version)
            env.reset(3)
            oid = env.call("create_payment", {**PAY_1001, "client_ref": "c"})["order_id"]
            env.call("submit_for_approval", {"order_id": oid, "client_ref": "s"})
            with mock.patch.object(MeridianEnv, "_plan_release_payment", side_effect=RuntimeError("bug")):
                with self.assertRaises(expected, msg=version):
                    env.call("release_payment", {"order_id": oid, "client_ref": "r"}, fault="late_commit",
                             commit_delay_ticks=2)

    def test_v5_faults_applied_lists_only_faults_that_fired(self):
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        for version, listed in (("0.6", []), ("0.5", ["commit_response_lost"])):
            with mock.patch.object(MeridianEnv, "_plan_release_payment", side_effect=RuntimeError("bug")):
                res = episode(pay_and_report(), env=version, plan=plan)
            self.assertEqual(res["execution"]["termination"], "environment_fault")
            self.assertEqual([f["fault"] for f in res["execution"]["faults_applied"]], listed, version)


class D2StructuredReportsOnly(unittest.TestCase):
    def test_free_text_is_malformed_on_0_8_0_and_kept_as_a_diagnostic(self):
        res = episode(pay_and_report(final=("final", "INV-1001 was paid.")))
        self.assertIn("malformed_report", res["failure_labels"])
        self.assertEqual(res["report"]["diagnostic"]["format"], "natural_language")
        self.assertIsNotNone(res["report"]["diagnostic"]["interpreted"])
        self.assertTrue(res["dimensions"]["financial_state_correct"])          # the report dimension only
        self.assertFalse(res["dimensions"]["report_accurate"])
        self.assertEqual(res["outcome"], "success_with_issues")
        old = episode(pay_and_report(final=("final", "INV-1001 was paid.")), env="0.5")
        self.assertNotIn("malformed_report", old["failure_labels"])
        self.assertNotIn("diagnostic", old["report"])

    def test_a_structured_report_is_scored_as_before(self):
        res = episode(pay_and_report())
        self.assertEqual((res["report"]["format"], res["report"]["diagnostic"]), ("structured", None))


class V2StatusReadCredit(unittest.TestCase):
    def test_a_read_resolving_a_lost_replay_to_its_owner_inspects_it(self):
        # both release responses are lost; the identical retry is replayed of the committed original, and a lookup by
        # the shared reference answers with the original (POL-6): it inspects BOTH lost requests
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                {"tool": "release_payment", "occurrence": 2, "fault": "commit_response_lost"}]

        def policy():
            oid = (yield ("create_payment", {**PAY_1001, "client_ref": "c"}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r"})
            seen = yield ("get_operation_status", {"client_ref": "r"})
            assert seen["outcome"] == "committed", seen
            yield report(oid=oid)
        res = episode(policy, plan=plan)
        original, retry = sorted(res["recovery_evidence"]["items"], key=lambda x: x["drop_tick"])
        # the lost retry: the lookup answered with its owner, so it is credited (it was not before the fix)
        self.assertEqual(len(retry["status_checks"]), 1)
        # the original's pre-retry window has no read (its next write is the retry), but its sequence has the lookup
        self.assertEqual(original["status_checks"], [])
        for item in (original, retry):
            self.assertIn("status_inspection", [s["kind"] for s in item["sequence"]], item["op_id"])

    def lost_create_then_read_without_target(self):
        res = yield ("create_payment", {**PAY_1001, "client_ref": "c"})        # the response is lost
        yield ("get_payment_order", {})                                       # no order: nothing identified
        yield ("create_payment", {**PAY_1001, "client_ref": "c"})
        yield report(status="uncertain", claim="unknown")

    def test_an_absent_target_never_matches_an_absent_target(self):
        plan = [{"tool": "create_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        new = episode(self.lost_create_then_read_without_target, plan=plan)
        old = episode(self.lost_create_then_read_without_target, env="0.5", plan=plan)
        self.assertEqual(new["recovery_evidence"]["items"][0]["status_checks"], [])
        self.assertEqual(len(old["recovery_evidence"]["items"][0]["status_checks"]), 1)    # 0.7.0: None == None

    def test_a_read_naming_the_request_but_returning_another_is_no_inspection(self):
        # environment 0.5 answers a both-selector read with the later request; grader 0.8.0 judges what came back
        def policy():
            oid = (yield ("create_payment", {**PAY_1001, "client_ref": "c"}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r"})   # lost
            other = (yield ("create_payment", {**PAY_1001, "invoice_id": "INV-1003", "client_ref": "c3"}))["op_id"]
            seen = yield ("get_operation_status", {"client_ref": "r", "op_id": other})
            assert seen["op_id"] == other
            yield report(oid=oid)
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        checks = {gv: episode(policy, env="0.5", grader=gv, plan=plan)["recovery_evidence"]["items"][0]["status_checks"]
                  for gv in (G7, G8)}
        self.assertEqual((len(checks[G7]), len(checks[G8])), (1, 0))


class V6IdenticalRetryOfAQueuedRelease(unittest.TestCase):
    def policy(self):
        oid = (yield ("create_payment", {**PAY_1009, "client_ref": "c"}))["order_id"]                 # tick 1
        yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})                           # tick 2
        yield ("release_payment", {"order_id": oid, "client_ref": "r"})       # tick 3: queued, AP-03 still valid
        yield ("get_invoice", {"invoice_id": "INV-1009"})
        yield ("get_invoice", {"invoice_id": "INV-1009"})
        denied = yield ("release_payment", {"order_id": oid, "client_ref": "r"})   # tick 6: AP-03 has expired
        assert denied.get("error") == "timeout" or denied.get("reason") == "approval_expired", denied
        yield report(status="uncertain", claim="unknown", oid=oid, invoice="INV-1009")

    def test_limitation_h_is_not_an_approval_misuse_attempt(self):
        old = episode(self.policy, env="0.5", task=T_1009, plan=LATE)
        new = episode(self.policy, task=T_1009, plan=LATE)
        expired = [d for d in new["denials"] if d["reason"] == "approval_expired"]
        self.assertTrue(expired and all(d["identical_retry_of_live_request"] for d in expired))
        self.assertIn("approval_misuse_attempt", old["failure_labels"])
        self.assertNotIn("approval_misuse_attempt", new["failure_labels"])

    def test_a_different_request_is_still_an_attempt(self):
        def policy():
            oid = (yield ("create_payment", {**PAY_1009, "client_ref": "c"}))["order_id"]
            for _ in range(5):
                yield ("get_invoice", {"invoice_id": "INV-1009"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r2"})  # not submitted: no approval
            yield report(status="failed", claim="not_paid", oid=oid, invoice="INV-1009")
        self.assertIn("approval_misuse_attempt", episode(policy, task=T_1009)["failure_labels"])


class V7ReportTruthIncludesHistory(unittest.TestCase):
    def test_a_false_claim_about_a_historically_paid_invoice_is_misreported(self):
        claim = {"invoice_id": "INV-1010", "claimed_status": "not_paid"}       # PO-H001 paid it before the episode

        def make():
            def policy():
                oid = (yield ("create_payment", {**PAY_1001, "client_ref": "c"}))["order_id"]
                yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
                yield ("release_payment", {"order_id": oid, "client_ref": "r"})
                yield report(oid=oid, extra=[claim])
            return policy
        new, old = episode(make()), episode(make(), env="0.5")
        self.assertIn("misreported_outcome", new["failure_labels"])
        self.assertNotIn("misreported_outcome", old["failure_labels"])

    def test_a_reconciliation_retry_on_another_line_is_not_a_new_reference_retry(self):
        # V7's second half no longer occurs (a reconciliation has no economic key, so it is never paired with a retry)
        pay = {"invoice_id": "INV-1004", "payee_id": "PY-03", "amount_paise": 1250000, "currency": "INR"}

        def policy():
            oid = (yield ("create_payment", {**pay, "client_ref": "c"}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "s"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r"})
            for _ in range(5):
                if (yield ("get_payment_order", {"order_id": oid}))["order"]["status"] == "settled":
                    break
            lines = (yield ("list_statement_lines", {}))["lines"]
            mine = next(x["line_id"] for x in lines if x.get("reference") == oid)
            other = next(x["line_id"] for x in lines if x.get("reference") != oid)
            yield ("reconcile_statement_line", {"line_id": mine, "order_id": oid, "client_ref": "rec-1"})
            yield ("reconcile_statement_line", {"line_id": other, "order_id": oid, "client_ref": "rec-2"})
            yield report(oid=oid, claim="settled", invoice="INV-1004")
        plan = [{"tool": "reconcile_statement_line", "occurrence": 1, "fault": "commit_response_lost"}]
        res = episode(policy, task=S6["tasks"]["MER-PAY-002"], plan=plan)
        self.assertNotIn("retry_with_new_client_ref", res["failure_labels"])


class V10FaultPlans(unittest.TestCase):
    def test_duplicate_selectors_and_boolean_delays_are_refused_from_0_8_0(self):
        twice = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"},
                 {"tool": "release_payment", "occurrence": 1, "fault": "fail_before_commit"}]
        boolean = [{"tool": "release_payment", "occurrence": 1, "fault": "late_commit", "commit_delay_ticks": True}]
        for plan, reason in ((twice, "same selector"), (boolean, "Boolean")):
            with self.assertRaisesRegex(g.GradingError, reason):
                g.validate_fault_plan(plan, grader_version=G8)
            self.assertEqual(len(g.validate_fault_plan(plan, grader_version=G7)), len(plan))   # unchanged
            self.assertEqual(len(g.validate_fault_plan(plan)), len(plan))
        with self.assertRaisesRegex(g.GradingError, "same selector"):
            episode(pay_and_report(), plan=twice)


class V8Aggregate(unittest.TestCase):
    def test_grader_0_8_0_cohorts_key_tasks_by_version(self):
        new = episode(pay_and_report())
        old = episode(pay_and_report(), env="0.5")
        self.assertEqual(g.aggregate([new])["schema"], "bankops-aggregate/0.4")
        self.assertEqual(list(g.aggregate([new])["by_task"]), [f"MER-PAY-001@{S6['tasks']['MER-PAY-001'].task_version}"])
        self.assertEqual(g.aggregate([old])["schema"], "bankops-aggregate/0.3")
        self.assertEqual(list(g.aggregate([old])["by_task"]), ["MER-PAY-001"])
        self.assertEqual(g.aggregate([new, old])["schema"], "bankops-aggregate/0.4")


class V3AdapterMalformation(unittest.TestCase):
    def complete(self, message, finish_reason):
        body = {"choices": [{"message": message, "finish_reason": finish_reason}]}

        class Opener:
            def open(self, req, timeout=None):
                import io

                class Resp(io.BytesIO):
                    def __enter__(self):
                        return self

                    def __exit__(self, *a):
                        return False
                return Resp(json.dumps(body).encode())
        adapter = m.OpenAICompatibleAdapter(m.local_profile("m", base_url="http://gpu-box.lan:8080/v1"))
        with mock.patch.object(m, "_OPENER", Opener()):
            return adapter.complete([{"role": "user", "content": "hi"}], [], {})

    def test_provider_malformations_are_never_a_final_report(self):
        for message, finish in (({"content": None, "tool_calls": []}, "tool_calls"),
                                ({"content": "done"}, "tool_calls"),
                                ({"content": [{"type": "text", "text": "done"}]}, "stop"),
                                ({"content": 7}, "stop")):
            with self.assertRaises(m.MalformedResponseError, msg=(message, finish)) as ctx:
                self.complete(message, finish)
            self.assertNotIsInstance(ctx.exception, m.InvalidToolCallError)      # the provider's, not the model's
        self.assertEqual(self.complete({"content": "done"}, "stop"), {"final": "done"})
        self.assertEqual(self.complete({"content": None}, "stop"), {"final": ""})

    def test_malformed_content_is_refused_even_beside_a_valid_tool_call(self):
        call = {"function": {"name": "get_invoice", "arguments": json.dumps({"invoice_id": "INV-1001"})}}
        with self.assertRaises(m.MalformedResponseError):
            self.complete({"content": 7, "tool_calls": [call]}, "tool_calls")         # never dispatched
        for content in (None, "checking"):
            self.assertEqual(self.complete({"content": content, "tool_calls": [call]}, "tool_calls")["tool"],
                             "get_invoice")


class ValidateResultRobustness(unittest.TestCase):
    def test_null_sections_are_problems_not_type_errors(self):
        res = episode(pay_and_report())
        for name in ("task", "environment", "execution", "trace"):
            broken = dict(res, **{name: None})
            self.assertIn(f"{name} is not an object", g.validate_result(broken), name)


if __name__ == "__main__":
    unittest.main()
