/** The public API (public/_worker.js), run as Cloudflare runs it: a request in, a response out, files from ASSETS. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import worker, { ENDPOINTS } from "../../../public/_worker.js";

const read = (path: string) => readFileSync(join(process.cwd(), "public", path), "utf-8");
const ASSETS = {
  fetch: async (url: URL) => {
    if (url.pathname === "/version.json") return new Response('{"commit":"abc123"}');
    return new Response(read(url.pathname));
  },
};
const call = (path: string, init?: RequestInit): Promise<Response> =>
  worker.fetch(new Request(`https://lab.test${path}`, init), { ASSETS });
const results = JSON.parse(read("data/finrel-results.json"));
const recorded = JSON.parse(read("data/episodes.json"));

describe("public API", () => {
  it("answers every endpoint it lists", async () => {
    const example = { entries: results.entries[0].entry_id, experiments: "exp-001", episodes: recorded.episodes[0].id };
    for (const { path } of ENDPOINTS) {
      const kind = path.split("/")[3] as keyof typeof example;
      const res = await call(path.replace("{id}", example[kind]));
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

  it("is read-only", async () => {
    expect((await call("/api/v1/suites", { method: "POST", body: "{}" })).status).toBe(405);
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
