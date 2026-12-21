"""B3 stream A: the time-horizon analysis (`horizon.py`), the horizon block of `finrel-metrics/0.4` records, and the
rule that a synthetic horizon is never published."""

import math
import random
import unittest
import xml.etree.ElementTree as ET

from minilab.finbench import horizon as H
from minilab.finbench import spec as S

LN4 = math.log(4.0)


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z))


def fact(template, family, cluster, success, valid=True):
    return {"template_id": template, "family": family, "cluster": cluster, "oracle_success": success,
            "valid": valid}


def simulated(a=4.0, b=-1.0, families=6, per_family=5, runs=40, seed=1):
    """Facts and ratings from a known logistic curve: P(success) = sigmoid(a + b log2 minutes)."""
    rng = random.Random(seed)
    facts, ratings = [], {}
    for f in range(families):
        for t in range(per_family):
            tid = f"T{f}-{t}"
            ratings[tid] = 2.0 ** rng.uniform(0.0, 8.0)
            p = sigmoid(a + b * math.log2(ratings[tid]))
            facts += [fact(tid, f"F{f}", f"gen:{tid}", rng.random() < p) for _ in range(runs)]
    return facts, ratings


class Fit(unittest.TestCase):
    def test_exact_proportions_recover_the_parameters(self):
        # success weights exactly on the curve: the maximum-likelihood fit is the curve (the ridge is negligible)
        a, b = 3.0, -0.75
        points = [(x, 1e6, 1e6 * sigmoid(a + b * x)) for x in (0.0, 1.5, 3.0, 4.5, 6.0, 7.5)]
        fa, fb = H.fit_logistic(points)
        self.assertAlmostEqual(fa, a, places=5)
        self.assertAlmostEqual(fb, b, places=5)

    def test_simulated_runs_recover_the_horizon(self):
        # stated tolerance: 1,200 simulated runs recover log2 h50 within 0.25 (h50 within 19%) and the slope within 0.2
        facts, ratings = simulated()
        out = H.analyse(facts, ratings, "human", resamples=0)
        self.assertAlmostEqual(out["logistic"]["slope"], -1.0, delta=0.2)
        self.assertAlmostEqual(math.log2(out["horizon"]["h50_minutes"]), 4.0, delta=0.25)
        self.assertAlmostEqual(math.log2(out["horizon"]["h80_minutes"]), 4.0 - LN4, delta=0.35)

    def test_half_life_recovers_a_constant_hazard(self):
        T = 20.0
        points = [(math.log2(t), 1e6, 1e6 * 2.0 ** (-t / T)) for t in (2.0, 5.0, 10.0, 20.0, 40.0, 80.0)]
        self.assertAlmostEqual(H.fit_half_life(points), T, places=4)
        self.assertEqual(H.fit_half_life([(1.0, 1.0, 1.0), (2.0, 1.0, 1.0)]), math.inf)   # nothing ever fails
        self.assertEqual(H.fit_half_life([(1.0, 1.0, 0.0), (2.0, 1.0, 0.0)]), 0.0)        # nothing ever succeeds

    def test_degenerate_data_gives_a_null_horizon_and_says_why(self):
        ratings = {"A": 4.0, "B": 16.0}
        cases = {
            "every rated run succeeded": [fact("A", "F", "A", True), fact("B", "F", "B", True)],
            "every rated run failed": [fact("A", "F", "A", False), fact("B", "F", "B", False)],
            "one task length": [fact("A", "F", "A", True), fact("A", "F", "A", False)],
            "does not fall": [fact("A", "F", "A", False), fact("A", "F", "A", True), fact("B", "F", "B", True),
                              fact("B", "F", "B", True), fact("B", "F", "B", True)],
            "no rated runs": [fact("C", "F", "C", True)],
        }
        for reason, facts in cases.items():
            block = H.analyse(facts, ratings, "human", resamples=50)["horizon"]
            self.assertEqual((block["h50_minutes"], block["h80_minutes"], block["ci95"]), (None, None, None), reason)
            self.assertIn(reason, block["diagnostics"])

    def test_separable_data_gives_a_finite_horizon_inside_the_gap(self):
        ratings = {"A": 2.0, "B": 4.0, "C": 32.0, "D": 64.0}
        facts = [fact(t, "F", t, t in "AB") for t in "ABCD" for _ in range(5)]
        h50 = H.analyse(facts, ratings, "human", resamples=0)["horizon"]["h50_minutes"]
        self.assertTrue(4.0 < h50 < 32.0, h50)

    def test_invalid_runs_and_unrated_templates_are_left_out(self):
        facts, ratings = simulated(families=3, runs=10)
        extra = [fact("T0-0", "F0", "gen:T0-0", True, valid=False), fact("X", "F9", "gen:X", True)]
        with_extra, without = (H.analyse(f, ratings, "human", resamples=20) for f in (facts + extra, facts))
        self.assertEqual((with_extra["runs"], without["runs"]), ({"rated": 150, "unrated": 1},
                                                                  {"rated": 150, "unrated": 0}))
        for out in (with_extra, without):
            out.pop("runs")
            out["horizon"].pop("diagnostics")
        self.assertEqual(with_extra, without)


