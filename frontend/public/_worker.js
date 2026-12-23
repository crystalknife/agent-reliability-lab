/**
 * The lab's public API: Cloudflare Pages runs this file next to the static site (docs/deployment/PUBLIC_API.md).
 *
 * Read-only. It serves the committed result files as JSON and replays recorded episodes as server-sent events. It has
 * no storage, no secrets and no user data. _routes.json sends only /api/v1 here: every other request is a static file,
 * which costs no function call, so the site stays up when the free plan's daily calls are used up.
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
    entries: entries
      .map(({ entry_id, title, spec_id, agent, evidence_grade, verification, submitted, episodes, headline }) =>
        ({ entry_id, title, suite: spec_id, agent, evidence_grade, verification, submitted, episodes, headline }))
      .sort((a, b) => a.suite.localeCompare(b.suite, "en") || a.title.localeCompare(b.title, "en")),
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

async function answer(request, env) {
  const url = new URL(request.url);
  const [kind, id, action, ...rest] = url.pathname.replace(/^\/api\/v1\/?/, "").replace(/\/$/, "").split("/").map(decodeURIComponent);
  const data = (name) => load(env, url, `/data/${name}`);
  if (rest.length === 0) {
    if (kind === "" && !id) return json({ name: "Agent Reliability Lab API", version: "1", read_only: true, endpoints: ENDPOINTS });
    if (kind === "health" && !id) {
      const version = await load(env, url, "/version.json").catch(() => ({}));   // stamped by CI, absent in development
      return json({ status: "ok", commit: version.commit ?? null, time: new Date().toISOString() }, 200, { "Cache-Control": "no-store" });
    }
    if (kind === "suites" && !id) return json({ suites: (await data("finrel-results.json")).specs });
    if (kind === "leaderboard" && !id) return json(leaderboard(await data("finrel-results.json"), url.searchParams));
    if (kind === "entries" && id && !action) return json(find((await data("finrel-results.json")).entries, id, "entry"));
    if (kind === "experiments" && !action) {
      const list = await data("manifest.json");
      if (!id) return json({ experiments: list });
      const { files: file, ...experiment } = find(list, id, "experiment");
      return json({ experiment, trials: await data(file.rows) });
    }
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
    if (request.method !== "GET" && request.method !== "HEAD") {
      return json({ error: "this API is read-only" }, 405, { Allow: "GET, HEAD, OPTIONS", "Cache-Control": "no-store" });
    }
    try {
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
