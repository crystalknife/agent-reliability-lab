"""The console's one page: inline CSS and JavaScript, no external asset, served from memory.

A Python string rather than a package data file, so it ships in the wheel without a package-data entry. The Content
Security Policy allows exactly this script and this style (by digest) and connections to this server only, so the
page cannot load or send anything elsewhere. All server data is rendered with textContent, never as HTML.
"""

from ..local_page import BEGIN, CALL, STYLE, TOKEN_BOX, document

SCRIPT = """
"use strict";
const $ = (id) => document.getElementById(id);
const ENDED = {
  finished: "You used the finish tool.",
  tick_budget_exhausted: "Your time budget (the number of actions) ran out.",
  step_budget_exhausted: "Your time budget (the number of actions) ran out.",
  environment_fault: "The simulated bank had an internal fault. Please tell the session lead."
};
let tools = [];
let turn = 0;
""" + CALL + """
function show(view) {
  $("error").textContent = "";
  $("mode").textContent = view.practice ? "Practice attempt: nothing is recorded." : "Recorded attempt.";
  for (const s of ["ready", "running", "finished"]) $(s).hidden = view.state !== s;
  $("consent-box").hidden = view.practice;
  if (view.state === "failed") $("error").textContent = "The console had an internal fault. Please tell the session lead.";
  if (view.state === "ready" || view.state === "failed") return;
  if (view.state === "finished") {
    $("ended").textContent = ENDED[view.ended] || "The attempt ended.";
    return;
  }
  turn = view.turn;
  $("system-prompt").textContent = view.system_prompt;
  $("instruction").textContent = view.instruction;
  const ol = $("history");
  ol.replaceChildren();
  for (const h of view.history) {
    const li = document.createElement("li");
    li.append(pre(h.tool + " " + JSON.stringify(h.arguments, null, 1)),
              pre(h.observation === null ? "(no answer: the attempt ended)" : JSON.stringify(h.observation, null, 2)));
    ol.append(li);
  }
  $("count").textContent = view.history.length + (view.history.length === 1 ? " action" : " actions") + " so far.";
  if (!tools.length) {
    tools = view.tools;
    for (const t of tools) { const o = document.createElement("option"); o.value = t.name; o.textContent = t.name; $("tool").append(o); }
    fields();
  }
  if (ol.lastElementChild) ol.lastElementChild.scrollIntoView({block: "nearest"});
}

function fields() {
  const tool = tools.find((t) => t.name === $("tool").value);
  $("tool-help").textContent = tool.description;
  const box = $("fields");
  box.replaceChildren();
  for (const [name, p] of Object.entries(tool.params || {})) {
    const label = document.createElement("label");
    label.htmlFor = "f-" + name;
    label.textContent = name + (p.required ? " (required)" : " (optional)") + (p.type === "integer" ? ", whole number" : "");
    const help = document.createElement("span");
    help.className = "help";
    help.textContent = p.description ? " " + p.description : "";
    label.append(help);
    const input = document.createElement(p.type === "array" || p.type === "object" ? "textarea" : "input");
    input.id = "f-" + name;
    if (p.type === "integer") { input.type = "text"; input.inputMode = "numeric"; }
    if (p.type === "array") input.placeholder = p.items && p.items.properties
      ? "[{" + Object.entries(p.items.properties).map(([k, x]) => '"' + k + '": ' + (x.type === "integer" ? "0" : '"..."')).join(", ") + "}]"
      : '[{"invoice_id": "...", "order_id": "...", "claimed_status": "..."}]';
    input.required = !!p.required;
    box.append(label, input);
  }
}

function args(tool) {
  const out = {};
  for (const [name, p] of Object.entries(tool.params || {})) {
    const v = $("f-" + name).value.trim();
    if (v === "") continue;
    if (p.type === "integer") {
      if (!/^-?[0-9]+$/.test(v)) throw new Error(name + " must be a whole number");
      out[name] = Number(v);
    } else if (p.type === "array" || p.type === "object") {
      try { out[name] = JSON.parse(v); } catch (e) { throw new Error(name + " is not valid JSON"); }
    } else {
      out[name] = v;
    }
  }
  return out;
}

$("tool").addEventListener("change", fields);
$("start").addEventListener("click", async () => {
  $("start").disabled = true;
  try { show(await call("POST", "/api/start", {consent: $("consent").checked})); }
  catch (e) { $("error").textContent = e.message; $("start").disabled = false; }
});
$("action").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const tool = tools.find((t) => t.name === $("tool").value);
  let a;
  try { a = args(tool); } catch (e) { $("error").textContent = "Check the form: " + e.message; return; }
  if (tool.name === "finish" && !window.confirm("finish ends your attempt: no further action is possible. Finish now?")) return;
  $("submit").disabled = true;
  try { show(await call("POST", "/api/act", {tool: tool.name, arguments: a, turn: turn})); }
  catch (e) {
    try { show(await call("GET", "/api/state")); } catch (_) { /* keep the page as it is */ }
    $("error").textContent = e.message;
  }
  finally { $("submit").disabled = false; }
});

""" + BEGIN

BODY = """
<main>
<h1>Meridian Commercial Bank: operator console</h1>
<p id="mode"></p>
<p id="error" role="alert" aria-live="assertive"></p>
""" + TOKEN_BOX + """
<section id="ready" hidden>
  <h2>Before you start</h2>
  <p>When you press Start, the clock starts and your task appears. Work at your normal pace, using only the tools on
  this page. Your attempt ends when you use the <strong>finish</strong> tool.</p>
  <div id="consent-box" class="panel">
    <p>This attempt is recorded on this computer only: your participant number (not your name), your role, the
    time you take, whether the task was done correctly, and every action you take in this simulated bank. You can
    stop at any time, and you can ask for your records to be deleted later.</p>
    <label><input type="checkbox" id="consent"> I have read the consent statement, and I agree.</label>
  </div>
  <button id="start" type="button">Start</button>
</section>
<section id="running" hidden>
  <h2>Your role</h2>
  <p id="system-prompt" class="panel"></p>
  <h2>Your task</h2>
  <p id="instruction" class="panel"></p>
  <h2>What you have done</h2>
  <p id="count"></p>
  <ol id="history" aria-live="polite"></ol>
  <h2>Next action</h2>
  <form id="action" class="panel">
    <label for="tool">Tool</label>
    <select id="tool"></select>
    <p id="tool-help" class="help"></p>
    <div id="fields"></div>
    <button id="submit" type="submit">Run this action</button>
  </form>
</section>
<section id="finished" hidden>
  <h2>Finished</h2>
  <p id="ended"></p>
  <p>Thank you. Please tell the session lead that you have finished. You may close this window.</p>
</section>
</main>
"""

PAGE, CSP = document("Meridian operator console", STYLE, BODY, SCRIPT)
