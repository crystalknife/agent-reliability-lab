/** The public API (public/_worker.js), run as Cloudflare runs it: a request in, a response out, files from ASSETS. */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { afterEach, describe, expect, it, vi } from "vitest";
import worker, { ENDPOINTS } from "../../../public/_worker.js";

const read = (path: string) => readFileSync(join(process.cwd(), "public", path), "utf-8");
const ASSETS = {
  fetch: async (url: URL) => {
    if (url.pathname === "/version.json") return new Response('{"commit":"abc123"}');
    return new Response(read(url.pathname));
  },
};

/** D1's prepared statements over a real SQLite database, made from the file that the hosted one is made from. */
function d1() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(join(process.cwd(), "..", "scripts", "d1", "live_runs.sql"), "utf-8"));
  const prepare = (sql: string) => {
    const statement = db.prepare(sql);
    let values: (string | number)[] = [];
    const query = {
      bind(...v: (string | number)[]) { values = v; return query; },
      first: async () => statement.get(...values) ?? null,
      all: async () => ({ results: statement.all(...values) }),
      run: async () => { statement.run(...values); },
    };
    return query;
  };
  return { prepare };
}
const KEY = "k".repeat(43);
const LIVE_KEY_SHA256 = createHash("sha256").update(KEY).digest("hex");
const run = JSON.parse(readFileSync(join(process.cwd(), "..", "tests", "fixtures", "live_run.json"), "utf-8"));   // from the Python publisher
const runId: string = run.experiment.experiment_id;

type Env = { LIVE?: unknown; LIVE_KEY_SHA256?: string };
const call = (path: string, init?: RequestInit, env: Env = {}): Promise<Response> =>
  worker.fetch(new Request(`https://lab.test${path}`, init), { ASSETS, ...env });
const send = (env: Env, body: unknown = run, { id = runId, key = KEY, method = "PUT" } = {}) =>
  call(`/api/v1/live/${id}`, { method, headers: { Authorization: `Bearer ${key}` },
    ...(method === "PUT" ? { body: typeof body === "string" ? body : JSON.stringify(body) } : {}) }, env);
const results = JSON.parse(read("data/finrel-results.json"));
const recorded = JSON.parse(read("data/episodes.json"));

