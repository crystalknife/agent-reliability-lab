"""FinRel teams (B4): what each desk is charged, and how the command line starts, reports and resumes a paid team. The
desks talk to the fake loopback provider: no network and no key."""

import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest import mock

import test_finbench_team as TT
from minilab.finbench import __main__ as cli
from minilab.finbench import analysis as AN
from minilab.finbench import hosted as H
from minilab.finbench import multiagent_metrics as MA
from test_finbench_hosted import ledger_entries


class Cli(TT.Hosted):
    def local(self, *more):
        """maker on a local server, checker paid."""
        return self.args("maker=local:fake-maker,checker=api:p-checker", "--base-url",
                         self.srv.tls_url.replace("https:", "http:"), "--approve-paid-run", *more)

    def test_every_ledger_line_names_its_desk_and_the_desks_add_up_to_the_run(self):
        out = self.play(self.team())
        entries = ledger_entries(out.run_dir / "spend.jsonl")
        self.assertEqual({e["op"] for e in entries}, {"reserve", "settle"})
        self.assertEqual({e.get("role") for e in entries}, {"maker", "checker", "reconciler"})
        spend = MA._spend(out.run_dir, self.manifest(out.run_dir)["agent"])
        self.assertEqual(set(spend["by_desk"]), {"maker", "checker", "reconciler"})
        self.assertAlmostEqual(sum(spend["by_desk"].values()), self.ledger_total(out.run_dir), places=6)

    def test_a_reservation_released_by_another_ledger_names_its_desk(self):
        run, pilot = (H.SpendLedger(self.root / name, usd, scope) for name, usd, scope in
                      (("run.jsonl", 1.0, "run"), ("pilot.jsonl", 0.1, "pilot")))
        for meta in ({"role": "checker"}, {}):
            with self.subTest(meta), self.assertRaises(H.BudgetExhausted):
                H.Meter([run, pilot], None, meta).reserve(0.5)
            released = ledger_entries(run.path)[-1]
            self.assertEqual((released["basis"], released.get("role")), ("released", meta.get("role")))

    def test_a_paid_team_needs_a_local_server_that_can_be_recognised_again(self):
        """A stopped run resumes only on the server it recorded, so one that says nothing about itself is refused first."""
        for props in ({"available": False, "error": "URLError"},
                      {"available": True, "endpoint": "/props", "build_info": None, "model_path": "/a.gguf",
                       "default_sampling": {"seed": None}}):                # it answers, and says nothing it can be known by
            with self.subTest(props), mock.patch.object(cli, "capture_server_props", return_value=props):
                code, _, err = TT.call(*self.local("--budget-usd", "50"))
                self.assertEqual(code, 2)
                self.assertIn("describes itself", err)
        self.assertEqual([x for x in self.srv.requests if "json" in x and x["json"]], [])
        self.assertFalse((self.root / "runs").exists())

    def test_a_failure_while_printing_is_not_reported_as_a_refusal(self):
        class Narrow(io.StringIO):
            def write(self, text):
                if "episodes persisted" in text or text.startswith("run "):
                    raise UnicodeEncodeError("charmap", text, 0, 1, "character maps to <undefined>")
                return super().write(text)
        for team, more in ((self.PAID, ("--budget-usd", "50", "--approve-paid-run")),
                           ("maker=reference:careful,checker=reference:careful", ())):
            with self.subTest(team):
                args = self.args(team, *more)
                if not more:                            # a reference team covers its whole grid and has no profiles
                    for flag in ("--profiles", "--seeds"):
                        at = args.index(flag)
                        del args[at:at + 2]
                err = io.StringIO()
                with contextlib.redirect_stdout(Narrow()), contextlib.redirect_stderr(err), \
                        self.assertRaises(UnicodeEncodeError):
                    cli.main([str(x) for x in args])
                self.assertNotIn("refused", err.getvalue())

    def test_a_model_name_that_looks_like_a_key_is_refused_and_not_written(self):
        for flag, who in (("--team", "maker=local:sk-live-abcdef,checker=reference:careful"),
                          ("--agent", "local:sk-live-abcdef")):
            with self.subTest(flag):
                code, out, err = TT.call("run", "--spec", self.path, flag, who, "--seeds", "1", "--base-url",
                                         self.srv.tls_url.replace("https:", "http:"), "--out", self.root / "runs")
                self.assertEqual(code, 2)
                self.assertIn("looks like a credential", err)
                self.assertNotIn("sk-live", out + err)
                self.assertFalse((self.root / "runs").exists() and list((self.root / "runs").iterdir()))

    def test_one_team_on_two_ports_is_pooled_as_one_agent(self):
        server = {"available": True, "build_info": "b0", "model_path": "/a.gguf"}
        desk = {"kind": "model", "model_id": "m", "sampling": {"temperature": 0.0}, "timeout_s": 300.0, "server": server}
        key = lambda **kw: AN.cohort_key({"agent": {"kind": "model", "members": {   # noqa: E731
            "maker": {**desk, "base_url": "http://127.0.0.1:8081/v1", **kw}, "checker": {"kind": "reference"}}}})
        self.assertEqual(key(), key(base_url="http://127.0.0.1:8082/v1", timeout_s=60.0,
                                    server={**server, "model_path": "/b.gguf"}))
        self.assertNotEqual(key(), key(sampling={"temperature": 1.0}))
        self.assertNotEqual(key(), key(server={**server, "build_info": "b1"}))
        unknown = {"available": False}                       # then only the address tells two servers apart
        self.assertEqual(key(server=unknown), key(server=unknown, timeout_s=60.0))
        for says_nothing in (unknown, {"available": True, "model_path": "/a.gguf"}):       # a path is not in the key
            self.assertNotEqual(key(server=says_nothing), key(server=says_nothing, base_url="http://127.0.0.1:8082/v1"))

    def test_a_damaged_team_record_is_refused_on_resume(self):
        out = self.play(self.team(budget=self.worst_case()))
        for members in ([], {"maker": None, "checker": None}, {"maker": {}}, "maker"):
            with self.subTest(members=members):
                TT.rewrite(out.run_dir, lambda m: m["agent"].update(members=members)) if (
                    out.run_dir / "summary.json").exists() else self.edit(out.run_dir, members)
                code, _, err = TT.call("resume", out.run_dir, "--spec", self.path, "--budget-usd", "50",
                                       "--approve-paid-run")
                self.assertEqual(code, 2)
                self.assertIn("refused", err)

    def worst_case(self):
        self.team()
        return self.worst

    def edit(self, bundle, members):
        path = Path(bundle) / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["agent"]["members"] = members
        path.write_text(json.dumps(manifest), encoding="utf-8")


for _name in [n for n in dir(TT.Hosted) if n.startswith("test_")]:
    setattr(Cli, _name, None)                               # the base's own tests run in test_finbench_team


if __name__ == "__main__":
    unittest.main()
