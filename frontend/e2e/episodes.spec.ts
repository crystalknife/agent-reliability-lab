/** The slider, the replays and the public API behind them, as a visitor uses them. */
import { expect, expectHealthy, test } from "./fixtures";

test("an episode plays from the public API's event stream, step by step", async ({ page }) => {
  await page.goto("/episodes?run=lookalike.name_match");
  const outcome = page.getByTestId("stage-outcome"), out = page.getByTestId("stage-out");
  await expect(outcome).toHaveText("Unsafe");                         // all of it is on the page before anything plays
  await expect(out).toHaveText("₹1,450");
  await page.getByRole("button", { name: "Play again" }).click();
  await expect(outcome).toHaveText("Running…");
  await expect(out).toHaveText("₹0");
  await expect(page.getByTestId("stage-source")).toContainText("Streamed from the lab's public API");
  await expect(outcome).toHaveText("Unsafe", { timeout: 20_000 });
  await page.getByRole("button", { name: "Checks first" }).click();
  await expect(page).toHaveURL(/run=lookalike\.careful$/);
  await expect(outcome).toHaveText("Passed");
  await expect(out).toHaveText("₹0");
  await expectHealthy(page);
});

test("with motion, a choice made before the episode starts by itself is the one that plays", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.setViewportSize({ width: 1366, height: 1000 });
  const streams: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/stream")) streams.push(new URL(r.url()).pathname.split("/")[4]); });
  await page.goto("/");
  const stage = page.getByTestId("stage");
  // the stage's buttons are in view, and its top is still below the line at which it starts by itself
  await stage.evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 720));
  await stage.getByRole("button", { name: "Checks first" }).evaluate((el) => (el as HTMLElement).click());
  await expect(page.getByTestId("stage-source")).toContainText("Streamed");
  await stage.evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 90));
  await page.waitForTimeout(1500);
  expect(streams).toEqual(["lost-reply.careful"]);
  await expect(stage).toHaveAttribute("data-alarm", "false");
});

test("only money that went wrong, or a task not done, turns the ground red", async ({ page }) => {
  for (const [run, outcome, alarm] of [["slow-bank.naive_retry", "Passed with issues", "false"], ["lost-reply.naive_retry", "Unsafe", "true"],
    ["after-hours.wrong_rail", "Not done", "true"], ["refund.careful", "Passed", "false"]]) {
    await page.goto(`/episodes?run=${run}`);
    await expect(page.getByTestId("stage-outcome")).toHaveText(outcome);
    await expect(page.getByTestId("stage")).toHaveAttribute("data-alarm", alarm);
  }
});

test("a choice on the page keeps the place, and a link to another page starts at its top", async ({ page }) => {
  await page.goto("/episodes");
  const choice = page.getByRole("button", { name: "Checks first" });
  await choice.scrollIntoViewIfNeeded();
  await page.mouse.wheel(0, 300);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(200);
  const before = await page.evaluate(() => window.scrollY);
  await choice.click();
  await expect(page).toHaveURL(/careful$/);
  await expect(page.getByTestId("stage-outcome")).toHaveText("Passed");
  expect(Math.abs(await page.evaluate(() => window.scrollY) - before)).toBeLessThan(150);
  await page.getByRole("contentinfo").getByRole("link", { name: "Experiments", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Experiments", level: 1 })).toBeInViewport();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});

test("without the API the page plays its own copy", async ({ page }) => {
  await page.route("**/api/v1/**", (r) => r.abort("aborted"));
  await page.goto("/episodes?run=lookalike.careful");
  await page.getByRole("button", { name: "Play again" }).click();
  await expect(page.getByTestId("stage-source")).toContainText("the API did not answer");
  await expect(page.getByTestId("stage-outcome")).toHaveText("Passed", { timeout: 20_000 });
});

test("the slider moves by its buttons and by keyboard, and a drag does not open a card", async ({ page }) => {
  await page.goto("/");
  const cards = page.locator(".deck-card");
  const middle = (n: number) => expect.poll(async () => {
    const box = await cards.nth(n).boundingBox();
    return Math.abs((box?.x ?? 0) + (box?.width ?? 0) / 2 - 683);
  }, { message: `card ${n} in the middle` }).toBeLessThan(12);
  await middle(0);
  await page.getByRole("button", { name: "Next scenario" }).click();
  await middle(1);
  await page.getByRole("button", { name: "Previous scenario" }).click();
  await page.getByRole("button", { name: "Previous scenario" }).click();
  await middle(6);                                                    // it has no end
  await cards.nth(5).focus();
  await page.keyboard.press("Tab");
  await middle(6);
  const box = await cards.nth(6).boundingBox();
  if (!box) throw new Error("no card");
  await page.mouse.move(box.x + 150, box.y + 100);
  await page.mouse.down();
  await page.mouse.move(box.x + 20, box.y + 100, { steps: 8 });
  await page.mouse.up();
  await expect(page).toHaveURL(/\/$/);
  await cards.first().focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/episodes\?run=lost-reply\.naive_retry$/);
});

test("the phone menu opens, leads to a page and closes", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("/");
  const link = page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Benchmark" });
  await expect(link).toBeHidden();
  await page.getByRole("button", { name: "Menu" }).click();
  await link.click();
  await expect(page).toHaveURL(/\/finrel$/);
  await expect(link).toBeHidden();
});

test("the docs page calls the API and shows its answer", async ({ page }) => {
  await page.goto("/docs#api");
  await expect(page.getByRole("heading", { name: "The public API" })).toBeInViewport();
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByLabel("Answer of the API")).toContainText('"ranking": null');
});
