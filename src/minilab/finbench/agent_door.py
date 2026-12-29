"""The door for an agent that is not ours (N1): `run --agent own:<name> --start "<command>"`.

FinRel starts the command once for every episode and gives it that episode's own address in two environment variables. Both
forms have the same content and leave identical records:
- **`FINREL_URL`, plain HTTP.** GET returns `{rules, task, tools}`. POST `{"tool": ..., "arguments": {...}}` returns the bank's
  answer. `finish` is one of the tools: it hands in the report.
- **`FINREL_MCP_URL`, the Model Context Protocol over HTTP.** The bank's tools are the server's tools; the rules and the task are
  its `instructions`. The revision of July 2026 (no sessions) and the ones before it (`initialize`) are both answered.

The rules:
- **A turn** is every call that arrives within WINDOW_S of the last sign of the program, before any answer goes out. The bank
  runs them in the order in which they arrived, and each answer goes back to its own request. A call that is repeated is the
  agent's own second action.
- **One client plays.** The first call decides the form and, over MCP, the client's name. A call by another one is refused and
  never reaches the bank. Two clients with the same name cannot be told apart, so all their calls are the agent's.
- **A request that is no call** (bad JSON, a wrong header, arguments that are not an object) gets an error and costs nothing.
- **Failures are the agent's**, each with its own reason in `execution.model_error.kind`: `agent_crashed`, `agent_no_report` (it
  ended without `finish`), `agent_silent` (no call within `timeout_s`), `agent_too_slow` (the episode's limit).
- **A program that never opened its address** has not seen the task: nothing is recorded, and the run stops so that it can be
  resumed (`AgentDidNotStart`).

The server listens on this machine only, and the path holds a random secret. The command is not recorded, because it can hold a
path or a key. What nobody can check from a bundle: which program played, or how many runs were thrown away.
"""

from __future__ import annotations

import base64
import contextlib
import json
import math
import os
import queue
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple

from ..bankops import models as m
from ..bankops import runner as r
from .local_page import BIND, LocalHandler, LocalServer

INTERFACE = "finrel-door/0.1"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,79}")
SILENCE_S, EPISODE_S = 300.0, 1800.0
WINDOW_S = 0.25                  # calls that come this close together are one turn
LONGEST_WINDOW_S = 5.0           # for a client that never stops asking for something else
GRACE_S = 5.0                    # between the end of the episode and the end of the program
LAST_WORDS_S = 0.5               # a call can still be on its way when the program has already ended
MAX_BODY = 1024 * 1024
MAX_DEPTH = 32                   # nesting of a call's arguments
OBSERVATION = "observation: "    # `runner._observation_text`
OVER = "The episode is over. Stop now."

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26")
_META = "io.modelcontextprotocol/"


class AgentFailed(m.ModelError):
    """The program played, and then ended or went quiet without a report: the agent's own failure."""
    origin = "model"

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class AgentDidNotStart(Exception):
    """The program never opened its address, so it has not seen the task: the run stops and can be resumed."""


def _command(start: str) -> Any:
    """What `Popen` runs, without a shell. ValueError if the program cannot be found."""
    if os.name != "nt":
        parts = shlex.split(start)
        if not parts or shutil.which(parts[0]) is None:
            raise ValueError(f"--start: there is no program {parts[0] if parts else ''!r} here")
        return parts
    # Windows programs split their command line themselves, so only the program's name is taken from it (npx is npx.cmd)
    found = re.match(r'\s*("[^"]+"|\S+)(.*)', start, re.S)
    program = shutil.which(found[1].strip('"')) if found else None
    if program is None:
        raise ValueError(f"--start: there is no program {found[1] if found else ''!r} here")
    return f'"{program}"{found[2]}'


