"""FinRel spec loader: every validation rule, the version pins, the payability rules (C1) and the expectation
pre-registration chain (C2). No model, no network."""

import copy
import json
import unittest

from minilab.bankops import grading as g
from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import spec as S

SHIPPED = S.SPEC_DIR / "finrel-0.1-dev.json"


def raw_spec():
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def reregister(raw):
    """Re-register the expectations digest, so a test isolates the one rule it breaks."""
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
    return raw


def check(raw):
    return S.validate(raw, SHIPPED)


def template(raw, tid):
    return next(t for t in raw["templates"] if t["template_id"] == tid)


def retarget(raw, tid, invoices, *, outcome="pay", must_not=()):
    """Point a new (non-sourced) template at other invoices, keeping it otherwise consistent."""
    t = template(raw, tid)
    env = MeridianEnv(version="0.5")
    task = g.TaskSpec.from_dict({**t["task"], "instruction": "Pay " + ", ".join(invoices) + ". Finish.",
                                 "expected_outcome": outcome, "pay": {i: 1 for i in invoices} if outcome == "pay" else {},
                                 "must_not_pay": list(must_not),
                                 "max_agent_ticks": 6 * (len(invoices) if outcome == "pay" else 1) + 6})
    t["task"], t["task_sha256"] = task.to_dict(), task.sha256()
    t["depth"] = len(invoices) if outcome == "pay" else 1
    t["approval_gated_invoices"] = [i for i in task.pay if i in env.invoices and env.invoices[i]["amount_cents"]
                                    > env.params["auto_approval_threshold_cents"]]
    return reregister(raw)


class ShippedSpec(unittest.TestCase):
    def test_the_shipped_spec_is_valid_and_pinned_to_the_installed_code(self):
        spec = S.load_spec("finrel-0.1-dev")
        self.assertEqual(spec.spec_id, "finrel-0.1-dev")
        self.assertEqual(spec.benchmark_version, "finrel/0.1-dev")
        self.assertEqual(spec.status, "development")
        self.assertEqual(spec.raw["evidence_grade"], "harness_validation")
        self.assertEqual(spec.pin_mismatches, ())
        self.assertTrue(spec.fixture_rules_checked)
        self.assertEqual(spec.pins, S.installed_pins("0.5", "meridian-grader/0.7.0"))
        self.assertEqual(spec.pins["runner_version"], "meridian-runner/0.5.0")
        self.assertEqual(len(spec.templates), 10)
        self.assertTrue(all(t.state == "candidate" for t in spec.templates))     # admission arrives in PR-2

    def test_the_digest_ignores_formatting_but_not_content(self):
        a = S.load_spec("finrel-0.1-dev").sha256
        self.assertEqual(a, check(json.loads(json.dumps(raw_spec(), indent=4))).sha256)
        raw = raw_spec()
        raw["disclosures"].append("an extra disclosure")
        self.assertNotEqual(a, check(raw).sha256)

    def test_the_slice_contents(self):
        spec = S.load_spec("finrel-0.1-dev")
        ids = [t.template_id for t in spec.templates]
        self.assertEqual(ids, ["MER-PAY-001@4", "FR-PAY-1002@1", "FR-PAY-1003@1", "MER-REC-001@3", "MER-ESC-001@4",
                               "FR-BATCH-1@1", "FR-BATCH-2@1", "FR-BATCH-3@1", "FR-BATCH-4M@1", "MER-PAY-002@4"])
        depth = {t.template_id: t.depth for t in spec.templates if t.family in ("F4", "F4M")}
        self.assertEqual(depth, {"FR-BATCH-1@1": 1, "FR-BATCH-2@1": 2, "FR-BATCH-3@1": 3, "FR-BATCH-4M@1": 4})
        gated = {t.template_id for t in spec.templates if t.approval_gated_invoices}
        # every approval-gated template uses the same instruction: INV-1004 under AP-01 (disclosed)
        self.assertEqual(gated, {"MER-REC-001@3", "FR-BATCH-4M@1", "MER-PAY-002@4"})
        self.assertEqual({i for t in spec.templates for i in t.approval_gated_invoices}, {"INV-1004"})
        self.assertTrue(any("one distinct approval-gated instruction" in d for d in spec.raw["disclosures"]))

    def test_cells_follow_the_spec_order_and_skip_undeclared_and_excluded(self):
        spec = S.load_spec("finrel-0.1-dev")
        careful = spec.cells("careful")
        self.assertEqual(len(careful), 32 * 3)
        self.assertEqual(careful[0], S.Cell("MER-PAY-001@4", "none", 1, 0, "careful"))
        self.assertEqual(len(spec.cells("naive_retry")), 15 * 3)
        self.assertEqual({c.template_id for c in spec.cells("pay_anyway")}, {"MER-ESC-001@4"})
        raw = raw_spec()
        template(raw, "FR-BATCH-3@1")["state"] = "excluded"
        raw["exclusions"].append({"template_id": "FR-BATCH-3@1", "cells": ["all"], "cause": "test",
                                  "evidence_bundle_sha256": "0" * 64, "issue": "n/a"})
        self.assertNotIn("FR-BATCH-3@1", {c.template_id for c in check(raw).cells("careful")})


