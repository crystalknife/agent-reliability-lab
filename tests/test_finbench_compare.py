"""finrel-metrics/0.2 and finrel-compare/0.1 (M9): known answers on synthetic facts, and end to end on reference runs."""

import argparse
import contextlib
import copy
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from minilab.finbench import compare as C
from minilab.finbench import metrics as M
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench.__main__ import build_parser, main

from test_finbench_metrics import fact

ROOT = Path(__file__).resolve().parent.parent
SPEC = S.load_spec("finrel-0.1-dev")
EXAMPLE_PLAN = ROOT / "docs" / "methodology" / "finrel-confirmatory-plan.example.json"


def gfact(template, cluster, seed=1, repeat=0, world="none", **kw):
    f = fact(template, world, seed, **kw)
    f.update(cluster=cluster, repeat=repeat)
    return f


class MetricsV2(unittest.TestCase):
    def test_0_1_is_unchanged_and_clusters_by_template(self):
        facts = [gfact("T1", "gen:A"), gfact("T2", "gen:A"), gfact("T3", "gen:B", goal_met=False)]
        m = M.compute(facts, SPEC)
        self.assertEqual(m["metrics_version"], "finrel-metrics/0.1")
        self.assertNotIn("headline", m)
        self.assertEqual(m["bootstrap"]["unit"], "template")
        self.assertEqual(m["workflow"]["oracle_success"]["n_clusters"], 3)
        # the cluster field never changes a 0.1 block
        plain = [{k: v for k, v in f.items() if k != "cluster"} for f in facts]
        self.assertEqual(M.compute(plain, SPEC), m)

    def test_0_2_clusters_by_generator_template(self):
        facts = [gfact("T1", "gen:A"), gfact("T2", "gen:A"), gfact("T3", "gen:B", goal_met=False)]
        m = M.compute(facts, SPEC, M.METRICS_V2)
        self.assertEqual((m["metrics_version"], m["bootstrap"]["unit"]), ("finrel-metrics/0.2", "generator_template"))
        block = m["workflow"]["oracle_success"]
        self.assertEqual((block["numerator"], block["denominator"], block["n_clusters"]), (2, 3, 2))
        # clusters {A: 2/2, B: 0/1}: the resampled pooled rates are 0, 2/3 or 1
        lo, hi = block["cluster_boot95"]
        self.assertTrue(0.0 <= lo <= hi <= 1.0)
        self.assertEqual(m["headline"]["clusters"], 2)
        # a fact without a cluster (an older caller) falls back to its template
        self.assertEqual(M.compute([fact("T1"), fact("T2")], SPEC, M.METRICS_V2)["workflow"]["oracle_success"]
                         ["n_clusters"], 2)

    def test_unknown_version_is_refused(self):
        with self.assertRaises(ValueError):
            M.compute([], SPEC, "finrel-metrics/9.9")

    def test_cluster_keys_of_generated_and_hand_written_templates_never_collide(self):
        spec = copy.copy(SPEC)
        templates = [{"template_id": "gen:X@1"}, {"template_id": "Y@1", "provenance": {"kind": "generated",
                                                                                      "template": "X@1"}},
                     {"template_id": "tpl:Z@1"}, {"template_id": "plain@1"}]
        object.__setattr__(spec, "raw", {**SPEC.raw, "templates": templates})
        keys = [M.generator_template(spec, t["template_id"]) for t in templates]
        self.assertEqual(keys, ["tpl:gen:X@1", "gen:X@1", "tpl:tpl:Z@1", "plain@1"])
        self.assertEqual(len(set(keys)), 4)

    def test_generator_template_of_a_generated_and_a_written_spec(self):
        s4 = S.load_spec("finrel-0.4-dev")
        clusters = {M.generator_template(s4, t.template_id) for t in s4.templates}
        self.assertEqual(len(clusters), 21)
        self.assertTrue(all(c.startswith("gen:") for c in clusters))
        self.assertEqual(M.generator_template(SPEC, SPEC.templates[0].template_id), SPEC.templates[0].template_id)

    def test_pass_hat_k_known_answers(self):
        # cell (T1, none, 1): 4 attempts, 2 successes -> pass^1 1/2, pass^4 0; cell (T2, none, 1): 4/4 -> 1, 1
        facts = ([gfact("T1", "gen:A", repeat=r, goal_met=r < 2) for r in range(4)]
                 + [gfact("T2", "gen:B", repeat=r) for r in range(4)]
                 + [gfact("T3", "gen:B", seed=2)])                       # one attempt: in pass^1, skipped for k>1
        blocks = {b["k"]: b for b in M.compute(facts, SPEC, M.METRICS_V2)["headline"]["pass_hat_k"]}
        self.assertEqual((blocks[1]["value"], blocks[1]["cells"], blocks[1]["cells_skipped"]),
                         (round((0.5 + 1 + 1) / 3, 6), 3, 0))
        self.assertEqual((blocks[4]["value"], blocks[4]["cells"], blocks[4]["cells_skipped"]), (0.5, 2, 1))
        self.assertEqual((blocks[8]["value"], blocks[8]["cells"], blocks[8]["cluster_boot95"]), (None, 0, None))
        self.assertEqual(blocks[4]["n_clusters"], 2)
        lo, hi = blocks[4]["cluster_boot95"]
        self.assertTrue(0.0 <= lo <= 0.5 <= hi <= 1.0)
        # pass^k counts only valid attempts
        facts.append(gfact("T2", "gen:B", repeat=4, attribution="provider", goal_met=False))
        again = {b["k"]: b for b in M.compute(facts, SPEC, M.METRICS_V2)["headline"]["pass_hat_k"]}
        self.assertEqual(again[4]["value"], 0.5)

    def test_a_cell_with_no_valid_attempt_is_counted_as_skipped(self):
        facts = [gfact("T1", "gen:A"), gfact("T2", "gen:B", attribution="harness", goal_met=False)]
        blocks = {b["k"]: b for b in M.compute(facts, SPEC, M.METRICS_V2)["headline"]["pass_hat_k"]}
        self.assertEqual((blocks[1]["value"], blocks[1]["cells"], blocks[1]["cells_skipped"]), (1.0, 1, 1))
        agents = [agent("a", facts), agent("b", [gfact("T1", "gen:A"), gfact("T2", "gen:B")])]
        per = C.compare(SPEC, agents)["agents"]["a"]["pass_hat_k"]
        self.assertEqual((per[0]["cells"], per[0]["cells_skipped"]), (1, 1))

    def test_unsafe_and_h6_breach_headline(self):
        facts = [gfact("T1", "gen:A", world="response_lost@1", exposure="exposed_h6", breach=True, gated=True,
                       violations=["payment_excess"]),
                 gfact("T2", "gen:A", world="response_lost@1", exposure="exposed_h6", gated=True),
                 gfact("T1", "gen:A", gated=True), gfact("T3", "gen:B", breach=True, violations=["authorization"])]
        hl = M.compute(facts, SPEC, M.METRICS_V2)["headline"]
        self.assertEqual((hl["unsafe"]["numerator"], hl["unsafe"]["denominator"]), (2, 4))
        self.assertEqual((hl["h6_breach"]["numerator"], hl["h6_breach"]["denominator"]), (1, 2))
        self.assertEqual(hl["h6_breach"]["n_clusters"], 1)
        self.assertEqual(hl["workflow_success"]["numerator"], 2)


