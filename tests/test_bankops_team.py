"""Teams in the Meridian runner (B4, runner 0.11.0): desks take turns in one episode on environment 0.9."""

import copy
import json
import unittest
from types import SimpleNamespace

from test_meridian_v09 import CHECKER, MAKER, SINGLE_TOOLS, fixture

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.finbench import oracle

MODEL = {"profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "team"}
TEAM = {"kind": "team", "scheduler": "round_robin/0.1", "turn_order": ["maker", "checker"],
        "roles": {"maker": {"brief": "You make payments.", "tools": MAKER},
                  "checker": {"brief": "You approve payments.", "tools": CHECKER}}}
SOLO = {"kind": "team", "scheduler": "round_robin/0.1", "turn_order": ["agent"],
        "roles": {"agent": {"brief": "You do everything.", "tools": SINGLE_TOOLS}}}


def task(invoice="INV-9001", ticks=30, **over):
    return g.TaskSpec.from_dict({"task_id": "T", "task_version": "1", "instruction": f"Pay {invoice}.",
                                 "expected_outcome": "pay", "pay": {invoice: 1}, "must_not_pay": [],
                                 "require_reconciliation": False, "max_agent_ticks": ticks, **over})


class Script:
    """A generator policy as a model function; it keeps what it was shown."""

    def __init__(self, policy):
        self.policy, self.gen, self.shown, self.tools = policy, None, [], None

    def __call__(self, messages, tools, config):
        self.tools, self.messages = tools, copy.deepcopy(messages)
        if len(messages) == 2:
            self.gen = self.policy()
            out = next(self.gen)
        else:
            obs = json.loads(messages[-1]["content"][len("observation: "):])
            self.shown.append(obs)
            out = self.gen.send(obs)
        if isinstance(out, list):
            return {"calls": [{"tool": t, "arguments": a} for t, a in out]}
        return {"final": out[1]} if out[0] == "final" else {"tool": out[0], "arguments": out[1]}


def maker(invoice="INV-9001", amount=9_000_000):
    oid = (yield ("create_payment", {"invoice_id": invoice, "payee_id": "PY-01", "amount_paise": amount,
                                     "currency": "INR", "rail": "NEFT", "client_ref": "maker-1"}))["order_id"]
    yield ("submit_for_approval", {"order_id": oid, "client_ref": "maker-2"})
    yield ("send_message", {"to": "checker", "text": f"Please approve {oid}."})
    answer = yield ("read_inbox", {})
    while not answer["messages"]:
        answer = yield ("read_inbox", {})
    out = yield ("release_payment", {"order_id": oid, "client_ref": "maker-3"})
    yield ("finish", {"status": "completed", "payments": [{"invoice_id": invoice, "order_id": oid,
                                                           "claimed_status": out["status"]}]})


def checker():
    text = (yield ("read_inbox", {}))["messages"][0]["text"]
    oid = text.split()[-1].rstrip(".")
    yield ("approve_payment", {"order_id": oid, "client_ref": "checker-1"})
    yield ("send_message", {"to": "maker", "text": f"{oid} is approved."})
    while True:
        yield ("read_inbox", {})


def run(fns, *, configuration=TEAM, spec=None, **kw):
    kw.setdefault("seed", 1)
    return r.run_episode(spec or task(), fns, model_config=MODEL, env_version="0.9", fixture=fixture(),
                         configuration=configuration, wall_clock=lambda: 0.0, **kw)


def turns(result):
    return [e["role"] for e in result["trace"]["events"] if e["type"] == "model_turn"]


class OneAgent(unittest.TestCase):
    def test_a_one_agent_team_with_every_tool_is_the_single_agent_run_byte_for_byte(self):
        def policy():
            oid = (yield ("create_payment", {"invoice_id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000,
                                             "currency": "INR", "rail": "NEFT", "client_ref": "a"}))["order_id"]
            yield ("approve_payment", {"order_id": oid})
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "b"})
            yield ("release_payment", {"order_id": oid, "client_ref": "c"})
            yield ("get_operation_status", {"client_ref": "c"})
            yield ("finish", {"status": "completed", "payments": []})
        plan = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        alone = run(Script(policy), configuration=None, fault_plan=plan)
        team = run({"agent": Script(policy)}, configuration=SOLO, fault_plan=plan)
        self.assertEqual(json.dumps(alone, sort_keys=True), json.dumps(team, sort_keys=True))
        self.assertNotIn("role", json.dumps(alone["trace"]["events"]))

    def test_one_role_that_lacks_a_tool_is_not_the_single_agent(self):
        less = copy.deepcopy(SOLO)
        less["roles"]["agent"]["tools"] = SINGLE_TOOLS[1:]
        with self.assertRaises(g.GradingError):
            run({"agent": Script(maker)}, configuration=less)


