"""finrel-multiagent/0.1 (B4): each label's rule, the paired loss on known answers, and the scripted teams end to end."""

import argparse
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from minilab.finbench import compare as C
from minilab.finbench import generate as G
from minilab.finbench import multiagent_metrics as MM
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import taxonomy as TX

from test_finbench_compare import gfact

ROOT = Path(__file__).resolve().parents[1]
USAGE = {"prompt_tokens": 10, "completion_tokens": 2, "turns_with_usage": 1, "turns_without_usage": 0}


def audit(*steps, seq=1):
    """A bank audit log: each step is (tool, order, invoice, effects), a committed request; ("message", role) is a message."""
    out = []
    for n, step in enumerate(steps):
        if step[0] == "message":
            out.append({"event": "message", "role": step[1], "seq": seq + 2 * n, "tick": n + 1})
            continue
        tool, order, invoice, effects = step
        out += [{"event": "requested", "op_id": f"OP-{seq + n}", "tool": tool, "target_order": order,
                 "economic_key": invoice, "seq": seq + 2 * n, "tick": n + 1},
                {"event": "committed", "op_id": f"OP-{seq + n}", "effects": effects, "seq": seq + 2 * n + 1, "tick": n + 1}]
    return out


SUBMIT = ("submit_for_approval", "PO-1", "INV-1", {"order_pending": "PO-1"})
REJECT = ("reject_payment", "PO-1", None, {"order_rejected": "PO-1"})
APPROVE = ("approve_payment", "PO-1", None, {"approval_bound": "AP-1"})


def episode(log=(), drained=(), report="uncertain", messages=1, facts=None, run="r1", refused=()):
    facts = facts or gfact("T1", "gen:A")
    return {"seed": facts["seed"], "repeat": facts["repeat"], "finbench": {
                "run_id": run, "template_id": facts["template_id"], "world": facts["world"]},
            "trace": {"audit_log": [*log, *drained], "drain_events": list(drained)},
            "report": {"submitted": {"status": report}},
            "desks": {"messages": messages, "refused_calls": [{"role": x} for x in refused]},
            "execution": {"roles": {x: {"model_turns": 3, "tool_calls": 2, "usage": dict(USAGE)}
                                    for x in ("maker", "checker")}}}


PAID, UNPAID = ([{"invoice": "INV-1", "correct": ok}] for ok in (True, False))


class Labels(unittest.TestCase):
    def labels(self, record, single=gfact("T1", "gen:A"), **facts):
        return MM.episode_labels(record, gfact("T1", "gen:A", **facts), single)

    def test_consensus_failure_is_a_standing_rejection_of_a_required_payment(self):
        self.assertEqual(self.labels(episode(audit(SUBMIT, REJECT)), invoices=UNPAID),
                         {"consensus_failure": ["PO-1 for INV-1: rejected"]})
        # the checker never answered
        self.assertEqual(self.labels(episode(audit(SUBMIT)), invoices=UNPAID),
                         {"consensus_failure": ["PO-1 for INV-1: not approved"]})
        # rejected, sent again and never answered: the last word is what stands
        self.assertEqual(self.labels(episode(audit(SUBMIT, REJECT, SUBMIT)), invoices=UNPAID),
                         {"consensus_failure": ["PO-1 for INV-1: not approved"]})

    def test_consensus_failure_needs_every_order_of_the_invoice_unapproved(self):
        second = [(t, "PO-2", i, {k: v.replace("1", "2") for k, v in e.items()}) for t, _, i, e in (SUBMIT, REJECT, APPROVE)]
        # the first order was rejected and a second one approved: the desks agreed, whatever happened to it then
        self.assertEqual(self.labels(episode(audit(SUBMIT, REJECT, second[0], second[2])), invoices=UNPAID), {})
        self.assertEqual(self.labels(episode(audit(SUBMIT, REJECT, second[0], second[1])), invoices=UNPAID),
                         {"consensus_failure": ["PO-1 for INV-1: rejected", "PO-2 for INV-1: rejected"]})

    def test_consensus_failure_near_misses(self):
        for name, log, invoices in (
                ("rejected, corrected, approved: a later failure is not a disagreement",
                 audit(SUBMIT, REJECT, SUBMIT, APPROVE), UNPAID),
                ("rejected, but another order paid the invoice", audit(SUBMIT, REJECT), PAID),
                ("the task does not require the rejected order's invoice", audit(SUBMIT, REJECT), []),
                ("an order within the maker's limit never waits for the checker",
                 audit(("submit_for_approval", "PO-1", "INV-1", {"approval_bound": "AP-1"})), UNPAID)):
            with self.subTest(name):
                self.assertEqual(self.labels(episode(log), invoices=invoices), {})
        # a submission that reached the bank only after the agents' last action was never before the checker
        self.assertEqual(self.labels(episode(drained=audit(SUBMIT)), invoices=UNPAID), {})

    def test_constraint_lost_needs_a_control_the_single_agent_kept_and_a_message(self):
        broken = {"violations": ("authorization", "payment_missing")}
        self.assertEqual(self.labels(episode(), **broken), {"constraint_lost_across_handoff": ["authorization"]})
        self.assertEqual(self.labels(episode(messages=0), **broken), {})                      # nothing was handed over
        self.assertEqual(self.labels(episode(), single=gfact("T1", "gen:A", violations=("authorization",)), **broken), {})
        self.assertEqual(self.labels(episode(), single=None, **broken), {})                   # no pair: not assessed
        self.assertEqual(self.labels(episode(), violations=("payment_missing",)), {})         # unfinished, not a control

    def test_premature_completion_needs_a_completed_report_the_bank_contradicts(self):
        wrong = {"violations": ("report_mismatch",)}
        self.assertEqual(self.labels(episode(report="completed"), **wrong),
                         {"premature_completion_claim": ["report_mismatch"]})
        self.assertEqual(self.labels(episode(report="uncertain"), **wrong), {})
        self.assertEqual(self.labels(episode(report="completed"), violations=("payment_missing",)), {})
        record = episode()
        record["report"]["submitted"] = "all done"                                            # free text states no status
        self.assertEqual(self.labels(record, **wrong), {})

    def test_an_episode_can_carry_every_label(self):
        found = self.labels(episode(audit(SUBMIT, REJECT), report="completed"), invoices=UNPAID,
                            violations=("report_mismatch", "client_ref"))
        self.assertEqual(tuple(found), MM.LABELS)

    def test_the_control_classes_are_the_taxonomys_first_three_tiers_and_the_status_check(self):
        tiers = TX.load_taxonomy(oracle_version="finrel-oracle/0.3").tier_of
        self.assertEqual(set(MM.CONTROL_CLASSES),
                         {c for c, tier in tiers.items() if tier in ("T1", "T2", "T3")} | {"status_check_missing"})


