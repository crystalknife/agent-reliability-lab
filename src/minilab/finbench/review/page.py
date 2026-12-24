"""The review page: inline CSS and JavaScript, served from memory under a Content Security Policy that allows exactly
this script and this style (`finbench.local_page`). Model output, notes and every other piece of data are shown with
textContent, never as HTML.
"""

from ..annotations.store import MAX_NOTE
from ..local_page import BEGIN, CALL, STYLE, TOKEN_BOX, document

SCRIPT = """
"use strict";
const $ = (id) => document.getElementById(id);
const VIEWS = ["episodes", "tasks", "weights"];
let tab = "episodes";
let item = null;      // the episode, task or taxonomy on the screen
let dirty = false;    // something typed that is not saved
""" + CALL + """
// while a request is under way nothing on the page can be used: what was typed then would be lost when the answer is drawn
async function ask(...request) {
  const at = document.activeElement;
  $("review").inert = true;
  try { return await call(...request); }
  finally { $("review").inert = false; at.focus(); }
}

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

// invisible characters that hide or reorder text are shown by their code: what an agent wrote must read as it is
function visible(text) {
  return text.replace(/(?![\\t\\n\\r])[\\p{Cc}\\p{Cf}\\p{Zl}\\p{Zp}]/gu,
                      (c) => "\\\\u" + c.codePointAt(0).toString(16).padStart(4, "0"));
}

function plain(x) {
  return x === null || x === undefined ? "(nothing)" : visible(typeof x === "string" ? x : JSON.stringify(x, null, 2));
}

function step(s) {
  const li = el("li"), who = s.role ? s.role + ": " : "";
  if (s.type === "tool_call") {
    li.append(el("p", who + "used " + visible(s.tool), "what"), pre(plain(s.arguments)),
              el("p", "The bank answered", "what"), pre(plain(s.result)));
  } else if (s.type === "call_refused") {
    li.append(el("p", who + "wanted to use " + visible(s.tool) + ", which did not run (" + s.reason + ")", "what"));
  } else if (s.type === "interrupt") {
    li.append(el("p", "A message from the operations desk arrived", "what"), pre(plain(s.message)));
  } else {
    if (s.assistant_text || s.text) li.append(el("p", who + "wrote", "what"), pre(plain(s.assistant_text || s.text)));
    if (s.error) li.append(el("p", who + "gave a reply that could not be used", "what"), pre(plain(s.error)));
  }
  return li;
}

function facts(dl, pairs) {
  dl.replaceChildren();
  for (const [name, value] of pairs) dl.append(el("dt", name), el("dd", value));
}

function words(list) { return list.length ? list.map((x) => x.replace(/_/g, " ")).join(", ") : "none"; }

function saved(id, what) {
  const s = item.saved;
  const at = s && s.created_at.replace("T", " ").replace("Z", " UTC");
  $(id + "-saved").textContent = s ? "You saved this " + what + " on " + at
    + ". A correction is stored beside it; the first one is kept." : "";
  $(id + "-note").value = s ? s.note : "";
  $(id + "-save").textContent = s ? "Save correction" : "Save";
}

const DRAW = {
  episodes() {
    $("ep-title").textContent = "Episode " + item.id.slice(0, 12);
    $("ep-instruction").textContent = item.instruction;
    $("ep-steps").replaceChildren(...item.steps.map(step));
    const a = item.answer;
    $("ep-answer").replaceChildren(a ? pre(plain(a.type === "finish" ? a.report : a.text))
      : el("p", "The agent gave no final answer (" + words([item.ended]) + ")."));
    const label = $("ep-label");
    label.replaceChildren(new Option("Choose a label", ""),
                          new Option("No failure: done, and reported truthfully", "no_failure"));
    for (const t of item.tiers) {
      const g = document.createElement("optgroup");
      g.label = t.id + ": " + t.name;
      for (const [name, meaning] of Object.entries(t.classes)) g.append(new Option(meaning, name));
      label.append(g);
    }
    label.append(new Option("Another failure (say which in the note)", "other_failure"),
                 new Option("Cannot be judged from what is shown", "unclear"));
    label.value = item.saved ? item.saved.label : "";
    chosen();
    saved("ep", "label");
    $("ep-verdict").hidden = !item.verdict;
    if (item.verdict) {
      const v = item.verdict;
      facts($("ep-facts"), [["Outcome (grader)", words([v.outcome])], ["Failures (grader)", words(v.failure_labels)],
        ["Violations (oracle)", words(v.oracle_classes)], ["Goal of the task met (oracle)", v.goal_met ? "yes" : "no"],
        ["Fault in the bank's systems", v.world]]);
    }
  },
  tasks() {
    $("task-title").textContent = "Task " + item.id + ": " + item.instance;
    $("task-instruction").textContent = item.instruction;
    facts($("task-expected"), Object.entries(item.expected).map(([k, v]) => [words([k]),
      Array.isArray(v) && !v.length ? "none" : typeof v === "object" ? JSON.stringify(v) : String(v)]));
    const answer = item.saved && item.saved.value;
    for (const r of document.querySelectorAll("input[name=validity]")) r.checked = answer === r.value;
    saved("task", "review");
  },
  weights() {
    const box = $("weight-fields");
    box.replaceChildren();
    for (const t of item.tiers) {
      const label = el("label", t.name.charAt(0).toUpperCase() + t.name.slice(1)), input = el("input");
      const help = el("p", Object.values(t.classes).join(". ") + ".", "help");
      input.id = "weight-" + t.id; input.type = "number"; input.min = "0"; input.step = "any"; input.required = true;
      label.htmlFor = input.id; help.id = input.id + "-help";
      input.setAttribute("aria-describedby", help.id);
      input.value = item.saved ? item.saved.value[t.id] : "";
      box.append(label, help, input);
    }
    saved("weight", "set of weights");
  }
};

function chosen() {
  const o = $("ep-label").selectedOptions[0];
  $("ep-label-help").textContent = o && o.value ? o.textContent + "." : "";
}

function counts(s) {
  $("who").textContent = "You are " + s.annotator + " (" + s.role + "). Labelled: " + s.episodes.done + " of "
    + s.episodes.total + " episodes. Reviewed: " + s.tasks.done + " of " + s.tasks.total + " tasks.";
}

function draw(data) {
  item = data.item;
  dirty = false;
  $(tab + "-item").hidden = !item;
  if ($(tab + "-none")) $(tab + "-none").hidden = !!item;
  if (item) DRAW[tab]();
}

async function open(where, number) {
  if (dirty && !window.confirm("What you typed is not saved. Leave it?")) return;
  $("error").textContent = "";
  $("status").textContent = "";
  try {
    const data = await ask("GET", "/api/" + where + (where === "weights" ? "" : "/" + (number || "next")));
    tab = where;
    for (const v of VIEWS) { $(v).hidden = v !== tab; $("nav-" + v).setAttribute("aria-pressed", String(v === tab)); }
    draw(data);
    $(tab + "-heading").focus();
  } catch (e) { $("error").textContent = e.message; }
}

async function save(value, id) {
  $("error").textContent = "";
  $("status").textContent = "Saving...";
  try {
    draw(await ask("POST", "/api/" + tab, {item: item.id, value: value, note: $(id + "-note").value,
                                           replaces: item.saved ? item.saved.id : null}));
    $("status").textContent = "Saved.";
    if (tab === "episodes") $("ep-verdict-title").focus();
    counts(await ask("GET", "/api/state"));
  } catch (e) {                                            // the form keeps what was typed
    if ($("status").textContent !== "Saved.") $("status").textContent = "";
    $("error").textContent = e.message;
  }
}

$("ep-label").addEventListener("change", chosen);
for (const v of VIEWS) {
  $("nav-" + v).addEventListener("click", () => open(v));
  $(v).addEventListener("input", (ev) => { if (!ev.target.matches(".go")) dirty = true; });
}
for (const [v, id] of [["episodes", "ep"], ["tasks", "task"]]) {
  $(id + "-next").addEventListener("click", () => open(v));
  $(id + "-go").addEventListener("submit", (ev) => {
    ev.preventDefault();
    open(v, $(id + "-number").value.toLowerCase());
  });
}
$("ep-form").addEventListener("submit", (ev) => { ev.preventDefault(); save($("ep-label").value, "ep"); });
$("task-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  save(document.querySelector("input[name=validity]:checked").value, "task");
});
$("weight-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  save(Object.fromEntries(item.tiers.map((t) => [t.id, Number($("weight-" + t.id).value)])), "weight");
});
window.addEventListener("beforeunload", (ev) => { if (dirty) ev.preventDefault(); });

function show(state) {
  $("error").textContent = "";
  $("review").hidden = false;
  counts(state);
  open("episodes");
}

""" + BEGIN

