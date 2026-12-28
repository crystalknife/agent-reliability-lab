"""A tester's own agent, as the tests start it: `python own_player.py <http|mcp|mcp-2025> <what>`.

<what> is a reference policy, played over the address in the environment, or a way to misbehave (`MISBEHAVE`). It uses
nothing of the harness but the scripted policy, so what it can do, any program can."""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

URL, MCP = os.environ.get("FINREL_URL"), os.environ.get("FINREL_MCP_URL")
VERSION = "2026-07-28"


def http(url, body=None, headers=None):
    """-> (status, decoded JSON or None, response headers)"""
    request = urllib.request.Request(url, None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                                      **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            data, status, got = reply.read(), reply.status, reply.headers
    except urllib.error.HTTPError as e:
        with e:
            data, status, got = e.read(), e.code, e.headers
    return status, json.loads(data) if data else None, got


def modern(method, params=None, **changed):
    """One MCP request of the revision of July 2026."""
    params = {**(params or {}), "_meta": {"io.modelcontextprotocol/protocolVersion": VERSION,
                                          "io.modelcontextprotocol/clientCapabilities": {},
                                          "io.modelcontextprotocol/clientInfo": {"name": "own-player", "version": "1"}}}
    headers = {"MCP-Protocol-Version": VERSION, "Mcp-Method": method,
               **({"Mcp-Name": params["name"]} if "name" in params else {}), **changed}
    return http(MCP, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers)


class Session:
    """The same through the older revision, which starts with `initialize`."""

    def __init__(self, name="own-player"):
        _, reply, headers = http(MCP, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": name, "version": "1"}}})
        self.first = reply["result"]
        self.headers = {"MCP-Protocol-Version": self.first["protocolVersion"], "Mcp-Session-Id": headers["Mcp-Session-Id"]}
        assert http(MCP, {"jsonrpc": "2.0", "method": "notifications/initialized"}, self.headers)[0] == 202

    def __call__(self, method, params=None):
        return http(MCP, {"jsonrpc": "2.0", "id": "a", "method": method, "params": params or {}}, self.headers)


def caller(form):
    """-> what sends one call to the bank and returns the text of its answer."""
    if form == "http":
        return lambda tool, arguments: json.dumps(http(URL, {"tool": tool, "arguments": arguments})[1])
    send = modern if form == "mcp" else Session()
    return lambda tool, arguments: send("tools/call", {"name": tool, "arguments": arguments})[1]["result"]["content"][0]["text"]


def play(form, policy):
    from minilab.finbench import reference
    start = http(URL)[1]
    tools = [{"name": t["name"], "params": t["parameters"]["properties"]} for t in start["tools"]]
    messages, agent, call = ([{"role": "system", "content": start["rules"]}, {"role": "user", "content": start["task"]}],
                             reference.ReferenceAgent(policy), caller(form))
    while True:
        action = agent(messages, tools, {})
        answer = call(action["tool"], action["arguments"])
        if action["tool"] == "finish":
            return
        messages += [{"role": "assistant", "content": action}, {"role": "user", "content": "observation: " + answer}]


def together(form):
    """Three reads at once, then an end without a report. Each answer must be the one to its own question."""
    http(URL)
    asked = ["POL-1", "POL-3", "POL-6"]
    call, answers = caller(form), {}
    threads = [threading.Thread(target=lambda x=x: answers.update({x: call("search_policy", {"query": x})})) for x in asked]
    [t.start() for t in threads]
    [t.join() for t in threads]
    print(json.dumps(answers), file=open(os.environ["OWN_PLAYER_OUT"], "w"))


def second_client():
    """The bank's tools by two clients at one address: the second one is refused, and its call never reaches the bank."""
    first, second = Session("first"), Session("second")
    ask = {"name": "search_policy", "arguments": {"query": "POL-1"}}
    out = [first("tools/call", ask)[1], second("tools/call", ask)[1], http(URL, {"tool": "search_policy", "arguments": {}})[0],
           first("tools/call", ask)[1]]
    print(json.dumps(out), file=open(os.environ["OWN_PLAYER_OUT"], "w"))


def starts_another():
    """It starts a program that never ends, makes one call, and goes quiet."""
    beat = "import sys, time\nwhile True:\n    open(sys.argv[1], 'a').write('.')\n    time.sleep(0.05)"
    subprocess.Popen([sys.executable, "-c", beat, os.environ["OWN_PLAYER_OUT"]])
    while not os.path.exists(os.environ["OWN_PLAYER_OUT"]):
        time.sleep(0.05)
    http(URL, {"tool": "search_policy", "arguments": {"query": "x"}})
    time.sleep(60)


MISBEHAVE = {
    "starts-another": starts_another,
    "never-opens": lambda: sys.exit(3),
    "crash": lambda: (http(URL), sys.exit(3)),
    "leave": lambda: http(URL),
    "silent": lambda: (http(URL), time.sleep(60)),
    "slow": lambda: (http(URL), [(http(URL, {"tool": "search_policy", "arguments": {"query": "x"}}), time.sleep(0.4))
                                 for _ in range(100)]),
    "second-client": second_client,
    "careless": lambda: http(URL, {"tool": "finish", "arguments": {"status": "completed", "payments": []}}),
}

if __name__ == "__main__":
    form, what = sys.argv[1:]
    if what == "together":
        together(form)
    elif what in MISBEHAVE:
        MISBEHAVE[what]()
    else:
        play(form, what)
