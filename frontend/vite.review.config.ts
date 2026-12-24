import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

/** The review for bank practitioners (docs/roadmap/REVIEW_SITE.md): an app of its own, on GitHub Pages. `npm run build` also puts it
 *  into the main site, at /review/. */
export default defineConfig({
  root: "review",
  base: "/agent-reliability-lab/",
  plugins: [tailwindcss(), {
    // the page's own policy forbids the inline styles and the web socket of the dev server
    name: "review-dev-policy", apply: "serve",
    transformIndexHtml: (html) => html.replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/, ""),
  }],
  // no file inside the CSS as data: the page's policy takes fonts from this site only
  build: { outDir: "../dist-review", emptyOutDir: true, assetsInlineLimit: 0 },
});
