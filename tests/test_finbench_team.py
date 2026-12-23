"""FinRel teams (B4) through the runner and the command line: who sits at each desk, what a bundle records about it, one
budget for the whole team, resume and re-execution. Hosted desks talk to the fake loopback provider of
test_finbench_hosted: no network and no key."""

import contextlib
import io
import json
import math
import os
import shutil
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest import mock

from minilab.bankops import runner as r
from minilab.bankops.models import ConfigError
from minilab.finbench import __main__ as cli
from minilab.finbench import analysis as AN
from minilab.finbench import generate as G
from minilab.finbench import hosted as H
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import team as T
from minilab.finbench import verify as V
from minilab.finbench.spec import canonical_sha256
from test_finbench_hosted import KEY_ENV, FakeProvider, HostedCase, episodes, ledger_entries, profile_dict


def small_spec(root):
    """Two tasks of the team suite, built with a test seed: one the maker must escalate, one paid and reconciled."""
    raw = G.build_spec("public", "test seed of test_finbench_team", {}, suite="0.6-team")
    raw["templates"] = [next(t for t in raw["templates"] if t["provenance"]["template"] == name)
                        for name in ("F3-APPROVAL-NONE", "F5-GATED")]
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
    path = Path(root) / f"{raw['spec_id']}.json"
    path.write_bytes(G.spec_bytes(raw))
    return path


def call(*args):
    err, out = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
        code = cli.main([str(x) for x in args])
    return code, out.getvalue(), err.getvalue()


def new_bundle(runs, before=()):
    """The one run bundle of a folder that is not in `before`. Each run's lock file stays beside its bundle."""
    bundle, = {p.parent for p in runs.glob("*/manifest.json")} - set(before)
    return bundle


