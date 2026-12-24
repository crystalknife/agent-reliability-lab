/**
 * The lab's public API: Cloudflare Pages runs this file next to the static site (docs/deployment/PUBLIC_API.md).
 *
 * It serves the committed result files as JSON, replays recorded episodes as server-sent events, and shows the runs that
 * the maintainer publishes while they execute. Reading is open to everyone. Writing needs the maintainer's key, of which
 * only the SHA-256 is known here (LIVE_KEY_SHA256). The live runs are the only thing stored, in the D1 database LIVE;
 * without that binding there are none, and everything else works. No user data is kept. _routes.json sends only /api/v1
 * here: every other request is a static file, which costs no function call, so the site stays up when the free plan's
 * daily calls are used up.
 */
const HEADERS = {
  // the _headers file does not apply to what a function answers, so the security headers are set here
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Access-Control-Allow-Origin": "*",
};

export const ENDPOINTS = [
  { path: "/api/v1/health", what: "Is the API up, and which commit is it" },
  { path: "/api/v1/suites", what: "The public task suites, with their digests" },
  { path: "/api/v1/leaderboard", what: "Published entries with their headline numbers. Filters: suite, evidence, agent" },
  { path: "/api/v1/entries/{id}", what: "One published entry, with every metric" },
  { path: "/api/v1/experiments", what: "The MiniBank experiments" },
  { path: "/api/v1/experiments/{id}", what: "One experiment, with a row for each trial" },
  { path: "/api/v1/episodes", what: "Recorded episodes, by scenario" },
  { path: "/api/v1/episodes/{id}", what: "One episode: what the agent was told, and what the bank did" },
  { path: "/api/v1/episodes/{id}/stream", what: "The same episode as server-sent events. Option: pace, in milliseconds" },
  { path: "/api/v1/live", what: "The newest runs the maintainers have published, also while they execute" },
  { path: "/api/v1/live/{id}", what: "One of them, by an id from that list: progress, totals, and its latest trials" },
];

