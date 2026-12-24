/** Smoke E2E of the built static site: routes, navigation, data rendering, layout and bundle hygiene. */
import { readFileSync } from "node:fs";
import { expect, expectHealthy, exportsOf, test } from "./fixtures";

test("every route renders by direct entry and after a refresh", async ({ page, request }) => {
  test.slow();                                      // opens 22 pages
  const { manifest, rows } = await exportsOf(request);
  const routes: [string, string | RegExp][] = [
    ["/", /Did the agent pay twice/],
    ["/finrel", "FinRel, the banking benchmark"],
    ["/episodes", "Watch the money move"],
    ["/docs", "How the lab works"],
    ["/review/", "Would a bank do it this way?"],
    ["/no-such-page", "There is no page here"],
    ["/dashboard", manifest[0].name],
    ["/experiments", "Experiments"],
    ["/experiments/exp-002", /EXP-002/],
    [`/experiments/${manifest[0].id}/tasks/${rows[0].task_id}`, rows[0].task_id],
    [`/experiments/${manifest[0].id}/trials`, "Trials"],
    [`/experiments/${manifest[0].id}/trials/${rows[0].run_id}`, rows[0].task_id],
  ];
  for (const [path, heading] of routes) {
    for (const step of ["entry", "refresh"]) {
      if (step === "entry") await page.goto(path); else await page.reload();
      await expect(page.getByRole("heading", { name: heading }).first(), `${path} (${step})`).toBeVisible();
      await expectHealthy(page);
    }
  }
});

test("the live pages are truthful before any run was published", async ({ page }) => {
  await page.goto("/live");                          // the built _worker.js answers, without a store for live runs
  await expect(page.getByTestId("idle")).toBeVisible();
  await expect(page.getByTestId("no-history")).toContainText("No run has been published here yet");
  await expectHealthy(page);
});

