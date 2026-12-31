# The review site for bank practitioners

**Status:** built on 2026-12-24, and connected to the owner's Drive on the same day ([guide](../operations/REVIEW_SITE.md)). It is online at
https://crystalknife.github.io/agent-reliability-lab/ and, as the owner asked on the same day, inside the main site at `/review/`. The owner asked on 2026-12-24 for the review kit ([PRACTITIONER_KIT.md](PRACTITIONER_KIT.md)) as a
website in the main site's design, hosted on GitHub: a banker gives a name (their own or their bank's), answers, and the answers become a document in the
owner's Google Drive with that name and the time. Everything is free. Decisions marked **CLAUDE DECIDED** can be reversed in review.

## Parts

| Part | Where |
|---|---|
| The questions, made from the suite by the kit's own code | `scripts/export_review.py` writes `frontend/review/content.json`; `--check` in CI |
| The website: a second Vite app with the main site's theme, fonts and components | `frontend/review/`, `frontend/vite.review.config.ts` |
| The receiver: a Google Apps Script in the owner's account, which writes the document | `integrations/review-receiver/` |
| Hosting, in the main site at `/review/` | `npm run build` in `frontend/` also builds the review into `dist/review/`; `ci.yml` deploys it with the rest |
| Hosting, on GitHub Pages | `.github/workflows/review-site.yml` |

## The contract between the site and the receiver

The site sends one `POST` to the receiver's `/exec` address: `Content-Type: text/plain;charset=utf-8` (no preflight), body JSON of at most 1 MiB:

```json
{"schema": "finrel-review-submission/0.1",
 "submission_id": "<crypto.randomUUID(), made once for a set of answers and kept with them>",
 "name": "<1 to 80 characters: a person or a bank>",
 "role": "<0 to 80 characters, for example: payments operations, 3 years>",
 "website": "",
 "labels": {"<task id>": "<number and title as shown, at most 120 characters>"},
 "answers": {"schema": "finrel-review-answers/0.1", "spec_id": "...", "spec_sha256": "...", "saved_at": "...", "tasks": {}, "severity_weights": null}}
```

- `answers` is byte for byte what the kit saves, so `annotations import --answers` reads it. It never holds the name.
- `website` is a trap for robots: a person never sees it. When it is filled the receiver answers as if it had saved, and saves nothing.
- The answer is JSON: `{"ok": true, "submission_id": "...", "saved_at": "<ISO time>", "title": "<the document's title>"}` or `{"ok": false, "error": "<code>"}`, with the
  codes `bad_request`, `too_large`, `busy`, `daily_limit`, `not_saved`.
- **A lost answer is handled as the benchmark asks of an agent.** The same `submission_id` never makes a second document. When no answer comes, the site first asks
  `GET <address>?submission_id=<id>` (`{"ok": true, "submission_id": "<id>", "found": true|false, ...}`) and sends again, with the same id, only if it is not there.

## What is saved in Drive

A folder `FinRel reviews` that the script makes itself. For each reviewer, two files with the same title, `<name>, 2026-12-24 10.45 IST`:
1. **A Google Doc** to read: name, role, time, each answer with its task and note, the five numbers.
2. **A JSON file** with `answers` only, for `annotations import`.

## Decisions