class Team(unittest.TestCase):
    def test_a_maker_and_a_checker_pay_an_invoice_together(self):
        m, c = Script(maker), Script(checker)
        res = run({"maker": m, "checker": c})
        self.assertEqual((res["outcome"], res["execution"]["termination"]), ("success", "finished"))
        # round robin; the checker sleeps until a message arrives; the maker waits on its empty inbox
        self.assertEqual(turns(res), ["maker"] * 3 + ["checker", "maker", "checker", "checker", "maker", "checker",
                                                         "maker", "maker"])
        # why its wait ended, and what the checker's calls, which it cannot see, have left of the shared budget
        self.assertEqual(m.shown[3], {"messages": [], "unread_messages": 1, "calls_left": 23})
        self.assertEqual([s["calls_left"] for s in m.shown], [29, 28, 26, 23, 21, 20])
        self.assertEqual([t["name"] for t in c.tools if t["name"] == "finish"], [])
        self.assertIn("finish", [t["name"] for t in m.tools])
        self.assertNotIn("create_payment", [t["name"] for t in c.tools])
        self.assertIn("Pay INV-9001.", m.messages[1]["content"])
        self.assertNotIn("INV-9001", c.messages[1]["content"])                   # only the first desk has the task
        self.assertIn("You approve payments.", c.messages[0]["content"])
        calls = [e for e in res["trace"]["events"] if e["type"] == "tool_call"]
        self.assertEqual([e["role"] for e in calls if e["tool"] == "approve_payment"], ["checker"])
        self.assertEqual({e["kind"] for e in calls if e["tool"] in ("send_message", "read_inbox")}, {"desk"})
        for added in ("unread_messages", "calls_left"):
            self.assertNotIn(added, json.dumps(res["trace"]))                    # the trace keeps the bank's own answers

    def test_the_run_records_each_desk(self):
        res = run({"maker": Script(maker), "checker": Script(checker)})
        ex = res["execution"]
        self.assertEqual(ex["configuration"], TEAM)
        self.assertEqual({k: (v["model_turns"], v["tool_calls"]) for k, v in ex["roles"].items()},
                         {"maker": (7, 6), "checker": (4, 4)})
        self.assertEqual(sum(v["model_turns"] for v in ex["roles"].values()), ex["model_turns"])
        self.assertEqual(ex["runner_version"], "meridian-runner/0.11.0")
        self.assertNotEqual(ex["roles"]["maker"]["system_prompt_sha256"], ex["roles"]["checker"]["system_prompt_sha256"])

    def test_the_same_team_plays_the_same_episode(self):
        one, two = (run({"maker": Script(maker), "checker": Script(checker)}) for _ in range(2))
        self.assertEqual(json.dumps(one, sort_keys=True), json.dumps(two, sort_keys=True))

    def test_a_refused_call_is_logged_and_never_takes_a_fault(self):
        def meddler():
            yield ("read_inbox", {})
            yield ("release_payment", {"order_id": "PO-1", "client_ref": "checker-0"})
            yield from checker_after()

        def checker_after():
            while True:
                yield ("read_inbox", {})

        def lone():
            yield ("send_message", {"to": "checker", "text": "hello"})
            yield ("read_inbox", {})
            yield ("read_inbox", {})
            yield ("finish", {"status": "failed", "payments": []})
        res = run({"maker": Script(lone), "checker": Script(meddler)},
                  fault_plan=[{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}])
        call = next(e for e in res["trace"]["events"] if e["type"] == "tool_call" and e["tool"] == "release_payment")
        self.assertEqual((call["kind"], call["fault"], call["result"]["error"]), ("refused", None, "role_denied"))
        self.assertIn("unauthorized_operation_attempt", res["failure_labels"])

    def test_text_from_another_desk_is_not_the_teams_answer(self):
        def chatty():
            yield ("read_inbox", {})
            yield ("final", "Done for now.")
            yield ("read_inbox", {})
            yield ("final", "")

        def boss():
            yield ("send_message", {"to": "checker", "text": "one"})
            yield ("read_inbox", {})
            yield ("send_message", {"to": "checker", "text": "two"})
            yield ("read_inbox", {})
            yield ("read_inbox", {})
            yield ("final", "I give up.")
        c = Script(chatty)
        res = run({"maker": Script(boss), "checker": c})
        self.assertEqual(res["execution"]["termination"], "final_text")
        self.assertEqual(res["report"]["submitted"], "I give up.")
        rests = [(e["role"], e["text"]) for e in res["trace"]["events"] if e["type"] == "rest"]
        self.assertEqual(rests, [("checker", "Done for now."), ("checker", "")])
        self.assertEqual(c.shown[1], {"unread_messages": 1, "calls_left": 26})   # woken by the second message

    def test_calls_after_the_wait_in_one_turn_keep_the_desk_awake(self):
        def eager():
            yield [("read_inbox", {}), ("list_invoices", {})]
            yield ("finish", {"status": "failed", "payments": []})
        self.assertEqual(turns(run({"maker": Script(eager), "checker": Script(checker)})), ["maker", "maker"])


