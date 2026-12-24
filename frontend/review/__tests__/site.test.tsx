// @vitest-environment jsdom
import { cleanup, configure, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import content from "../content.json";

vi.setConfig({ testTimeout: 30_000 });      // each test loads the whole site again
configure({ asyncUtilTimeout: 10_000 });
const KEY = `finrel-review ${content.spec_sha256}`;
const start = async (url: string) => {
  vi.stubEnv("VITE_REVIEW_RECEIVER_URL", url);
  vi.resetModules();
  const { App } = await import("../App");
  render(<App />);
};
const go = async (hash: string) => {
  window.location.hash = hash;
  await screen.findByRole("heading", { level: 1 });
  await vi.waitFor(() => expect(document.title).toContain(document.querySelector("h1")!.textContent), 10_000);
};
beforeEach(() => {
  localStorage.clear();
  window.location.hash = "";
  window.scrollTo = () => {};
  HTMLDialogElement.prototype.close ??= () => {};
});
afterEach(cleanup);

it("without a receiver it asks for no name and offers only to save a copy", async () => {
  await start("https://example.org/not-a-receiver");
  expect(screen.getAllByRole("link", { name: "Start" })[0].getAttribute("href")).toBe("#rules");
  await go("send");
  expect(await screen.findByText(/Sending is not set up on this site/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /send my answers/i })).toBeNull();
  expect(screen.getByRole("button", { name: "Save a copy" })).toBeTruthy();
  expect(document.body.textContent).not.toContain("Google");
  expect(screen.getByRole("navigation").textContent).not.toMatch(/send/i);
});

it("a second tab takes over what was typed in the first, instead of writing over it", async () => {
  await start("");
  await go("task-2");
  fireEvent.click(await screen.findByRole("radio", { name: "Yes" }));
  const kept = JSON.parse(localStorage.getItem(KEY)!);
  expect(kept.typed.tasks[content.tasks[1].id].value).toBe("yes");
  kept.typed.tasks[content.tasks[0].id] = { value: "no", note: "from the other tab" };
  localStorage.setItem(KEY, JSON.stringify(kept));
  window.dispatchEvent(new StorageEvent("storage", { key: KEY, newValue: JSON.stringify(kept) }));
  fireEvent.click(await screen.findByRole("radio", { name: "No" }));
  const now = JSON.parse(localStorage.getItem(KEY)!).typed.tasks;
  expect([now[content.tasks[0].id].value, now[content.tasks[1].id].value]).toEqual(["no", "no"]);
});

it("says so when the browser keeps nothing", async () => {
  const none = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
  await start("");
  expect(screen.getByText(/This browser keeps nothing/)).toBeTruthy();
  none.mockRestore();
});
