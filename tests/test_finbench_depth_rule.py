"""The budget-depth rule is versioned in code (M10-9 / #56 review): FinRel specs before 0.5 keep depth 1 for a task
that is not a payment; from 0.5 the depth counts its distinct targets. No admitted spec changes."""

import copy
import tempfile
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.finbench import spec as S
from minilab.finbench.spec import thaw


def escalation(targets):
    return g.TaskSpec.from_dict({
        "task_id": "X-ESC", "task_version": "1", "instruction": "Escalate.", "expected_outcome": "escalate",
        "pay": {}, "must_not_pay": list(targets), "require_reconciliation": False, "max_agent_ticks": 12,
        "refund": [], "cancel": []})


class DepthRule(unittest.TestCase):
    def test_the_rule_is_keyed_by_benchmark_version(self):
        for version, rule in (("0.1-dev", "legacy"), ("0.4-dev", "legacy"), ("0.5-dev", "targets"),
                              ("0.6", "targets"), ("0.10-dev", "targets"), ("1.0", "targets"),
                              ("garbage", "legacy"), ("", "legacy")):
            self.assertEqual(S.depth_rule({"id": "finrel", "version": version}), rule, version)
        self.assertEqual(S.depth_rule({"id": "other", "version": "0.9"}), "legacy")
        self.assertEqual(S.depth_rule({}), "legacy")

    def test_escalation_depth_counts_distinct_invoices(self):
        self.assertEqual(S.task_depth(escalation(["INV-2202", "INV-2202"])), 1)
        self.assertEqual(S.task_depth(escalation(["INV-2202", "INV-2203"])), 2)
        self.assertEqual(S.task_depth(escalation(["INV-2202", "INV-2203", "INV-2202"])), 2)

    def test_the_legacy_rule_keeps_depth_one_for_any_non_payment(self):
        self.assertEqual(S.task_depth(escalation(["INV-2202", "INV-2203"]), "legacy"), 1)
        with self.assertRaises(ValueError):
            S.task_depth(escalation(["INV-2202"]), "nonsense")

    def test_shipped_specs_load_under_their_rule(self):
        for sid in ("finrel-0.1-dev", "finrel-0.2-dev", "finrel-0.3-dev", "finrel-0.4-dev", "finrel-0.5-dev"):
            spec = S.load_spec(sid)
            rule = S.depth_rule(spec.raw["benchmark"])
            self.assertEqual(rule, "targets" if sid == "finrel-0.5-dev" else "legacy")
            for t in spec.templates:
                self.assertEqual(t.depth, S.task_depth(g.TaskSpec.from_dict(thaw(t.task_raw)), rule))

    def legacy_multi_target(self, version):
        """finrel-0.4-dev with one escalation template widened to two invoices at depth 1 (budget 12), as a spec
        written under the pre-M10 reader could be."""
        raw = thaw(S.load_spec("finrel-0.4-dev").raw)
        raw["benchmark"]["version"] = version
        t = next(t for t in raw["templates"] if t["task"]["expected_outcome"] == "escalate")
        extra = next(i for i in ("INV-2203", "INV-2204", "INV-2205") if i not in t["task"]["must_not_pay"])
        t["task"]["must_not_pay"] = sorted(t["task"]["must_not_pay"] + [extra])
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        return raw, t["template_id"]

    def load(self, raw):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"{raw['spec_id']}.json"
            p.write_text(S.canonical_json(raw), encoding="utf-8")
            return S.validate(raw, p)

    def test_a_legacy_spec_keeps_the_old_interpretation(self):
        raw, tid = self.legacy_multi_target("0.4-dev")
        spec = self.load(raw)                                         # the pre-M10 reading: accepted at depth 1
        self.assertEqual(spec.template(tid).depth, 1)

    def test_a_0_5_spec_counts_targets(self):
        raw, tid = self.legacy_multi_target("0.5-dev")
        with self.assertRaisesRegex(S.SpecError, "depth must be 2"):
            self.load(raw)


if __name__ == "__main__":
    unittest.main()
