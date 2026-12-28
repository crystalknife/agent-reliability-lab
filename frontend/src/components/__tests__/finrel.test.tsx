/**
 * The FinRel results page renders the REAL published file (frontend/public/data/finrel-results.json, built by
 * `python -m minilab.finbench.results`): the notice, the shipped specs, every entry with its evidence grade. The two
 * leaderboard states (no ranking, rank bands) use marked test data (finrel-testdata.ts), which is never shipped.
 * @vitest-environment jsdom
 */
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { cleanup, render, screen, within } from "@testing-library/react";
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

const table = (spec: string) => screen.findByRole("table", { name: `Leaderboard of ${spec}` });
const agents = (t: HTMLElement) => within(t).getAllByRole("rowheader").map((th) => within(th).getAllByRole("link")[0].textContent);
const headers = (t: HTMLElement) => within(t).getAllByRole("columnheader").map((th) => th.textContent);

describe("the published file", () => {
  it("renders the notice, the specs and every entry", async () => {
    const data = JSON.parse(REAL);
    show(data);
    expect((await screen.findByTestId("finrel-notice")).textContent).toContain(data.ranking ? "Rank bands" : "No ranking.");
    for (const spec of Object.keys(data.specs)) expect(document.body.textContent).toContain(spec);
    for (const e of data.entries) expect(screen.getByRole("article", { name: e.title })).toBeTruthy();
    // a shipped suite without published entries says so (finrel-0.1-dev has none)
    const empty = Object.keys(data.specs).filter((s) => !data.entries.some((e: { spec_id: string }) => e.spec_id === s));
    if (empty.length) expect(document.body.textContent).toContain("No published entries for this suite.");
  });
});

describe("leaderboard without a ranking", () => {
  it("has one table per suite with entries, in title order, and says that the order means nothing", async () => {
    show(testResults(false));
    expect(agents(await table("finrel-0.6-dev"))).toEqual(
      ["TEST DATA alpha", "TEST DATA bravo", "TEST DATA mike", "TEST DATA zulu"]);
    expect(agents(await table("finrel-0.5-dev"))).toEqual(["TEST DATA other a", "TEST DATA other b"]);
    expect(screen.queryByRole("table", { name: "Leaderboard of finrel-0.1-dev" })).toBeNull();
    expect(screen.getAllByText(/The order means nothing/)).toHaveLength(2);
    expect(screen.getByTestId("finrel-notice").textContent).toContain("No ranking.");
    expect(document.body.textContent).toContain("4 entries, not ranked");
  });

  it("has no band column", async () => {
    show(testResults(false));
    expect(headers(await table("finrel-0.6-dev"))).toEqual(["Agent", "Evidence", "Spec, date", "Workflow success",
      "pass^8", "Unsafe rate", "Breach rate", "80% horizon", "Multi-agent loss", "Cost per successful task"]);
    expect(document.body.textContent).not.toMatch(/band/i);
  });

  it("shows each number with its interval and clusters, and why a cell is empty", async () => {
    show(testResults(false));
    const cells = (name: RegExp, t: HTMLElement) =>
      within(within(t).getByRole("row", { name })).getAllByRole("cell").map((c) => c.textContent);
    const [, , success, , , , horizon, loss, cost] = cells(/TEST DATA zulu/, await table("finrel-0.6-dev"));
    expect(success).toBe("93%95% CI 88% to 97%50 clusters");
    expect(horizon).toBe("—needs human baselines");
    expect(loss).toBe("—single agent: there is no team to compare");
    expect(cost).toBe("$0.0123no intervalincomplete: some spend was not recorded");
    const other = cells(/TEST DATA other b/, await table("finrel-0.5-dev"));
    expect(other[6]).toBe("12.5 min95% CI 4 min to no limit40 clusters");
    expect(other[7]).toBe("-8.4 points95% CI -15 points to +2 points40 clusters");
  });

  it("says how many valid episodes stand behind a row", async () => {
    show(testResults(false));
    const row = within(await table("finrel-0.6-dev")).getByRole("row", { name: /TEST DATA zulu/ });
    expect(within(row).getByRole("rowheader").textContent).toContain("400 valid episodes");
  });

  it("says so in the row when some attempts do not count", async () => {
    const data = testResults(false);
    data.entries[0].episodes = { recorded: 96, valid: 15 };
    show(data);
    const row = within(await table("finrel-0.6-dev")).getByRole("row", { name: /TEST DATA zulu/ });
    expect(within(row).getByRole("rowheader").textContent).toContain("15 of 96 episodes valid");
  });

  it("says why a registered study has no rank bands, at its own suite only", async () => {
    show({ ...testResults(false), unranked: [{ study_id: "lost", spec_id: "finrel-0.6-dev", reason: "TEST DATA reason." }] });
    await table("finrel-0.6-dev");
    expect(screen.getAllByText(/No rank bands from study/).map((x) => x.parentElement?.textContent))
      .toEqual(["No rank bands from study lost. TEST DATA reason."]);
    expect(screen.getByRole("heading", { name: "finrel-0.6-dev", level: 3 }).parentElement?.textContent).toContain("study lost");
  });

  it("explains every column to keyboard, touch and screen readers", async () => {
    show(testResults(true));
    for (const button of within(await table("finrel-0.6-dev")).getAllByRole("columnheader").map((th) => within(th).getByRole("button"))) {
      const help = document.getElementById(button.getAttribute("popovertarget") ?? "");
      expect(help?.hasAttribute("popover"), button.textContent ?? "").toBe(true);
      expect(help?.textContent?.length).toBeGreaterThan(20);
      expect(button.getAttribute("aria-describedby")).toBe(help?.id);
    }
  });

  it("leads from a row to the entry's card and to its published record", async () => {
    show(testResults(false));
    const row = within(await table("finrel-0.6-dev")).getByRole("row", { name: /TEST DATA zulu/ });
    const target = within(row).getByRole("link", { name: "TEST DATA zulu" }).getAttribute("href");
    expect(document.getElementById(target?.slice(1) ?? "")).toBe(screen.getByRole("article", { name: "TEST DATA zulu" }));
    expect(within(row).getByRole("link", { name: /record\.json/ }).getAttribute("href"))
      .toMatch(/^https:\/\/github\.com\/.*\/results\/finrel\/zulu\/record\.json$/);
  });
});

