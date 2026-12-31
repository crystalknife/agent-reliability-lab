/** The review site as a banker uses it, against a receiver that this file plays. No request leaves this computer. */
import { readFile } from "node:fs/promises";
import { expect, test, type Page, type Route } from "@playwright/test";
import content from "../review/content.json" with { type: "json" };

type Submission = { submission_id: string; name: string; answers: { tasks: Record<string, { value: string; note: string }>; severity_weights: unknown } };
const SAVED_AT = "2026-12-24T05:15:30.000Z", CORS = { "Access-Control-Allow-Origin": "*" };

/** Saves as the contract says. `lose`: how many requests get no answer; `before`: they are lost on the way there, so nothing is saved. */
async function receiver(page: Page) {
  const state = { posts: [] as Submission[], asked: [] as string[], saved: new Set<string>(), lose: 0, before: false, refuse: "", elsewhere: [] as string[], problems: [] as string[] };
  page.on("console", (m) => { if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) state.problems.push(m.text()); });
  page.on("pageerror", (e) => state.problems.push(e.message));
  await page.route((url) => url.hostname !== "127.0.0.1", (r) => { state.elsewhere.push(r.request().url()); return r.abort(); });
  await page.route("https://script.google.com/macros/s/TEST/exec**", async (route: Route) => {
    const request = route.request();
    const lost = state.lose > 0 && state.lose-- > 0;
    let answer: object;
    if (request.method() === "POST") {
      expect(request.headers()["content-type"]).toBe("text/plain;charset=utf-8");
      const s = request.postDataJSON() as Submission;
      state.posts.push(s);
      if (!state.refuse && !(lost && state.before)) state.saved.add(s.submission_id);
      answer = state.refuse ? { ok: false, error: state.refuse } : { ok: true, submission_id: s.submission_id, saved_at: SAVED_AT, title: "t" };
    } else {
      const id = new URL(request.url()).searchParams.get("submission_id")!;
      state.asked.push(id);
      answer = state.saved.has(id) ? { ok: true, found: true, submission_id: id, saved_at: SAVED_AT, title: "t" } : { ok: true, found: false, submission_id: id };
    }
    return lost ? route.abort("connectionreset") : route.fulfill({ headers: CORS, json: answer });
  });
  return state;
}

const send = (page: Page) => page.getByRole("main").getByRole("button", { name: "Send my answers" });
/** Goes to another step, and waits until it is drawn: otherwise a test can still see the step before. */
const step = (page: Page, hash: string) => page.evaluate((h) => new Promise<void>((done) => {
  window.addEventListener("hashchange", () => requestAnimationFrame(() => requestAnimationFrame(() => done())), { once: true });
  window.location.hash = h;
}), hash);
async function answerOne(page: Page, name = "Example Bank") {
  await page.goto("#name");
  await page.getByLabel("Your name, or your bank's name").fill(name);
  await step(page, "task-1");
  await page.getByRole("radio", { name: "Yes" }).check();
  await step(page, "send");
}

