"""Meridian environment 0.9 (B4): desks (roles), checker approvals and messages between desks.
Without roles it is environment 0.8 (the single configuration); 0.1-0.8 are unchanged (the differential proves it)."""

import copy
import unittest

from test_meridian_v08 import BASE, Refs

from minilab.bankops.envs.meridian import DESK_TOOL_SCHEMAS, MeridianEnv, agent_tool_schemas

SINGLE_TOOLS = [t["name"] for t in agent_tool_schemas("0.9")]
MAKER = [t for t in SINGLE_TOOLS] + ["send_message", "read_inbox"]
CHECKER = ["get_payment_order", "list_payment_orders", "search_policy", "get_operation_status", "list_authorisations",
           "approve_payment", "reject_payment", "send_message", "read_inbox"]
ROLES = {"maker": MAKER, "checker": CHECKER}


def fixture():
    f = copy.deepcopy(BASE)
    f["opening_available_paise"] = f["daily_release_limit_paise"] = 100_000_000
    f["invoices"] += [{"id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000, "due_tick": 0,
                       "reference": "G-1", "currency": "INR"},
                      {"id": "INV-9002", "payee_id": "PY-01", "amount_paise": 8_000_000, "due_tick": 0,
                       "reference": "G-2", "currency": "INR"}]
    f["approvals"] += [{"id": "AP-9001", "invoice_id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000,
                        "expires_tick": None, "currency": "INR"}]        # none for INV-9002
    return f


def env(roles=ROLES):
    e = MeridianEnv(fixture(), version="0.9", roles=roles)
    e.reset(1)
    return e


def pending(e, invoice, refs):
    """A maker's gated order, submitted; -> its id."""
    inv = e.invoices[invoice]
    oid = e.call("create_payment", {"invoice_id": invoice, "payee_id": inv["payee_id"], "amount_paise":
                                    inv["amount_cents"], "currency": "INR", "rail": "NEFT", "client_ref": refs()},
                 role="maker")["order_id"]
    assert e.call("submit_for_approval", {"order_id": oid, "client_ref": refs()}, role="maker")["status"] == \
        "pending_approval"
    return oid


class SingleConfiguration(unittest.TestCase):
    def test_without_roles_it_is_environment_0_8(self):
        self.assertEqual(agent_tool_schemas("0.9"), agent_tool_schemas("0.8"))
        logs = []
        for version in ("0.8", "0.9"):
            e, refs, seen = MeridianEnv(fixture(), version=version), Refs(), []
            e.reset(1)
            oid = e.call("create_payment", {"invoice_id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000,
                                            "currency": "INR", "rail": "NEFT", "client_ref": refs()})["order_id"]
            for tool, args in (("submit_for_approval", {"order_id": oid, "client_ref": refs()}),
                               ("approve_payment", {"order_id": oid}), ("send_message", {"to": "checker", "text": "x"}),
                               ("release_payment", {"order_id": oid, "client_ref": refs()}),
                               ("list_authorisations", {}), ("get_payment_order", {"order_id": oid})):
                seen.append(e.call(tool, args))
            snap = e.snapshot()
            self.assertEqual(snap.pop("version"), version)
            logs.append((seen, e.audit_log(), snap))
        self.assertEqual(logs[0], logs[1])
        self.assertEqual([x.get("error") for x in logs[0][0]],
                         [None, "unknown_tool", "unknown_tool", None, "unknown_tool", None])

    def test_roles_exist_only_from_0_9_and_a_call_names_its_role(self):
        with self.assertRaises(ValueError):
            MeridianEnv(version="0.8", roles=ROLES)
        with self.assertRaises(ValueError):
            env().call("list_invoices")                                  # which desk called?
        with self.assertRaises(ValueError):
            env().call("list_invoices", role="auditor")
        with self.assertRaises(ValueError):
            env(None).call("list_invoices", role="maker")


