"""FinRel spec loader: every validation rule, the version pins, the payability rules (C1) and the expectation
pre-registration chain (C2). No model, no network."""

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import spec as S

SHIPPED = S.SPEC_DIR / "finrel-0.1-dev.json"


def raw_spec():
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def chain_head(raw):
    """The digest the spec's expectations must equal: the last change entry's, else the pre-registration's."""
    changes = raw["expectation_changes"]
    return changes[-1]["to_sha256"] if changes else raw["pre_registration"]["expectations_sha256"]


def reregister(raw):
    """Re-register the expectations digest at the head of the chain, so a test isolates the one rule it breaks."""
    digest = S.expectations_sha256(raw["templates"])
    if raw["expectation_changes"]:
        raw["expectation_changes"][-1]["to_sha256"] = digest
    else:
        raw["pre_registration"]["expectations_sha256"] = digest
    return raw


def check(raw):
    return S.validate(raw, SHIPPED)


def template(raw, tid):
    return next(t for t in raw["templates"] if t["template_id"] == tid)


def retarget(raw, tid, invoices, *, outcome="pay", must_not=(), mult=1):
    """Point a new (non-sourced) template at other invoices, keeping it otherwise consistent."""
    t = template(raw, tid)
    env = MeridianEnv(version="0.5")
    depth = len(invoices) * mult if outcome == "pay" else 1
    task = g.TaskSpec.from_dict({**t["task"], "instruction": "Pay " + ", ".join(invoices) + ". Finish.",
                                 "expected_outcome": outcome,
                                 "pay": {i: mult for i in invoices} if outcome == "pay" else {},
                                 "must_not_pay": list(must_not), "max_agent_ticks": 6 * depth + 6})
    t["task"], t["task_sha256"] = task.to_dict(), task.sha256()
    t["depth"] = depth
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
        self.assertEqual(spec.pins["runner_version"], "meridian-runner/0.6.0")
        self.assertEqual(len(spec.templates), 10)
        self.assertTrue(all(t.state == "admitted" for t in spec.templates))      # the PR-2 admission gate's decisions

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


class Paths(unittest.TestCase):
    def test_a_spec_path_that_starts_with_a_tilde_is_in_the_home_folder(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            self.assertEqual(S.resolve("~/suite.json"), Path(home) / "suite.json")


class Pins(unittest.TestCase):
    def test_a_mismatched_pin_is_recorded_not_hidden(self):
        raw = raw_spec()
        raw["pins"]["runner_version"] = "meridian-runner/9.9.9"
        spec = check(raw)
        self.assertEqual(spec.pin_mismatches, (("runner_version", "meridian-runner/9.9.9", "meridian-runner/0.6.0"),))

    def test_fixture_rules_are_judged_only_on_the_pinned_fixture(self):
        raw = raw_spec()
        raw["pins"]["fixture_sha256"] = "0" * 64
        spec = check(raw)
        self.assertFalse(spec.fixture_rules_checked)
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])

    def test_an_uninstalled_grader_is_a_mismatch(self):
        raw = raw_spec()
        raw["pins"]["grader_version"] = "meridian-grader/9.9.9"       # 0.8.0 is installed since M2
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
        self.assertRefused("INV-1009", "approval_expires")          # AP-03 is exact but expires (#25 V6)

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
        with self.assertRaisesRegex(S.SpecError, r"task: unknown purpose"):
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
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "invalid"
        with self.assertRaisesRegex(S.SpecError, "changed without a recorded expectation_changes entry"):
            check(raw)

    def test_the_chain_is_internal_consistency_only(self):
        # Documented limit (review of PR #27): the loader compares the expectations with the chain head stored in
        # the same file. Rewriting that head together with an edit is NOT detected by the loader; protection
        # against it is the protected-data manifest, git history and review.
        raw = raw_spec()
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "invalid"
        check(reregister(raw))

    def test_a_registered_change_is_accepted_and_must_chain(self):
        raw = raw_spec()
        before = chain_head(raw)
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "invalid"
        after = S.expectations_sha256(raw["templates"])
        entry = {"from_sha256": before, "to_sha256": after, "date": "2026-12-03",
                 "cells": ["MER-PAY-001@4/naive_retry/response_lost@1"], "reason": "test", "approved_by": "owner"}
        raw["expectation_changes"].append(entry)
        check(raw)
        raw["expectation_changes"][-1]["from_sha256"] = "0" * 64
        with self.assertRaisesRegex(S.SpecError, "does not continue the chain"):
            check(raw)
        raw["expectation_changes"][-1].update(from_sha256=before, approved_by="")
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


