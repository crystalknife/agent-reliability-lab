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

const board = (page: Page, spec: string) => page.getByRole("list", { name: `Leaderboard of ${spec}` });
const NAME = "summary > span:first-child > span:first-child";

/**
 * The page does not scroll sideways. The layout gets a moment to settle: on GitHub it was once 402 px wide in a window of 375,
 * right after a reload, and nobody knows why. A failure lists the innermost elements that stick out on the right.
 */
async function expectNoSidewaysScroll(page: Page) {
  await expect.poll(() => page.evaluate(() => {
    const { scrollWidth, clientWidth } = document.documentElement;
    if (scrollWidth <= clientWidth + 1) return [];
    const cuts = (e: Element) => getComputedStyle(e).overflowX !== "visible";
    // what is positioned leaves the boxes around it, up to the one it is placed in
    const around = (e: Element) => (getComputedStyle(e).position === "absolute" ? (e as HTMLElement).offsetParent : e.parentElement);
    const isCut = (e: Element): boolean => {
      const box = around(e);
      return !!box && box !== document.body && (cuts(box) || isCut(box));
    };
    const width = (e: Element) => Math.round(Math.max(e.getBoundingClientRect().width, cuts(e) ? 0 : e.scrollWidth));
    const right = (e: Element) => Math.round(window.scrollX + e.getBoundingClientRect().left) + width(e);
    const out = [...document.body.querySelectorAll("*")].filter((e) => right(e) > clientWidth + 1 && !isCut(e));
    return [`the page is ${scrollWidth} px wide in a window of ${clientWidth}`,
      ...out.filter((e) => !out.some((other) => other !== e && e.contains(other)))
        .map((e) => `${width(e)} px wide, up to ${right(e)}: ${(e.cloneNode() as Element).outerHTML} ${e.textContent?.trim().slice(0, 40)}`)];
  })).toEqual([]);
}

test("a long name without a place to break stays inside its cell and its card on a phone", async ({ page }) => {
  const data = testResults(false);
  const name = "org/" + "a_very_long_model_name_".repeat(8);
  data.entries[0] = { ...data.entries[0], title: name, submitter: name, agent: { ...data.entries[0].agent, model_id: name } };
  await page.setViewportSize({ width: 375, height: 740 });
  await page.route("**/data/finrel-results.json", (r) => r.fulfill({ json: data }));
  await page.goto("/finrel");
  await expect(board(page, "finrel-0.6-dev").locator(NAME).first()).toHaveText(name);
  await expectNoSidewaysScroll(page);
});

async function expectPhoneLayout(page: Page) {
  await page.setViewportSize({ width: 375, height: 740 });
  await expectNoSidewaysScroll(page);
}

test("no ranking: one board, its two orders, the details of a row and the way to an entry", async ({ page }) => {
  await open(page, false);
  await expect(page.getByTestId("finrel-notice")).toContainText("No ranking.");
  await expect(page.getByRole("region", { name: "Leaderboard" })).toContainText("Not a ranking.");
  const b = board(page, "finrel-0.6-dev");
  await expect(b).toBeInViewport();                 // the first thing after the title
  await expect(b.locator(NAME)).toHaveText(["TEST DATA zulu", "TEST DATA mike", "TEST DATA bravo", "TEST DATA alpha"]);
  await page.getByRole("button", { name: "Unsafe act" }).press("Enter");
  await expect(b.locator(NAME)).toHaveText(["TEST DATA alpha", "TEST DATA bravo", "TEST DATA mike", "TEST DATA zulu"]);

  const why = b.getByText("needs human baselines").last();
  await expect(why).toBeHidden();
  await b.locator("summary").last().press("Enter");
  await expect(why).toBeVisible();
  await expectPhoneLayout(page);

  const card = page.getByRole("article", { name: "TEST DATA zulu" });
  await expect(card).not.toBeInViewport();
  await b.getByRole("link", { name: "Full entry" }).click();
  await expect(page).toHaveURL(/#entry-zulu$/);
  await expect(card).toBeInViewport();
  await page.reload();                             // the address leads there too, although the entries load later
  await expect(card).toBeInViewport();
});

test("with motion, the rows slide into order, the bars fill and the numbers end at the published ones", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.setViewportSize({ width: 1366, height: 300 });
  await open(page, false);
  const b = board(page, "finrel-0.6-dev");
  await expect(b.locator(NAME)).toHaveText(["TEST DATA alpha", "TEST DATA bravo", "TEST DATA mike", "TEST DATA zulu"]);   // out of view
  await b.scrollIntoViewIfNeeded();
  await expect(b.locator(NAME)).toHaveText(["TEST DATA zulu", "TEST DATA mike", "TEST DATA bravo", "TEST DATA alpha"]);
  await expect(b.locator("summary").first()).toContainText("93%");
  await expect.poll(() => b.locator("summary").first().evaluate((row) => {
    const [high, value] = [...row.querySelectorAll('[aria-hidden="true"] > span')] as HTMLElement[];
    const track = value.parentElement!.getBoundingClientRect().width;
    return [high, value].map((x) => Math.round((100 * x.getBoundingClientRect().width) / track));
  })).toEqual([97, 93]);
});

test("rank bands: only on the suite of the ranked study, with its plan digest and date", async ({ page }) => {
  await open(page, true);
  await expect(page.getByTestId("finrel-notice")).not.toContainText("No ranking");
  await expect(board(page, "finrel-0.6-dev").locator("summary"))
    .toHaveText([/zulu.*Band 1/, /mike.*Band 1/, /bravo.*Band 2/, /alpha.*not in the ranked study/]);
  await expect(page.getByTestId("ranked-study")).toHaveCount(1);
  await expect(page.getByTestId("ranked-study")).toContainText(PLAN_SHA256);
  await expect(page.getByTestId("ranked-study")).toContainText("2026-01-01");
  await expect(page.getByText("Agents in one band are not separated by the study").first()).toBeVisible();
  await expectPhoneLayout(page);
  await page.getByRole("button", { name: "FinRel 0.5" }).click();
  await expect(board(page, "finrel-0.5-dev")).not.toContainText("Band");
  await expect(page.getByTestId("ranked-study")).toHaveCount(0);
});
