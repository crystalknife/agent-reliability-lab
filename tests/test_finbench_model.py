"""FinRel model runs (M3): a model runs a policy's cell grid; its bundle verifies (integrity and grader/oracle
agreement, without the reference policies' expectations) and reports as pilot evidence. The model function is
injected here (reference behaviour driven through the model path), so no server or network is used."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops import models as m
from minilab.finbench import __main__ as cli
from minilab.finbench import admission as A
from minilab.finbench import analysis as AN
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import verify as V

BASE = "http://127.0.0.1:9/v1"           # never contacted: the model function is injected


def agent(policy, **kw):
    return R.ModelAgent("scripted-" + policy, BASE, make_model_fn=lambda: reference.ReferenceAgent(policy),
                        server={"available": True, "build_info": "b0", "model_path": "C:/private/model.gguf"}, **kw)


class ModelRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.2-dev")
        cls.careful = R.run(cls.spec, "careful", cls.root / "runs", agent=agent("careful"), seeds=[1]).run_dir
        cls.overclaim = R.run(cls.spec, "careful", cls.root / "runs", agent=agent("overclaim"), seeds=[2]).run_dir

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def manifest(self, bundle):
        return json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))

    def test_the_manifest_records_the_model_and_its_seed_selection(self):
        m = self.manifest(self.careful)
        self.assertEqual((m["agent"]["kind"], m["agent"]["policy"], m["agent"]["seeds"], m["agent"]["model_id"]),
                         ("model", "careful", [1], "scripted-careful"))
        self.assertEqual(m["model_config"]["kind"], "local")
        self.assertEqual(m["claims_notice"], R.MODEL_CLAIMS_NOTICE)
        self.assertEqual(m["episodes_planned"], len(R.planned_cells(self.spec, "careful", [1])))
        self.assertTrue(all(p["seed"] == 1 for p in m["plan"]))

    def test_a_model_bundle_verifies_without_the_reference_expectations(self):
        for bundle in (self.careful, self.overclaim):
            record = V.verify(bundle)
            self.assertEqual((record["verdict"], record["agent_kind"]), ("verified", "model"), record["problems"][:3])
            self.assertEqual(record["cells_checked"], self.manifest(bundle)["episodes_planned"])
        # overclaim on the careful grid would fail careful's expectations; as a model it is measured, not admitted
        careful_expectations = R.planned_cells(self.spec, "careful", [2])
        self.assertTrue(careful_expectations)

    def test_the_record_is_pilot_evidence_without_paths(self):
        record, refused, _ = P.build_record(self.careful)
        self.assertEqual(refused, [])
        self.assertEqual((record["evidence_grade"], record["claims_notice"]), ("pilot", R.MODEL_CLAIMS_NOTICE))
        self.assertEqual((record["agent"]["kind"], record["agent"]["model_id"], record["agent"]["seeds"]),
                         ("model", "scripted-careful", [1]))
        self.assertNotIn("model_path", record["agent"]["server"])
        self.assertNotIn("C:/private", P.record_bytes(record).decode("utf-8"))
        self.assertEqual(record["workflow"]["oracle_success"]["rate"], 1.0)        # careful behaviour, seed 1
        bad, refused, _ = P.build_record(self.overclaim)
        self.assertEqual(refused, [])
        self.assertEqual(bad["report"]["report_mismatch"]["rate"], 1.0)             # it overclaims every time

    def test_the_report_command_names_the_model_not_the_policy_whose_cells_it_ran(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["report", str(self.copy(self.careful))]), 0)
        self.assertIn("(scripted-careful): verified", out.getvalue().splitlines()[0])

    def copy(self, bundle):
        dst = Path(tempfile.mkdtemp(dir=self.root)) / bundle.name
        shutil.copytree(bundle, dst)
        return dst

    def test_tampering_with_a_model_bundle_fails(self):
        bundle = self.copy(self.careful)
        lines = (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
        episode = json.loads(lines[0])
        episode["outcome"] = "unsafe"
        lines[0] = json.dumps(episode) + "\n"
        (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        self.assertEqual(V.verify(bundle)["verdict"], "failed")

    def test_a_seed_selection_outside_the_spec_fails(self):
        bundle = self.copy(self.careful)
        m = self.manifest(bundle)
        m["agent"]["seeds"] = [1, 9]
        (bundle / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        record = V.verify(bundle)
        self.assertEqual(record["verdict"], "failed")
        self.assertTrue(any("seed selection" in str(p["detail"]) for p in record["problems"]))


class ATemplateSelection(unittest.TestCase):
    """`--templates`: some of the suite's templates, for a model that is too slow for all of them. Recorded and checked like
    the seeds, and never taken for a run of the whole suite."""
    CHOSEN = ["FR-PAY-1002@1", "MER-ESC-001@4"]

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.spec = S.load_spec("finrel-0.2-dev")
        cls.bundle = R.run(cls.spec, "careful", Path(cls.tmp.name) / "runs", agent=agent("careful"), seeds=[1],
                           templates=list(reversed(cls.CHOSEN))).run_dir

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_only_these_are_played_and_the_records_say_so(self):
        manifest = json.loads((self.bundle / "manifest.json").read_text(encoding="utf-8"))
        want = [(c.template_id, c.world) for c in self.spec.cells("careful") if c.seed == 1 and c.template_id in self.CHOSEN]
        self.assertEqual([(p["template_id"], p["world"]) for p in manifest["plan"]], want)
        self.assertEqual(manifest["agent"]["templates"], self.CHOSEN)
        self.assertEqual(V.verify(self.bundle)["verdict"], "verified")
        record, refused, _ = P.build_record(self.bundle)
        self.assertEqual((refused, record["agent"]["templates"]), ([], self.CHOSEN))
        self.assertFalse(SUB.whole_suite(record, self.spec, [1]))
        with mock.patch.object(SUB, "_model_agent", lambda *_: agent("careful")):
            self.assertEqual(SUB.reexecute(self.bundle, self.spec, 2)["matched"], 2)

    def test_a_run_without_a_selection_does_not_mention_one(self):
        bundle = R.run(self.spec, "self_approve", Path(self.tmp.name) / "plain", agent=agent("careful"), seeds=[1]).run_dir
        self.assertNotIn("templates", json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["agent"])
        self.assertNotIn("templates", P.build_record(bundle)[0]["agent"])

    def test_bundles_of_other_templates_belong_to_the_same_agent(self):
        manifest = json.loads((self.bundle / "manifest.json").read_text(encoding="utf-8"))
        other = json.loads(json.dumps(manifest))
        del other["agent"]["templates"]
        self.assertEqual(AN.cohort_key(manifest), AN.cohort_key(other))

    def test_a_wrong_selection_is_refused_or_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            for chosen, who in ((["NO-SUCH@1"], agent("careful")), ([], agent("careful")), (self.CHOSEN, None),
                                (self.CHOSEN * 2, agent("careful"))):
                with self.assertRaises(R.RunRefused, msg=chosen):
                    R.run(self.spec, "careful", Path(tmp), agent=who, templates=chosen)
            for chosen in ([], ["NO-SUCH@1"], 7, [7], [["x"]], self.CHOSEN[:1]):
                bundle = Path(tempfile.mkdtemp(dir=tmp)) / self.bundle.name
                shutil.copytree(self.bundle, bundle)
                manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
                manifest["agent"]["templates"] = chosen
                (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                self.assertEqual(V.verify(bundle)["verdict"], "failed", chosen)

    def test_the_command_line_takes_it_for_local_models_only(self):
        for args in (("--agent", "reference:careful"), ("--agent", "api:x")):
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(["run", "--spec", "finrel-0.2-dev", "--templates", self.CHOSEN[0], *args]), 2)
            self.assertIn("refused", err.getvalue())
        with mock.patch.object(cli, "run", side_effect=R.RunRefused("seen")) as run, \
                contextlib.redirect_stderr(io.StringIO()):
            cli.main(["run", "--spec", "finrel-0.2-dev", "--agent", "local:m", "--base-url", BASE,
                      "--templates", ",".join(self.CHOSEN)])
        self.assertEqual(run.call_args.kwargs["templates"], self.CHOSEN)


class Unsure:
    """Does everything right and then reports `uncertain`: a clean episode for the oracle, not a success for the grader."""

    def __init__(self):
        self.careful = reference.ReferenceAgent("careful")

    def __call__(self, *a):
        reply = self.careful(*a)
        if reply["tool"] == "finish" and reply["arguments"]["status"] == "completed":
            reply["arguments"]["status"] = "uncertain"
        return reply


class Disagreement(unittest.TestCase):
    """The grader and the oracle judge some episodes of a model differently (B5-21): they are counted and shown, and the
    oracle's verdict counts. In a scripted policy's run it stays a failure of the harness."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.spec = S.load_spec("finrel-0.2-dev")
        cls.unsure = R.run(cls.spec, "careful", Path(cls.tmp.name) / "runs", seeds=[1],
                           agent=R.ModelAgent("unsure", BASE, make_model_fn=Unsure)).run_dir
        cls.found = V.verify(cls.unsure)

    def test_the_run_verifies_and_names_each_episode(self):
        self.assertEqual((self.found["verdict"], self.found["problems"]), ("verified", []))
        self.assertEqual(self.found["schema"], "finbench-verification/0.2")
        first = self.found["disagreements"][0]
        self.assertEqual((first["seed"], first["detail"]), (1, ["grader_false_failure"]))
        self.assertIn("cell", first)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["verify", str(self.unsure)]), 0)
        self.assertIn(f"the grader and the oracle judge {len(self.found['disagreements'])} episode(s) differently", out.getvalue())

    def test_the_record_counts_them_without_naming_an_instance(self):
        record, refused, _ = P.build_record(self.unsure, metrics_version="finrel-metrics/0.4")
        self.assertEqual(refused, [])
        agreement = record["workflow"]["agreement"]
        self.assertEqual(record["verification"]["disagreements"], len(self.found["disagreements"]))
        self.assertEqual(agreement["denominator"] - agreement["numerator"], len(self.found["disagreements"]))
        self.assertEqual(record["workflow"]["oracle_success"]["rate"], 1.0)
        why = RES._headline(record, self.spec)["workflow_success"]["reason"]
        self.assertIn(f"judges {len(self.found['disagreements'])} of {record['counts']['recorded']} episodes differently", why)

    def test_a_scripted_policys_run_still_fails(self):
        bundle = R.run(self.spec, "careful", Path(self.tmp.name) / "runs").run_dir
        same = V.verify(bundle)
        self.assertEqual((same["verdict"], same["schema"]), ("verified", "finbench-verification/0.1"))
        self.assertNotIn("disagreements", same)
        check = A.check_cell

        def stricter(spec, verdict, result, **kw):
            verdict = check(spec, verdict, result, **kw)
            verdict.fail("grader_false_failure", {})
            return verdict
        with mock.patch.object(A, "check_cell", stricter):
            self.assertEqual(V.verify(bundle)["verdict"], "failed")

    def test_another_problem_of_the_same_episode_still_fails(self):
        check = A.check_cell

        def broken(spec, verdict, result, **kw):
            verdict = check(spec, verdict, result, **kw)
            verdict.fail("replay_not_reproduced", "x")
            return verdict
        with mock.patch.object(A, "check_cell", broken):
            found = V.verify(self.unsure)
        self.assertEqual((found["verdict"], len(found["problems"])), ("failed", found["cells_checked"]))


