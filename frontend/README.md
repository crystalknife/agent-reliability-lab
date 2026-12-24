# The lab's website

Read-only React + TypeScript + Vite + Tailwind v4 + Motion + Lenis.
Never writes to `../results`; never redefines benchmark semantics
(see `src/lib/selectors.ts` header — Python `minilab.metrics` is authoritative).

## Develop

```powershell
npm install
npm run dev         # http://localhost:5173
npm test            # vitest: selectors, pages, the public API
npm run build       # tsc + vite build -> dist/
npm run e2e         # Playwright on dist/ (run the build first; needs Google Chrome)
```

Committed exports under `public/data/` power the deployed site without Python
or the raw artifacts. Current exports cover EXP-001 through EXP-004 (nine arms).

`npm run data` regenerates them, but it needs Python and the raw artifact pairs
for all nine arms. It writes only the arms it finds and rewrites `manifest.json`
to match, so a partial checkout produces an incomplete site. The committed
exports are the complete set. `episodes.json` has its own script: `python ../scripts/export_episodes.py` (`--check` compares).

## Routes

`/` home · `/finrel` benchmark, task families and leaderboard · `/episodes?run=<id>` recorded episodes · `/docs` ·
`/live`, `/live/runs/:id` live runs: yours from the local service, or the ones published on the site · `/dashboard` the baseline experiment ·
`/experiments` list · `/experiments/:id` detail ·
`/experiments/:id/tasks/:taskId` · `/experiments/:id/trials` ·
`/experiments/:id/trials/:runId` trajectory inspector. Any other address
says that there is no page.

`/review/` is the bank practitioners' review: an app of its own in `review/`, which `npm run build` adds to `dist/`. It is not there under
`npm run dev`; use `npm run dev:review`. Its browser tests are `npm run e2e:review`. Decisions:
[`docs/roadmap/REVIEW_SITE.md`](../docs/roadmap/REVIEW_SITE.md).

## Public API

`public/_worker.js` answers `/api/v1` on Cloudflare Pages, and also under `npm run dev` and `npm run preview`
([guide](../docs/deployment/PUBLIC_API.md)).

## Look

Colours and type are tokens in `src/theme.css`. Vermilion marks money that went wrong or a failed trial; ink marks what went right.
The words always say it too. Motion follows the reader's reduced-motion setting: every page is complete before anything moves.
Decisions: [`docs/roadmap/WEBSITE_V2.md`](../docs/roadmap/WEBSITE_V2.md).

## Vendored motion primitives

`src/components/anim/collapsible.tsx` is adapted from Animate UI
(`MIT + Commons Clause`; Radix + motion/react pattern). Tabs/tooltip/badge
are hand-rolled motion components following the same pattern — Animate UI's
own tabs/tooltip were verified as plain Radix without motion, so vendoring
them added nothing.