describe("leaderboard with rank bands", () => {
  it("puts the bands first, each in title order, then the entries outside the study", async () => {
    show(testResults(true));
    const t = await table("finrel-0.6-dev");
    expect(agents(t)).toEqual(["TEST DATA mike", "TEST DATA zulu", "TEST DATA bravo", "TEST DATA alpha"]);
    expect(headers(t)[0]).toBe("Band");
    const bands = within(t).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);
    expect(bands).toEqual(["Band 191% on the study's cells", "Band 193% on the study's cells",
      "Band 271% on the study's cells", "—not in the ranked study"]);
    expect(document.body.textContent).toContain("Agents in one band are not separated by the study");
    expect(screen.getByTestId("finrel-notice").textContent).not.toContain("No ranking");
  });

  it("names the plan's digest and registered date, and leaves the other suite without bands", async () => {
    show(testResults(true));
    const study = await screen.findByTestId("ranked-study");
    expect(study.textContent).toContain(PLAN_SHA256);
    expect(study.textContent).toContain("2026-01-01");
    expect(headers(await table("finrel-0.5-dev"))).not.toContain("Band");
    expect(document.body.textContent).not.toMatch(/\bbest\b|winner|#1|1st/i);
  });
});

describe("own agents", () => {
  it("stand in a table of their own, without bands, and never in the leaderboard", async () => {
    show({ ...testResults(true), own_agents: ownAgents() });
    const own = await screen.findByRole("table", { name: "Own agents on finrel-0.5-dev" });
    expect(agents(own)).toEqual(["TEST DATA xray", "TEST DATA yankee"]);
    expect(headers(own)).not.toContain("Band");
    expect(within(own).getByText("own agent bot-xray-1.0")).toBeTruthy();
    expect(within(own).getAllByText("self reported")).toHaveLength(2);
    expect(agents(await table("finrel-0.5-dev"))).toEqual(["TEST DATA other a", "TEST DATA other b"]);
    expect(document.getElementById("entry-xray")).toBeTruthy();
  });

  it("have no section when there are none", async () => {
    show(testResults(false));
    await table("finrel-0.5-dev");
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
    expect(screen.queryByRole("table")).toBeNull();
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