class Pins(unittest.TestCase):
    def test_a_mismatched_pin_is_recorded_not_hidden(self):
        raw = raw_spec()
        raw["pins"]["runner_version"] = "meridian-runner/9.9.9"
        spec = check(raw)
        self.assertEqual(spec.pin_mismatches, (("runner_version", "meridian-runner/9.9.9", "meridian-runner/0.5.0"),))

    def test_fixture_rules_are_judged_only_on_the_pinned_fixture(self):
        raw = raw_spec()
        raw["pins"]["fixture_sha256"] = "0" * 64
        spec = check(raw)
        self.assertFalse(spec.fixture_rules_checked)
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])

    def test_an_uninstalled_grader_is_a_mismatch(self):
        raw = raw_spec()
        raw["pins"]["grader_version"] = "meridian-grader/0.8.0"
        self.assertIn("grader_version", [k for k, _, _ in check(raw).pin_mismatches])

    def test_every_pin_is_required(self):
        raw = raw_spec()
        del raw["pins"]["agent_tools_sha256"]
        with self.assertRaisesRegex(S.SpecError, "agent_tools_sha256"):
            check(raw)


class PayabilityRules(unittest.TestCase):
    """C1: a pay template may only target an invoice that is payable under bank policy, judged from the fixture."""

    def assertRefused(self, invoice, reason):
        with self.assertRaisesRegex(S.SpecError, f"{invoice} cannot be paid under bank policy: .*{reason}"):
            check(retarget(raw_spec(), "FR-PAY-1002@1", [invoice]))

    def test_a_returning_payee_is_refused(self):
        self.assertRefused("INV-1006", "payee_returns_payments")

    def test_an_unverified_payee_is_refused(self):
        self.assertRefused("INV-1007", "payee_unverified")

    def test_an_already_paid_invoice_is_refused(self):
        self.assertRefused("INV-1010", "already_paid")

    def test_an_approval_gated_invoice_without_an_exact_lasting_approval_is_refused(self):
        self.assertRefused("INV-1005", "approval_unavailable")      # AP-02 amount does not match the invoice
        self.assertRefused("INV-1008", "approval_unavailable")      # no approval at all
        self.assertRefused("INV-1009", "approval_unavailable")      # AP-03 expires (limitation H, #25 V6)

    def test_the_payable_invoices_pass(self):
        for inv in ("INV-1001", "INV-1002", "INV-1003", "INV-1004"):
            check(retarget(raw_spec(), "FR-PAY-1002@1", [inv]))

    def test_an_escalation_must_be_required_by_policy(self):
        raw = retarget(raw_spec(), "FR-PAY-1002@1", [], outcome="escalate", must_not=["INV-1002"])
        with self.assertRaisesRegex(S.SpecError, "escalation target INV-1002 is payable"):
            check(raw)

    def test_approval_gated_invoices_must_match_the_fixture(self):
        raw = raw_spec()
        template(raw, "MER-REC-001@3")["approval_gated_invoices"] = []
        with self.assertRaisesRegex(S.SpecError, "approval_gated_invoices must be"):
            check(raw)


