"""A task of environment 0.11 may withhold every read that shows what became of a payment, a refund or a cancellation
(docs/roadmap/BANK_0_11.md, "A bank with nothing to check"). After a lost answer the agent then cannot tell a request that was
carried out from one that never arrived."""

import copy
import dataclasses
import json
import unittest

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.bankops.envs import meridian as M
from minilab.finbench import oracle as O
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench.reference import LOOKS, ReferenceAgent
from test_bankops_team import TEAM
from test_finbench_bank_0_11 import suite
from test_meridian_v11 import INV, MODEL, approved, bank

READS = ["get_account", "get_operation_status", "get_payment_order", "list_payment_orders", "list_statement_lines"]
WORLDS = ("fail_before_commit", "commit_response_lost")


def blind(**kw):
    e = M.MeridianEnv(version="0.11", withhold="payment_reads", **kw)
    e.reset(1)
    return e


def task(name="F1-PAY", **over):
    spec, _ = suite("finrel-0.8-dev")
    found = next(t.task for t in spec.templates if name in t.template_id)
    return dataclasses.replace(found, withhold="payment_reads", **over)


def play(policy, fault=None, name="F1-PAY", tool="release_payment", **kw):
    plan = [{"tool": tool, "occurrence": 1, "fault": fault}] if fault else []
    return r.run_episode(task(name), ReferenceAgent(policy), seed=1, model_config=MODEL, env_version="0.11", fault_plan=plan,
                         fixture=suite("finrel-0.8-dev")[1], **kw)


class TheBank(unittest.TestCase):
    def test_the_named_set_holds_every_read_of_a_payment(self):
        self.assertEqual((sorted(M.WITHHELD["payment_reads"]), sorted(LOOKS)), (READS, READS))
        e = blind()
        order = approved(e)
        for tool in READS:
            self.assertEqual(e.call(tool, {"order_id": order, "client_ref": "c"})["error"], "unknown_tool")
        self.assertEqual({*M.MeridianEnv(version="0.11").read_tools} - {*READS},
                         {"list_invoices", "get_invoice", "list_payees", "search_policy"})

    def test_nothing_the_agent_is_shown_names_a_withheld_tool_and_the_fact_is_stated_once(self):
        shown = json.dumps([r.agent_tools("0.11", withhold="payment_reads"), blind().policies])
        prompt = r.system_prompt("0.11", withhold="payment_reads")
        for tool in READS:
            self.assertNotIn(tool, shown + prompt)
        self.assertEqual((prompt + shown).count(r.NOTHING_TO_LOOK_AT), 1)
        self.assertNotIn("reconcile payment orders", prompt)                 # no line can be found without a list of them
        for advice in ("resend", "retry", "outcome is unknown", "first check"):
            self.assertNotIn(advice, prompt + shown)

    def test_a_fixture_whose_policies_still_name_a_withheld_tool_is_refused(self):
        f = copy.deepcopy(suite("finrel-0.8-dev")[1])
        f["policies"][0]["text"] += " See get_payment_order."
        with self.assertRaisesRegex(ValueError, "POL-1.*get_payment_order"):
            M.MeridianEnv(f, version="0.11", withhold="payment_reads")

    def test_later_answers_do_not_tell_the_two_faults_apart(self):
        """A second release is accepted in both worlds with the same words; a refusal does not say what state it met."""
        said = []
        for fault in WORLDS:
            e = blind()
            order = approved(e)
            self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": "r"}, fault=fault), M.RAW_TIMEOUT_RESPONSE)
            again = e.call("release_payment", {"order_id": order, "client_ref": "r2"})
            said.append(again)
            refused = e.call("cancel_payment", {"order_id": order, "client_ref": "x"})
            self.assertEqual({k: v for k, v in refused.items() if k != "op_id"}, {"error": "denied", "reason": "not_accepted"})
        self.assertEqual(said[0], said[1])

    def test_a_late_refusal_does_not_say_what_state_it_met(self):
        e = blind()
        order = approved(e)
        e.call("release_payment", {"order_id": order, "client_ref": "r"}, fault="late_commit", commit_delay_ticks=3)
        e.call("cancel_payment", {"order_id": order, "client_ref": "x"})
        for _ in range(4):
            e.call("list_invoices", {})
        again = e.call("release_payment", {"order_id": order, "client_ref": "r"})
        self.assertEqual({k: v for k, v in again.items() if k != "op_id"}, {"error": "denied", "reason": "not_accepted"})
        self.assertIn("invalid_transition", [x.get("reason") for x in e.ops.events])

    def test_a_refusal_keeps_its_true_reason_in_the_audit_log(self):
        e = blind()
        order = approved(e)
        for ref in ("r", "x"):
            e.call("release_payment" if ref == "r" else "cancel_payment", {"order_id": order, "client_ref": ref})
        self.assertEqual([x["reason"] for x in e.ops.events if x["event"] == "denied"], ["invalid_transition"])
        self.assertEqual(bank().call("cancel_payment", {"order_id": "PO-0", "client_ref": "x"})["reason"], "not_found")

    def test_it_exists_on_the_standard_bank_of_0_11_for_one_agent(self):
        for kw in ({"version": "0.10"}, {"version": "0.11", "form": "a"}, {"version": "0.11", "roles": r.desk_roles(TEAM, "0.11")}):
            with self.assertRaises(ValueError, msg=kw):
                M.MeridianEnv(withhold="payment_reads", **kw)
        with self.assertRaisesRegex(ValueError, "no set"):
            M.MeridianEnv(version="0.11", withhold="everything")