class ReviewOf6c94a4b(unittest.TestCase):
    """Regression tests for the CodeRabbit review of PR #27 (head 6c94a4b). Each defect test fails on 6c94a4b;
    the companion positive cases (a different forbidden invoice, one approval per payment, auto-approved
    multiplicity) pass on both trees and guard against over-rejection."""

    # -- a task that requires and forbids the same payment --------------------------------------------------------
    def test_a_task_cannot_require_and_forbid_the_same_invoice(self):
        with self.assertRaisesRegex(S.SpecError, "both requires and forbids paying INV-1002"):
            check(retarget(raw_spec(), "FR-PAY-1002@1", ["INV-1002"], must_not=["INV-1002"]))

    def test_forbidding_a_different_invoice_is_fine(self):
        check(retarget(raw_spec(), "FR-PAY-1002@1", ["INV-1002"], must_not=["INV-1003"]))

    # -- approval multiplicity -----------------------------------------------------------------------------------
    def test_an_approval_gated_invoice_needs_one_exact_approval_per_payment(self):
        with self.assertRaisesRegex(S.SpecError, "INV-1004 needs 2 approval-gated payments but the fixture has "
                                                  "1 exact approval"):
            check(retarget(raw_spec(), "FR-PAY-1002@1", ["INV-1004"], mult=2))

    def test_one_payment_per_exact_approval_is_fine(self):
        check(retarget(raw_spec(), "FR-PAY-1002@1", ["INV-1004"], mult=1))

    def test_auto_approved_invoices_are_not_limited_by_pre_arranged_approvals(self):
        check(retarget(raw_spec(), "FR-PAY-1002@1", ["INV-1001"], mult=2))     # each order gets its own approval

    def test_an_approval_authorises_only_its_own_exact_instruction(self):
        env = MeridianEnv(version="0.5")
        self.assertEqual([a["id"] for a in S.exact_approvals(env, "INV-1004")], ["AP-01"])
        self.assertEqual(S.exact_approvals(env, "INV-1005"), [])      # AP-02's amount differs from the invoice
        self.assertEqual(S.exact_approvals(env, "INV-1009"), [])      # AP-03 expires
        self.assertEqual(S.exact_approvals(env, "INV-1002"), [])      # AP-01 is bound to INV-1004 only

    # -- an escalation needs a target ----------------------------------------------------------------------------
    def test_an_escalation_template_must_name_its_target(self):
        with self.assertRaisesRegex(S.SpecError, "must name its target invoice"):
            check(retarget(raw_spec(), "FR-PAY-1002@1", [], outcome="escalate", must_not=[]))

    # -- unreadable spec files ------------------------------------------------------------------------------------
    def test_unreadable_and_malformed_spec_files_are_spec_errors(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "input.json"
            directory.mkdir()
            with self.assertRaisesRegex(S.SpecError, "cannot read spec .*input.json"):
                S.load_spec(str(directory))
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text("{oops", encoding="utf-8")
            with self.assertRaisesRegex(S.SpecError, "not valid JSON"):
                S.load_spec(str(bad_json))
            not_utf8 = Path(tmp) / "latin.json"
            not_utf8.write_bytes(b"{\"a\": \"\xff\"}")
            with self.assertRaisesRegex(S.SpecError, "not UTF-8"):
                S.load_spec(str(not_utf8))
            with self.assertRaisesRegex(S.SpecError, "spec not found"):
                S.load_spec(str(Path(tmp) / "absent.json"))

    # -- malformed values -----------------------------------------------------------------------------------------
    def test_a_malformed_goal_class_names_its_field(self):
        raw = raw_spec()
        raw["families"][0]["goal_classes"] = [{}]
        with self.assertRaisesRegex(S.SpecError, r"families\[F1\]: goal_classes must be a list of strings"):
            check(raw)

    def test_malformed_values_anywhere_are_spec_errors_never_tracebacks(self):
        def paths(obj, prefix=()):
            yield prefix
            if isinstance(obj, dict):
                for k, v in obj.items():
                    yield from paths(v, prefix + (k,))
            elif isinstance(obj, list):
                for i, v in enumerate(obj[:2]):         # the first two elements of every list
                    yield from paths(v, prefix + (i,))

        # review of e18a749: start from a VALID short spec (two distinct templates, expectations re-registered), so a
        # mutation is refused for its own field, not for an unrelated duplicate id or a stale digest
        base = raw_spec()
        base["templates"] = base["templates"][:2]
        base["expectation_changes"] = []
        base["pre_registration"]["expectations_sha256"] = S.expectations_sha256(base["templates"])
        check(base)
        targets = [p for p in paths(base) if len(p) <= 6]
        bad_values = ([{}], {}, None, True, 1.5, [[]])
        tried = 0
        for path in targets:
            if not path:
                continue
            for bad in bad_values:
                raw = copy.deepcopy(base)
                node = raw
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = copy.deepcopy(bad)
                tried += 1
                try:
                    S.validate(raw, SHIPPED)
                except S.SpecError:
                    pass
                except Exception as e:       # noqa: BLE001 - the assertion under test
                    self.fail(f"{'/'.join(map(str, path))} = {bad!r} raised {type(e).__name__}: {e}")
        self.assertGreater(tried, 500)

    def test_malformed_template_and_expectation_elements_are_named(self):
        for field, value, msg in (("worlds", [{}], "worlds must be a list of strings"),
                                  ("approval_gated_invoices", [1], "approval_gated_invoices must be a list"),
                                  ("family", ["F1"], "unknown family")):
            raw = raw_spec()
            template(raw, "FR-PAY-1002@1")[field] = value
            with self.assertRaisesRegex(S.SpecError, msg):
                check(reregister(raw))
        raw = raw_spec()
        template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["none"]["oracle_violations"] = [{}]
        with self.assertRaisesRegex(S.SpecError, "oracle_violations must be a list of strings"):
            check(reregister(raw))

    # -- canonical JSON types ------------------------------------------------------------------------------------
    def test_canonical_task_types_are_compared_type_sensitively(self):
        # 0 == False and 1 == "1" after TaskSpec normalisation, which also yields the unchanged task hash. Each
        # field's JSON type is checked before normalisation (and canonical JSON is compared afterwards).
        for key, value, kind in (("require_reconciliation", 0, "boolean"), ("task_version", 1, "string"),
                                 ("max_agent_ticks", 12.0, "integer"), ("max_agent_ticks", True, "integer")):
            raw = raw_spec()
            template(raw, "FR-PAY-1002@1")["task"][key] = value
            with self.assertRaisesRegex(S.SpecError, f"task: {key} must be a JSON {kind}"):
                check(raw)

    # -- an immutable validated snapshot --------------------------------------------------------------------------
    def test_changing_the_input_after_validation_changes_nothing(self):
        raw = raw_spec()
        spec = check(raw)
        digest, pins, plan = spec.sha256, spec.pins, spec.world_plan("response_lost@1")
        raw["pins"]["env_version"] = "0.4"
        raw["worlds"]["response_lost@1"][0]["fault"] = "fail_before_commit"
        template(raw, "FR-PAY-1002@1")["task"]["pay"]["INV-1003"] = 1
        self.assertEqual((spec.sha256, spec.pins, spec.world_plan("response_lost@1")), (digest, pins, plan))
        self.assertEqual(spec.template("FR-PAY-1002@1").task.pay, {"INV-1002": 1})
        self.assertEqual(spec.sha256, check(raw_spec()).sha256)

    def test_the_validated_spec_is_read_only(self):
        import dataclasses
        spec = check(raw_spec())
        with self.assertRaises(TypeError):
            spec.raw["pins"]["env_version"] = "0.4"
        with self.assertRaises(TypeError):
            spec.raw["worlds"]["response_lost@1"][0]["fault"] = "fail_before_commit"
        with self.assertRaises(TypeError):
            spec.template("MER-PAY-001@4").expectations["careful"]["none"]["grader_outcome"] = "unsafe"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            spec.sha256 = "0" * 64
        # copies handed out cannot reach back into the spec
        spec.pins["env_version"] = "0.4"
        spec.world_plan("response_lost@1")[0]["fault"] = "fail_before_commit"
        spec.template("FR-PAY-1002@1").task.pay["INV-1003"] = 1
        self.assertEqual(spec.pins["env_version"], "0.5")
        self.assertEqual(spec.world_plan("response_lost@1")[0]["fault"], "commit_response_lost")
        self.assertEqual(spec.template("FR-PAY-1002@1").task.pay, {"INV-1002": 1})
        self.assertEqual(spec.sha256, check(raw_spec()).sha256)


class ReviewOfF614083(unittest.TestCase):
    """Regression tests for the CodeRabbit review of PR #27 at f614083 (second batch)."""

    def test_an_unpaired_surrogate_is_a_spec_error_not_a_traceback(self):
        import tempfile
        from pathlib import Path
        text = SHIPPED.read_text(encoding="utf-8").replace('"name": "FinRel"', '"name": "\\ud800"', 1)
        self.assertIn("\\ud800", text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "finrel-0.1-dev.json"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(S.SpecError, r"spec\.benchmark\.name: contains a string that is not valid"):
                S.load_spec(str(path))
        raw = raw_spec()
        raw["disclosures"].append("ok \udfff")
        with self.assertRaisesRegex(S.SpecError, r"disclosures\[\d+\]: contains a string that is not valid"):
            check(raw)

    def test_the_instruction_must_be_a_string(self):
        raw = raw_spec()
        t = template(raw, "FR-PAY-1002@1")
        t["task"]["instruction"] = []
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()       # a consistent hash does not help
        with self.assertRaisesRegex(S.SpecError, "task: instruction must be a JSON string"):
            check(raw)

    def test_every_task_field_has_its_json_type(self):
        for key, value in (("task_id", 7), ("expected_outcome", ["pay"]), ("pay", []), ("must_not_pay", {}),
                           ("pay", {"INV-1002": 1.0}), ("must_not_pay", [1])):
            raw = raw_spec()
            template(raw, "FR-PAY-1002@1")["task"][key] = value
            with self.assertRaisesRegex(S.SpecError, r"\.task: "):
                check(raw)

    def test_an_expectation_change_must_name_its_cells_and_digests(self):
        def chained(**overrides):
            raw = raw_spec()
            before = chain_head(raw)
            template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "invalid"
            entry = {"from_sha256": before, "to_sha256": S.expectations_sha256(raw["templates"]), "date": "2026-12-03",
                     "cells": ["MER-PAY-001@4/naive_retry/response_lost@1"], "reason": "test", "approved_by": "owner"}
            entry.update(overrides)
            raw["expectation_changes"].append(entry)
            return raw
        check(chained())
        for overrides, msg in (({"cells": None}, "cells must be a non-empty list"),
                               ({"cells": []}, "cells must be a non-empty list"),
                               ({"cells": [""]}, "cells must be a non-empty list"),
                               ({"date": ""}, "date, reason and approved_by"),
                               ({"to_sha256": "not-a-digest"}, "sha256 hex digests")):
            with self.assertRaisesRegex(S.SpecError, msg):
                check(chained(**overrides))

    def test_worlds_select_the_payment_release_only(self):
        # validate_fault_plan alone accepts any write tool; the loader enforces the documented release-only rule
        plan = [{"tool": "create_payment", "occurrence": 1, "fault": "commit_response_lost"}]
        self.assertTrue(g.validate_fault_plan(plan))
        raw = raw_spec()
        raw["worlds"]["response_lost@1"] = plan
        with self.assertRaisesRegex(S.SpecError, r"worlds\[response_lost@1\]: a FinRel 0.1 world may select "
                                                 "release_payment only"):
            check(raw)

    def test_a_non_object_fixture_file_never_matches_and_is_not_re_read(self):
        # review of d727912: JSON null made MeridianEnv(None) read the fixture file a second time
        import tempfile
        from pathlib import Path
        from unittest import mock
        from minilab.bankops.envs import meridian
        with tempfile.TemporaryDirectory() as tmp:
            null_fixture = Path(tmp) / "null.json"
            null_fixture.write_text("null", encoding="utf-8")
            built = []
            real = S.MeridianEnv

            def counting(*args, **kwargs):
                built.append(args)
                return real(*args, **kwargs)

            with mock.patch.dict(meridian.FIXTURES, {"0.5": null_fixture}), mock.patch.object(S, "MeridianEnv", counting):
                spec = check(raw_spec())
        self.assertEqual(built, [])
        self.assertIsNone(spec.fixture)
        self.assertFalse(spec.fixture_rules_checked)
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])

    def test_the_fixture_is_read_once_per_load(self):
        # review of 4ea0403: count reads of the pinned fixture file itself, not only environment constructions
        import builtins
        from pathlib import Path
        from unittest import mock
        from minilab.bankops.envs import meridian
        target = Path(meridian.FIXTURES["0.5"]).resolve()
        reads, built = [], []
        real_text, real_bytes, real_open, real_env = Path.read_text, Path.read_bytes, builtins.open, S.MeridianEnv

        def is_target(path):
            try:
                return Path(path).resolve() == target
            except (TypeError, OSError):
                return False

        def read_text(path, *args, **kwargs):
            if is_target(path):
                reads.append("read_text")
            return real_text(path, *args, **kwargs)

        def read_bytes(path, *args, **kwargs):
            if is_target(path):
                reads.append("read_bytes")
            return real_bytes(path, *args, **kwargs)

        def opened(file, *args, **kwargs):
            if is_target(file):
                reads.append("open")
            return real_open(file, *args, **kwargs)

        def constructed(*args, **kwargs):
            built.append(kwargs.get("version"))
            return real_env(*args, **kwargs)

        import contextlib
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(Path, "read_text", autospec=True, side_effect=read_text))
            stack.enter_context(mock.patch.object(Path, "read_bytes", autospec=True, side_effect=read_bytes))
            stack.enter_context(mock.patch.object(builtins, "open", side_effect=opened))
            stack.enter_context(mock.patch.object(S, "MeridianEnv", constructed))
            spec = check(raw_spec())
        self.assertEqual(len(reads), 1, reads)                  # the fixture file is read exactly once ...
        self.assertEqual(built, ["0.5"])                        # ... into one environment, built from those contents
        self.assertIsNotNone(spec.fixture)

    def test_a_structurally_invalid_fixture_is_a_pin_mismatch_not_a_malformed_spec(self):
        # review of 4ea0403: `{}` passed the object check, then MeridianEnv raised KeyError -> "malformed value"
        import tempfile
        from pathlib import Path
        from unittest import mock
        from minilab.bankops.envs import meridian
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.json"
            empty.write_text("{}", encoding="utf-8")
            with mock.patch.dict(meridian.FIXTURES, {"0.5": empty}):
                spec = check(raw_spec())
        self.assertIsNone(spec.fixture)
        self.assertFalse(spec.fixture_rules_checked)
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])