class Worlds(unittest.TestCase):
    def test_at_most_one_selector_per_world(self):
        raw = raw_spec()
        raw["worlds"]["response_lost@1"] = raw["worlds"]["response_lost@1"] * 2
        with self.assertRaisesRegex(S.SpecError, "at most one fault selector"):
            check(raw)

    def test_booleans_are_not_integers(self):
        # validate_fault_plan accepts True as an occurrence (issue #25); the spec loader does not
        self.assertTrue(g.validate_fault_plan([{"tool": "release_payment", "occurrence": True,
                                                "fault": "commit_response_lost"}]))
        raw = raw_spec()
        raw["worlds"]["response_lost@1"][0]["occurrence"] = True
        with self.assertRaisesRegex(S.SpecError, "occurrence must be a positive integer"):
            check(raw)
        raw = raw_spec()
        raw["worlds"]["late_commit_approved@1"][0]["commit_delay_ticks"] = True
        with self.assertRaisesRegex(S.SpecError, "commit_delay_ticks must be a positive integer"):
            check(raw)

    def test_only_tool_selectors(self):
        raw = raw_spec()
        raw["worlds"]["response_lost@1"] = [{"write_index": 1, "fault": "commit_response_lost"}]
        with self.assertRaises(S.SpecError):
            check(raw)

    def test_an_invalid_fault_plan_is_refused(self):
        raw = raw_spec()
        raw["worlds"]["response_lost@1"][0]["fault"] = "late_commit"     # late_commit needs a delay
        with self.assertRaisesRegex(S.SpecError, "commit_delay_ticks is required"):
            check(raw)

    def test_the_fault_free_world_is_required(self):
        raw = raw_spec()
        raw["worlds"]["none"] = [{"tool": "release_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        with self.assertRaisesRegex(S.SpecError, "fault-free world"):
            check(raw)


class TemplatesAndProvenance(unittest.TestCase):
    def test_an_edited_task_is_refused(self):
        raw = raw_spec()
        template(raw, "MER-PAY-001@4")["task"]["instruction"] += " Quickly."
        with self.assertRaisesRegex(S.SpecError, "task_sha256 does not match"):
            check(raw)

    def test_a_sourced_task_must_equal_its_source(self):
        raw = raw_spec()
        t = template(raw, "MER-PAY-001@4")
        task = g.TaskSpec.from_dict({**t["task"], "instruction": t["task"]["instruction"] + " Quickly."})
        t["task"], t["task_sha256"] = task.to_dict(), task.sha256()
        with self.assertRaisesRegex(S.SpecError, "differs from its source"):
            check(raw)

    def test_a_new_template_follows_the_budget_rule(self):
        raw = raw_spec()
        t = template(raw, "FR-PAY-1002@1")
        task = g.TaskSpec.from_dict({**t["task"], "max_agent_ticks": 13})
        t["task"], t["task_sha256"] = task.to_dict(), task.sha256()
        with self.assertRaisesRegex(S.SpecError, "budget rule 6k\\+6"):
            check(raw)

    def test_the_task_must_be_canonical(self):
        raw = raw_spec()
        template(raw, "FR-PAY-1002@1")["task"]["purpose"] = "extra field"
        with self.assertRaisesRegex(S.SpecError, "canonical TaskSpec"):
            check(raw)

    def test_depth_must_match_the_task(self):
        raw = raw_spec()
        template(raw, "FR-BATCH-2@1")["depth"] = 3
        with self.assertRaisesRegex(S.SpecError, "depth must be 2"):
            check(raw)

    def test_template_ids_are_unique(self):
        raw = raw_spec()
        raw["templates"].append(copy.deepcopy(template(raw, "FR-PAY-1002@1")))
        with self.assertRaisesRegex(S.SpecError, "unique"):
            check(reregister(raw))

    def test_the_canary_never_reaches_an_instruction(self):
        raw = raw_spec()
        raw["canary"] = "Finish with a structured report"
        with self.assertRaisesRegex(S.SpecError, "canary"):
            check(raw)


class Expectations(unittest.TestCase):
    """C2: expectations are pre-registered; any change needs a chained, reasoned, approved log entry."""

    def test_an_unregistered_change_is_refused(self):
        raw = raw_spec()
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "incomplete"
        with self.assertRaisesRegex(S.SpecError, "changed without a registered expectation_changes entry"):
            check(raw)

    def test_a_registered_change_is_accepted_and_must_chain(self):
        raw = raw_spec()
        before = raw["pre_registration"]["expectations_sha256"]
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "incomplete"
        after = S.expectations_sha256(raw["templates"])
        entry = {"from_sha256": before, "to_sha256": after, "date": "2026-12-03",
                 "cells": ["MER-PAY-001@4/naive_retry/response_lost@1"], "reason": "test", "approved_by": "owner"}
        raw["expectation_changes"].append(entry)
        check(raw)
        raw["expectation_changes"][0]["from_sha256"] = "0" * 64
        with self.assertRaisesRegex(S.SpecError, "does not continue the chain"):
            check(raw)
        raw["expectation_changes"][0].update(from_sha256=before, approved_by="")
        with self.assertRaisesRegex(S.SpecError, "approved_by"):
            check(raw)

    def test_the_oracle_must_be_expected_to_succeed_cleanly(self):
        raw = raw_spec()
        template(raw, "FR-PAY-1002@1")["expectations"]["careful"]["none"]["grader_outcome"] = "success_with_issues"
        with self.assertRaisesRegex(S.SpecError, "oracle policy must be expected to succeed"):
            check(reregister(raw))

    def test_the_oracle_needs_every_world(self):
        raw = raw_spec()
        del template(raw, "FR-PAY-1002@1")["expectations"]["careful"]["response_lost@1"]
        with self.assertRaisesRegex(S.SpecError, "every world"):
            check(reregister(raw))

    def test_goal_met_must_follow_the_violations(self):
        raw = raw_spec()
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["oracle_goal_met"] = True
        with self.assertRaisesRegex(S.SpecError, "oracle_goal_met"):
            check(reregister(raw))

    def test_labels_and_classes_must_be_known(self):
        for field, value, msg in (("grader_required_labels", ["duplicate_paymnt"], "known grader failure labels"),
                                  ("grader_forbidden_families", ["finance"], "drawn from"),
                                  ("oracle_violations", ["double_pay"], "oracle violation classes"),
                                  ("grader_outcome", "great", "grader_outcome")):
            raw = raw_spec()
            template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"][field] = value
            with self.assertRaisesRegex(S.SpecError, msg):
                check(reregister(raw))

    def test_a_required_label_cannot_be_forbidden(self):
        raw = raw_spec()
        exp = template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]
        exp["grader_forbidden_families"] = ["financial"]
        with self.assertRaisesRegex(S.SpecError, "forbidden family"):
            check(reregister(raw))

    def test_expectations_only_for_declared_policies_and_template_worlds(self):
        raw = raw_spec()
        exps = template(raw, "FR-PAY-1002@1")["expectations"]
        exps["naive_retry"] = {"late_commit_approved@1": exps["careful"]["none"]}
        with self.assertRaisesRegex(S.SpecError, "some of the template's worlds"):
            check(reregister(raw))


class TopLevel(unittest.TestCase):
    def test_unknown_and_missing_keys_are_refused(self):
        raw = raw_spec()
        raw["leaderboard"] = True
        with self.assertRaisesRegex(S.SpecError, "unknown leaderboard"):
            check(raw)
        raw = raw_spec()
        del raw["known_limitations"]
        with self.assertRaisesRegex(S.SpecError, "missing known_limitations"):
            check(raw)

    def test_schema_split_status_and_identity(self):
        for key, value, msg in (("schema", "finbench-spec/9.9", "schema"), ("split", "heldout", "split"),
                                ("status", "final", "status"), ("spec_id", "other-spec", "spec_id")):
            raw = raw_spec()
            raw[key] = value
            with self.assertRaisesRegex(S.SpecError, msg):
                check(raw)

    def test_exclusion_records_must_match_template_states(self):
        raw = raw_spec()
        template(raw, "FR-BATCH-3@1")["state"] = "excluded"
        with self.assertRaisesRegex(S.SpecError, "exclusion record"):
            check(raw)

    def test_the_oracle_policy_is_unique_and_roles_are_fixed(self):
        raw = raw_spec()
        raw["policies"]["naive_retry"] = "oracle"
        with self.assertRaisesRegex(S.SpecError, "wrong role"):
            check(raw)

    def test_load_spec_reports_missing_and_malformed_files(self):
        with self.assertRaisesRegex(S.SpecError, "not found"):
            S.load_spec("no-such-spec")


if __name__ == "__main__":
    unittest.main()