class Refused extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const json = (body, status = 200, headers = {}) => new Response(JSON.stringify(body, null, 1), {
  status,
  headers: { ...HEADERS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=300", ...headers },
});

const files = {};   // a deployment's files never change: a parsed file is kept as long as this worker lives
async function load(env, url, path) {
  if (!files[path]) {
    const res = await env.ASSETS.fetch(new URL(path, url));
    if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
    files[path] = await res.json();
  }
  return files[path];
}

function find(list, id, what) {
  const found = list.find((x) => (x.entry_id ?? x.id) === id);
  if (!found) throw new Refused(404, `no ${what} has the id ${JSON.stringify(id.slice(0, 80))}`);
  return found;
}

/** ?suite=&evidence=&agent= : a value that no entry can have is an error, not an empty list. */
function leaderboard(results, query) {
  const filters = {
    suite: [(e) => e.spec_id, Object.keys(results.specs)],
    evidence: [(e) => e.evidence_grade, ["harness_validation", "pilot", "confirmatory"]],
    agent: [(e) => e.agent.kind, ["model", "reference"]],
  };
  const row = ({ entry_id, title, spec_id, agent, evidence_grade, verification, submitted, episodes, headline }) =>
    ({ entry_id, title, suite: spec_id, agent, evidence_grade, verification, submitted, episodes, headline });
  let entries = results.entries;
  for (const [name, value] of query) {
    if (!Object.hasOwn(filters, name)) throw new Refused(400, `unknown filter; use ${Object.keys(filters).join(", ")}`);
    const [of, allowed] = filters[name];
    if (!allowed.includes(value)) throw new Refused(400, `${name} must be one of: ${allowed.join(", ")}`);
    entries = entries.filter((e) => of(e) === value);
  }
  return {
    notice: results.notice,
    ranking: results.ranking,
    order: "by suite, then by title; the order means nothing",
    entries: entries.map(row)
      .sort((a, b) => a.suite.localeCompare(b.suite, "en") || a.title.localeCompare(b.title, "en")),
    // self-reported results of people's own agents: apart from the others, and not filtered
    ...(results.own_agents && { own_agents: results.own_agents.map(row) }),
  };
}

/** One event for each step, `pace` milliseconds apart. A client that reconnects goes on after its last event. */
function stream(episode, query, lastId) {
  const pace = Number(query.get("pace") ?? 700);
  if (!Number.isInteger(pace) || pace < 50 || pace > 2000) throw new Refused(400, "pace must be a whole number from 50 to 2000");
  let next = /^\d{1,4}$/.test(lastId ?? "") ? Number(lastId) + 1 : 0;
  const { steps, ...head } = episode;
  // 204 tells an EventSource that already had everything to stop
  if (next > steps.length) return new Response(null, { status: 204, headers: HEADERS });
  const text = new TextEncoder();
  const body = new ReadableStream({
    async pull(controller) {
      if (next > 0) await new Promise((done) => setTimeout(done, pace));
      const [event, data] = next < steps.length ? ["step", steps[next]] : ["end", head];
      controller.enqueue(text.encode(`id: ${next}\nevent: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      if (next === steps.length) controller.close();
      next += 1;
    },
  });
  return new Response(body, {
    headers: { ...HEADERS, "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store" },
  });
}

const now = () => Date.now() / 1000;
const LIVE_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };
const RUN_ID = /^[A-Za-z0-9_-]{1,64}$/;
const MAX_RUN = 512 * 1024;          // characters; a database row may hold 2 MB
const SILENT = 120;                  // seconds without an update before a running run is marked stale
/** The only fields a run may have, place by place: what live/publish.py sends. More is refused, whoever sends it. */
const FIELDS = Object.fromEntries(Object.entries({
  run: "experiment analytics trials outcomes",
  experiment: `experiment_id status kind source config error created_at started_at finished_at updated_at current_task progress
    elapsed_s stale stale_reason recording`,
  config: `experiment_id kind label model provider framework suite suite_sha256 strategy exec_mode temperature seed repeats
    task_schema_version task_ids total_trials protocol_ref code_revision code_dirty manifest manifest_persistence`,
  manifest: `status reason manifest_version manifest_sha256 git_commit worktree source source_ref source_is_exact_commit fixture
    tasks config protocol python platform exec_mode adapter`,
  analytics: `recording_status recording_caveat counts pass_rate failure_distribution reason_categories termination_reasons by_task
    by_difficulty by_depth by_family tool_calls_total model_requests_total provenance_completeness min_valid_for_interval`,
  task: "task_id family declared_depth depth_status candidate_depths trials valid excluded passed rate",
  trial: `run_id task_id seq state trial_status passed failure termination_reason fault_origin fault_attribution fault_basis
    model_requests tool_calls tool_activity`,
  call: "iteration tool outcome times",
}).map(([place, names]) => [place, new Set(names.split(/\s+/))]));
const LONG_TEXT = /"(?:[^"\\]|\\.){301,}"/;
const PRIVATE_TEXT = /sk-[A-Za-z0-9]{8,}|AIza[\w-]{10,}|ghp_[A-Za-z0-9]{10,}|Bearer\s+\S+|[A-Za-z]:[\\/]|\\\\|\/(home|Users|root|sessions|mnt|tmp)\//;

/** The reason stays in the log: the free plan's daily limit is used up, or the database is not set up. */
const stored = (query) => query.catch((e) => {
  console.error(e);
  throw new Refused(503, "the store of live runs is not answering");
});

/** A run as last sent. When the run (its sender says so) or the sender went silent, it still says "running": the reader is told. */
function shown(row) {
  const experiment = JSON.parse(row.experiment);
  const silent = Math.round(now() - row.received_at);
  if (!["queued", "running"].includes(experiment.status) || silent <= SILENT) return experiment;
  return { ...experiment, stale: true, stale_reason: `no update for ${silent} s; the run or its connection may have stopped` };
}

async function live(env, id) {
  if (!env.LIVE) {
    if (id) throw new Refused(404, "no live run has this id");
    return json({ publishing: false, server_time: now(), experiments: [] }, 200, LIVE_HEADERS);
  }
  if (id) {
    const row = await stored(env.LIVE.prepare("SELECT experiment, detail, received_at FROM live_runs WHERE id = ? AND created_at > 0").bind(id).first());
    if (!row) throw new Refused(404, "no live run has this id");
    // the stored text goes out as it is: reading and writing it again would take a third of the time a call may use
    return new Response(`${JSON.stringify({ server_time: now(), experiment: shown(row) }).slice(0, -1)},${row.detail.slice(1)}`,
      { headers: { ...HEADERS, ...LIVE_HEADERS } });
  }
  const { results } = await stored(env.LIVE.prepare("SELECT experiment, received_at FROM live_runs WHERE created_at > 0 ORDER BY created_at DESC LIMIT 50").all());
  return json({ publishing: true, server_time: now(), experiments: results.map(shown) }, 200, LIVE_HEADERS);
}

const plain = (v) => v === null || ["number", "boolean"].includes(typeof v) || (typeof v === "string" && v.length <= 120);

/** Whether the tasks of this run are published: a private or held-out suite must never be shown, whoever sends it. */
async function isPublic({ framework, suite, suite_sha256, task_ids }, data) {
  if (framework === "finrel") return !!suite_sha256 && (await data("finrel-results.json")).specs[suite]?.sha256 === suite_sha256;
  const known = new Set((await data("tasks.json")).map((t) => t.task_id));
  return task_ids.length > 0 && task_ids.every((t) => known.has(t));
}

/** What the publisher sends (src/minilab/live/publish.py), checked again: a wrong or older sender must not publish more. */
async function checked(text, id, data) {
  if (text.length > MAX_RUN) throw new Refused(413, `a run may have ${MAX_RUN} characters`);
  let run;
  try { run = JSON.parse(text); } catch { throw new Refused(400, "not JSON"); }
  const { experiment, analytics, trials, outcomes } = run ?? {};
  const wrong = (why) => { throw new Refused(400, why); };
  if (experiment?.experiment_id !== id) wrong("experiment.experiment_id must be the id in the address");
  if (!["queued", "running", "completed", "failed"].includes(experiment.status)) wrong("unknown experiment.status");
  if (!(experiment.created_at > 0)) wrong("experiment.created_at must be a time");
  if (!Array.isArray(experiment.config?.task_ids) || !experiment.progress || !experiment.recording || !analytics?.counts) wrong("not a run");
  if (!Array.isArray(trials) || trials.length > 30 || !Array.isArray(analytics.by_task)) wrong("trials must be a list of at most 30");
  /** Known fields only; and names, numbers and yes or no only, but for the fields in `nested`, which are looked at apart. */
  const only = (value, place, nested) => {
    for (const [k, v] of Object.entries(value ?? {})) {
      if (!FIELDS[place].has(k)) wrong(`"${k.slice(0, 40)}" is not a field of ${place}`);
      if (nested && !nested.includes(k) && !plain(v)) wrong(`${place}.${k} must be a name or a number`);
    }
  };
  const { config } = experiment;
  only(run, "run");
  only(experiment, "experiment");
  only(config, "config", ["manifest", "manifest_persistence", "task_ids"]);
  only(config.manifest, "manifest");
  only(analytics, "analytics");
  for (const t of analytics.by_task) only(t, "task", ["candidate_depths"]);
  for (const t of trials) {
    only(t, "trial", ["tool_activity"]);
    const calls = t?.tool_activity ?? [];
    if (!Array.isArray(calls)) wrong("trial.tool_activity must be a list");
    for (const c of calls) only(c, "call", []);
  }
  if (!(await isPublic(config, data))) wrong("only runs of public tasks are shown");
  if (!/^[PUFX.]*$/.test(outcomes ?? "?")) wrong("outcomes must have one letter for each trial: P, U, F, X or .");
  const texts = [JSON.stringify(experiment), JSON.stringify({ analytics, trials })];
  if (texts.some((t) => LONG_TEXT.test(t) || PRIVATE_TEXT.test(t))) wrong("a text in it is too long, or looks like a path or a key");
  return { created_at: experiment.created_at, experiment: texts[0], detail: `${texts[1].slice(0, -1)},"outcomes":"${outcomes}"}` };
}

async function publish(request, env, id, data) {
  const wanted = (env.LIVE_KEY_SHA256 ?? "").trim();         // a secret set through a pipe can end in a line break
  if (!env.LIVE || !/^[0-9a-f]{64}$/.test(wanted)) throw new Refused(503, "publishing is not set up on this site");
  const key = /^Bearer (\S{32,200})$/.exec(request.headers.get("Authorization") ?? "")?.[1] ?? "";
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key)));
  // comparing digests, not keys: how long it takes says nothing that helps to find the key
  if (Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("") !== wanted) throw new Refused(401, "wrong or missing key");
  if (!RUN_ID.test(id)) throw new Refused(400, "a run id has at most 64 letters, digits, - and _");
  if (request.method === "DELETE") {
    // an empty row stays, from the year 1970, also for a run that has not arrived yet: a sender that goes on must not bring it back
    await stored(env.LIVE.prepare(`INSERT INTO live_runs (id, created_at, received_at, experiment, detail) VALUES (?1, 0, ?2, '', '')
      ON CONFLICT (id) DO UPDATE SET created_at = 0, experiment = '', detail = ''`).bind(id, now()).run());
  } else {
    if (Number(request.headers.get("Content-Length")) > 4 * MAX_RUN) throw new Refused(413, `a run may have ${MAX_RUN} characters`);
    const run = await checked(await request.text(), id, data);
    const row = await stored(env.LIVE.prepare(`INSERT INTO live_runs (id, created_at, received_at, experiment, detail) VALUES (?1, ?2, ?3, ?4, ?5)
      ON CONFLICT (id) DO UPDATE SET received_at = ?3, experiment = ?4, detail = ?5
      WHERE live_runs.created_at > 0 RETURNING id`).bind(id, run.created_at, now(), run.experiment, run.detail).first());
    if (!row) throw new Refused(410, "this run was taken down");
  }
  return new Response(null, { status: 204, headers: { ...HEADERS, "Cache-Control": "no-store" } });
}

async function answer(request, env) {
  const url = new URL(request.url);
  const [kind, id, action, ...rest] = url.pathname.replace(/^\/api\/v1\/?/, "").replace(/\/$/, "").split("/").map(decodeURIComponent);
  const data = (name) => load(env, url, `/data/${name}`);
  if (rest.length === 0) {
    if (kind === "" && !id) return json({ name: "Agent Reliability Lab API", version: "1", endpoints: ENDPOINTS });
    if (kind === "health" && !id) {
      const version = await load(env, url, "/version.json").catch(() => ({}));   // stamped by CI, absent in development
      return json({ status: "ok", commit: version.commit ?? null, time: new Date().toISOString() }, 200, { "Cache-Control": "no-store" });
    }
    if (kind === "suites" && !id) return json({ suites: (await data("finrel-results.json")).specs });
    if (kind === "leaderboard" && !id) return json(leaderboard(await data("finrel-results.json"), url.searchParams));
    if (kind === "entries" && id && !action) {
      const { entries, own_agents = [] } = await data("finrel-results.json");
      return json(find([...entries, ...own_agents], id, "entry"));
    }
    if (kind === "experiments" && !action) {
      const list = await data("manifest.json");
      if (!id) return json({ experiments: list });
      const { files: file, ...experiment } = find(list, id, "experiment");
      return json({ experiment, trials: await data(file.rows) });
    }
    if (kind === "live" && !action) return live(env, id);
    if (kind === "episodes") {
      const { episodes, scenarios, notice, spec_id, spec_sha256 } = await data("episodes.json");
      if (!id) {
        return json({ notice, spec_id, spec_sha256, scenarios,
          episodes: episodes.map(({ steps, ...head }) => ({ ...head, steps: steps.length })) });
      }
      const episode = find(episodes, id, "episode");
      if (!action) return json({ notice, ...episode });
      if (action === "stream") return stream(episode, url.searchParams, request.headers.get("Last-Event-ID"));
    }
  }
  throw new Refused(404, "no such endpoint; GET /api/v1 lists them");
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: { ...HEADERS, "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
        "Access-Control-Allow-Headers": "Last-Event-ID", "Access-Control-Max-Age": "86400" } });
    }
    const run = ["PUT", "DELETE"].includes(request.method) && /^\/api\/v1\/live\/([^/]+)$/.exec(new URL(request.url).pathname);
    if (!run && request.method !== "GET" && request.method !== "HEAD") {
      return json({ error: "this API is read-only" }, 405, { Allow: "GET, HEAD, OPTIONS", "Cache-Control": "no-store" });
    }
    try {
      if (run) return await publish(request, env, run[1], (name) => load(env, request.url, `/data/${name}`));
      const res = await answer(request, env);
      if (request.method === "GET") return res;
      await res.body?.cancel();
      return new Response(null, res);
    } catch (e) {
      const known = e instanceof Refused ? e : e instanceof URIError ? new Refused(400, "bad address") : null;
      if (!known) console.error(e);                             // the reason stays in the log, not in the answer
      return json({ error: known?.message ?? "internal error" }, known?.status ?? 500, { "Cache-Control": "no-store" });
    }
  },
};