test("a published run is shown as it goes on", async ({ page }) => {
  const run = JSON.parse(readFileSync(new URL("../../tests/fixtures/live_run.json", import.meta.url), "utf-8"));
  const id = run.experiment.experiment_id;
  const running = { ...run, outcomes: run.outcomes.slice(0, 20), trials: run.trials.slice(0, 20), experiment: { ...run.experiment, status: "running",
    finished_at: null, progress: { ...run.experiment.progress, finished: 20, remaining: 25, fraction: 20 / 45 } } };
  let now = running;
  await page.route("**/api/v1/live", (r) => r.fulfill({ json: { publishing: true, server_time: 1, experiments: [now.experiment] } }));
  await page.route(`**/api/v1/live/${id}`, (r) => r.fulfill({ json: now }));
  await page.goto("/live");
  await page.getByRole("link", { name: "naive_retry on finrel-0.1-dev" }).click();
  await expect(page.getByTestId("progress-text")).toContainText("20 / 45");
  await expect(page.getByRole("img", { name: /45 trials: .*25 not finished/ })).toBeVisible();
  await expectHealthy(page);
  now = run;
  await expect(page.getByTestId("progress-text")).toContainText("45 / 45", { timeout: 15_000 });
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("bankers get from the menu to the review and back, and it asks no other host for anything", async ({ page, baseURL }) => {
  const elsewhere: string[] = [];
  page.on("request", (r) => { if (new URL(r.url()).origin !== new URL(baseURL!).origin) elsewhere.push(r.url()); });
  await page.goto("/");
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "For bankers" }).click();
  await expect(page).toHaveURL(/\/review\/$/);
  await page.getByRole("link", { name: "Start" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).not.toContainText("Would a bank");
  await page.goto("/review/#task-1");
  await page.getByRole("radio", { name: "Yes" }).check();
  await page.goto("/review/#send");
  await expect(page.getByRole("heading", { name: /^Review and/ })).toBeVisible();
  await page.goto("/review/#");
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Benchmark" }).click();
  await expect(page.getByRole("heading", { name: "FinRel, the banking benchmark" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/review/");
  await page.getByText("Menu", { exact: true }).click();
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Docs" }).click();
  await expect(page).toHaveURL(/\/docs$/);
  expect(elsewhere.filter((url) => !url.startsWith("data:") && !url.startsWith("blob:"))).toEqual([]);
});

test("primary navigation and every internal link lead to working pages", async ({ page }) => {
  test.slow();                                      // opens some forty pages
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Primary" });
  await nav.getByRole("link", { name: "Experiments" }).click();
  await expect(page).toHaveURL(/\/experiments$/);
  await nav.getByRole("link", { name: "Agent Reliability Lab, home" }).click();
  await expect(page).toHaveURL(/\/$/);
  const hrefs = new Set<string>();
  for (const path of ["/", "/dashboard", "/experiments", "/docs", "/live"]) {
    await page.goto(path);
    await expect(page.locator("h1")).toBeVisible();
    if (path === "/") await expect(page.locator(".deck-card")).toHaveCount(7);
    for (const a of await page.locator("a[href]").all()) {
      const href = await a.getAttribute("href");
      if (href?.startsWith("/api/v1")) continue;             // the API's own answers: worker.test.ts and docs.test.ts
      if (href?.startsWith("/")) hrefs.add(href);
      else if (href?.startsWith("#")) await expect(page.locator(href)).toHaveCount(1);
      else if (href) await expect(a, href).toHaveAttribute("target", "_blank");
    }
  }
  expect(hrefs.size).toBeGreaterThan(5);
  for (const href of hrefs) {
    await page.goto(href);
    await expect(page.locator("h1"), href).toBeVisible();
    await expectHealthy(page);
  }
});

test("dashboard figures, experiment index, filters and trial drill-down match the exports", async ({ page, request }) => {
  const { manifest, rows } = await exportsOf(request);
  const valid = rows.filter((r) => r.trial_status === "valid");
  await page.goto("/dashboard");
  const meta = (label: string) =>
    page.locator("dt").filter({ hasText: new RegExp(`^${label}$`) }).first().locator("xpath=following-sibling::dd[1]");
  await expect(meta("valid trials")).toHaveText(String(valid.length));
  await expect(meta("passed")).toHaveText(String(valid.filter((r) => r.passed).length));

  await page.goto("/experiments");
  await expect(page.locator('main a[href^="/experiments/"]')).toHaveCount(manifest.length);

  await page.goto(`/experiments/${manifest[0].id}/trials`);
  const trialRows = page.locator('main a[href*="/trials/"]');
  await expect(trialRows).toHaveCount(rows.length);
  await page.getByRole("tab", { name: /passed/ }).click();
  await expect(page).toHaveURL(/\?tab=passed$/);
  await expect(trialRows).toHaveCount(valid.filter((r) => r.passed).length);
  await page.getByRole("tab", { name: /all/ }).click();
  await trialRows.first().click();
  await expect(page.getByText("provenance")).toBeVisible();
  await expectHealthy(page);
});

for (const width of [360, 768, 1366, 1920]) {
  test(`layout holds at ${width} wide (no overflow, nav on one row)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ["/", "/dashboard", "/experiments", "/finrel", "/episodes", "/docs", "/live", "/review/"]) {
      await page.goto(path);
      await expect(page.locator("h1")).toBeVisible();
      await page.waitForLoadState("networkidle");
      const problems = await page.evaluate(() => {
        const out: string[] = [];
        const vw = document.documentElement.clientWidth;
        if (document.documentElement.scrollWidth > vw + 1) out.push(`horizontal scroll ${document.documentElement.scrollWidth} > ${vw}`);
        const tops = Array.from(document.querySelectorAll('nav[aria-label="Primary"] a')).filter((a) => a.checkVisibility())
          .map((a) => { const r = a.getBoundingClientRect(); return Math.round(r.top + r.height / 2); });
        if (new Set(tops).size > 1) out.push("primary nav wraps");
        return out;
      });
      expect(problems, `${width}px ${path}`).toEqual([]);
    }
  });
}

test("client bundles contain no credentials or private markers", async ({ request }) => {
  const html = await (await request.get("/")).text();
  const scripts = [...html.matchAll(/src="(\/assets\/[^"]+\.js)"/g)].map((m) => m[1]);
  expect(scripts.length).toBeGreaterThan(0);
  for (const src of scripts) {
    const js = await (await request.get(src)).text();
    expect(js, src).not.toMatch(/(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|gsk_[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY/);
    expect(js, src).not.toMatch(/API_KEYS|OPENROUTER_API_KEY|GEMINI_API_KEY|GROQ_API_KEY/);
  }
});