for (const width of [375, 1280]) {
  test(`the short version at ${width} pixels, with an answer that is lost`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    const google = await receiver(page);
    await page.goto("");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Would a bank do it this way?");
    await page.getByRole("main").getByRole("link", { name: "Start", exact: true }).first().click();

    await page.getByRole("button", { name: "Next: the bank's rules" }).click();
    await expect(page.getByLabel("Your name, or your bank's name")).toBeFocused();
    await expect(page.getByText("Please type a name")).toBeVisible();
    await page.keyboard.type("Example Bank");
    await page.getByLabel("Your work in payments").fill("payments operations, 3 years");
    await page.keyboard.press("Enter");
    await page.getByRole("link", { name: "Go to task 1" }).click();

    for (let n = 1; n <= content.short; n++) {
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(`${n}. ${content.tasks[n - 1].title}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      await page.getByRole("radio", { name: n === 3 ? "With changes" : "Yes" }).check();
      if (n === 3) await page.getByLabel("What would you change?").fill("Invented by a test");
      await page.getByRole("link", { name: n === content.short ? "Next: part 2" : "Next task" }).click();
    }
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Which mistakes are worse?");      // the last task has a text box too
    for (const [i, x] of ["10", "6", "3", "2.5", "0"].entries()) await page.getByRole("textbox").nth(i).fill(x);
    await expect(page.getByText("4 times as serious as the least", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Next: review and send" }).click();
    await expect(page.getByText(`You answered ${content.short} of the ${content.short} tasks`)).toBeVisible();
    await expect(page.getByText("private Google Drive of the person who runs this review")).toBeVisible();
    expect([google.posts, google.elsewhere]).toEqual([[], []]);        // nothing was asked of anybody before Send

    google.lose = 1;
    await send(page).click();
    await expect(page.getByText("We do not know yet whether your answers arrived. We are checking.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Saved. Thank you.");
    expect([google.posts.length, google.asked]).toEqual([1, [google.posts[0].submission_id]]);
    const sent = google.posts[0];
    expect(Object.keys(sent)).toEqual(["schema", "submission_id", "name", "role", "website", "labels", "answers"]);
    expect(sent).toMatchObject({ schema: "finrel-review-submission/0.1", name: "Example Bank", role: "payments operations, 3 years", website: "" });
    expect(Object.keys(sent.answers.tasks)).toEqual(content.tasks.slice(0, content.short).map((t) => t.id));
    expect(sent.answers.tasks[content.tasks[2].id]).toEqual({ value: "with_changes", note: "Invented by a test" });
    expect(sent.answers.severity_weights).toEqual({ taxonomy: content.taxonomy, note: "", value: { T1: 10, T2: 6, T3: 3, T4: 2.5, T5: 0 } });

    await page.getByRole("link", { name: "Go on with part 3" }).click();
    await page.getByRole("radio", { name: "No", exact: true }).check();
    await step(page, "send");
    await send(page).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Saved. Thank you.");
    expect(google.posts.length).toBe(2);
    expect(google.posts[1].submission_id).not.toBe(sent.submission_id);

    await page.reload();                                               // everything is still there, and is not sent twice
    await page.getByRole("link", { name: "Look at my answers" }).click();
    await expect(page.getByText("These answers are saved,")).toBeVisible();
    await send(page).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Saved. Thank you.");
    expect(google.posts.length).toBe(2);
    page.once("dialog", (d) => d.accept());
    await page.getByRole("button", { name: "Delete my answers from this browser" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Would a bank do it this way?");
    expect(await page.evaluate(() => localStorage.length)).toBe(0);
    expect([google.problems, google.elsewhere]).toEqual([[], []]);
  });
}

test("when nobody answers, the page says so, keeps the answers and later sends the same ones", async ({ page }) => {
  const google = await receiver(page);
  await answerOne(page);
  Object.assign(google, { lose: 2, before: true });
  await send(page).click();
  await expect(page.getByText("We do not know yet whether your answers arrived. No reply came.")).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Save a copy" }).click()]);
  expect(file.suggestedFilename()).toBe("finrel-review-answers.json");
  const copy = await readFile(await file.path(), "utf-8");
  expect(JSON.parse(copy).tasks).toEqual({ [content.tasks[0].id]: { value: "yes", note: "" } });
  expect(copy).not.toContain("Example Bank");

  await page.reload();                                                 // also after the page was closed
  await page.getByRole("button", { name: "Check and send" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Saved. Thank you.");
  const id = google.posts[0].submission_id;
  expect(google.asked).toEqual([id, id]);
  expect(google.posts[1]).toEqual(google.posts[0]);
  expect(google.problems).toEqual([]);
});

test("a refusal is told in words, and the answers stay", async ({ page }) => {
  const google = await receiver(page);
  await answerOne(page, "");
  await send(page).click();
  await expect(page.getByRole("alert")).toContainText("Please give your name");
  expect(google.posts).toEqual([]);
  await page.getByRole("link", { name: "Go there" }).click();
  await page.getByLabel("Your name, or your bank's name").fill("A. Tester");
  await step(page, "send");
  google.refuse = "daily_limit";
  await send(page).click();
  await expect(page.getByRole("alert")).toContainText("This review takes no more answers today.");
  google.refuse = "";
  await send(page).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Saved. Thank you.");
  expect(google.posts[1]).toEqual(google.posts[0]);
});

test("a task can be answered with the keyboard, and its rules open beside it", async ({ page }) => {
  await page.goto("#task-1");
  const rule = content.rules.find((r) => r.id === "unknown")!.name;      // a rule of task 1
  await page.getByRole("button", { name: rule }).focus();
  await page.keyboard.press("Enter");
  const panel = page.getByRole("dialog", { name: "The bank's rules" });
  await expect(panel.locator("[aria-current]")).toContainText(rule);
  await expect(panel.locator("[aria-current]")).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(page.getByRole("button", { name: rule })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: "No", exact: true })).toBeChecked();
  await page.goto("#task-2");
  await expect(page.getByRole("link", { name: "Task 1. Pay one invoice. Your answer: No" })).toBeVisible();
});

test("nothing is wider than the screen, at 320 pixels and at 200% zoom", async ({ page }) => {
  await answerOne(page, "W".repeat(80));
  for (const width of [320, 640]) {
    await page.setViewportSize({ width, height: 640 });
    for (const hash of ["", "name", "rules", "task-1", `task-${content.short}`, `task-${content.tasks.length}`, "weights", "send"]) {
      await step(page, hash);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await page.evaluate(() => [...document.querySelectorAll("main *")].filter((e) => !e.closest(".deck, svg") && e.getBoundingClientRect().right > window.innerWidth + 1).map((e) => e.outerHTML.slice(0, 90))), `${width} ${hash}`).toEqual([]);
    }
  }
});
