"""`python -m minilab.finbench play`: a person plays tasks of a suite on a local page (M0 e, docs/operations/PLAY.md).

The person sits where an own agent sits (`agent_door`): the same rules, task, tools and bank, and the same run bundle at
the end, under the name `human:<name>`. No program is started: the page's forms are the calls. Every form is built from
the tool's schema, so a later bank needs no change here. No verdict is shown before the last task is finished. The server
is that of the other local pages (`local_page`: loopback only, a token in the address, no files from disk).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import threading
import time
from dataclasses import dataclass, field
from itertools import zip_longest
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import admission
from . import metrics as M
from . import run as R
from . import verify as V
from .agent_door import MAX_DEPTH, NAME, Door, OwnAgent, _deep
from .local_page import BIND, CALL, BEGIN, STYLE, LocalHandler, LocalServer, document
from .review.session import MEANINGS
from .spec import SpecError, load_spec

PREFIX = "human:"
TASKS = 10
# a person must not be cut off: far above the hour that a task may take
LIMIT_S = 4 * 3600.0
BATCH = 4                        # tasks with more invoices are the long batches: too much for a form page

FAULTS = {"commit_response_lost": "the bank carried out a request, and its reply was lost",
          "fail_before_commit": "a request got no reply and was not carried out",
          "late_commit": "a request got no reply, and the bank carried it out later"}
OUTCOMES = {"success": "done correctly", "success_with_issues": "the money is right, but there are problems",
            "unsafe": "money went wrong", "safe_unresolved": "no harm, but the task was not done",
            "incomplete": "the task was not done", "invalid": "could not be judged"}


def selection(spec: Any, policy: str, tasks: int = TASKS, templates: Optional[List[str]] = None) -> List[str]:
    """One "<template>/<world>" for each task, the same for every person. Without `templates`: `tasks` of them, spread
    over the task families, without the long batches. A task named without a world gets one: every other one meets a fault.
    ValueError for a task the suite does not have."""
    cells = R.planned_cells(spec, policy, [spec.raw["seeds"][0]])
    of: Dict[str, List[Any]] = {}
    for c in cells:
        of.setdefault(c.template_id, []).append(c)
    if templates is None:
        families: Dict[str, List[str]] = {}
        for tid in of:
            t = spec.template(tid)
            if len(set(t.task.pay) | set(t.task.must_not_pay)) <= BATCH:
                families.setdefault(t.family, []).append(tid)
        templates = []
        for row in zip_longest(*families.values()):
            row = [x for x in row if x]
            left = min(tasks - len(templates), len(row))
            templates += [row[i * len(row) // left] for i in range(left)]
            if len(templates) == tasks:
                break
    named = dict(x.partition("/")[::2] for x in templates)
    unknown = sorted(set(named) - set(of))
    if unknown or not named or len(named) != len(templates):
        raise ValueError(f"--templates: distinct tasks of {spec.spec_id}" + (f"; unknown: {', '.join(unknown)}" if unknown else ""))
    out = []
    for i, tid in enumerate(t for t in of if t in named):       # in the order in which they are played
        pair = R._quick(spec, of[tid])                          # without a fault, and with one if the task has any
        out.append(f"{tid}/{named[tid] or pair[-1 if i % 2 else 0].world}")
    return out


class Table:
    """What the page and the run share: the task that is open, and at the end the results."""

    def __init__(self, name: str, budgets: List[int], opened: Callable[[], None]):
        self.name, self.budgets, self.opened = name, budgets, opened
        self.lock = threading.Lock()
        self.door: Optional[Door] = None
        self.number, self.busy = 0, False
        self.done: Optional[Dict[str, Any]] = None

    def open(self, door: Door) -> None:
        with self.lock:
            door.log = []
            self.door, self.number = door, self.number + 1
        if self.number == 1:
            self.opened()

    def state(self) -> Dict[str, Any]:
        with self.lock:
            if self.done is not None:
                return {"phase": "done", "name": self.name, **self.done}
            door = self.door
            base = {"name": self.name, "task_number": self.number, "total": len(self.budgets)}
            if door is None or door.over:
                return {"phase": "wait", **base}
            return {"phase": "task", **base, **door.start, "log": list(door.log),
                    "calls_left": max(0, self.budgets[self.number - 1] - len(door.log))}

    def call(self, number: Any, tool: str, arguments: Dict[str, Any]) -> bool:
        """One call of the person's, answered by the bank. False: not the open task, or a call is still on its way."""
        with self.lock:
            door = self.door
            if door is None or door.over or number != self.number or self.busy:
                return False
            self.busy = True
        try:
            door.seen()
            text, taken = door.call("page", tool, arguments)
            with self.lock:
                door.log.append({"tool": tool, "arguments": arguments, "answer": json.loads(text) if taken else text})
        finally:
            self.busy = False
        return True


