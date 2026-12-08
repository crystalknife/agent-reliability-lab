"""finrel-analysis/0.1 (M5) on synthetic data with known answers, and on a real reference run."""

import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from minilab.finbench import analysis as AN
from minilab.finbench import run as R
from minilab.finbench import spec as S

ROOT = Path(__file__).resolve().parent.parent


class PassHatK(unittest.TestCase):
    def test_known_answers(self):
        # 4 attempts, 2 successes: pass^1 = 1/2, pass^2 = C(2,2)/C(4,2) = 1/6, pass^3 = 0
        cells = {"a": [True, True, False, False]}
        self.assertEqual([AN.pass_hat_k(cells, k)["value"] for k in (1, 2, 3)], [0.5, round(1 / 6, 6), 0.0])
        # averaged over cells; a cell with fewer attempts than k is skipped, never padded
        cells = {"a": [True, True], "b": [True, False], "c": [True]}
        self.assertEqual(AN.pass_hat_k(cells, 2), {"k": 2, "cells": 2, "cells_skipped": 1, "value": 0.5})
        self.assertEqual(AN.pass_hat_k({"c": [True]}, 2)["value"], None)
        with self.assertRaises(ValueError):
            AN.pass_hat_k(cells, 0)


class ICC(unittest.TestCase):
    def test_known_answers(self):
        self.assertEqual(AN.icc_oneway({"a": [1, 1], "b": [0, 0]}), 1.0)        # all variance between templates
        self.assertEqual(AN.icc_oneway({"a": [1, 0], "b": [1, 0]}), -1.0)       # none between, all within
        # unbalanced groups, by hand: grand mean 0.4; SSB = 3(2/3 - 0.4)^2 + 2(0.4)^2 = 8/15, MSB = 8/15;
        # SSW = 2/3, MSW = 2/9; k0 = (5 - 13/5) / 1 = 2.4; ICC = (8/15 - 2/9) / (8/15 + 1.4 * 2/9) = 7/19
        self.assertEqual(AN.icc_oneway({"a": [1, 1, 0], "b": [0, 0]}), round(7 / 19, 6))
        for undefined in ({"a": [1, 0]}, {"a": [1], "b": [0]}, {"a": [1, 1], "b": [1, 1]}):
            self.assertIsNone(AN.icc_oneway(undefined))

    def test_a_deterministic_reference_run(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as tmp:
            bundle = R.run(spec, "careful", Path(tmp)).run_dir
            records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
        out = AN.summarise(records, ks=(1, 2))
        self.assertEqual(out["episodes"], len(spec.cells("careful")))
        self.assertEqual([p["value"] for p in out["pass_hat_k"]], [1.0, None])   # one attempt per cell: no pass^2
        self.assertIsNone(out["icc_success_by_template"])                         # every episode succeeds


class Pooling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        spec = S.load_spec("finrel-0.2-dev")
        cls.careful = R.run(spec, "careful", tmp / "a").run_dir
        cls.careful2 = R.run(spec, "careful", tmp / "b").run_dir
        cls.naive = R.run(spec, "naive_retry", tmp / "c").run_dir

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_cli(self, *bundles):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = AN.main([str(b) for b in bundles])
        return code, out.getvalue(), err.getvalue()

    def test_two_runs_of_one_setup_pool_into_two_attempts_per_cell(self):
        code, out, _ = self.run_cli(self.careful, self.careful2)
        self.assertEqual(code, 0)
        self.assertEqual([p["value"] for p in json.loads(out)["pass_hat_k"]][:2], [1.0, 1.0])

    def test_different_agents_or_a_repeated_bundle_are_never_pooled(self):
        code, _, err = self.run_cli(self.careful, self.naive)
        self.assertEqual(code, 2)
        self.assertIn("never pooled", err)
        code, _, err = self.run_cli(self.careful, self.careful)
        self.assertEqual(code, 2)
        self.assertIn("appears twice", err)

    def test_identity_is_the_planned_observation_and_the_cohort_ignores_the_seed_selection(self):
        twin = [{"finbench": {"run_id": "r", "index": i, "template_id": "t", "world": w}, "episode_id": "same",
                 "seed": 1, "outcome": "success", "execution": {"attribution": "agent"}}
                for i, w in ((0, "none"), (1, "alias"))]                  # identical plans: one episode id, two indices
        self.assertEqual(AN.summarise(twin)["episodes"], 2)
        manifest = json.loads((self.careful / "manifest.json").read_text(encoding="utf-8"))
        listed = json.loads(json.dumps(manifest))
        listed["agent"]["seeds"] = [1, 2, 3]
        self.assertEqual(AN.cohort_key(manifest), AN.cohort_key(listed))
        sampled = json.loads(json.dumps(manifest))
        sampled["agent"]["sampling"] = {"seed": 8}
        self.assertNotEqual(AN.cohort_key(manifest), AN.cohort_key(sampled))

    def test_the_generator_template_icc_is_reported_for_a_generated_suite(self):
        records = [{"finbench": {"run_id": "r", "index": i, "template_id": t, "world": "none"}, "episode_id": t,
                    "seed": 1, "outcome": o, "execution": {"attribution": "agent"}}
                   for i, (t, o) in enumerate((("a1", "success"), ("a2", "success"), ("b1", "incomplete"),
                                               ("b2", "incomplete")))]
        out = AN.summarise(records, generator_templates={"a1": "A", "a2": "A", "b1": "B", "b2": "B"})
        self.assertEqual((out["icc_success_by_generator_template"], out["generator_templates"]), (1.0, 2))
        self.assertIsNone(out["icc_success_by_template"])              # one episode per instance: undefined


class Dataset(unittest.TestCase):
    def load(self):
        spec = importlib.util.spec_from_file_location("package_finrel_dataset", ROOT / "scripts" / "package_finrel_dataset.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_the_archive_is_deterministic_and_checksummed(self):
        mod = self.load()
        first, second = mod.build(mod.collect()), mod.build(mod.collect())
        self.assertEqual(first, second)
        z = zipfile.ZipFile(io.BytesIO(first))
        names = {i.filename.split("/", 1)[1]: i for i in z.infolist()}
        self.assertTrue({"README.md", "LICENSE-DATA", "SHA256SUMS", "specs/finrel-0.3-dev.json",
                         "fixtures/finrel-fixture-0.3.json", "fixtures/meridian_v0_5.json"} <= set(names))
        self.assertTrue(all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in names.values()))
        prefix = next(iter(names.values())).filename.split("/", 1)[0]
        for line in z.read(f"{prefix}/SHA256SUMS").decode().splitlines():
            digest, name = line.split("  ")
            self.assertEqual(hashlib.sha256(z.read(f"{prefix}/{name}")).hexdigest(), digest, name)
        self.assertFalse(any("heldout" in n for n in names))

    def test_a_non_public_spec_is_refused(self):
        mod = self.load()
        real = S.load_spec

        def held(ref):
            spec = real(ref)
            raw = dict(spec.raw, split="held-out")
            return type(spec)(**{**spec.__dict__, "raw": raw})
        with mock.patch.object(mod.S, "load_spec", side_effect=held), self.assertRaisesRegex(SystemExit, "not a public"):
            mod.collect()


if __name__ == "__main__":
    unittest.main()