describe("public API", () => {
  it("answers every endpoint it lists", async () => {
    const example = { entries: results.entries[0].entry_id, experiments: "exp-001", episodes: recorded.episodes[0].id, live: runId };
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    await send(env);
    for (const { path } of ENDPOINTS) {
      const kind = path.split("/")[3] as keyof typeof example;
      const res = await call(path.replace("{id}", example[kind]), {}, env);
      expect(res.status, path).toBe(200);
      expect(res.headers.get("X-Content-Type-Options"), path).toBe("nosniff");
      expect(res.headers.get("Access-Control-Allow-Origin"), path).toBe("*");
      await res.body?.cancel();
    }
    expect((await (await call("/api/v1")).json()).endpoints).toEqual(ENDPOINTS);
    expect((await (await call("/api/v1/health")).json()).commit).toBe("abc123");
  });

  it("keeps the leaderboard unranked, and filters it", async () => {
    const all = await (await call("/api/v1/leaderboard")).json();
    expect(all.entries).toHaveLength(results.entries.length);
    expect(all.ranking).toEqual(results.ranking);
    expect(all.notice).toBe(results.notice);
    const models = await (await call("/api/v1/leaderboard?suite=finrel-0.2-dev&agent=model")).json();
    expect(models.entries.length).toBeGreaterThan(0);
    for (const e of models.entries) expect([e.suite, e.agent.kind]).toEqual(["finrel-0.2-dev", "model"]);
  });

  it("lists people's own agents apart from the entries, and finds one by its id", async () => {
    const own = { ...results.entries[0], entry_id: "own-x", agent: { kind: "own", model_id: "x-1.0" }, evidence_grade: "self_reported" };
    const env = { ASSETS: { fetch: async () => new Response(JSON.stringify({ ...results, own_agents: [own] })) } };
    vi.resetModules();                                       // the worker keeps the files it has read
    const { default: fresh } = await import("../../../public/_worker.js");
    const get = async (path: string) => (await fresh.fetch(new Request(`https://lab.test/api/v1/${path}`), env)).json();
    const all = await get("leaderboard");
    expect(all.entries).toHaveLength(results.entries.length);
    expect(all.own_agents.map((e: { entry_id: string }) => e.entry_id)).toEqual(["own-x"]);
    expect((await get("entries/own-x")).evidence_grade).toBe("self_reported");
    expect(await (await call("/api/v1/leaderboard")).json()).not.toHaveProperty("own_agents");
  });

  it.each([
    ["/api/v1/nothing", 404], ["/api/v1/entries/none", 404], ["/api/v1/episodes/none/stream", 404],
    ["/api/v1/experiments/..%2F..%2Fversion", 404], ["/api/v1/experiments/exp-001/more/still", 404],
    ["/api/v1/entries/constructor", 404], ["/api/v1/%E0%A4%A", 400],
    ["/api/v1/leaderboard?suite=none", 400], ["/api/v1/leaderboard?constructor=x", 400],
    [`/api/v1/episodes/${recorded.episodes[0].id}/stream?pace=1`, 400],
  ])("refuses %s with %i and a reason", async (path, status) => {
    const res = await call(path);
    expect(res.status).toBe(status);
    expect(typeof (await res.json()).error).toBe("string");
  });

  it("is read-only but for live runs", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    for (const path of ["/api/v1/suites", "/api/v1/live", `/api/v1/live/${runId}/more`]) {
      for (const method of ["POST", "PUT", "DELETE"]) expect((await call(path, { method }, env)).status, `${method} ${path}`).toBe(405);
    }
    expect((await call(`/api/v1/live/${runId}`, { method: "POST" }, env)).status).toBe(405);
    expect((await call("/api/v1/suites", { method: "OPTIONS" })).status).toBe(204);
    const head = await call("/api/v1/suites", { method: "HEAD" });
    expect([head.status, await head.text()]).toEqual([200, ""]);
  });

  it("hides the reason of an internal error", async () => {
    const res = await worker.fetch(new Request("https://lab.test/api/v1/experiments/exp-004b"),
      { ASSETS: { fetch: async () => { throw new Error("secret detail"); } } });
    expect(res.status).toBe(500);
    expect(await res.text()).not.toContain("secret detail");
  });

  it("streams an episode step by step, and goes on after the last event a client had", async () => {
    const episode = recorded.episodes.find((e: { id: string }) => e.id === "lookalike.careful");
    const events = (text: string) => text.trim().split("\n\n").map((block) => {
      const [id, event, data] = block.split("\n").map((line) => line.slice(line.indexOf(": ") + 2));
      return { id: Number(id), event, data: JSON.parse(data) };
    });
    const all = events(await (await call(`/api/v1/episodes/${episode.id}/stream?pace=50`)).text());
    expect(all.slice(0, -1).map((e) => e.data)).toEqual(episode.steps);
    expect(all.at(-1)).toMatchObject({ event: "end", data: { id: episode.id, outcome: "success" } });
    const again = (last: number) =>
      call(`/api/v1/episodes/${episode.id}/stream?pace=50`, { headers: { "Last-Event-ID": String(last) } });
    expect(events(await (await again(1)).text())).toEqual(all.slice(2));
    expect((await again(all.length - 1)).status).toBe(204);
  });
});

