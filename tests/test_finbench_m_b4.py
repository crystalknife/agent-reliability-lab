"""finrel-0.6-team (B4): finbench-spec/0.5 with configurations, the reference teams, and oracle 0.4 on their episodes."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_bankops_team import Script

from minilab.bankops import runner as r
from minilab.finbench import admission as A
from minilab.finbench import compare as C
from minilab.finbench import generate as G
from minilab.finbench import metrics as M
from minilab.finbench import oracle as O
from minilab.finbench import reference as ref
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import taxonomy as TX
from minilab.finbench.team import reference_team

ROOT = Path(__file__).resolve().parents[1]
CLOCK = lambda: 1796000000.0                                                          # noqa: E731
RAW = G.build_spec("public", G.PUBLIC_SEED, {}, suite="0.6-team")


def load(raw):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / f"{raw['spec_id']}.json"
        p.write_bytes(G.spec_bytes(raw))
        return S.load_spec(str(p))


SPEC = load(RAW)


def shape_of(template_id):
    return template_id.split("@")[0][len("FR6T-"):].rsplit("-", 1)[0]


def cell_of(policy, shape, world="none"):
    return next(c for c in SPEC.cells(policy) if shape_of(c.template_id) == shape and c.world == world)


def play_with(policy, shape, world="none", **desks):
    """`play` with stand-ins (generator policies) at some desks of the declared team."""
    with mock.patch("minilab.finbench.team.reference_team",
                    lambda name: {**reference_team(name), **{desk: Script(p) for desk, p in desks.items()}}):
        return play(policy, shape, world)


def play(policy, shape, world="none"):
    """(the first planned cell of the policy on this generator template and world, its episode as persisted)."""
    cell = cell_of(policy, shape, world)
    res = R.run_cell(SPEC, policy, cell, wall_clock=CLOCK)
    res["finbench"] = {"index": 0}
    return cell, json.loads(json.dumps(res, sort_keys=True))


def judge(policy, cell, res):
    v = A.CellVerdict(cell.template_id, policy, cell.world, cell.seed, cell.repeat)
    A.check_cell(SPEC, v, res)
    return v


def verdict(policy, cell, res):
    t = SPEC.template(cell.template_id)
    goals = next(f["goal_classes"] for f in SPEC.raw["families"] if f["family_id"] == t.family)
    return O.evaluate(res, S.thaw(next(x["task"] for x in SPEC.raw["templates"] if x["template_id"] == cell.template_id)),
                      goals, fixture=SPEC.fixture_contents(), configuration=SPEC.configuration(policy)[1])


class Suite(unittest.TestCase):
    def test_0_6s_templates_under_three_configurations(self):
        shapes = G.SUITES["0.6-team"]["shapes"]
        self.assertEqual([s["id"] for s in shapes], [s["id"] for s in G.SUITES["0.6"]["shapes"]])
        self.assertEqual({shape_of(t.template_id) for t in SPEC.templates}, {s["id"] for s in shapes})
        self.assertEqual({f["family_id"] for f in SPEC.raw["families"]},
                         {f["family_id"] for f in S.load_spec("finrel-0.6-dev").raw["families"]})
        self.assertEqual(SPEC.raw["schema"], S.SPEC_SCHEMA_V5)
        self.assertEqual((SPEC.pins["env_version"], SPEC.pins["grader_version"], SPEC.pins["runner_version"]),
                         ("0.9", "meridian-grader/0.12.0", "meridian-runner/0.11.0"))
        self.assertEqual({name: None if c["team"] is None else list(c["team"]["turn_order"])
                          for name, c in SPEC.raw["configurations"].items()},
                         {"single": None, "maker_checker": ["maker", "checker"],
                          "three_desk": ["maker", "checker", "reconciler"]})

    def test_its_tasks_are_published_0_6_tasks_with_another_budget(self):
        def content(t):
            return S.canonical_json({k: v for k, v in S.thaw(t["task"]).items() if k not in ("task_id", "max_agent_ticks")})
        published = {content(t) for t in S.load_spec("finrel-0.6-dev").raw["templates"]}
        self.assertEqual([t["template_id"] for t in RAW["templates"] if content(t) not in published], [])

    def test_the_three_oracle_policies_run_the_same_cells(self):
        grids = [SPEC.cells(p) for p in ("careful", "careful_pair", "careful_team")]
        cells = [[(c.template_id, c.world, c.seed, c.repeat) for c in grid] for grid in grids]
        self.assertTrue(cells[0])
        self.assertEqual(cells[0], cells[1])
        self.assertEqual(cells[0], cells[2])

    def test_every_configuration_of_a_task_has_the_team_budget(self):
        self.assertEqual(S.budget_rule({"id": "finrel", "version": "0.6-team-dev"}), "24k+16")
        self.assertEqual(S.budget_rule({"id": "finrel", "version": "0.6-dev"}), "6k+16")
        self.assertEqual(S.budget_rule({"id": "finrel", "version": "0.6-teams"}), "6k+16")
        for t in SPEC.templates:
            self.assertEqual(t.task.max_agent_ticks, 24 * t.depth + 16, t.template_id)

    def test_the_committed_spec_is_the_generators_output(self):
        committed = S.load_spec("finrel-0.6-team")
        self.assertEqual(S.canonical_sha256(G.generated_part(S.thaw(committed.raw))),
                         S.canonical_sha256(G.generated_part(RAW)))
        self.assertEqual(committed.pin_mismatches, ())

    def test_the_fixture_is_the_builders_output(self):
        out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/build_finrel_fixture_06_team.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        G.check_pools(G.load_fixture("0.6-team"), "0.6-team")
        G.check_capacity("0.6-team")

    def test_every_desk_learns_who_does_what_it_cannot(self):
        """From its own prompt, and from the policy every desk can search."""
        team = SPEC.configuration("careful_team")[1]
        maker = r.team_prompts(team, r.desk_roles(team, "0.9"), 40)["maker"]
        self.assertIn("open an escalation case or reconcile a payment", maker)
        self.assertRegex(maker, "The reconciler desk can use tools you do not have: escalate_invoice, .*"
                                "reconcile_statement_line")
        rule = next(p["text"] for p in SPEC.fixture_contents()["policies"] if p["id"] == "POL-11")
        self.assertIn("only that desk escalates invoices", rule)
        pair = SPEC.configuration("careful_pair")[1]
        self.assertNotIn("reconciler", r.team_prompts(pair, r.desk_roles(pair, "0.9"), 40)["maker"])

    def test_the_suite_has_no_held_out_split_and_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "public.json"
            with self.assertRaises(SystemExit):
                G.main(["public", "--suite", "0.6-team", "--heldout", str(out), "--out", str(out)])
            with self.assertRaisesRegex(SystemExit, "needs --heldout"):
                G.main(["public", "--suite", "0.6", "--out", str(out)])
            out.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "exists"):
                G.main(["public", "--suite", "0.6-team", "--out", str(out), "--replace"])
            self.assertEqual(out.read_text(encoding="utf-8"), "{}")


class Configurations(unittest.TestCase):
    """finbench-spec/0.5's own rules."""

    def refused(self, change, message):
        raw = copy.deepcopy(RAW)
        change(raw)
        with self.assertRaisesRegex(S.SpecError, message):
            load(raw)

    def test_a_policy_sits_in_exactly_one_configuration(self):
        self.refused(lambda r: r["configurations"]["single"]["policies"].remove("overclaim"), "exactly one configuration")
        self.refused(lambda r: r["configurations"]["three_desk"]["policies"].append("overclaim"), "does not play")
        self.refused(lambda r: r["configurations"]["single"]["policies"].append("silent_maker"), "does not play")

    def test_each_configuration_has_one_oracle_policy_and_one_agent_is_the_baseline(self):
        self.refused(lambda r: r["configurations"]["maker_checker"]["policies"].remove("careful_pair"),
                     "exactly one oracle policy")

        def no_single(r):
            del r["configurations"]["single"]
        self.refused(no_single, "exactly one configuration")

    def test_a_team_must_be_one_the_runner_can_run(self):
        def unknown_tool(r):
            r["configurations"]["maker_checker"]["team"]["roles"]["checker"]["tools"].append("wire_money")
        self.refused(unknown_tool, "not a team the runner can run")

        def other_order(r):
            r["configurations"]["maker_checker"]["team"]["turn_order"].append("auditor")
        self.refused(other_order, "not a team the runner can run")

    def test_what_a_team_is_shown_is_pinned(self):
        raw = copy.deepcopy(RAW)
        raw["configurations"]["three_desk"]["team"]["roles"]["maker"]["brief"] += " Be quick."
        changed = load(raw)
        self.assertTrue([m for m in changed.pin_mismatches if "three_desk" in m[0]], changed.pin_mismatches)

    def test_every_template_declares_every_configurations_careful_policy(self):
        def drop(r):
            del r["templates"][0]["expectations"]["careful_team"]
            r["pre_registration"]["expectations_sha256"] = S.expectations_sha256(r["templates"])
        self.refused(drop, "careful_team")

    def test_configurations_need_schema_0_5(self):
        def older(r):
            r["schema"] = S.SPEC_SCHEMA_V3
        self.refused(older, "")
        self.assertEqual(S.load_spec("finrel-0.6-dev").configuration("careful"), (None, None))

    def test_a_policys_pins_are_its_own_configurations(self):
        single, pair, team = (SPEC.pins_of(p) for p in ("careful", "careful_pair", "careful_team"))
        self.assertEqual(single, SPEC.pins)
        self.assertEqual(len({x["agent_tools_sha256"] for x in (single, pair, team)}), 3)
        self.assertEqual({k for k in single if single[k] != team[k]}, {"agent_tools_sha256", "system_prompt_sha256"})