| # | Decision | Why |
|---|---|---|
| RS-1 | **OWNER:** the site asks for a name, which can be the bank's | The kit named nobody (PK-7). The name stays in the owner's Drive; the store and everything published still have only a number and a role |
| RS-2 | **CLAUDE DECIDED:** Google Apps Script receives the answers | A page on GitHub cannot write to a Drive by itself, and a key in a public page would be anybody's. The script runs in the owner's account, is free and needs no server |
| RS-3 | **CLAUDE DECIDED:** the script has the scope `drive.file` only | It sees the files it made and nothing else in the owner's Drive |
| RS-4 | **CLAUDE DECIDED:** the receiver's address is a setting of the repository (`REVIEW_RECEIVER_URL`), not in the code | A copy of the project must not write into this owner's Drive |
| RS-5 | **CLAUDE DECIDED:** "Save a copy" stays beside "Send" | If Google or a bank's network blocks the sending, forty minutes of work are not lost |
| RS-6 | **CLAUDE DECIDED:** anybody with the address can send, within a daily limit | The page is public and asks for no account. Who a sender is, the owner has to judge |
| RS-10 | **CLAUDE DECIDED:** the site reads one file, `frontend/review/content.json`, made by `scripts/export_review.py` with the kit's own functions. A test fails when it is out of date | Kit and site ask the same questions in the same words, and nothing is written twice by hand |
| RS-11 | **CLAUDE DECIDED:** the questions are part of the built script, not a file that is loaded | Before "Send" the page asks no other host for anything |
| RS-12 | **CLAUDE DECIDED:** each step has its own address (`#task-4`, `#weights`, `#send`) | The browser's Back button works, and GitHub Pages needs no rules for addresses |
| RS-13 | **CLAUDE DECIDED:** answers count as saved only when an `ok` answer has the same `submission_id` | Another answer, such as an error page of Google, says nothing about these answers |
| RS-14 | **CLAUDE DECIDED:** the site notes that it tried before it sends. The same answers then always go with the same id, and are asked for first, also after the page was closed | A lost answer must not become a second document |
| RS-15 | **CLAUDE DECIDED:** one press of "Send" posts at most twice. After that the page says that it does not know, and the person decides | No endless retries behind the person's back |
| RS-16 | **CLAUDE DECIDED:** without a receiver the site asks for no name and does not speak of sending; it offers "Save a copy" | A name that goes nowhere is not needed. "Save a copy" never contains it |
| RS-17 | **CLAUDE DECIDED:** each kind of task has one drawing, without the amounts and names of the task, and hidden from screen readers | It helps to tell the tasks apart and gives no hint about the answer. Nothing is told by the drawing or the colour alone |
| RS-18 | **CLAUDE DECIDED:** the main site's styles are now loaded by `frontend/src/main.css`, which leaves out the review site's folder | Tailwind reads every file under `frontend/`. Without this the main site's style sheet would have changed |
| RS-19 | **CLAUDE DECIDED:** the review site's browser tests have their own configuration (`npm run e2e:review`) and make a build of their own with an invented address | They cannot reach Google, and `npm run e2e` stays as it was |
| RS-20 | **OWNER:** the review is also part of the main website, so that bankers can look around | "For bankers" in the menu and the footer, a section on the home page, and the main site's menu on the review's first page |
| RS-21 | **CLAUDE DECIDED:** at `/review/` it stays an app of its own, built from the same files, not a page of the main app | It keeps its own strict page policy: nothing but this site and, after "Send", Google's receiver. The rest of the main site needs no such exception |
| RS-22 | **CLAUDE DECIDED:** the address on GitHub Pages stays | It costs nothing, and it is a second way in when a bank's network blocks one of the two. Unsent answers stay in the browser under the address where they were typed |
| RS-23 | **CLAUDE DECIDED:** who wants their answers deleted and got the link from nobody writes on GitHub with the number on the receipt, not the name | The issues page is public, and the document in the Drive shows the same number |
| RS-24 | **CLAUDE DECIDED:** search engines are still asked not to list the review | Anybody can send, and the day has room for 60. People come from the main site or by the link |
| RS-25 | **CLAUDE DECIDED:** the page and the kit use `finrel-0.8-dev` | The page prints the bank's policies word for word. In `finrel-0.7-dev`, POL-6 and POL-8 say to resend a request whose answer was lost, and POL-3 says to check first; a banker would have had to stumble over it. The tasks are the same, and only those two texts differ. Nobody had answered yet, so no answer is lost |
| RS-26 | **CLAUDE DECIDED:** the page and the kit ask about `finrel-core-1` (replaces RS-25) | It is the suite that stays fixed and that results are published on, so it is the one a banker should check. Part 1 has the first task of 15 of its 24 families, and the first task on the bank that takes no reference, whose rule is new: 16 tasks. The other nine families ask a question that one of these already asks. Texts of older suites are the same as before, and `--spec` still makes their page. The five numbers are asked for `finrel-taxonomy/0.3` (the same five tiers), so the receiver takes 0.2 and 0.3 |
| RS-30 | **CLAUDE DECIDED:** the receiver looks first and then makes only the file that is missing, under a lock. Both files carry the submission's id, a digest of its content and the first time (`appProperties`) | A try that stops half way is finished by the next one, with the same title and without a second document |
| RS-31 | **CLAUDE DECIDED:** the JSON file is made before the document. "Found" means that both are there | The answers are what must not be lost. The document can be made again from them |
| RS-32 | **CLAUDE DECIDED:** the ids of new files are also kept in the script's cache for six hours | Google's documentation does not promise that a search sees a file made a moment ago, and that is when a lost answer is asked for |
| RS-33 | **CLAUDE DECIDED:** the same id with other content is `bad_request` | "Saved" would be untrue, and the changed answers would be lost without a word. The site makes a new id when anything changes |
| RS-34 | **CLAUDE DECIDED:** the check is as strict as the import: also no empty answers, no weights that are all 0, no date that does not exist | What is called saved must also be importable. The store's names and limits are compared in a test |
| RS-35 | **CLAUDE DECIDED:** a file in the trash does not count as saved | It is gone after 30 days. Sending again makes it again |
| RS-36 | **CLAUDE DECIDED:** only submissions that were saved count towards the 60 of a day (midnight in India), and one that was begun is always finished | When Drive fails, retries must not use up the day |
| RS-37 | **CLAUDE DECIDED:** when Drive does not answer a `GET`, the code is `busy`, never `found: false` | Not knowing is not "not there" |
| RS-38 | **CLAUDE DECIDED:** the answer to a `GET` also has the `submission_id` | The site checks that an answer is about its own submission |
| RS-39 | **CLAUDE DECIDED:** a push deploys the site only when `REVIEW_RECEIVER_URL` is set; started by hand it always deploys | `main` does not turn red before the owner's setup. `configure-pages` is left out: the site's base path is fixed in its Vite configuration |

