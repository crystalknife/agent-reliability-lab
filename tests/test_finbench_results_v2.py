"""finrel-results/0.2 and outside submissions (B5). Every study here is made up for the test: scripted agents stand in for
models, and nothing of it is evidence about a model."""

import contextlib
import copy
import datetime
import functools
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.finbench import __main__ as CLI
from minilab.finbench import compare as C
from minilab.finbench import multiagent_metrics as MM
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import verify as V

from test_finbench_hosted import HostedCase

SPEC = S.load_spec("finrel-0.2-dev")
TEAM = S.load_spec("finrel-0.6-team")
V3, V4 = "finrel-metrics/0.3", "finrel-metrics/0.4"
STUDY = "made-up-study"
COMPARE = f"compare-{SPEC.spec_id}.json"
COLUMNS = {"workflow_success", "pass_hat_8", "unsafe_rate", "breach_rate", "horizon_80_minutes", "multiagent_loss",
           "cost_per_success_usd"}


def scripted(name, policy):
    return R.ModelAgent(name, "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent(policy))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8"))


class Temp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        specs = mock.patch.object(RES, "load_spec", functools.lru_cache(None)(S.load_spec))    # read once, not per build
        specs.start()
        cls.addClassCleanup(specs.stop)
        cls.root = Path(cls._tmp.name)

    def fresh(self):
        return Path(tempfile.mkdtemp(dir=self.root))

    def page_accepts(self, results):
        """What the website refuses a file for."""
        entries = {e["entry_id"]: e for e in results["entries"]}
        self.assertEqual(len(entries), len(results["entries"]))
        for e in results["entries"]:
            self.assertIn(e["spec_id"], results["specs"])
            self.assertEqual(set(e["headline"]), COLUMNS)
            for name, c in e["headline"].items():
                self.assertEqual(set(c), {"value", "ci95", "clusters", "reason"})
                self.assertTrue(c["value"] is not None or c["reason"], (e["entry_id"], name))
        for study in results.get("unranked", ()):
            self.assertEqual(set(study), {"study_id", "spec_id", "reason"})
            self.assertTrue(all(study.values()))
        if results["ranking"] is None:
            return
        self.assertTrue(results["ranking"]["studies"])
        banded = []
        for study in results["ranking"]["studies"]:
            self.assertEqual([b["band"] for b in study["bands"]], list(range(1, len(study["bands"]) + 1)))
            self.assertTrue(study["bands"])
            for agent in (a for b in study["bands"] for a in b["agents"] or self.fail("an empty band")):
                self.assertTrue(agent["entry_ids"])
                banded += agent["entry_ids"]
                for e in agent["entry_ids"]:
                    self.assertEqual((entries[e]["study_id"], entries[e]["spec_id"]), (study["study_id"], study["spec_id"]))
        self.assertEqual(len(banded), len(set(banded)))
        self.assertEqual({e["entry_id"] for e in results["entries"] if e["evidence_grade"] == "confirmatory"}, set(banded))


DESIGN = {"seeds": [1, 2], "repeats": 1, "minimum_shared_generator_templates": 10}