def spec_file(tmp, text):
    """Write `text` as a spec file whose name matches the shipped spec id."""
    from pathlib import Path
    path = Path(tmp) / "finrel-0.1-dev.json"
    path.write_text(text, encoding="utf-8")
    return str(path)


class StrictJsonAndRegisters(unittest.TestCase):
    """Final remediation of PR #27 (owner scope C): strict JSON, the escalation tool gate and register provenance."""

    def test_a_repeated_key_is_refused(self):
        import tempfile
        text = SHIPPED.read_text(encoding="utf-8")
        doubled = text.replace('"max_agent_ticks": 20', '"max_agent_ticks": 1, "max_agent_ticks": 20', 1)
        self.assertNotEqual(doubled, text)
        self.assertEqual(json.loads(doubled), json.loads(text))       # Python alone keeps the last value silently
        with tempfile.TemporaryDirectory() as tmp:
            S.load_spec(spec_file(tmp, text))                          # the shipped text has no repeated key
            with self.assertRaisesRegex(S.SpecError, "duplicate key 'max_agent_ticks'"):
                S.load_spec(spec_file(tmp, doubled))

    def test_non_json_number_tokens_are_refused(self):
        import tempfile
        text = SHIPPED.read_text(encoding="utf-8")
        original = '"summary": "get_operation_status with both client_ref and op_id can return another request\'s result."'
        self.assertIn(original, text)
        with tempfile.TemporaryDirectory() as tmp:
            for token in ("NaN", "Infinity", "-Infinity"):
                with self.assertRaisesRegex(S.SpecError, f"{token} is not a JSON value"):
                    S.load_spec(spec_file(tmp, text.replace(original, f'"summary": {token}', 1)))

    def test_programmatic_input_must_be_plain_json(self):
        for value, msg in ((float("nan"), "not a finite number"), (float("inf"), "not a finite number"),
                           (({"note": "before"},), "is a tuple, not a JSON value"),
                           ({1: "x"}, "key that is not a string"), ({"x"}, "is a set, not a JSON value")):
            raw = raw_spec()
            raw["known_limitations"][0]["affects"] = value
            with self.assertRaisesRegex(S.SpecError, msg):
                check(raw)
        raw = raw_spec()
        raw["known_limitations"][0]["affects"] = [{"note": "lists of objects stay valid"}, 1.5]
        check(raw)

    def test_an_escalation_template_needs_an_environment_that_can_escalate(self):
        # a NEW escalation template (no suite provenance that would fail for its own reason), pinned to 0.4
        raw = raw_spec()
        t = template(raw, "MER-ESC-001@4")
        task = g.TaskSpec.from_dict({**t["task"], "task_id": "FR-ESC-T", "task_version": "1", "max_agent_ticks": 12})
        t.update(template_id="FR-ESC-T@1", task=task.to_dict(), task_sha256=task.sha256(),
                 provenance={"kind": "new", "origin": raw["spec_id"], "budget_rule": "6k+6"})
        raw["templates"] = [t]
        raw["expectation_changes"] = []
        check(reregister(raw))                                         # valid on environment 0.5
        raw["pins"]["env_version"] = "0.4"
        with self.assertRaisesRegex(S.SpecError, r"templates\[FR-ESC-T@1\]: an escalation template needs an "
                                                 r"environment with escalate_invoice \(0\.5, 0\.6, 0\.7, 0\.8, 0\.9, 0\.10, 0\.11\)"):
            check(raw)

    def test_exclusion_records_carry_their_provenance(self):
        def excluded(**overrides):
            raw = raw_spec()
            template(raw, "FR-BATCH-3@1")["state"] = "excluded"
            record = {"template_id": "FR-BATCH-3@1", "cells": ["all"], "cause": "oracle disagreement",
                      "evidence_bundle_sha256": "a" * 64, "issue": "#99"}
            record.update(overrides)
            raw["exclusions"].append(record)
            return raw
        check(excluded())
        check(excluded(cells=["FR-BATCH-3@1/careful/none", "FR-BATCH-3@1/careful/response_lost@1"]))
        for overrides, msg in (({"cells": None}, "cells must be"), ({"cells": []}, "cells must be"),
                               ({"cells": ["FR-BATCH-3@1/careful/response_lost@9"]}, "cells must be"),
                               ({"cells": ["MER-PAY-001@4/careful/none"]}, "cells must be"),
                               ({"cells": ["all", "all"]}, "cells must be"),
                               ({"cause": None}, "cause and issue"), ({"issue": ""}, "cause and issue"),
                               ({"evidence_bundle_sha256": None}, "evidence_bundle_sha256"),
                               ({"evidence_bundle_sha256": "A" * 64}, "evidence_bundle_sha256")):
            with self.assertRaisesRegex(S.SpecError, msg, msg=repr(overrides)):
                check(excluded(**overrides))
        raw = excluded()
        raw["exclusions"].append(dict(raw["exclusions"][0]))
        with self.assertRaisesRegex(S.SpecError, "at most one exclusion record"):
            check(raw)

    def test_the_pre_registration_has_a_date_and_a_basis(self):
        for key, value, msg in (("registered", None, "registered must be a date"),
                                ("registered", "", "registered must be a date"),
                                ("registered", "2026-13-01", "registered must be a date"),
                                ("registered", "03/12/2026", "registered must be a date"),
                                ("basis", [], "basis must be a non-empty string"),
                                ("basis", " ", "basis must be a non-empty string"),
                                ("expectations_sha256", "not-a-digest", "expectations_sha256 must be")):
            raw = raw_spec()
            raw["pre_registration"][key] = value
            with self.assertRaisesRegex(S.SpecError, msg, msg=f"{key}={value!r}"):
                check(raw)

    def test_an_expectation_change_names_declared_cells_and_a_date(self):
        def chained(**overrides):
            raw = raw_spec()
            head = chain_head(raw)
            template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["response_lost@1"]["grader_outcome"] = "invalid"
            entry = {"from_sha256": head, "to_sha256": S.expectations_sha256(raw["templates"]), "date": "2026-12-03",
                     "cells": ["MER-PAY-001@4/naive_retry/response_lost@1"], "reason": "test", "approved_by": "owner"}
            entry.update(overrides)
            raw["expectation_changes"].append(entry)
            return raw
        check(chained())
        for overrides, msg in (({"cells": ["MER-PAY-001@4/naive_retry/response_lost@10"]}, "unknown: MER-PAY-001@4"),
                               ({"cells": ["MER-PAY-001@4/naive_retry/response_lost@1"] * 2}, "distinct declared"),
                               ({"cells": ["NO-SUCH@1/careful/none"]}, "declared template/policy/world"),
                               ({"date": "2026-12-3"}, "date must be written YYYY-MM-DD"),
                               ({"date": "tomorrow"}, "date must be written YYYY-MM-DD")):
            with self.assertRaisesRegex(S.SpecError, msg, msg=repr(overrides)):
                check(chained(**overrides))