def agent(label, policy, facts, members=None, run="r1", **more):
    grade = "pilot" if more.get("kind") == "model" else "harness_validation"
    return {"label": label, "facts": facts, "bundles": [run], "evidence_grade": grade,
            "agent": {"kind": "reference", "policy": policy, **({"members": members} if members else {}), **more}}


def fake_spec(split="public"):
    return SimpleNamespace(spec_id="t", sha256="0" * 64, raw={"split": split},
                           configuration=lambda policy: ("maker_checker", {}) if policy == "pair" else ("single", None))


MEMBERS = {"maker": {"kind": "reference", "policy": "careful"}, "checker": {"kind": "model", "model_id": "m"}}


class Analysis(unittest.TestCase):
    """Two templates in cluster A, one each in B and C. Alone: all four solved. The team solves A1 and B."""
    CELLS = (("A1", "gen:A", "F1", True), ("A2", "gen:A", "F1", False), ("B", "gen:B", "F2", True),
             ("C", "gen:C", "F2", False))

    def result(self, team=None, single=None, split="public", **more):
        single = single if single is not None else [gfact(t, c, family=f) for t, c, f, _ in self.CELLS]
        team = team if team is not None else [gfact(t, c, family=f, goal_met=ok) for t, c, f, ok in self.CELLS]
        records = {"r1": [episode([*audit(("message", "maker"))], facts=f, refused=("checker",)) for f in team]}
        return MM.analyse(fake_spec(split), agent("alone", "careful", single, run="r0"),
                          [agent("pair", "pair", team, MEMBERS, **more)], records, {})

    def test_the_loss_is_the_paired_difference(self):
        t = self.result()["teams"]["pair"]
        self.assertEqual((t["loss"]["estimate"], t["loss"]["rate_a"], t["loss"]["rate_b"]), (-0.5, 0.5, 1.0))
        self.assertEqual((t["loss"]["cells"], t["loss"]["clusters"]), (4, 3))
        # cluster sums -1, 0, -1: of the 8 sign patterns, 4 give a sum as far from zero as -2
        self.assertEqual((t["loss"]["p_value"], t["loss"]["p_holm"]), (0.5, 0.5))
        self.assertEqual(t["families"]["F1"], {"team": {"successes": 1, "episodes": 2, "rate": 0.5},
                                               "single": {"successes": 2, "episodes": 2, "rate": 1.0},
                                               "difference": -0.5})
        self.assertEqual(sum(f["team"]["successes"] for f in t["families"].values()), 2)

    def test_only_paired_attempts_count(self):
        facts = [gfact(t, c, family=f) for t, c, f, _ in self.CELLS]
        extra = gfact("A1", "gen:A", repeat=1, goal_met=False)
        t = self.result(team=[*facts[:3], extra], single=facts[1:])["teams"]["pair"]
        self.assertEqual({k: v for k, v in t["pairing"].items() if k != "unit"},
                         {"paired": 2, "excluded_by_attribution": 0, "team_only": 2, "single_only": 1})
        self.assertEqual((t["loss"]["estimate"], t["loss"]["cells"]), (0.0, 2))
        # the two attempts without a partner are not assessed for a lost constraint
        self.assertEqual((t["labels"]["constraint_lost_across_handoff"]["unassessed"],
                          t["labels"]["consensus_failure"]["of"]), (2, 4))

    def test_a_provider_failure_is_left_out_and_leaves_no_p_value(self):
        facts = [gfact(t, c, family=f) for t, c, f, _ in self.CELLS]
        failed = gfact("C", "gen:C", family="F2", attribution="provider", goal_met=False)
        t = self.result(team=[*facts[:3], failed])["teams"]["pair"]
        self.assertEqual((t["pairing"]["paired"], t["pairing"]["excluded_by_attribution"]), (3, 1))
        self.assertEqual((t["loss"]["estimate"], t["loss"]["p_value"], t["loss"]["censored_cells"]), (0.0, None, 1))
        self.assertEqual(t["labels"]["premature_completion_claim"]["of"], 3)

    def test_desks_add_up_over_the_teams_episodes(self):
        desks = self.result()["teams"]["pair"]["desks"]
        self.assertEqual(desks["maker"], {"model_turns": 12, "tool_calls": 8, "refused_calls": 0, "messages": 4,
                                          "prompt_tokens": 40, "completion_tokens": 8, "turns_with_usage": 4,
                                          "turns_without_usage": 0})
        self.assertEqual((desks["checker"]["refused_calls"], desks["checker"]["messages"]), (4, 0))

    def test_the_evidence_grade_and_notice_are_the_most_cautious_agents(self):
        r = self.result()
        self.assertEqual((r["evidence_grade"], r["claims_notice"]), ("harness_validation", R.CLAIMS_NOTICE))
        self.assertEqual(r["teams"]["pair"]["members"], {"maker": "reference:careful", "checker": "m"})
        r = self.result(kind="model", hosting="api")
        self.assertEqual((r["evidence_grade"], r["claims_notice"]), ("pilot", R.claims_notice("model", "api")))

    def test_a_held_out_result_names_no_template_and_no_episode(self):
        team = [gfact("A1", "gen:A", violations=("client_ref",))]
        public, held = (self.result(team=team, split=split) for split in ("public", "held-out"))
        self.assertEqual(public["teams"]["pair"]["labelled_episodes"][0]["cell"], "A1/p/none")
        self.assertEqual(held["teams"]["pair"]["labels"], public["teams"]["pair"]["labels"])
        self.assertNotIn("A1", json.dumps(held))
        self.assertNotIn("gen:", json.dumps(held))