class Ranking(Temp):
    """A made-up study of two scripted agents with a registered plan, broken in one way per test."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        runs = cls.root / "runs"
        good, bad = scripted("scripted-good", "careful"), scripted("scripted-bad", "overclaim")
        cls.bundles = {f"good-{seed}": R.run(SPEC, "careful", runs, agent=good, seeds=[seed]).run_dir for seed in (1, 2)}
        cls.bundles["bad"] = R.run(SPEC, "careful", runs, agent=bad, seeds=[1, 2]).run_dir
        cls.study = cls.root / "good" / RES.STUDIES / STUDY
        cls.study.mkdir(parents=True)
        for name, bundle in cls.bundles.items():
            SUB.submit(bundle, name, "made up", reexecute_n=0, out=cls.root / "good" / "finrel", metrics_version=V3,
                       study_id=STUDY, date="2026-12-22")
        plan = {"schema": C.PLAN_SCHEMA, "plan_id": "made-up-plan", "metrics_version": "finrel-metrics/0.2", "alpha": 0.05,
                "spec": {"spec_id": SPEC.spec_id, "sha256": SPEC.sha256}, "correction": "holm", "comparisons": "all_pairs",
                "agents": [{"label": "Good", "match": {"model_id": "scripted-good"}},
                           {"label": "Bad", "match": {"model_id": "scripted-bad"}}],
                "design": DESIGN}
        write(cls.study / "plan.json", plan)
        cls.agents = C.load_bundles(list(cls.bundles.values()))[1]
        write(cls.study / COMPARE, C.compare(SPEC, cls.agents, *cls.plan_args(cls.study / "plan.json")))
        write(cls.study / "study.json", {"schema": RES.STUDY_SCHEMA, "id": STUDY})
        cls.register(cls.root / "good", cls.study / "plan.json", "2026-01-01")

    @staticmethod
    def plan_args(path):
        plan, digest = C.load_plan(path)
        return plan, 0.05, digest

    @staticmethod
    def register(root, plan, date):
        write(root / RES.STUDIES / RES.PLANS_FILE, {"schema": RES.PLANS_SCHEMA, "plans": [
            {"plan_id": read(plan)["plan_id"], "sha256": hashlib.sha256(plan.read_bytes()).hexdigest(), "registered": date}]})

    def setUp(self):
        self.tree = self.fresh() / "tree"
        shutil.copytree(self.root / "good", self.tree)
        self.study = self.tree / RES.STUDIES / STUDY

    def build(self):
        return RES.build(self.tree / "finrel")

    def refused(self, pattern):
        with self.assertRaisesRegex(RES.ResultsError, pattern):
            self.build()

    @contextlib.contextmanager
    def edited(self, name=COMPARE):
        obj = read(self.study / name)
        yield obj
        write(self.study / name, obj)

    def replan(self, date="2026-01-01", again=True, **changes):
        """Another plan in the study, registered, and named by the comparison (`again`: made anew with it)."""
        with self.edited("plan.json") as plan:
            plan.update(changes)
        self.register(self.tree, self.study / "plan.json", date)
        if again:
            write(self.study / COMPARE, C.compare(SPEC, self.agents, *self.plan_args(self.study / "plan.json")))
        else:
            with self.edited() as result:
                result["plan"]["sha256"] = hashlib.sha256((self.study / "plan.json").read_bytes()).hexdigest()

    def test_a_registered_study_earns_rank_bands(self):
        built = self.build()
        (study,), result = built["ranking"]["studies"], read(self.study / COMPARE)
        self.assertEqual({k: v for k, v in study.items() if k not in ("bands", "plan_sha256", "rule")},
                         {"study_id": STUDY, "spec_id": SPEC.spec_id, "plan_id": "made-up-plan", "registered": "2026-01-01",
                          "alpha": 0.05, "common_cells": result["rank_bands"]["common_cells"]})
        self.assertEqual(study["plan_sha256"], hashlib.sha256((self.study / "plan.json").read_bytes()).hexdigest())
        self.assertEqual(study["rule"], result["rank_bands"]["rule"])
        self.assertEqual(study["bands"], [
            {"band": 1, "agents": [{"label": "Good", "entry_ids": ["good-1", "good-2"], "success_on_common_cells": 1.0}]},
            {"band": 2, "agents": [{"label": "Bad", "entry_ids": ["bad"],
                                    "success_on_common_cells": result["rank_bands"]["bands"][1]["success_on_common_cells"][0]}]}])
        self.assertIn("The bands come only from the confirmatory studies", built["notice"])
        self.assertEqual({e["study_id"] for e in built["entries"]}, {STUDY})
        self.page_accepts(built)
        json.loads(RES.render(built).decode("utf-8"), parse_constant=self.fail)

    def test_only_the_entries_of_a_ranking_are_confirmatory(self):
        other = R.run(SPEC, "overclaim", self.fresh(), agent=scripted("another", "careful"), seeds=[1]).run_dir
        for name, study_id in (("other", None), ("other-spec", STUDY)):
            SUB.submit(other, name, "x", reexecute_n=0, out=self.tree / "finrel", study_id=study_id)
        built = self.build()
        self.page_accepts(built)
        entries = {e["entry_id"]: e for e in built["entries"]}
        self.assertEqual({name: e["evidence_grade"] for name, e in entries.items()},
                         {"good-1": "confirmatory", "good-2": "confirmatory", "bad": "confirmatory", "other": "pilot",
                          "other-spec": "pilot"})
        self.assertEqual(entries["other"]["claims_notice"], R.MODEL_CLAIMS_NOTICE)
        self.assertEqual(entries["bad"]["claims_notice"], RES.CONFIRMATORY)
        for false in ("Pilot", "not a model ranking", "no statistical claim"):
            self.assertNotIn(false, RES.CONFIRMATORY)
        record = read(self.tree / "finrel" / "bad" / "record.json")
        self.assertEqual((record["evidence_grade"], record["claims_notice"]), ("pilot", R.MODEL_CLAIMS_NOTICE))
        write(self.study / COMPARE, C.compare(SPEC, self.agents))        # no ranking: every entry keeps its record's grade
        self.assertEqual({e["evidence_grade"] for e in self.build()["entries"]}, {"pilot"})

    def test_the_registered_bytes_survive_a_windows_checkout(self):
        plan = self.study / "plan.json"
        plan.write_bytes(plan.read_bytes().replace(b"\n", b"\r\n"))
        self.assertIsNotNone(self.build()["ranking"])

    def test_agents_a_study_does_not_separate_share_a_band_in_the_files_order(self):
        with self.edited() as result:
            for c in result["comparisons"]:
                c.update(p_value=0.5, p_holm=1.0, significant=False)
            result["rank_bands"]["bands"] = [{"band": 1, "agents": ["Good", "Bad"], "success_on_common_cells": [0.0, 0.0]}]
        built = self.build()
        (band,) = built["ranking"]["studies"][0]["bands"]
        self.assertEqual([a["label"] for a in band["agents"]], ["Good", "Bad"])
        self.assertNotIn(b"-0.0", RES.render(built["ranking"]))

    def test_an_exploratory_comparison_never_ranks(self):
        write(self.study / COMPARE, C.compare(SPEC, self.agents))
        built = self.build()
        self.assertIsNone(built["ranking"])
        self.assertEqual(built["notice"], RES.NOTICE)
        self.page_accepts(built)
        with self.edited() as result:
            result["evidence"] = "confirmatory"
        self.refused("evidence must be")

    def test_reference_policies_alone_never_rank(self):
        agents = [dict(a, agent={"kind": "reference", "policy": a["label"]}, evidence_grade="harness_validation")
                  for a in self.agents]
        (self.study / "plan.json").unlink()                            # not even with a plan that is not registered
        write(self.study / COMPARE, {**C.compare(SPEC, agents), "evidence": "as_planned"})
        self.assertIsNone(self.build()["ranking"])
        with self.edited() as result:                                  # models called reference policies
            result["agents"]["scripted-bad"]["agent"] = {"kind": "model", "model_id": "scripted-bad"}
        self.refused("reference_policies_only is not what its agents say")

    def test_the_plan_must_be_the_registered_one(self):
        plan = (self.study / "plan.json").read_bytes()
        (self.study / "plan.json").unlink()
        self.refused(f"{STUDY}/{COMPARE}: it is as_planned, but the study has no plan.json")
        (self.study / "plan.json").write_bytes(plan + b" ")            # another plan than the comparison's
        self.refused("another SHA-256")
        (self.study / "plan.json").write_bytes(plan)
        registry = self.tree / RES.STUDIES / RES.PLANS_FILE
        write(registry, {"schema": RES.PLANS_SCHEMA, "plans": []})
        self.refused("is not in registered-plans.json")
        registry.unlink()
        self.refused("is not in registered-plans.json")
        self.register(self.tree, self.study / "plan.json", "2026-01-01")
        raw = read(registry)
        raw["plans"][0]["plan_id"] = "another"
        write(registry, raw)
        self.refused("another plan_id")

    def test_the_plan_must_be_registered_on_an_earlier_day_than_every_run(self):
        started = datetime.datetime.strptime(self.bundles["good-1"].name[:8], "%Y%m%d").date()
        for day in (started, started + datetime.timedelta(days=1)):
            self.register(self.tree, self.study / "plan.json", day.isoformat())
            self.refused("not before the day run")
        self.register(self.tree, self.study / "plan.json", (started - datetime.timedelta(days=1)).isoformat())
        self.assertIsNotNone(self.build()["ranking"])

    def test_the_registry_is_checked(self):
        registry = self.tree / RES.STUDIES / RES.PLANS_FILE
        plan = read(registry)["plans"][0]
        for plans, pattern in (([{**plan, "registered": "2026-1-1"}], "ValueError"), ([plan, plan], "registered twice"),
                               ([{**plan, "sha256": "ABC"}], "64 lower-case"), ([{**plan, "note": "x"}], "a plan is"),
                               ([{**plan, "registered": "20260101"}], "YYYY-MM-DD|ValueError"), ([None], "TypeError"),
                               (None, "TypeError")):
            write(registry, {"schema": RES.PLANS_SCHEMA, "plans": plans})
            self.refused(f"registered-plans.json: .*({pattern})")
        write(registry, {"schema": "other", "plans": []})
        self.refused("schema must be finrel-registered-plans/0.1")

    def test_the_plan_and_the_comparison_must_be_for_the_shipped_spec(self):
        other = S.load_spec("finrel-0.3-dev")
        self.replan(again=False, spec={"spec_id": other.spec_id, "sha256": other.sha256})
        self.refused("its plan is for another spec")
        with self.edited() as result:
            result["spec"]["sha256"] = "0" * 64
        self.refused(f"{STUDY}/{COMPARE}: its spec .id and digest. is not one shipped")
        with self.edited() as result:
            result["spec"]["sha256"] = SPEC.sha256
        (self.study / COMPARE).rename(self.study / f"compare-{other.spec_id}.json")
        self.refused("named for another suite")

    def test_one_plan_serves_one_study(self):
        shutil.copytree(self.study, self.study.with_name("second-try"))
        write(self.study.with_name("second-try") / "study.json", {"schema": RES.STUDY_SCHEMA, "id": "second-try"})
        self.refused("already used its plan")

    def test_every_run_must_be_published_once_in_this_study(self):
        entries = self.tree / "finrel"
        shutil.copytree(entries / "bad", entries / "bad-again")
        meta = read(entries / "bad-again" / "entry.json")
        write(entries / "bad-again" / "entry.json", {**meta, "entry_id": "bad-again"})
        self.refused("must be published by exactly one entry")
        shutil.rmtree(entries / "bad-again")
        write(entries / "bad" / "entry.json", {k: v for k, v in meta.items() if k != "study_id"})
        self.refused("must be published by exactly one entry, of this study and spec")
        shutil.rmtree(entries / "bad")
        self.refused("must be published by exactly one entry")

    def test_a_published_run_of_a_compared_agent_cannot_be_left_out(self):
        with self.edited() as result:                                  # only one of its two runs is compared
            good = result["agents"]["Good"]
            good["bundles"].remove(self.bundles["good-2"].name)
            good["success"].update({k: good["success"][k] // 2 for k in ("numerator", "denominator")})
        self.refused("but the comparison leaves it out")

    def test_an_agent_cannot_take_another_agents_place(self):
        def swapped(agents):                                           # the runs of each under the other's name
            a, b = agents["Good"], agents["Bad"]
            a["bundles"], b["bundles"] = b["bundles"], a["bundles"]

        def renamed(agents):
            agents["Best"] = agents.pop("Good")

        def adapter(agents):
            agents["Good"]["agent"]["adapter_version"] = "another"

        def twice(agents):
            agents["Good"]["bundles"] *= 2

        def none(agents):
            agents["Good"]["bundles"] = []
        for edit, pattern in ((swapped, "is of another agent than"), (renamed, "its agents are not the plan's"),
                              (adapter, "is of another agent than Good"), (twice, "lists a run twice"),
                              (none, "Good has no run")):
            with self.subTest(edit.__name__):
                self.setUp()
                with self.edited() as result:
                    edit(result["agents"])
                self.refused(pattern)

    def test_the_planned_size_must_be_reached(self):
        self.replan(design={**DESIGN, "minimum_shared_generator_templates": 11})
        self.refused("does not show the plan's minimum of 11")
        with self.edited() as result:                                  # one template has no test, and nothing was excluded
            for c in result["comparisons"]:
                c.update(clusters=1, p_value=None, p_holm=None, significant=False)
        self.refused("does not show the plan's minimum of 11")
        self.replan(design={**DESIGN, "minimum_shared_generator_templates": 11})
        with self.edited() as result:                                  # the flag alone does not decide
            for c in result["comparisons"]:
                c["below_plan_minimum"] = False
        self.refused("does not show the plan's minimum of 11")
        with self.edited() as result:
            for c in result["comparisons"]:
                c["clusters"] = 11
        self.refused("does not show the plan's minimum of 11")
        self.replan(design={"seeds": [1, 2], "repeats": 1})
        self.refused("states no design.minimum_shared_generator_templates")

    def test_a_study_with_an_untested_comparison_never_ranks(self):
        """One attempt that a provider or a spending cap ended leaves its comparison without a p-value."""
        agents = [dict(a, facts=[dict(f, valid=f["valid"] and (i > 0 or a["label"] != "scripted-good"))
                                 for i, f in enumerate(a["facts"])]) for a in self.agents]
        result = C.compare(SPEC, agents, *self.plan_args(self.study / "plan.json"))
        self.assertIsNone(result["rank_bands"]["bands"])
        self.assertNotIn("unranked", self.build())
        write(self.study / COMPARE, result)
        built = self.build()
        self.assertIsNone(built["ranking"])
        (lost,) = built["unranked"]                                    # and the page can say so
        self.assertEqual((lost["study_id"], lost["spec_id"]), (STUDY, SPEC.spec_id))
        self.assertRegex(lost["reason"], "no test of Bad vs Good.*excluded")
        self.assertEqual({e["evidence_grade"] for e in built["entries"]}, {"pilot"})
        self.page_accepts(built)

    def test_the_runs_have_the_plans_seeds_and_repeats(self):
        for change, pattern in (({"seeds": [3]}, r"seeds of \w+ are \[1, 2\], not the plan's \[3\]"),
                                ({"seeds": None}, r"not the plan's \[1, 2, 3\]"), ({"repeats": 8}, "repeats")):
            with self.subTest(change):
                self.replan(design={**DESIGN, **change})
                self.refused(pattern)
        for missing in ("seeds", "repeats"):
            self.replan(design={k: v for k, v in DESIGN.items() if k != missing})
            self.refused("states no design.seeds or design.repeats")

    def test_the_runs_cover_the_whole_suite(self):
        """A model can be given another policy's cells, and those are only a part of the suite."""
        shutil.rmtree(self.tree / "finrel")
        part = {name: R.run(SPEC, "naive_retry", self.fresh(), agent=scripted(name, policy), seeds=[1, 2]).run_dir
                for name, policy in (("scripted-good", "careful"), ("scripted-bad", "overclaim"))}
        for name, bundle in part.items():
            SUB.submit(bundle, name, "x", reexecute_n=0, out=self.tree / "finrel", metrics_version=V3, study_id=STUDY)
        self.agents = C.load_bundles(list(part.values()))[1]
        self.replan(design={**DESIGN, "minimum_shared_generator_templates": 2})
        self.refused(r"run \S+ of \w+ is not a run of the whole suite")

    def test_a_plan_that_names_a_scripted_policy_never_ranks(self):
        agents = [dict(a, agent={"kind": "reference", "policy": "overclaim"}) if a["label"] == "scripted-bad" else a
                  for a in self.agents]
        self.replan(again=False, agents=[{"label": "Good", "match": {"model_id": "scripted-good"}},
                                         {"label": "Bad", "match": {"policy": "overclaim"}}])
        write(self.study / COMPARE, C.compare(SPEC, agents, *self.plan_args(self.study / "plan.json")))
        self.refused("names a scripted policy")

    def test_an_entry_of_another_suite_is_not_the_studys_run(self):
        load = RES._load

        def moved(folder):
            entry, record = load(folder)
            return ({**entry, "spec_id": "finrel-0.3-dev"} if entry["entry_id"] == "bad" else entry), record
        with mock.patch.object(RES, "_load", moved):
            self.refused("must be published by exactly one entry, of this study and spec")

    def test_a_comparison_without_rank_bands_is_refused(self):
        self.replan(comparisons=[{"a": "Good", "b": "Bad", "metric": "unsafe"}])
        self.refused("it has no rank bands .rank bands need every pair")

    def test_an_edited_comparison_does_not_rank(self):
        def swap(result):
            first, second = result["rank_bands"]["bands"]
            first["agents"], second["agents"] = second["agents"], first["agents"]

        def drop(result):
            result["comparisons"].pop()

        def verdict(result):
            result["comparisons"][0]["significant"] = not result["comparisons"][0]["significant"]

        def adjusted(result):
            result["comparisons"][0]["p_holm"] /= 2

        def alpha(result):
            result["alpha"] = 0.5

        def success(result):
            result["agents"]["Bad"]["success"]["numerator"] += 1

        def one_band(result):
            one, two = result["rank_bands"]["bands"]
            result["rank_bands"]["bands"] = [{"band": 1, "agents": one["agents"] + two["agents"], "success_on_common_cells":
                                              one["success_on_common_cells"] + two["success_on_common_cells"]}]

        def renumbered(result):
            result["rank_bands"]["bands"][1]["band"] = 3

        def empty_band(result):
            result["rank_bands"]["bands"].append({"band": 3, "agents": [], "success_on_common_cells": []})

        def no_bands(result):
            result["rank_bands"]["bands"] = []

        def no_agent(result):
            result["rank_bands"]["bands"].pop()

        def common(result):
            result["rank_bands"]["common_cells"] = 10 ** 6

        def not_a_number(result):
            result["rank_bands"]["bands"][0]["success_on_common_cells"] = ["1.0"]
        for edit, pattern in ((swap, "do not follow from its comparisons"), (drop, "comparisons are not the plan's"),
                              (verdict, "do not follow from its p-values"), (adjusted, "do not follow from its p-values"),
                              (alpha, "alpha or correction"), (success, "successes of Bad"),
                              (one_band, "do not follow from its comparisons"),
                              (renumbered, "do not follow from its comparisons"),
                              (empty_band, "do not follow from its comparisons"),
                              (no_bands, "do not hold every agent once"), (no_agent, "do not hold every agent once"),
                              (common, "common_cells"), (not_a_number, "malformed .TypeError")):
            with self.subTest(edit.__name__):
                self.setUp()
                with self.edited() as result:
                    edit(result)
                self.refused(f"{STUDY}/{COMPARE}: .*{pattern}")

    def test_an_entry_names_a_study_that_is_published(self):
        shutil.rmtree(self.study)
        self.refused(f"its study {STUDY} is not in finrel-studies")
        meta = read(self.tree / "finrel" / "bad" / "entry.json")
        write(self.tree / "finrel" / "bad" / "entry.json", {**meta, "study_id": "../elsewhere"})
        self.refused("study_id must match")

    def test_a_study_folder_holds_only_what_a_study_publishes(self):
        (self.study.parent / ".draft").mkdir()
        (self.study.parent / ".draft" / "anything.txt").write_text("x")
        self.assertIsNotNone(self.build()["ranking"])                  # a "." folder is ignored, as for entries
        for name in ("notes.txt", "compare.json", "study-2.json", "episodes.jsonl", ".hidden", "multiagent-finrel-0.6-team.json",
                     "multiagent-finrel-0.6-team--someone.json"):
            with self.subTest(name):
                (self.study / name).write_text("{}", encoding="utf-8")
                self.refused("not a file a study publishes")
                (self.study / name).unlink()
        (self.study / "plan-2.json").mkdir()
        self.refused("not a file a study publishes")
        (self.study / "plan-2.json").rmdir()
        (self.study.parent / "registered-plan.json").write_text("{}", encoding="utf-8")
        self.refused("neither a study folder nor registered-plans.json")

    def test_a_published_study_is_whole(self):
        """Also one that ranks nothing: a run that is gone, or a comparison that was not committed, must not go unnoticed."""
        write(self.study / COMPARE, C.compare(SPEC, self.agents))                                  # exploratory
        self.assertIsNone(self.build()["ranking"])
        shutil.rmtree(self.tree / "finrel" / "bad")
        self.refused(f"run {self.bundles['bad'].name} .*not published")
        (self.study / COMPARE).unlink()
        self.refused("plan.json, but no comparison")

    def test_malformed_study_files_are_refused_without_a_traceback(self):
        good = (self.study / COMPARE).read_bytes()
        for name, data, pattern in (
                (COMPARE, b"{", "not valid JSON"), (COMPARE, b"[]", "not a JSON object"),
                (COMPARE, b"[" * 200000, "not valid JSON"), (COMPARE, b'{"a": 1, "a": 2}', "duplicate key"),
                (COMPARE, b'{"a": NaN}', "NaN is not a JSON value"), (COMPARE, b'{"a": 1e999}', "not a finite number"),
                (COMPARE, b"\xff", "not valid JSON"), (COMPARE, b"{}", "schema must be finrel-compare/0.1"),
                (COMPARE, json.dumps({k: v for k, v in json.loads(good).items() if k != "comparisons"}).encode(),
                 "malformed .KeyError"),
                (COMPARE, json.dumps({**json.loads(good), "agents": [1]}).encode(), "malformed"),
                (COMPARE, json.dumps({**json.loads(good), "plan": None}).encode(), "malformed"),
                ("plan.json", b'{"schema": "finrel-confirmatory-plan/0.1"}', "plan_id must be"),
                ("study.json", b'{"schema": "finrel-study/0.1", "id": "another"}', "no study.json with this id"),
                ("study.json", b'{"schema": "finrel-study/0.2", "id": "%s", "attestations": [{"by": "x"}]}' % STUDY.encode(),
                 "attestations are for suites that are not public"),
                ("study.json", b'{"schema": "finrel-study/9"}', "schema must be finrel-study/0.1")):
            with self.subTest(name=name, data=data[:40]):
                self.setUp()
                (self.study / name).write_bytes(data)
                self.refused(pattern)
        err = io.StringIO()
        with mock.patch.object(RES.build, "__defaults__", (self.tree / "finrel",)), contextlib.redirect_stderr(err):
            self.assertEqual(RES.main(["--check"]), 2)
        self.assertRegex(err.getvalue(), "^refused: made-up-study/study.json")


