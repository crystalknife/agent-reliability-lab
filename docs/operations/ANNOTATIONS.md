# Annotating runs

How people label what went wrong in an episode, judge whether a task is realistic, and submit severity weights. Everything they write is
kept in one private file on your PC. The decisions behind it are in [B6](../roadmap/B6.md).

The store is `~/.arl/finrel/annotations.sqlite` (or `--store FILE`). The commands refuse a place inside a git folder. On Windows, keep it
inside your user profile and out of synced folders.

## 1. Import runs

Only bundles that `verify` accepts are taken. Importing one again adds nothing. A run that is already in the store is refused if its bundle
has other bytes.

**`verify` does not cover what the model wrote.** It repeats the recorded calls and compares the bank's answers and the verdicts. A changed
sentence of the model goes unnoticed. So import only bundles that you made, or got from somebody you trust.

```bash
python -m minilab.finbench annotations import D:/runs/<run id> D:/runs/<another run id>
python -m minilab.finbench annotations import <bundle> --spec <path of a held-out or private spec>
python -m minilab.finbench annotations import --baseline-records ~/.arl/finrel/baselines
```

`--spec` is used for the bundles of that suite. Bundles of a public suite in the same command need nothing.

To review the tasks of a suite without a model run, import a free reference run:
`python -m minilab.finbench run --spec finrel-0.6-dev --agent reference:careful --out D:/runs`.

## 2. Review

Give each person a number (`A-` and digits) and a role line without names. Keep the list of who has which number on paper.

```bash
python -m minilab.finbench review --annotator A-007 --role "payments operations, 3 years"
```

Open the whole printed address, with the part after `#`, in a browser on the same PC. The page has three parts:

- **Label episodes**: read the task, what the agent did and its final answer, then choose what went wrong first. The benchmark's own result
  appears after the label is saved. A correction is stored beside the first label. The page names an episode by the first 12 characters
  of its digest (`episode_sha256` in the export). To open it again, type 8 of them or more.
- **Review tasks**: is this what a real operator would do? Yes, no, or with changes.
- **Weigh mistakes**: one number for each kind of mistake. It is a submission and changes no published score.

Somebody who does not sit at your PC gets the last two parts as one HTML file, and you import the answers they send back:
[PRACTITIONER_REVIEW.md](PRACTITIONER_REVIEW.md).

Notes must hold no personal or customer data. Let people label episodes before they review tasks, because a task review shows the expected
result. Do not import while someone is saving. Ctrl+C closes the page; everything saved is kept.

## 3. Export

One JSON object on each line; `type` is `run`, `episode`, `annotation`, `judgment` or `baseline`.

```bash
python -m minilab.finbench annotations export --out D:/private/rows.jsonl
python -m minilab.finbench annotations export --out D:/private/rows-with-notes.jsonl --with-notes
```

For agreement between annotators, use the annotation rows whose `replaces` is null: they were made before the verdict was shown. An export of
runs on a held-out or private suite is as private as the store.

## 4. Withdraw

This deletes everything one person saved from the store. **A backup of the store, and files that were exported earlier, still hold the
person's rows.** Delete them by hand, then make a new backup.

```bash
python -m minilab.finbench annotations withdraw A-007
python -m minilab.finbench annotations withdraw B-007    # a baseliner; also withdraw in the baseline console
```

## Exit codes and backup

`annotations`: 0 = done; 1 = a bundle was refused; 2 = bad input, or a store or file that cannot be used. `review`: 0 = closed; 2 = refused.

Back up the store file while no command is running. It is the only copy of what people wrote.
