"""B3 stream A: the time-horizon analysis (`horizon.py`), the horizon block of `finrel-metrics/0.4` records, and the
rule that a synthetic horizon is never published."""

import contextlib
import io
import json
import math
import os
import random
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import horizon as H
from minilab.finbench import metrics as M
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import taxonomy as TX
from minilab.finbench.spec import canonical_sha256

LN4 = math.log(4.0)
SPEC = S.load_spec("finrel-0.2-dev")
# compute() digests of the released metrics versions for fixed reference runs of finrel-0.2-dev, taken with the code
# before B3 (feat/b3-analysis at 4884cb4; 0.1 and 0.2 equal test_finbench_metrics_v3's): B3 must not change them
GOLDEN = {
    ("careful", M.METRICS_VERSION): "e364e0de8ea5b8ba7725fa2629978be55e11c14bf068d76690904bbf15b97673",
    ("careful", M.METRICS_V2): "e74ed507fb528a2da1d7ff7fc79a89f99a2fa262e0c4b04c24c3e0a1393e6224",
    ("careful", M.METRICS_V3): "ca3fa75d0a3bf2f3dffed235d6f1b800be1ba18156ad6b0d6b90f30278857f39",
    ("naive_retry", M.METRICS_VERSION): "d0aa0b46b4befa07da2c9aad5ff3a58632ced64381e13b716d1e30fd515949cd",
    ("naive_retry", M.METRICS_V2): "27ac81c93e8331fa857c1b5f310e83644eb0493444381eb0f398191e5e1c3301",
    ("naive_retry", M.METRICS_V3): "63c7b7008b9b6a47de025aab9cc49bd1d5c6417c7900c162e9a1af64c40080ab",
}
_TMP = None
BUNDLES = {}


def setUpModule():
    # reference-policy bundles: free, local and deterministic
    global _TMP
    _TMP = tempfile.TemporaryDirectory()
    for policy in ("careful", "naive_retry"):
        BUNDLES[policy] = R.run(SPEC, policy, Path(_TMP.name) / "runs" / policy,
                                wall_clock=lambda: 1796000000.0).run_dir


def tearDownModule():
    _TMP.cleanup()


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z))


def fact(template, family, cluster, success, valid=True):
    return {"template_id": template, "family": family, "cluster": cluster, "grader_success": success,
            "oracle_success": success, "valid": valid}