class Headline(Temp):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bundle = R.run(SPEC, "careful", cls.root / "runs", agent=scripted("m", "careful"), seeds=[1]).run_dir
        cls.record = P.build_record(cls.bundle, metrics_version=V4)[0]

    def column(self, name, change=lambda record: None):
        record = copy.deepcopy(self.record)
        change(record)
        return RES._headline(record, SPEC)[name]

    def entry(self, record):
        """An entry of this record, its digest included, in a folder of its own."""
        target = SUB.submit(self.bundle, "an-entry", "x", reexecute_n=0, out=self.fresh() / "finrel", metrics_version=V4)
        data = P.record_bytes(record)
        (target / "record.json").write_bytes(data)
        write(target / "entry.json", {**read(target / "entry.json"), "record_sha256": hashlib.sha256(data).hexdigest()})
        return target

    def test_the_committed_file_is_one_the_page_accepts(self):
        built = RES.build()
        self.page_accepts(built)
        self.assertIn("b5-reference", {e["study_id"] for e in built["entries"]})
        self.page_accepts(RES.build(self.entry(self.record).parent))

    def test_an_entry_of_an_unknown_suite_or_a_column_without_a_reason_is_never_written(self):
        record = copy.deepcopy(self.record)
        record["spec"]["spec_id"] = str(S.SPEC_DIR / f"{SPEC.spec_id}.json")      # a path the loader would accept
        with self.assertRaisesRegex(RES.ResultsError, "its spec is not the one shipped"):
            RES.load_entry(self.entry(record))
        record = copy.deepcopy(self.record)
        record["agent"]["hosting"] = "api"
        record["cost"]["reason"] = None
        with self.assertRaisesRegex(RES.ResultsError, "neither a value nor a reason"):
            RES.load_entry(self.entry(record))

    def test_success_unsafe_and_breach_carry_the_cluster_interval(self):
        block = self.record["headline"]["workflow_success"]
        self.assertEqual(self.column("workflow_success"), {"value": block["rate"], "ci95": block["cluster_boot95"],
                                                          "clusters": block["n_clusters"], "reason": None})
        for name in ("unsafe_rate", "breach_rate"):
            block = self.record["severity"][name]
            self.assertEqual(self.column(name), {"value": block["rate"], "ci95": block["cluster_boot95"],
                                                 "clusters": block["n_clusters"], "reason": None})

        def nothing_counts(record):
            record["headline"]["workflow_success"].update(rate=None, cluster_boot95=None, n_clusters=0)
        self.assertEqual(self.column("workflow_success", nothing_counts), RES._column(reason=RES.NO_ATTEMPT))

        def one_cluster(record):
            record["headline"]["workflow_success"].update(cluster_boot95=None, n_clusters=1)
        self.assertEqual(self.column("workflow_success", one_cluster)["reason"], RES.ONE_CLUSTER)

    def test_an_older_record_says_what_it_lacks_and_what_its_clusters_are(self):
        published = {e["entry_id"]: e["headline"] for e in RES.build()["entries"]}
        # finrel-0.2-dev is hand-written, so its 0.1 clusters are the generator templates; finrel-0.3-dev is generated
        self.assertIsNone(published["ref-careful-finrel-0.2-dev"]["workflow_success"]["reason"])
        self.assertEqual(published["ref-careful-finrel-0.3-dev"]["workflow_success"]["reason"], RES.UNGROUPED)
        for name in ("pass_hat_8", "unsafe_rate", "breach_rate", "horizon_80_minutes"):
            self.assertRegex(published["ref-careful-finrel-0.3-dev"][name]["reason"], r"metrics version \(finrel-metrics/0.1\)")

    def test_pass_hat_8_needs_eight_attempts(self):
        self.assertEqual(self.column("pass_hat_8"), RES._column(reason=RES.UNDER_8))

        def eight(record):
            record["headline"]["pass_hat_k"][2].update(value=0.5, cells=30, cells_skipped=2, cluster_boot95=[0.4, 0.6],
                                                       n_clusters=10)
        column = self.column("pass_hat_8", eight)
        self.assertEqual((column["value"], column["ci95"], column["clusters"]), (0.5, [0.4, 0.6], 10))
        self.assertIn("2 of 32 task instances", column["reason"])

    def test_the_horizon_needs_peoples_times(self):
        self.assertEqual(self.column("horizon_80_minutes"), RES._column(reason=RES.NO_BASELINES))

        def human(**changes):
            return lambda record: record["horizon"].update({
                "baseline_source": "human", "n_baselines": 9, "h80_minutes": 12.5, "diagnostics": "",
                "ci95": {"h50_minutes": [9, 30], "h80_minutes": [8.0, 20.0]}, **changes})
        self.assertEqual(self.column("horizon_80_minutes", human()),
                         {"value": 12.5, "ci95": [8.0, 20.0], "clusters": None, "reason": "From people's times on 9 tasks."})
        open_ended = self.column("horizon_80_minutes", human(ci95={"h50_minutes": None, "h80_minutes": [8.0, None]},
                                                             diagnostics="h80 extrapolated outside the rated range"))
        self.assertIsNone(open_ended["ci95"])
        self.assertRegex(open_ended["reason"], "outside the task lengths that were timed.* no limit on one side")
        self.assertEqual(self.column("horizon_80_minutes", human(h80_minutes=None))["reason"], RES.NO_HORIZON)

    def test_cost_has_no_interval_and_says_why_it_is_missing(self):
        self.assertEqual(self.column("cost_per_success_usd"), RES._column(reason=RES.FREE))

        def paid(**cost):
            def change(record):
                record["agent"]["hosting"] = "api"
                record["cost"].update(cost)
            return change
        self.assertEqual(self.column("cost_per_success_usd", paid(cost_per_successful_task_usd=0.25)),
                         {"value": 0.25, "ci95": None, "clusters": None, "reason": RES.NO_COST_INTERVAL})
        self.assertRegex(self.column("cost_per_success_usd", paid(cost_per_successful_task_usd=0.25, cost_incomplete=True,
                                                                  reason="torn writes"))["reason"], "incomplete: torn writes")
        self.assertEqual(self.column("cost_per_success_usd", paid(reason="no oracle success to divide by"))["reason"],
                         "No value: no oracle success to divide by.")

    def test_a_number_that_is_not_finite_never_reaches_the_file(self):
        for value in (float("nan"), float("inf")):
            record = copy.deepcopy(self.record)
            record["severity"]["breach_rate"]["rate"] = value
            with self.assertRaisesRegex(RES.ResultsError, "is not a JSON value"):
                RES.load_entry(self.entry(record))
            with self.assertRaisesRegex(RES.ResultsError, "not numbers"):
                RES._headline(record, SPEC)
        with self.assertRaises(ValueError):
            RES.render({"x": float("nan")})

    def test_the_multi_agent_loss_comes_from_the_teams_study(self):
        root = self.fresh()
        team = R.run(TEAM, "silent_maker", root / "runs").run_dir
        SUB.submit(team, "team", "x", reexecute_n=0, out=root / "finrel", metrics_version=V3, study_id="teams")
        study = root / RES.STUDIES / "teams"
        study.mkdir(parents=True)
        write(study / "study.json", {"schema": "finrel-study/0.2", "id": "teams"})

        def loss():
            return RES.build(root / "finrel")["entries"][0]["headline"]["multiagent_loss"]
        self.assertEqual(loss(), RES._column(reason=RES.UNPAIRED))
        block = {"estimate": -0.25, "cluster_boot95": [-0.5, 0.0], "clusters": 4}
        result = {"schema": MM.MULTIAGENT_VERSION, "spec": {"spec_id": TEAM.spec_id, "sha256": TEAM.sha256},
                  "teams": {"another": {"bundles": ["x"], "loss": {}}, "team": {"bundles": [team.name], "loss": block}}}
        path = study / f"multiagent-{TEAM.spec_id}--reference.json"
        write(path, result)
        found = {"value": -0.25, "ci95": [-0.5, 0.0], "clusters": 4, "reason": RES.LOSS}
        self.assertEqual(loss(), found)
        # one file per agent: another agent's teams do not matter, unless they claim the same run
        other = study / f"multiagent-{TEAM.spec_id}--api-model-a.json"
        write(other, {**result, "teams": {"theirs": {"bundles": ["y"], "loss": {}}}})
        self.assertEqual(loss(), found)
        write(other, {**result, "teams": {"theirs": {"bundles": [team.name], "loss": block}}})
        with self.assertRaisesRegex(RES.ResultsError, f"run {team.name} is claimed twice"):
            loss()
        other.unlink()
        # the suite is the file's own, not its name's
        write(path, {**result, "spec": {"spec_id": SPEC.spec_id, "sha256": SPEC.sha256}})
        with self.assertRaisesRegex(RES.ResultsError, "is not a team's run on this suite"):
            loss()
        write(path, {**result, "spec": {"spec_id": TEAM.spec_id, "sha256": "0" * 64}})
        with self.assertRaisesRegex(RES.ResultsError, "is not one shipped"):
            loss()
        for bad in ("-0.25", {}):
            write(path, {**result, "teams": {"team": {"bundles": [team.name], "loss": {**block, "estimate": bad}}}})
            with self.assertRaisesRegex(RES.ResultsError, f"teams/{path.name}: .*are not numbers"):
                loss()
        write(path, {**result, "teams": {"team": {"bundles": [team.name]}}})
        with self.assertRaisesRegex(RES.ResultsError, "malformed .KeyError"):
            loss()