describe("live runs", () => {
  afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

  it("shows a run as it was sent, replaces it with the next update, and removes it", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const running = { ...run, experiment: { ...run.experiment, status: "running" }, outcomes: "PPU" };
    expect((await send(env, running)).status).toBe(204);
    expect((await (await call(`/api/v1/live/${runId}`, {}, env)).json()).outcomes).toBe("PPU");
    await send(env);
    const list = await (await call("/api/v1/live", {}, env)).json();
    expect([list.publishing, list.experiments.length, list.experiments[0].status]).toEqual([true, 1, "completed"]);
    const res = await call(`/api/v1/live/${runId}`, {}, env);
    expect(res.headers.get("Cache-Control")).toBe("no-store");
    const { server_time, experiment, ...detail } = await res.json();
    expect(detail).toEqual({ analytics: run.analytics, trials: run.trials, outcomes: run.outcomes });
    expect(experiment).toEqual(run.experiment);
    expect(Math.abs(server_time - Date.now() / 1000)).toBeLessThan(5);
    expect((await send(env, null, { method: "DELETE" })).status).toBe(204);
    expect((await call(`/api/v1/live/${runId}`, {}, env)).status).toBe(404);
  });

  it("says so when a running run went silent, and leaves a finished one alone", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const second = { ...run, experiment: { ...run.experiment, experiment_id: "other", status: "running", created_at: 1 } };
    await send(env);
    await send(env, second, { id: "other" });
    vi.advanceTimersByTime(121_000);
    const { experiments } = await (await call("/api/v1/live", {}, env)).json();
    expect(experiments.map((e: { experiment_id: string; stale: boolean }) => [e.experiment_id, e.stale])).toEqual([[runId, false], ["other", true]]);
    expect(experiments[1].stale_reason).toContain("no update for 121 s");
  });

  it("believes a sender that says its run went silent", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const mark = { status: "running", stale: true, stale_reason: "no update for 7200 s" };
    await send(env, { ...run, experiment: { ...run.experiment, ...mark } });
    expect((await (await call("/api/v1/live", {}, env)).json()).experiments[0]).toMatchObject(mark);
  });

  it("keeps a run down that was taken down, although its sender goes on", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    await send(env);
    await send(env, null, { method: "DELETE" });
    expect((await send(env)).status).toBe(410);
    expect((await call(`/api/v1/live/${runId}`, {}, env)).status).toBe(404);
    expect((await (await call("/api/v1/live", {}, env)).json()).experiments).toEqual([]);
  });

  it("keeps a run down that was taken down before its first update arrived", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    expect((await send(env, null, { method: "DELETE" })).status).toBe(204);
    expect((await send(env)).status).toBe(410);
    expect((await call(`/api/v1/live/${runId}`, {}, env)).status).toBe(404);
  });

  it("takes only runs of public tasks, whoever sends them", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const as = (config: object) => send(env, { ...run, experiment: { ...run.experiment, config: { ...run.experiment.config, ...config } } });
    const minibank = { framework: "langchain", suite: null, suite_sha256: null };
    for (const config of [{ suite_sha256: "0".repeat(64) }, { suite: "finrel-0.2-dev" }, { suite: "secret" }, { suite: "__proto__", suite_sha256: null },
      minibank, { ...minibank, task_ids: [] }, { ...minibank, task_ids: ["waiver-c101", "secret"] }]) {
      expect((await as(config)).status, JSON.stringify(config)).toBe(400);
    }
    expect((await as({ ...minibank, task_ids: ["waiver-c101"] })).status).toBe(204);
  });

  it("takes only the fields it knows, and no text where a name or a number belongs", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const { experiment, analytics, trials } = run;
    const trial = (change: object) => ({ ...run, trials: [{ ...trials[0], ...change }] });
    const call1 = trials[0].tool_activity[0];
    for (const [why, body] of Object.entries({
      run: { ...run, prompt: "x" },
      experiment: { ...run, experiment: { ...experiment, prompt: "x" } },
      config: { ...run, experiment: { ...experiment, config: { ...experiment.config, prompt: "x" } } },
      "a list in config": { ...run, experiment: { ...experiment, config: { ...experiment.config, label: ["x"] } } },
      manifest: { ...run, experiment: { ...experiment, config: { ...experiment.config, manifest: { argv: "x" } } } },
      analytics: { ...run, analytics: { ...analytics, answers: ["x"] } },
      "a task": { ...run, analytics: { ...analytics, by_task: [{ ...analytics.by_task[0], prompt: "x" }] } },
      "an object in a trial": trial({ failure: { answer: "x" } }),
      "a sentence in a trial": trial({ failure: "word ".repeat(30) }),
      "a call's arguments": trial({ tool_activity: [{ ...call1, args: "x" }] }),
      "an object in a call": trial({ tool_activity: [{ ...call1, tool: { args: "x" } }] }),
      "calls that are no list": trial({ tool_activity: { answer: "x" } }),
    })) {
      expect((await send(env, body)).status, why).toBe(400);
    }
    expect((await send(env, trial({}))).status).toBe(204);
  });

  it("takes a run only with the key, and says nothing about the key", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    for (const key of ["", "short", "x".repeat(43), LIVE_KEY_SHA256, `${KEY}x`]) {
      const res = await send(env, run, { key });
      expect(res.status, key).toBe(401);
      expect(await res.text()).not.toContain(LIVE_KEY_SHA256);
      expect((await send(env, null, { key, method: "DELETE" })).status).toBe(401);
    }
    expect((await call(`/api/v1/live/${runId}`, { method: "PUT", body: "{}" }, env)).status).toBe(401);
    expect((await (await call("/api/v1/live", {}, env)).json()).experiments).toEqual([]);
  });

  it("works without a store, and takes nothing until a key is set", async () => {
    expect(await (await call("/api/v1/live")).json()).toMatchObject({ publishing: false, experiments: [] });
    expect((await call(`/api/v1/live/${runId}`)).status).toBe(404);
    for (const env of [{}, { LIVE_KEY_SHA256 }, { LIVE: d1() }, { LIVE: d1(), LIVE_KEY_SHA256: "" }]) {
      expect((await send(env)).status).toBe(503);
    }
  });

  it("answers 503 without the reason when the database fails", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const no = () => Promise.reject(new Error("D1_ERROR: daily limit"));
    const query = { bind: () => query, first: no, all: no, run: no };
    const env = { LIVE: { prepare: () => query }, LIVE_KEY_SHA256 };
    for (const res of [await call("/api/v1/live", {}, env), await call(`/api/v1/live/${runId}`, {}, env), await send(env)]) {
      expect(res.status).toBe(503);
      expect(await res.text()).not.toContain("D1_ERROR");
    }
  });

  const trial = (extra: object) => ({ ...run, trials: [{ ...run.trials[0], ...extra }] });
  const config = (extra: object) => ({ ...run, experiment: { ...run.experiment, config: { ...run.experiment.config, ...extra } } });
  it.each<[string, unknown, number]>([
    ["text that is not JSON", "{", 400],
    ["null", "null", 400],
    ["a run with another id", { ...run, experiment: { ...run.experiment, experiment_id: "x" } }, 400],
    ["an unknown status", { ...run, experiment: { ...run.experiment, status: "won" } }, 400],
    ["no totals", { ...run, analytics: null }, 400],
    ["a raw field in a trial", trial({ arguments: { amount: 1 } }), 400],
    ["more than 30 trials", { ...run, trials: Array(31).fill(run.trials[0]) }, 400],
    ["other letters", { ...run, outcomes: "PASS" }, 400],
    ["a path", config({ model: "C:\\models\\my.gguf" }), 400],
    ["a home folder", config({ label: "/home/me/run" }), 400],
    ["a path with an escaped letter", JSON.stringify(config({ label: "PATH" })).replace("PATH", "\\u002fhome/me/run"), 400],
    ["a key", config({ label: "sk-abcdefgh12345678" }), 400],
    ["a long text", trial({ failure: "x".repeat(301) }), 400],
    ["too much", { ...run, more: "x".repeat(600_000) }, 413],
  ])("refuses %s", async (_, body, status) => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    const res = await send(env, body);
    expect(res.status).toBe(status);
    expect(typeof (await res.json()).error).toBe("string");
    expect((await (await call("/api/v1/live", {}, env)).json()).experiments).toEqual([]);
  });

  it("takes a digest that was set through a pipe", async () => {
    expect((await send({ LIVE: d1(), LIVE_KEY_SHA256: `${LIVE_KEY_SHA256}\r\n` })).status).toBe(204);
  });

  it("drops what it does not know", async () => {
    const env = { LIVE: d1(), LIVE_KEY_SHA256 };
    await send(env, { ...run, notes: "anything" });
    expect(await (await call(`/api/v1/live/${runId}`, {}, env)).json()).not.toHaveProperty("notes");
  });
});
