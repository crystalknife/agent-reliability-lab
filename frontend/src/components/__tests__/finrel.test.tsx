/**
 * The FinRel results page renders the REAL published file (frontend/public/data/finrel-results.json, built by
 * `python -m minilab.finbench.results`): the no-ranking notice, the shipped specs, every entry with its evidence
 * grade. A file that carries a ranking is refused.
 * @vitest-environment jsdom
 */
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { render, waitFor } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { dataUrl } from "../../lib/load";
import { formatRate, isFinrelResults } from "../../lib/finrel";
import { FinRelPage } from "../../pages/FinRel";

const RESULTS = readFileSync(join(process.cwd(), "public", "data", "finrel-results.json"), "utf-8");

beforeAll(() => {
  vi.stubGlobal("fetch", async (url: string) => ({
    ok: url === dataUrl("finrel-results.json"),
    json: async () => JSON.parse(RESULTS),
  }));
  Object.defineProperty(window, "matchMedia", {
    value: () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }),
  });
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("finrel results", () => {
  it("renders the notice, the specs and every entry, unranked", async () => {
    render(<MemoryRouter initialEntries={["/finrel"]}><Routes><Route path="/finrel" element={<FinRelPage />} /></Routes></MemoryRouter>);
    await waitFor(() => expect(document.body.textContent).toContain("No ranking."));
    const data = JSON.parse(RESULTS);
    for (const spec of Object.keys(data.specs)) expect(document.body.textContent).toContain(spec);
    for (const e of data.entries) expect(document.body.textContent).toContain(e.title);
    expect(document.body.textContent).toContain("not ranked");
    // a shipped suite without published entries says so (finrel-0.1-dev has none)
    const empty = Object.keys(data.specs).filter((s) => !data.entries.some((e: { spec_id: string }) => e.spec_id === s));
    if (empty.length) expect(document.body.textContent).toContain("No published entries for this suite.");
  });

  it("refuses a file that carries a ranking, and formats rates with their interval", () => {
    const data = JSON.parse(RESULTS);
    expect(isFinrelResults(data)).toBe(true);
    expect(isFinrelResults({ ...data, ranking: [data.entries[0]?.entry_id] })).toBe(false);
    expect(formatRate({ numerator: 966, denominator: 966, rate: 1, wilson95: [0.996039, 1], cluster_boot95: [1, 1] }))
      .toBe("100% (966/966; 95% CI 99.6%–100%)");
    expect(formatRate(null)).toBe("—");
  });
});
