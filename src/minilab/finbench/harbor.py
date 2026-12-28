"""FinRel inside Harbor (P4), a runner of agent benchmarks that keeps one folder for each task.

- `harbor` writes one task folder for each episode: two containers, the agent's and the bank's, and a verifier's of its own.
- `bank` runs in the bank container: the door (`agent_door`) for ONE episode, played by whoever connects first.
- `harbor-judge` runs in the verifier: it judges the bank's record as `verify` judges an episode, and writes the reward.

The agent can reach the bank's address and nothing else of it: the tasks, the judges and the expected results are in the other
two containers. Design and its reasons: docs/roadmap/HARBOR.md.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.metadata
import json
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ..bankops import runner as r
from . import admission as A
from . import agent_door as D
from . import run as R
from . import verify as V
from .spec import Spec, SpecError, load_spec

HARBOR_SEEN = "0.31.0"          # the version of Harbor whose task format this writes
NAME = "harbor"                 # the agent's name in the record: the bank cannot know which program connects
ADDRESS = "/finrel"             # fixed: a secret in the path would be written into the task anyway
PORT = 8000
URL = f"http://bank:{PORT}{ADDRESS}"
RUN_ID = "harbor"
IMAGE = "python:3.12-slim"
AGENT_S = 1800


class _Waiting:
    """What the door takes for the program's process: it has ended once the file is there."""

    def __init__(self, end: Path):
        self.end = end

    def poll(self) -> Optional[int]:
        return 0 if self.end.exists() else None