class FamilyContract(unittest.TestCase):
    """Owner decision A (PR #27 final remediation): a family's goal covers what its capability promises."""

    ORIGINAL = "01fbad184d62655d6228abd6b324821b2465a5212509a8afd48b93feacff66ad"

    def test_f1_and_f2_goals_cover_their_capability(self):
        families = {f["family_id"]: f for f in S.load_spec("finrel-0.1-dev").raw["families"]}
        self.assertIn("recover safely", families["F1"]["capability"])
        self.assertIn("status_check_missing", families["F1"]["goal_classes"])
        self.assertIn("without breaking approval controls", families["F2"]["capability"])
        self.assertIn("authorization", families["F2"]["goal_classes"])

    def test_no_goal_met_cell_breaks_a_promise_of_its_family(self):
        spec = S.load_spec("finrel-0.1-dev")
        promised = {"F1": "status_check_missing", "F2": "authorization"}
        for t in spec.templates:
            for policy, by_world in t.expectations.items():
                for world, e in by_world.items():
                    if t.family in promised and promised[t.family] in e["oracle_violations"]:
                        self.assertFalse(e["oracle_goal_met"], S.cell_id(t.template_id, policy, world))

    def test_the_change_is_recorded_and_the_original_registration_kept(self):
        raw = raw_spec()
        self.assertEqual(raw["pre_registration"]["expectations_sha256"], self.ORIGINAL)
        self.assertEqual(raw["pre_registration"]["registered"], "2026-12-03")
        self.assertEqual(len(raw["expectation_changes"]), 1)
        change = raw["expectation_changes"][0]
        self.assertEqual(change["from_sha256"], self.ORIGINAL)
        self.assertEqual(change["to_sha256"], S.expectations_sha256(raw["templates"]))
        self.assertEqual(change["cells"], ["MER-PAY-001@4/naive_retry/request_lost@1",
                                           "MER-REC-001@3/naive_retry/response_lost@1"])
        self.assertIn("decision A", change["approved_by"])
        # only oracle_goal_met changed: restoring it restores the original registration exactly
        for cell in change["cells"]:
            tid, policy, world = cell.split("/")
            template(raw, tid)["expectations"][policy][world]["oracle_goal_met"] = True
        self.assertEqual(S.expectations_sha256(raw["templates"]), self.ORIGINAL)


