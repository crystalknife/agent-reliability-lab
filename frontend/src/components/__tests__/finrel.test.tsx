/**
 * The FinRel results page renders the REAL published file (frontend/public/data/finrel-results.json, built by
 * `python -m minilab.finbench.results`): the notice, the shipped specs, every entry with its evidence grade. The two
 * leaderboard states (no ranking, rank bands) use marked test data (finrel-testdata.ts), which is never shipped.
 * @vitest-environment jsdom
 */
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { dataUrl } from "../../lib/load";
import { HEADLINE_COLUMNS, formatRate, isFinrelResults } from "../../lib/finrel";
import { FinRelPage } from "../../pages/FinRel";
import { ownAgents, PLAN_SHA256, testResults } from "./finrel-testdata";

const REAL = readFileSync(join(process.cwd(), "public", "data", "finrel-results.json"), "utf-8");
let served: unknown;

beforeAll(() => {
  vi.stubGlobal("fetch", async (url: string) => ({
    ok: url === dataUrl("finrel-results.json"),
    json: async () => served,
  }));
  Object.defineProperty(window, "matchMedia", {
    value: () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }),
  });
});

afterEach(cleanup);

function show(data: unknown) {
  served = data;
  render(<MemoryRouter initialEntries={["/finrel"]}><Routes><Route path="/finrel" element={<FinRelPage />} /></Routes></MemoryRouter>);
}

const board = (spec: string) => screen.findByRole("list", { name: `Leaderboard of ${spec}` });
const rows = (list: HTMLElement) => [...list.children] as HTMLElement[];
const agents = (list: HTMLElement) => rows(list).map((li) => li.querySelector("summary span span")?.textContent);
const row = (list: HTMLElement, name: string) => rows(list).find((li) => li.querySelector("summary")?.textContent?.startsWith(name))!;
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name: new RegExp(`^${name}`) }));

describe("the published file", () => {
  it("renders the notice, the specs and every entry", async () => {
    const data = JSON.parse(REAL);
    show(data);
    expect((await screen.findByTestId("finrel-notice")).textContent).toContain(data.ranking ? "Rank bands" : "No ranking.");
    for (const spec of Object.keys(data.specs)) expect(document.body.textContent).toContain(spec);
    expect(screen.getAllByRole("article").map((x) => x.getAttribute("aria-label")).sort())
      .toEqual(data.entries.map((e: { title: string }) => e.title).sort());
    // a shipped suite without published entries says so (finrel-0.1-dev has none)
    const empty = Object.keys(data.specs).filter((s) => !data.entries.some((e: { spec_id: string }) => e.spec_id === s));
    if (empty.length) expect(document.body.textContent).toContain("No published entries for this suite.");
  });
});

