import { defineConfig } from "@playwright/test";

/**
 * Browser E2E against the BUILT static site (`dist/`, the artifact CI deploys), served by `vite preview`.
 * Run `npm run build` first. CI uses Playwright's bundled Chromium; locally the installed Google Chrome
 * (Chromium engine) is used so no browser download is needed. E2E_BASE_URL targets another host
 * (e.g. a running container); then no local server is started.
 */
const external = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "e2e",
  testIgnore: "review.spec.ts",      // the review site: playwright.review.config.ts
  fullyParallel: true,
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]] : [["list"]],
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: external ?? "http://127.0.0.1:4173",
    channel: process.env.CI ? undefined : "chrome",
    viewport: { width: 1366, height: 768 },
    reducedMotion: "reduce",      // the app honours it (MotionConfig reducedMotion="user")
    trace: "retain-on-failure",
  },
  webServer: external ? undefined : {
    command: "npm run preview -- --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
  projects: [{ name: "chromium" }],
});