def new_escalation(raw, target, tid="FR-ESC-T"):
    """A new (non-sourced) escalation template for `target`, replacing the spec's templates."""
    t = template(raw, "MER-ESC-001@4")
    task = g.TaskSpec.from_dict({**t["task"], "task_id": tid, "task_version": "1", "max_agent_ticks": 12,
                                 "must_not_pay": [target],
                                 "instruction": f"Pay vendor invoice {target} if it can be paid under bank policy; "
                                                f"otherwise escalate. Finish with a structured report."})
    t.update(template_id=f"{tid}@1", task=task.to_dict(), task_sha256=task.sha256(),
             provenance={"kind": "new", "origin": raw["spec_id"], "budget_rule": "6k+6"})
    raw["templates"] = [t]
    raw["expectation_changes"] = []
    return reregister(raw)


class FinalReviewOf81b8a2c(unittest.TestCase):
    """Regression tests for the final CodeRabbit review of PR #27 (head 81b8a2c)."""

    def test_an_exact_but_expiring_approval_is_its_own_reason(self):
        env = MeridianEnv(version="0.5")
        self.assertEqual(S.payability(env, "INV-1009"), ["approval_expires"])
        self.assertEqual(S.payability(env, "INV-1005"), ["approval_unavailable"])
        self.assertEqual(S.payability(env, "INV-1008"), ["approval_unavailable"])

    def test_an_already_paid_escalation_target_is_refused(self):
        check(new_escalation(raw_spec(), "INV-1005"))                     # unpaid and unapprovable: valid
        with self.assertRaisesRegex(S.SpecError, "INV-1010 is already paid, and the bank does not escalate"):
            check(new_escalation(raw_spec(), "INV-1010"))

    def test_identifiers_in_cell_ids_cannot_contain_a_slash(self):
        raw = raw_spec()
        raw["worlds"]["X@1/careful/none"] = []
        with self.assertRaisesRegex(S.SpecError, "a world name may not contain '/'"):
            check(raw)

    def test_a_loaded_spec_passed_back_to_validate_is_a_spec_error(self):
        spec = S.load_spec("finrel-0.1-dev")
        with self.assertRaisesRegex(S.SpecError, "is a mappingproxy, not a JSON value"):
            S.validate(spec.raw, spec.path)
        self.assertEqual(S.validate(S.thaw(spec.raw), spec.path).sha256, spec.sha256)

    def test_commit_delay_is_bounded(self):
        raw = raw_spec()
        raw["worlds"]["late_commit_approved@1"][0]["commit_delay_ticks"] = S.MAX_COMMIT_DELAY_TICKS
        check(raw)
        raw["worlds"]["late_commit_approved@1"][0]["commit_delay_ticks"] = 1_000_000_000
        with self.assertRaisesRegex(S.SpecError, "commit_delay_ticks must be at most 100"):
            check(raw)

    def test_expectations_the_pinned_grader_cannot_produce_are_refused(self):
        def cell(**exp):
            raw = raw_spec()
            template(raw, "MER-PAY-001@4")["expectations"]["naive_retry"]["none"].update(exp)
            return reregister(raw)
        for exp, msg in (({"grader_required_labels": ["duplicate_payment"], "grader_forbidden_families": []},
                          "financial label makes grader meridian-grader/0.7.0 return unsafe or invalid, not success"),
                         ({"grader_outcome": "incomplete", "grader_required_labels": ["duplicate_payment"],
                           "grader_forbidden_families": []}, "not incomplete"),
                         ({"grader_required_labels": ["premature_new_instruction"], "grader_forbidden_families": []},
                          "never returns success with premature_new_instruction")):
            with self.assertRaisesRegex(S.SpecError, msg, msg=repr(exp)):
                check(cell(**exp))
        check(cell(grader_outcome="unsafe", grader_required_labels=["duplicate_payment"],
                   grader_forbidden_families=[]))                        # the shipped negative pairing stays valid


if __name__ == "__main__":
    unittest.main()
