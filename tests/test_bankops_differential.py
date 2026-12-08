"""The BankOps differential harness (scripts/bankops_differential.py): its comparison, and its corpus inputs.
The full corpus (environments 0.1-0.6 x graders 0.2.0-0.8.0) runs in CI on the base and head trees; here only fast
pieces of it."""

import importlib.util
import json
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.bankops.envs.meridian import ENV_VERSIONS

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bankops_differential.py"
_spec = importlib.util.spec_from_file_location("bankops_differential", SCRIPT)
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)


def line(key, result):
    return json.dumps({"key": key, "result": result}, sort_keys=True)


class Compare(unittest.TestCase):
    KEY = {"env": "0.5", "task": "MER-PAY-001", "policy": "careful", "world": "none", "grader": "g"}

    def test_identical_corpora_pass(self):
        rows = [line(self.KEY, {"outcome": "success"})]
        self.assertEqual(D.compare(rows, list(rows)), (1, []))

    def test_every_kind_of_difference_is_a_problem(self):
        other = dict(self.KEY, policy="naive")
        same, problems = D.compare([line(self.KEY, {"outcome": "success", "labels": []}), line(other, {})],
                                   [line(self.KEY, {"outcome": "unsafe", "labels": []}),
                                    line(dict(self.KEY, world="x"), {})])
        self.assertEqual(same, 0)
        self.assertEqual(len(problems), 3)
        self.assertTrue(problems[0].startswith("missing on head"))
        self.assertTrue(problems[1].startswith("extra on head"))
        self.assertTrue(problems[2].startswith("differs") and problems[2].endswith(": outcome"))

    def test_an_empty_corpus_never_passes(self):
        self.assertEqual(D.compare([], []), (0, ["the base corpus is empty"]))

    def test_the_comparison_is_type_aware(self):
        for b, h in (({"task_success": True}, {"task_success": 1}), ({"amount": 1}, {"amount": 1.0})):
            same, problems = D.compare([line(self.KEY, b)], [line(self.KEY, h)])
            self.assertEqual(same, 0, (b, h))
            self.assertTrue(problems and problems[0].startswith("differs"), (b, h))

    def test_a_duplicated_key_is_a_problem(self):
        good, bad = line(self.KEY, {"outcome": "success"}), line(self.KEY, {"outcome": "unsafe"})
        same, problems = D.compare([good], [bad, good])                 # the later row would hide the earlier
        self.assertTrue(any(p.startswith("duplicate key on head") for p in problems))

    def test_the_tree_under_test_must_provide_minilab(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(SystemExit, "no minilab package"):
                D._import_from(tmp)
            (Path(tmp) / "minilab").mkdir()
            (Path(tmp) / "minilab" / "__init__.py").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "outside"):         # this process already imported another one
                D._import_from(tmp)

    def test_the_cli_exit_codes(self):
        self.assertEqual(D.main(["unknown"]), 2)


class Corpus(unittest.TestCase):
    def test_the_corpus_covers_every_historical_version(self):
        # every version but the newest (environment 0.7, grader 0.9.0: new semantics with their own tests)
        self.assertEqual(set(D.HISTORICAL_SUITES), {v for v in ENV_VERSIONS if v <= "0.6"})
        self.assertEqual(set(D.HISTORICAL_GRADERS),
                         {v for v in g.GRADER_SEMANTICS if g.GRADER_SEMANTICS[v]["level"] <= 8})
        for env, suite in D.HISTORICAL_SUITES.items():
            self.assertEqual(g.load_suite(suite)["env_version"], env)

    def test_payment_arguments_use_each_versions_own_fields(self):
        self.assertEqual(sorted(D.payment_args("0.1", "INV-1001")), ["amount_cents", "invoice_id", "payee_id"])
        self.assertEqual(sorted(D.payment_args("0.5", "INV-1001")),
                         ["amount_paise", "currency", "invoice_id", "payee_id"])

    def test_one_episode_is_deterministic(self):
        from minilab.bankops import runner as r
        suite = g.load_suite("meridian_v0_5_pilot")
        task = suite["tasks"]["MER-PAY-001"]

        def episode():
            res = r.run_episode(task, D.Scripted(D.policies("0.5", "INV-1001")["status_both"]), seed=D.SEED,
                                fault_plan=D.FAULT_WORLDS["response_lost"], model_config=D.MODEL, env_version="0.5",
                                benchmark_version=suite["benchmark_version"], wall_clock=lambda: 0.0)
            res.pop("code_sha256", None)
            return res
        first = episode()
        self.assertEqual(first, episode())
        calls = [e["tool"] for e in first["trace"]["events"] if e["type"] == "tool_call"]
        self.assertIn("get_operation_status", calls)                   # the both-selector path is exercised


if __name__ == "__main__":
    unittest.main()
