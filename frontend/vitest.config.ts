import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    setupFiles: ["src/components/__tests__/setup.ts"],
    exclude: [...configDefaults.exclude, "e2e/**"],   // Playwright browser specs (npm run e2e), not Vitest
  },
});