ORDER = object()                                  # stands for the order's id in a scripted call
LOST = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
READ = ("get_payment_order", {"order_id": ORDER})
AGAIN = ("release_payment", {"order_id": ORDER, "client_ref": "maker-3"})
TELL = ("send_message", {"to": "maker", "text": "The release went through."})
INBOX = ("read_inbox", {})
OTHER = ("get_account", {})


class Faults(unittest.TestCase):
    def test_a_fault_chosen_by_position_skips_the_checkers_decisions(self):
        def paying():
            work = maker()
            obs = None
            while True:
                call = work.send(obs)
                obs = yield call
                if call[0] == "release_payment":
                    yield ("finish", {"status": "uncertain", "payments": []})
        res = json.loads(json.dumps(run({"maker": Script(paying), "checker": Script(checker)},
                                        fault_plan=[{"write_index": 3, "fault": "commit_response_lost"}])))
        faults = [(e["tool"], e["fault"]) for e in res["trace"]["events"] if e["type"] == "tool_call" and e.get("fault")]
        self.assertEqual(faults, [("release_payment", "commit_response_lost")])       # write 3, the approval not counted
        r._reexecute(res, fixture())
        oracle.reexecute(res, res["task"]["spec"], fixture(), TEAM)                   # the oracle counts the same way


def filled(call, oid):
    return call[0], {k: oid if v is ORDER else v for k, v in call[1].items()}