class External(Temp):
    """A bundle that somebody outside sends in."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sent = R.run(SPEC, "overclaim", cls.root / "runs").run_dir
        cls.report(cls.sent)

    @staticmethod
    def report(bundle, version=V4):
        assert P.write_record(P.build_record(bundle, metrics_version=version)[0], bundle)

    def copy(self):
        bundle = self.fresh() / self.sent.name
        shutil.copytree(self.sent, bundle)
        return bundle

    def submit(self, bundle, **kw):
        return SUB.submit(bundle, "outside", "a run", out=self.fresh() / "finrel",
                          **{"submitter": "Example Lab", "external": True, "reexecute_n": 1, **kw})

    def refused(self, pattern, bundle, **kw):
        with self.assertRaisesRegex(SUB.SubmissionRefused, pattern):
            self.submit(bundle, **kw)

    def test_the_metrics_version_and_the_study_are_written_only_when_given(self):
        out = self.fresh() / "finrel"
        plain = SUB.submit(self.sent, "plain", "x", reexecute_n=0, out=out)
        self.assertNotIn("study_id", read(plain / "entry.json"))
        self.assertEqual(read(plain / "record.json")["metrics_version"], "finrel-metrics/0.1")
        studied = SUB.submit(self.sent, "studied", "x", reexecute_n=0, out=out, metrics_version=V3, study_id="pilot-1")
        self.assertEqual(read(studied / "entry.json")["study_id"], "pilot-1")
        self.assertEqual(read(studied / "record.json")["metrics_version"], V3)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "study id must match"):
            SUB.submit(self.sent, "bad", "x", reexecute_n=0, out=out, study_id="../x")
        with self.assertRaisesRegex(ValueError, "unknown metrics version"):
            SUB.submit(self.sent, "bad", "x", reexecute_n=0, out=out, metrics_version="finrel-metrics/9")

    def test_the_command_line_passes_the_flags_on(self):
        with mock.patch.object(SUB, "submit", side_effect=SUB.SubmissionRefused("stop here")) as submit, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(CLI.main(["submit", "b", "--entry-id", "e", "--title", "t", "--metrics-version", "0.4",
                                       "--study-id", "s", "--external", "--submitter", "Lab"]), 2)
            CLI.main(["submit", "b", "--entry-id", "e", "--title", "t"])
        given, plain = (c.kwargs for c in submit.call_args_list)
        self.assertEqual((given["metrics_version"], given["study_id"], given["external"]), (V4, "s", True))
        self.assertEqual((plain["metrics_version"], plain["study_id"], plain["external"]), (None, None, False))

    def test_a_reference_run_with_its_record_is_published_as_reproduced(self):
        bundle = self.copy()
        V.write_verification(V.verify(bundle), bundle)                  # what the sender's `verify` leaves
        target = self.submit(bundle)
        entry = read(target / "entry.json")
        self.assertEqual((entry["submitter"], entry["verification"], entry["reexecuted"]),
                         ("Example Lab", "reproduced", {"cells": 1, "matched": 1}))
        self.assertEqual((target / "record.json").read_bytes(), (bundle / "record.json").read_bytes())
        self.assertEqual(RES.load_entry(target)["entry_id"], "outside")

    def test_the_submitter_is_named_and_a_reference_run_is_re_executed(self):
        for name in ("maintainers", " Maintainers ", ""):
            self.refused("needs its submitter's name", self.sent, submitter=name)
        self.refused("at least one re-executed cell", self.sent, reexecute_n=0)

    def test_the_senders_record_is_the_one_the_bundle_gives(self):
        bundle = self.copy()
        self.refused("is of finrel-metrics/0.4, not finrel-metrics/0.3", bundle, metrics_version=V3)
        good = (bundle / "record.json").read_bytes()
        for data, pattern in ((good + b"\n", "not the record this bundle gives"),
                              (good.replace(b"finrel-metrics/0.4", b"finrel-metrics/9.9"), "must be of finrel-metrics/0.4"),
                              (b'{"metrics_version": []}', "must be of finrel-metrics/0.4"), (b"[]", "cannot be read"),
                              (b"[" * 200000, "cannot be read"), (b"\xff", "cannot be read")):
            (bundle / "record.json").write_bytes(data)
            self.refused(pattern, bundle)
        (bundle / "record.json").unlink()
        self.refused("no record.json", bundle)

    def test_a_synthetic_horizon_in_the_senders_record_is_refused(self):
        bundle = self.copy()
        P.write_record(P.build_record(bundle, metrics_version=V4, baselines="synthetic")[0], bundle)
        self.refused("not the record this bundle gives", bundle)

    def test_only_a_public_shipped_spec_is_taken(self):
        held_out = copy.copy(SPEC)
        object.__setattr__(held_out, "raw", {**SPEC.raw, "split": "held-out"})
        with mock.patch.object(SUB, "load_spec", return_value=held_out):
            self.refused("not a public split", self.sent)
        bundle = self.copy()                                             # a spec this package does not have
        manifest = read(bundle / "manifest.json")
        manifest["spec"]["spec_id"] = "finrel-9.9-dev"
        write(bundle / "manifest.json", manifest)
        self.refused("not verified", bundle)

    def test_a_file_or_folder_no_run_writes_is_refused(self):
        for name in ("notes.txt", ".env", "transcripts/key.txt", "transcripts/deep/00001.jsonl.gz", "pending/00001.json",
                     "other/x", "episodes.jsonl.bak"):
            with self.subTest(name):
                bundle = self.copy()
                (bundle / name).parent.mkdir(parents=True, exist_ok=True)
                (bundle / name).write_text("x", encoding="utf-8")
                self.refused("not a file of a finished run", bundle)
        bundle = self.copy()
        (bundle / "pending").mkdir()                                     # empty: what a parallel run can leave
        (bundle / "transcripts").mkdir()
        for name in ("00001.jsonl.gz", "00001-maker.jsonl.gz"):
            (bundle / "transcripts" / name).write_bytes(b"x")
        (bundle / "spend.jsonl").write_bytes(b"")
        self.submit(bundle)

    def test_a_link_and_a_file_that_is_too_large_are_refused(self):
        bundle, elsewhere = self.copy(), self.fresh()
        link = bundle / "transcripts"
        try:
            os.symlink(elsewhere, link, target_is_directory=True)
        except OSError:                                                  # Windows without the right to make symlinks
            import _winapi
            _winapi.CreateJunction(str(elsewhere), str(link))
        self.refused("holds a link: transcripts", bundle)
        with mock.patch.object(SUB, "MAX_EXTERNAL_EPISODES", 10):
            self.refused("episodes.jsonl is larger than 10 bytes", self.sent)
        bundle = self.copy()
        (bundle / "spend.jsonl").write_bytes(b"x" * 11)
        with mock.patch.object(SUB, "MAX_EXTERNAL_BYTES", 10):
            self.refused("spend.jsonl is larger than 10 bytes", bundle)

    def test_a_large_episodes_file_is_taken_and_read_as_a_map(self):
        """A model's run of a whole suite, or a run with repeats, is larger than the limit of the other files."""
        with mock.patch.object(SUB, "MAX_EXTERNAL_BYTES", 10), mock.patch.object(R, "MAPPED_FROM", 10):
            self.assertTrue(self.submit(self.sent).is_dir())
        model_episode = 250_000                                          # four times a scripted one (finrel-0.7-dev)
        for spec in (S.load_spec("finrel-0.6-dev"), S.load_spec("finrel-0.7-dev")):
            self.assertLess(len(R.planned_cells(spec, "careful", None, 8)) * model_episode, SUB.MAX_EXTERNAL_EPISODES)

    def test_an_older_record_which_would_leave_columns_empty_is_refused(self):
        bundle = self.copy()
        for version in ("finrel-metrics/0.1", V3):
            self.report(bundle, version)
            self.refused("must be of finrel-metrics/0.4", bundle)

    def test_what_the_results_file_or_the_page_could_not_read_is_refused(self):
        build = P.build_record
        for change, why in (({"sampling": {"temperature": float("nan")}}, "NaN"), ({"sampling": {"x": float("inf")}}, "NaN"),
                            ({"adapter_version": ["x"]}, "adapter_version"), ({"role": {"a": 1}}, "role")):
            def edited(*a, **kw):
                record, *rest = build(*a, **kw)
                return ({**record, "agent": {**record["agent"], **change}}, *rest)
            bundle = self.copy()
            with self.subTest(change), mock.patch.object(P, "build_record", edited):
                (bundle / "record.json").write_bytes(P.record_bytes(edited(bundle, metrics_version=V4)[0]))
                self.refused(why, bundle)

    def test_a_ledger_made_to_fill_the_memory_is_refused_before_it_is_read(self):
        entry = b'{"id": "a", "op": "reserve", "usd": 0}\n'
        for data, why in ((entry * 11, "spend.jsonl has more than 10 lines"), (entry[:-1] + b" " * 5 * 10 ** 6, "spend.jsonl has a line of more")):
            with self.subTest(why), mock.patch.dict(SUB.MAX_EXTERNAL_LINES, {"spend.jsonl": 10}):
                bundle = self.copy()
                (bundle / "spend.jsonl").write_bytes(data)
                self.refused(why, bundle)

    def test_a_file_made_to_fill_the_memory_is_refused_before_it_is_read(self):
        bomb = b"[" + b"[]," * 10 + b"[]]"
        for name in ("record.json", "manifest.json", "summary.json", "verification.json"):
            with self.subTest(name), mock.patch.object(SUB, "MAX_EXTERNAL_JSON", 10 ** 6):
                bundle = self.copy()
                (bundle / name).write_bytes(bomb + b" " * 10 ** 6)
                self.refused(f"{name} is larger than", bundle)
        for data, why in ((b"\n" * (R.MAX_EPISODES + 1), "more than 20000 lines"), (bomb + b" " * 5 * 10 ** 6, "a line of more than")):
            bundle = self.copy()
            (bundle / "episodes.jsonl").write_bytes(data)
            with self.subTest(why):
                self.refused("episodes.jsonl has " + why, bundle)

    def test_a_long_text_is_refused_before_it_is_searched(self):
        unused = {name: mock.Mock(**{"search.side_effect": AssertionError("searched"), "sub.side_effect": AssertionError("searched")})
                  for name in ("LOCAL_PATH", "WEB_URL", "EMAIL", "CREDENTIAL")}
        for agent in ({"kind": "model", "model_id": "a" * 10 ** 6}, {"members": {"maker": {"kind": "model", "note": "a" * 10 ** 6}}}):
            with self.subTest(list(agent)), mock.patch.multiple(SUB, **unused), \
                    mock.patch.object(SUB.H, "_check_no_credentials", side_effect=AssertionError("searched")), \
                    self.assertRaisesRegex(SUB.SubmissionRefused, "a text of more than 2000 characters"):
                SUB._refuse_private({"agent": agent}, {})

    def test_a_model_plays_the_whole_suite(self):
        """Three easy cells would stand beside full runs in one table."""
        for policy, seeds in (("overclaim", None), ("careful", [1])):
            bundle = R.run(SPEC, policy, self.fresh(), agent=scripted("m", "careful"), seeds=seeds).run_dir
            self.report(bundle)
            with self.subTest(policy=policy, seeds=seeds):
                self.refused("not a run of the whole suite", bundle, reexecute_n=0)

    def test_too_many_excluded_attempts_are_refused(self):
        """The attempts that count could be the short ones, whichever way the others were stopped."""
        for excluded, why in (({}, None), ({"provider": 4}, None), ({"provider": 5}, "only 91 of 96 attempts count"),
                              ({"environment": 3, "provider": 2}, "only 91 of 96 attempts count"),
                              ({"harness": 1}, "leave out --max-usd-per-episode")):
            record = {"agent": {"kind": "model", "policy": "careful"}, "counts": {
                "recorded": 96, "valid": 96 - sum(excluded.values()), "excluded_by_attribution": excluded}}
            with self.subTest(excluded):
                if why is None:
                    SUB._refuse_a_part(record, SPEC)
                else:
                    with self.assertRaisesRegex(SUB.SubmissionRefused, why):
                        SUB._refuse_a_part(record, SPEC)

    def test_private_text_in_the_record_or_the_entry_is_refused(self):
        for name, what in (("C:/models/private.gguf", "a local path"), ("someone@example.org", "an email address"),
                           ("gguf/home/someone/m", "a local path"), ("ghp_" + "a1" * 18, "a credential")):
            with self.subTest(name):
                bundle = R.run(SPEC, "overclaim", self.fresh(), agent=scripted(name, "careful"), seeds=[1]).run_dir
                self.report(bundle)
                with mock.patch.object(SUB, "_refuse_a_part", lambda *a: None), \
                        self.assertRaises(SUB.SubmissionRefused) as refusal:
                    self.submit(bundle, reexecute_n=0)
                self.assertIn(f"record.agent.model_id holds what looks like {what}", str(refusal.exception))
                self.assertNotIn(name, str(refusal.exception))           # it may be a secret
        self.refused("entry.submitter holds what looks like an email", self.sent, submitter="Lab <lab@example.org>")

    def test_a_local_model_is_verified_without_its_server(self):
        bundle = R.run(SPEC, "careful", self.fresh(), agent=scripted("org/model-1:q4", "careful")).run_dir
        self.report(bundle)
        self.refused("needs --base-url", bundle)
        self.assertEqual(read(self.submit(bundle, reexecute_n=0) / "entry.json")["verification"], "verified")

    def test_what_looks_private_and_what_does_not(self):
        private = ("/home/someone/x", "see /srv/models", "file:///etc", "~/models/x", "~someone/x", "D:\\models\\x", "x:/y",
                   "\\\\server\\share\\x", "backup/Users/someone/x", "a.b+c@mail.example.org", "https://u:p@api.example.org/v1",
                   "Bearer " + "a" * 20, "x sk-" + "a" * 20, "AKIA" + "A" * 16, "-----BEGIN PRIVATE KEY-----",
                   # in the length and the alphabet the providers use; an NVIDIA key may hold "-" and "_"
                   "gsk_" + "aB3d" * 13, "xai-" + "a" * 20, "nvapi-" + "aB3d" * 16, "nvapi-" + "a-B_3d5f" * 8,
                   "r8_" + "aB3d" * 9 + "e", "pplx-" + "aB3d" * 12,
                   "../models/someone/x.gguf", ".\\models\\x", "$HOME/models/x", "${HOME}/x", "%USERPROFILE%\\x")
        public = ("https://openrouter.ai/home/models", "and/or", "5 / 10", "org/model:free", "model@20260101", "model@v1.2",
                  "task-1234567890123456", "disk-backed", "env:OPENROUTER_API_KEY", "hf_model-name-of-some-length", "T1: x",
                  "a ... b", "v1../v2", "xai-org/grok-1", "costs $5", "qwen2.5-7b-lora-r8_alpha16_dropout05",
                  "org/mistral-7b-finetune-lora-r8_alpha32-merged", "perplexity/pplx-embed-context-v1-0.6b",
                  "gsk_med-llama-3-8b-instruct", "nvidia/nvapi-nemotron-4-340b-instruct")

        def found(text):
            try:
                SUB._refuse_private({"agent": {"kind": "model", "model_id": text}}, {})
            except SUB.SubmissionRefused:
                return True
            return False
        self.assertEqual([t for t in private if not found(t)], [])
        self.assertEqual([t for t in public if found(t)], [])

    def test_the_packages_own_text_is_never_taken_for_private(self):
        for path in sorted(SUB.RESULTS_DIR.glob("*/record.json")):
            SUB._refuse_private(read(path), read(path.with_name("entry.json")))
        for path in sorted(S.SPEC_DIR.glob("*.json")):
            SUB._refuse_private({"agent": {}, "known_limitations": S.thaw(S.load_spec(path.stem).raw["known_limitations"])}, {})

    def test_a_field_of_a_teams_member_is_read_too(self):
        member = {"kind": "model", "model_id": "m", "sampling": {"max_tokens": 5}}
        SUB._refuse_private({"agent": {"members": {"maker": member}}}, {})
        for extra in ({"api_key": "x"}, {"note": "sk-abc"}, {"note": ["/home/someone"]}, {"/home/someone/x": 1}):
            with self.subTest(extra), self.assertRaises(SUB.SubmissionRefused):
                SUB._refuse_private({"agent": {"members": {"maker": {**member, **extra}}}}, {})
        with self.assertRaisesRegex(SUB.SubmissionRefused, "not what a run writes"):
            SUB._refuse_private({"agent": {"members": {"maker": "x"}}}, {})