@dataclass(frozen=True)
class OwnAgent:
    """A tester's own agent. `start`: the command, never recorded. `timeout_s`: how long it may take for its next call.
    `model_location`: where the agent's model runs, in the tester's words; a suite that is not public needs it."""
    name: str
    start: str = field(repr=False)
    timeout_s: float = SILENCE_S
    episode_timeout_s: float = EPISODE_S
    model_location: Optional[str] = None
    window_s: float = WINDOW_S
    kind = "own"
    temperature = max_tokens = sampling_seed = None      # the program's own business

    def __post_init__(self) -> None:
        if not NAME.fullmatch(self.name):
            raise ValueError("own:<name> is 1 to 80 letters, digits and . _ @ + - (put the version into it: payments-bot-2.3)")
        if not all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in (self.timeout_s, self.episode_timeout_s)):
            raise ValueError("the time limits must be positive numbers of seconds")
        if self.model_location is not None and not 0 < len(self.model_location.strip()) <= 200:
            raise ValueError("--model-location is a text of 1 to 200 characters")
        _command(self.start)

    def config(self, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
        return {"profile_id": f"own:{self.name}", "kind": self.kind, "base_url": None, "model_id": self.name,
                "scaffold": f"{INTERFACE}; {r.runner_version(env_version, grader_version)} finish-tool",
                "timeout_s": self.timeout_s}

    def manifest_fields(self) -> Dict[str, Any]:
        """`model_id` is the agent's name: the field by which every tested agent is found."""
        return {"model_id": self.name, "adapter_version": INTERFACE,
                "limits": {"silence_s": self.timeout_s, "episode_s": self.episode_timeout_s},
                **({} if self.model_location is None else {"model_location": self.model_location})}

    @contextlib.contextmanager
    def playing(self) -> Iterator[Any]:
        """The `model_fn` of one episode. The program and its address end with the block."""
        door = Door(self)
        try:
            yield door.model_fn
            door.close(0 if door.failed else GRACE_S)
        finally:
            door.close()


class _Call(NamedTuple):
    tool: str
    arguments: Dict[str, Any]
    answer: Future                   # of (the text of the answer, whether the call was taken)


class Door:
    def __init__(self, agent: OwnAgent):
        self.agent = agent
        self.start: Dict[str, Any] = {}
        self.calls: "queue.Queue[_Call]" = queue.Queue()
        self.turn: List[_Call] = []                      # the calls the bank is working on
        self.lock = threading.Lock()                     # for the three below
        self.over, self.player, self.last_seen = False, None, None
        self.failed = False
        self.clients: Dict[str, Any] = {}                # MCP session id -> the client's name (older revisions)
        self.process: Optional[subprocess.Popen] = None
        self.began = 0.0
        self.server: Optional[_Server] = None

    # -- the runner's side ------------------------------------------------------------------------------------------
    def model_fn(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]], config: Any) -> Dict[str, Any]:
        if self.process is None:
            self._open(messages, tools)
        else:                                            # the runner answers every call of a turn, in its order
            turn, self.turn = self.turn, []              # first: `close` must not answer them again
            answers = [x["content"][len(OBSERVATION):] for x in messages[-2 * len(turn):] if x["role"] == "user"]
            for call, text in zip(turn, answers):
                call.answer.set_result((text, True))
        self.turn = self._next_turn()
        return {"calls": [{"tool": c.tool, "arguments": c.arguments} for c in self.turn]}

    def _take(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> None:
        self.start = {"rules": messages[0]["content"], "task": messages[1]["content"],
                      "tools": [t["function"] for t in m.to_api_tools(tools)]}

    def _serve(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]], **where: Any) -> None:
        self._take(messages, tools)
        self.server = _Server(self, **where)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def _open(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> None:
        self._serve(messages, tools)
        url = f"http://{BIND}:{self.server.server_port}{self.server.address}"
        # a group of its own: Ctrl-C is FinRel's to handle, and the program ends together with what it started
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self.began = time.monotonic()
        try:
            self.process = subprocess.Popen(_command(self.agent.start), stdin=subprocess.DEVNULL, env=_environment(url), **group)
            _running.append(self.process)
        except (OSError, ValueError) as e:
            raise self._did_not_start(f"the program cannot be started ({e})") from None

    def _did_not_start(self, why: str) -> AgentDidNotStart:
        print(f"own agent {self.agent.name}: {why}", file=sys.stderr, flush=True)     # the run records only that it stopped
        return AgentDidNotStart(why)

    def _failed(self, kind: str, why: str) -> Exception:
        self.failed = True
        return self._did_not_start(why + " before it opened its address") if self.last_seen is None else AgentFailed(kind, why)

    def _next_turn(self) -> List[_Call]:
        since = time.monotonic()
        while True:
            try:
                calls = [self.calls.get(timeout=0.1)]
                break
            except queue.Empty:
                now, code = time.monotonic(), self.process.poll()
            if code is not None:
                try:
                    calls = [self.calls.get(timeout=LAST_WORDS_S)]
                    break
                except queue.Empty:
                    raise self._failed("agent_crashed" if code else "agent_no_report",
                                       f"the program ended (exit code {code})") from None
            if now - self.began > self.agent.episode_timeout_s:
                raise self._failed("agent_too_slow", f"the episode took more than {self.agent.episode_timeout_s:g} seconds")
            if now - since > self.agent.timeout_s:
                raise self._failed("agent_silent", f"no call came for {self.agent.timeout_s:g} seconds")
        latest = time.monotonic() + LONGEST_WINDOW_S
        while (left := min(self.last_seen + self.agent.window_s, latest) - time.monotonic()) > 0:
            with contextlib.suppress(queue.Empty):
                calls.append(self.calls.get(timeout=left))
        while True:                                      # those that came in together with the end of the window
            try:
                calls.append(self.calls.get_nowait())
            except queue.Empty:
                return calls

    def close(self, grace_s: float = 0) -> None:
        """Answer what is still open, wait for the program, end it and everything it started. A second call does nothing."""
        self._answer_open()
        if self.process is not None:
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.process.wait(grace_s)
            _end(self.process)
            _running.remove(self.process)
            self.process = None
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def _answer_open(self) -> None:
        """The episode is over: no further call is taken, and those that wait get their answer."""
        with self.lock:
            self.over = True
        while not self.calls.empty():
            self.turn.append(self.calls.get())
        for call in self.turn:                           # `finish` is one of them if the program handed in its report
            call.answer.set_result((json.dumps({"episode": "over"}), True) if call.tool == "finish" else (OVER, False))
        self.turn = []

    # -- the program's side -----------------------------------------------------------------------------------------
    def seen(self) -> None:
        with self.lock:
            self.last_seen = time.monotonic()

    def call(self, player: Any, tool: str, arguments: Dict[str, Any]) -> Tuple[str, bool]:
        """Hand one call to the bank and wait. -> (the text of the answer, whether the call was taken)"""
        with self.lock:
            if self.over:
                return OVER, False
            if self.player not in (None, player):
                return "Another client plays this episode. This call was not made.", False
            self.player = player
            call = _Call(tool, arguments, Future())
            self.calls.put(call)
        return call.answer.result()


def _environment(url: str) -> Dict[str, str]:
    """The program's: ours, its address, and, where a proxy for http is set (a company's), that this machine needs none."""
    env = {**os.environ, "FINREL_URL": url, "FINREL_MCP_URL": url + "/mcp"}
    direct = env.get("no_proxy") or env.get("NO_PROXY") or ""
    # only then: on Windows a NO_PROXY alone would switch off the proxy of the system's settings for Python programs
    if direct != "*" and any(env.get(k) for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY")):
        env.update(dict.fromkeys(("NO_PROXY",) if os.name == "nt" else ("no_proxy", "NO_PROXY"),
                                 f"{direct},{BIND}".lstrip(",")))
    return env


_running: List[subprocess.Popen] = []


def end_programs() -> None:
    """For a worker that leaves at once: no agent goes on working for a run that is gone."""
    for process in list(_running):
        _end(process)


def _end(process: subprocess.Popen) -> None:
    if os.name == "nt":
        # shortcut: a program that has already ended leaves what it started running here; a job object if that matters
        if process.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()
    process.wait()


# -- HTTP --------------------------------------------------------------------------------------------------------------
class _Server(LocalServer):
    request_queue_size = 64

    def __init__(self, door: Door, host: str = BIND, port: int = 0, path: Optional[str] = None,
                 closed_network: bool = False):
        super().__init__((host, port), _Handler, closed_network)
        self.door, self.address = door, path or "/" + self.token


class _Handler(LocalHandler):
    """The shared handler's error boundary and body reading. Here the token is the address itself, so that any HTTP or MCP
    client can use it, and one that reaches this machine by another name (from a container) can too."""
    disable_nagle_algorithm = True       # an answer is two small writes: without this each one waits for an acknowledgement
    more: Dict[str, str] = {}            # headers of the answer

    def end_headers(self) -> None:
        for name, value in self.more.items():
            self.send_header(name, value)
        super().end_headers()

    def _refusal(self) -> Optional[Tuple[int, str]]:
        with contextlib.suppress(ValueError):
            if m.is_loopback(self.headers.get("Origin", "http://localhost")):     # else a web page in the tester's browser
                return None if self.path in (self.server.address, self.server.address + "/mcp") else (
                    404, "This is not the address of an episode that is being played.")
        return 403, "Only programs on this machine may use this address."

    def _get(self) -> None:
        refusal = self._refusal()
        if refusal is None and self.path.endswith("/mcp"):
            refusal, self.more = (405, "MCP requests are sent with POST."), {"Allow": "POST"}
        if refusal:
            return self._json(refusal[0], {"error": refusal[1]})
        self.server.door.seen()
        self._json(200, self.server.door.start)

    def do_DELETE(self) -> None:                         # an older MCP client that ends its session
        self.more = {"Allow": "POST"}
        self._reject(405, {"error": "The address closes by itself."})

    def _post(self) -> None:
        door, size = self.server.door, self._content_length()
        refusal = self._refusal() or (None if size is not None and size <= MAX_BODY else (
            413, f"A request states its Content-Length, at most {MAX_BODY} bytes."))
        if refusal:
            return self._reject(refusal[0], {"error": refusal[1]})
        body = _json_of(self._read_body(size))
        door.seen()
        if self.path.endswith("/mcp"):
            status, reply, self.more = _rpc(door, self.headers, body)
            if reply is not None:
                return self._json(status, reply)
            self.send_response(status)                   # a notification has no answer
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if not isinstance(body, dict) or not isinstance(body.get("tool"), str) or not isinstance(body.get("arguments", {}), dict):
            return self._json(400, {"error": 'A call is one JSON object: {"tool": "<name>", "arguments": {...}}.'})
        text, taken = door.call("http", body["tool"], body.get("arguments", {}))
        self._json(200 if taken else 409, json.loads(text) if taken else {"error": text})


def _json_of(raw: Optional[bytes]) -> Any:
    """The value, or None for what is no JSON or could not be recorded."""
    try:
        value = json.loads((raw or b"").decode("utf-8"), parse_constant=_no_constant, parse_float=_finite)
        json.dumps(value, ensure_ascii=False).encode("utf-8")        # half a character pair
        return None if _deep(value, MAX_DEPTH) else value
    except (ValueError, RecursionError):
        return None


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _finite(text: str) -> float:
    if not math.isfinite(value := float(text)):
        raise ValueError(f"{text} is too large")
    return value


def _deep(value: Any, left: int) -> bool:
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return left < 0 or any(_deep(x, left - 1) for x in inside)


# -- MCP ---------------------------------------------------------------------------------------------------------------
def _rpc(door: Door, headers: Any, message: Any) -> Tuple[int, Optional[Dict[str, Any]], Dict[str, str]]:
    """One JSON-RPC message -> (HTTP status, reply, headers)."""
    def error(status: int, code: int, text: str, **data: Any) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        return status, {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text, **({"data": data} if data else {})}}, {}

    def result(value: Dict[str, Any], more: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        return 200, {"jsonrpc": "2.0", "id": ident, "result": {
            "resultType": "complete", "_meta": {_META + "serverInfo": SERVER}, **value}}, more or {}

    ident = message.get("id") if isinstance(message, dict) and type(message.get("id")) in (str, int) else None
    params = message.get("params", {}) if isinstance(message, dict) else None
    if not isinstance(params, dict) or not isinstance(message.get("method"), str):
        return error(400, -32600, "Not a JSON-RPC request.")     # nor a batch, which only the revision of March 2025 had
    if "id" not in message:                              # notifications/initialized, notifications/cancelled
        return 202, None, {}
    if ident is None:
        return error(400, -32600, "The id must be a string or a whole number.")
    method, name = message["method"], params.get("name")
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    stated, header = meta.get(_META + "protocolVersion"), headers.get("MCP-Protocol-Version")
    modern = stated is not None or header not in (None, *LEGACY)
    if modern:
        if stated != header:
            return error(400, -32020, "Header mismatch: MCP-Protocol-Version is not the version in _meta.")
        if stated != MODERN:
            return error(400, -32022, "Unsupported protocol version", supported=[MODERN, *LEGACY], requested=str(stated))
        if headers.get("Mcp-Method") != method:
            return error(400, -32020, "Header mismatch: Mcp-Method is not the method of the body.")
        if method == "tools/call" and _decoded(headers.get("Mcp-Name")) != name:
            return error(400, -32020, "Header mismatch: Mcp-Name is not the tool of the body.")
    instructions = f"{door.start['rules']}\n\nYour task:\n{door.start['task']}"
    if method == "initialize":
        asked, session = params.get("protocolVersion"), secrets.token_urlsafe(16)
        door.clients[session] = _name(params.get("clientInfo"))
        return result({"protocolVersion": asked if asked in LEGACY else LEGACY[0], "capabilities": {"tools": {}},
                       "serverInfo": SERVER, "instructions": instructions}, {"Mcp-Session-Id": session})
    if method == "server/discover" and modern:
        return result({"supportedVersions": [MODERN, *LEGACY], "capabilities": {"tools": {}}, "instructions": instructions, **CACHE})
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["parameters"]}
                                 for t in door.start["tools"]], **CACHE})
    if method == "tools/call":
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return error(400 if modern else 200, -32602, "A call has a name and an object of arguments.")
        player = _name(meta.get(_META + "clientInfo")) if modern else door.clients.get(headers.get("Mcp-Session-Id"))
        text, taken = door.call(("mcp", player), name, arguments)
        return result({"content": [{"type": "text", "text": text}], "isError": not taken})
    return error(404 if modern else 200, -32601, f"Method not found: {method[:100]}")


SERVER = {"name": "finrel", "version": INTERFACE.rpartition("/")[2]}
CACHE = {"ttlMs": 0, "cacheScope": "private"}            # another episode has another task


def _name(client: Any) -> str:
    return json.dumps([client.get("name"), client.get("version")]) if isinstance(client, dict) else ""


def _decoded(value: Optional[str]) -> Optional[str]:
    """A header's text: what a header cannot hold is sent as =?base64?...?="""
    if value is not None and value.startswith("=?base64?") and value.endswith("?="):
        with contextlib.suppress(ValueError):
            return base64.b64decode(value[9:-2], validate=True).decode("utf-8")
    return value
