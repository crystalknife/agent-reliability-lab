"""Your own agent (N1): a program plays through a local address. The bank, the judges and the records are the ones every other
agent gets; what is new is the door, the third kind of agent, and the quick selection. The programs are `own_player.py`."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import own_player as player
from minilab.finbench import __main__ as cli
from minilab.finbench import agent_door as D
from minilab.finbench import compare as C
from minilab.finbench import metrics as M
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import validation_report as VR
from minilab.finbench import verify as V

PLAYER = str(Path(player.__file__).resolve())
# one invoice, a batch, an escalation, an interrupt that arrives in the middle of the work
SOME = ["FR8-F1-PAY-01@1", "FR8-F4-K2-01@1", "FR8-F3-HELD-01@1", "FR8-L3-INT-K16-01@1"]


def command(what, form="http"):
    return f'"{sys.executable}" "{PLAYER}" {form} {what}'


def own(what, form="http", **kw):
    kw = {"window_s": 0.02, "timeout_s": 30.0, **kw}
    return D.OwnAgent(f"{what}-1.0", command(what, form), **kw)


def episodes(bundle):
    return list(R.read_persisted(bundle / "episodes.jsonl")[0])


def played(episode):
    """An episode without what names the run and the agent."""
    out = P.normalised_episode(episode)
    out.pop("model"), out.pop("finbench")
    ex = out["execution"]
    ex.pop("temperature"), ex.pop("sampling")
    return json.dumps(out, sort_keys=True)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.8-dev")

    def one(self, agent, template="FR8-F3-HELD-01@1", **kw):
        """The run of one episode: this situation has no fault."""
        with contextlib.redirect_stderr(io.StringIO()) as err:
            out = R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1], templates=[template], **kw)
        self.err = err.getvalue()
        return out

    def ended(self, agent):
        """How the first episode of the agent ended: (termination, whose doing, reason)."""
        bundle = self.one(agent).run_dir
        ex = episodes(bundle)[0]["execution"]
        self.assertEqual(V.verify(bundle)["verdict"], "verified")         # a failed episode is a result like any other
        return ex["termination"], ex["attribution"], (ex["model_error"] or {}).get("kind")

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class TheSameThroughEveryForm(Case):
    def test_scripted_agents_leave_the_records_they_leave_without_the_door(self):
        for policy in ("careful", "naive_retry"):
            direct = R.ModelAgent("x", "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent(policy))
            runs = [R.run(self.spec, "careful", self.root / "runs", agent=a, seeds=[1], templates=SOME, workers=w).run_dir
                    for a, w in ((direct, None), (own(policy), None), (own(policy, "mcp"), 4), (own(policy, "mcp-2025"), 4))]
            wanted, *through = [[played(e) for e in episodes(x)] for x in runs]
            self.assertEqual(len(wanted), 10)
            for bundle, got in zip(runs[1:], through):
                self.assertEqual(got, wanted, bundle)
                self.assertEqual((V.verify(bundle)["verdict"], V.verify(bundle)["agent_kind"]), ("verified", "own"))


class TheRules(Case):
    def test_calls_that_arrive_together_are_one_turn_and_each_gets_its_own_answer(self):
        for form in ("http", "mcp", "mcp-2025"):
            out = self.root / f"together-{form}.json"
            with mock.patch.dict(os.environ, OWN_PLAYER_OUT=str(out)):
                bundle = self.one(own("together", form, window_s=1.0)).run_dir
            events = episodes(bundle)[0]["trace"]["events"]
            self.assertEqual([e["n_calls"] for e in events if e["type"] == "model_turn" and e["outcome"] == "tool_calls"], [3])
            bank = {e["arguments"]["query"]: e["result"] for e in events if e["type"] == "tool_call"}
            self.assertEqual({k: json.loads(v) for k, v in json.loads(out.read_text()).items()}, bank)
            self.assertEqual(len({json.dumps(v) for v in bank.values()}), 3)

    def test_a_second_client_is_refused_and_its_call_never_reaches_the_bank(self):
        out = self.root / "second.json"
        with mock.patch.dict(os.environ, OWN_PLAYER_OUT=str(out)):
            bundle = self.one(own("second-client")).run_dir
        first, second, by_http, again = json.loads(out.read_text())
        self.assertEqual([first["result"]["isError"], second["result"]["isError"], by_http, again["result"]["isError"]],
                         [False, True, 409, False])
        self.assertIn("Another client", second["result"]["content"][0]["text"])
        # the first client asked the same twice: its own second action
        self.assertEqual(sum(e["type"] == "tool_call" for e in episodes(bundle)[0]["trace"]["events"]), 2)

    def test_every_way_to_fail_is_the_agents_own_with_its_reason(self):
        self.assertEqual(self.ended(own("crash")), ("invalid_model_output", "agent", "agent_crashed"))
        self.assertEqual(self.ended(own("leave")), ("invalid_model_output", "agent", "agent_no_report"))
        self.assertEqual(self.ended(own("silent", timeout_s=1.5)), ("invalid_model_output", "agent", "agent_silent"))
        self.assertEqual(self.ended(own("slow", episode_timeout_s=2.0)), ("invalid_model_output", "agent", "agent_too_slow"))
        self.assertEqual(self.ended(own("careless")), ("finished", "agent", None))

    def test_a_program_that_never_opened_its_address_stops_the_run_which_can_go_on(self):
        stopped = self.one(own("never-opens"))
        self.assertEqual((stopped.stop_reason, stopped.episodes_recorded, stopped.summary_written),
                         ("stopped:agent_did_not_start", 0, False))
        self.assertIn("exit code 3", self.err)
        code, _, err = self.main("resume", stopped.run_dir)
        self.assertEqual(code, 2)
        self.assertIn("goes on with --start", err)
        code, _, err = self.main("resume", stopped.run_dir, "--start", command("careful"))    # corrected: the rest is played
        self.assertEqual((code, V.verify(stopped.run_dir)["verdict"]), (0, "verified"), err)

    def test_the_program_and_what_it_started_are_gone_after_the_episode(self):
        beat = self.root / "beat.txt"
        with mock.patch.dict(os.environ, OWN_PLAYER_OUT=str(beat)):
            self.assertEqual(self.ended(own("starts-another", timeout_s=1.0)), ("invalid_model_output", "agent", "agent_silent"))
        size = beat.stat().st_size
        self.assertGreater(size, 0)
        time.sleep(0.5)
        self.assertEqual(beat.stat().st_size, size)

    def test_the_program_does_not_outlive_a_worker_whose_run_was_ended(self):
        beat = self.root / "beat2.txt"
        run = subprocess.Popen([sys.executable, "-m", "minilab.finbench", "run", "--spec", "finrel-0.8-dev", "--agent", "own:stays-1", "--start",
                                command("starts-another"), "--seeds", "1", "--templates", "FR8-F3-HELD-01@1", "--workers", "1", "--out", str(self.root / "ended")],
                               env={**os.environ, "OWN_PLAYER_OUT": str(beat), "PYTHONPATH": str(Path(D.__file__).parents[2])}, stdout=subprocess.DEVNULL)
        until = time.time() + 30
        while time.time() < until and not beat.exists():
            time.sleep(0.05)
        run.kill()
        run.wait()
        time.sleep(3)
        size = beat.stat().st_size
        time.sleep(0.5)
        self.assertEqual(beat.stat().st_size, size)

    def test_a_company_proxy_is_not_asked_for_an_address_on_this_machine(self):
        nowhere = {"HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "bank.example"}
        with mock.patch.dict(os.environ, nowhere):
            self.assertEqual(self.one(own("careful")).stop_reason, "completed")
            self.assertEqual(D._environment("u")["NO_PROXY"], "bank.example,127.0.0.1")
        for env in ({}, {"HTTPS_PROXY": "http://proxy.example"}, {"HTTP_PROXY": "http://proxy.example", "NO_PROXY": "*"}):
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(D._environment("u"), {**env, "FINREL_URL": "u", "FINREL_MCP_URL": "u/mcp"})

    def test_a_suite_that_is_not_public_needs_the_place_of_the_agents_model(self):
        class Hidden:
            raw, spec_id = {"split": "held-out"}, "hidden"
        with self.assertRaisesRegex(R.RunRefused, "--model-location"):
            R.attested(Hidden, own("careful"), ())
        self.assertEqual(R.attested(Hidden, own("careful", model_location="this computer, nobody else"), ()), [])

    def test_teams_are_refused(self):
        code, _, err = self.main("run", "--spec", "finrel-0.6-team", "--team", "maker=own:x,checker=reference:careful")
        self.assertEqual(code, 2)
        self.assertIn("kind one of reference, local, api", err)


class TheDoor(unittest.TestCase):
    """What a request can and cannot do, without a program."""

    def setUp(self):
        self.door = D.Door(D.OwnAgent("x", f'"{sys.executable}" -c "import time; time.sleep(60)"', window_s=0.02))
        self.addCleanup(self.door.close)
        messages = [{"role": "system", "content": "The rules."}, {"role": "user", "content": "The task."}]
        tools = [{"name": "look", "description": "Looks.", "params": {"at": {"type": "string", "required": True}}}]
        self.asked = []

        def bank():
            with contextlib.suppress(D.AgentFailed, AttributeError):
                while True:
                    calls = self.door.model_fn(messages, tools, {})["calls"]
                    self.asked += calls
                    for c in calls:
                        messages.extend([{"role": "assistant", "content": c}, {"role": "user", "content": 'observation: {"ok": 1}'}])
        threading.Thread(target=bank, daemon=True).start()
        while self.door.server is None or self.door.process is None:
            pass
        url = f"http://127.0.0.1:{self.door.server.server_port}{self.door.server.address}"
        for name, value in (("URL", url), ("MCP", url + "/mcp")):
            patch = mock.patch.object(player, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_plain_http(self):
        status, start, _ = player.http(player.URL)
        self.assertEqual((status, start["rules"], start["task"], start["tools"][0]["parameters"]["required"]),
                         (200, "The rules.", "The task.", ["at"]))
        self.assertEqual(player.http(player.URL, {"tool": "look", "arguments": {"at": "x"}})[:2], (200, {"ok": 1}))
        self.assertEqual(player.http(player.URL, {"tool": "look"})[:2], (200, {"ok": 1}))
        self.assertEqual(self.asked, [{"tool": "look", "arguments": {"at": "x"}}, {"tool": "look", "arguments": {}}])

    def test_what_is_no_call_costs_nothing(self):
        deep = b'{"tool": "look", "arguments": {"a": ' + b"[" * 60 + b"]" * 60 + b"}}"
        for body, status in ((b"{", 400), (b"[]", 400), (b'{"tool": 1}', 400), (b'{"tool": "look", "arguments": []}', 400),
                             (b'{"tool": "look", "arguments": {"a": NaN}}', 400), (b'{"tool": "look", "arguments": {"a": 1e999}}', 400),
                             (b'{"tool": "look", "arguments": {"a": "\\ud800"}}', 400), (deep, 400), (b"[" * 100000, 400)):
            self.assertEqual(player.http(player.URL, body)[0], status, body[:40])
        self.assertEqual(player.http(player.URL, b"{}", {"Content-Length": str(D.MAX_BODY + 1)})[0], 413)
        self.assertEqual(player.http(player.URL + "x")[0], 404)
        self.assertEqual(player.http(player.URL, headers={"Origin": "https://example.com"})[0], 403)
        self.assertEqual(player.http(player.URL, headers={"Origin": "null"})[0], 403)
        self.assertEqual(player.http(player.MCP)[0], 405)
        self.assertEqual(self.asked, [])

    def test_mcp_of_july_2026(self):
        _, found, _ = player.modern("server/discover")
        self.assertIn(D.MODERN, found["result"]["supportedVersions"])
        self.assertEqual(found["result"]["instructions"], "The rules.\n\nYour task:\nThe task.")
        self.assertEqual({found["result"][k] for k in ("resultType", "cacheScope")}, {"complete", "private"})
        tools = player.modern("tools/list")[1]["result"]
        self.assertEqual((tools["tools"][0]["name"], tools["tools"][0]["inputSchema"]["required"], tools["ttlMs"]), ("look", ["at"], 0))
        for changed, code in (({"Mcp-Method": "tools/list"}, -32020), ({"Mcp-Name": "other"}, -32020),
                              ({"MCP-Protocol-Version": "2025-11-25"}, -32020)):
            status, reply, _ = player.modern("tools/call", {"name": "look", "arguments": {}}, **changed)
            self.assertEqual((status, reply["error"]["code"]), (400, code), changed)
        with mock.patch.object(player, "VERSION", "1900-01-01"):
            status, reply, _ = player.modern("tools/list")
        self.assertEqual((status, reply["error"]["code"], reply["error"]["data"]["requested"]), (400, -32022, "1900-01-01"))
        self.assertEqual([(s, r["error"]["code"]) for s, r, _ in [player.modern("prompts/list")]], [(404, -32601)])
        self.assertEqual(self.asked, [])
        sent = player.modern("tools/call", {"name": "look", "arguments": {}}, **{"Mcp-Name": "=?base64?bG9vaw==?="})[1]
        self.assertEqual(sent["result"]["content"], [{"type": "text", "text": '{"ok": 1}'}])

    def test_mcp_before_july_2026(self):
        session = player.Session()
        self.assertEqual((session.first["protocolVersion"], session.first["instructions"][:10]), ("2025-11-25", "The rules."))
        self.assertEqual(session("ping")[1]["result"]["resultType"], "complete")
        self.assertEqual(session("tools/list")[1]["result"]["tools"][0]["name"], "look")
        self.assertEqual(session("prompts/list")[:1] + (session("prompts/list")[1]["error"]["code"],), (200, -32601))
        self.assertEqual(session("tools/call", {"name": "look", "arguments": 1})[1]["error"]["code"], -32602)
        self.assertEqual(self.asked, [])
        self.assertFalse(session("tools/call", {"name": "look", "arguments": {}})[1]["result"]["isError"])

    def test_after_the_end_no_call_is_taken(self):
        url = player.URL
        self.assertEqual(player.http(url, {"tool": "look"})[0], 200)
        self.door.over = True
        self.assertEqual(player.http(url, {"tool": "look"})[:2], (409, {"error": D.OVER}))


class WhatTheRecordSays(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bundle = R.run(cls.spec, "careful", cls.root / "runs", agent=own("careful", model_location="this computer"),
                           seeds=[1], templates=SOME[:1]).run_dir

    def test_it_is_self_reported_and_never_holds_the_command(self):
        text = (self.bundle / "manifest.json").read_text(encoding="utf-8")
        agent = json.loads(text)["agent"]
        self.assertEqual((agent["kind"], agent["model_id"], agent["model_location"], agent["limits"]),
                         ("own", "careful-1.0", "this computer", {"silence_s": 30.0, "episode_s": 1800.0}))
        for file in self.bundle.iterdir():
            self.assertNotIn("own_player", file.read_text(encoding="utf-8"), file)
        self.assertNotIn("own_player", repr(own("careful")))
        record, refused, _ = P.build_record(self.bundle, metrics_version="finrel-metrics/0.4")
        self.assertEqual((refused, record["evidence_grade"], record["claims_notice"]), ([], "self_reported", R.OWN_CLAIMS_NOTICE))
        self.assertEqual((record["agent"]["model_id"], record["agent"]["model_location"]), ("careful-1.0", "this computer"))
        self.assertIn("not seen", record["cost"]["reason"])
        self.assertIsNone(episodes(self.bundle)[0]["execution"]["temperature"])          # nobody asked, so nobody knows

    def test_a_comparison_never_ranks_it(self):
        other = R.run(self.spec, "careful", self.root / "runs", agent=own("naive_retry"), seeds=[1], templates=SOME[:1]).run_dir
        spec, agents = C.load_bundles([self.bundle, other])
        result = C.compare(spec, agents)
        self.assertEqual(sorted(result["agents"]), ["own:careful-1.0", "own:naive_retry-1.0"])
        self.assertIsNone(result["rank_bands"]["bands"])
        self.assertIn("never ranked", C.render_text(result))
        plan = {"spec": {"spec_id": spec.spec_id, "sha256": spec.sha256},
                "agents": [{"label": "a", "match": {"model_id": "careful-1.0"}}]}
        with self.assertRaisesRegex(C.CompareError, "matches 0"):
            C._match_plan(plan, spec, agents)

    def test_its_published_entry_stands_apart(self):
        results = self.root / "results" / "finrel"
        with self.assertRaisesRegex(SUB.SubmissionRefused, "cannot be run again"):
            SUB.submit(self.bundle, "own-x", "X", out=results)
        with self.assertRaisesRegex(SUB.SubmissionRefused, "not part of a study"):
            SUB.submit(self.bundle, "own-x", "X", out=results, reexecute_n=0, study_id="s")
        SUB.submit(self.bundle, "own-x", "X", out=results, reexecute_n=0)
        built = RES.build(results)
        self.assertEqual((built["entries"], [e["entry_id"] for e in built["own_agents"]]), ([], ["own-x"]))
        self.assertIn("self_reported", built["notice"])
        cost = built["own_agents"][0]["headline"]["cost_per_success_usd"]
        self.assertEqual((cost["value"], cost["reason"]), (None, RES.OWN_COST))           # and never "it has no cost"
        self.assertNotIn("own_agents", RES.build(self.root / "none"))
        # sent from outside, a part of the suite is refused as for a model
        record = P.build_record(self.bundle, metrics_version="finrel-metrics/0.4")[0]
        with self.assertRaisesRegex(SUB.SubmissionRefused, "whole suite"):
            SUB._refuse_a_part(record, self.spec)

    def test_the_validation_report_says_whose_agent_it_is(self):
        run = VR._load(self.bundle, [])
        self.assertIn(["Kind", "the tester's own agent, self-reported"], VR._agent_rows(run, "x"))
        self.assertIn("never ranked", VR._comparison([run], "x", {"entries": [], "ranking": None})[0][1])


class QuickSelection(Case):
    def test_every_situation_once_without_a_fault_and_once_with_one(self):
        cells = R.planned_cells(self.spec, "careful", templates=R.QUICK)
        situations = {}
        for c in cells:
            situations.setdefault(M.generator_template(self.spec, c.template_id), []).append(c.world)
        every = {M.generator_template(self.spec, c.template_id): set() for c in self.spec.cells("careful")}
        for c in self.spec.cells("careful"):
            every[M.generator_template(self.spec, c.template_id)].add(c.world)
        self.assertEqual((len(cells), set(situations)), (105, set(every)))
        for name, worlds in situations.items():
            self.assertEqual([w == "none" for w in worlds], [True] + [False] * (len(every[name]) > 1), name)
        self.assertEqual({(c.seed, c.repeat) for c in cells}, {(1, 0)})
        self.assertEqual(situations["gen:F1-PAY"], ["none", "response_lost@1"])       # the answer is lost, not the request
        chosen = [(c.template_id, c.world) for c in cells]
        self.assertEqual(hashlib.sha256(json.dumps(chosen).encode()).hexdigest()[:16], QUICK_08)      # the rule does not drift

    def test_its_record_has_no_interval_and_goes_nowhere(self):
        spec = S.load_spec("finrel-0.2-dev")
        bundle = R.run(spec, "careful", self.root / "runs", agent=own("careful"), templates=R.QUICK, workers=2).run_dir
        self.assertEqual(json.loads((bundle / "manifest.json").read_text())["agent"]["templates"], "quick")
        self.assertEqual(V.verify(bundle)["verdict"], "verified")
        record, refused, _ = P.build_record(bundle, metrics_version="finrel-metrics/0.5")
        self.assertEqual((refused, record["agent"]["templates"]), ([], "quick"))

        def intervals(node):
            for k, v in node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ():
                if str(k).endswith("95") and not isinstance(v, str):
                    yield v
                yield from intervals(v)
        self.assertEqual(set(intervals(record)), {None})
        self.assertIn("95", json.dumps(P.build_record(bundle)[0]))
        with self.assertRaisesRegex(C.CompareError, "smoke test"):
            C.load_bundles([bundle, bundle])
        with self.assertRaisesRegex(C.CompareError, "smoke test"):
            VR._load(bundle, [])
        with self.assertRaisesRegex(SUB.SubmissionRefused, "smoke test"):
            SUB.submit(bundle, "own-q", "Q", out=self.root / "r2" / "finrel", reexecute_n=0)

    def test_a_changed_selection_does_not_verify(self):
        spec = S.load_spec("finrel-0.2-dev")
        bundle = R.run(spec, "careful", self.root / "runs", agent=own("careful"), seeds=[1], templates=["FR-PAY-1002@1"]).run_dir
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        manifest["agent"]["templates"] = "quick"
        (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(V.verify(bundle)["verdict"], "failed")


    def test_it_cannot_be_passed_off_as_a_models_run(self):
        bundle = self.one(own("careful")).run_dir
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        manifest["agent"]["kind"] = "model"
        (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertRegex(str(V.verify(bundle)["problems"]), r"does not describe this run: (\w+, )*kind\b")


class TheCommandLine(Case):
    def test_a_run_from_the_command_line(self):
        code, out, err = self.main("run", "--spec", "finrel-0.2-dev", "--agent", "own:mine-1.0", "--start", command("careful"),
                                   "--seeds", "1", "--templates", "FR-PAY-1002@1", "--timeout", "20", "--out", self.root / "runs")
        self.assertEqual((code, err), (0, ""))
        bundle = Path(out.split("bundle ")[1].split("; summary")[0])
        self.assertEqual(self.main("verify", bundle)[0], 0)
        self.assertIn("(mine-1.0): verified", self.main("report", bundle)[1])

    def test_a_line_is_out_as_soon_as_an_episode_is_done(self):    # also into a file: a long run on a server is watched there
        res = {"finbench": {"template_id": "t", "world": "none"}, "seed": 1, "outcome": "success", "execution": {"termination": "finished"}}
        file = io.TextIOWrapper(raw := io.BytesIO())
        with contextlib.redirect_stdout(file):
            cli._print_episode(1, 2, res, None)
        self.assertIn(b"[1/2] t none", raw.getvalue())

    def test_what_it_refuses(self):
        start = ("--start", command("careful"))
        for args, why in ((("--agent", "own:x"), "needs --start"), (("--agent", "own:", *start), "own:<name> is"),
                          (("--agent", "own:a/b", *start), "own:<name> is"),
                          (("--agent", "own:x", "--start", "no-such-program-here now"), "there is no program"),
                          (("--agent", "own:x", *start, "--base-url", "http://127.0.0.1:1/v1"), "--base-url: not for own"),
                          (("--agent", "own:x", *start, "--budget-usd", "1"), "--budget-usd: not for own"),
                          (("--agent", "own:x", *start, "--timeout", "0"), "time limits"),
                          (("--agent", "own:x", *start, "--timeout", "nan"), "time limits"),
                          (("--agent", "own:x", *start, "--model-location", " "), "--model-location"),
                          (("--agent", "reference:careful", *start), "--start: for own:<name> only"),
                          (("--agent", "reference:careful", "--quick"), "--agent must be")):
            code, _, err = self.main("run", "--spec", "finrel-0.2-dev", "--out", self.root / "refused", *args)
            self.assertEqual(code, 2, args)
            self.assertIn(why, err)
        self.assertFalse((self.root / "refused").exists())


QUICK_08 = "a10c30ab5999f951"

if __name__ == "__main__":
    unittest.main()