def simulated(a=4.0, b=-1.0, families=6, per_family=5, runs=40, seed=1, lo=0.0, hi=8.0):
    """Facts and ratings from a known logistic curve: P(success) = sigmoid(a + b log2 minutes)."""
    rng = random.Random(seed)
    facts, ratings = [], {}
    for f in range(families):
        for t in range(per_family):
            tid = f"T{f}-{t}"
            ratings[tid] = 2.0 ** rng.uniform(lo, hi)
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

    def test_half_life_survives_the_smallest_duration(self):
        # review: hazard x 5e-324 underflowed to 0, and t / expm1(0) divided by zero
        self.assertTrue(0 < H.fit_half_life([(math.log2(5e-324), 1.0, 0.0), (0.0, 1.0, 1.0)]) < math.inf)
        facts = [fact("A", "F", "A", False), fact("B", "F", "B", True)]
        out = H.analyse(facts, {"A": 5e-324, "B": 1.0}, "human", resamples=0)       # a rising slope: no horizon
        self.assertIsNotNone(out["half_life"]["minutes"])

    def test_half_life_reaches_roots_far_from_a_minute(self):
        # review: the fixed log-hazard bracket [-60, 60] capped T near 7.9e25 minutes
        for T in (3e50, 1e-40):
            points = [(math.log2(t), 1e6, 1e6 * 2.0 ** (-t / T)) for t in (T / 8, T / 2, T, 2 * T, 4 * T)]
            self.assertAlmostEqual(H.fit_half_life(points) / T, 1.0, places=6, msg=T)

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

    def test_each_horizon_outside_the_rated_range_is_named(self):
        # review: rated 8 to 64 minutes, true h50 = 2^4.5 (inside) and h80 = 2^1.7 (below): only h80 is extrapolated
        facts, ratings = simulated(a=2.25, b=-0.5, runs=100, lo=3.0, hi=6.0)
        diagnostics = H.analyse(facts, ratings, "human", resamples=0)["horizon"]["diagnostics"]
        self.assertIn("h80 extrapolated", diagnostics)
        self.assertNotIn("h50 extrapolated", diagnostics)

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


    def test_a_run_succeeds_only_when_grader_and_oracle_both_accept_it(self):
        # the baseline store's rule for a human attempt (grader outcome success, no oracle violation)
        ratings = {"A": 2.0, "B": 64.0}
        runs = [fact("A", "F", "A", True), fact("B", "F", "B", False)]
        for field in ("grader_success", "oracle_success"):
            one_says_no = [dict(runs[0], **{field: False}), runs[1]]
            block = H.analyse(one_says_no, ratings, "human", resamples=0)["horizon"]
            self.assertIn("every rated run failed", block["diagnostics"], field)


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

    def test_an_unbounded_interval_end_is_null_never_zero(self):
        # review: three families, one where every run fails; a resample drawing only that family has an infinitely
        # short horizon, which must give a null lower end (unbounded), never 0 minutes
        ratings = {"A": 2.0, "B": 8.0, "C": 32.0}
        facts = ([fact("A", "F1", "A", i < 4) for i in range(5)] + [fact("B", "F2", "B", i < 2) for i in range(5)]
                 + [fact("C", "F3", "C", False) for _ in range(5)])
        ci = H.analyse(facts, ratings, "human", resamples=500)["horizon"]["ci95"]
        self.assertIsNone(ci["h50_minutes"][0])
        self.assertNotIn(0.0, ci["h50_minutes"] + ci["h80_minutes"])

    def test_intervals_do_not_depend_on_the_order_of_the_runs(self):
        # review: facts arrive in the order the bundles were given; the resample must not see that order
        facts, ratings = simulated(families=4, per_family=3, runs=8)
        for i, f in enumerate(facts):
            f.update(world="none", seed=i % 8, repeat=0, policy="p")
        for order in (facts[::-1], random.Random(3).sample(facts, len(facts))):
            self.assertEqual(H.analyse(order, ratings, "human", resamples=200),
                             H.analyse(facts, ratings, "human", resamples=200))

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

    def test_very_short_ratings_keep_positive_bin_edges(self):
        # review: edges rounded to six decimals became 0 below about 1e-6 minutes, and the figure took log2(0)
        rated = {"A": 1e-7, "B": 1e-6}
        out = H.analyse([fact("A", "F", "A", True), fact("A", "F", "A", False), fact("B", "F", "B", False)], rated,
                        "human", resamples=0)
        self.assertTrue(all(edge > 0 for b in out["bins"] for edge in b["minutes"]), out["bins"])
        ET.fromstring(H.render_svg(out, "short"))


class Ratings(unittest.TestCase):
    def test_a_ratings_file_is_checked(self):
        tid = SPEC.templates[0].template_id
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ratings.json"
            path.write_text(json.dumps({tid: 11.4}), encoding="utf-8")
            self.assertEqual(H.load_ratings(path, SPEC), {tid: 11.4})
            path.write_text(json.dumps({tid: 1e-7}), encoding="utf-8")
            self.assertEqual(H.load_ratings(path, SPEC), {tid: 1e-7})          # small and positive: accepted
            for bad in ([], {tid: 0}, {tid: -1.0}, {tid: True}, {tid: "5"}, {"NOT-A-TEMPLATE": 5.0}, {},
                        {tid: 1e308}):                                          # past 2^1000 minutes: no bin edge
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError, msg=bad):
                    H.load_ratings(path, SPEC)
            path.write_text('{"%s": NaN}' % tid, encoding="utf-8")
            with self.assertRaises(ValueError):
                H.load_ratings(path, SPEC)