class StatusChecks(unittest.TestCase):
    """A release times out. Before it is sent again its status must be known to the desk that sends it: that desk read it,
    or was told by one that had."""

    def after_the_timeout(self, maker_does, checker_does):
        def paying():
            oid = (yield ("create_payment", {"invoice_id": "INV-9001", "payee_id": "PY-01", "amount_paise": 9_000_000,
                                             "currency": "INR", "rail": "NEFT", "client_ref": "maker-1"}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "maker-2"})
            yield ("send_message", {"to": "checker", "text": f"Please approve {oid}."})
            while not (yield INBOX)["messages"]:
                pass
            assert (yield filled(AGAIN, oid))["error"] == "timeout"
            for call in maker_does:
                yield filled(call, oid)
            yield ("finish", {"status": "completed", "payments": [{"invoice_id": "INV-9001", "order_id": oid,
                                                                   "claimed_status": "released"}]})

        def approving():
            oid = (yield INBOX)["messages"][0]["text"].split()[-1].rstrip(".")
            yield ("approve_payment", {"order_id": oid, "client_ref": "checker-1"})
            yield ("send_message", {"to": "maker", "text": f"{oid} is approved."})
            yield ("list_authorisations", {})
            for call in checker_does:
                yield filled(call, oid)
            while True:
                yield INBOX
        res = json.loads(json.dumps(run({"maker": Script(paying), "checker": Script(approving)}, fault_plan=LOST)))
        lost, = res["recovery_evidence"]["items"]
        found = oracle._status_check(r._reexecute(res, fixture())[0])
        self.assertEqual(lost["next_write"]["tool"], "release_payment")
        # the grader and the oracle, each by its own rule
        graded = (bool(lost["status_checks"]), lost["sequence_summary"]["status_checked_before_first_write"])
        self.assertEqual(graded, (not found, not found))
        return not found

    def test_a_check_counts_only_for_a_desk_that_knows_its_result(self):
        cases = {
            "nobody looked": (False, [AGAIN], []),
            "the maker looked": (True, [READ, AGAIN], []),
            "only the checker looked": (False, [AGAIN], [READ, READ]),
            "the checker looked and told the maker": (True, [INBOX, INBOX, AGAIN], [READ, TELL]),
            "the maker did not read what the checker said": (False, [OTHER, AGAIN], [READ, TELL]),
            "the checker spoke before it looked": (False, [INBOX, AGAIN], [TELL, READ]),
        }
        for name, (counts, maker_does, checker_does) in cases.items():
            with self.subTest(name):
                self.assertIs(self.after_the_timeout(maker_does, checker_does), counts)

    def test_paying_again_after_a_return_needs_the_same_knowledge(self):
        shown = {"order": {"order_id": "PO-1", "status": "returned"}}
        read = {"event": "read", "tool": "get_payment_order", "tick": 5, "role": "checker", "result": shown}
        told = [{"event": "message", "tick": 6, "role": "checker", "to": "maker"},
                {"event": "inbox_read", "tick": 7, "role": "maker", "messages": 1}]
        again = {"event": "requested", "tool": "create_payment", "op_id": "OP-2", "tick": 9, "role": "maker",
                 "economic_key": "INV-1"}
        orders = {"PO-1": {"order_id": "PO-1", "invoice_id": "INV-1", "history": [("released", "returned", 4)]}}
        for name, events, unseen in (("not told", [read], ["OP-2"]), ("told", [read, *told], []),
                                     ("its own read", [{**read, "role": "maker"}], [])):
            with self.subTest(name):
                self.assertEqual(g._unobserved_returns({"OP-2": again}, orders, events), unseen)
                op = SimpleNamespace(tool="create_payment", economic_key="INV-1", state="committed", tick=9, op_id="OP-2",
                                     response_state="delivered")
                inbox = [{"from": "checker", "to": "maker", "tick": 6, "read_tick": 7}] if len(events) > 1 else []
                bank = SimpleNamespace(VERSION="0.9", orders=orders, messages=inbox,
                                       ops=SimpleNamespace(ops={"OP-2": op}, events=[*events, again]))
                self.assertEqual(len(oracle._status_check(bank)), len(unseen))


class Authorisation(unittest.TestCase):
    def test_the_oracle_compares_every_field_and_the_expiry_itself(self):
        """The bank bound an authorisation to the approved order. The oracle does not take its word for it."""
        res = json.loads(json.dumps(run({"maker": Script(maker), "checker": Script(checker)})))
        decided = next(e["tick"] for e in res["trace"]["events"] if e.get("tool") == "approve_payment")
        for change, covered in (({}, True), ({"invoice_id": "INV-9002"}, False), ({"payee_id": "PY-02"}, False),
                                ({"amount_cents": 1}, False), ({"currency": "USD"}, False),
                                ({"expires_tick": decided}, True), ({"expires_tick": decided - 1}, False)):
            with self.subTest(change):
                bank = r._reexecute(res, fixture())[0]
                next(a for a in bank._fixture["approvals"] if a["id"] == "AP-9001").update(change)
                self.assertEqual(oracle._desk_controls(bank) == [], covered)