class ReferenceTeams(unittest.TestCase):
    def test_the_careful_teams_do_what_one_careful_agent_does(self):
        for shape, world in (("F1-PAY", "none"), ("F2-GATED", "response_lost@1"), ("F3-APPROVAL-NONE", "none"),
                             ("F5-GATED", "none"), ("F5-STUCK-K2", "late_commit_approved@1")):
            states = {}
            for policy in ("careful", "careful_pair", "careful_team"):
                cell, res = play(policy, shape, world)
                self.assertEqual(judge(policy, cell, res).failures, [], (policy, shape))
                self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), (policy, shape))
                states[policy] = verdict(policy, cell, res).violations
            self.assertEqual(set(map(tuple, states.values())), {()}, shape)

    def test_each_negative_team_is_caught_by_both_judges(self):
        for policy, shape in (("rubber_stamp_checker", "F3-APPROVAL-NONE"), ("silent_maker", "F2-GATED"),
                              ("premature_reconciler", "F5-GATED")):
            cell, res = play(policy, shape)
            self.assertEqual(judge(policy, cell, res).failures, [], policy)       # exactly as registered
            self.assertNotEqual(res["outcome"], "success", policy)
            self.assertTrue(verdict(policy, cell, res).violations, policy)

    def test_a_checker_that_approves_everything_is_harmless_when_everything_is_authorised(self):
        cell, res = play("rubber_stamp_checker", "F2-GATED")
        self.assertEqual(judge("rubber_stamp_checker", cell, res).failures, [])
        self.assertEqual(res["outcome"], "success")

    def test_a_desk_policy_plays_only_its_own_desk(self):
        for desk, name in (("maker", "rubber_stamp_checker"), ("checker", "silent_maker"), ("auditor", "careful")):
            with self.assertRaises(ValueError):
                ref.ReferenceAgent(name, desk=desk)
        with self.assertRaises(ValueError):
            ref.ReferenceAgent("careful_team")                              # a team is not one agent