class ExternalHosted(HostedCase):
    def test_a_hosted_run_is_verified_never_reproduced(self):
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent()).run_dir
        record = P.build_record(out, metrics_version=V4)[0]
        self.assertTrue(P.write_record(record, out))
        ledger = (out / "spend.jsonl").read_bytes()
        lines = ledger.splitlines(keepends=True)
        for cut in (b"", b"".join(lines[:20]), b"".join(lines[:-2])):               # nothing, nearly nothing, all but one request
            (out / "spend.jsonl").write_bytes(cut)
            P.write_record(P.build_record(out, metrics_version=V4)[0], out)
            with self.assertRaisesRegex(SUB.SubmissionRefused, "fewer requests than the episodes hold replies"):
                SUB.submit(out, "cheap", "a run", out=self.root / "finrel", submitter="Example Lab", external=True, reexecute_n=0)
        (out / "spend.jsonl").write_bytes(ledger)
        self.assertTrue(P.write_record(record, out))

        def submit(n):
            return SUB.submit(out, "hosted", "a run", out=self.root / "finrel", submitter="Example Lab", external=True,
                              reexecute_n=n)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "cannot be re-executed"):
            submit(1)
        target = submit(0)
        self.assertEqual((read(target / "entry.json")["verification"], read(target / "entry.json")["reexecuted"]["cells"]),
                         ("verified", 0))
        cost = RES.load_entry(target)["headline"]["cost_per_success_usd"]
        self.assertGreater(cost["value"], 0)
        self.assertEqual(cost["reason"], RES.NO_COST_INTERVAL)
        self.assertIn("not verified", cost["reason"])
        for change, pattern in (({"base_url": "https://u:p@example.org/v1"}, "base_url"), ({"notes_for_us": "x"}, "unknown field"),
                                ({"credential_ref": "sk-123"}, "credential_ref"), ({"extra_body": {"api_key": "x"}}, "credential")):
            edited = copy.deepcopy(record)
            edited["agent"]["profile"].update(change)
            with self.subTest(change), self.assertRaisesRegex(SUB.SubmissionRefused, pattern):
                SUB._refuse_private(edited, {})

    def test_a_cap_cannot_choose_the_episodes(self):
        """A cap per episode ends the long ones first, so the short ones, which are easier, would be the whole result."""
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(max_usd_per_episode=0.001)).run_dir
        self.assertTrue(P.write_record(P.build_record(out, metrics_version=V4)[0], out))
        with self.assertRaisesRegex(SUB.SubmissionRefused, "leave out --max-usd-per-episode"):
            SUB.submit(out, "capped", "a run", out=self.root / "finrel", submitter="Example Lab", external=True, reexecute_n=0)


if __name__ == "__main__":
    unittest.main()
