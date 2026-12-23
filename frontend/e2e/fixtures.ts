import { test as base, expect } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";

/** Every test fails on uncaught page errors, console errors, failed requests or HTTP >= 400. */
export const test = base.extend<{ watch: string[] }>({
  watch: [async ({ page }, use) => {
    const problems: string[] = [];
    page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
    page.on("console", (m) => {
      if (m.type() === "error" && !m.text().startsWith(STATIC_HOST_STREAM_REFUSAL)) problems.push(`console: ${m.text()}`);
    });
    page.on("requestfailed", (r) => {
      const err = r.failure()?.errorText ?? "";
      if (!err.includes("ERR_ABORTED")) problems.push(`requestfailed: ${r.url()} ${err}`);
    });
    page.on("response", (r) => { if (r.status() >= 400) problems.push(`http ${r.status()}: ${r.url()}`); });
    // The deployed site has the public API (/api/v1, which `vite preview` runs from the built _worker.js) and no
    // live service: its host answers every other /api/* with index.html (the SPA fallback of Cloudflare Pages and of
    // nginx). Emulate that, so the /live pages are tested as visitors see them, instead of `vite preview` proxying
    // /api to a local live service that does not exist in CI (HTTP 500).
    await page.route((url) => /^\/api\/(?!v1(\/|$))/.test(url.pathname), (r) => r.fulfill({ status: 200, contentType: "text/html", body: STATIC_HOST_PAGE }));
    await use(problems);
    expect(problems, "console errors / failed requests").toEqual([]);
  }, { auto: true }],
});

export { expect };

const STATIC_HOST_PAGE = "<!doctype html><title>ARL</title>";
// shortcut: the /live feed opens /api/stream unconditionally, so on a static host Chrome logs this one error
// (the page itself correctly shows "Live backend not reachable"). Drop this allowance if the feed is gated on
// a reachable backend or the Live link is hidden on static deployments.
const STATIC_HOST_STREAM_REFUSAL =
  `EventSource's response has a MIME type ("text/html") that is not "text/event-stream".`;

export const BROKEN = /Could not load|\bundefined\b|\bNaN\b|\[object Object\]/;

export type Row = { run_id: string; task_id: string; difficulty: string; passed: boolean; trial_status: string };
export type Entry = { id: string; name: string; trials: number; files: { rows: string; trajs: string } };

/** Ids and rows from the static exports the browser itself receives (never hard-coded). */
export async function exportsOf(request: APIRequestContext) {
  const manifest = await (await request.get("/data/manifest.json")).json() as Entry[];
  const rows = await (await request.get(`/data/${manifest[0].files.rows}`)).json() as Row[];
  return { manifest, rows };
}

export async function expectHealthy(page: Page) {
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  await expect(page.locator("main")).not.toContainText(BROKEN);
}
