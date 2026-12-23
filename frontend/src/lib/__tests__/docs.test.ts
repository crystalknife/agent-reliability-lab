/** The docs page lists the API's endpoints: the list, and each address to try, must match the API itself. */
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";
import worker, { ENDPOINTS } from "../../../public/_worker.js";
import { API, GUIDES } from "../../pages/Docs";

it("documents every endpoint with an address that works", async () => {
  expect(API.map(({ path, what }) => ({ path, what }))).toEqual(ENDPOINTS);
  const ASSETS = { fetch: async (url: URL) => new Response(readFileSync(join(process.cwd(), "public", url.pathname))) };
  for (const example of API.slice(1).flatMap((e) => e.example ?? [])) {        // the first, health, reads the version file that only CI writes
    const res = await worker.fetch(new Request(`https://lab.test${example}`), { ASSETS });
    expect(res.status, example).toBe(200);
    await res.body?.cancel();
  }
});

it("links only to documents that exist", () => {
  for (const [, , path] of GUIDES.flatMap((g) => g.docs)) expect(existsSync(join(process.cwd(), "..", path)), path).toBe(true);
});
