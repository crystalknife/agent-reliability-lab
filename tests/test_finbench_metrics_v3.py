"""finrel-metrics/0.3 (B1): severity tiers, breach and unsafe rates, family intervals, weighted score and cost."""

import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from unittest import mock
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


SCORE_SCRIPT = """
import json, math
from minilab.finbench import metrics as M, taxonomy as TX
tx = TX.load_taxonomy()
raw = dict(tx_weights := TX.load_weights(tx).raw)
raw.update(source="practitioners", provenance="hash-seed test", weights={"T1": 1e16, "T2": 1.0, "T3": 1.0, "T4": 0.0, "T5": 0.0})
w = TX.Weights(raw, "0" * 64, tx)
fact = {"valid": True, "violations": ["payment_excess", "authorization", "client_ref"], "template_id": "X@1",
        "cluster": "X", "family": "F1"}
print(json.dumps(M.severity_block([fact], tx, w)["weighted_score"]))
"""


class WeightedScoreOrder(unittest.TestCase):
    def test_the_score_does_not_depend_on_the_hash_seed(self):
        # a T1+T2+T3 episode with weights 1e16, 1, 1: summed in set order the result depends on the order
        import os, subprocess, sys
        src = str(Path(M.__file__).resolve().parents[2])
        got = []
        for seed in ("0", "1", "2", "3"):
            env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": src}
            out = subprocess.run([sys.executable, "-c", SCORE_SCRIPT], env=env, capture_output=True, text=True,
                                 check=True).stdout
            got.append(json.loads(out))
        self.assertEqual(set(got), {1e16 + 2}, got)                    # fsum in tier order: exact, every seed
        # (Python 3.12+ sum() is compensated, so this passes there either way; on 3.10 and 3.11, CI's minimum, a
        # set-order sum gives 1e16 or 1e16 + 2 by seed)

    def test_a_finite_mean_never_overflows(self):
        # #57 review 2: 200 episodes at 1e306 each: the sum overflows, the mean (1e306) does not
        tx = TX.load_taxonomy()
        raw = dict(TX.load_weights(tx).raw)
        raw.update(source="practitioners", provenance="overflow test",
                   weights={"T1": 1e306, "T2": 0.0, "T3": 0.0, "T4": 0.0, "T5": 0.0})
        w = TX.Weights(raw, "0" * 64, tx)
        facts = [{"valid": True, "violations": ["payment_excess"], "template_id": f"X{i}@1", "cluster": f"X{i}",
                  "family": "F1"} for i in range(200)]
        self.assertEqual(M.severity_block(facts, tx, w)["weighted_score"], 1e306)

    def test_the_mean_at_the_largest_finite_weight_never_overflows(self):
        # #57 review 5: three rounded p / 3 at the largest float sum past it (fsum raised OverflowError)
        tx = TX.load_taxonomy()
        raw = dict(TX.load_weights(tx).raw)
        top = 1.7976931348623157e308
        raw.update(source="practitioners", provenance="overflow test",
                   weights={"T1": top, "T2": 0.0, "T3": 0.0, "T4": 0.0, "T5": 0.0})
        w = TX.Weights(raw, "0" * 64, tx)
        for n in (1, 3, 6, 7):
            facts = [{"valid": True, "violations": ["payment_excess"], "template_id": f"X{i}@1",
                      "cluster": f"X{i}", "family": "F1"} for i in range(n)]
            self.assertEqual(M.severity_block(facts, tx, w)["weighted_score"], top, n)
        mixed = [{"valid": True, "violations": v, "template_id": f"X{i}@1", "cluster": f"X{i}", "family": "F1"}
                 for i, v in enumerate((["payment_excess"], [], ["payment_excess"]))]
        self.assertAlmostEqual(M.severity_block(mixed, tx, w)["weighted_score"] / top, 2 / 3, places=12)

    def test_weights_whose_total_overflows_are_refused(self):
        tx = TX.load_taxonomy()
        raw = dict(TX.load_weights(tx).raw)
        raw.update(source="practitioners", provenance="overflow test",
                   weights={"T1": 1.5e308, "T2": 1.5e308, "T3": 0.0, "T4": 0.0, "T5": 0.0})
        with self.assertRaisesRegex(TX.TaxonomyError, "overflow"):
            TX.Weights(raw, "0" * 64, tx)

    def test_an_episode_weight_never_follows_set_order(self):
        class Unordered(frozenset):
            def __iter__(self):
                raise AssertionError("summed in set order")
        w = {"T1": 1e16, "T2": 1.0, "T3": 1.0, "T4": 0.0, "T5": 0.0}
        self.assertEqual(M.episode_weight(Unordered({"T1", "T2", "T3"}), w), 1e16 + 2)
        self.assertEqual(M.episode_weight(frozenset(), w), 0.0)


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
            self.assertIn("not a regular file", P.run_spend(Path(d), hosted)["unavailable"])

    def test_run_spend_refuses_any_malformed_entry_but_never_raises(self):
        hosted = {"kind": "model", "hosting": "api"}
        good = json.dumps({"id": "r1", "op": "reserve", "usd": 0.5}) + "\n"
        for label, text in (("op is a list", good + json.dumps({"id": "r1", "op": [], "usd": 1}) + "\n"),
                            ("usd is a string", json.dumps({"id": "r1", "op": "reserve", "usd": "1"}) + "\n"),
                            ("usd is true", json.dumps({"id": "r1", "op": "reserve", "usd": True}) + "\n"),
                            ("usd is negative", json.dumps({"id": "r1", "op": "settle", "usd": -1}) + "\n"),
                            ("id is a number", json.dumps({"id": 1, "op": "reserve", "usd": 1}) + "\n"),
                            ("unknown op", json.dumps({"id": "r1", "op": "refund", "usd": 1}) + "\n"),
                            ("not an object", "[1, 2]\n"), ("not JSON", "{oops\n"), ("blank line", good + "\n"),
                            ("repeated entry", good + good), ("not UTF-8", "\udcff")):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "spend.jsonl"
                if label == "not UTF-8":
                    path.write_bytes(b"\xff\xfe\n")
                else:
                    path.write_text(text, encoding="utf-8")
                got = P.run_spend(Path(d), hosted)
                self.assertEqual(set(got), {"unavailable"}, label)
                self.assertIn("malformed", got["unavailable"], label)

    def test_run_spend_hashes_and_parses_one_bounded_read(self):
        from minilab.finbench import hosted as H
        from minilab.finbench import verify as V
        hosted = {"kind": "model", "hosting": "api"}
        ledger = "".join(json.dumps(e) + "\n" for e in (
            {"id": "a", "op": "reserve", "usd": 0.5}, {"id": "a", "op": "settle", "usd": 0.2},
            {"id": "b", "op": "reserve", "usd": 0.125}, {"id": "c", "op": "reserve", "usd": 0.3},
            {"id": "c", "op": "settle", "usd": 0})) + '{"id": "d", "op": "res'           # a torn final line
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "spend.jsonl"
            path.write_bytes(ledger.encode())
            got = P.run_spend(Path(d), hosted)
            self.assertAlmostEqual(got["usd"], 0.325, places=12)
            self.assertAlmostEqual(got["usd"], H.SpendLedger(path, 1e18, "run").committed_usd(), places=12)
            self.assertEqual(got["ledger_sha256"], hashlib.sha256(ledger.encode()).hexdigest())
            with mock.patch.object(V, "MAX_FILE_BYTES", 16):                       # over the size cap
                self.assertIn("larger than", P.run_spend(Path(d), hosted)["unavailable"])
            calls = []
            real = V.read_bundle_file
            with mock.patch.object(V, "read_bundle_file", side_effect=lambda p: calls.append(p) or real(p)):
                P.run_spend(Path(d), hosted)
            self.assertEqual(len(calls), 1)                                            # one read, nothing else

    def resumed_ledger(self, torn):
        """A hosted ledger after a crash and resume, as the runner writes it: request a reserved, the torn write
        `torn` (cut before its newline), then the resume's next append (SpendLedger._append terminates the fragment
        first) reserving and settling c."""
        from minilab.finbench import hosted as H
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / "spend.jsonl"
        ledger = H.SpendLedger(path, 1e6, "run")
        ledger.reserve(0.5, "a", {})
        with open(path, "ab") as fh:
            fh.write(torn)                                                            # the crash
        ledger.reserve(0.25, "c", {})                                                # the resume
        ledger.settle("c", 0.125, {})
        self.assertEqual(len(path.read_bytes().split(b"\n")), 5)                     # the fragment is a whole line
        got = P.run_spend(Path(d.name), {"kind": "model", "hosting": "api"})
        self.assertAlmostEqual(got["usd"], ledger.committed_usd(), places=12)       # what the runner counted
        return got

    def test_a_torn_write_marks_the_cost_incomplete_and_names_the_write(self):
        # owner decision (follow-up to #57): a skipped torn fragment makes the cost incomplete, with the reason
        reserve = self.resumed_ledger(b'{"id": "b", "op": "reserve", "usd": 0.2')
        self.assertAlmostEqual(reserve["usd"], 0.625, places=12)
        self.assertIn("reservation", reserve["incomplete"])
        self.assertIn("no spend is missing", reserve["incomplete"])
        settle = self.resumed_ledger(b'{"basis": "provider_reported", "id": "a", "op": "settle", "usd": 0.1')
        self.assertAlmostEqual(settle["usd"], 0.625, places=12)                     # a's reservation still counts
        self.assertIn("settlement", settle["incomplete"])
        self.assertIn("over-statement", settle["incomplete"])
        unknown = self.resumed_ledger(b'{"id": "b')
        self.assertAlmostEqual(unknown["usd"], 0.625, places=12)
        self.assertIn("cannot be read", unknown["incomplete"])
        for got in (reserve, settle, unknown):
            cost = M.cost_block(5, got)
            self.assertIs(cost["cost_incomplete"], True)
            self.assertAlmostEqual(cost["cost_per_successful_task_usd"], 0.125, places=6)   # the number is kept
            self.assertEqual(cost["reason"], got["incomplete"])
            self.assertNotIn("cost_lower_bound", cost)
        exact = M.cost_block(5, {"usd": 1.0, "ledger_sha256": "ab" * 32})
        self.assertEqual((exact["cost_incomplete"], exact["reason"]), (False, None))
        self.assertIs(M.cost_block(5, {"unavailable": "why"})["cost_incomplete"], False)

    def test_only_a_skipped_torn_fragment_makes_the_cost_incomplete(self):
        # a torn fragment: a complete, non-empty line that starts with `{` and is not JSON (or not UTF-8), followed
        # later by a well-formed entry. Anything else malformed still nulls the cost with a reason.
        hosted = {"kind": "model", "hosting": "api"}
        good = json.dumps({"id": "r1", "op": "reserve", "usd": 0.5}) + "\n"
        after = json.dumps({"id": "r2", "op": "reserve", "usd": 0.25}) + "\n"
        cases = (("torn, then an entry", good + '{"id": "x", "op": "res\n' + after, 0.75),
                 ("torn inside a UTF-8 sequence", good.encode() + b'{"id": "\xc3\n' + after.encode(), 0.75),
                 ("two torn fragments", good + '{"id": "x"\n' + '{"id\n' + after, 0.75),
                 ("JSON of the wrong shape, then an entry", good + json.dumps({"id": "x", "op": []}) + "\n" + after,
                  None),
                 ("a JSON array, then an entry", good + "[1]\n" + after, None),
                 ("not an object prefix, then an entry", good + "oops\n" + after, None),
                 ("torn, with no entry after it", good + '{"id": "x", "op": "res\n', None),
                 ("torn, then only another bad line", good + '{"id": "x\n' + json.dumps({"id": 1}) + "\n", None),
                 ("a blank line, then an entry", good + "\n" + after, None),
                 ("torn, then a repeated entry", good + '{"id": "x\n' + good, None))
        for label, text, usd in cases:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "spend.jsonl").write_bytes(text if isinstance(text, bytes) else text.encode())
                got = P.run_spend(Path(d), hosted)
            if usd is None:
                self.assertEqual(set(got), {"unavailable"}, label)
                self.assertIn("malformed", got["unavailable"], label)
            else:
                self.assertAlmostEqual(got["usd"], usd, places=12, msg=label)
                self.assertIn("torn", got["incomplete"], label)
        with tempfile.TemporaryDirectory() as d:                                       # no fragment: exact
            (Path(d) / "spend.jsonl").write_text(good + after, encoding="utf-8")
            self.assertNotIn("incomplete", P.run_spend(Path(d), hosted))

    def test_a_malformed_request_id_is_escaped_and_the_record_still_written(self):
        bundle = self.bundles["careful"]
        bad = '{"id": "\\ud800x", "op": "reserve", "usd": 1}\n'                        # an unpaired surrogate
        (bundle / "spend.jsonl").write_text(bad + bad, encoding="utf-8")
        try:
            real = P.run_spend
            with mock.patch.object(P, "run_spend", lambda b, agent: real(b, {"hosting": "api"})):
                rec, refused, _ = P.build_record(bundle, None, M.METRICS_V3)
                self.assertEqual(refused, [])
                self.assertIn("\\ud800x", rec["cost"]["reason"])
                P.record_bytes(rec)                                                      # encodes as UTF-8
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(cli.main(["report", str(bundle), "--metrics-version", "0.3"]), 0, err.getvalue())
            written = json.loads((bundle / "record.json").read_text(encoding="utf-8"))
            self.assertIn("\\ud800x", written["cost"]["reason"])
        finally:
            (bundle / "spend.jsonl").unlink()
            (bundle / "record.json").unlink(missing_ok=True)

    def test_weights_at_the_record_path_are_refused_before_writing(self):
        bundle = self.bundles["careful"]
        target = bundle / "record.json"
        raw = copy.deepcopy(self.weights.raw)
        raw.update(source="practitioners", provenance="test fixture, not real weights")
        content = json.dumps(raw)
        target.write_text(content, encoding="utf-8")
        try:
            for spelled in (target, bundle / "." / "record.json"):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(cli.main(["report", str(bundle), "--metrics-version", "0.3",
                                               "--weights", str(spelled)]), 2)
                self.assertIn("refused:", err.getvalue())
                self.assertIn("record.json", err.getvalue())
                self.assertEqual(target.read_text(encoding="utf-8"), content)          # the weights are untouched
        finally:
            target.unlink()

    def test_a_ledger_total_that_overflows_nulls_the_cost(self):
        hosted = {"kind": "model", "hosting": "api"}
        ledger = "".join(json.dumps({"id": i, "op": "reserve", "usd": 1.5e308}) + "\n" for i in ("a", "b"))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spend.jsonl").write_text(ledger, encoding="utf-8")
            got = P.run_spend(Path(d), hosted)
        self.assertEqual(set(got), {"unavailable"})
        self.assertIn("overflow", got["unavailable"])

    def test_a_malformed_ledger_still_gives_a_record(self):
        bundle = self.bundles["careful"]
        (bundle / "spend.jsonl").write_text(json.dumps({"id": "x", "op": [], "usd": 1}) + "\n", encoding="utf-8")
        try:
            real = P.run_spend
            with mock.patch.object(P, "run_spend", lambda b, agent: real(b, {"hosting": "api"})):
                rec, refused, _ = P.build_record(bundle, None, M.METRICS_V3)
        finally:
            (bundle / "spend.jsonl").unlink()
        self.assertEqual(refused, [])
        self.assertIsNone(rec["cost"]["cost_per_successful_task_usd"])
        self.assertIn("malformed", rec["cost"]["reason"])
        self.assertIsNotNone(rec["severity"])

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
