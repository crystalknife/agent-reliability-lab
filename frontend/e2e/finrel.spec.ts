/** The FinRel leaderboard in its two states, from marked test data served in place of the published file. */
import type { Page } from "@playwright/test";
import { expect, expectHealthy, test } from "./fixtures";
import { PLAN_SHA256, testResults } from "../src/components/__tests__/finrel-testdata";

async function open(page: Page, ranked: boolean) {
  await page.route("**/data/finrel-results.json", (r) => r.fulfill({ json: testResults(ranked) }));
  await page.goto("/finrel");
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await expectHealthy(page);
}

const table = (page: Page, spec: string) => page.getByRole("table", { name: `Leaderboard of ${spec}` });

test("a long name without a place to break stays inside its cell and its card on a phone", async ({ page }) => {
  const data = testResults(false);
  const name = "org/" + "a_very_long_model_name_".repeat(8);
  data.entries[0] = { ...data.entries[0], title: name, submitter: name, agent: { ...data.entries[0].agent, model_id: name } };
  await page.setViewportSize({ width: 375, height: 740 });
  await page.route("**/data/finrel-results.json", (r) => r.fulfill({ json: data }));
  await page.goto("/finrel");
  const agent = table(page, "finrel-0.6-dev").getByRole("rowheader").filter({ hasText: name });
  await expect(agent).toBeVisible();
  expect((await agent.boundingBox())?.width).toBeLessThan(260);      // pinned: a wider one would cover the numbers
  const width = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(width[0]).toBeLessThanOrEqual(width[1] + 1);
});

/** On a phone the table scrolls inside its own box and the page does not scroll sideways. */
async function expectPhoneLayout(page: Page) {
  await page.setViewportSize({ width: 375, height: 740 });
  const width = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(width[0]).toBeLessThanOrEqual(width[1] + 1);
  const last = table(page, "finrel-0.6-dev").getByRole("columnheader").last();
  await expect(last).not.toBeInViewport();
  await last.getByRole("button").focus();          // the keyboard reaches a column that is out of view
  await expect(last).toBeInViewport();
}

test("no ranking: title order, reasons for empty cells, column help and the way to an entry", async ({ page }) => {
  await open(page, false);
  await expect(page.getByTestId("finrel-notice")).toContainText("No ranking.");
  const t = table(page, "finrel-0.6-dev");
  await expect(t.getByRole("rowheader").getByRole("link", { name: /^TEST DATA/ }))
    .toHaveText(["TEST DATA alpha", "TEST DATA bravo", "TEST DATA mike", "TEST DATA zulu"]);
  await expect(t.getByRole("columnheader", { name: "Band" })).toHaveCount(0);
  await expect(t.getByRole("row", { name: /zulu/ })).toContainText("needs human baselines");

  const header = t.getByRole("button", { name: "Unsafe rate" });
  const help = page.locator("#col-unsafe_rate");
  await expect(help).toBeHidden();
  await header.press("Enter");
  await expect(help).toBeVisible();
  await expect(help).toBeInViewport({ ratio: 1 });
  await page.keyboard.press("Escape");
  await expect(help).toBeHidden();

  const card = page.getByRole("article", { name: "TEST DATA zulu" });
  await expect(card).not.toBeInViewport();
  await t.getByRole("link", { name: "TEST DATA zulu", exact: true }).click();
  await expect(page).toHaveURL(/#entry-zulu$/);
  await expect(card).toBeInViewport();
  await page.reload();                             // the address leads there too, although the entries load later
  await expect(card).toBeInViewport();
  await expectPhoneLayout(page);
});

test("rank bands: only on the suite of the ranked study, with its plan digest and date", async ({ page }) => {
  await open(page, true);
  await expect(page.getByTestId("finrel-notice")).not.toContainText("No ranking");
  const t = table(page, "finrel-0.6-dev");
  await expect(t.getByRole("row")).toHaveText([/^Band/, /^Band 1.*mike/, /^Band 1.*zulu/, /^Band 2.*bravo/, /^—not in the ranked study.*alpha/]);
  await expect(page.getByTestId("ranked-study")).toHaveCount(1);
  await expect(page.getByTestId("ranked-study")).toContainText(PLAN_SHA256);
  await expect(page.getByTestId("ranked-study")).toContainText("2026-01-01");
  await expect(page.getByText("Agents in one band are not separated by the study").first()).toBeVisible();
  await expect(table(page, "finrel-0.5-dev").getByRole("columnheader", { name: "Band" })).toHaveCount(0);
  await expectPhoneLayout(page);
});