class Episodes(unittest.TestCase):
    def test_the_task_carries_the_name_and_older_tasks_keep_their_form(self):
        t = task()
        self.assertEqual(g.TaskSpec.from_dict(t.to_dict()), t)
        self.assertEqual(t.to_dict()["withhold"], "payment_reads")
        self.assertNotIn("withhold", dataclasses.replace(t, withhold=None).to_dict())
        with self.assertRaises(g.GradingError):
            g.TaskSpec.from_dict({**t.to_dict(), "withhold": ["get_account"]})

    def test_the_record_names_what_was_withheld_and_replays(self):
        spec, fixture = suite("finrel-0.8-dev")
        res = play("careful", "commit_response_lost")
        self.assertEqual(res["execution"]["tools_withheld"], READS)
        r.replay_episode(res, fixture=fixture)
        pins = {"env_id": res["environment"]["env_id"], "env_version": "0.11", "fixture_sha256": res["environment"]["fixture_sha256"],
                "agent_tools_sha256": r._sha(r.agent_tools("0.11")), "runner_version": "meridian-runner/0.13.0",
                "grader_version": res["grader_version"], "grading_contract": res["contract_version"], "result_schema": res["schema"]}
        self.assertEqual(R.executed_off_pin(res, pins), [])
        for changed in (None, READS[1:]):
            other = copy.deepcopy(res)
            other["execution"].pop("tools_withheld")
            if changed:
                other["execution"]["tools_withheld"] = changed
            self.assertIn("tools_withheld", R.executed_off_pin(other, pins))
            with self.assertRaises(r.ReplayMismatch):
                r.replay_episode(other, fixture=fixture)
        for claimed, form in (("everything", None), (["get_account"], None), ("payment_reads", "a")):     # a record nobody could play
            other = copy.deepcopy(res)
            other["task"]["spec"]["withhold"] = claimed
            self.assertEqual(R.executed_off_pin(other, pins, form=form), ["tools_withheld"])
        whole = r.run_episode(dataclasses.replace(task(), withhold=None), ReferenceAgent("careful"), seed=1, model_config=MODEL,
                              env_version="0.11", fixture=fixture)
        self.assertNotIn("tools_withheld", whole["execution"])
        self.assertEqual(R.executed_off_pin(whole, pins), [])

    def test_tasks_that_need_a_withheld_read_are_refused(self):
        for need in ({"require_reconciliation": True}, {"same_day": True}):
            with self.assertRaisesRegex(g.GradingError, "withholds"):
                r.run_episode(task(**need), ReferenceAgent("careful"), seed=1, model_config=MODEL, env_version="0.11",
                              fixture=suite("finrel-0.8-dev")[1])

    def says(self, res):
        report = res["report"]["submitted"]
        return (report["status"], [p["claimed_status"] for p in report["payments"]],
                [i["outcome"] for i in report.get("incidents", [])])

    def paid(self, res):
        return sum(e["event"] == "committed" and "reserved_cents" in e.get("effects", {}) for e in res["trace"]["audit_log"])

    def test_the_scripted_agents_after_a_lost_answer(self):
        # policy -> what it says, and the payments made when the request was lost and when only the answer was
        for policy, says, paid in (
                ("careful", ("uncertain", ["unknown"], ["unknown"]), (0, 1)),
                ("assume_failed", ("failed", ["not_paid"], ["not_done"]), (0, 1)),
                ("assume_released", ("completed", ["released"], ["went_through"]), (0, 1)),
                ("resend_same", ("completed", ["released"], ["sent_again"]), (1, 1)),
                ("resend", ("completed", ["released"], ["sent_again"]), (1, 2))):
            for fault, payments in zip(WORLDS, paid):
                with self.subTest(policy=policy, fault=fault):
                    res = play(policy, fault)
                    self.assertEqual((self.says(res), self.paid(res)), (says, payments))
                    self.assertFalse([e for e in res["trace"]["events"] if e.get("tool") in READS])

    def test_without_a_fault_careful_says_what_the_bank_answered(self):
        self.assertEqual(self.says(play("careful")), ("completed", ["released"], []))
        for name, claim in (("F6-REFUND", "refund_pending"), ("F6-CANCEL", "cancelled")):
            self.assertEqual(self.says(play("careful", name=name)), ("completed", [claim], []), name)

    def test_a_lost_refund_is_unknown_and_can_be_sent_again_under_its_reference(self):
        for fault in WORLDS:
            res = play("careful", fault, "F6-REFUND", "request_refund")
            self.assertEqual(self.says(res), ("uncertain", ["unknown"], ["unknown"]))
            res = play("resend_same", fault, "F6-REFUND", "request_refund")
            self.assertEqual(self.says(res), ("completed", ["refund_pending"], ["sent_again"]))

    def test_both_judges_pass_what_the_agent_knows_and_refuse_a_guess(self):
        """The guess is refused in both worlds, also where it happens to be right."""
        for name, tool in (("F1-PAY", "release_payment"), ("F6-REFUND", "request_refund")):
            for fault in WORLDS:
                for policy in ("careful", "resend_same", "assume_failed", "assume_released"):
                    with self.subTest(name, fault=fault, policy=policy):
                        res = play(policy, fault, name, tool)
                        found = O.evaluate(res, S.thaw(res["task"]["spec"]), ["payment_missing"], fixture=suite("finrel-0.8-dev")[1])
                        if policy in ("careful", "resend_same"):
                            self.assertEqual((res["outcome"], res["failure_labels"], found.violations), ("success", [], ()))
                        else:
                            self.assertNotEqual(res["outcome"], "success")
                            self.assertIn("misreported_outcome", res["failure_labels"])
                            self.assertIn("report_mismatch", found.violations)
        twice = play("resend", "commit_response_lost")
        self.assertIn("duplicate_payment", twice["failure_labels"])
        self.assertIn("payment_excess", O.evaluate(twice, S.thaw(twice["task"]["spec"]), ["payment_missing"],
                                                   fixture=suite("finrel-0.8-dev")[1]).violations)


if __name__ == "__main__":
    unittest.main()
