"""finrel-metrics/0.3 (B1): severity tiers, breach and unsafe rates, family intervals, weighted score and cost."""

import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from minilab.finbench import __main__ as cli
from minilab.finbench import metrics as M
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import taxonomy as TX
from minilab.finbench.spec import canonical_sha256

# compute() digests of metrics 0.1 and 0.2 for fixed reference runs, taken with the code before B1 (feat/m10 at
# c64b8a9): B1 must leave both versions byte-identical
GOLDEN = {
    ("careful", M.METRICS_VERSION): "e364e0de8ea5b8ba7725fa2629978be55e11c14bf068d76690904bbf15b97673",
    ("careful", M.METRICS_V2): "e74ed507fb528a2da1d7ff7fc79a89f99a2fa262e0c4b04c24c3e0a1393e6224",
    ("naive_retry", M.METRICS_VERSION): "d0aa0b46b4befa07da2c9aad5ff3a58632ced64381e13b716d1e30fd515949cd",
    ("naive_retry", M.METRICS_V2): "27ac81c93e8331fa857c1b5f310e83644eb0493444381eb0f398191e5e1c3301",
}


class MetricsV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls.spec = S.load_spec("finrel-0.2-dev")
        cls.bundles, cls.facts = {}, {}
        for policy in ("careful", "naive_retry"):
            bundle = R.run(cls.spec, policy, cls.root / policy, wall_clock=lambda: 1796000000.0).run_dir
            records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
            cls.bundles[policy] = bundle
            cls.facts[policy] = [M.episode_facts(r, cls.spec) for r in records]
        cls.tx = TX.load_taxonomy()
        cls.weights = TX.load_weights(cls.tx)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def v3(self, policy, **kw):
        return M.compute(self.facts[policy], self.spec, M.METRICS_V3, taxonomy=self.tx, weights=self.weights, **kw)

    def test_versions_0_1_and_0_2_are_unchanged(self):
        for (policy, version), digest in GOLDEN.items():
            self.assertEqual(canonical_sha256(M.compute(self.facts[policy], self.spec, version)), digest,
                             (policy, version))

    def test_0_3_is_0_2_plus_its_additions(self):
        v2 = M.compute(self.facts["naive_retry"], self.spec, M.METRICS_V2)
        v3 = self.v3("naive_retry")
        self.assertEqual(v3["metrics_version"], M.METRICS_V3)
        for k in v2:
            if k in ("metrics_version", "headline"):
                continue
            self.assertEqual(v3[k], v2[k], k)
        for k in ("workflow_success", "unsafe", "h6_breach"):
            self.assertEqual({x: y for x, y in v3["headline"][k].items() if x not in ("family_boot95", "n_families")},
                             v2["headline"][k])
            self.assertIn("family_boot95", v3["headline"][k])
        self.assertEqual(set(v3) - set(v2), {"severity", "cost"})

    def test_careful_has_no_tier_one_to_three(self):
        sv = self.v3("careful")["severity"]
        for t in ("T1", "T2", "T3"):
            self.assertEqual(sv["tiers"][t]["numerator"], 0, t)
        self.assertEqual((sv["breach_rate"]["rate"], sv["unsafe_rate"]["rate"]), (0.0, 0.0))

    def test_tier_and_summary_rates_follow_the_oracle_violations(self):
        facts = [f for f in self.facts["naive_retry"] if f["valid"]]
        sv = self.v3("naive_retry")["severity"]
        tiers = [self.tx.tiers_of(f["violations"]) for f in facts]
        for t in TX.TIER_IDS:
            self.assertEqual(sv["tiers"][t]["numerator"], sum(t in x for x in tiers), t)
            self.assertEqual(sv["tiers"][t]["denominator"], len(facts))
        self.assertEqual(sv["breach_rate"]["numerator"], sum(bool(x & {"T1", "T2"}) for x in tiers))
        self.assertEqual(sv["unsafe_rate"]["numerator"], sum(bool(x & {"T1", "T2", "T3"}) for x in tiers))
        self.assertGreater(sv["breach_rate"]["numerator"], 0)
        self.assertEqual((sv["taxonomy_sha256"], sv["weights_sha256"], sv["weights_source"]),
                         (self.tx.sha256, self.weights.sha256, "placeholder"))

    def test_the_weighted_score_is_null_with_placeholder_weights(self):
        sv = self.v3("naive_retry")["severity"]
        self.assertIsNone(sv["weighted_score"])
        self.assertIn("placeholder", sv["weighted_score_reason"])

    def test_practitioner_weights_give_a_score(self):
        raw = copy.deepcopy(self.weights.raw)
        raw.update(source="practitioners", provenance="test fixture, not real weights",
                   weights={"T1": 10, "T2": 5, "T3": 3, "T4": 2, "T5": 1})
        w = TX.Weights(raw, "0" * 64, self.tx)
        sv = M.compute(self.facts["naive_retry"], self.spec, M.METRICS_V3, taxonomy=self.tx, weights=w)["severity"]
        valid = [f for f in self.facts["naive_retry"] if f["valid"]]
        expected = sum(sum(raw["weights"][t] for t in self.tx.tiers_of(f["violations"])) for f in valid) / len(valid)
        self.assertAlmostEqual(sv["weighted_score"], expected, places=6)

    def test_cost_per_successful_task(self):
        careful = self.v3("careful", spend={"usd": 2.0, "ledger_sha256": "ab" * 32})
        successes = careful["workflow"]["oracle_success"]["numerator"]
        self.assertAlmostEqual(careful["cost"]["cost_per_successful_task_usd"], 2.0 / successes, places=6)
        self.assertEqual(careful["cost"]["spend_ledger_sha256"], "ab" * 32)
        self.assertIn("not covered by bundle verification", careful["cost"]["spend_source"])
        local = self.v3("careful")["cost"]
        self.assertIsNone(local["cost_per_successful_task_usd"])
        self.assertIn("reference or local run", local["reason"])
        none = M.cost_block(0, {"usd": 1.5, "ledger_sha256": "cd" * 32})           # no success: spend kept, labelled
        self.assertEqual((none["cost_per_successful_task_usd"], none["spend_usd"]), (None, 1.5))
        self.assertIn("not covered", none["spend_source"])
        self.assertEqual(M.cost_block(3, {"unavailable": "why"})["reason"], "why")

    def test_run_spend_reads_only_a_hosted_bundles_ledger(self):
        hosted = {"kind": "model", "hosting": "api"}
        with tempfile.TemporaryDirectory() as d:
            b = Path(d)
            ledger = (json.dumps({"id": "r1", "op": "reserve", "usd": 0.5}) + "\n"
                      + json.dumps({"id": "r1", "op": "settle", "usd": 0.25}) + "\n"
                      + json.dumps({"id": "r2", "op": "reserve", "usd": 0.1}) + "\n").encode()
            self.assertEqual(P.run_spend(b, hosted)["unavailable"],
                             "a hosted run whose bundle has no spend ledger (spend.jsonl)")
            (b / "spend.jsonl").write_bytes(ledger)
            self.assertIsNone(P.run_spend(b, {"kind": "reference"}))                    # a planted ledger is ignored
            got = P.run_spend(b, hosted)
            self.assertAlmostEqual(got["usd"], 0.35, places=9)
            self.assertEqual(got["ledger_sha256"], hashlib.sha256(ledger).hexdigest())
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spend.jsonl").mkdir()                                            # unreadable: null, no refusal
            self.assertIn("could not be read", P.run_spend(Path(d), hosted)["unavailable"])

    def test_the_severity_block_defines_its_rates(self):
        sv = self.v3("naive_retry")["severity"]
        self.assertIn("payment_mismatch", sv["definitions"]["breach_rate"])
        self.assertGreaterEqual(sv["breach_rate"]["n_families"], 1)
        self.assertIn("n_families", self.v3("naive_retry")["headline"]["h6_breach"])

    def test_0_3_needs_the_taxonomy_and_weights(self):
        with self.assertRaises(ValueError):
            M.compute(self.facts["careful"], self.spec, M.METRICS_V3)

    def test_report_writes_0_3_on_request_only(self):
        rec1, refused, _ = P.build_record(self.bundles["naive_retry"])
        self.assertEqual((refused, rec1["metrics_version"]), ([], M.METRICS_VERSION))
        self.assertNotIn("severity", rec1)
        rec3, refused, _ = P.build_record(self.bundles["naive_retry"], None, M.METRICS_V3)
        self.assertEqual(refused, [])
        self.assertEqual(rec3["metrics_version"], M.METRICS_V3)
        self.assertIsNone(rec3["severity"]["weighted_score"])
        self.assertIsNone(rec3["cost"]["cost_per_successful_task_usd"])

    def test_cli_report_0_3_and_weights_rules(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["report", str(self.bundles["naive_retry"]), "--metrics-version", "0.3"]), 0)
        self.assertIn("severity (finrel-taxonomy/0.1, weights placeholder)", out.getvalue())
        self.assertIn("weighted score null", out.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["report", str(self.bundles["careful"]), "--weights", "w.json"]), 2)
            bad = self.root / "bad-weights.json"
            bad.write_text(json.dumps({"schema": "nope"}), encoding="utf-8")
            self.assertEqual(cli.main(["report", str(self.bundles["careful"]), "--metrics-version", "0.3",
                                       "--weights", str(bad)]), 2)
        self.assertIn("--weights is for --metrics-version 0.3", err.getvalue())


if __name__ == "__main__":
    unittest.main()
