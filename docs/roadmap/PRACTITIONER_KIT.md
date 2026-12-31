# The review kit for bank practitioners

**Status:** built on 2026-12-23, not merged. It answers point 5 of "Needed from the owner" in [B6](B6.md): people who know payment work
have to check the tasks and the severity weights. **Nobody has been asked yet, and nobody has reviewed anything.** Decisions marked
**CLAUDE DECIDED** can be reversed in review. **OWNER** marks the ones the owner should look at before the first file is sent. The guide is
[PRACTITIONER_REVIEW.md](../operations/PRACTITIONER_REVIEW.md).

## What was built

- `annotations kit --out <file>` writes one HTML file for a public suite (`finbench/review/kit.py`).
- `annotations import --answers <file> --annotator A-<n> --role "<field>, <N> years"` checks the file that comes back and stores it
  (`finbench/annotations/imports.py`, format `finrel-review-answers/0.1`).

No released version changes. The store's format `finrel-annotations/0.1` stays as it is, and so does the page of `review`.

## Decisions

| # | Decision | Why |
|---|---|---|
| PK-1 | **OWNER:** the default suite is `finrel-0.7-dev` | It has all 50 generator templates of `finrel-0.6-dev` and seven more, for long tasks. One review covers both. **Since 1.2.0 it is `finrel-0.8-dev`** (RS-25): the same tasks, and two policies that no longer contradict a third. **From 1.4.0 it is `finrel-core-1`** (RS-26) |
| PK-2 | **CLAUDE DECIDED:** the page shows each generator template once, by its first instance: 57 of 232 tasks | The other instances differ in invoices and amounts, not in what is asked |
| PK-3 | **OWNER:** the short version is the first template of each of the 18 families, and the weights: about 40 minutes. The other 39 templates come after it, as an extra | The whole takes well over an hour and a half. A fixed rule leaves no room to pick the tasks that look best |
| PK-4 | **CLAUDE DECIDED:** the times are worked out from the page's own words (200 a minute) and answers (half a minute each) | They stay right when a suite changes. Nobody has measured them |
| PK-5 | **CLAUDE DECIDED:** what the page says about a task is worked out from the task, the bank's data and the fault plan | A text written by hand could tell another story than the one that is graded. A fault without words stops the page |
| PK-6 | **CLAUDE DECIDED:** the page loads and sends nothing, and its own Content Security Policy forbids it. The answers stay in the browser until they are saved | It must work from a mail or a USB stick, inside a bank |
| PK-7 | **CLAUDE DECIDED:** the answers file names nobody. The owner gives the number and the role at the import | One file can go to everybody, and the owner sees that the role names nobody |
| PK-8 | **CLAUDE DECIDED:** the answers file is untrusted. Its size, JSON, fields, tasks, values and the suite's digest are checked. It is stored whole or not at all, and no message repeats its text | It comes from outside by mail |
| PK-9 | **CLAUDE DECIDED:** the store remembers the digest of an imported file and whose it is, in its `meta` table. `withdraw` removes that too | The same file twice adds nothing, and one file cannot become two people |
| PK-10 | **CLAUDE DECIDED:** a newer file of the same person adds corrections beside the old answers | The store never overwrites what somebody said |
| PK-11 | **OWNER:** answers never change a weight, a suite or a published sentence by themselves | A new version needs the owner's decision |

## Checks

- Tests: `tests/test_finbench_review_kit.py`. Every kind of bad file is refused and leaves the store as it was. The file the page's own
  script makes is imported (needs Node; without it that test is skipped).
- By hand in Chrome at 375 and 1280 pixels: filled in with sample text, reloaded, saved, imported into a temporary store. No request to the
  network, no message in the console, nothing wider than the screen, and no text below a contrast of 4.5 to 1.

## Limits

- Not tried on a real phone, in Safari or Firefox, with a screen reader, or through a bank's mail system. An iPhone shows such a file only as a
  preview, without scripts: it can be read there and not filled in.
- The reading time is an estimate.
- The page is in English only.

## Needed from the owner

1. Read the page once as a practitioner would, and correct what does not sound like a bank.
2. Decide whom to ask, whether it is paid, and what each person is told about being counted in public.
3. Send it. No tool sends anything.
4. After a review: decide what changes, and only then change `OWN_SUITE` in `validation_report.py`.