## Checks

The site, 2026-12-24, on one Windows PC with Chrome. Every name and answer was invented, and in the tests of this table nothing was sent to Google. The receiver's own checks are in
[the setup guide](../operations/REVIEW_SITE.md).

| What | Result |
|---|---|
| The kit's HTML before and after `kit.py` was changed | The same bytes |
| `export_review.py --check`; every task of the kit in the content, in its order and words; an answers file made by the site's code goes through `annotations import` into a temporary store | Pass (`tests/test_review_site.py`) |
| Unit tests of `frontend/` | 208 pass, 43 of them for the review site. On the busy PC one test of the main site (`finrel.test.tsx`) went over its limit of 5 seconds; with `--testTimeout=30000` all pass |
| `npm run e2e:review`: the whole short version at 375 and 1280 pixels with a lost answer, no answer at all, a refusal, the keyboard, 320 pixels and 200% zoom (as a window of 640 pixels) | 6 pass. The receiver is played by the test. The first run in CI failed: the test typed the first number while the last task was still shown. The test now waits; the site was not changed |
| Once by hand: the built site with the receiver's code (`Code.gs` on the stand-ins for Google) behind a real redirect from `script.google.com` to `script.googleusercontent.com`, both names pointing to this PC; the first answer was dropped | One post, one question, one document. The page's security policy lets the redirect through; no referrer and no cookie were sent |
| The build of the main site before and after | The same bytes |
| Text size and contrast at 375 pixels, measured on eight steps | Nothing smaller than 14 pixels; all text at least 4.5:1 (large text 3:1), except the decorative word in the footer, which the main site has too. Not measured: the rules panel, the messages after "Send", the thank-you page |
| Pictures of every step at 375 and 1280 pixels | Looked at; what was ugly was changed |

The real Google service was tested on the same day ([the guide, section 7](../operations/REVIEW_SITE.md#7-what-was-tested)).

**Not checked:** GitHub Pages; Firefox, Safari and a real phone; a screen reader; a bank's network. No practitioner has used the
site.
