import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import tailwindcss from "@tailwindcss/vite";

// Production is built by Vercel's GitHub integration, not from the CI artifact (which CI stamps itself), so a
// Vercel build stamps /version.json from Vercel's own commit variables. Any other build writes nothing.
function vercelVersion(): Plugin {
  let outDir = "dist";
  return {
    name: "arl-vercel-version",
    apply: "build",
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir);
    },
    closeBundle() {
      const commit = process.env.VERCEL_GIT_COMMIT_SHA;
      if (!commit) return;
      const stamp = {
        service: "arl-frontend", commit, ref: process.env.VERCEL_GIT_COMMIT_REF ?? "",
        run_id: process.env.VERCEL_DEPLOYMENT_ID ?? "", built_at: new Date().toISOString(),
      };
      writeFileSync(resolve(outDir, "version.json"), JSON.stringify(stamp) + "\n");
    },
  };
}

export default defineConfig({
  plugins: [tailwindcss(), vercelVersion()],
  // Absolute base: the app uses clean react-router URLs, which require SPA
  // fallback rewrites on the host. Relative asset paths would break lazy
  // chunks on deep routes the same way relative data URLs did.
  base: "/",
  build: { outDir: "dist", emptyOutDir: true },
  // Development only: forward the live API to the local Python service
  // (python -m minilab.live.server). The built static site has no backend.
  server: {
    proxy: { "/api": { target: process.env.ARL_LIVE_API ?? "http://127.0.0.1:8765", changeOrigin: false } },
  },
});