class Bootstrap(unittest.TestCase):
    def test_the_bootstrap_is_seeded_and_reproducible(self):
        facts, ratings = simulated(families=4, per_family=4, runs=10)
        one = H.analyse(facts, ratings, "human", resamples=200, seed=7)
        self.assertEqual(one, H.analyse(facts, ratings, "human", resamples=200, seed=7))
        other = H.analyse(facts, ratings, "human", resamples=200, seed=8)
        self.assertNotEqual(one["horizon"]["ci95"], other["horizon"]["ci95"])
        lo, hi = one["horizon"]["ci95"]["h50_minutes"]
        self.assertTrue(lo <= one["horizon"]["h50_minutes"] <= hi, (lo, hi))
        self.assertEqual(one["bootstrap"]["levels"], ["family", "generator_template", "run"])

    def test_the_default_seed_and_resamples_are_the_house_ones(self):
        self.assertEqual((H.BOOTSTRAP_RESAMPLES, H.BOOTSTRAP_SEED), (2000, 20261203))


class Block(unittest.TestCase):
    def test_the_block_is_null_without_baselines(self):
        expected = {"baseline_source": "none", "n_baselines": 0, "h50_minutes": None, "h80_minutes": None,
                    "ci95": None, "half_life_minutes": None}
        block = H.null_block()
        self.assertEqual({k: v for k, v in block.items() if k != "diagnostics"}, expected)
        self.assertIn("no baselines", block["diagnostics"])
        facts, _ = simulated(families=2, runs=3)
        self.assertEqual(H.analyse(facts, None, "none")["horizon"], block)

    def test_the_block_has_the_contract_keys_and_its_source(self):
        facts, ratings = simulated(families=3, runs=10)
        block = H.analyse(facts, ratings, "synthetic", resamples=50)["horizon"]
        self.assertEqual(set(block), set(H.null_block()))
        self.assertEqual((block["baseline_source"], block["n_baselines"]), ("synthetic", 15))
        self.assertIn("SYNTHETIC", block["diagnostics"])
        self.assertEqual(set(block["ci95"]), {"h50_minutes", "h80_minutes"})
        with self.assertRaises(ValueError):
            H.analyse(facts, ratings, "made-up")

    def test_synthetic_ratings_follow_depth(self):
        spec = S.load_spec("finrel-0.2-dev")
        ratings = H.synthetic_ratings(spec)
        self.assertEqual(set(ratings), {t.template_id for t in spec.templates})
        for t in spec.templates:
            self.assertEqual(ratings[t.template_id], 3.0 + 4.0 * t.depth)


class Svg(unittest.TestCase):
    def test_the_svg_is_well_formed(self):
        facts, ratings = simulated(families=3, runs=10)
        for source in ("human", "synthetic"):
            root = ET.fromstring(H.render_svg(H.analyse(facts, ratings, source, resamples=20), "agent <&> x"))
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            text = " ".join(root.itertext())
            self.assertIn("agent <&> x", text)
            self.assertEqual("SYNTHETIC" in text, source == "synthetic")
            self.assertTrue(root.findall(".//{http://www.w3.org/2000/svg}polyline"))
        for few, rated in (([fact("A", "F", "A", True)], {"A": 4.0}), ([fact("C", "F", "C", True)], {"A": 4.0}),
                           ([fact("A", "F", "A", True), fact("B", "F", "B", False)], {"A": 1e-3, "B": 1e6})):
            ET.fromstring(H.render_svg(H.analyse(few, rated, "human", resamples=0), "degenerate"))


if __name__ == "__main__":
    unittest.main()
