import { describe, expect, it } from "vitest";
import type { Answers } from "../answers";
import { deliver, receiver, submission } from "../deliver";

const URL_ = "https://script.google.com/macros/s/TEST-id_1/exec", AT = "2026-12-24T05:15:00Z";
const ANSWERS: Answers = { schema: "finrel-review-answers/0.1", spec_id: "s", spec_sha256: "0", saved_at: "2026-12-24T05:00:00.000Z", tasks: { a: { value: "yes", note: "" } }, severity_weights: null };
const WHO = { name: "Example Bank", role: "", website: "" }, LABELS = { a: "1. Pay one invoice" };
const BODY = submission(WHO, LABELS, ANSWERS, undefined, "id-1");

/** A receiver that gives these answers in turn: an object, "lost" or a page that is not JSON. */
function run(answers: unknown[], tried = false) {
  const calls: { method: string; url: string; body: unknown }[] = [], said: string[] = [];
  const net = (async (url: string, init: RequestInit) => {
    calls.push({ method: init.method ?? "GET", url, body: init.body });
    expect(init).toMatchObject({ redirect: "follow", credentials: "omit", referrerPolicy: "no-referrer" });
    const next = answers.shift();
    if (next === "lost") throw new TypeError("Failed to fetch");
    return new Response(typeof next === "string" ? next : JSON.stringify(next));
  }) as typeof fetch;
  return deliver(URL_, BODY, tried, (now) => said.push(now), { net, wait: 0 }).then((out) => ({ out, said, posts: calls.filter((c) => c.method === "POST"), asked: calls.filter((c) => c.method === "GET"), calls }));
}
const OK = { ok: true, submission_id: "id-1", saved_at: AT, title: "t" };
const THERE = { ...OK, found: true }, ABSENT = { ok: true, found: false, submission_id: "id-1" };

describe("submission", () => {
  it("has exactly the fields of the contract, and the name stays outside the answers", () => {
    expect(JSON.parse(BODY)).toEqual({ schema: "finrel-review-submission/0.1", submission_id: "id-1", name: "Example Bank", role: "", website: "", labels: LABELS, answers: ANSWERS });
  });

  it("keeps the id and the time of the same answers, and takes a new id for others", () => {
    const later = { ...ANSWERS, saved_at: "2026-12-24T09:00:00.000Z" };
    expect(submission(WHO, LABELS, later, BODY, "id-2")).toBe(BODY);
    for (const other of [submission({ ...WHO, name: "B" }, LABELS, later, BODY, "id-2"), submission(WHO, LABELS, { ...later, tasks: { a: { value: "no", note: "" } } }, BODY, "id-2")]) {
      expect(JSON.parse(other)).toMatchObject({ submission_id: "id-2", answers: { saved_at: later.saved_at } });
    }
  });
});

describe("deliver", () => {
  it("sends once as plain text when the answer comes", async () => {
    const { out, calls } = await run([OK]);
    expect(out).toEqual({ state: "saved", saved_at: AT });
    expect(calls).toEqual([{ method: "POST", url: URL_, body: BODY }]);
  });

  it.each([["lost"], ["<!doctype html>an error page"], [{ ok: true, submission_id: "id-9" }], [null], [{}]])(
    "after %j it asks, and does not send again what is there", async (first) => {
      const { out, posts, asked, said } = await run([first, THERE]);
      expect(out).toEqual({ state: "saved", saved_at: AT });
      expect(posts.length).toBe(1);
      expect(asked.map((c) => c.url)).toEqual([`${URL_}?submission_id=id-1`]);
      expect(said).toEqual(["sending", "checking"]);
    });

  it("sends the same text again only when it is not there", async () => {
    const { out, calls } = await run(["lost", ABSENT, OK]);
    expect(out.state).toBe("saved");
    expect(calls.map((c) => c.method)).toEqual(["POST", "GET", "POST"]);
    expect(calls[2].body).toBe(BODY);
  });

  it.each([[["lost", "lost"], 1], [["lost", { ok: false, error: "busy" }], 1], [["lost", { ...THERE, submission_id: "id-9" }], 1], [["lost", ABSENT, "lost", "lost"], 2], [["lost", ABSENT, "lost", ABSENT], 2]])(
    "%j leaves it unknown and stops", async (answers, posts) => {
      const got = await run([...answers as unknown[]]);
      expect(got.out).toEqual({ state: "unknown" });
      expect(got.posts.length).toBe(posts);
    });

  it("asks first when an earlier try may have arrived", async () => {
    expect((await run([THERE], true)).posts.length).toBe(0);
    expect((await run([ABSENT, OK], true)).calls.map((c) => c.method)).toEqual(["GET", "POST"]);
  });

  it("passes a refusal on with its code", async () => {
    expect((await run([{ ok: false, error: "daily_limit" }])).out).toEqual({ state: "refused", error: "daily_limit" });
  });

  it("does not wait for ever", async () => {
    const net = ((_: string, init: RequestInit) => new Promise((_ok, no) => init.signal!.addEventListener("abort", () => no(init.signal!.reason)))) as typeof fetch;
    expect(await deliver(URL_, BODY, false, () => {}, { net, limit: 10, wait: 0 })).toEqual({ state: "unknown" });
  });
});

describe("receiver", () => {
  it("takes only the address of a Google script, and a local one only in the dev server", () => {
    expect(receiver(URL_, false)).toBe(URL_);
    for (const bad of [undefined, "", "https://script.google.com/macros/s/x/dev", `${URL_}?a=1`, "https://script.google.com.example.org/macros/s/x/exec", "http://script.google.com/macros/s/x/exec", "javascript:alert(1)"]) {
      expect(receiver(bad, true)).toBe("");
    }
    expect(receiver("http://127.0.0.1:9000/exec", false)).toBe("");
    expect(receiver("http://127.0.0.1:9000/exec", true)).toBe("http://127.0.0.1:9000/exec");
  });
});
