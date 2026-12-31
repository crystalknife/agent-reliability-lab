# Website 2

**Status:** done, merged and live on 2026-12-23 (PR #68, `a1ba3c4`). The owner asked for an attractive site with everything in it, drawing on five
sites they named, deployed on Cloudflare with a backend, at ₹0. Decisions are **CLAUDE DECIDED** unless marked otherwise and can be
reversed in review.

## What was built

| Part | Where |
|---|---|
| Home page: the question, a slider of seven scenarios, the leaderboard, every trial as a square, the API | `frontend/src/pages/Home.tsx`, `components/{Deck,Leaderboard,Trials}.tsx` |
| `/episodes`: seven scenarios, each run by a script with one bad habit and by one that checks first | `pages/Episodes.tsx`, `components/Stage.tsx`, `lib/episodes.ts` |
| `/docs`: how the lab works, how to run it, the API with a try-it panel, all documents | `pages/Docs.tsx` |
| `/finrel`: the leaderboard, then a gallery of the 18 task families with filters | `components/{Leaderboard,Families}.tsx` |
| Every other page: new type, colours, navigation, footer; a page for unknown addresses | `theme.css`, `layouts/LabShell.tsx` |
| The public API | [PUBLIC_API.md](../deployment/PUBLIC_API.md) |
| The recorded episodes, made by the real runner and grader | `scripts/export_episodes.py` writes `frontend/public/data/episodes.json` |

## What came from the five sites

| Site | Taken from it |
|---|---|
| details.so | A calm centred headline, rounded tiles with captions, filter chips |
| smooothy.federic.ooo | The slider itself: the MIT library `smooothy` (dragging, inertia, no end) |
| osmo.supply | The floating dark bar, the huge headline, the fan of cards under it |
| annnimate.com | Bordered cells with isometric line drawings, dark bands |
| maxibestof.one | The palette: white, light greys, ink `#262626`, one vermilion `#f3350c` |

Only ideas and the open-source library were used. No text, picture, logo or code of those sites is in this one.

## Decisions

| # | Decision | Why |
|---|---|---|
| WEB-1 | Vermilion means money that went wrong, an unsafe act, or a failed trial. Ink means what went right. Words always say it too | The one strong colour then carries the lab's subject, and nobody needs to see colour to read a result |
| WEB-2 | The episodes are scripts, and the page says so each time | A replay of a script says nothing about a model |
| WEB-3 | The pilots are in alphabetical order, with intervals and "Not a ranking" | No registered study has been published (B5). Replaced on 2026-12-31 by WEB-9 |
| WEB-4 | An episode is on the page in full before it plays | It can be read without motion, without the API and by a screen reader |
| WEB-5 | `episodes.json` holds tool names, short summaries and amounts of public tasks run by scripts | It adds no model text and nothing from a held-out split |
| WEB-6 | The exporter stops when it meets an event it has no words for, and when the money does not add up to the grader's balance | The page must not tell another story than the ledger |
| WEB-7 | An unknown address shows "There is no page here" and no longer the dashboard | A wrong link looked like a right one |
| WEB-8 | The chase animation is gone | It showed nothing that the lab measures |
| WEB-9 | **OWNER asked (2026-12-31)** for a leaderboard that looks like one: the table with ten columns confused visitors. **CLAUDE DECIDED** how: models only, one suite at a time, two numbers a row (job done right, unsafe act), sorted by the one the reader picks, everything else behind the row. No places, medals or winner; every row says what kind of evidence it is, and "Not a ranking" stands under the rows. Rank bands of a registered study still come first. Agents that people report themselves stay in order of name | An order by score is what a reader looks for in a leaderboard. A place number would claim more than a pilot shows |
| WEB-10 | The board moves once, when it is first seen: rows slide from the order of names into the order of scores while the bars fill (1.1 s). With reduced motion it is simply there. The numbers on the page are the published ones before and after | The owner asked for an animation; it must not repeat, take space or hide a number |
| WEB-11 | **OWNER asked (2026-12-31):** no episode plays by itself. The home page has none any more, only the button and the cards that lead to `/episodes`; there a reader presses Play | It took a whole screen, ran for everybody and confused |

## Checks

- Unit tests (Vitest): the API, the pages, the documents that the site links to.
- Browser tests (Playwright) on the built site: every route and link, widths from 360 to 1920, an episode streamed from the API and one
  without it, the slider by button, keyboard and mouse, the phone menu.
- Cloudflare's local runtime (`wrangler pages dev`): only `/api/v1` reaches the function, the stream keeps its pace, `_worker.js` is
  not served, and `SMOKE_API=1 scripts/ci/smoke_static_site.sh` passes.
- CodeRabbit's review of PR #68 (2026-12-23): 13 comments and 2 notes on the design, all accepted and fixed. The two that mattered most: an API without
  free calls left could roll back a working site (the API is now checked after the rollback steps), and the episodes published the
  arguments of each call, which no page uses (removed, API-7).
- Text contrast is at least 4.5 to 1 for every pair of colours in `theme.css` used for small text.