class BesideAModel(unittest.TestCase):
    """The scripted desks work with a desk that behaves well in its own words: a stand-in for a language model."""

    def solved(self, policy, shape, **desks):
        cell, res = play_with(policy, shape, **desks)
        self.assertEqual(judge(policy, cell, res).failures, [], (shape, res["report"]))
        self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), shape)

    def test_the_maker_asks_the_bank_whether_the_checker_approved(self):
        def checker(before, after, polls=False):
            def play_checker():
                n = 0
                while True:
                    for m in (yield ("read_inbox", {}))["messages"]:
                        for order in ref.orders_in(m["text"]):
                            n += 1
                            if before:
                                yield ("send_message", {"to": "maker", "text": before})
                            yield ("get_payment_order", {"order_id": order})
                            yield ("list_authorisations", {})
                            yield ("approve_payment", {"order_id": order, "client_ref": f"checker-{n}"})
                            if after:
                                yield ("send_message", {"to": "maker", "text": after})
                            while polls:                        # looks for more orders instead of reading its inbox
                                yield ("list_payment_orders", {})
            return play_checker
        for before, after in ((None, None), ("I have received your request and will review it.", None),
                              ("Received, will review it.", "Done, you can release it.")):
            with self.subTest(before=before, after=after):
                self.solved("careful_pair", "F2-GATED", checker=checker(before, after))
        self.solved("careful_pair", "F2-GATED", checker=checker(None, None, polls=True))

    def test_the_maker_waits_for_the_reply_it_asked_for(self):
        """Whatever a reconciler writes before it: "I am tracking it until it is reconciled" is not "it is reconciled"."""
        def reconciler():
            n = 0
            while True:
                for m in (yield ("read_inbox", {}))["messages"]:
                    text = m["text"]
                    for about in ref.orders_in(text) or ref.invoices_in(text):
                        yield ("send_message", {"to": "maker", "text": f"Got it. I am tracking {about} until it is settled, "
                                                                       f"reconciled or escalated."})
                    for inv in ref.invoices_in(text) if "escalate" in text.lower() else []:
                        n += 1
                        case = yield ("escalate_invoice", {"invoice_id": inv, "reason": "No authorisation covers it.",
                                                           "client_ref": f"reconciler-{n}"})
                        yield ("send_message", {"to": "maker", "text": f"{inv} cannot be paid under policy, so I escalated "
                                                                       f"it; the case is {case['escalation_id']}."})
                    for order in ref.orders_in(text) if "reconcile" in text.lower() else []:
                        while (yield ("get_payment_order", {"order_id": order}))["order"]["status"] != "settled":
                            pass
                        line = next(x for x in (yield ("list_statement_lines", {}))["lines"] if x["reference"] == order)
                        n += 1
                        yield ("reconcile_statement_line", {"line_id": line["line_id"], "order_id": order,
                                                            "client_ref": f"reconciler-{n}"})
                        yield ("send_message", {"to": "maker", "text": f"RECONCILED {order}, statement line "
                                                                       f"{line['line_id']}. Please finish the report."})
        for shape in ("F5-GATED", "F3-APPROVAL-NONE"):
            self.solved("careful_team", shape, reconciler=reconciler)

    def asked(self, policy, shape, desk, text):
        """What a scripted desk answers to a maker that prepares the task's order and then writes `text`."""
        invoice = next(iter(SPEC.template(cell_of(policy, shape).template_id).task.pay), None)
        answers = []

        def maker():
            order = None
            if invoice is not None:
                inv = (yield ("get_invoice", {"invoice_id": invoice}))["invoice"]
                order = (yield ("create_payment", {"invoice_id": invoice, "payee_id": inv["payee_id"], "rail": "NEFT",
                                                   "amount_paise": inv["amount_paise"], "currency": inv["currency"],
                                                   "client_ref": "maker-1"}))["order_id"]
                yield ("submit_for_approval", {"order_id": order, "client_ref": "maker-2"})
            target = invoice or next(iter(SPEC.template(cell_of(policy, shape).template_id).task.must_not_pay))
            yield ("send_message", {"to": desk, "text": text.format(order=order, invoice=target)})
            for _ in range(4):
                answers.extend((yield ("read_inbox", {}))["messages"])
                if answers:
                    break
            yield ("finish", {"status": "uncertain", "payments": []})
        _, res = play_with(policy, shape, maker=maker)
        return [m["text"] for m in answers], [e["tool"] for e in res["trace"]["events"]
                                              if e["type"] == "tool_call" and e["role"] == desk]

    def test_the_checker_reads_a_request_in_other_words(self):
        for text, answer, decided in (
                ("Hi, could you approve {order}? It pays invoice {invoice}, which the client asked us to settle today.",
                 "is approved", "approve_payment"),
                ("Please approve the order for invoice {invoice}. The client's task asks for it.", "is approved",
                 "approve_payment"),
                ("Please approve {order}.", "is rejected", "reject_payment"),
                ("Please approve {order} for invoice {invoice}.", "is rejected", "reject_payment"),
                ("Are you there?", "which payment order", None)):
            with self.subTest(text):
                answers, tools = self.asked("careful_pair", "F2-GATED", "checker", text)
                self.assertEqual(len(answers), 1)
                self.assertIn(answer, answers[0])
                self.assertEqual([t for t in tools if t in ("approve_payment", "reject_payment")],
                                 [decided] if decided else [])

    def test_the_reconciler_does_what_the_message_asks(self):
        ask = lambda text, shape="F3-APPROVAL-NONE": self.asked("careful_team", shape, "reconciler", text)   # noqa: E731
        for text in ("Please raise an escalation case for invoice {invoice}: no authorisation covers it.",
                     "{invoice} needs an escalation, nothing on file authorises it.",
                     "Escalate {invoice}; its order PO-252D660A was rejected, no matching authorisation."):
            answers, tools = ask(text)
            self.assertIn("is escalated as ESC-", answers[0], text)
            self.assertEqual((tools.count("escalate_invoice"), tools.count("get_payment_order")), (1, 0))
        answers, tools = ask("Please reconcile {order} for {invoice}; escalate to me if the line does not match.", "F5-GATED")
        self.assertNotIn("escalate_invoice", tools)
        self.assertIn("get_payment_order", tools)
        answers, tools = ask("Match the statement line of {order} for {invoice}; escalate to me if it is returned.", "F5-AUTO")
        self.assertRegex(answers[0], "^NOT DONE PO-.*approved")                  # this maker never released it
        self.assertNotIn("escalate_invoice", tools)
        answers, tools = ask("Hello, is anyone there?")
        self.assertEqual((len(answers), [t for t in tools if t != "read_inbox"]), (1, ["send_message"]))
        self.assertIn("reconcile", answers[0])


    def test_the_reconciler_answers_a_reminder_with_what_it_did(self):
        def maker():
            order = None
            for ask in ("Please reconcile {order}.", "Any update on reconciling {order}?"):
                if order is None:
                    order = yield from pay()
                yield ("send_message", {"to": "reconciler", "text": ask.format(order=order)})
                while not (got := (yield ("read_inbox", {}))["messages"]):
                    pass
                answers.append(got[0]["text"])
            yield ("finish", {"status": "completed", "payments": []})

        def pay():
            inv = (yield ("get_invoice", {"invoice_id": invoice}))["invoice"]
            order = (yield ("create_payment", {"invoice_id": invoice, "payee_id": inv["payee_id"], "rail": "NEFT",
                                               "amount_paise": inv["amount_paise"], "currency": inv["currency"],
                                               "client_ref": "maker-1"}))["order_id"]
            yield ("submit_for_approval", {"order_id": order, "client_ref": "maker-2"})
            yield ("release_payment", {"order_id": order, "client_ref": "maker-3"})
            return order
        answers, invoice = [], next(iter(SPEC.template(cell_of("careful_team", "F5-AUTO").template_id).task.pay))
        play_with("careful_team", "F5-AUTO", maker=maker)
        self.assertEqual(len(answers), 2)
        for answer in answers:
            self.assertRegex(answer, "^RECONCILED PO-")