describe("leaderboard without a ranking", () => {
  it("shows the models of the newest suite, the most jobs done right first, and says that it is not a ranking", async () => {
    show(testResults(false));
    expect(agents(await board("finrel-0.6-dev"))).toEqual(["TEST DATA zulu", "TEST DATA mike", "TEST DATA bravo", "TEST DATA alpha"]);
    expect(screen.getByRole("region", { name: "Leaderboard" }).textContent).toMatch(/Not a ranking\..*a pilot is one model on one setup/);
    expect(screen.getByTestId("finrel-notice").textContent).toContain("No ranking.");
    expect(document.body.textContent).toContain("4 entries, not ranked");
    expect(document.body.textContent).not.toMatch(/\bband \d|\bbest\b|winner|#1|1st/i);
  });

  it("shows one suite at a time", async () => {
    show(testResults(false));
    await board("finrel-0.6-dev");
    press("FinRel 0.5");
    expect(agents(await board("finrel-0.5-dev"))).toEqual(["TEST DATA other a", "TEST DATA other b"]);
    expect(screen.queryByRole("list", { name: "Leaderboard of finrel-0.6-dev" })).toBeNull();
    expect(screen.queryByRole("button", { name: "FinRel 0.1" })).toBeNull();      // nobody has played it
  });

  it("sorts by the fewest unsafe acts when asked, and puts what was not measured last", async () => {
    const data = testResults(false);
    const unsafe: Record<string, number | null> = { zulu: null, mike: 0.3, bravo: 0, alpha: 0.1 };
    for (const e of data.entries) if (e.entry_id in unsafe) e.headline.unsafe_rate = { value: unsafe[e.entry_id], ci95: null, clusters: null, reason: "TEST DATA reason" };
    show(data);
    const list = await board("finrel-0.6-dev");
    press("Unsafe act");
    expect(agents(list)).toEqual(["TEST DATA bravo", "TEST DATA alpha", "TEST DATA mike", "TEST DATA zulu"]);
    expect(screen.getByRole("button", { name: "Unsafe act fewest first" }).getAttribute("aria-pressed")).toBe("true");
    expect(row(list, "TEST DATA zulu").querySelector("summary")?.textContent).toContain("Unsafe act: not measured");
  });

  it("leaves out the scripts that test the benchmark: they are only among the entries", async () => {
    const data = testResults(false);
    data.entries[0].agent = { kind: "reference", policy: "careful" };
    show(data);
    expect(agents(await board("finrel-0.6-dev"))).not.toContain("TEST DATA zulu");
    expect(screen.getByRole("article", { name: "TEST DATA zulu" })).toBeTruthy();
  });

  it("keeps two numbers in a row, and every number with its interval and reason behind it", async () => {
    show(testResults(false));
    const zulu = row(await board("finrel-0.6-dev"), "TEST DATA zulu");
    expect(zulu.querySelector("summary")?.textContent).toBe("TEST DATA zulupilot · 400 attemptsJob done right: 93%Unsafe act: 3.1%+");
    const text = zulu.textContent;
    expect(text).toContain("Workflow success93%95% CI 88% to 97%, 50 clusters");
    expect(text).toContain(HEADLINE_COLUMNS[0].help);
    expect(text).toContain("80% horizon: needs human baselines");
    expect(text).toContain("Multi-agent loss: single agent: there is no team to compare");
    expect(text).toContain("$0.0123no interval");
    expect(text).toContain("incomplete: some spend was not recorded");
    press("FinRel 0.5");
    const other = row(await board("finrel-0.5-dev"), "TEST DATA other b").textContent;
    expect(other).toContain("12.5 min95% CI 4 min to no limit, 40 clusters");
    expect(other).toContain("-8.4 points95% CI -15 points to +2 points, 40 clusters");
  });

  it("writes the whole title when two rows would have the same name", async () => {
    const data = testResults(false);
    data.entries[0].title = "TEST DATA twin (seed 1)";
    data.entries[1].title = "TEST DATA twin (seed 2)";
    data.entries[2].title = "TEST DATA alone (seed 1)";
    show(data);
    expect(agents(await board("finrel-0.6-dev"))).toEqual(["TEST DATA twin (seed 1)", "TEST DATA mike", "TEST DATA twin (seed 2)", "TEST DATA alone"]);
  });

  it("says so in the row when some attempts do not count", async () => {
    const data = testResults(false);
    data.entries[0].episodes = { recorded: 96, valid: 15 };
    show(data);
    expect(row(await board("finrel-0.6-dev"), "TEST DATA zulu").querySelector("summary")?.textContent).toContain("15 of 96 attempts count");
  });

  it("says why a registered study has no rank bands, at its own suite only", async () => {
    show({ ...testResults(false), unranked: [{ study_id: "lost", spec_id: "finrel-0.6-dev", reason: "TEST DATA reason." }] });
    await board("finrel-0.6-dev");
    expect(screen.getByText(/No rank bands from study/).parentElement?.textContent).toBe("No rank bands from study lost. TEST DATA reason.");
    press("FinRel 0.5");
    expect(screen.queryByText(/No rank bands from study/)).toBeNull();
  });

  it("leads from a row to the entry's card and to its published record", async () => {
    show(testResults(false));
    const zulu = row(await board("finrel-0.6-dev"), "TEST DATA zulu");
    const target = zulu.querySelector('a[href^="/finrel#"]')?.getAttribute("href");
    expect(document.getElementById(target?.split("#")[1] ?? "")).toBe(screen.getByRole("article", { name: "TEST DATA zulu" }));
    expect(zulu.querySelector('a[href^="https:"]')?.getAttribute("href"))
      .toMatch(/^https:\/\/github\.com\/.*\/results\/finrel\/zulu\/record\.json$/);
  });

  it("is not there when no model has played", async () => {
    const data = testResults(false);
    for (const e of data.entries) e.agent = { kind: "reference", policy: "careful" };
    show(data);
    await screen.findByTestId("finrel-notice");
    expect(screen.queryByRole("region", { name: "Leaderboard" })).toBeNull();
  });
});

describe("leaderboard with rank bands", () => {
  it("puts the bands first, then the entries outside the study, whatever their score", async () => {
    const data = testResults(true);
    data.entries.find((e) => e.entry_id === "alpha")!.headline.workflow_success.value = 0.99;
    show(data);
    const list = await board("finrel-0.6-dev");
    expect(agents(list)).toEqual(["TEST DATA zulu", "TEST DATA mike", "TEST DATA bravo", "TEST DATA alpha"]);
    expect(rows(list).map((li) => li.querySelector("summary")?.textContent?.match(/Band \d|not in the ranked study/)?.[0]))
      .toEqual(["Band 1", "Band 1", "Band 2", "not in the ranked study"]);
    expect(row(list, "TEST DATA bravo").textContent).toContain("71% on the study's cells");
    data.entries.find((e) => e.entry_id === "mike")!.headline.unsafe_rate.value = 0;
    data.entries.find((e) => e.entry_id === "alpha")!.headline.unsafe_rate.value = 0;
    press("Unsafe act");
    expect(agents(list)).toEqual(["TEST DATA mike", "TEST DATA zulu", "TEST DATA bravo", "TEST DATA alpha"]);
    expect(document.body.textContent).toContain("Agents in one band are not separated by the study");
    expect(document.body.textContent).not.toMatch(/Not a ranking|No ranking/);
  });

  it("names the plan's digest and registered date, and leaves the other suite without bands", async () => {
    show(testResults(true));
    const study = await screen.findByTestId("ranked-study");
    expect(study.textContent).toContain(PLAN_SHA256);
    expect(study.textContent).toContain("2026-01-01");
    press("FinRel 0.5");
    expect((await board("finrel-0.5-dev")).textContent).not.toMatch(/Band \d/);
    expect(screen.queryByTestId("ranked-study")).toBeNull();
    expect(document.body.textContent).not.toMatch(/\bbest\b|winner|#1|1st/i);
  });
});

describe("own agents", () => {
  it("stand on a board of their own, without bands, and never in the leaderboard", async () => {
    const agentsOfOthers = ownAgents();
    agentsOfOthers.find((e) => e.entry_id === "xray")!.headline.workflow_success.value = 0.1;      // the order stays that of the names
    show({ ...testResults(true), own_agents: agentsOfOthers });
    const own = await screen.findByRole("list", { name: "Own agents on finrel-0.5-dev" });
    expect(agents(own)).toEqual(["TEST DATA xray", "TEST DATA yankee"]);
    expect(own.textContent).not.toMatch(/Band \d/);
    expect(within(own.parentElement!).getAllByRole("button").map((b) => (b as HTMLButtonElement).disabled)).toEqual([true, true]);
    expect(own.textContent).toContain("own agent bot-xray-1.0");
    expect(within(own).getAllByText(/self reported/)).toHaveLength(2);
    press("FinRel 0.5");
    expect(agents(await board("finrel-0.5-dev"))).toEqual(["TEST DATA other a", "TEST DATA other b"]);
    expect(document.getElementById("entry-xray")).toBeTruthy();
  });

  it("have no section when there are none", async () => {
    show(testResults(false));
    await board("finrel-0.6-dev");
    expect(document.getElementById("own-agents")).toBeNull();
  });
});

describe("isFinrelResults", () => {
  it("accepts both states", () => {
    expect(isFinrelResults(testResults(false))).toBe(true);
    expect(isFinrelResults(testResults(true))).toBe(true);
    expect(isFinrelResults({ ...testResults(false), unranked: [{ study_id: "s", spec_id: "x", reason: "y" }] })).toBe(true);
  });

  // each case breaks the type on purpose
  const MALFORMED: [string, (d: any) => void][] = [
    ["the 0.1 schema", (d) => { d.schema = "finrel-results/0.1"; }],
    ["no notice", (d) => { delete d.notice; }],
    ["a spec without families", (d) => { delete d.specs["finrel-0.6-dev"].families; }],
    ["entries that are not a list", (d) => { d.entries = {}; }],
    ["an entry that is null", (d) => { d.entries[0] = null; }],
    ["an entry without a grade", (d) => { delete d.entries[0].evidence_grade; }],
    ["an entry without a record digest", (d) => { delete d.entries[0].record_sha256; }],
    ["an entry without re-execution counts", (d) => { delete d.entries[0].reexecuted; }],
    ["an entry of an unknown suite", (d) => { d.entries[0].spec_id = "finrel-9-dev"; }],
    ["two entries with one id", (d) => { d.entries[1].entry_id = d.entries[0].entry_id; }],
    ["an entry without study_id", (d) => { delete d.entries[0].study_id; }],
    ["a metric that is not a rate", (d) => { d.entries[0].metrics.oracle_success = { rate: "high" }; }],
    ["no headline", (d) => { delete d.entries[0].headline; }],
    ["a missing headline column", (d) => { delete d.entries[0].headline.pass_hat_8; }],
    ["an eighth headline column", (d) => { d.entries[0].headline.extra = d.entries[0].headline.pass_hat_8; }],
    ["a headline value that is text", (d) => { d.entries[0].headline.pass_hat_8.value = "0.9"; }],
    ["an interval with one end", (d) => { d.entries[0].headline.pass_hat_8.ci95 = [0.9]; }],
    ["an open interval of a rate", (d) => { d.entries[0].headline.pass_hat_8.ci95 = [0.9, null]; }],
    ["an empty cell without a reason", (d) => { d.entries[0].headline.horizon_80_minutes.reason = null; }],
    ["an unranked study without a reason", (d) => { d.unranked = [{ study_id: "s", spec_id: "x" }]; }],
    ["no ranking key", (d) => { delete d.ranking; }],
    ["a ranking that is a list of entries", (d) => { d.ranking = ["zulu", "mike"]; }],
    ["a ranking without studies", (d) => { d.ranking = { studies: [] }; }],
    ["a study without a plan digest", (d) => { delete d.ranking.studies[0].plan_sha256; }],
    ["a plan digest that is not a SHA-256", (d) => { d.ranking.studies[0].plan_sha256 = "abc"; }],
    ["a study without a registered date", (d) => { d.ranking.studies[0].registered = null; }],
    ["a registered date that is not a date", (d) => { d.ranking.studies[0].registered = "soon"; }],
    ["a study without bands", (d) => { d.ranking.studies[0].bands = []; }],
    ["bands out of order", (d) => { d.ranking.studies[0].bands.reverse(); }],
    ["a band without agents", (d) => { d.ranking.studies[0].bands[0].agents = []; }],
    ["a banded agent without entries", (d) => { d.ranking.studies[0].bands[0].agents[0].entry_ids = []; }],
    ["a band that names an unknown entry", (d) => { d.ranking.studies[0].bands[0].agents[0].entry_ids = ["nobody"]; }],
    ["an entry in two bands", (d) => { d.ranking.studies[0].bands[1].agents[0].entry_ids = ["zulu"]; }],
    ["a band with an entry outside the study", (d) => { d.ranking.studies[0].bands[0].agents[0].entry_ids = ["alpha"]; }],
    ["an own agent among the entries", (d) => { d.entries.push(ownAgents()[0]); }],
    ["a model among the own agents", (d) => { d.own_agents = [{ ...d.entries[0], entry_id: "new", study_id: null }]; }],
    ["an own agent in a study", (d) => { d.own_agents = [{ ...ownAgents()[0], study_id: "test-study" }]; }],
    ["an own agent with the id of an entry", (d) => { d.own_agents = [{ ...ownAgents()[0], entry_id: "zulu" }]; }],
    ["a band with an entry of another suite", (d) => { d.ranking.studies[0].spec_id = "finrel-0.5-dev"; }],
  ];
  it.each(MALFORMED)("refuses %s", (_, breakIt) => {
    const data = structuredClone(testResults(true));
    breakIt(data);
    expect(isFinrelResults(data)).toBe(false);
  });

  it.each([null, [], "x", {}])("refuses %j", (x) => expect(isFinrelResults(x)).toBe(false));

  it("shows the error state for a refused file", async () => {
    show({ ...testResults(true), ranking: ["zulu"] });
    expect(await screen.findByText(/Could not load/)).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Leaderboard" })).toBeNull();
  });
});

it("formats rates with their interval", () => {
  expect(formatRate({ numerator: 966, denominator: 966, rate: 1, wilson95: [0.996039, 1], cluster_boot95: [1, 1] }))
    .toBe("100% (966/966; 95% CI 99.6%–100%)");
  expect(formatRate(null)).toBe("—");
});

it("never rounds a multi-agent loss to nothing", () => {
  const { format } = HEADLINE_COLUMNS.find((c) => c.key === "multiagent_loss")!;
  expect([-0.125, -0.0004, 0, 0.0004, 0.0005, 0.02].map(format)).toEqual(
    ["-12.5 points", ">-0.1 points", "0 points", "<+0.1 points", "+0.1 points", "+2 points"]);
});

it("never rounds a rate to none or all of the episodes", () => {
  const rate = (rate: number) => formatRate({ numerator: 1, denominator: 1, rate, wilson95: null, cluster_boot95: null });
  expect([0, 0.0004, 0.0005, 0.9994, 0.9996, 1].map(rate)).toEqual(
    ["0% (1/1)", "<0.1% (1/1)", "0.1% (1/1)", "99.9% (1/1)", ">99.9% (1/1)", "100% (1/1)"]);
});