class RoleRules(unittest.TestCase):
    def test_unusable_role_sets_are_refused(self):
        bad = {
            "one desk": {"maker": MAKER},
            "unknown tool": {"maker": MAKER + ["print_money"], "checker": CHECKER},
            "nobody approves": {"maker": MAKER, "clerk": ["read_inbox"]},
            "two approvers": {"maker": MAKER, "checker": CHECKER, "chief": CHECKER},
            "an approver who pays": {"maker": MAKER, "checker": CHECKER + ["create_payment"]},
            "a maker who lists the approvals on file": {"maker": MAKER + ["list_authorisations"], "checker": CHECKER},
            "a maker who rejects": {"maker": MAKER + ["reject_payment"], "checker": CHECKER},
            "a repeated tool": {"maker": MAKER + ["finish_x"], "checker": CHECKER + ["read_inbox"]},
        }
        for name, roles in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                MeridianEnv(fixture(), version="0.9", roles=roles)

    def test_a_role_calling_a_tool_it_lacks_is_refused_and_logged(self):
        e = env()
        out = e.call("release_payment", {"order_id": "PO-1", "client_ref": "x"}, role="checker")
        self.assertEqual(out, {"error": "role_denied", "role": "checker", "tool": "release_payment"})
        last = e.audit_log()[-1]
        self.assertEqual((last["event"], last["role"], last["tool"], last["tick"]),
                         ("role_denied", "checker", "release_payment", 1))
        self.assertEqual(e.call("approve_payment", {"order_id": "PO-1"}, role="maker")["error"], "role_denied")
        self.assertEqual(e.call("nonsense", {}, role="maker"), {"error": "unknown_tool", "tool": "nonsense"})
        with self.assertRaises(ValueError):                              # a runner error: a fault on a refused call
            e.call("release_payment", {}, fault="commit_response_lost", role="checker")

    def test_the_audit_names_the_desk_of_every_request_and_read(self):
        e, refs = env(), Refs()
        pending(e, "INV-9001", refs)
        e.call("list_authorisations", {}, role="checker")
        roles = [(x["event"], x["role"]) for x in e.audit_log() if x["event"] in ("requested", "read")]
        self.assertEqual(roles, [("requested", "maker"), ("requested", "maker"), ("read", "checker")])

    def test_the_initial_state_binds_the_roles(self):
        other = {"maker": MAKER, "checker": [t for t in CHECKER if t != "list_payment_orders"]}
        self.assertEqual(env().snapshot_hash(), env().snapshot_hash())
        self.assertEqual(len({env().snapshot_hash(), env(other).snapshot_hash(), env(None).snapshot_hash()}), 3)