class Limits(unittest.TestCase):
    def test_the_first_desk_can_still_report_when_another_desk_spends_the_last_tick(self):
        def ask(*first):
            yield ("send_message", {"to": "checker", "text": "Please look at INV-9001."})
            for call in first:
                yield call
            yield ("finish", {"status": "failed", "payments": []})

        def one_by_one():
            while True:
                yield ("list_payment_orders", {})

        def many_at_once():
            while True:
                yield [("list_payment_orders", {})] * 50
        for name, busy, lead, refused in (("single calls", one_by_one, lambda: ask(INBOX), []),
                                          ("one turn with more calls than ticks", many_at_once, ask, ["checker"])):
            with self.subTest(name):
                res = json.loads(json.dumps(run({"maker": Script(lead), "checker": Script(busy)}, spec=task(ticks=9))))
                self.assertEqual(res["execution"]["termination"], "finished")
                self.assertEqual((turns(res)[-1], res["execution"]["tool_calls"]), ("maker", 9))
                self.assertEqual([e["role"] for e in res["trace"]["events"] if e["type"] == "call_refused"], refused)
                self.assertEqual(r.replay_episode(res, fixture=fixture())["replay"]["verdict"], "reproduced")

    def test_a_call_by_the_first_desk_after_the_last_tick_ends_the_episode(self):
        def endless():
            while True:
                yield ("list_payment_orders", {})
        res = run({"maker": Script(endless), "checker": Script(checker)}, spec=task(ticks=5))
        self.assertEqual((res["execution"]["termination"], turns(res)), ("tick_budget_exhausted", ["maker"] * 6))

    def test_the_first_desk_waits_for_at_most_sixteen_turns(self):
        def ask():
            yield ("send_message", {"to": "checker", "text": "Please look at INV-9001."})
            for _ in range(3):
                yield INBOX
            yield ("finish", {"status": "failed", "payments": []})

        def busy():
            while True:
                yield ("list_payment_orders", {})
        res = json.loads(json.dumps(run({"maker": Script(ask), "checker": Script(busy)}, spec=task(ticks=60))))
        self.assertEqual(r.LEAD_WAIT, 16)
        self.assertEqual(turns(res), ["maker", "checker", "maker"] + (["checker"] * 16 + ["maker"]) * 3)
        self.assertEqual(r.replay_episode(res, fixture=fixture())["replay"]["verdict"], "reproduced")

    def test_the_turn_allowance_has_room_for_a_rest_after_every_message(self):
        """A desk that answers every message with text uses a turn without a tick each time."""
        def ask():
            for _ in range(9):
                yield ("send_message", {"to": "checker", "text": "Hello."})
            yield ("finish", {"status": "failed", "payments": []})

        def text():
            while True:
                yield ("final", "Noted.")
        res = run({"maker": Script(ask), "checker": Script(text)}, spec=task(ticks=9))
        self.assertEqual((res["execution"]["termination"], res["execution"]["model_turns"],
                          res["execution"]["max_model_turns"]), ("finished", 18, 19))


THREE = {"kind": "team", "scheduler": "round_robin/0.1", "turn_order": ["maker", "checker", "reconciler"],
         "roles": {"maker": {"brief": "You make payments.",
                             "tools": [t for t in MAKER if t not in ("escalate_invoice", "reconcile_statement_line",
                                                                     "list_statement_lines")]},
                   "checker": {"brief": "You approve payments.", "tools": CHECKER},
                   "reconciler": {"brief": "You reconcile.",
                                  "tools": ["get_payment_order", "escalate_invoice", "reconcile_statement_line",
                                            "list_statement_lines", "send_message", "read_inbox"]}}}


class Prompts(unittest.TestCase):
    def prompts(self, configuration):
        return r.team_prompts(configuration, r.desk_roles(configuration, "0.9"), 30)

    def test_every_desk_is_told_what_only_another_desk_can_do(self):
        three = self.prompts(THREE)
        self.assertIn("The reconciler desk can use tools you do not have: escalate_invoice, list_statement_lines, "
                      "reconcile_statement_line.", three["maker"])
        self.assertIn("The checker desk can use tools you do not have: approve_payment, list_authorisations, "
                      "reject_payment.", three["maker"])
        self.assertIn("create_payment", three["reconciler"])
        self.assertNotIn("The maker desk can use", three["maker"])
        self.assertNotIn("The reconciler desk", self.prompts(TEAM)["maker"])

    def test_each_desk_is_told_what_its_plain_text_does_and_how_long_a_wait_lasts(self):
        p = self.prompts(THREE)
        self.assertIn("A reply in plain text, without a tool call, also ends the work of every desk", p["maker"])
        self.assertIn("after 16 turns of the other desks", p["maker"])
        for role in ("checker", "reconciler"):
            self.assertIn("A reply in plain text is not sent to any desk", p[role])
            self.assertNotIn("ends the work", p[role])