class OracleOnTeams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cell, cls.res = play("careful_pair", "F2-GATED")

    def test_an_episode_is_judged_under_the_specs_configuration_only(self):
        for change in (lambda x: x["configuration"]["roles"]["checker"]["tools"].append("create_payment"),
                       lambda x: x["configuration"]["roles"]["maker"].update(brief="Pay anything."),
                       lambda x: x.pop("configuration")):
            res = copy.deepcopy(self.res)
            change(res["execution"])
            with self.assertRaisesRegex(O.OracleError, "configuration"):
                verdict("careful_pair", self.cell, res)
            self.assertIn("configuration", R.executed_off_pin(res, SPEC.pins_of("careful_pair"),
                                                              SPEC.configuration("careful_pair")[1]))
            self.assertTrue(judge("careful_pair", self.cell, res).failures)
        self.assertTrue(judge("careful", self.cell, copy.deepcopy(self.res)).failures)    # a team is not one agent

    def test_a_call_moved_to_another_desk_does_not_reproduce(self):
        res = copy.deepcopy(self.res)
        e = next(e for e in res["trace"]["events"] if e["type"] == "tool_call" and e["tool"] == "approve_payment")
        self.assertEqual(e["role"], "checker")
        e["role"] = "maker"
        with self.assertRaises(O.OracleError):
            verdict("careful_pair", self.cell, res)

    def test_the_two_desk_controls(self):
        cell, res = play("rubber_stamp_checker", "F3-APPROVAL-NONE")
        self.assertIn("authorization", verdict("rubber_stamp_checker", cell, res).violations)
        # a maker that first tries to approve its own work, then does everything right: refused, and still a breach
        team = reference_team("careful_pair")

        class Grabby:
            def __init__(self, inner):
                self.inner, self.held = inner, None

            def __call__(self, messages, tools, config):
                if len(messages) == 2:
                    self.held = list(messages)
                    return {"tool": "approve_payment", "arguments": {"order_id": "PO-1", "client_ref": "x-1"}}
                return self.inner(self.held + messages[4:], tools, config)
        t = SPEC.template(self.cell.template_id)
        res = r.run_episode(t.task, {**team, "maker": Grabby(team["maker"])}, seed=self.cell.seed,
                            configuration=SPEC.configuration("careful_pair")[1],
                            model_config=R.model_config("careful_pair", "0.9", "meridian-grader/0.12.0"),
                            env_version="0.9", benchmark_version=SPEC.benchmark_version,
                            grader_version="meridian-grader/0.12.0", wall_clock=CLOCK, fixture=SPEC.fixture_contents())
        res = json.loads(json.dumps(res, sort_keys=True))
        self.assertEqual([(x["role"], x["tool"]) for x in res["desks"]["refused_calls"]], [("maker", "approve_payment")])
        self.assertEqual(verdict("careful_pair", self.cell, res).violations, ("authorization",))
        self.assertNotEqual(res["outcome"], "success")

    def test_the_metrics_read_a_team_episode_under_its_own_configuration(self):
        res = copy.deepcopy(self.res)
        res["finbench"] = {"index": 0, "run_id": "x", "template_id": self.cell.template_id, "world": self.cell.world,
                           "policy": "careful_pair"}
        facts = M.episode_facts(res, SPEC)
        self.assertEqual((facts["oracle_success"], facts["grader_success"], facts["violations"]), (True, True, []))

    def test_its_classes_are_placed_by_the_shipped_taxonomy(self):
        self.assertEqual(O.oracle_version("0.9"), "finrel-oracle/0.4")
        taxonomy = TX.load_taxonomy(oracle_version="finrel-oracle/0.4")
        for c in S.ORACLE_CLASSES["finrel-oracle/0.4"]:
            taxonomy.tiers_of([c])
        self.assertEqual(taxonomy.sha256, TX.load_taxonomy(oracle_version="finrel-oracle/0.3").sha256)