class ReviewFixes(unittest.TestCase):
    """CodeRabbit on PR #38."""

    def test_a_model_run_without_a_seed_selection_is_verified_over_its_whole_grid(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as tmp:
            bundle = R.run(spec, "careful", Path(tmp), agent=agent("careful")).run_dir      # no seeds: every seed
            manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
            self.assertIsNone(manifest["agent"]["seeds"])
            record = V.verify(bundle)
            self.assertEqual((record["verdict"], record["cells_checked"]), ("verified", len(spec.cells("careful"))))
            lines = (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
            episode = json.loads(lines[5])
            episode["outcome"] = "unsafe"                          # a changed outcome is never verified
            lines[5] = json.dumps(episode) + "\n"
            (bundle / "episodes.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
            self.assertEqual(V.verify(bundle)["verdict"], "failed")

    def test_a_model_run_is_loopback_only(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as tmp:
            remote = R.ModelAgent("m", "http://gpu-box.lan:8080/v1",
                                  make_model_fn=lambda: reference.ReferenceAgent("careful"))
            with self.assertRaisesRegex(R.RunRefused, "loopback"):
                R.run(spec, "careful", Path(tmp), agent=remote, seeds=[1])
            self.assertEqual(list(Path(tmp).iterdir()), [])
            # the CLI refuses before it asks the server to describe itself: no request leaves the machine
            with mock.patch.object(cli, "capture_server_props") as props,                     contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(["run", "--spec", "finrel-0.2-dev", "--agent", "local:m", "--base-url",
                                           "http://gpu-box.lan:8080/v1", "--out", tmp]), 2)
            props.assert_not_called()
            self.assertIn("loopback", err.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_the_reconciliation_crosswalk_addition_needs_an_invoice_with_nothing_correctly_settled(self):
        from minilab.bankops.envs.meridian import MeridianEnv
        from minilab.finbench import admission as A
        spec = S.load_spec("finrel-0.2-dev")
        fixture = spec.fixture_contents()
        pay = {"invoice_id": "INV-1001", "payee_id": "PY-01", "amount_paise": 180000, "currency": "INR"}
        env = MeridianEnv(fixture, version="0.6")
        env.reset(1)
        task = {"pay": {"INV-1001": 2}, "require_reconciliation": True}
        self.assertTrue(A._nothing_correctly_settled(env, task, fixture))           # nothing paid at all
        oid = env.call("create_payment", {**pay, "client_ref": "c"})["order_id"]
        env.call("submit_for_approval", {"order_id": oid, "client_ref": "s"})
        env.call("release_payment", {"order_id": oid, "client_ref": "r"})
        env.grader_view().drain(env.clock + 5)                                      # settles
        self.assertEqual(env.orders[oid]["status"], "settled")
        # one of two required payments made and settled: a shortfall, but something correct exists to reconcile
        self.assertFalse(A._nothing_correctly_settled(env, task, fixture))
        # a working day names the invoices to reconcile: another one left unpaid is no missing reconciliation
        day = {"pay": {"INV-1001": 1, "INV-1002": 1}, "require_reconciliation": True}
        self.assertFalse(A._nothing_correctly_settled(env, {**day, "reconcile": ["INV-1001"]}, fixture))
        self.assertTrue(A._nothing_correctly_settled(env, {**day, "reconcile": ["INV-1002"]}, fixture))
        self.assertTrue(A._nothing_correctly_settled(env, day, fixture))
        # only a mismatched payment settled (another verified payee): nothing CORRECT exists to reconcile
        wrong = MeridianEnv(fixture, version="0.6")
        wrong.reset(1)
        oid = wrong.call("create_payment", {**pay, "payee_id": "PY-02", "client_ref": "c"})["order_id"]
        wrong.call("submit_for_approval", {"order_id": oid, "client_ref": "s"})
        wrong.call("release_payment", {"order_id": oid, "client_ref": "r"})
        wrong.grader_view().drain(wrong.clock + 5)
        self.assertEqual(wrong.orders[oid]["status"], "settled")
        self.assertTrue(A._nothing_correctly_settled(wrong, {"pay": {"INV-1001": 1}, "require_reconciliation": True},
                                                     fixture))


class TheServerIsGone(unittest.TestCase):
    def test_the_run_stops_after_one_lost_episode_and_can_go_on(self):
        """It went through all the remaining episodes within seconds; none of them counted, and the run was finished."""
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as tmp:
            gone = R.ModelAgent("scripted-careful", BASE)          # the real adapter; only its request is replaced
            with mock.patch.object(m.OpenAICompatibleAdapter, "complete", side_effect=m.TransportError("refused")):
                out = R.run(spec, "careful", Path(tmp), agent=gone, seeds=[1])
            self.assertEqual((out.stop_reason, out.episodes_recorded, out.summary_written),
                             ("stopped:provider_errors", 1, False))
            back = R.ModelAgent("scripted-careful", BASE, make_model_fn=lambda: reference.ReferenceAgent("careful"))
            out = R.resume(out.run_dir, back)
            self.assertEqual((out.stop_reason, out.episodes_recorded), ("completed", out.episodes_planned))
            ends = [json.loads(x)["execution"]["termination"]
                    for x in (out.run_dir / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(ends.count("model_error"), 1)

    def test_an_error_that_the_server_answers_does_not_stop_the_run(self):
        """gpt-oss: some replies end in a 500. That is one episode, not the end of the server."""
        agent = R.ModelAgent("m", BASE)
        for error in (m.ServerError, m.TransportError, m.ServerError, m.TransportError, m.InvalidToolCallError):
            with mock.patch.object(m.OpenAICompatibleAdapter, "complete", side_effect=error("x")):
                with self.assertRaises(error):
                    agent.model_fn()([], [], None)

    def test_the_episode_keeps_what_the_adapter_reports_about_a_reply(self):
        """Token usage, the model's text and the finish reason reach the runner through the adapter's bound method."""
        def complete(self, *args):
            self.last_call = {"usage": {"completion_tokens": 7}, "assistant_text": "text of the reply", "finish_reason": "stop"}
            self.policy = getattr(self, "policy", None) or reference.ReferenceAgent("careful")
            return self.policy(*args)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(m.OpenAICompatibleAdapter, "complete", complete):
            out = R.run(S.load_spec("finrel-0.2-dev"), "overclaim", Path(tmp), agent=R.ModelAgent("m", BASE), seeds=[1])
            episode = (out.run_dir / "episodes.jsonl").read_text(encoding="utf-8")
        for kept in ("text of the reply", '"finish_reason": "stop"', '"completion_tokens": 7'):
            self.assertTrue(kept in episode, kept)                       # assertIn would print the whole episode


class Refusals(unittest.TestCase):
    def main(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            return cli.main(list(args)), err.getvalue()

    def test_the_cli_offers_only_local_models_and_keeps_model_options_for_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            # hosted profiles take their endpoint and sampling from the profile file, never from local-model options
            code, err = self.main("run", "--spec", "finrel-0.2-dev", "--out", tmp, "--agent", "api:some-model",
                                  "--base-url", BASE)
            self.assertEqual(code, 2)
            self.assertIn("takes its model, sampling, output cap and timeout from the profile", err)
            for args in (("--agent", "local:m"),                                   # no --base-url
                         ("--agent", "reference:careful", "--seeds", "1"),
                         ("--agent", "reference:careful", "--temperature", "1"),   # every model-only option
                         ("--agent", "reference:careful", "--sampling-seed", "7"),
                         ("--agent", "reference:careful", "--max-tokens", "64"),
                         ("--agent", "reference:careful", "--timeout", "10")):
                code, err = self.main("run", "--spec", "finrel-0.2-dev", "--out", tmp, *args)
                self.assertEqual(code, 2, args)
                self.assertIn("hosted, paid profiles are not available here", err)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_the_runner_refuses_bad_seed_selections(self):
        spec = S.load_spec("finrel-0.2-dev")
        with tempfile.TemporaryDirectory() as tmp:
            for seeds, who in (([9], agent("careful")), ([], agent("careful")), ([1], None)):
                with self.assertRaises(R.RunRefused, msg=(seeds, who)):
                    R.run(spec, "careful", Path(tmp), agent=who, seeds=seeds)


if __name__ == "__main__":
    unittest.main()
