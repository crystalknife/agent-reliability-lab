import { readFile } from "node:fs/promises";
import type { IncomingMessage, ServerResponse } from "node:http";
import { join } from "node:path";
import { Readable } from "node:stream";
import { defineConfig, type Plugin } from "vite";
import tailwindcss from "@tailwindcss/vite";
import worker from "./public/_worker.js";

/** Runs the deployed API's own code (public/_worker.js) under `vite` and `vite preview`, so /api/v1 answers there
 *  as it does on Cloudflare. The files it asks for come from `dir`. */
function api(): Plugin {
  const serve = (dir: string) => async (req: IncomingMessage, res: ServerResponse, next: () => void) => {
    if (!/^\/api\/v1(?=[/?]|$)/.test(req.url ?? "")) return next();
    const ASSETS = {
      fetch: (url: URL) => readFile(join(dir, url.pathname)).then((file) => new Response(file), () => new Response(null, { status: 404 })),
    };
    const answer: Response = await worker.fetch(
      new Request(`http://${req.headers.host}${req.url}`, { method: req.method, headers: req.headers as Record<string, string> }), { ASSETS });
    res.writeHead(answer.status, Object.fromEntries(answer.headers));
    if (!answer.body) return res.end();
    const body = Readable.fromWeb(answer.body as Parameters<typeof Readable.fromWeb>[0]);
    res.on("close", () => body.destroy());
    body.on("error", () => res.destroy()).pipe(res);
  };
  return {
    name: "arl-api",
    configureServer: (server) => { server.middlewares.use(serve("public")); },
    configurePreviewServer: (server) => { server.middlewares.use(serve("dist")); },
  };
}

export default defineConfig({
  plugins: [tailwindcss(), api()],
  // Absolute base: the app uses clean react-router URLs, which require SPA
  // fallback rewrites on the host. Relative asset paths would break lazy
  // chunks on deep routes the same way relative data URLs did.
  base: "/",
  build: { outDir: "dist", emptyOutDir: true },
  // Development only: forward the live API to the local Python service
  // (python -m minilab.live.server). The hosted site has only /api/v1, above.
  server: {
    proxy: { "/api": { target: process.env.ARL_LIVE_API ?? "http://127.0.0.1:8765", changeOrigin: false } },
  },
});