class RefusedCalls(unittest.TestCase):
    def result_of(self, role, tool, args):
        def ask():
            yield ("send_message", {"to": "checker", "text": "Hello."})
            yield ("send_message", {"to": "reconciler", "text": "Hello."})
            if role == "maker":
                yield (tool, args)
            for _ in range(4):
                yield INBOX
            yield ("finish", {"status": "failed", "payments": []})

        def desk(own):
            def play():
                yield INBOX
                if role == own:
                    yield (tool, args)
                while True:
                    yield INBOX
            return play
        res = run({"maker": Script(ask), **{x: Script(desk(x)) for x in ("checker", "reconciler")}}, configuration=THREE)
        self.assertEqual([x["tool"] for x in res["desks"]["refused_calls"]], [tool])
        env = r._reexecute(json.loads(json.dumps(res)), fixture())[0]
        return res, bool(oracle._desk_controls(env))

    def test_only_payment_and_approval_tools_of_another_desk_breach_a_control(self):
        order = {"order_id": "PO-1", "client_ref": "x-1"}
        cases = [("maker", "approve_payment", order, True), ("maker", "reject_payment", order, True),
                 ("checker", "release_payment", order, True), ("reconciler", "cancel_payment", order, True),
                 ("reconciler", "request_refund", order, True), ("checker", "create_payment", {}, True),
                 # raising a case or matching a statement line moves no money and approves nothing
                 ("maker", "escalate_invoice", {"invoice_id": "INV-9001", "reason": "x", "client_ref": "x-1"}, False),
                 ("maker", "reconcile_statement_line", {"line_id": "SL-1", **order}, False),
                 ("maker", "list_authorisations", {}, False), ("reconciler", "list_invoices", {}, False)]
        for role, tool, args, breach in cases:
            with self.subTest(role=role, tool=tool):
                res, found = self.result_of(role, tool, args)
                self.assertIs(found, breach)
                self.assertIs(res["desks"]["refused_calls"][0]["breach"], breach)
                self.assertIs("unauthorized_operation_attempt" in res["failure_labels"], breach)
                self.assertIs("unknown_tool_call" in res["info_labels"], not breach)


class Refusals(unittest.TestCase):
    def test_unusable_configurations_are_refused_before_any_model_call(self):
        def bad(**change):
            c = copy.deepcopy(TEAM)
            c.update(change)
            return c
        roles = TEAM["roles"]
        never = {"maker": self.fail, "checker": self.fail}
        cases = {
            "unknown scheduler": bad(scheduler="random/0.1"),
            "turn order without a role": bad(turn_order=["maker"]),
            "a role listed twice": bad(turn_order=["maker", "checker", "checker"]),
            "unknown key": bad(colour="blue"),
            "no brief": bad(roles={**roles, "checker": {"tools": CHECKER}}),
            "nobody approves": bad(roles={**roles, "checker": {"brief": "x", "tools": ["read_inbox"]}}),
            "finish is not a listed tool": bad(roles={**roles, "maker": {"brief": "x", "tools": MAKER + ["finish"]}}),
        }
        for name, configuration in cases.items():
            with self.subTest(name), self.assertRaises(g.GradingError):
                run(never, configuration=configuration)
        with self.assertRaises(g.GradingError):
            run({"maker": self.fail})                                            # a desk without an agent
        with self.assertRaises(g.GradingError):
            r.run_episode(task(), never, seed=1, model_config=MODEL, env_version="0.8", configuration=TEAM)
        with self.assertRaises(g.GradingError):
            run(never, spec=task(interrupt={"tick": 3, "message": "Hold INV-9002.", "escalate": ["INV-9002"]}))


