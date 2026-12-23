/** Smoke E2E of the built static site: routes, navigation, data rendering, layout and bundle hygiene. */
import { expect, expectHealthy, exportsOf, test } from "./fixtures";

test("every route renders by direct entry and after a refresh", async ({ page, request }) => {
  test.slow();                                      // opens 22 pages
  const { manifest, rows } = await exportsOf(request);
  const routes: [string, string | RegExp][] = [
    ["/", /Did the agent pay twice/],
    ["/finrel", "FinRel, the banking benchmark"],
    ["/episodes", "Watch the money move"],
    ["/docs", "How the lab works"],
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

test("the live pages say the local live backend is not reachable on the static site", async ({ page }) => {
  for (const path of ["/live", "/live/runs/run-does-not-exist"]) {
    await page.goto(path);
    await expect(page.getByTestId("backend-offline").first(), path).toContainText("Live backend not reachable");
    await expectHealthy(page);
  }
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
    for (const path of ["/", "/dashboard", "/experiments", "/finrel", "/episodes", "/docs", "/live"]) {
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