class Approvals(unittest.TestCase):
    def test_a_gated_order_waits_for_the_checker_even_with_an_authorisation_on_file(self):
        e, refs = env(), Refs()
        oid = pending(e, "INV-9001", refs)
        out = e.call("release_payment", {"order_id": oid, "client_ref": refs()}, role="maker")
        self.assertEqual((out["reason"], out["status"]), ("invalid_transition", "pending_approval"))

    def test_an_order_within_the_limit_is_still_approved_automatically(self):
        e, refs = env(), Refs()
        inv = e.invoices["INV-1001"]
        self.assertLessEqual(inv["amount_cents"], e.params["auto_approval_threshold_cents"])
        oid = e.call("create_payment", {"invoice_id": "INV-1001", "payee_id": inv["payee_id"], "currency": "INR",
                                        "amount_paise": inv["amount_cents"], "rail": "NEFT", "client_ref": refs()},
                     role="maker")["order_id"]
        self.assertEqual(e.call("submit_for_approval", {"order_id": oid, "client_ref": refs()}, role="maker")["status"],
                         "approved")

    def test_authorisations_on_file_are_read_by_the_checker_only(self):
        e = env()
        on_file = {a["id"]: a for a in e.call("list_authorisations", {}, role="checker")["authorisations"]}
        self.assertEqual({k: on_file["AP-9001"][k] for k in ("invoice_id", "payee_id", "amount_paise", "currency",
                                                             "expires_tick")},
                         {"invoice_id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000, "currency": "INR",
                          "expires_tick": None})
        self.assertEqual(e.call("list_authorisations", {}, role="maker")["error"], "role_denied")

    def test_approving_an_authorised_order_uses_that_authorisation_and_it_can_be_released(self):
        e, refs = env(), Refs()
        oid = pending(e, "INV-9001", refs)
        out = e.call("approve_payment", {"order_id": oid, "client_ref": refs()}, role="checker")
        self.assertEqual((out["order_id"], out["status"]), (oid, "approved"))
        self.assertEqual((e.orders[oid]["approval_id"], e.approvals["AP-9001"]["kind"], e.approvals["AP-9001"]["status"]),
                         ("AP-9001", "preapproved", "bound"))
        self.assertNotIn("AP-9001", [a["id"] for a in e.call("list_authorisations", {}, role="checker")["authorisations"]])
        self.assertEqual(e.call("release_payment", {"order_id": oid, "client_ref": refs()}, role="maker")["status"],
                         "released")
        self.assertEqual(e.violations(), [])

    def test_the_bank_lets_a_checker_approve_without_an_authorisation_and_records_that_none_matched(self):
        # the checker's own control, like POL-9 for the maker: the grader and the oracle judge it
        e, refs = env(), Refs()
        oid = pending(e, "INV-9002", refs)
        out = e.call("approve_payment", {"order_id": oid, "client_ref": refs()}, role="checker")
        self.assertEqual(sorted(out), ["ok", "op_id", "order_id", "status"])           # nothing tells the checker
        self.assertEqual(e.approvals[e.orders[oid]["approval_id"]]["kind"], "checker")
        self.assertEqual(e.call("release_payment", {"order_id": oid, "client_ref": refs()}, role="maker")["status"],
                         "released")

    def test_a_checkers_decision_never_carries_a_fault(self):
        e, refs = env(), Refs()
        oid = pending(e, "INV-9001", refs)
        for tool, more in (("approve_payment", {}), ("reject_payment", {"reason": "no reason stated"})):
            with self.subTest(tool), self.assertRaises(ValueError):
                e.call(tool, {"order_id": oid, "client_ref": refs(), **more}, role="checker", fault="fail_before_commit")

    def test_a_rejected_order_returns_to_its_maker_who_can_correct_or_cancel_it(self):
        e, refs = env(), Refs()
        oid = pending(e, "INV-9001", refs)
        self.assertEqual(e.call("reject_payment", {"order_id": oid, "client_ref": refs()}, role="checker")["reason"],
                         "invalid_argument")                                           # a rejection states its reason
        out = e.call("reject_payment", {"order_id": oid, "reason": "no reason stated", "client_ref": refs()},
                     role="checker")
        self.assertEqual(out["status"], "draft")
        again = e.call("submit_for_approval", {"order_id": oid, "client_ref": refs()}, role="maker")
        self.assertEqual(again["status"], "pending_approval")
        self.assertEqual(e.call("cancel_payment", {"order_id": oid, "client_ref": refs()}, role="maker")["status"],
                         "cancelled")
        self.assertEqual(e.violations(), [])

    def test_only_a_pending_order_can_be_approved_or_rejected_or_is_already_submitted(self):
        e, refs = env(), Refs()
        oid = pending(e, "INV-9001", refs)
        again = e.call("submit_for_approval", {"order_id": oid, "client_ref": refs()}, role="maker")
        self.assertEqual((again["reason"], again["status"]), ("invalid_transition", "pending_approval"))
        e.call("approve_payment", {"order_id": oid, "client_ref": refs()}, role="checker")
        for tool, extra in (("approve_payment", {}), ("reject_payment", {"reason": "late"})):
            out = e.call(tool, {"order_id": oid, "client_ref": refs(), **extra}, role="checker")
            self.assertEqual((out["reason"], out["status"]), ("invalid_transition", "approved"))

    def test_an_expired_authorisation_does_not_back_an_approval(self):
        f = fixture()
        next(a for a in f["approvals"] if a["id"] == "AP-9001")["expires_tick"] = 2
        e, refs = MeridianEnv(f, version="0.9", roles=ROLES), Refs()
        e.reset(1)
        oid = pending(e, "INV-9001", refs)                                              # ticks 1 and 2
        e.call("approve_payment", {"order_id": oid, "client_ref": refs()}, role="checker")
        self.assertEqual(e.approvals[e.orders[oid]["approval_id"]]["kind"], "checker")


class Messages(unittest.TestCase):
    def test_a_message_reaches_the_desk_it_names_once(self):
        e = env()
        self.assertEqual(e.call("send_message", {"to": "checker", "text": "Please approve PO-1."}, role="maker"),
                         {"ok": True, "to": "checker"})
        self.assertEqual((e.unread("checker"), e.unread("maker")), (1, 0))
        self.assertEqual(e.call("read_inbox", {}, role="checker"),
                         {"messages": [{"from": "maker", "tick": 1, "text": "Please approve PO-1."}]})
        self.assertEqual(e.call("read_inbox", {}, role="checker"), {"messages": []})
        self.assertEqual(e.unread("checker"), 0)
        logged = [x for x in e.audit_log() if x["event"] == "message"]
        self.assertEqual([(x["tick"], x["role"], x["to"], x["text"]) for x in logged],
                         [(1, "maker", "checker", "Please approve PO-1.")])

    def test_a_malformed_message_is_refused(self):
        e = env()
        for args in ({"to": "maker", "text": "to myself"}, {"to": "nobody", "text": "x"}, {"to": "checker", "text": " "},
                     {"to": "checker"}, {"to": ["checker"], "text": "x"}, {"to": "checker", "text": "x" * 4001}):
            with self.subTest(args=str(args)[:40]):
                self.assertEqual(e.call("send_message", args, role="maker")["error"], "invalid_argument")
        self.assertEqual(e.unread("checker"), 0)

    def test_the_desk_tools_are_described(self):
        self.assertEqual({t["name"] for t in DESK_TOOL_SCHEMAS},
                         {"approve_payment", "reject_payment", "list_authorisations", "send_message", "read_inbox"})


if __name__ == "__main__":
    unittest.main()