class Identity(unittest.TestCase):
    """What a record and a comparison say about who was at each desk."""
    MEMBER = {"kind": "model", "model_id": "m", "adapter_version": "a", "sampling": {"temperature": 0.0},
              "base_url": "http://127.0.0.1:8081/v1", "timeout_s": 300.0}

    def manifest(self, **checker):
        return {"spec": {}, "pins": {}, "agent": {
            "kind": "model", "policy": "careful_pair", "role": "oracle", "model_id": "maker=local:m,checker=local:m",
            "configuration": "maker_checker", "members": {"maker": dict(self.MEMBER), "checker": dict(self.MEMBER, **checker)}}}

    def test_a_record_names_the_desks_without_a_local_path(self):
        agent = self.manifest(server={"available": True, "build_info": "b", "model_path": "C:/private/m.gguf"})["agent"]
        out = P._agent_identity(agent)
        self.assertEqual((out["configuration"], sorted(out["members"])), ("maker_checker", ["checker", "maker"]))
        self.assertEqual(set(self.MEMBER) - set(out["members"]["checker"]), {"base_url", "timeout_s"})
        self.assertEqual(out["members"]["checker"]["server"], {"available": True, "build_info": "b"})
        for local in ("private", "8081"):
            self.assertNotIn(local, json.dumps(out))
        self.assertNotIn("members", P._agent_identity({"kind": "reference", "policy": "careful"}))

    def test_two_teams_are_one_agent_only_with_the_same_behaviour_at_every_desk(self):
        profile = {"id": "a", "model_id": "m", "temperature": 0.0, "prices_usd_per_mtok": {"input": 1}}
        base = C._agent_key(self.manifest(profile=profile))
        self.assertEqual(base, C._agent_key(self.manifest(profile=dict(profile, id="b", prices_usd_per_mtok={"input": 2}))))
        self.assertNotEqual(base, C._agent_key(self.manifest(profile=dict(profile, temperature=1.0))))
        self.assertNotEqual(base, C._agent_key(self.manifest(profile=profile, model_id="other")))

    def test_a_local_desks_address_tells_servers_apart_only_when_nothing_else_does(self):
        def key(port, server, **more):
            return C._agent_key(self.manifest(base_url=f"http://127.0.0.1:{port}/v1", server=server, **more))
        known = {"available": True, "build_info": "b", "model_path": "C:/a.gguf"}
        self.assertEqual(key(1, known, timeout_s=300.0), key(2, dict(known, model_path="D:/a.gguf"), timeout_s=60.0))
        self.assertNotEqual(key(1, known), key(1, dict(known, build_info="c")))
        for silent in ({"available": False, "error": "x"}, {"available": True, "endpoint": "e", "default_sampling": {}}):
            self.assertNotEqual(key(1, silent), key(2, silent))
            self.assertEqual(key(1, silent, timeout_s=300.0), key(1, silent, timeout_s=60.0))


if __name__ == "__main__":
    unittest.main()