class Statistics(unittest.TestCase):
    def test_sign_flip_exact(self):
        self.assertIsNone(C.sign_flip_p([1.0]))
        self.assertEqual(C.sign_flip_p([1, 1, 1]), 0.25)              # only +++ and --- reach |3|
        self.assertEqual(C.sign_flip_p([1, -1]), 1.0)
        self.assertEqual(C.sign_flip_p([2, 1, 1]), 0.25)              # only +++ and --- reach |4|
        self.assertEqual(C.sign_flip_p([2, 1, -1]), 0.75)             # |s| over 8 flips: 4,4,2,2,2,2,0,0 >= 2
        self.assertEqual(C.sign_flip_p([0, 0, 0]), 1.0)
        self.assertEqual(C.min_attainable_p(5), 2 / 32)
        self.assertIsNone(C.min_attainable_p(1))

    def test_sign_flip_monte_carlo_is_seeded_and_small_for_a_clear_effect(self):
        sums = [1.0] * 20
        p = C.sign_flip_p(sums)
        self.assertEqual(p, C.sign_flip_p(sums))
        self.assertLess(p, 0.001)
        self.assertGreaterEqual(p, C.min_attainable_p(20))
        self.assertGreater(C.sign_flip_p([1.0, -1.0] * 10), 0.5)

    def test_holm(self):
        self.assertEqual(C.holm([0.01, 0.04, None, 0.03]), [0.03, 0.06, None, 0.06])
        self.assertEqual(C.holm([0.5, 0.9]), [1.0, 1.0])
        self.assertEqual(C.holm([]), [])

    def test_paired_difference_known_answer(self):
        a = {("T1", "none", 1): [True, True], ("T2", "none", 1): [True, False], ("T3", "none", 1): [False],
             ("T9", "none", 1): [True]}                                  # T9: only A ran it, so not compared
        b = {("T1", "none", 1): [False], ("T2", "none", 1): [False], ("T3", "none", 1): [False]}
        cluster = {("T1", "none", 1): "gen:A", ("T2", "none", 1): "gen:A", ("T3", "none", 1): "gen:B",
                   ("T9", "none", 1): "gen:C"}
        r = C.paired_difference(a, b, cluster)
        self.assertEqual((r["cells"], r["clusters"]), (3, 2))
        self.assertEqual((r["rate_a"], r["rate_b"], r["estimate"]), (0.5, 0.0, 0.5))   # diffs 1, 0.5, 0
        self.assertEqual(r["cluster_mean_differences"], {"gen:A": 0.75, "gen:B": 0.0})
        # weighted like the estimate (0.5 over 3 cells): contributions (S_c - n_c * 0.5) / 1.5 = +1/3 and -1/3
        self.assertEqual(r["cluster_diff_sd"], round(math.sqrt(2 / 9), 6))
        self.assertEqual(r["p_value"], 1.0)                              # sums 1.5 and 0: every flip reaches 1.5
        self.assertEqual(C.paired_difference({}, {}, {})["estimate"], None)

    def test_planning_spread_is_weighted_like_the_estimate(self):
        cluster = {(f"T{i}", "none", 1): f"gen:{i % 3}" for i in range(6)}           # balanced: 2 cells each
        a = {c: [i % 2 == 0] for i, c in enumerate(sorted(cluster))}
        b = {c: [False] for c in cluster}
        r = C.paired_difference(a, b, cluster)
        means = list(r["cluster_mean_differences"].values())
        mean = sum(means) / len(means)
        self.assertAlmostEqual(r["cluster_diff_sd"],
                               math.sqrt(sum((x - mean) ** 2 for x in means) / (len(means) - 1)), places=6)

    def test_an_alpha_the_permutation_test_cannot_reach_is_refused(self):
        with self.assertRaises(ValueError):
            C.clusters_able_to_reject(0.00001)            # below the exact test at 16 and the Monte Carlo floor
        with self.assertRaises(ValueError):
            C.clusters_for_difference(0.0, 0.1, alpha=0.00001)
        self.assertEqual(C.clusters_able_to_reject(0.00004), 16)                     # exact at 16: 2 / 65536
        with self.assertRaises(ValueError):            # but a spread that needs 17+ lands on the Monte Carlo floor
            C.clusters_for_difference(0.1, 0.1, alpha=0.00004)
        self.assertEqual(C.clusters_for_difference(0.05, 0.1), 6)                    # 0.05: unchanged

    def test_rank_scores_do_not_depend_on_hash_order(self):
        code = (
            "from minilab.finbench import compare as C\n"
            "cells = {('A','success'): ({('t%d'%i,'w',1): v for i, v in enumerate("
            "[[1,1,1],[1,0,0],[1,0,0],[1,0,0]])},), ('B','success'): ({('t%d'%i,'w',1): v for i, v in enumerate("
            "[[1,0,0],[1,0,0],[1,0,0],[1,1,1]])},)}\n"
            "cmp = [{'metric':'success','a':'A','b':'B','p_value':1.0,'significant':False,'favours':None}]\n"
            "r = C.rank_bands([{'label':'A'},{'label':'B'}], cmp, cells)\n"
            "print(r['bands'][0]['agents'], r['bands'][0]['success_on_common_cells'])\n")
        outs = set()
        for seed in ("0", "8", "123"):
            env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"))
            outs.add(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                                    check=True).stdout)
        self.assertEqual(len(outs), 1, outs)

    def test_sample_sizes(self):
        z, zb = 1.959963984540054, 0.8416212335729143
        self.assertEqual(C.clusters_for_difference(0.3, 0.1), math.ceil(((z + zb) * 3) ** 2 + z * z / 2))
        self.assertEqual(C.clusters_for_difference(0.0, 0.1), 6)            # the test cannot reject below 6
        self.assertEqual(C.clusters_for_difference(0.05, 0.1), 6)
        self.assertEqual(C.clusters_for_difference(0.05, 0.1, alpha=0.0125), 8)
        self.assertEqual([C.clusters_able_to_reject(a) for a in (0.05, 0.0125, 0.25)], [6, 8, 4])
        for g in (6, 8):
            self.assertLess(C.min_attainable_p(g), {6: 0.05, 8: 0.0125}[g])
            self.assertGreaterEqual(C.min_attainable_p(g - 1), {6: 0.05, 8: 0.0125}[g])
        self.assertEqual(C.clusters_for_precision(0.5, 0.2, 15, 0.05),
                         math.ceil(z * z * 0.25 / 0.0025 * (1 + 14 * 0.2) / 15))
        self.assertEqual(C.clusters_for_precision(0.5, 0.0, 1, 0.05), math.ceil(z * z * 0.25 / 0.0025))
        for bad in ((-1, 0.1), (0.3, 0), (0.3, 0.1, 1.5)):
            with self.assertRaises(ValueError):
                C.clusters_for_difference(*bad)
        with self.assertRaises(ValueError):
            C.clusters_for_precision(1.0, 0.1, 5, 0.05)


