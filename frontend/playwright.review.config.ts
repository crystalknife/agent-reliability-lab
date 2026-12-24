import { defineConfig } from "@playwright/test";

/** Browser tests of the review site: `npx playwright test -c playwright.review.config.ts`. They make a build of their own, with an
 *  invented receiver address, in a folder that nobody deploys. The tests answer in the receiver's place: nothing goes to Google. */
const out = "../node_modules/.cache/review-site";

export default defineConfig({
  testDir: "e2e",
  testMatch: "review.spec.ts",
  timeout: 120_000,                 // one test goes through the whole site: 10 seconds, and much more on a busy computer
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: "http://127.0.0.1:4174/agent-reliability-lab/",
    channel: process.env.CI ? undefined : "chrome",
    reducedMotion: "reduce",
    trace: "retain-on-failure",
  },
  webServer: {
    command: `npx vite build -c vite.review.config.ts --outDir ${out} && npx vite preview -c vite.review.config.ts --outDir ${out} --host 127.0.0.1 --port 4174 --strictPort`,
    url: "http://127.0.0.1:4174/agent-reliability-lab/",
    env: { VITE_REVIEW_RECEIVER_URL: "https://script.google.com/macros/s/TEST/exec" },
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