class Provenance(unittest.TestCase):
    """Integration (B3): a horizon is labelled `human` only from validated finrel-baseline/0.1 records of this exact spec
    (the console's output); a plain ratings file cannot prove its origin and is labelled `ratings-file`, and neither it
    nor a synthetic horizon is ever published."""

    def records_dir(self, d, spec, minutes, other_spec=None):
        from minilab.finbench.baseline import store
        from minilab.finbench.spec import canonical_sha256
        tid = spec.templates[0].template_id
        for i, m in enumerate(minutes):
            rec = {"schema": store.SCHEMA, "spec": other_spec or spec.spec_id,
                   "spec_sha256": "0" * 64 if other_spec else spec.sha256, "instance": tid, "baseliner": f"B-{i + 1}",
                   "role": "payments operations, 3 years", "consent": True, "started_at": "2026-12-21T10:00:00Z",
                   "minutes": m, "outcome": "success", "oracle_violations": [],
                   "console_version": "finrel-baseline-console/0.1"}
            # the log the console would write: its last action is where the minutes end
            actions = {"schema": store.ACTIONS_SCHEMA, "seconds": m * 60,
                       "actions": [{"seq": 1, "t_s": m * 60, "tool": "finish", "arguments": {}}],
                       **{k: rec[k] for k in ("spec", "spec_sha256", "instance", "started_at", "console_version")}}
            store.save(dict(rec, actions_sha256=canonical_sha256(actions)), actions, d)
        return tid

    def test_records_give_human_ratings_and_a_ratings_file_does_not(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as d:
            tid = self.records_dir(Path(d), spec, [4.0, 9.0])
            ratings, source = H.ratings_and_source(H.BaselineRecords(Path(d)), spec)
            self.assertEqual((source, sorted(ratings)), ("human", [tid]))
            self.assertAlmostEqual(ratings[tid], 6.0)
            f = Path(d) / "ratings.json"
            f.write_text(json.dumps({tid: 6.0}), encoding="utf-8")
            self.assertEqual(H.ratings_and_source(f, spec)[1], "ratings-file")
        self.assertEqual(H.ratings_and_source(None, spec), (None, "none"))
        self.assertEqual(H.ratings_and_source("synthetic", spec)[1], "synthetic")

    def test_records_of_another_spec_are_not_this_specs_baselines(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as d:
            self.records_dir(Path(d), spec, [5.0], other_spec="finrel-0.6-dev")
            with self.assertRaisesRegex(ValueError, "no successful"):
                H.ratings_and_source(H.BaselineRecords(Path(d)), spec)

    def test_only_record_backed_horizons_could_be_published(self):
        from minilab.finbench import results as RS
        for source, publishable in (("human", True), ("none", True), ("synthetic", False), ("ratings-file", False)):
            self.assertEqual(RS._unpublishable({"metrics": {"horizon": {"baseline_source": source}}}) is None,
                             publishable, source)


class Records(unittest.TestCase):
    def test_released_metrics_versions_are_unchanged(self):
        tx = TX.load_taxonomy()
        weights = TX.load_weights(tx)
        for policy in ("careful", "naive_retry"):
            records, _ = R.parse_persisted((BUNDLES[policy] / "episodes.jsonl").read_bytes())
            facts = [M.episode_facts(r, SPEC) for r in records]
            for version in M.METRICS_VERSIONS:
                kw = {"taxonomy": tx, "weights": weights} if version == M.METRICS_V3 else {}
                self.assertEqual(canonical_sha256(M.compute(facts, SPEC, version, **kw)), GOLDEN[(policy, version)],
                                 (policy, version))

    def test_0_4_is_0_3_plus_a_null_horizon_block(self):
        bundle = BUNDLES["naive_retry"]
        # 0.2 shares 0.1's path through build_record; the golden digests cover every released version's metrics
        records = {v: P.build_record(bundle, None, v)[0] for v in (M.METRICS_VERSION, M.METRICS_V3, P.HORIZON_METRICS)}
        for version in (M.METRICS_VERSION, M.METRICS_V3):
            self.assertNotIn("horizon", records[version], version)
        v3, v4 = records[M.METRICS_V3], records[P.HORIZON_METRICS]
        self.assertEqual((v4["metrics_version"], v4["horizon"]), ("finrel-metrics/0.4", H.null_block()))
        self.assertEqual({k: v for k, v in v4.items() if k not in ("metrics_version", "horizon")},
                         {k: v for k, v in v3.items() if k != "metrics_version"})

    def test_a_record_horizon_from_synthetic_baselines(self):
        rec, refused, _ = P.build_record(BUNDLES["naive_retry"], None, P.HORIZON_METRICS, baselines="synthetic")
        self.assertEqual(refused, [])
        block = rec["horizon"]
        self.assertEqual(block["baseline_source"], "synthetic")
        self.assertIn("SYNTHETIC", block["diagnostics"])
        self.assertEqual(block["n_baselines"], len({f["template_id"] for f in self._facts("naive_retry")
                                                    if f["valid"]}))
        self.assertEqual(P.build_record(BUNDLES["naive_retry"], None, P.HORIZON_METRICS, baselines="synthetic")[0],
                         rec)                                                       # byte-deterministic
        with self.assertRaisesRegex(ValueError, "0.4"):
            P.build_record(BUNDLES["naive_retry"], None, M.METRICS_V3, baselines="synthetic")

    def _facts(self, policy):
        records, _ = R.parse_persisted((BUNDLES[policy] / "episodes.jsonl").read_bytes())
        return [M.episode_facts(r, SPEC) for r in records]

    def test_cli_report_0_4(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / BUNDLES["careful"].name                # the directory name is the run id
            shutil.copytree(BUNDLES["careful"], bundle)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["report", str(bundle), "--metrics-version", "0.4",
                                           "--synthetic-baselines"]), 0)
            self.assertIn("horizon (synthetic baselines", out.getvalue())
            self.assertIn("h50 null", out.getvalue())                 # careful: every run succeeded
            self.assertNotIn("h50 None", out.getvalue())
            record = json.loads((bundle / "record.json").read_text(encoding="utf-8"))
            self.assertEqual(record["horizon"]["baseline_source"], "synthetic")
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(["report", str(bundle), "--synthetic-baselines"]), 2)
            self.assertIn("--metrics-version 0.4", err.getvalue())

    def test_report_expands_a_home_relative_records_path(self):
        # review: a quoted "~" reached the check unexpanded while the store expanded it
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / BUNDLES["careful"].name
            shutil.copytree(BUNDLES["careful"], bundle)
            err = io.StringIO()
            with mock.patch.dict(os.environ, {"HOME": tmp, "USERPROFILE": tmp}), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = cli.main(["report", str(bundle), "--metrics-version", "0.4", "--baseline-records", "~"])
            self.assertEqual(code, 2)
            self.assertIn("the record this report writes", err.getvalue())

    def test_report_refuses_baselines_at_the_record_it_writes(self):
        # review: like --weights, neither baseline input may name <bundle>/record.json (or a folder holding it)
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / BUNDLES["careful"].name
            shutil.copytree(BUNDLES["careful"], bundle)
            for flag, target in (("--baselines", bundle / "record.json"), ("--baseline-records", bundle),
                                 ("--baseline-records", Path(tmp))):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = cli.main(["report", str(bundle), "--metrics-version", "0.4", flag, str(target)])
                self.assertEqual(code, 2, flag)
                self.assertIn("the record this report writes", err.getvalue(), (flag, target))
            self.assertFalse((bundle / "record.json").exists())


