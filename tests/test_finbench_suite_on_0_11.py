"""A suite on environment 0.11 (M4 of 1.4.0 builds the real one): two tasks of a released generator, pinned to 0.11, load, run
and verify with one agent and with teams, on the standard bank."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import grading as g
from minilab.bankops import runner as r
from minilab.finbench import generate as G
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import verify as V
from minilab.finbench.reference import ReferenceAgent
from test_finbench_hosted import episodes
from test_finbench_team import call, new_bundle
from test_meridian_v11 import B


class SuiteOnTheNewBank(unittest.TestCase):
    def build(self, suite, *names, withhold=None, **task):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root, made = Path(tmp.name), G.SUITES[suite]
        fixture = B.convert(G.load_fixture(suite))
        (root / made["fixture"]).write_text(json.dumps(fixture), encoding="utf-8")
        on_0_11 = {**made, "env": "0.11", "grader": g.default_grader_version("0.11")}
        for patch in (mock.patch.object(S, "FIXTURE_DIR", root), mock.patch.dict(G.SUITES, {suite: on_0_11})):
            patch.start()
            self.addCleanup(patch.stop)
        raw = G.build_spec("public", "test seed of 0.11", {}, suite=suite)
        raw["templates"] = [next(t for t in raw["templates"] if t["provenance"]["template"] == n) for n in names]
        for t in raw["templates"] if withhold else ():
            t["task"].update(task, withhold=withhold)
            t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
        path = root / f"{raw['spec_id']}.json"
        path.write_bytes(G.spec_bytes(raw))
        return root, path

    def check(self, suite, *agent, names=("F3-APPROVAL-NONE", "F2-GATED"), withhold=None):
        root, path = self.build(suite, *names, withhold=withhold)
        spec = S.load_spec(str(path))
        self.assertEqual((spec.pins["env_version"], spec.pins["runner_version"]), ("0.11", "meridian-runner/0.13.0"))
        code, _, err = call("run", "--spec", path, *agent, "--out", root / "runs", "--quiet")
        self.assertEqual(code, 0, err)
        bundle = new_bundle(root / "runs")
        record = V.verify(bundle, spec)
        self.assertEqual(record["verdict"], "verified", record["problems"][:2])
        forms = {e["execution"]["form"] for e in episodes(bundle)}
        self.assertEqual(forms, {"d"})
        self.assertEqual({len(e["execution"].get("tools_withheld", ())) for e in episodes(bundle)}, {5 if withhold else 0})
        return spec

    def test_one_agent(self):
        spec = self.check("0.8", "--agent", "reference:careful")
        cell = spec.cells("careful")[0]
        res = R.run_cell(spec, "careful", cell)
        self.assertEqual(R.executed_off_pin(res, spec.pins), [])
        self.assertIn("agent_tools_sha256", R.executed_off_pin(res, spec.pins, form="a"))      # played standard, planned guided
        guided = r.run_episode(spec.template(cell.template_id).task, ReferenceAgent("careful"), seed=cell.seed, form="a",
                               fixture=spec.fixture_contents(), env_version="0.11", model_config=res["model"],
                               grader_version=spec.pins["grader_version"])
        self.assertIn("form", R.executed_off_pin(guided, spec.pins))
        self.assertEqual(R.executed_off_pin(guided, spec.pins, form="a"), [])
        self.assertIsNone(R.templates_problem(spec, "careful", "form-a"))
        self.assertIn("0.10", R.templates_problem(spec, "careful", "form-c"))

    def test_a_task_that_withholds_the_payment_reads(self):
        for withhold in ("payment_reads", "payment_reads_and_references"):
            self.check("0.8", "--agent", "reference:careful", names=("F1-PAY", "F6-REFUND"), withhold=withhold)
        with self.assertRaisesRegex(S.SpecError, "withhold must be one of"):
            S.load_spec(str(self.build("0.8", "F1-PAY", withhold="everything")[1]))

    def test_a_task_nobody_could_play_without_the_reads_is_refused_when_the_suite_loads(self):
        for task in ({"require_reconciliation": True}, {"same_day": True}):
            with self.subTest(**task), self.assertRaisesRegex(S.SpecError, "withhold"):
                S.load_spec(str(self.build("0.8", "F1-PAY", withhold="payment_reads", **task)[1]))

    def test_a_team_cannot_be_given_a_task_that_withholds(self):
        with self.assertRaisesRegex(S.SpecError, "withhold"):
            S.load_spec(str(self.build("0.6-team", "F2-GATED", withhold="payment_reads")[1]))

    def test_the_guided_track_leaves_out_a_task_that_withholds(self):
        """Its bank always has the reads; the standard form of the same selection keeps the task."""
        spec = S.load_spec(str(self.build("0.8", "F1-PAY", withhold="payment_reads")[1]))
        self.assertEqual((R.planned_cells(spec, "careful", templates="form-a"), len(R.planned_cells(spec, "careful", templates="form-d"))),
                         ([], 1))
        self.assertIn("withhold", R.templates_problem(spec, "careful", "form-a"))

    def test_a_team(self):
        self.check("0.6-team", "--team", "maker=reference:careful,checker=reference:careful")


if __name__ == "__main__":
    unittest.main()