def rewrite(bundle, change):
    """Change the manifest and record its new digest in the summary, as an editor of both files would."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    change(manifest)
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    summary = json.loads((bundle / "summary.json").read_text(encoding="utf-8"))
    summary["manifest_sha256"] = canonical_sha256(manifest)
    (bundle / "summary.json").write_text(json.dumps(summary), encoding="utf-8")


class Parsing(unittest.TestCase):
    def test_a_team_is_role_kind_name(self):
        self.assertEqual(T.parse_team("maker=api:org/model:free, checker=reference:careful"),
                         {"maker": ("api", "org/model:free"), "checker": ("reference", "careful")})

    def test_malformed_teams_are_refused(self):
        for text, why in (("", "role=kind:name"), ("maker", "role=kind:name"), ("maker=careful", "role=kind:name"),
                          ("maker=reference:", "role=kind:name"), ("=reference:careful", "role=kind:name"),
                          ("maker=paid:x", "one of reference, local, api"),
                          ("maker=reference:careful,maker=api:x", "maker desk twice"),
                          ("maker=reference:rubber_stamp_checker", "unknown reference policy .* maker desk"),
                          ("teller=reference:careful", "unknown reference policy .* teller desk")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, why):
                T.parse_team(text)

    def test_a_reference_team_must_be_a_declared_one(self):
        self.assertEqual(T.declared_team(T.parse_team("checker=reference:rubber_stamp_checker,maker=reference:careful")),
                         "rubber_stamp_checker")
        self.assertIsNone(T.declared_team(T.parse_team("maker=api:x,checker=reference:careful")))
        with self.assertRaisesRegex(T.TeamError, "registered expectations"):
            T.declared_team(T.parse_team("maker=reference:silent_maker,checker=reference:rubber_stamp_checker"))


class TeamCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.path = small_spec(cls.root)
        cls.spec = S.load_spec(str(cls.path))
        cls.addClassCleanup(cls.tmp.cleanup)


class Runs(TeamCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        code, _, err = call("run", "--spec", cls.path, "--team", "maker=reference:careful,checker=reference:careful,"
                            "reconciler=reference:premature_reconciler", "--out", cls.root / "runs", "--quiet")
        assert code == 0, err
        cls.bundle = new_bundle(cls.root / "runs")

    def copy(self):
        target = Path(tempfile.mkdtemp(dir=self.root)) / self.bundle.name
        shutil.copytree(self.bundle, target)
        return target

    def problems(self, bundle):
        record = V.verify(bundle, self.spec)
        self.assertEqual(record["verdict"], "failed")
        return json.dumps(record["problems"])

    def test_the_desks_choose_the_configuration(self):
        self.assertEqual(T.configuration_of(self.spec, ["checker", "maker"]), "maker_checker")
        self.assertEqual(T.configuration_of(self.spec, ["reconciler", "maker", "checker"]), "three_desk")
        with self.assertRaisesRegex(T.TeamError, "no configuration .* desks maker"):
            T.configuration_of(self.spec, ["maker"])
        with self.assertRaisesRegex(T.TeamError, "no team configurations"):
            T.configuration_of(S.load_spec("finrel-0.2-dev"), ["maker", "checker"])

    def test_a_declared_team_runs_verifies_and_names_its_desks(self):
        agent = json.loads((self.bundle / "manifest.json").read_text(encoding="utf-8"))["agent"]
        self.assertEqual((agent["kind"], agent["policy"], agent["configuration"]),
                         ("reference", "premature_reconciler", "three_desk"))
        self.assertEqual(agent["members"]["reconciler"], {"kind": "reference", "policy": "premature_reconciler"})
        record = V.verify(self.bundle, self.spec)
        self.assertEqual((record["verdict"], record["cells_checked"]), ("verified", 6), record["problems"][:2])

    def test_a_changed_member_or_configuration_in_the_manifest_is_refused(self):
        for name, change in (("members", lambda m: m["agent"]["members"]["checker"].update(policy="rubber_stamp_checker")),
                             ("members", lambda m: m["agent"].pop("members")),
                             ("configuration", lambda m: m["agent"].update(configuration="maker_checker"))):
            with self.subTest(name):
                bundle = self.copy()
                rewrite(bundle, change)
                self.assertRegex(self.problems(bundle), f"does not describe this run: .*{name}")

    @staticmethod
    def desk(role, name="m", url="http://127.0.0.1:9/v1", **kw):
        """A local model at a desk; a scripted policy stands in for its answers."""
        return R.ModelAgent(name, url, make_model_fn=lambda: reference.ReferenceAgent("careful", desk=role), **kw)

    def model_team(self, maker="model-a", checker="model-b", temperatures=(0.0, 0.5), **kw):
        return R.run(self.spec, "careful_pair", self.root / "runs", seeds=[1], agent=T.TeamAgent({
            role: self.desk(role, name, temperature=t, **kw)
            for role, name, t in zip(("maker", "checker"), (maker, checker), temperatures)})).run_dir

    def test_a_model_teams_desks_are_the_ones_its_episodes_ran_with(self):
        run = self.model_team()
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["agent"]["model_id"], "checker=local:model-b,maker=local:model-a")
        self.assertEqual(V.verify(run, self.spec)["verdict"], "verified")

        def swap(m):
            x = m["agent"]["members"]
            x["maker"], x["checker"] = x["checker"], x["maker"]
        checker = lambda **kw: lambda m: m["agent"]["members"]["checker"].update(**kw)               # noqa: E731
        desk = lambda who: lambda m: m["agent"]["members"].update(checker=who)                       # noqa: E731
        for name, change in (
                ("swapped", swap), ("renamed", checker(model_id="model-z")), ("paid", checker(hosting="api")),
                ("temperature", lambda m: m["agent"]["members"]["checker"]["sampling"].update(temperature=0.0)),
                ("token limit", lambda m: m["agent"]["members"]["checker"]["sampling"].update(max_tokens=9)),
                ("scripted", desk({"kind": "reference", "policy": "careful"})), ("null", desk(None)), ("list", desk([])),
                ("unknown kind", desk({"kind": "human"})), ("no kind", desk({"model_id": "model-b"})), ("no such policy", desk({"kind": "reference", "policy": []})),
                ("name", desk("model-b")), ("agent id", lambda m: m["agent"].update(model_id="checker=api:x,maker=api:x")),
                ("both ids", lambda m: (m["agent"].update(model_id="x"), m["model_config"].update(model_id="x")))):
            with self.subTest(name):
                bundle = Path(tempfile.mkdtemp(dir=self.root)) / run.name
                shutil.copytree(run, bundle)
                rewrite(bundle, change)
                self.assertRegex(self.problems(bundle), "does not describe this run: ")
        # what does not change how a desk behaves is not bound: the address, the waiting time, the model file's path
        rewrite(run, checker(base_url="http://127.0.0.1:10/v1", timeout_s=1.0))
        self.assertEqual(V.verify(run, self.spec)["verdict"], "verified")

    def test_the_episodes_of_a_team_with_other_settings_are_refused(self):
        run, other = self.model_team("m", "m"), self.model_team("m", "m", temperatures=(0.5, 0.0))
        lines = episodes(other)
        for e in lines:
            e["finbench"]["run_id"] = run.name
        (run / "episodes.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in lines),
                                            encoding="utf-8", newline="\n")
        self.problems(run)

    def test_a_credential_in_a_desks_model_is_refused_before_anything_is_written(self):
        for name, url in (("sk-live-abcdef", "http://127.0.0.1:9/v1"), ("m", "http://user:hunter2@127.0.0.1:9/v1"),
                          ("m", "http://127.0.0.1:9/v1?api_key=hunter2")):
            with self.subTest(url=url, name=name):
                with self.assertRaises((R.RunRefused, ConfigError)) as refused:
                    R.run(self.spec, "careful_pair", self.root / "none", seeds=[1],
                          agent=T.TeamAgent({"maker": self.desk("maker", name, url), "checker": "careful"}))
                self.assertNotIn("hunter2", str(refused.exception))
        self.assertFalse((self.root / "none").exists())

    def test_a_desks_prompts_never_leave_this_machine(self):
        with self.assertRaisesRegex(R.RunRefused, "loopback"):
            R.run(self.spec, "careful_pair", self.root / "none", seeds=[1], agent=T.TeamAgent(
                {"maker": "careful", "checker": self.desk("checker", url="https://example.com/v1")}))
        self.assertFalse((self.root / "none").exists())

    def test_two_names_for_the_one_model_of_a_server_are_refused(self):
        def team(names, *paths):
            return T.TeamAgent({role: self.desk(role, name, server={"available": True, "model_path": path})
                                for role, name, path in zip(("maker", "checker"), names, paths)})
        with self.assertRaisesRegex(T.TeamError, "one model") as refused:
            team("ab", "C:/private/m.gguf", "C:/private/m.gguf")
        self.assertNotIn("private", str(refused.exception))
        team("aa", "m.gguf", "m.gguf")                      # one model at two desks
        team("ab", "m.gguf", "n.gguf")
        team("ab", None, None)                              # a server that says no path
        team("ab", "none", "none")                          # llama-server b11435 serving many models (router mode)

    def test_changed_policy_code_does_not_finish_a_scripted_desks_run(self):
        team = lambda: T.TeamAgent({"maker": self.desk("maker"), "checker": "careful"})              # noqa: E731
        run = R.run(self.spec, "careful_pair", self.root / "runs", seeds=[1], agent=team()).run_dir
        (run / "summary.json").unlink()
        (run / "episodes.jsonl").write_bytes((run / "episodes.jsonl").read_bytes().splitlines(keepends=True)[0])
        recorded = (run / "manifest.json").read_text(encoding="utf-8")
        manifest = json.loads(recorded)
        manifest["agent"]["code_sha256"] = "0" * 64
        (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(R.RunRefused, "policies' code"):
            R.resume(run, team(), spec=self.spec)
        (run / "manifest.json").write_text(recorded, encoding="utf-8")
        self.assertEqual(R.resume(run, team(), spec=self.spec).stop_reason, "completed")

    def test_a_damaged_server_description_is_refused_and_read_without_a_traceback(self):
        scripted = lambda desk=None: R.ModelAgent("m", "http://127.0.0.1:9/v1", server={"available": False},   # noqa: E731
                                                  make_model_fn=lambda: reference.ReferenceAgent("careful", desk=desk))
        one = R.run(self.spec, "careful", self.root / "runs", seeds=[1], agent=scripted()).run_dir
        team = R.run(self.spec, "careful_pair", self.root / "runs", seeds=[1],
                     agent=T.TeamAgent({"maker": scripted("maker"), "checker": "careful"})).run_dir
        for run, block in ((one, lambda m: m["agent"]), (team, lambda m: m["agent"]["members"]["maker"])):
            self.assertEqual(V.verify(run, self.spec)["verdict"], "verified")
            for damaged in ("x", 5, [1]):
                with self.subTest(run=run.name, server=damaged):
                    rewrite(run, lambda m: block(m).update(server=damaged))
                    self.problems(run)
                    AN.cohort_key(json.loads((run / "manifest.json").read_text(encoding="utf-8")))
        rewrite(team, lambda m: m["agent"]["members"].update(checker=None))
        self.problems(team)
        AN.cohort_key(json.loads((team / "manifest.json").read_text(encoding="utf-8")))

    def test_one_models_name_is_the_one_its_episodes_name(self):
        out = R.run(self.spec, "careful", self.root / "runs", seeds=[1], agent=R.ModelAgent(
            "m", "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent("careful")))
        self.assertEqual(V.verify(out.run_dir, self.spec)["verdict"], "verified")
        rewrite(out.run_dir, lambda m: m["agent"].update(model_id="other"))
        self.assertRegex(self.problems(out.run_dir), "does not describe this run: .*model")

    def test_a_changed_configuration_in_an_episode_is_refused(self):
        def widen(e):
            e["execution"]["configuration"]["roles"]["maker"]["tools"].append("approve_payment")

        def swap(e):
            e["execution"]["roles"]["maker"], e["execution"]["roles"]["checker"] = (
                e["execution"]["roles"]["checker"], e["execution"]["roles"]["maker"])
        for name, change in (("configuration", widen), ("a desk's record", swap)):
            with self.subTest(name):
                bundle = self.copy()
                lines = episodes(bundle)
                change(lines[0])
                (bundle / "episodes.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in lines),
                                                       encoding="utf-8", newline="\n")
                self.problems(bundle)

    def test_a_stopped_reference_team_resumes(self):
        bundle = self.copy()
        (bundle / "summary.json").unlink()
        lines = (bundle / "episodes.jsonl").read_bytes().splitlines(keepends=True)
        (bundle / "episodes.jsonl").write_bytes(b"".join(lines[:2]))
        code, out, err = call("resume", bundle, "--spec", self.path)
        self.assertEqual(code, 0, err + out)
        self.assertEqual(V.verify(bundle, self.spec)["verdict"], "verified")

    def test_a_reference_team_is_re_executed(self):
        self.assertEqual(SUB.reexecute(self.bundle, self.spec, 2)["matched"], 2)

    def test_a_single_model_on_a_team_spec_records_its_configuration(self):
        agent = R.ModelAgent("m", "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent("careful"))
        out = R.run(self.spec, "careful", self.root / "single", agent=agent, seeds=[1])
        self.assertEqual(V.verify(out.run_dir, self.spec)["verdict"], "verified")
        manifest = json.loads((out.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["agent"]["configuration"], "members" in manifest["agent"]), ("single", False))

    def test_one_agent_and_a_team_do_not_run_each_others_cells(self):
        single = R.ModelAgent("m", "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent("careful"))
        pair = T.TeamAgent({"maker": single, "checker": "careful"})
        for agent, policy, why in ((single, "careful_pair", "played by a team"), (pair, "careful", "played by one agent"),
                                   (pair, "careful_team", "each of the desks")):
            with self.subTest(policy), self.assertRaisesRegex(R.RunRefused, why):
                R.run(self.spec, policy, self.root / "none", agent=agent, seeds=[1])
        self.assertFalse((self.root / "none").exists())

    def test_the_command_line_refuses_what_cannot_be_run(self):
        base = ["run", "--spec", self.path, "--out", self.root / "none"]
        pair = "maker=reference:careful,checker=reference:careful"
        local = "maker=local:m,checker=reference:careful"
        for args, why in ((["--team", "maker=reference:silent_maker,checker=reference:rubber_stamp_checker"],
                           "registered expectations"),
                          (["--team", "maker=reference:careful"], "no configuration"),
                          (["--team", pair, "--seeds", "1"], "for teams with a model"),
                          (["--team", pair, "--temperature", "0"], "--temperature: for teams with a local"),
                          (["--team", pair, "--budget-usd", "5"], "--budget-usd: for teams with an api"),
                          (["--team", local], "needs --base-url"),
                          (["--team", local, "--base-url", "https://example.com/v1"], "loopback"),
                          (["--team", local, "--base-url", "http://127.0.0.1:9/v1", "--dry-run"], "--dry-run"),
                          (["--team", local, "--base-url", "http://127.0.0.1:9/v1", "--cells", "careful_team"],
                           "not one of the maker_checker"),
                          (["--agent", "reference:careful_team", "--base-url", "http://127.0.0.1:9/v1"], "--agent must be")):
            with self.subTest(args[1]):
                code, _, err = call(*base, *args)
                self.assertEqual(code, 2)
                self.assertRegex(err, why)
        for args in ([], ["--agent", "reference:careful", "--team", pair]):        # exactly one of the two
            with self.subTest(args), self.assertRaises(SystemExit) as stop:
                call(*base, *args)
            self.assertEqual(stop.exception.code, 2)
        self.assertFalse((self.root / "none").exists())


class TeamProvider(FakeProvider):
    """The fake provider with one careful policy per desk: a request's model id names the desk, and its tools say in
    which team it sits."""

    def __init__(self, spec):
        super().__init__("openai")
        self.teams = [r.team_tools("0.9", r.desk_roles(c["team"], "0.9"))
                      for c in spec.raw["configurations"].values() if c["team"]]
        self.desks = {role: reference.ReferenceAgent("careful", desk=role) for team in self.teams for role in team}

    def answer(self, body):
        role, offered = body["model"].rpartition("-")[2], [t["function"]["name"] for t in body["tools"]]
        tools = next(team[role] for team in self.teams if [t["name"] for t in team.get(role, [])] == offered)
        self.agent = lambda history, _, config: self.desks[role](history, tools, config)
        return super().answer(body)


class Hosted(HostedCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.path = small_spec(cls.dir.name)

    def setUp(self):
        super().setUp()
        self.srv.close()
        self.spec = S.load_spec(str(self.path))
        self.srv = TeamProvider(self.spec)
        self.profiles = {role: H.parse_profile(self.profile_of(role)) for role in self.srv.desks}

    def profile_of(self, role, **kw):
        return profile_dict("openai", self.srv.tls_url, id=f"p-{role}", model_id=f"fake-{role}", **kw)

    def team(self, budget=100.0, hosted=("maker", "checker", "reconciler"), **kw):
        est = H.estimate_team(self.spec, "careful_team", [1], {x: self.profiles[x] for x in hosted})
        self.worst = max(est["admission_usd"].values())
        return T.TeamAgent({x: H.HostedAgent(self.profiles[x], budget_usd=budget, approve_paid=True,
                                             sleep=lambda s: None, **kw) if x in hosted else "careful"
                            for x in ("maker", "checker", "reconciler")}, est["admission_usd"])

    def play(self, agent):
        return R.run(self.spec, "careful_team", self.root / "runs", agent=agent, seeds=[1])

    def verified(self, bundle):
        record = V.verify(bundle, self.spec)
        self.assertEqual(record["verdict"], "verified", record["problems"][:2])

    def test_every_charge_token_and_transcript_belongs_to_a_desk(self):
        for n, x in enumerate(self.profiles, 1):
            self.profiles[x] = H.parse_profile(self.profile_of(x, max_output_tokens=1000 + n, seed=n, temperature=n / 10))
        pilot = self.root / "pilot.jsonl"
        out = self.play(self.team(pilot_ledger=pilot, pilot_budget_usd=100.0))
        self.assertEqual((out.stop_reason, out.episodes_recorded), ("completed", 4))
        self.verified(out.run_dir)
        self.assertEqual({(q["json"]["model"], q["json"]["max_tokens"], q["json"]["seed"], q["json"]["temperature"])
                          for q in self.srv.requests},                     # every desk's own settings are sent
                         {(p.model_id, p.max_output_tokens, p.seed, p.temperature) for p in self.profiles.values()})
        # every desk charges the shared pilot ledger what it charges the run
        self.assertEqual(*(sorted((e["op"], e["id"], e["usd"], e.get("role")) for e in ledger_entries(ledger))
                           for ledger in (out.run_dir / "spend.jsonl", pilot)))
        agent = self.manifest(out.run_dir)["agent"]
        self.assertEqual((agent["hosting"], agent["configuration"], agent["budget"]["run_usd"]), ("api", "three_desk", 100.0))
        self.assertEqual({x: m["model_id"] for x, m in agent["members"].items()},
                         {x: f"fake-{x}" for x in ("maker", "checker", "reconciler")})

        spent, requests = defaultdict(dict), defaultdict(set)
        for e in ledger_entries(out.run_dir / "spend.jsonl"):
            if e["op"] == "reserve":
                requests[e["role"]].add(e["id"])
                self.assertEqual(e["model_id"], f"fake-{e['role']}")
            spent[e["id"]][e["op"]] = e["usd"]
        self.assertEqual(sum(map(len, requests.values())), len(self.srv.requests))
        by_desk = {x: math.fsum(spent[i]["settle"] for i in ids) for x, ids in requests.items()}
        self.assertEqual(set(by_desk), {"maker", "checker", "reconciler"})
        self.assertAlmostEqual(math.fsum(by_desk.values()), self.ledger_total(out.run_dir), places=9)

        turns = defaultdict(int)
        for e in episodes(out.run_dir):
            ex = e["execution"]
            for key, total in ex["usage"].items():
                if isinstance(total, (int, float)):
                    self.assertEqual(sum(x["usage"][key] for x in ex["roles"].values() if x["model_turns"]), total, key)
            for x, desk in ex["roles"].items():
                turns[x] += desk["model_turns"]
        self.assertEqual(dict(turns), {x: len(ids) for x, ids in requests.items()})     # one request per turn

        names = {p.name for p in (out.run_dir / "transcripts").iterdir()}
        self.assertTrue({"00000-maker.jsonl.gz", "00000-checker.jsonl.gz"} <= names)
        self.assertEqual(names, {f"{e['finbench']['index']:05d}-{x}.jsonl.gz" for e in episodes(out.run_dir)
                                 for x, desk in e["execution"]["roles"].items() if desk["model_turns"]})

    def test_an_outside_teams_ledger_holds_the_requests_of_its_paid_desks(self):
        """A desk that nobody wakes sends nothing, so a whole ledger can hold fewer requests than there are episodes."""
        bundle = self.play(self.team(hosted=("reconciler",))).run_dir
        record, ledger = P.build_record(bundle, self.spec)[0], (bundle / "spend.jsonl").read_bytes()
        SUB._refuse_a_cut_ledger(bundle, {**record, "counts": {"valid": 10 ** 6}})       # their number does not matter
        (bundle / "spend.jsonl").write_bytes(b"".join(ledger.splitlines(keepends=True)[2:]))
        with self.assertRaisesRegex(SUB.SubmissionRefused, "fewer requests than the episodes hold replies"):
            SUB._refuse_a_cut_ledger(bundle, record)

    def test_the_cap_per_episode_is_the_teams(self):
        free = self.play(self.team())
        # the most each desk, and the team ("all"), had committed in an episode when a request was reserved
        settled, peak, slots = defaultdict(float), defaultdict(float), {}
        for e in ledger_entries(free.run_dir / "spend.jsonl"):
            if e["op"] == "reserve":
                slots[e["id"]] = [(e["cell_index"], e["role"]), (e["cell_index"], "all")]
                for who in slots[e["id"]]:
                    peak[who] = max(peak[who], settled[who] + e["usd"])
            else:
                for who in slots[e["id"]]:
                    settled[who] += e["usd"]
        cell = max((c for c, who in peak if who == "all"), key=lambda c: peak[c, "all"])
        alone = max(usd for (c, who), usd in peak.items() if c == cell and who != "all")
        self.assertGreater(peak[cell, "all"], alone * 1.05)
        # no desk reaches this cap by itself; the team does
        capped = self.play(self.team(max_usd_per_episode=(alone + peak[cell, "all"]) / 2))
        self.assertEqual(capped.stop_reason, "completed")
        ended = {e["finbench"]["index"]: e["execution"]["termination"] for e in episodes(capped.run_dir)}
        self.assertEqual(ended[cell], "budget_stop")
        self.verified(capped.run_dir)

    def test_a_dead_desk_stops_the_run_while_the_others_answer(self):
        """Each desk counts its own failures: the maker's successes must not hide a checker whose provider is down."""
        answer = self.srv.answer
        self.srv.answer = lambda body: {"error": {"message": "down"}} if body["model"] == "fake-checker" else answer(body)
        out = R.run(self.spec, "careful_team", self.root / "runs", agent=self.team(), seeds=[1, 2])      # 8 cells
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:provider_errors", False))
        asked = [r["json"]["model"] for r in self.srv.requests]
        self.assertEqual(asked.count("fake-checker"), H.MAX_CONSECUTIVE_PROVIDER_ERRORS)
        self.assertIn("fake-maker", asked[asked.index("fake-checker") + 1:])      # it answered between the failures

    def test_a_budget_stop_resumes_only_as_the_same_team(self):
        self.team()
        # the first cell is covered, the next is not
        out = self.play(self.team(budget=self.worst + 0.001, max_usd_per_episode=self.worst))
        self.assertTrue(out.stop_reason.startswith("stopped:budget"), out.stop_reason)
        self.assertIn(out.episodes_recorded, (1, 2, 3))
        for change, why in (({"hosted": ("maker", "checker")}, "same desks"), ({"max_usd_per_episode": 9.0}, "same cap")):
            with self.subTest(why), self.assertRaisesRegex(R.RunRefused, why):
                R.resume(out.run_dir, self.team(**change), spec=self.spec)
        kept, self.profiles["checker"] = self.profiles["checker"], H.parse_profile(self.profile_of("checker", temperature=0.5))
        with self.assertRaisesRegex(R.RunRefused, "checker: the profile's settings differ"):
            R.resume(out.run_dir, self.team(), spec=self.spec)
        self.profiles["checker"] = kept
        cap, team = self.worst, self.team()                          # the flag left out: the recorded cap holds again
        self.assertEqual(R.resume(out.run_dir, team, spec=self.spec).stop_reason, "completed")
        self.assertEqual({x: who.max_usd_per_episode for x, who in team.paid.items()}, dict.fromkeys(team.paid, cap))
        self.verified(out.run_dir)
        self.assertEqual(set(self.manifest(out.run_dir)["resumed"][0]["prices_usd_per_mtok"]),
                         {"maker", "checker", "reconciler"})
        with self.assertRaisesRegex(SUB.SubmissionRefused, "cannot be re-executed"):
            SUB.reexecute(out.run_dir, self.spec, 1)

    def test_members_with_different_limits_are_refused(self):
        one, two = (H.HostedAgent(self.profiles[x], budget_usd=b, approve_paid=True) for x, b in (("maker", 5), ("checker", 6)))
        with self.assertRaisesRegex(T.TeamError, "share one budget"):
            T.TeamAgent({"maker": one, "checker": two})

    # -- through the command line ------------------------------------------------------------------------------
    def args(self, team, *more, **profile):
        file = self.root / "profiles.json"
        file.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": [
            self.profile_of(x, **profile) for x in self.profiles]}), encoding="utf-8")
        return ["run", "--spec", self.path, "--team", team, "--seeds", "1", "--out", self.root / "runs", "--quiet",
                "--profiles", file, *more]

    PAID = "maker=api:p-maker,checker=api:p-checker"

    def test_a_dry_run_estimates_every_desk_and_needs_no_key(self):
        os.environ.pop(KEY_ENV, None)
        code, out, err = call(*self.args(self.PAID, "--dry-run"))
        self.assertEqual(code, 0, err)
        for text in ("maker desk:", "checker desk:", "the team on", "nothing was sent"):
            self.assertIn(text, out)
        self.assertEqual((self.srv.requests, (self.root / "runs").exists()), ([], False))
        est = H.estimate_team(self.spec, "careful_pair", [1], {x: self.profiles[x] for x in ("maker", "checker")})
        for level in ("low", "expected", "high"):
            self.assertAlmostEqual(est["usd"][level], sum(e["usd"][level] for e in est["desks"].values()), places=3)
        self.assertEqual((est["cells"], est["unreplayed_cells"]), (4, 0))

    def test_a_desk_nobody_wakes_is_estimated_apart_from_a_failed_replay(self):
        for sent, unreplayed in (([], 0), (None, 4)):
            est = H.estimate_run(self.spec, "careful_team", [1], self.profiles["reconciler"], desk="reconciler",
                                 replay=lambda cell: {"reconciler": sent})
            self.assertEqual((est["unreplayed_cells"], est["usd"]["expected"] > 0), (unreplayed, sent is None))
            self.assertTrue(all(usd > 0 for usd in est["admission_usd"].values()))

    def test_a_paid_team_needs_approval_and_resumes_after_its_budget(self):
        self.assertEqual(call(*self.args(self.PAID, "--budget-usd", "5"))[0], 2)                # not approved
        self.assertEqual(self.srv.requests, [])
        code, out, err = call(*self.args(self.PAID, "--budget-usd", "0.02", "--approve-paid-run"))
        self.assertEqual(code, 1, err)
        self.assertIn("stopped:budget", out)
        bundle = new_bundle(self.root / "runs")
        code, out, err = call("resume", bundle, "--spec", self.path, "--profiles", self.root / "profiles.json",
                              "--budget-usd", "50", "--approve-paid-run")
        self.assertEqual(code, 0, err + out)
        self.verified(bundle)

    def test_a_local_model_beside_a_scripted_and_a_paid_desk(self):
        url, seen = self.srv.tls_url.replace("https:", "http:"), []
        for team, more in (("maker=local:fake-maker,checker=reference:careful", []),
                           ("maker=local:fake-maker,checker=api:p-checker", ["--budget-usd", "50", "--approve-paid-run"])):
            with self.subTest(team):
                args = self.args(team, "--base-url", url, "--temperature", "0.2", *more, temperature=0.7)
                self.srv.requests.clear()
                if not more:
                    del args[args.index("--profiles"):args.index("--profiles") + 2]
                with mock.patch.object(cli, "capture_server_props", return_value={"available": True, "build_info": "b0"}):
                    code, out, err = call(*args)
                self.assertEqual(code, 0, err + out)
                bundle = new_bundle(self.root / "runs", seen)
                seen.append(bundle)
                self.verified(bundle)
                agent = self.manifest(bundle)["agent"]
                self.assertEqual((agent["members"]["maker"]["kind"], agent["members"]["maker"]["sampling"]["temperature"],
                                  agent.get("hosting")), ("model", 0.2, "api" if more else None))
                sent = {(q["json"]["model"], q["json"]["temperature"]) for q in self.srv.requests if q["json"]}
                self.assertEqual(sent, {("fake-maker", 0.2)} | ({("fake-checker", 0.7)} if more else set()))
                self.assertTrue(all(e["outcome"] == "success" for e in episodes(bundle)))

    def test_a_stopped_team_with_a_local_model_resumes_on_the_same_server(self):
        url, server = self.srv.tls_url.replace("https:", "http:"), {"available": True, "build_info": "b0"}
        out = R.run(self.spec, "careful_pair", self.root / "runs", seeds=[1], agent=T.TeamAgent(
            {"maker": R.ModelAgent("fake-maker", url, server=server), "checker": "careful"}))
        (out.run_dir / "summary.json").unlink()
        first = (out.run_dir / "episodes.jsonl").read_bytes().splitlines(keepends=True)[0]
        (out.run_dir / "episodes.jsonl").write_bytes(first)
        args = ("resume", out.run_dir, "--spec", self.path, "--base-url", url)
        with mock.patch.object(R, "local_server", return_value={**server, "build_info": "b1"}):
            code, _, err = call(*args)
        self.assertEqual(code, 2)
        self.assertIn("not the one the run recorded", err)
        with mock.patch.object(R, "local_server", return_value=server):
            code, _, err = call(*args)
        self.assertEqual(code, 0, err)
        self.verified(out.run_dir)


if __name__ == "__main__":
    unittest.main()