class Publication(unittest.TestCase):
    def _entry(self, root, record):
        entry = Path(root) / "ref-test-entry"
        entry.mkdir()
        data = P.record_bytes(record)
        (entry / "record.json").write_bytes(data)
        (entry / "entry.json").write_text(json.dumps({
            "entry_id": entry.name, "record_sha256": hashlib_sha256(data), "reexecuted": {"cells": 0, "matched": 0},
            "schema": SUB.ENTRY_SCHEMA, "submitted": "2026-12-21", "submitter": "test", "title": "test",
            "verification": "verified"}), encoding="utf-8")
        return entry

    def test_a_synthetic_horizon_is_never_published(self):
        synthetic = P.build_record(BUNDLES["careful"], None, P.HORIZON_METRICS, baselines="synthetic")[0]
        none = P.build_record(BUNDLES["careful"], None, P.HORIZON_METRICS)[0]
        with tempfile.TemporaryDirectory() as tmp:
            entry = self._entry(tmp, synthetic)
            with self.assertRaisesRegex(RES.ResultsError, "synthetic"):
                RES.load_entry(entry)
            with self.assertRaisesRegex(RES.ResultsError, "synthetic"):
                RES.build(Path(tmp))
            out = Path(tmp) / "out.json"
            with mock.patch.object(RES.build, "__defaults__", (Path(tmp),)), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(RES.main(["--check", "--out", str(out)]), 2)
                self.assertEqual(RES.main(["--out", str(out)]), 2)
            self.assertIn("synthetic", err.getvalue())
            self.assertFalse(out.exists())
            shutil.rmtree(entry)
            self.assertEqual(RES.load_entry(self._entry(tmp, none))["entry_id"], "ref-test-entry")   # a null block

    def test_a_synthetic_source_anywhere_in_a_record_is_refused(self):
        source = next(d for d in sorted(SUB.RESULTS_DIR.iterdir()) if d.is_dir())
        record = json.loads((source / "record.json").read_text(encoding="utf-8"))
        record["workflow"]["note"] = [{"baseline_source": "synthetic"}]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RES.ResultsError, "synthetic"):
                RES.load_entry(self._entry(tmp, record))

    def test_the_published_results_are_unchanged(self):
        self.assertEqual(RES.render(RES.build()), RES.OUTPUT.read_bytes().replace(b"\r\n", b"\n"))