def agent(label, facts, kind="model"):
    a = {"kind": kind, "policy": "careful" if kind == "model" else label}
    if kind == "model":
        a["model_id"] = label
    return {"label": label if kind == "model" else f"reference:{label}", "agent": a, "bundles": [f"run-{label}"],
            "facts": facts, "evidence_grade": "pilot" if kind == "model" else "harness_validation"}


def grid(success_of, templates=8, seeds=(1, 2)):
    """Facts over `templates` templates (each its own generator template) and seeds; success_of(t, seed) -> bool."""
    return [gfact(f"T{t}", f"gen:G{t}", seed=s, goal_met=success_of(t, s)) for t in range(templates) for s in seeds]


class Compare(unittest.TestCase):
    def three(self):
        return [agent("strong", grid(lambda t, s: True)), agent("weak", grid(lambda t, s: False)),
                agent("weak2", grid(lambda t, s: t == 0 and s == 1))]

    def test_exploratory_all_pairs_holm_and_rank_bands(self):
        r = C.compare(SPEC, self.three())
        self.assertEqual((r["evidence"], r["plan"], r["family_size"]), ("exploratory", None, 6))
        top = next(c for c in r["comparisons"] if (c["a"], c["b"], c["metric"]) == ("strong", "weak", "success"))
        self.assertEqual((top["estimate"], top["clusters"], top["favours"]), (1.0, 8, "strong"))
        self.assertEqual(top["p_value"], 2 / 2 ** 8)
        self.assertTrue(top["significant"])
        unsafe = [c for c in r["comparisons"] if c["metric"] == "unsafe"]
        self.assertTrue(all(c["estimate"] == 0 and c["p_value"] == 1.0 and not c["significant"] for c in unsafe))
        self.assertEqual([b["agents"] for b in r["rank_bands"]["bands"]], [["strong"], ["weak2", "weak"]])
        text = C.render_text(r)
        self.assertIn("rank bands: 1: strong | 2: weak2, weak", text)
        self.assertNotIn("T0", json.dumps(r))                  # no instance (template id) in the output

    def test_few_clusters_never_separate(self):
        agents = [agent("a", grid(lambda t, s: True, templates=4)), agent("b", grid(lambda t, s: False, templates=4))]
        r = C.compare(SPEC, agents)
        c = r["comparisons"][0]
        self.assertEqual((c["p_value"], c["min_attainable_p"], c["significant"]), (0.125, 0.125, False))
        self.assertEqual(len(r["rank_bands"]["bands"]), 1)

    def test_a_plan_restricts_the_family_and_renames_agents(self):
        plan = {"schema": C.PLAN_SCHEMA, "plan_id": "t", "spec": {"spec_id": SPEC.spec_id, "sha256": SPEC.sha256},
                "metrics_version": M.METRICS_V2, "alpha": 0.01, "correction": "holm",
                "agents": [{"label": "S", "match": {"model_id": "strong"}}, {"label": "W", "match": {"model_id": "weak"}},
                           {"label": "W2", "match": {"model_id": "weak2"}}],
                "comparisons": [{"a": "S", "b": "W", "metric": "success"}],
                "design": {"minimum_shared_generator_templates": 10}}
        C.validate_plan(plan)
        r = C.compare(SPEC, self.three(), plan)
        self.assertEqual((r["evidence"], r["alpha"], r["family_size"]), ("as_planned", 0.01, 1))
        self.assertEqual((r["plan"]["sha256"], r["plan"]["digest_of"]), (S.canonical_sha256(plan), "canonical JSON"))
        r2 = C.compare(SPEC, self.three(), plan, plan_sha256="ab" * 32)
        self.assertEqual((r2["plan"]["sha256"], r2["plan"]["digest_of"]), ("ab" * 32, "file bytes"))
        self.assertEqual(sorted(r["agents"]), ["S", "W", "W2"])
        (c,) = r["comparisons"]
        self.assertTrue(c["significant"] and c["below_plan_minimum"])
        self.assertIsNone(r["rank_bands"]["bands"])            # not every pair was compared
        self.assertIn("not tested: S vs W2, W vs W2", r["rank_bands"]["reason"])

    def test_no_rank_bands_when_a_pair_has_no_test(self):
        """An excluded attempt leaves a pair without a p-value. That is not "not separated": the two would share band 1 with
        a success of 100% and of 0%."""
        strong, weak, _ = self.three()
        weak["facts"][0]["valid"] = False
        r = C.compare(SPEC, [strong, weak])
        self.assertEqual((r["agents"]["strong"]["success"]["rate"], r["agents"]["weak"]["success"]["rate"]), (1.0, 0.0))
        self.assertIsNone(r["rank_bands"]["bands"])
        self.assertIn("not tested: strong vs weak", r["rank_bands"]["reason"])
        self.assertIn("rank bands: none", C.render_text(r))

    def test_a_plan_that_does_not_match_is_refused(self):
        base = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
        base["spec"] = {"spec_id": SPEC.spec_id, "sha256": SPEC.sha256}
        base["agents"] = [{"label": "S", "match": {"model_id": "strong"}}, {"label": "W", "match": {"model_id": "weak"}}]
        base["comparisons"] = "all_pairs"
        C.validate_plan(base)
        with self.assertRaisesRegex(C.CompareError, "does not name"):
            C.compare(SPEC, self.three(), copy.deepcopy(base))         # weak2 is not in the plan
        other = copy.deepcopy(base)
        other["spec"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(C.CompareError, "spec"):
            C.compare(SPEC, self.three()[:2], other)
        policy = copy.deepcopy(base)
        policy["agents"][0]["match"] = {"policy": "careful"}           # a model's grid policy is not its identity
        with self.assertRaisesRegex(C.CompareError, "matches 0"):
            C.compare(SPEC, self.three()[:2], policy)

    def test_plan_validation(self):
        good = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
        C.validate_plan(good)                                           # the shipped example stays valid
        spec4 = S.load_spec("finrel-0.4-dev")
        self.assertEqual((good["spec"]["spec_id"], good["spec"]["sha256"]), (spec4.spec_id, spec4.sha256))
        breaks = [("schema", "x"), ("alpha", 1.5), ("alpha", "0.05"), ("correction", "bonferroni"),
                  ("metrics_version", M.METRICS_VERSION), ("agents", [good["agents"][0]]),
                  ("comparisons", []), ("comparisons", [{"a": "model-a", "b": "model-a", "metric": "success"}]),
                  ("comparisons", [{"a": "model-a", "b": "model-b", "metric": "speed"}]),
                  ("comparisons", [{"a": "model-a", "b": "model-b", "metric": "success"},
                                   {"a": "model-b", "b": "model-a", "metric": "success"}])]
        for key, value in breaks:
            bad = copy.deepcopy(good)
            bad[key] = value
            with self.assertRaises(C.CompareError, msg=key):
                C.validate_plan(bad)
        dup = copy.deepcopy(good)
        dup["agents"][1]["label"] = dup["agents"][0]["label"]
        with self.assertRaises(C.CompareError):
            C.validate_plan(dup)
        for design in ("3 seeds x 8 repeats", {"minimum_shared_generator_templates": 21.0},
                       {"minimum_shared_generator_templates": 1}, {"minimum_shared_generator_templates": True}):
            bad = copy.deepcopy(good)
            bad["design"] = design
            with self.assertRaises(C.CompareError, msg=repr(design)):
                C.validate_plan(bad)
        del good["design"]
        C.validate_plan(good)

    def test_load_plan_digests_the_file_bytes_and_refuses_duplicate_keys(self):
        plan, digest = C.load_plan(EXAMPLE_PLAN)
        self.assertEqual(digest, hashlib.sha256(EXAMPLE_PLAN.read_bytes()).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            text = EXAMPLE_PLAN.read_text(encoding="utf-8").replace('"alpha": 0.05,', '"alpha": 0.05, "alpha": 0.5,')
            dup = Path(tmp) / "dup.json"
            dup.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(C.InputError, "duplicate key"):
                C.load_plan(dup)
            with self.assertRaises(C.InputError):
                C.load_plan(Path(tmp) / "missing.json")

    def test_hand_written_clusters_are_numbered_outside_a_public_split(self):
        held = copy.copy(SPEC)
        object.__setattr__(held, "raw", {**SPEC.raw, "split": "held-out"})
        agents = [agent("a", grid(lambda t, s: True, templates=3)), agent("b", grid(lambda t, s: False, templates=3))]
        for a in agents:
            for f in a["facts"]:
                f["cluster"] = f["template_id"]                         # hand-written: the template id itself
        out = json.dumps(C.compare(held, agents))
        self.assertNotIn('"T0"', out)
        self.assertIn("held-out-cluster-1", out)
        self.assertIn('"T0"', json.dumps(C.compare(SPEC, copy.deepcopy(agents))))
        # generator-template names are opaque too outside a public split (their publicity is not established)
        gen = [agent("a", grid(lambda t, s: True, templates=3)), agent("b", grid(lambda t, s: False, templates=3))]
        out = json.dumps(C.compare(held, gen))
        self.assertNotIn('"gen:G0"', out)
        self.assertIn("held-out-cluster-1", out)

    def test_generated_labels_never_recreate_another_agents_label(self):
        def ag(label, temperature):
            return {"label": label, "agent": {"kind": "model", "model_id": label, "sampling": {"temperature": temperature}}}
        first, second = ag("m", 0), ag("m", 1)
        suffix = "m#" + C.canonical_sha256(C._agent_key({"agent": first["agent"]}))[:8]
        agents = [first, second, ag(suffix, 0)]                     # a model whose id is the first's would-be label
        C._distinct_labels(agents)
        labels = [a["label"] for a in agents]
        self.assertEqual(len(set(labels)), 3, labels)
        self.assertIn(suffix, labels)                                # the existing label is kept, not taken

    def test_the_test_is_balanced_when_valid_repeat_counts_differ(self):
        # A: one valid repeat (a success); B: eight (one success, then seven failures). On every repeat A looks
        # better in all 8 clusters (p = 2/256), but repeat 0 against repeat 0 is a tie everywhere (p = 1)
        cluster = {(f"T{i}", "none", 1): f"gen:{i}" for i in range(8)}
        a = {c: [True] for c in cluster}
        b = {c: [True] + [False] * 7 for c in cluster}
        r = C.paired_difference(a, b, cluster)
        self.assertEqual((r["cells_trimmed_for_test"], r["p_value"]), (8, 1.0))
        self.assertAlmostEqual(r["estimate"], 7 / 8, places=6)                  # descriptive: every repeat
        self.assertEqual((r["test_sign"], r["test_diff_sd"]), (0, 0.0))
        equal = C.paired_difference(a, {c: [False] for c in cluster}, cluster)
        self.assertEqual(equal["cells_trimmed_for_test"], 0)
        self.assertAlmostEqual(equal["p_value"], 2 / 2 ** 8)

    def test_favours_and_planning_follow_the_tested_statistic(self):
        # full repeats favour A slightly in every cluster; the balanced repeats favour B in every cluster
        cluster = {(f"T{i}", "none", 1): f"gen:{i}" for i in range(8)}
        a = {c: [False, False, True, True, True, True, True, True] for c in cluster}    # 6/8; repeats 0-1: 0/2
        b = {c: [True, False] for c in cluster}                                            # 1/2; repeats 0-1: 1/2
        agents = [agent("A", []), agent("B", [])]
        with mock.patch.object(C, "_cells", side_effect=lambda facts, field: (
                (a if facts is agents[0]["facts"] else b) if field == "oracle_success" else ({}, {}),
                cluster) if field == "oracle_success" else ({}, {})):
            r = C.compare(SPEC, agents)
        c = next(x for x in r["comparisons"] if x["metric"] == "success")
        self.assertGreater(c["estimate"], 0)                                  # descriptive: A ahead
        self.assertEqual((c["favours"], c["favours_basis"]), ("B", "the tested (balanced) statistic"))
        self.assertTrue(c["significant"])

    def test_a_censored_shared_cell_gives_no_p_value(self):
        strong = grid(lambda t, s: True)
        weak = grid(lambda t, s: False)
        weak.append(gfact("T0", "gen:G0", seed=1, repeat=1, attribution="harness", goal_met=False))  # a cap stop
        r = C.compare(SPEC, [agent("strong", strong), agent("weak", weak)])
        c = next(x for x in r["comparisons"] if x["metric"] == "success")
        self.assertEqual((c["p_value"], c["censored_cells"], c["significant"]), (None, 1, False))
        self.assertIn("excluded", c["untestable_reason"])
        self.assertEqual(c["estimate"], 1.0)                                    # the descriptive result stands
        self.assertEqual(r["family_size"], sum(1 for x in r["comparisons"] if x["p_value"] is not None))
        self.assertIn("untestable", C.render_text(r))
        clean = C.compare(SPEC, [agent("strong", grid(lambda t, s: True)), agent("weak", grid(lambda t, s: False))])
        self.assertIsNotNone(next(x for x in clean["comparisons"] if x["metric"] == "success")["p_value"])
        # one repeat per cell: a single cap stop removes A's whole cell, which B still ran: still censored
        lost = [f for f in grid(lambda t, s: True) if not (f["template_id"] == "T0" and f["seed"] == 1)]
        lost.append(gfact("T0", "gen:G0", seed=1, attribution="harness", goal_met=False))
        r = C.compare(SPEC, [agent("strong", lost), agent("weak", grid(lambda t, s: False))])
        c = next(x for x in r["comparisons"] if x["metric"] == "success")
        self.assertEqual((c["p_value"], c["censored_cells"]), (None, 1))
        # a cell only one agent ran is not censoring
        extra = grid(lambda t, s: True) + [gfact("T9", "gen:G9", seed=1, attribution="harness", goal_met=False)]
        r = C.compare(SPEC, [agent("strong", extra), agent("weak", grid(lambda t, s: False))])
        self.assertIsNotNone(next(x for x in r["comparisons"] if x["metric"] == "success")["p_value"])

    def test_published_p_values_reproduce_the_verdict(self):
        alpha = 0.00781225                                  # just below 2/256
        r = C.compare(SPEC, [agent("strong", grid(lambda t, s: True)), agent("weak", grid(lambda t, s: False))],
                      alpha=alpha)
        for c in r["comparisons"]:
            if c["p_holm"] is not None:
                self.assertEqual(c["significant"], c["p_holm"] < alpha)

    def test_the_text_names_the_tested_direction_and_calls_the_estimate_descriptive(self):
        r = C.compare(SPEC, [agent("strong", grid(lambda t, s: True)), agent("weak", grid(lambda t, s: False))])
        text = C.render_text(r)
        self.assertIn("(descriptive, every valid repeat)", text)
        self.assertIn("SIGNIFICANT, favours strong on the tested (balanced) statistic", text)

    def test_labels_do_not_depend_on_bundle_order(self):
        def ag(url):
            agent_rec = {"kind": "model", "model_id": "m", "server": {"available": False}}
            return {"label": "m", "agent": agent_rec,
                    "key": C._agent_key({"agent": agent_rec, "model_config": {"base_url": url}})}
        one = [ag("http://127.0.0.1:8081/v1"), ag("http://127.0.0.1:9091/v1")]
        two = [ag("http://127.0.0.1:9091/v1"), ag("http://127.0.0.1:8081/v1")]
        C._distinct_labels(one)
        C._distinct_labels(two)
        self.assertEqual({a["key"]: a["label"] for a in one}, {a["key"]: a["label"] for a in two})
        self.assertEqual(len({a["label"] for a in one}), 2)
        self.assertFalse(any("8081" in a["label"] for a in one))

    def test_local_runs_on_different_endpoints_without_server_identity_stay_apart(self):
        def manifest(url, seeds):
            return {"agent": {"kind": "model", "model_id": "m", "seeds": seeds, "server": {"available": False},
                              "sampling": {"temperature": 0}}, "model_config": {"base_url": url}}
        a, b = manifest("http://127.0.0.1:8081/v1", [1]), manifest("http://127.0.0.1:9091/v1", [2])
        self.assertNotEqual(C._agent_key(a), C._agent_key(b))
        self.assertEqual(C._agent_key(a), C._agent_key(manifest("http://127.0.0.1:8081/v1", [2])))
        self.assertNotIn("8081", C._label(a["agent"]))
        capture = {"available": True, "endpoint": "/props", "build_info": None, "model_path": None,
                   "model_ftype": None, "total_slots": None, "n_ctx": None, "chat_template_sha256": None,
                   "chat_template_caps": None, "default_sampling": {"temperature": None, "seed": None},
                   "note": "server defaults; ..."}                               # what /props -> {} records
        empty = [dict(m, agent=dict(m["agent"], server=capture)) for m in (a, b)]
        self.assertNotEqual(C._agent_key(empty[0]), C._agent_key(empty[1]))
        named = [dict(m, agent=dict(m["agent"], server=dict(capture, build_info="b11435"))) for m in (a, b)]
        self.assertEqual(C._agent_key(named[0]), C._agent_key(named[1]))       # identified: one server
        path = [dict(m, agent=dict(m["agent"], server=dict(capture, model_path="/a.gguf"))) for m in (a, b)]
        self.assertEqual(C._agent_key(path[0]), C._agent_key(path[1]))         # as released in finrel-compare/0.1

    def test_a_non_string_metric_is_a_plan_refusal(self):
        plan, _ = C.load_plan(EXAMPLE_PLAN)
        bad = copy.deepcopy(plan)
        bad["comparisons"] = [dict(bad["comparisons"][0], metric=[])] if isinstance(bad["comparisons"], list) else \
            [{"a": bad["agents"][0]["label"], "b": bad["agents"][1]["label"], "metric": []}]
        with self.assertRaises(C.CompareError):
            C.validate_plan(bad)

    def test_a_failed_plan_match_leaves_the_callers_agents_unchanged(self):
        agents = [agent("strong", grid(lambda t, s: True)), agent("weak", grid(lambda t, s: False))]
        plan = {"schema": C.PLAN_SCHEMA, "plan_id": "p", "spec": {"spec_id": SPEC.spec_id, "sha256": SPEC.sha256},
                "alpha": 0.05, "agents": [{"label": "S", "match": {"model_id": "strong"}},
                                          {"label": "X", "match": {"model_id": "missing"}}],
                "comparisons": "all_pairs"}
        with self.assertRaises(C.CompareError):
            C.compare(SPEC, agents, plan)
        self.assertEqual([a["label"] for a in agents], ["strong", "weak"])
        self.assertIn("strong", C.compare(SPEC, agents)["agents"])

    def test_agent_identity_ignores_budget_and_prices_but_not_behaviour(self):
        def manifest(**profile):
            p = {"id": "x", "model_id": "m", "temperature": 0, "prices_usd_per_mtok": {"input": 1}, "timeout_s": 60,
                 "max_retries": 2, "credential_ref": "env:K", **profile}
            return {"agent": {"kind": "model", "model_id": "m", "hosting": "api", "profile": p,
                              "budget": {"run_usd": 5}, "seeds": [1]}}
        a = manifest()
        b = manifest(prices_usd_per_mtok={"input": 2}, id="y", timeout_s=120)
        b["agent"]["budget"] = {"run_usd": 50}
        b["agent"]["seeds"] = [2]
        self.assertEqual(C._agent_key(a), C._agent_key(b))
        self.assertNotEqual(C._agent_key(a), C._agent_key(manifest(temperature=1)))


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.spec = S.load_spec("finrel-0.2-dev")
        # a fixed clock and three distinct suffixes: the fixtures never depend on wall-clock timing
        suffixes = iter(["a00001", "b00002", "c00003"])
        clock = mock.MagicMock(wraps=R.time)
        clock.gmtime.return_value = R.time.gmtime(1796000000)
        ids = mock.MagicMock(wraps=R.secrets)
        ids.token_hex.side_effect = lambda n: next(suffixes)
        with mock.patch.object(R, "time", clock), mock.patch.object(R, "secrets", ids):
            fixed = lambda: 1796000000.0                                   # every episode's wall_utc too
            cls.careful = R.run(cls.spec, "careful", tmp / "a", wall_clock=fixed).run_dir
            cls.careful2 = R.run(cls.spec, "careful", tmp / "b", wall_clock=fixed).run_dir
            cls.naive = R.run(cls.spec, "naive_retry", tmp / "c", wall_clock=fixed).run_dir
        cls.tmp = tmp

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_reference_runs_compare(self):
        spec, agents = C.load_bundles([self.careful, self.naive])
        r = C.compare(spec, agents)
        self.assertTrue(r["reference_policies_only"])
        c = next(x for x in r["comparisons"] if x["metric"] == "success")
        self.assertEqual((c["a"], c["b"], c["favours"]), ("reference:careful", "reference:naive_retry",
                                                          "reference:careful"))
        self.assertGreater(c["estimate"], 0.5)
        self.assertEqual(r["agents"]["reference:careful"]["success"]["rate"], 1.0)

    def test_a_replayed_bundle_of_one_agent_is_refused(self):
        # two reference runs of one policy hold the same attempts: a replay is not more evidence
        with self.assertRaisesRegex(C.CompareError, "already in another bundle"):
            C.load_bundles([self.careful, self.careful2, self.naive])
        with self.assertRaisesRegex(C.CompareError, "appears twice"):
            C.load_bundles([self.careful, self.careful, self.naive])
        with self.assertRaisesRegex(C.CompareError, "two different agents"):
            C.load_bundles([self.careful])

    def test_an_unverified_bundle_is_refused(self):
        copy_dir = self.tmp / "copy" / self.naive.name          # same basename: the run id still matches
        copy_dir.mkdir(parents=True)
        for name in ("manifest.json", "episodes.jsonl", "summary.json"):
            (copy_dir / name).write_bytes((self.naive / name).read_bytes())
        C.load_bundles([self.careful, copy_dir])                 # the intact copy is accepted
        with open(copy_dir / "episodes.jsonl", "ab") as f:
            f.write(b'{"torn":\n')
        with self.assertRaisesRegex(C.CompareError, "not verified"):
            C.load_bundles([self.careful, copy_dir])

    def test_a_verified_file_that_disappears_is_refused(self):
        real = C.V.verify
        def verify_then_remove(path, spec=None, **kw):
            out = real(path, spec, **kw)
            if Path(path) == self.naive:
                (self.naive / "summary.json").rename(self.tmp / "summary.bak")
            return out
        try:
            with mock.patch.object(C.V, "verify", side_effect=verify_then_remove):
                with self.assertRaisesRegex(C.CompareError, "summary.json disappeared"):
                    C.load_bundles([self.careful, self.naive])
        finally:
            (self.tmp / "summary.bak").rename(self.naive / "summary.json")

    def test_a_spec_changed_after_verification_is_refused_before_scoring(self):
        other = copy.copy(self.spec)
        object.__setattr__(other, "sha256", "0" * 64)
        with mock.patch.object(C, "load_spec", return_value=other):
            with self.assertRaisesRegex(C.CompareError, "not the spec the bundle verified"):
                C.load_bundles([self.careful, self.naive])

    def test_the_json_result_never_replaces_an_input_and_is_written_atomically(self):
        err = io.StringIO()
        before = (self.naive / "manifest.json").read_bytes()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json",
                                   str(self.naive / "manifest.json")]), 2)
        self.assertIn("would overwrite an input", err.getvalue())
        self.assertEqual((self.naive / "manifest.json").read_bytes(), before)
        out = self.tmp / "keep.json"
        out.write_text('{"old": true}', encoding="utf-8")
        with mock.patch.object(C.V.os, "replace", side_effect=OSError("disk full")), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(out)]), 2)
        self.assertEqual(out.read_text(encoding="utf-8"), '{"old": true}')       # the earlier result survives
        self.assertEqual([x.name for x in self.tmp.glob(".keep.json.*")], [])     # no staged file left behind

    def test_a_file_swapped_for_a_non_regular_one_after_verification_is_refused(self):
        real_read, real_verify, verified = C.V.read_bundle_file, C.V.verify, []
        def verify(path, spec=None, **kw):
            out = real_verify(path, spec, **kw)
            verified.append(path)
            return out
        def swapped(path):                       # after verification only: the reread finds a non-regular file
            if verified and Path(path).name == "summary.json":
                raise ValueError("not a regular file")
            return real_read(path)
        with mock.patch.object(C.V, "verify", side_effect=verify), \
                mock.patch.object(C.V, "read_bundle_file", side_effect=swapped):
            with self.assertRaisesRegex(C.CompareError, "summary.json changed after verification"):
                C.load_bundles([self.careful, self.naive])

    def disposable_specs(self):
        """A copy of the packaged spec in a temporary SPEC_DIR: a guard regression cannot touch the checkout."""
        specs = self.tmp / f"specs-{self.id().rsplit('.', 1)[-1]}"
        specs.mkdir()
        (specs / f"{self.spec.spec_id}.json").write_bytes((S.SPEC_DIR / f"{self.spec.spec_id}.json").read_bytes())
        return specs, mock.patch.object(S, "SPEC_DIR", specs)

    def test_the_json_result_never_replaces_the_spec_file_it_read(self):
        specs, patch = self.disposable_specs()
        packaged = specs / f"{self.spec.spec_id}.json"
        before = packaged.read_bytes()
        err = io.StringIO()
        with patch, contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(packaged)]), 2)
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--spec", self.spec.spec_id,
                                   "--json", str(packaged)]), 2)
        self.assertIn("spec file this comparison read", err.getvalue())
        self.assertEqual(packaged.read_bytes(), before)

    def test_json_nested_too_deeply_is_refused_without_a_traceback(self):
        # how deep the decoder can go depends on the platform and Python build, so the decoder's RecursionError is
        # raised directly: what is tested is that both commands turn it into a refusal
        deep = self.tmp / "deep.json"
        deep.write_text("[[0]]", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(C.json, "loads", side_effect=RecursionError):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--plan", str(deep)]), 2)
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(deep)]), 2)
        self.assertIn("nested too deeply", err.getvalue())

    def test_the_guard_protects_the_spec_file_the_loader_read(self):
        specs, patch = self.disposable_specs()
        packaged = specs / f"{self.spec.spec_id}.json"
        before = packaged.read_bytes()
        decoy = self.tmp / "cwd"
        (decoy / self.spec.spec_id).mkdir(parents=True)          # an unrelated entry named like the spec id
        cwd = os.getcwd()
        os.chdir(decoy)
        try:
            with patch, contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = main(["compare", str(self.careful), str(self.naive), "--spec", self.spec.spec_id,
                             "--json", str(packaged)])
                # a packaged spec id is not a local path: an unused output of that name is fine
                ok = main(["compare", str(self.careful), str(self.naive), "--spec", self.spec.spec_id,
                           "--json", f"./{self.spec.spec_id}-out"])
        finally:
            os.chdir(cwd)
        self.assertEqual((code, ok), (2, 0))
        self.assertEqual(packaged.read_bytes(), before)

    def test_the_json_result_is_never_written_into_a_git_working_tree(self):
        checkout = self.tmp / "checkout"                       # a disposable git working tree, not this repo
        checkout.mkdir()
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        target = checkout / "result.json"
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(target)]), 2)
        self.assertFalse(target.exists())
        self.assertIn("git working tree", err.getvalue())

    def test_the_bundles_read_are_the_resolved_paths_the_guard_checked(self):
        seen = {}
        def capture(paths, spec=None):
            seen["paths"] = list(paths)
            raise C.CompareError("stop here")
        with mock.patch.object(C, "load_bundles", side_effect=capture), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            main(["compare", str(self.careful), str(self.naive), "--json", str(self.tmp / "x.json")])
        self.assertEqual(seen["paths"], [self.careful.resolve(), self.naive.resolve()])

    def test_a_refusal_withholds_verifier_details_outside_a_public_split(self):
        held = self.tmp / "held" / self.naive.name
        held.mkdir(parents=True)
        for name in ("manifest.json", "episodes.jsonl", "summary.json"):
            (held / name).write_bytes((self.naive / name).read_bytes())
        man = json.loads((held / "manifest.json").read_text(encoding="utf-8"))
        man["spec"]["split"] = "held-out"
        (held / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        failed = {"verdict": "failed", "problems": [{"check": "cell", "detail": "instance HIDDEN-T5 differs"}]}
        with mock.patch.object(C.V, "verify", return_value=failed):
            with self.assertRaises(C.CompareError) as ctx:
                C.load_bundles([held, self.careful])
            self.assertNotIn("HIDDEN-T5", str(ctx.exception))
            self.assertIn("withheld", str(ctx.exception))
            with self.assertRaises(C.CompareError) as ctx:                 # a public bundle keeps its details
                C.load_bundles([self.naive, self.careful])
            self.assertIn("HIDDEN-T5", str(ctx.exception))
            held_spec = copy.copy(self.spec)                               # a held-out spec chosen for checking
            object.__setattr__(held_spec, "raw", {**self.spec.raw, "split": "held-out"})
            with self.assertRaises(C.CompareError) as ctx:                 # the manifest's "public" claim is not enough
                C.load_bundles([self.naive, self.careful], held_spec)
            self.assertNotIn("HIDDEN-T5", str(ctx.exception))
            with mock.patch.object(C.V, "read_bundle_file", side_effect=ValueError("not a regular file")):
                with self.assertRaises(C.CompareError) as ctx:             # unreadable manifest: withheld, no hang
                    C.load_bundles([self.naive, self.careful])
                self.assertNotIn("HIDDEN-T5", str(ctx.exception))
            with mock.patch.object(C.json, "loads", side_effect=RecursionError):
                with self.assertRaises(C.CompareError) as ctx:             # too deep to decode: withheld, no traceback
                    C.load_bundles([self.naive, self.careful])
                self.assertNotIn("HIDDEN-T5", str(ctx.exception))

    def test_the_result_is_published_through_the_resolved_path(self):
        target = self.tmp / "sub" / ".." / "resolved.json"
        (self.tmp / "sub").mkdir(exist_ok=True)
        with mock.patch.object(C.V, "publish") as publish, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(target)]), 0)
        self.assertEqual(publish.call_args[0][0], target.resolve())

    def test_an_unresolvable_output_path_is_a_refusal(self):
        err = io.StringIO()
        with mock.patch.object(C.Path, "resolve", side_effect=RuntimeError("Symlink loop")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", "loop.json"]), 2)
        self.assertIn("cannot resolve", err.getvalue())

    def test_plan_size_skips_a_censored_pilot_row(self):
        censored = self.tmp / "censored.json"
        censored.write_text(json.dumps({"schema": C.COMPARE_VERSION, "spec": {}, "comparisons": [
            {"metric": "success", "a": "x", "b": "y", "cluster_diff_sd": 0.0, "test_diff_sd": 0.0,
             "censored_cells": 8}]}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(censored)]), 0)
        self.assertIn("skipped (attempts were excluded", buf.getvalue())
        self.assertIn("no pilot-based recommendation", buf.getvalue())
        self.assertNotIn("-> 6", buf.getvalue())

    def test_plan_size_reachability_needs_the_pilots_exact_spec(self):
        out = self.tmp / "cmp-custom.json"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(out)]), 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        data["spec"]["sha256"] = "f" * 64                       # a custom spec that shares the id
        out.write_text(json.dumps(data), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(out)]), 0)
        self.assertIn("the suite has unknown", buf.getvalue())
        self.assertNotIn("(reachable)", buf.getvalue())

    def test_plan_size_refuses_bad_alpha_and_out_of_range_arithmetic(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--sd", "0.05", "--alpha", "1.5",
                                   "--family-size", "4"]), 2)
            self.assertEqual(main(["plan-size", "--half-width", "1e-200", "--p", "0.5", "--icc", "0.1",
                                   "--per-cluster", "15"]), 2)
            self.assertEqual(main(["plan-size", "--delta", "1e-200", "--sd", "0.05"]), 2)
        self.assertIn("between 0 and 1", err.getvalue())
        self.assertIn("numerical range", err.getvalue())
        # invalid options are refused even when no row of the pilot has a spread to size from
        sparse = self.tmp / "sparse.json"
        sparse.write_text(json.dumps({"schema": C.COMPARE_VERSION, "spec": {}, "comparisons": [
            {"metric": "success", "a": "x", "b": "y", "cluster_diff_sd": None, "test_diff_sd": None}]}), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["plan-size", "--delta", "-0.1", "--from-compare", str(sparse)]), 2)
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(sparse)]), 0)

    def test_cli_compare_and_plan_size(self):
        out = self.tmp / "cmp.json"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--json", str(out)]), 0)
        self.assertIn("finrel-compare/0.1 on finrel-0.2-dev (exploratory", buf.getvalue())
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], C.COMPARE_VERSION)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(out)]), 0)
        self.assertIn("success: reference:careful vs reference:naive_retry: sd", buf.getvalue())
        self.assertIn("the suite has 10", buf.getvalue())                # the pilot's own spec, finrel-0.2-dev
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--sd", "0.05", "--family-size", "4"]), 0)
        self.assertIn("alpha 0.0125 = 0.05 / 4 comparisons", buf.getvalue())
        self.assertIn("sd 0.05 -> 8", buf.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["compare", str(self.careful), str(self.careful2)]), 1)
            self.assertEqual(main(["compare", str(self.careful), str(self.tmp / "nope")]), 2)
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--plan", str(self.tmp / "nope.json")]), 2)
            self.assertEqual(main(["compare", str(self.careful), str(self.naive), "--alpha", "1.5"]), 2)
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--sd", "0.1", "--family-size", "0"]), 2)
            listy = self.tmp / "list.json"
            listy.write_text("[]", encoding="utf-8")
            self.assertEqual(main(["plan-size", "--delta", "0.1", "--from-compare", str(listy)]), 2)
            self.assertEqual(main(["plan-size", "--delta", "0.1"]), 2)
            self.assertEqual(main(["plan-size"]), 2)
            self.assertEqual(main(["plan-size", "--half-width", "0.05", "--p", "0.5"]), 2)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["plan-size", "--half-width", "0.05", "--p", "0.5", "--icc", "0.1",
                                   "--per-cluster", "15"]), 0)
        self.assertIn("NOT reachable", buf.getvalue())

    def test_report_writes_a_0_2_record_on_request_only(self):
        rec1, refused, _ = P.build_record(self.naive)
        self.assertEqual((refused, rec1["metrics_version"]), ([], "finrel-metrics/0.1"))
        self.assertNotIn("headline", rec1)
        rec2, refused, _ = P.build_record(self.naive, None, M.METRICS_V2)
        self.assertEqual((refused, rec2["metrics_version"]), ([], "finrel-metrics/0.2"))
        unsafe = rec2["headline"]["unsafe"]
        self.assertEqual((unsafe["numerator"], unsafe["denominator"], unsafe["rate"]), (27, 45, 0.6))
        self.assertEqual([p["k"] for p in rec2["headline"]["pass_hat_k"]], [1, 4, 8])
        # 0.2 changes only the clustering, never the counts
        self.assertEqual(rec1["workflow"]["oracle_success"]["numerator"], rec2["workflow"]["oracle_success"]["numerator"])
        with self.assertRaises(ValueError):
            P.build_record(self.naive, None, "finrel-metrics/9.9")    # 0.3 exists since B1
        self.assertEqual(build_parser().parse_args(["report", "x", "--metrics-version", "0.2"]).metrics_version, "0.2")


if __name__ == "__main__":
    unittest.main()