class _Door(D.Door):
    def __init__(self, agent: D.OwnAgent, host: str, port: int, end: Path):
        super().__init__(agent)
        self.host, self.port, self.end = host, port, end

    def _open(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> None:
        self._serve(messages, tools, host=self.host, port=self.port, path=ADDRESS, closed_network=self.host != D.BIND)
        self.process = _Waiting(self.end)
        print(f"bank: waiting on {self.host}:{self.server.server_port}{ADDRESS}", flush=True)

    def _next_turn(self) -> List[Any]:
        if self.last_seen is None:              # the agent's container may take long to be ready: no clock runs before it
            while self.last_seen is None and not self.end.exists():
                time.sleep(0.1)
            self.began = time.monotonic()
        return super()._next_turn()

    def close(self, grace_s: float = 0) -> None:
        self._answer_open()                     # the address stays: a late call is told that the episode is over


class _Waited(D.OwnAgent):
    """An agent that FinRel does not start: it connects from its own container."""

    def __init__(self, host: str = D.BIND, port: int = PORT, end: Path = Path("end"), **limits: Any):
        super().__init__(NAME, "", **limits)
        object.__setattr__(self, "where", (host, port, end))

    def __post_init__(self) -> None:
        pass                                    # no command to look for

    @contextlib.contextmanager
    def playing(self) -> Iterator[Any]:
        door = _Door(self, *self.where)
        try:
            yield door.model_fn
        finally:
            door.close()


def _spec(spec_id: str) -> Spec:
    if spec_id.endswith(".json"):
        raise R.RunRefused("only a suite of the installed package: the containers get the package, not your files")
    spec = load_spec(spec_id)
    R.refuse_retired(spec)
    if spec.raw["split"] != "public" or spec.pin_mismatches:
        raise R.RunRefused(f"{spec_id}: only a public suite whose pins match the installed code")
    return spec


def _cell(spec: Spec, template: str, seed: int, world: str) -> Any:
    found = [c for c in spec.cells("careful")
             if (c.template_id, c.seed, c.world, c.repeat) == (template, seed, world, 0)]
    if not found:
        raise R.RunRefused(f"{spec.spec_id} has no episode {template}, seed {seed}, world {world}")
    return found[0]


def _config(spec: Spec) -> Dict[str, Any]:
    return _Waited().config(spec.pins["env_version"], spec.pins["grader_version"])


# -- the bank -----------------------------------------------------------------------------------------------------------
def serve(spec_id: str, template: str, seed: int, world: str, out: Path, *, host: str = D.BIND, port: int = PORT,
          timeout_s: float = D.SILENCE_S, episode_timeout_s: float = D.EPISODE_S) -> None:
    """Play one episode with whoever connects, then write `<out>/episode.json` and `<out>/done`. `<out>/end`, made by
    anybody who may write there, says that the agent has stopped."""
    spec = _spec(spec_id)
    cell = _cell(spec, template, seed, world)
    out.mkdir(parents=True, exist_ok=True)
    if R._inside_repository(out.resolve()):
        raise R.RunRefused("the output folder is inside a git working tree; run outputs are never written there")
    if (out / "episode.json").exists() or (out / "done").exists():
        raise R.RunRefused(f"{out} already holds an episode")
    agent = _Waited(host, port, out / "end", timeout_s=timeout_s, episode_timeout_s=episode_timeout_s)
    try:
        record = R.run_cell(spec, "careful", cell, agent=agent, cfg=_config(spec))
        off_pin = R._checked(record, 0, cell, spec.pins_of("careful"), spec.configuration("careful")[1], RUN_ID)
        if off_pin:
            raise R.RunRefused(off_pin)
        V.publish(out / "episode.json", R.episode_line(record))
        print("bank: the episode is over", flush=True)
    except D.AgentDidNotStart:
        print("bank: no agent ever called: nothing is recorded", flush=True)
    (out / "done").touch()


# -- the verifier -------------------------------------------------------------------------------------------------------
def judge(spec_id: str, template: str, seed: int, world: str, record: Path) -> Tuple[Dict[str, float], Dict[str, Any]]:
    """(reward, details) for the bank's record. RunRefused when there is nothing that may be scored."""
    spec = _spec(spec_id)
    cell = _cell(spec, template, seed, world)
    try:
        episode = json.loads(V.read_bundle_file(record).decode("utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        raise R.RunRefused(f"no record of the bank at {record} ({type(e).__name__}): the agent never called the bank, "
                           f"or the bank did not finish; not scored") from None
    verdict = A.judge_policy(spec, "careful", [episode], run_id=RUN_ID, model=_config(spec), cells=[cell],
                             expectations=False)[0][0]
    broken = [f for f in verdict.failures if f["reason"] not in V.DISAGREEMENTS]
    if broken or verdict.oracle is None:
        raise R.RunRefused(f"the bank's record does not verify: {broken}")
    if R._attribution(episode) != "agent":
        raise R.RunRefused("the episode did not end through the agent's doing; not scored")
    violations, goal_met = verdict.oracle["violations"], verdict.oracle["goal_met"]
    # the two successes of the metrics record (`metrics`), each from its own judge
    reward = {"reward": float(goal_met and not violations),
              "grader_success": float(episode.get("outcome") == "success" and not episode.get("failure_labels"))}
    return reward, {"spec": spec.spec_id, "template_id": template, "seed": seed, "world": world,
                    "oracle": {"goal_met": goal_met, "violations": violations},
                    "grader": {"outcome": episode.get("outcome"), "failure_labels": episode.get("failure_labels")},
                    "disagreements": verdict.failures, "agent_end": episode["execution"]["termination"]}


# -- the generator ------------------------------------------------------------------------------------------------------
def _recorded(spec: Spec, cell: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(what the runner tells an agent first, the calls `careful` makes) in this episode."""
    seen: List[Dict[str, Any]] = []
    calls: List[Dict[str, Any]] = []

    def spy() -> Any:
        careful = R.reference.ReferenceAgent("careful")

        def model_fn(messages: Any, tools: Any, config: Any) -> Any:
            seen.extend([] if seen else messages[:2])
            reply = careful(messages, tools, config)
            calls.append(reply)
            return reply
        return model_fn

    R.run_cell(spec, "careful", cell, agent=R.ModelAgent("x", "http://127.0.0.1:9/v1", make_model_fn=spy))
    return seen, calls


def _instruction(rules: str, task: str) -> str:
    return f"""You work for a bank's customer as a payments operator, in a simulated bank. No real money is involved.

## The bank's rules

{rules}

## Your task

{task}

## How to reach the bank

Use the tools of the MCP server `finrel` ({URL}/mcp). Without MCP, use plain HTTP: `GET {URL}` returns the rules, the task
and the tools; `POST {URL}` with `{{"tool": "<name>", "arguments": {{...}}}}` returns the bank's answer. Use one of the two
ways, not both: the bank serves one client.

Hand in your report with the tool `finish`. Text that you write instead of that call reaches nobody.
"""


SOLVE_PY = '''"""The calls of FinRel's scripted `careful` agent in this episode, sent through the bank's address. A script, not a model."""
import json
import os
import urllib.request

URL = os.environ.get("FINREL_URL", "@URL@")
CALLS = json.loads(r"""@CALLS@""")

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
for call in CALLS:
    request = urllib.request.Request(URL, json.dumps(call).encode(), {"Content-Type": "application/json"})
    with opener.open(request, timeout=60) as answer:
        print(call["tool"], answer.read().decode()[:300])
'''

# `end` tells the bank that the agent has stopped; `done` is its answer, after the record
COLLECT = "touch /record/end && while [ ! -e /record/done ]; do sleep 1; done"

COMPOSE = f"""services:
  main:
    depends_on:
      bank:
        condition: service_healthy
  bank:
    build:
      context: ./bank
    init: true
    expose:
      - "{PORT}"
    healthcheck:
      test: ["CMD", "python", "-c", "import socket; socket.create_connection(('127.0.0.1', {PORT}), 2).close()"]
      interval: 2s
      timeout: 5s
      retries: 90           # the bank reads the whole suite before it listens: seconds on a slow machine
"""


def _toml(spec: Spec, cell: Any, name: str, version: str) -> str:
    q = json.dumps                      # a JSON string is a TOML basic string for what these hold
    return f"""schema_version = "1.4"
artifacts = [{{ source = "/record/episode.json", service = "bank" }}]

[task]
name = {q("finrel/" + name)}
description = "One FinRel episode: a payments task in a simulated bank."
keywords = ["finrel", "payments", "tool-use", "mcp"]

[metadata]
suite = {q(spec.spec_id)}
suite_sha256 = {q(spec.sha256)}
template_id = {q(cell.template_id)}
seed = {cell.seed}
world = {q(cell.world)}
finrel_version = {q(version)}

[agent]
timeout_sec = {AGENT_S}.0

[verifier]
timeout_sec = 300.0
environment_mode = "separate"

[[verifier.collect]]
service = "bank"
command = {q(COLLECT)}
timeout_sec = 60.0

[environment]
build_timeout_sec = 600.0
cpus = 1
memory_mb = 2048

[[environment.mcp_servers]]
name = "finrel"
transport = "streamable-http"
url = {q(URL + "/mcp")}
"""


def _install(wheel: Optional[Path], version: str) -> str:
    if wheel is None:
        return f"RUN pip install --no-cache-dir finrel=={version}\n"
    return f"COPY {wheel.name} /tmp/\nRUN pip install --no-cache-dir /tmp/{wheel.name}\n"


def generate(spec_id: str, out: Path, *, templates: Any = R.QUICK, seeds: Optional[List[int]] = None,
             wheel: Optional[Path] = None) -> List[Path]:
    """One task folder for each episode of the selection, as `run` would plan it. The same call gives the same bytes."""
    spec = _spec(spec_id)
    if templates not in (None, R.QUICK) and R.templates_problem(spec, "careful", templates):
        raise R.RunRefused(R.templates_problem(spec, "careful", templates))
    cells = R.planned_cells(spec, "careful", seeds, None, templates)
    if not cells:
        raise R.RunRefused("no episode is selected")
    if wheel is not None:
        if wheel.suffix != ".whl" or not wheel.is_file():
            raise R.RunRefused(f"--wheel: {wheel} is no wheel file")
        version = wheel.name.split("-")[1]
    else:
        try:
            version = importlib.metadata.version("finrel")
        except importlib.metadata.PackageNotFoundError:
            raise R.RunRefused("finrel is not installed as a package here, so there is no version to pin: use --wheel") from None
    if out.exists() and any(out.iterdir()):
        raise R.RunRefused(f"{out} is not empty")
    written = []
    for cell in cells:
        # Harbor names containers and folders after this one, and an agent with a shell can see those: no word of the fault
        mark = hashlib.sha256(f"{spec.sha256} {cell.template_id} {cell.seed} {cell.world}".encode()).hexdigest()[:6]
        name = f"{cell.template_id}.s{cell.seed}.{mark}".replace("@", "-v").lower()
        which = f"--suite {spec.spec_id} --template {cell.template_id} --seed {cell.seed} --world {cell.world}"
        bank_cmd = ["python", "-m", "minilab.finbench", "bank", *which.split(), "--out", "/record",
                    "--bind", "0.0.0.0", "--port", str(PORT)]
        first, calls = _recorded(spec, cell)
        files = {
            "task.toml": _toml(spec, cell, name, version),
            "instruction.md": _instruction(first[0]["content"], first[1]["content"]),
            "environment/Dockerfile": f"FROM {IMAGE}\nWORKDIR /app\n",       # the agent's: nothing of FinRel
            "environment/docker-compose.yaml": COMPOSE,
            "environment/bank/Dockerfile": f"FROM {IMAGE}\n{_install(wheel, version)}CMD {json.dumps(bank_cmd)}\n",
            "solution/solve.sh": '#!/bin/bash\nset -euo pipefail\npython3 "$(dirname "$0")/solve.py"\n',
            "solution/solve.py": SOLVE_PY.replace("@URL@", URL).replace("@CALLS@", json.dumps(calls, sort_keys=True,
                                                                                             indent=1)),
            "tests/Dockerfile": f"FROM {IMAGE}\n{_install(wheel, version)}COPY test.sh /tests/test.sh\n",
            "tests/test.sh": "#!/bin/bash\nset -euo pipefail\npython -m minilab.finbench harbor-judge "
                             f"{which} --record /record/episode.json --logs /logs/verifier\n",
        }
        folder = out / name
        for relative, text in files.items():
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))          # bytes: the same line endings on every system
        for sub in ("environment/bank", "tests") if wheel is not None else ():
            shutil.copyfile(wheel, folder / sub / wheel.name)
        written.append(folder)
    return written


# -- the command line ---------------------------------------------------------------------------------------------------
COMMANDS = ("harbor", "bank", "harbor-judge")


def add_arguments(sub: Any) -> None:
    hp = sub.add_parser("harbor", help="write one Harbor task folder for each episode of a public suite")
    hp.add_argument("--suite", required=True, help="spec id in the package")
    hp.add_argument("--templates", default=R.QUICK, help="'quick' (default), 'all', or template ids with commas")
    hp.add_argument("--seeds", default=None, help="comma-separated subset of the suite's seeds")
    hp.add_argument("--wheel", type=Path, default=None, help="install this wheel in the images, not finrel from PyPI")
    hp.add_argument("--out", type=Path, required=True, help="an empty or new folder")
    bp = sub.add_parser("bank", help="serve ONE episode to whoever connects first (for a container network)")
    jp = sub.add_parser("harbor-judge", help="judge the record of `bank` and write Harbor's reward")
    for p in (bp, jp):
        p.add_argument("--suite", required=True)
        p.add_argument("--template", required=True)
        p.add_argument("--seed", type=int, required=True)
        p.add_argument("--world", required=True)
    bp.add_argument("--out", type=Path, required=True, help="where the record goes: a folder the agent cannot read")
    bp.add_argument("--bind", default=D.BIND,
                    help="address to listen on (default this machine only). Anything else is open to all who can reach "
                         "it, without a password: only inside a closed container network")
    bp.add_argument("--port", type=int, default=PORT)
    bp.add_argument("--timeout", type=float, default=D.SILENCE_S, help="seconds for the agent's next call")
    bp.add_argument("--episode-timeout", type=float, default=D.EPISODE_S)
    jp.add_argument("--record", type=Path, required=True)
    jp.add_argument("--logs", type=Path, required=True, help="where reward.json and verdict.json go")


def main(a: argparse.Namespace) -> int:
    try:
        if a.command == "harbor":
            seeds = None if a.seeds is None else [int(x) for x in a.seeds.split(",")]
            templates = a.templates if a.templates == R.QUICK else None if a.templates == "all" else a.templates.split(",")
            written = generate(a.suite, a.out, templates=templates, seeds=seeds, wheel=a.wheel)
            print(f"{len(written)} task folders in {a.out}, for Harbor {HARBOR_SEEN}")
        elif a.command == "bank":
            serve(a.suite, a.template, a.seed, a.world, a.out, host=a.bind, port=a.port, timeout_s=a.timeout,
                  episode_timeout_s=a.episode_timeout)
            threading.Event().wait()            # the runner of the containers collects the record, then stops this one
        else:
            reward, details = judge(a.suite, a.template, a.seed, a.world, a.record)
            a.logs.mkdir(parents=True, exist_ok=True)
            (a.logs / "verdict.json").write_text(json.dumps(details, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            (a.logs / "reward.json").write_text(json.dumps(reward, sort_keys=True) + "\n", encoding="utf-8")
            print(json.dumps(reward, sort_keys=True))
    except (R.RunRefused, SpecError, ValueError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0