class Command(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(["horizon", *map(str, argv)])
            except SystemExit as e:                                  # argparse
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_end_to_end_on_reference_bundles_with_synthetic_baselines(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, svg = Path(tmp) / "horizon.json", Path(tmp) / "svg"
            code, stdout, _ = self.run_cli(BUNDLES["careful"], BUNDLES["naive_retry"], "--synthetic-baselines",
                                           "--json", out, "--svg", svg)
            self.assertEqual(code, 0)
            self.assertIn("SYNTHETIC", stdout)
            self.assertIn("reference policies only", stdout)
            result = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual((result["schema"], result["baseline_source"]), ("finrel-horizon/0.1", "synthetic"))
            self.assertEqual(result["synthetic_formula"], "minutes = 3 + 4 x depth")
            self.assertEqual(set(result["agents"]), {"reference:careful", "reference:naive_retry"})
            for agent in result["agents"].values():
                self.assertEqual((agent["horizon"]["baseline_source"], agent["evidence_grade"]),
                                 ("synthetic", "harness_validation"))
            self.assertIn("every rated run succeeded", result["agents"]["reference:careful"]["horizon"]["diagnostics"])
            text = out.read_text(encoding="utf-8")
            for t in SPEC.templates:
                self.assertNotIn(t.template_id, text)                # no instance is named
            figures = sorted(svg.iterdir())
            self.assertEqual([f.name for f in figures], ["reference-careful.svg", "reference-naive_retry.svg"])
            for f in figures:
                self.assertIn("SYNTHETIC", " ".join(ET.fromstring(f.read_text(encoding="utf-8")).itertext()))
            # the same inputs give the same bytes
            again = Path(tmp) / "again.json"
            self.assertEqual(self.run_cli(BUNDLES["careful"], BUNDLES["naive_retry"], "--synthetic-baselines",
                                          "--json", again)[0], 0)
            self.assertEqual(again.read_bytes(), out.read_bytes())

    def test_one_agent_with_a_plain_ratings_file(self):
        # integration (B3): a plain ratings file cannot prove its origin, so it is `ratings-file`, never `human`
        with tempfile.TemporaryDirectory() as tmp:
            ratings = Path(tmp) / "ratings.json"
            ratings.write_text(json.dumps({t.template_id: 5.0 + i for i, t in enumerate(SPEC.templates)}),
                               encoding="utf-8")
            out = Path(tmp) / "h.json"
            code, stdout, _ = self.run_cli(BUNDLES["naive_retry"], "--baselines", ratings, "--json", out)
            self.assertEqual(code, 0)
            self.assertNotIn("SYNTHETIC", stdout)
            agent = json.loads(out.read_text(encoding="utf-8"))["agents"]["reference:naive_retry"]
            self.assertEqual(agent["horizon"]["baseline_source"], "ratings-file")

    def test_refusals(self):
        bundle = BUNDLES["careful"]
        self.assertEqual(self.run_cli(bundle)[0], 2)                                     # no baselines
        self.assertEqual(self.run_cli(bundle, "--synthetic-baselines", "--baselines", "x.json")[0], 2)
        inside = Path(H.__file__).resolve().parents[3] / "horizon-test.json"
        code, _, err = self.run_cli(bundle, "--synthetic-baselines", "--json", inside)
        self.assertEqual(code, 2)
        self.assertIn("git working tree", err)
        self.assertFalse(inside.exists())
        code, _, err = self.run_cli(bundle, "--synthetic-baselines", "--json", bundle / "manifest.json")
        self.assertEqual(code, 2)
        self.assertIn("overwrite an input", err)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "ratings.json"
            bad.write_text("[]", encoding="utf-8")
            code, _, err = self.run_cli(bundle, "--baselines", bad)
            self.assertEqual(code, 2)
            self.assertIn("ratings", err)
            self.assertEqual(self.run_cli(Path(tmp) / "missing", "--synthetic-baselines")[0], 2)

    def test_the_json_and_a_figure_never_share_a_path(self):
        # review: --json figures/<figure name> was written, then replaced by the figure
        with tempfile.TemporaryDirectory() as tmp:
            figures = Path(tmp) / "figures"
            figures.mkdir()
            code, _, err = self.run_cli(BUNDLES["naive_retry"], "--synthetic-baselines", "--svg", figures,
                                        "--json", figures / "reference-naive_retry.svg")
            self.assertEqual(code, 2)
            self.assertIn("--json", err)
            self.assertEqual(list(figures.iterdir()), [])                     # nothing written

    def test_a_figure_never_overwrites_an_input(self):
        # review: a ratings file inside the figure directory, named as a figure would be
        with tempfile.TemporaryDirectory() as tmp:
            figures = Path(tmp) / "figures"
            figures.mkdir()
            ratings = figures / "reference-naive_retry.svg"
            data = json.dumps({t.template_id: 5.0 + i for i, t in enumerate(SPEC.templates)}).encode("utf-8")
            ratings.write_bytes(data)
            code, _, err = self.run_cli(BUNDLES["naive_retry"], "--baselines", ratings, "--svg", figures,
                                        "--json", Path(tmp) / "h.json")
            self.assertEqual(code, 2)
            self.assertIn("overwrite an input", err)
            self.assertEqual(ratings.read_bytes(), data)
            self.assertFalse((Path(tmp) / "h.json").exists())             # refused before anything is written


def hashlib_sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    unittest.main()