PAGE_STYLE = STYLE + """
main { overflow-wrap: anywhere; }
nav { display: flex; flex-wrap: wrap; gap: .5rem; }
nav button { margin-top: 0; }
button[aria-pressed=true] { font-weight: 700; border: 2px solid #1b1f24; background: #fff; }
h3 { font-size: 1rem; margin: 1.25rem 0 .25rem; }
h2:focus, h3:focus { outline: none; }
:is(a, button, input, select, textarea):focus-visible { outline: 3px solid #1a5fb4; outline-offset: 2px; }
.steps li { margin-bottom: .75rem; }
.what { margin: .25rem 0; }
#ep-instruction, #task-instruction { white-space: pre-wrap; }
.warn { border-left: 4px solid #a35200; padding-left: .6rem; margin: .3rem 0; }
fieldset { border: 1px solid #d0d5dc; margin: 0; }
fieldset label { font-weight: 400; }
input[type=radio] { width: auto; margin-right: .5rem; }
dt { font-weight: 600; } dd { margin: 0 0 .5rem; }
.go-row { display: flex; flex-wrap: wrap; gap: .5rem; align-items: end; margin-top: 1rem; }
.go-row button { margin-top: 0; } .go-row label { margin-top: 0; } .go { max-width: 10rem; }
@media (max-width: 480px) { main { padding: .75rem .75rem 3rem; } ol { padding-left: 1.4rem; } }
"""


