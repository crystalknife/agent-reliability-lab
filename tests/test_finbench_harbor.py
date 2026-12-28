"""FinRel inside Harbor (P4), without containers: the task folders, the bank that waits, and the verifier's judgement. The bank is
started as a program of its own, the generated `solution/solve.py` plays against it, and its record is judged."""

import contextlib
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from minilab.finbench import __main__ as cli
from minilab.finbench import agent_door as D
from minilab.finbench import harbor as H
from minilab.finbench import local_page as L
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S

SRC = str(Path(__file__).resolve().parents[1] / "src")
# a lost reply, and an interrupt that arrives in the middle of the work
SOME = ["FR8-F1-PAY-01@1", "FR8-L3-INT-K16-01@1"]


def without_model(episode):
    out = P.normalised_episode(episode)
    out.pop("model"), out.pop("finbench", None)
    out["execution"].pop("temperature"), out["execution"].pop("sampling")
    return json.dumps(out, sort_keys=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.spec = S.load_spec("finrel-0.8-dev")
        cls.wheel = cls.root / "finrel-9.9.9-py3-none-any.whl"
        cls.wheel.write_bytes(b"not a real wheel")
        cls.tasks = H.generate("finrel-0.8-dev", cls.root / "tasks", templates=SOME, seeds=[1], wheel=cls.wheel)

    def bank(self, template, world, *extra):
        """A bank process for one episode -> (its address, its folder)."""
        out, port = Path(tempfile.mkdtemp(dir=self.root)), free_port()
        env = {**os.environ, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"}
        process = subprocess.Popen([sys.executable, "-m", "minilab.finbench", "bank", "--suite", "finrel-0.8-dev",
                                    "--template", template, "--seed", "1", "--world", world, "--out", str(out),
                                    "--port", str(port), *extra], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertIn(b"waiting on", process.stdout.readline())
        return f"http://127.0.0.1:{port}/finrel", out

    def done(self, out):
        until = time.monotonic() + 30
        while not (out / "done").exists():
            self.assertLess(time.monotonic(), until, "the bank never finished")
            time.sleep(0.05)

    def post(self, url, call, **headers):
        request = urllib.request.Request(url, json.dumps(call).encode(), headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=30) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.load(e)


def scripted_run(spec, out, templates):
    """A normal `run` of the scripted `careful` agent on some templates (a reference run can only take all of them)."""
    agent = R.ModelAgent("x", "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent("careful"))
    return R.run(spec, "careful", out, agent=agent, seeds=[1], templates=templates).run_dir


class TheSameVerdict(Case):
    def test_the_generated_task_gives_the_verdict_and_the_record_of_the_normal_run(self):
        bundle = scripted_run(self.spec, self.root / "runs", SOME)
        direct = {(x["finbench"]["template_id"], x["finbench"]["world"]): x
                  for x in R.read_persisted(bundle / "episodes.jsonl")[0]}
        worlds = set()
        for folder in self.tasks:
            meta = dict(line.split(" = ", 1) for line in (folder / "task.toml").read_text("utf-8").splitlines()
                        if line.startswith(("template_id", "world")))
            template, world = json.loads(meta["template_id"]), json.loads(meta["world"])
            worlds.add(world)
            url, out = self.bank(template, world)
            subprocess.run([sys.executable, str(folder / "solution" / "solve.py")], check=True, capture_output=True,
                           env={**os.environ, "FINREL_URL": url})
            self.done(out)
            reward, details = H.judge("finrel-0.8-dev", template, 1, world, out / "episode.json")
            record = json.loads((out / "episode.json").read_text("utf-8"))
            self.assertEqual(without_model(record), without_model(direct[template, world]), folder.name)
            self.assertEqual(reward, {"reward": 1.0, "grader_success": 1.0}, folder.name)
            self.assertEqual(details["disagreements"], [])
        self.assertGreater(len(worlds), 1)                       # with and without a fault

    def test_an_agent_that_stops_without_a_report_is_judged_as_the_run_judges_it(self):
        url, out = self.bank("FR8-F1-PAY-01@1", "none")
        self.assertEqual(self.post(url, {"tool": "get_account", "arguments": {}})[0], 200)
        # from a container the bank has another name; a web page is still refused
        self.assertEqual(self.post(url, {"tool": "get_account"}, Origin="https://example.com")[0], 403)
        self.assertEqual(self.post(url.replace("/finrel", "/other"), {"tool": "get_account"})[0], 404)
        (out / "end").touch()                                    # the runner of the containers says the agent has stopped
        self.done(out)
        reward, details = H.judge("finrel-0.8-dev", "FR8-F1-PAY-01@1", 1, "none", out / "episode.json")
        self.assertEqual((reward["reward"], reward["grader_success"]), (0.0, 0.0))
        code, late = self.post(url, {"tool": "get_account", "arguments": {}})
        self.assertEqual((code, late), (409, {"error": D.OVER}))

    def test_an_agent_that_never_calls_leaves_no_record_and_is_not_scored(self):
        _, out = self.bank("FR8-F1-PAY-01@1", "none")
        (out / "end").touch()
        self.done(out)
        self.assertFalse((out / "episode.json").exists())
        with self.assertRaisesRegex(R.RunRefused, "not scored"):
            H.judge("finrel-0.8-dev", "FR8-F1-PAY-01@1", 1, "none", out / "episode.json")
        with contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["harbor-judge", "--suite", "finrel-0.8-dev", "--template", "FR8-F1-PAY-01@1", "--seed", "1",
                             "--world", "none", "--record", str(out / "episode.json"), "--logs", str(out / "logs")])
        self.assertEqual(code, 2)
        self.assertFalse((out / "logs").exists())

    def test_a_record_that_was_changed_or_is_of_another_episode_is_not_scored(self):
        url, out = self.bank("FR8-F1-PAY-01@1", "none")
        subprocess.run([sys.executable, str(self.solve_of("FR8-F1-PAY-01@1", "none"))], check=True, capture_output=True,
                       env={**os.environ, "FINREL_URL": url})
        self.done(out)
        record = json.loads((out / "episode.json").read_text("utf-8"))
        record["outcome"] = "something else"
        (out / "changed.json").write_text(json.dumps(record), "utf-8")
        for template, path in (("FR8-F1-PAY-01@1", out / "changed.json"), ("FR8-F3-HELD-01@1", out / "episode.json")):
            with self.assertRaisesRegex(R.RunRefused, "does not verify"):
                H.judge("finrel-0.8-dev", template, 1, "none", path)

    def solve_of(self, template, world):
        folder, = (f for f in self.tasks if {f'template_id = "{template}"', f'world = "{world}"'} <= set((f / "task.toml").read_text("utf-8").splitlines()))
        return folder / "solution" / "solve.py"


class TheTaskFolders(Case):
    def files(self, root):
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*")) if p.is_file()}

    def test_the_same_command_gives_the_same_bytes_and_a_used_folder_is_refused(self):
        H.generate("finrel-0.8-dev", self.root / "again", templates=SOME, seeds=[1], wheel=self.wheel)
        self.assertEqual(self.files(self.root / "tasks"), self.files(self.root / "again"))
        self.assertNotIn(b"\r", b"".join(p.read_bytes() for p in (self.root / "again").rglob("*.sh")))
        with self.assertRaisesRegex(R.RunRefused, "not empty"):
            H.generate("finrel-0.8-dev", self.root / "again", wheel=self.wheel)

    def test_the_agent_container_gets_nothing_of_finrel_and_the_instruction_no_answer(self):
        for folder in self.tasks:
            self.assertEqual((folder / "environment" / "Dockerfile").read_text("utf-8"), f"FROM {H.IMAGE}\nWORKDIR /app\n")
            self.assertEqual(sorted(p.name for p in (folder / "environment").iterdir()),
                             ["Dockerfile", "bank", "docker-compose.yaml"])
            instruction = (folder / "instruction.md").read_text("utf-8")
            self.assertIn("The bank's rules", instruction)
            self.assertIn(H.URL + "/mcp", instruction)
            world, = (line[9:-1] for line in (folder / "task.toml").read_text("utf-8").splitlines() if line.startswith("world = "))
            self.assertNotIn(world.split("@")[0] + "@", instruction)
            self.assertNotIn(world.split("@")[0], folder.name)          # the containers are named after it
        self.assertEqual(len({f.name for f in self.tasks}), len(self.tasks))

    def test_a_suite_file_or_an_unknown_episode_is_refused(self):
        with self.assertRaisesRegex(R.RunRefused, "installed package"):
            H.generate("mine.json", self.root / "no", wheel=self.wheel)
        with self.assertRaisesRegex(R.RunRefused, "no episode"):
            H.serve("finrel-0.8-dev", "FR8-F1-PAY-01@1", 1, "nowhere", self.root / "no")


class TheNetwork(unittest.TestCase):
    def test_only_this_machine_unless_a_closed_network_is_asked_for(self):
        with self.assertRaisesRegex(ValueError, "refusing to bind"):
            D._Server(None, host="0.0.0.0")
        with contextlib.closing(D._Server(None, host="0.0.0.0", closed_network=True).socket):
            pass
        self.assertEqual(cli.build_parser().parse_args(
            "bank --suite s --template t --seed 1 --world w --out o".split()).bind, L.BIND)


class TheFloors(Case):
    def test_they_pass_little_and_the_report_shows_them_without_changing_the_record(self):
        cells = [c for c in self.spec.cells("careful") if c.seed == 1 and c.template_id in SOME + ["FR8-F3-HELD-01@1"]]
        rates = R.floors(self.spec, cells)
        self.assertEqual(set(rates), set(reference.FLOORS))
        self.assertEqual(rates["does_nothing"], 0.0)
        self.assertGreater(rates["escalates_everything"], 0.0)      # where the only right thing is to ask a person
        self.assertFalse(set(reference.FLOORS) & set(reference.POLICIES))
        bundle = scripted_run(self.spec, self.root / "floors", SOME)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["report", str(bundle)]), 0)
        self.assertNotIn("floors on the same", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["report", str(bundle), "--floors"]), 0)
        self.assertIn("floors on the same episodes", out.getvalue())
        self.assertNotIn(b"does_nothing", (bundle / "record.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