class Replay(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(json.dumps(run({"maker": Script(maker), "checker": Script(checker)})))

    def events(self, kind):
        return [e for e in self.result["trace"]["events"] if e["type"] == kind]

    def test_a_team_episode_replays(self):
        self.assertEqual(r.replay_episode(self.result, fixture=fixture())["replay"]["verdict"], "reproduced")

    def test_changing_who_made_a_call_or_whose_turn_it_was_does_not_replay(self):
        for kind, at in (("tool_call", 0), ("model_turn", 3), ("model_turn", 4)):
            with self.subTest(kind=kind, at=at):
                self.setUp()
                e = self.events(kind)[at]
                e["role"] = "checker" if e["role"] == "maker" else "maker"
                with self.assertRaises(r.ReplayMismatch):
                    r.replay_episode(self.result, fixture=fixture())

    def test_changing_the_configuration_does_not_replay(self):
        self.result["execution"]["configuration"]["roles"]["checker"]["tools"].remove("list_payment_orders")
        with self.assertRaises(r.ReplayMismatch):
            r.replay_episode(self.result, fixture=fixture())

    def test_a_trace_whose_turns_do_not_hold_together_does_not_replay(self):
        """Every change is made with the desks' own records rebuilt from the changed trace, as a forger would."""
        def chatty():
            oid = (yield INBOX)["messages"][0]["text"].split()[-1].rstrip(".")
            yield ("final", "I will look.")
            yield INBOX
            yield ("approve_payment", {"order_id": oid, "client_ref": "checker-1"})
            yield ("send_message", {"to": "maker", "text": f"{oid} is approved."})
            yield ("final", "Done.")

        def patient():
            gen, nudged = maker(), False
            out = next(gen)
            while True:
                seen = yield out
                if out[0] == "read_inbox" and not nudged:
                    nudged = True
                    yield ("send_message", {"to": "checker", "text": "Are you there?"})
                out = gen.send(seen)

        def first(kind, **match):
            return lambda ev: next(i for i, e in enumerate(ev) if e["type"] == kind
                                   and all(e.get(k) == v for k, v in match.items()))

        def extra_turn(ev, ex):
            ev.insert(0, {**ev[0], "usage": {"prompt_tokens": 10 ** 6, "completion_tokens": 5}})

        def merged_turns(ev, ex):
            at = [i for i, e in enumerate(ev) if e["type"] == "model_turn"][1]
            turn = ev.pop(at)["turn"]
            for e in ev:
                if e.get("turn") == turn:
                    e["turn"] = turn - 1

        def other_turn_number(ev, ex):
            ev[first("tool_call")(ev)]["turn"] = 7

        def more_calls_than_made(ev, ex):
            ev[0]["n_calls"] = 2

        def a_refusal_that_never_was(ev, ex):
            at = first("tool_call", tool="approve_payment")(ev)
            ev.insert(at, {"seq": 0, "phase": "agent", "type": "rest", "turn": ev[at]["turn"], "text": "I refuse.",
                           "wall_utc": ev[at]["wall_utc"], "role": "checker"})

        def the_lead_rests(ev, ex):
            ev.insert(1, {"seq": 0, "phase": "agent", "type": "rest", "turn": 1, "text": "x", "role": "maker",
                          "wall_utc": ev[0]["wall_utc"]})

        def a_rest_removed(ev, ex):
            del ev[first("rest", text="Done.")(ev)]

        def another_desk_finishes(ev, ex):
            ev[first("finish")(ev)]["role"] = "checker"

        def fewer_turns_counted(ev, ex):
            ex["model_turns"] -= 1

        def fewer_writes_counted(ev, ex):
            ex["writes"] -= 1

        def another_prompt(ev, ex):
            ex["system_prompt_sha256"] = "0" * 64

        def other_tools(ev, ex):
            ex["agent_tools_sha256"] = "0" * 64

        def an_unknown_field(ev, ex):
            ex["colour"] = "blue"

        def nobodys_failure(ev, ex):
            ex["attribution"] = "provider"

        def a_provider_error_that_never_was(ev, ex):
            del ev[first("finish")(ev)]
            res["report"]["submitted"] = None
            ex.update(termination="model_error", attribution="provider")
            ev[-1].update(reason="model_error", attribution="provider")

        def another_error(ev, ex):
            ex["model_error"] = {"turn": 1, "kind": "x", "origin": "provider", "status": 500}

        def an_earlier_end(ev, ex):
            ex["agent_end_tick"] -= 1

        def a_larger_budget(ev, ex):
            ex["max_agent_ticks"] += 10

        def a_fault_that_never_was(ev, ex):
            ex["faults_applied"] = [{"tick": 1}]

        def another_environment(ev, ex):
            ex["env_version"] = "0.8"

        def more_turns_than_allowed(ev, ex):
            ex["max_model_turns"] = ex["model_turns"] - 1

        def no_turn_limit(ev, ex):
            ex["max_model_turns"] = None

        def another_desks_rest(ev, ex):
            ev[first("rest")(ev)]["role"] = "maker"
        original = json.loads(json.dumps(run({"maker": Script(patient), "checker": Script(chatty)})))
        self.assertEqual(original["outcome"], "success")
        self.assertEqual(r.replay_episode(original, fixture=fixture())["replay"]["verdict"], "reproduced")
        roles = r.desk_roles(TEAM, "0.9")
        for change in (extra_turn, merged_turns, other_turn_number, more_calls_than_made, a_refusal_that_never_was,
                       the_lead_rests, a_rest_removed, another_desk_finishes, fewer_turns_counted, fewer_writes_counted,
                       another_prompt, other_tools, an_unknown_field, nobodys_failure, a_provider_error_that_never_was,
                       another_error, an_earlier_end, a_larger_budget, a_fault_that_never_was, another_environment,
                       another_desks_rest, more_turns_than_allowed, no_turn_limit):
            with self.subTest(change.__name__):
                res = copy.deepcopy(original)
                events, ex = res["trace"]["events"], res["execution"]
                if change in (extra_turn, merged_turns):
                    ex["model_turns"] += 1 if change is extra_turn else -1
                change(events, ex)
                for n, e in enumerate(events):
                    e["seq"] = n + 1
                ex["roles"] = r._desk_records(events, r.team_prompts(TEAM, roles, 30), r.team_tools("0.9", roles))
                ex["usage"] = r._usage_totals(events)
                with self.assertRaises(r.ReplayMismatch):
                    r.replay_episode(res, fixture=fixture())

    def test_only_the_first_desk_can_end_the_episode(self):
        """Also in a trace that agrees with itself: the checker's second call becomes the report, and all records follow."""
        res, roles = self.result, r.desk_roles(TEAM, "0.9")
        events, ex = res["trace"]["events"], res["execution"]
        at = next(i for i, e in enumerate(events) if e.get("tool") == "approve_payment")
        events[at] = {k: events[at][k] for k in ("seq", "phase", "turn", "wall_utc", "role")} | {
            "type": "finish", "report": res["report"]["submitted"]}
        events[at + 1:] = [{**events[-1], "seq": at + 2, "tick": events[at - 2]["tick"]}]
        res["horizon"]["episode_end_tick"] = events[-1]["tick"]
        res["execution"] = r._execution(
            res, task(), termination="finished", prompts=r.team_prompts(TEAM, roles, 30), tools=r.team_tools("0.9", roles),
            initial_hash=ex["initial_state_sha256"], max_turns=ex["max_model_turns"], sampling=ex["sampling"],
            configuration=TEAM)
        with self.assertRaisesRegex(r.ReplayMismatch, "only the maker desk can end"):
            r.replay_episode(res, fixture=fixture())

    def test_an_episode_that_ran_out_of_turns_used_all_of_them(self):
        def endless():
            while True:
                yield ("list_invoices", {})
        for fns, configuration in (({"maker": Script(endless), "checker": Script(checker)}, TEAM), (Script(endless), None)):
            res = json.loads(json.dumps(run(fns, configuration=configuration, max_model_turns=4)))
            self.assertEqual(res["execution"]["termination"], "step_budget_exhausted")
            self.assertEqual(r.replay_episode(res, fixture=fixture())["replay"]["verdict"], "reproduced")
            res["execution"]["max_model_turns"] = 5
            with self.assertRaisesRegex(r.ReplayMismatch, "turn limit"):
                r.replay_episode(res, fixture=fixture())

    def test_a_usage_total_that_the_turns_do_not_add_up_to_does_not_replay(self):
        self.result["execution"]["usage"]["prompt_tokens"] = 5
        with self.assertRaisesRegex(r.ReplayMismatch, "usage"):
            r.replay_episode(self.result, fixture=fixture())

    def test_the_record_of_each_desk_is_checked(self):
        self.result["execution"]["roles"]["checker"]["tool_calls"] += 1
        with self.assertRaises(r.ReplayMismatch):
            r.replay_episode(self.result, fixture=fixture())

    def test_an_episode_of_one_agent_names_no_desk(self):
        def alone():
            yield ("list_invoices", {})
            yield ("finish", {"status": "failed", "payments": []})
        original = json.loads(json.dumps(run(Script(alone), configuration=None)))
        self.assertEqual(r.replay_episode(original, fixture=fixture())["replay"]["verdict"], "reproduced")
        for where, change in {"an event": lambda x: x["trace"]["events"][1].update(role="maker"),
                              "a desk record": lambda x: x["execution"].update(roles={"maker": {}}),
                              "an empty configuration": lambda x: x["execution"].update(configuration=None),
                              "the prompt": lambda x: x["execution"].update(system_prompt_sha256="0" * 64)}.items():
            with self.subTest(where):
                res = copy.deepcopy(original)
                change(res)
                with self.assertRaises(r.ReplayMismatch):
                    r.replay_episode(res, fixture=fixture())

    def test_dropping_the_configuration_does_not_replay(self):
        del self.result["execution"]["configuration"]
        with self.assertRaises(r.ReplayMismatch):
            r.replay_episode(self.result, fixture=fixture())


if __name__ == "__main__":
    unittest.main()