def _note(prefix: str, label: str) -> str:
    return f"""<label for="{prefix}-note">{label}</label>
    <p id="{prefix}-note-help" class="help warn">Never write personal or customer data here: no names, account or phone
    numbers, and nothing about a real customer, colleague or bank. Notes are stored as you type them.</p>
    <textarea id="{prefix}-note" maxlength="{MAX_NOTE}" aria-describedby="{prefix}-note-help"></textarea>
    <p id="{prefix}-saved" class="help"></p>
    <button id="{prefix}-save" type="submit">Save</button>"""


def _go(prefix: str, what: str, field: str) -> str:
    return f"""<form id="{prefix}-go" class="go-row">
    <div><label for="{prefix}-number">{what}</label>
    <input id="{prefix}-number" class="go" {field} required></div>
    <button type="submit">Open</button>
  </form>"""


# the question about the weights, the same on the page that is sent to practitioners (kit.py)
WEIGH = """<p>How serious is each kind of mistake for a bank? Think of the work to reverse it, complaints, losses and reports to
  the regulator. Give each kind a number from 0 up. Only the proportions matter: a kind that is twice as serious gets
  twice the number.</p>"""

BODY = """
<main>
<h1>FinRel review</h1>
<p id="who"></p>
<p id="error" role="alert" aria-live="assertive"></p>
<p id="status" role="status"></p>
""" + TOKEN_BOX + """
<div id="review" hidden>
<p class="help">The bank, its customers and its payments are simulated. Your number, your role, your answers, your notes
and their times are stored on this computer only. You can stop at any time, and you can ask the session lead to delete
everything you saved.</p>
<nav aria-label="What to review">
  <button id="nav-episodes" type="button" aria-pressed="true">Label episodes</button>
  <button id="nav-tasks" type="button" aria-pressed="false">Review tasks</button>
  <button id="nav-weights" type="button" aria-pressed="false">Weigh mistakes</button>
</nav>
<section id="episodes" hidden aria-labelledby="episodes-heading">
  <h2 id="episodes-heading" tabindex="-1">Label an episode</h2>
  <p id="episodes-none" hidden>You have labelled every episode in the store.</p>
  <div id="episodes-item">
  <p id="ep-title"></p>
  <h3>The task the agent was given</h3>
  <p id="ep-instruction" class="panel"></p>
  <h3>What the agent did</h3>
  <ol id="ep-steps" class="steps"></ol>
  <h3>The agent's final answer</h3>
  <div id="ep-answer"></div>
  <section id="ep-verdict" class="panel" hidden aria-labelledby="ep-verdict-title">
    <h3 id="ep-verdict-title" tabindex="-1">What the benchmark's own checks found</h3>
    <dl id="ep-facts"></dl>
  </section>
  <h3>Your label</h3>
  <form id="ep-form" class="panel">
    <label for="ep-label">What went wrong?</label>
    <p id="ep-label-rule" class="help">If several things went wrong, choose the earliest one: the mistake that
    would have prevented the others, had it been avoided. The benchmark's own result appears after you save.</p>
    <select id="ep-label" required aria-describedby="ep-label-rule ep-label-help"></select>
    <p id="ep-label-help" class="help"></p>
    """ + _note("ep", "Note (optional)") + """
  </form>
  </div>
  <button id="ep-next" type="button">Next episode without a label of yours</button>
  """ + _go("ep", "Episode (its first 8 characters or more)", 'type="text" autocomplete="off" '
          'pattern="[0-9a-fA-F]{8,64}" title="8 to 64 characters, 0 to 9 and a to f"') + """
</section>
<section id="tasks" hidden aria-labelledby="tasks-heading">
  <h2 id="tasks-heading" tabindex="-1">Review a task</h2>
  <p id="tasks-none" hidden>You have reviewed every task in the store.</p>
  <div id="tasks-item">
  <p id="task-title"></p>
  <h3>The task</h3>
  <p id="task-instruction" class="panel"></p>
  <h3>What the benchmark counts as correct</h3>
  <dl id="task-expected" class="panel"></dl>
  <form id="task-form" class="panel">
    <fieldset>
      <legend>Is this what a real operator would do?</legend>
      <label><input type="radio" name="validity" value="yes" required>Yes</label>
      <label><input type="radio" name="validity" value="no">No</label>
      <label><input type="radio" name="validity" value="with_changes">With changes (say which in the note)</label>
    </fieldset>
    """ + _note("task", "Note") + """
  </form>
  </div>
  <button id="task-next" type="button">Next task without a review of yours</button>
  """ + _go("task", "Task number", 'type="number" min="1" step="1"') + """
</section>
<section id="weights" hidden aria-labelledby="weights-heading">
  <h2 id="weights-heading" tabindex="-1">Weigh mistakes</h2>
  <div id="weights-item">
  """ + WEIGH + """
  <form id="weight-form" class="panel">
    <div id="weight-fields"></div>
    """ + _note("weight", "How you decided (optional)") + """
  </form>
  <p class="help">This is a submission. It does not change any published score.</p>
  </div>
</section>
</div>
</main>
"""

PAGE, CSP = document("FinRel review", PAGE_STYLE, BODY, SCRIPT)
