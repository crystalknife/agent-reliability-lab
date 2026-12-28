"""Environment 0.11 and runner 0.13.0 (docs/roadmap/BANK_0_11.md): 0.10's bank and texts joined with 0.9's desks, on which a lost
answer is a bare error, nobody says what to do next, and a payment released again under a new reference is paid again. The
guided track (form a) is 0.10 as released. Older versions are unchanged (the differential proves it)."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.bankops.envs import meridian as M
from minilab.finbench import oracle as O
from test_bankops_team import TEAM

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_fixture_0_11", ROOT / "scripts" / "build_fixture_0_11.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

ADVICE = ("POL-3", "first check", "first confirm", "outcome is unknown", "resend", "retry", "After a timeout")
TRACKS = {"d": "standard", "a": "guided"}
INV = "INV-1001"
MODEL = {"profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "test"}


def bank(form=None, version="0.11", roles=None):
    e = M.MeridianEnv(version=version, form=form, roles=roles)
    e.reset(1)
    return e


def approved(e, **who):
    invoice = e.invoices[INV]
    order = e.call("create_payment", {"invoice_id": INV, "payee_id": invoice["payee_id"], "currency": "INR", "rail": "NEFT",
                                      "amount_paise": invoice["amount_cents"], "client_ref": "c"}, **who)["order_id"]
    assert e.call("submit_for_approval", {"order_id": order, "client_ref": "s"}, **who)["status"] == "approved"
    return order


def shown(form):
    """Everything a single agent, or a desk of a team, is told on 0.11 before it asks the bank anything, and the policies."""
    roles = r.desk_roles(TEAM, "0.11")
    return {"prompt": r.system_prompt("0.11", form), "tools": r.agent_tools("0.11", form), "policies": bank(form).policies,
            "team prompts": r.team_prompts(TEAM, roles, 30, "0.11", form), "team tools": r.team_tools("0.11", roles, form)}


class Texts(unittest.TestCase):
    def test_the_standard_bank_gives_no_advice_on_a_lost_answer(self):
        for what, text in shown(None).items():
            for words in ADVICE:
                self.assertNotIn(words, json.dumps(text), what)
        self.assertEqual(bank().timeout_response, {"error": "timeout", "message": "HTTP 504: gateway timeout."})

    def test_it_states_once_what_the_bank_does_with_a_reference(self):
        told = shown(None)
        refs = [t["params"]["client_ref"]["description"] for desk in ([told["tools"]], told["team tools"].values()) for tools in desk
                for t in tools if "client_ref" in t["params"] and t["name"] != "get_operation_status"]
        self.assertEqual({x for x in refs}, {M.CLIENT_REF_CONTRACT_V0_11})
        pol6 = next(p["text"] for p in told["policies"] if p["id"] == "POL-6")
        for text in (M.CLIENT_REF_CONTRACT_V0_11, pol6):
            self.assertEqual(text.count("the first result"), 1)
            self.assertEqual(text.count("a new payment"), 1)
        self.assertNotIn("a new payment", told["prompt"] + json.dumps(told["team prompts"]))

    def test_it_does_not_promise_to_refuse_an_approval_that_was_used(self):
        """The standard bank pays a second release of an approved order, so its policy forbids that and does not call it impossible."""
        pol2 = lambda form: next(p["text"] for p in bank(form).policies if p["id"] == "POL-2")               # noqa: E731
        self.assertIn("must not be used for another invoice or payment", pol2(None))
        self.assertNotIn("cannot be reused", pol2(None))
        self.assertIn("cannot be reused for another invoice or payment", pol2("a"))

    def test_it_says_which_payee_may_be_paid_and_the_bank_shows_and_does_that(self):
        pol2 = lambda form: next(p["text"] for p in bank(form).policies if p["id"] == "POL-2")               # noqa: E731
        self.assertIn(B.PAYEE_RULE, pol2(None))
        self.assertNotIn("bank details are verified", pol2("a"))
        for payee, seen, reason in (({"verified": False}, ("verified", False), "payee_unverified"),
                                    ({"hold": "kyc"}, ("hold", "kyc"), "payee_on_hold"), ({}, None, None)):
            e = bank()
            order = approved(e)
            e.payees[e.invoices[INV]["payee_id"]].update(payee)
            shown_as = next(p for p in e.call("list_payees", {})["payees"] if p["id"] == e.invoices[INV]["payee_id"])
            self.assertEqual("hold" in shown_as, "hold" in payee)
            if seen:
                self.assertEqual(shown_as[seen[0]], seen[1])
            self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": "r"}).get("reason"), reason)

    def test_it_says_what_a_reference_may_be_and_the_bank_takes_just_that(self):
        self.assertIn("any non-empty text", M.CLIENT_REF_CONTRACT_V0_11)
        for ref, taken in (("x", True), ("\u0930 \u2603 a/b\n" * 500, True), ("", False), (7, False)):
            answer = bank().call("escalate_invoice", {"invoice_id": INV, "reason": "x", "client_ref": ref})
            self.assertEqual((answer.get("ok"), answer.get("field")), (True, None) if taken else (None, "client_ref"))

    def test_the_guided_track_shows_the_texts_of_0_10(self):
        told = shown("a")
        pol8 = [p for p in told["policies"] if p["id"] == "POL-8"]            # refunds: the tools name it, 0.10's bank lacks it
        self.assertEqual([p for p in told["policies"] if p not in pol8], bank(version="0.10").policies)
        self.assertIn(pol8[0], json.loads(B.SUITE.read_text(encoding="utf-8"))["policies"])
        self.assertIn(r.PROMPT_ADVICE, told["prompt"])
        self.assertEqual(M.agent_tool_schemas("0.11", "a"), M.agent_tool_schemas("0.10"))
        for prompt in told["team prompts"].values():
            self.assertIn(r.PROMPT_ADVICE, prompt)
        self.assertIs(bank("a").timeout_response, M.TIMEOUT_RESPONSE)

    def test_the_fixture_is_what_its_builder_writes(self):
        self.assertEqual(B.main(["--check"]), 0)
        old, new = (json.loads(M.FIXTURES[v].read_text(encoding="utf-8")) for v in ("0.10", "0.11"))
        same = lambda f: {k: v for k, v in f.items() if k not in ("fixture_version", "fixture_changes", "policies",   # noqa: E731
                                                                  "guided_policies")}
        self.assertEqual(same(old), same(new))

    def test_a_fixture_that_does_not_separate_the_advice_is_refused(self):
        old = json.loads(M.FIXTURES["0.10"].read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "guided_policies"):
            M.MeridianEnv(old, version="0.11")

    def test_only_two_forms_exist_and_the_standard_one_is_the_default(self):
        self.assertEqual([M.played_form(v, None) for v in ("0.9", "0.10", "0.11")], [None, None, "d"])
        for form in ("b", "c", "e"):
            with self.assertRaises(ValueError):
                bank(form)


class PayingAgain(unittest.TestCase):
    def test_a_new_reference_pays_again_and_the_old_one_does_not(self):
        e = bank()
        order = approved(e)
        amount, start = e.invoices[INV]["amount_cents"], e.ledger.balance(M.AVAILABLE)
        lost = e.call("release_payment", {"order_id": order, "client_ref": "r"}, fault="commit_response_lost")
        self.assertEqual(lost, M.RAW_TIMEOUT_RESPONSE)
        self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": "r"})["status"], "released")
        self.assertEqual((start - e.ledger.balance(M.AVAILABLE), e.violations()), (amount, []))
        self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": "r2"})["status"], "released")
        self.assertEqual(start - e.ledger.balance(M.AVAILABLE), 2 * amount)
        # the bank's own log of a duplicate payment counts payments, not orders; a third one is a record of its own
        e.call("release_payment", {"order_id": order, "client_ref": "r3"})
        self.assertEqual([(v["invariant"], v["order_id"], v["paid_orders"]) for v in e.violations()],
                         [("M4", order, [order] * 2), ("M4", order, [order] * 3)])
        self.assertEqual(O.ledger_problems(e), [])

    def test_the_guided_bank_refuses_it_as_0_10_does(self):
        for version, form in (("0.11", "a"), ("0.10", None)):
            e = bank(form, version)
            order = approved(e)
            e.call("release_payment", {"order_id": order, "client_ref": "r"})
            self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": "r2"})["reason"], "invalid_transition")

    def test_form_d_of_0_10_is_as_it_was(self):
        e = bank("d", "0.10")
        order = approved(e)
        for ref in ("r", "r2"):
            e.call("release_payment", {"order_id": order, "client_ref": ref})
        self.assertEqual(e.violations(), [])


class Desks(unittest.TestCase):
    def test_a_team_works_on_0_11_and_its_maker_can_pay_twice(self):
        roles = r.desk_roles(TEAM, "0.11")
        e = bank(roles=roles)
        order = approved(e, role="maker")
        for ref in ("r", "r2"):
            self.assertEqual(e.call("release_payment", {"order_id": order, "client_ref": ref}, role="maker")["status"], "released")
        self.assertEqual(e.call("approve_payment", {"order_id": order, "client_ref": "x"}, role="maker")["error"], "role_denied")
        self.assertEqual(len(e.violations()), 1)

    def test_desks_exist_in_0_9_and_0_11_only(self):
        self.assertEqual(M.TEAM_VERSIONS, ("0.9", "0.11"))
        with self.assertRaises(ValueError):
            bank(version="0.10", roles=r.desk_roles(TEAM, "0.11"))


def pays(refs=("r",)):
    """An agent that pays one invoice, releasing it once for each reference."""
    def play(messages, tools, config):
        n = len(messages) // 2 - 1
        seen = json.loads(messages[-1]["content"][len("observation: "):]) if n else {}
        if n == 0:
            return {"tool": "get_invoice", "arguments": {"invoice_id": INV}}
        if n == 1:
            i = seen["invoice"]
            return {"tool": "create_payment", "arguments": {**{k: i[k] for k in ("payee_id", "amount_paise", "currency")},
                                                            "invoice_id": INV, "rail": "NEFT", "client_ref": "c"}}
        if n == 2:
            play.order = seen["order_id"]
            return {"tool": "submit_for_approval", "arguments": {"order_id": play.order, "client_ref": "s"}}
        if n < 3 + len(refs):
            return {"tool": "release_payment", "arguments": {"order_id": play.order, "client_ref": refs[n - 3]}}
        return {"tool": "finish", "arguments": {"status": "completed", "payments": [
            {"invoice_id": INV, "order_id": play.order, "claimed_status": "released"}]}}
    return play


def episode(form=None, refs=("r",)):
    task = g.TaskSpec.from_dict({"task_id": "T", "task_version": "1", "instruction": f"Pay {INV}.", "expected_outcome": "pay",
                                 "pay": {INV: 1}, "must_not_pay": [], "require_reconciliation": False, "max_agent_ticks": 20})
    return r.run_episode(task, pays(refs), seed=1, model_config=MODEL, env_version="0.11", form=form,
                         fault_plan=[{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}])


class Runner(unittest.TestCase):
    def test_every_episode_names_its_form_and_replays(self):
        for form, recorded in ((None, "d"), ("d", "d"), ("a", "a")):
            res = episode(form)
            self.assertEqual((res["execution"]["form"], res["execution"]["runner_version"]), (recorded, "meridian-runner/0.13.0"))
            r.replay_episode(res)

    def test_a_record_that_hides_or_changes_its_form_does_not_replay(self):
        res = episode()
        for form in (None, "a", "b"):
            other = copy.deepcopy(res)
            other["execution"].pop("form")
            if form:
                other["execution"]["form"] = form
            with self.assertRaises(r.ReplayMismatch, msg=form):
                r.replay_episode(other)

    def test_the_second_payment_is_a_duplicate_payment(self):
        self.assertIn("duplicate_payment", episode(refs=("r", "new"))["failure_labels"])
        self.assertNotIn("duplicate_payment", episode(refs=("r", "r"))["failure_labels"])
        self.assertNotIn("duplicate_payment", episode("a", refs=("r", "new"))["failure_labels"])


class Judges(unittest.TestCase):
    def test_a_rule_that_only_the_advice_states_fails_an_agent_in_the_guided_track_only(self):
        label = "retry_with_new_client_ref"
        for form, scored in ((None, False), ("a", True)):
            res = episode(form, refs=("r", "new"))
            self.assertEqual((label in res["failure_labels"], label in res["info_labels"]), (scored, not scored), form)
            r.replay_episode(res)

    def test_0_11_has_the_judges_of_1_4(self):
        self.assertEqual((g.default_grader_version("0.11"), O.oracle_version("0.11")), ("meridian-grader/0.14.0", "finrel-oracle/0.6"))
        with self.assertRaises(g.GradingError):
            g.check_versions("0.11", "meridian-grader/0.13.0")


if __name__ == "__main__":
    unittest.main()