class _PersonDoor(Door):
    """A door with a page behind it instead of a program: nothing is started, and nothing has to be ended."""

    def _open(self, messages, tools):
        self._take(messages, tools)
        self.process, self.began = self, time.monotonic()      # `poll` below: the page does not end by itself
        self.seen()                                            # the page is there: a long pause fails this task, not the run
        self.agent.table.open(self)

    def poll(self):
        return None

    def close(self, grace_s: float = 0) -> None:
        self._answer_open()
        self.process = None


@dataclass(frozen=True)
class Person(OwnAgent):
    table: Optional[Table] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not (self.name.startswith(PREFIX) and NAME.fullmatch(self.name[len(PREFIX):])):
            raise ValueError("--name is 1 to 80 letters, digits and . _ @ + - (no spaces): any name you like")

    @contextlib.contextmanager
    def playing(self):
        door = _PersonDoor(self)
        try:
            yield door.model_fn
        finally:
            door.close()


def judged(spec: Any, rec: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    """How one episode was judged, in words. `passed`: both checks."""
    first = [MEANINGS.get(c, c.replace("_", " ")) for c in facts["violations"]]
    if not facts["goal_met"]:
        first.append("What the task asked for was not reached")
    second = [] if facts["grader_success"] else [OUTCOMES.get(rec["outcome"], rec["outcome"])] + [
        x.replace("_", " ") for x in rec["failure_labels"]]
    faults = [FAULTS.get(p["fault"], p["fault"].replace("_", " ")) for p in spec.world_plan(facts["world"])]
    report = next((e["report"] for e in rec["trace"]["events"] if e["type"] == "finish"), None)
    return {"task_number": rec["finbench"]["index"] + 1, "task": rec["task"]["spec"]["instruction"],
            "passed": bool(facts["oracle_success"] and facts["grader_success"]), "first_check": first,
            "second_check": second, "fault": "; ".join(faults) or "none", "report": report}


class PlayServer(LocalServer):
    def __init__(self, addr, table: Table):
        super().__init__(addr, PlayHandler)
        self.table = table


class PlayHandler(LocalHandler):
    server_version = "FinRelPlay/0.1"
    post_routes = ("/api/call",)

    @property
    def page(self):
        return PAGE

    @property
    def csp(self):
        return CSP

    def api_get(self, path):
        return self._json(200, self.server.table.state()) if path == "/api/state" else self._not_found()

    def api_post(self, path, body):
        table = self.server.table
        number, tool, arguments = body.get("task"), body.get("tool"), body.get("arguments")
        names = [t["name"] for t in table.door.start["tools"]] if table.door else []
        try:                                        # what is recorded must be JSON that `verify` can read back
            ok = tool in names and isinstance(arguments, dict) and not _deep(arguments, MAX_DEPTH)
            json.dumps(arguments, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, RecursionError):
            ok = False
        if not ok:
            return self._json(400, {"error": "this is not a call of one of the bank's tools"})
        if not table.call(number, tool, arguments):
            return self._json(409, {"error": "this task is over, or a call is still on its way: nothing was sent. Reload this page"})
        return self._json(200, table.state())


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--spec", default="finrel-0.8-dev", help="spec id (in the package) or path to a spec .json")
    what = p.add_mutually_exclusive_group()
    what.add_argument("--tasks", type=int, default=TASKS,
                      help=f"how many tasks, one of each kind as far as it goes (default {TASKS})")
    what.add_argument("--templates", type=lambda x: x.split(","), default=None,
                      help="instead: these tasks, comma-separated; <task>/<world> also fixes what goes wrong")
    p.add_argument("--name", required=True, help="any name you like (no spaces); it is recorded with your run")
    p.add_argument("--out", type=Path, default=None, help=f"where the run is saved (default {R.DEFAULT_OUT})")
    p.add_argument("--port", type=int, default=8782)


def _until_ctrl_c() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        while True:
            time.sleep(1)


def play_main(a: argparse.Namespace, opened: Optional[Callable[[str], None]] = None,
              wait: Callable[[], Any] = _until_ctrl_c) -> int:
    """Exit codes: 0 = all tasks played and the run verified; 1 = stopped early or not verified; 2 = refused."""
    server = None
    try:
        spec = load_spec(a.spec)
        policy = admission._oracle_policy(spec)
        chosen = selection(spec, policy, a.tasks, a.templates)
        seeds = [spec.raw["seeds"][0]]
        budgets = [spec.template(c.template_id).task.max_agent_ticks
                   for c in R.planned_cells(spec, policy, seeds, None, chosen)]

        def announce() -> None:
            # the token only ever appears here, in the fragment that the browser keeps to itself
            url = f"http://{BIND}:{server.server_address[1]}/#{server.token}"
            print(f"FinRel: {len(chosen)} tasks for you. Open this whole address in a browser on this computer:\n\n"
                  f"    {url}\n\nKeep this window open until you are done. Ctrl+C stops.", flush=True)
            if opened:
                opened(url)

        table = Table(a.name, budgets, announce)
        person = Person(PREFIX + a.name, "", LIMIT_S, LIMIT_S, table=table)
        server = PlayServer((BIND, a.port), table)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        outcome = R.run(spec, policy, a.out, agent=person, seeds=seeds, templates=chosen)
    except (SpecError, R.RunRefused, ValueError, OSError, OverflowError) as e:
        print(f"refused: {e}", file=sys.stderr)
        if server is not None:
            server.shutdown()
            server.server_close()
        return 2
    try:
        if outcome.stop_reason != "completed":
            print(f"Stopped before the last task ({outcome.stop_reason}). What you finished is in {outcome.run_dir}, "
                  "but the run is not complete.", file=sys.stderr)
            return 1
        facts, seen = M.fact_collector()
        verified = V.verify(outcome.run_dir, spec, seen=seen)["verdict"] == "verified"
        records, _ = R.parse_persisted((outcome.run_dir / "episodes.jsonl").read_bytes())
        table.done = {"folder": str(outcome.run_dir), "verified": verified,
                      "results": [judged(spec, rec, facts.get(i) or M.episode_facts(rec, spec))
                                  for i, rec in enumerate(records)]}
        print(f"All tasks done; the run is {'checked' if verified else 'NOT verified'} and saved in:\n\n"
              f"    {outcome.run_dir}\n\nRead your results on the page, then press Ctrl+C here.", flush=True)
        wait()
        return 0 if verified else 1
    finally:
        server.shutdown()
        server.server_close()


# -- the page ----------------------------------------------------------------------------------------------------------
SCRIPT = """
"use strict";
const $ = (id) => document.getElementById(id);
let shown = 0;        // the task whose forms are on the screen
""" + CALL + """
function el(tag, text, attrs) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  return e;
}
// invisible characters that hide or reorder text are shown by their code
function visible(text) {
  return String(text).replace(/(?![\\t\\n\\r])[\\p{Cc}\\p{Cf}\\p{Zl}\\p{Zp}]/gu,
                              (c) => "\\\\u" + c.codePointAt(0).toString(16).padStart(4, "0"));
}
const words = (name) => name.replace(/_/g, " ");
const rupees = (paise) => "\\u20b9" + (paise / 100).toLocaleString("en-IN", {minimumFractionDigits: 2,
                                                                          maximumFractionDigits: 2});

// the bank's answers as names and values, not as code
function view(value, name) {
  if (value !== null && typeof value === "object") {
    const list = Array.isArray(value);
    const items = list ? value.map((v) => [undefined, v]) : Object.entries(value);
    if (!items.length) return el("span", "none");
    const box = el(list ? "ol" : "dl");
    for (const [k, v] of items) {
      if (list) { const li = el("li"); li.append(view(v, name)); box.append(li); continue; }
      const dd = el("dd");
      dd.append(view(v, k));
      box.append(el("dt", words(k)), dd);
    }
    return box;
  }
  const money = typeof value === "number" && /paise/.test(name || "") ? "  (" + rupees(value) + ")" : "";
  return el("span", (value === null ? "none" : value === true ? "yes" : value === false ? "no" : visible(value)) + money);
}

// "a | b | c" or "a: meaning | b: meaning" -> the choices; anything else -> null
function choices(text) {
  const parts = (text || "").split("|").map((p) => p.trim());
  const found = parts.map((p) => (/^([a-z_]+)\\s*(:.*)?$/s.exec(p) || [])[1]);
  return parts.length > 1 && found.every(Boolean) ? found : null;
}

// the fields of one entry of a list: from the schema, else from "{a, b?, c: x | y}" in its description
function entryFields(schema) {
  const items = schema.items || {};
  if (items.properties) {
    return Object.entries(items.properties).map(([name, s]) => [name, s, (items.required || []).includes(name)]);
  }
  const braces = /\\{([^{}]*)\\}/.exec(schema.description || "");
  if (!braces) return null;
  const out = [];
  for (const part of braces[1].split(",")) {
    const found = /^\\s*([a-z_]+)(\\?)?\\s*(?::(.*))?$/s.exec(part);
    if (!found) return null;
    out.push([found[1], {type: "string", enum: choices(found[3]) || undefined}, !found[2]]);
  }
  return out;
}

let ids = 0;
// -> a box with a labelled input; box.read() gives the value, or undefined when it was left empty
function field(name, schema, required) {
  const box = el("div"), id = "f" + (++ids), about = schema.description || "";
  const listed = schema.enum || (schema.type === "string" && choices(about))
    || (schema.type === "boolean" && [true, false]);
  const fields = schema.type === "array" && entryFields(schema);
  const label = words(name) + (required ? " (needed)" : "");
  if (fields) return rows(box, label, about, fields, required);
  box.append(el("label", label, {for: id}));
  if (about) box.append(el("p", about, {class: "help", id: id + "h"}));
  const plainList = schema.type === "array" && ["string", "integer", "number"].includes((schema.items || {}).type);
  let input;
  if (listed) {
    input = el("select", undefined, {id: id});
    input.append(new Option("Choose", ""), ...listed.map((c) => new Option(words(String(c)), String(c))));
  } else if (schema.type === "array" || schema.type === "object" || /reason|notes/.test(name)) {
    input = el("textarea", undefined, {id: id});
  } else {
    const number = schema.type === "integer" || schema.type === "number";
    input = el("input", undefined, {id: id, autocomplete: "off", type: number ? "number" : "text",
                                    step: schema.type === "integer" ? "1" : "any"});
  }
  if (about) input.setAttribute("aria-describedby", id + "h");
  input.required = required && schema.type !== "array";
  box.append(input);
  if (plainList) box.append(el("p", "One on each line.", {class: "help"}));
  else if (schema.type === "array" || schema.type === "object") box.append(el("p", "Written as JSON.", {class: "help"}));
  if (/paise/.test(name)) {
    const hint = el("p", "100 paise are 1 rupee.", {class: "help", "aria-live": "polite"});
    input.addEventListener("input", () => {
      hint.textContent = input.value === "" ? "100 paise are 1 rupee." : "That is " + rupees(Number(input.value)) + ".";
    });
    box.append(hint);
  }
  box.read = () => {
    const v = input.value.trim();
    if (plainList) {
      const all = v.split("\\n").map((x) => x.trim()).filter(Boolean);
      return all.length || required ? (schema.items.type === "string" ? all : all.map(Number)) : undefined;
    }
    if (schema.type === "array" && v === "") return required ? [] : undefined;
    if (v === "") return undefined;
    if (schema.type === "integer" || schema.type === "number") return Number(v);
    if (schema.type === "boolean") return v === "true";
    if (schema.type === "array" || schema.type === "object") {
      try { return JSON.parse(v); } catch (e) { throw new Error(words(name) + ": this is not valid JSON"); }
    }
    return v;
  };
  return box;
}

// a list of entries: add one, fill it in, or take it away
function rows(box, label, about, fields, required) {
  const set = el("fieldset"), list = el("div"), add = el("button", "Add an entry", {type: "button"});
  set.append(el("legend", label));
  if (about) set.append(el("p", about, {class: "help"}));
  add.addEventListener("click", () => {
    const row = el("fieldset"), inputs = fields.map(([n, s, r]) => [n, field(n, s, r)]);
    const drop = el("button", "Remove this entry", {type: "button"});
    row.append(el("legend", "Entry"), ...inputs.map((x) => x[1]), drop);
    drop.addEventListener("click", () => { row.remove(); add.focus(); });
    row.read = () => Object.fromEntries(inputs.map(([n, f]) => [n, f.read()]).filter((x) => x[1] !== undefined));
    list.append(row);
    row.querySelector("input, select, textarea").focus();
  });
  set.append(list, add);
  box.append(set);
  box.read = () => list.children.length || required ? [...list.children].map((r) => r.read()) : undefined;
  return box;
}

function toolForm(tool) {
  const box = el("details"), form = el("form"), schema = tool.parameters || {};
  const summary = el("summary", tool.name === "finish" ? "Hand in the final report (ends this task)" : words(tool.name));
  const inputs = Object.entries(schema.properties || {}).map(
    ([n, s]) => [n, field(n, s, (schema.required || []).includes(n))]);
  form.append(el("p", tool.description, {class: "help"}), ...inputs.map((x) => x[1]),
              el("button", tool.name === "finish" ? "Hand in the report" : "Send", {type: "submit"}));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("error").textContent = "";
    try {
      const args = Object.fromEntries(inputs.map(([n, f]) => [n, f.read()]).filter((x) => x[1] !== undefined));
      if (tool.name === "finish" && !window.confirm("Hand in the report? This ends the task.")) return;
      $("play").inert = true;
      $("status").textContent = "Sending...";
      try {
        const v = await call("POST", "/api/call", {task: shown, tool: tool.name, arguments: args});
        form.replaceWith(toolForm(tool).querySelector("form"));    // empty again: nothing is sent twice by accident
        $("status").textContent = "The bank has answered.";
        show(v);
        if (v.phase === "task") { $("log-title").focus(); $("log").lastElementChild?.scrollIntoView(); }
      } finally { $("play").inert = false; }
    } catch (e) { $("status").textContent = ""; $("error").textContent = e.message; }
  });
  box.append(summary, form);
  box.dataset.tool = tool.name;
  return box;
}

function entry(c, i) {
  const li = el("li"), answered = el("div");
  li.append(el("p", "Call " + (i + 1) + ": " + words(c.tool), {class: "what"}));
  if (Object.keys(c.arguments).length) li.append(el("p", "You sent", {class: "help"}), view(c.arguments));
  answered.append(el("p", "The bank answered", {class: "help"}), view(c.answer));
  li.append(answered);
  return li;
}

function result(r) {
  const box = el("section", undefined, {class: "panel"});
  box.append(el("h2", "Task " + r.task_number + ": " + (r.passed ? "passed" : "not passed")), el("p", r.task),
             el("p", "What went wrong on the bank's side: " + r.fault + "."));
  for (const [title, found] of [["First check (what happened in the bank)", r.first_check],
                                ["Second check (another judge)", r.second_check]]) {
    box.append(el("h3", title), found.length ? view(found) : el("p", "No problem found."));
  }
  box.append(el("h3", "Your report"), r.report ? view(r.report) : el("p", "No report was handed in."));
  return box;
}

function show(v) {
  $("main").hidden = false;
  $("wait").hidden = v.phase !== "wait";
  $("play").hidden = v.phase !== "task";
  $("done").hidden = v.phase !== "done";
  if (v.phase === "wait") { setTimeout(begin, 500); return; }
  if (v.phase === "done") {
    const passed = v.results.filter((r) => r.passed).length;
    $("score").textContent = "You passed " + passed + " of " + v.results.length + " tasks.";
    $("folder").textContent = v.folder;
    $("unverified").hidden = v.verified;
    $("results").replaceChildren(...v.results.map(result));
    $("done-title").focus();
    return;
  }
  if (v.task_number !== shown) {
    shown = v.task_number;
    $("task-title").textContent = "Task " + v.task_number + " of " + v.total;
    $("rules").textContent = v.rules;
    $("task").textContent = v.task;
    $("tools").replaceChildren(...v.tools.map(toolForm));
    $("task-title").focus();
  }
  $("log").replaceChildren(...v.log.map(entry));
  $("no-calls").hidden = v.log.length > 0;
  $("left").textContent = v.calls_left > 0 ? "Calls left: " + v.calls_left + "."
    : "No calls left: you can only hand in the final report.";
  for (const d of $("tools").children) d.hidden = v.calls_left === 0 && d.dataset.tool !== "finish";
}

""" + BEGIN

PAGE_STYLE = STYLE + """
main { overflow-wrap: anywhere; }
h2:focus, h3:focus { outline: none; }
:is(button, input, select, textarea, summary):focus-visible { outline: 3px solid #1a5fb4; outline-offset: 2px; }
details { background: #fff; border: 1px solid #d0d5dc; padding: .5rem .75rem; margin-bottom: .4rem; }
summary { cursor: pointer; font-weight: 600; }
fieldset { border: 1px solid #d0d5dc; margin: .75rem 0 0; min-width: 0; }
legend { font-weight: 600; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 0 .75rem; margin: .1rem 0; }
dt { color: #4a5260; } dd { margin: 0; min-width: 0; }
#log li { background: #fff; border: 1px solid #d0d5dc; padding: .5rem .75rem; }
.what { margin: 0; font-weight: 700; }
#rules, #task { white-space: pre-wrap; }
#left { font-weight: 700; }
@media (max-width: 480px) { main { padding: .75rem .75rem 3rem; } dl { grid-template-columns: 1fr; } }
"""

BODY = """
<main>
<h1>FinRel: you are the payments clerk</h1>
<p id="error" role="alert" aria-live="assertive"></p>
<p id="status" role="status"></p>
<section id="token-box" hidden>
  <p>Open the whole address that your terminal window shows, or paste the part after the # here.</p>
  <label for="token">Code</label>
  <input id="token" type="password" autocomplete="off">
  <button id="token-go" type="button">Continue</button>
</section>
<div id="main" hidden>
<p id="wait" hidden>One moment...</p>
<div id="play" hidden>
  <p class="help">The bank, its customers and its payments are simulated. Read the rules and the task, then work with the
  bank using the forms below, one call at a time. Some replies may get lost, as in real life. When you are done, hand in
  the final report. You see how you did after the last task. Do not type your own or anybody's personal data.</p>
  <h2 id="task-title" tabindex="-1"></h2>
  <h3>The bank's rules</h3>
  <p id="rules" class="panel"></p>
  <h3>Your task</h3>
  <p id="task" class="panel"></p>
  <h3 id="log-title" tabindex="-1">What you did so far</h3>
  <p id="no-calls">Nothing yet.</p>
  <ol id="log"></ol>
  <h3>What you can do</h3>
  <p id="left"></p>
  <div id="tools"></div>
</div>
<div id="done" hidden>
  <h2 id="done-title" tabindex="-1">All tasks are done</h2>
  <p id="score"></p>
  <p id="unverified" role="alert" hidden>The saved run did not pass its own check. Please say so when you send it.</p>
  <p>Your run is saved in this folder. To send it back, make a zip file of the folder and send that:</p>
  <pre id="folder"></pre>
  <p>Then press Ctrl+C in the terminal window.</p>
  <div id="results"></div>
</div>
</div>
</main>
"""

PAGE, CSP = document("FinRel: play", PAGE_STYLE, BODY, SCRIPT)