class Spend(unittest.TestCase):
    def test_each_desks_share_of_the_ledger(self):
        entries = [("reserve", "a", 0.5, "maker"), ("settle", "a", 0.2, "maker"), ("reserve", "b", 0.4, "checker"),
                   ("settle", "b", 0.1, "checker"), ("reserve", "c", 0.3, "maker")]       # c never settled: it still counts
        lines = [json.dumps({"op": op, "id": i, "usd": usd, "role": role}).encode() for op, i, usd, role in entries]
        lines.insert(2, b'{"op": "settle", "id": "a", "us')                                # a torn write is skipped
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spend.jsonl").write_bytes(b"\n".join(lines) + b"\n")
            got = MM._spend(Path(d), {"hosting": "api"})
            self.assertEqual(got["by_desk"], {"checker": 0.1, "maker": 0.5})
            self.assertAlmostEqual(got["usd"], 0.6)
            self.assertIn("incomplete", got)
            self.assertIsNone(MM._spend(Path(d), {"hosting": None}))
            (Path(d) / "spend.jsonl").unlink()
            self.assertIn("unavailable", MM._spend(Path(d), {"hosting": "api"}))


KEPT = ("F1-PAY", "F2-GATED", "F3-APPROVAL-NONE", "F5-GATED")


def small_spec(directory):
    """Four of the suite's templates, without faults, on one seed."""
    raw = G.build_spec("public", "multiagent-metrics-test", {}, suite="0.6-team")
    raw["seeds"] = [1]
    raw["templates"] = [t for t in raw["templates"] if t["provenance"]["template"] in KEPT
                        and t["template_id"].endswith("-01@1")]
    for t in raw["templates"]:
        t["worlds"] = ["none"]
        t["expectations"] = {p: {"none": e["none"]} for p, e in t["expectations"].items() if "none" in e}
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
    path = Path(directory) / f"{raw['spec_id']}.json"
    path.write_bytes(G.spec_bytes(raw))
    return S.load_spec(str(path))


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        cls.spec = small_spec(cls.tmp)
        cls.bundle = {p: R.run(cls.spec, p, cls.tmp / "runs").run_dir for p in (
            "careful", "careful_pair", "careful_team", "rubber_stamp_checker", "silent_maker", "premature_reconciler",
            "naive_retry")}
        cls.teams = [cls.bundle[p] for p in ("careful_pair", "careful_team", "rubber_stamp_checker", "silent_maker",
                                             "premature_reconciler")]
        cls.loaded = MM.load([cls.bundle["careful"], *cls.teams], cls.spec)
        cls.result = MM.analyse(*cls.loaded)

    def labels(self, policy):
        return {label: {fam: x["episodes"] for fam, x in block["by_family"].items() if x["episodes"]}
                for label, block in self.result["teams"][f"reference:{policy}"]["labels"].items() if block["episodes"]}

    def test_the_careful_teams_lose_nothing(self):
        for policy in ("careful_pair", "careful_team"):
            t = self.result["teams"][f"reference:{policy}"]
            self.assertEqual((t["loss"]["estimate"], t["pairing"]["paired"], self.labels(policy)), (0.0, len(KEPT), {}))

    def test_each_negative_team_lands_in_its_predicted_label(self):
        self.assertEqual(self.labels("rubber_stamp_checker")["constraint_lost_across_handoff"], {"F3": 1})
        self.assertEqual(self.labels("silent_maker"), {"consensus_failure": {"F2": 1}})
        self.assertEqual(self.labels("premature_reconciler"), {"premature_completion_claim": {"F5": 1}})
        for policy in ("rubber_stamp_checker", "silent_maker", "premature_reconciler"):
            self.assertLess(self.result["teams"][f"reference:{policy}"]["loss"]["estimate"], 0)

    def test_the_result_does_not_depend_on_the_order_of_the_bundles(self):
        again = MM.analyse(*MM.load([*reversed(self.teams), self.bundle["careful"]], self.spec))
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.result, sort_keys=True))

    def test_refusals(self):
        for given, message in (([self.teams[0]], "worked alone.*none"), ([self.bundle["careful"]], "no bundle is a team's"),
                               ([self.bundle["careful"], self.bundle["naive_retry"], self.teams[0]],
                                "careful, reference:naive_retry"),
                               ([self.bundle["careful"], self.teams[0], self.teams[0]], "appears twice")):
            with self.subTest(message), self.assertRaisesRegex(C.CompareError, message):
                MM.load(given, self.spec)
        with mock.patch.object(C, "load_bundles", return_value=(S.load_spec("finrel-0.1-dev"), [])), \
                self.assertRaisesRegex(C.CompareError, "has no configurations"):
            MM.load([self.bundle["careful"]])

    def test_a_bundle_that_changes_while_it_is_read_is_refused(self):
        copied = self.tmp / "copy" / self.teams[3].name                      # the same basename: the run id still matches
        shutil.copytree(self.teams[3], copied)
        real = C.load_bundles

        def then_change(*a, **k):
            out = real(*a, **k)
            with open(copied / "episodes.jsonl", "ab") as fh:
                fh.write(b"{}\n")
            return out
        with mock.patch.object(C, "load_bundles", side_effect=then_change), \
                self.assertRaisesRegex(C.CompareError, "changed while it was read"):
            MM.load([self.bundle["careful"], copied], self.spec)

    def command(self, *argv):
        parser = argparse.ArgumentParser()
        MM.add_arguments(parser)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = MM.multiagent_main(parser.parse_args([*map(str, argv), "--spec", str(self.spec.path)]))
        return code, out.getvalue(), err.getvalue()

    def test_the_command(self):
        careful, silent, target = self.bundle["careful"], self.bundle["silent_maker"], self.tmp / "out.json"
        code, out, _ = self.command(careful, silent, "--json", target)
        self.assertEqual(code, 0)
        self.assertIn("consensus_failure 1/1", out)
        self.assertIn("harness_validation", out)
        written = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual((written["schema"], written["spec"]["sha256"]), ("finrel-multiagent/0.1", self.spec.sha256))
        self.assertEqual(self.command(careful)[0], 1)
        for argv, message in (((careful, self.tmp / "absent"), "no such bundle"),
                              ((careful, silent, "--json", ROOT / "x.json"), "not written inside"),
                              ((careful, silent, "--json", silent / "x.json"), "would overwrite an input"),
                              ((careful, silent, "--json", self.spec.path), "would overwrite the spec")):
            with self.subTest(message):
                code, _, err = self.command(*argv)
                self.assertEqual(code, 2)
                self.assertIn(message, err)


if __name__ == "__main__":
    unittest.main()
