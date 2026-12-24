import { describe, expect, it } from "vitest";
import content from "../content.json";
import { collect, line, restore, Stop, type Typed } from "../answers";

const NOW = "2026-12-24T10:00:00.000Z", IDS = content.tasks.map((t) => t.id), TIERS = content.tiers.map((t) => t.id);
const typed = (change: Partial<Typed> = {}): Typed => ({ ...restore(null, IDS, TIERS).typed, ...change });
const tasks = (some: Record<string, [string, string]>) => ({ ...typed().tasks, ...Object.fromEntries(Object.entries(some).map(([id, [value, note]]) => [id, { value, note }])) }) as Typed["tasks"];
const weights = (...n: string[]) => Object.fromEntries(TIERS.map((t, i) => [t, n[i]]));

describe("collect: the rules of the kit's own page", () => {
  it("keeps what was answered and cleans the notes", () => {
    const out = collect(typed({ tasks: tasks({ [IDS[0]]: ["yes", ""], [IDS[1]]: ["no", "tab\tvertical\x0btab, half \ud800, अ 😀"] }), weights: weights("10", "6", "3", "2.5", "0") }), content, NOW);
    expect(out).toEqual({
      schema: "finrel-review-answers/0.1", spec_id: content.spec_id, spec_sha256: content.spec_sha256, saved_at: NOW,
      tasks: { [IDS[0]]: { value: "yes", note: "" }, [IDS[1]]: { value: "no", note: "tab\tvertical tab, half  , अ 😀" } },
      severity_weights: { taxonomy: "finrel-taxonomy/0.2", note: "", value: { T1: 10, T2: 6, T3: 3, T4: 2.5, T5: 0 } } });
  });

  it("leaves part 2 out when nothing is typed there", () => {
    expect(collect(typed({ tasks: tasks({ [IDS[3]]: ["with_changes", "x"] }) }), content, NOW).severity_weights).toBeNull();
  });

  it.each([
    ["nothing at all", {}, IDS[0]],
    ["a note without an answer", { tasks: tasks({ [IDS[4]]: ["", "a note alone"] }) }, IDS[4]],
    ["a note on part 2 alone", { note: "x" }, "T1"],
    ["one number missing", { weights: weights("1", "1", "", "1", "1") }, "T3"],
    ["a space for a number", { weights: weights("1", "1", " ", "1", "1") }, "T3"],
    ["less than 0", { weights: weights("1", "1", "-1", "1", "1") }, "T3"],
    ["a half-typed number", { weights: weights("1", "1e", "1", "1", "1") }, "T2"],
    ["a comma", { weights: weights("2,5", "1", "1", "1", "1") }, "T1"],
    ["infinity", { weights: weights("1", "1", "1", "1", "1e999") }, "T5"],
    ["only zeros", { weights: weights("0", "0", "0", "0", "0") }, "T1"],
    ["a sum that is too large", { weights: weights("1e308", "1e308", "1e308", "1e308", "1e308") }, "T1"],
  ] as [string, Partial<Typed>, string][])("stops at %s and says where", (_, change, at) => {
    const got = () => collect(typed(change), content, NOW);
    expect(got).toThrow(Stop);
    try { got(); } catch (e) { expect((e as Stop).at).toBe(at); }
  });

  it("makes one clean line of a name", () => {
    expect(line(" Asha\u0000 \n Example\tBank\ud800 \u202e")).toBe("Asha Example Bank");
  });
});

describe("restore", () => {
  it("gives back what was kept", () => {
    const kept = { name: "Example Bank", role: "payments", typed: typed({ tasks: tasks({ [IDS[2]]: ["no", "why"] }), weights: weights("1e", "", "3", "", ""), note: "n" }),
      sent: { body: '{"answers":{"saved_at":"2026"}}', tried: true, saved_at: "" } };
    expect(restore(JSON.stringify(kept), IDS, TIERS)).toEqual(kept);
  });

  it.each(["", "null", "{broken", "[]", "5", JSON.stringify({ name: 5, typed: { tasks: { [IDS[0]]: { value: "constructor", note: null }, gone: { value: "yes", note: "" } }, weights: [] }, sent: { body: 1 } }), '{"sent":{"body":"{"}}'])(
    "takes %j for an empty page", (kept) => {
      expect(restore(kept, IDS, TIERS)).toEqual(restore(null, IDS, TIERS));
    });
});
