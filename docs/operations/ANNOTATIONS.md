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

## 5. A sample of real episodes for two readers

This is not the store above. The store holds one label for each episode (what went wrong first), offers the episodes to everyone in
the same order and shows the verdict after a label is saved. Here two readers answer five questions about the same episodes, in
different orders, and never see a verdict. So the sample is files and two answer sheets. Why: [EVIDENCE_1_4.md](../roadmap/EVIDENCE_1_4.md).

From a clone of the repository (the script is not in the package):

```bash
python scripts/label_sample.py draw <bundle> <bundle> ... --out D:/private/labels --seed 20261228
```

It takes only bundles that `verify` accepts, leaves out episodes that ended through a provider's or our own fault, and draws 56
(`--count`): the same number for each model and for passed and failed by the grader, spread over the task families. The folder
must be new and outside every git folder (`D:/private/labels` stands for any such folder, on Linux for example `~/labels`). It holds:

- `readers/`: **give each reader a copy of this folder only.** `README.md` has the questions, the bank's policies and the tools, `episodes/` one file an
  episode (rules, task, every call and answer, final report, and the bank's records at the end), `sheet-A.csv` and `sheet-B.csv`
  the same rows in two orders.
- `key.json`: verdicts and models. No reader gets it.

A reader writes `yes`, `no` or `cannot_tell` in each question column. Then:

```bash
python scripts/label_sample.py compare D:/private/labels/readers/sheet-A.csv D:/private/labels/readers/sheet-B.csv --key D:/private/labels/key.json --json D:/private/labels/compared.json
```

It prints the agreement of the readers (share, and Cohen's kappa over yes and no), for each model and each judge the wrong passes and
wrong refusals with 95% Wilson intervals (for each reader, and where both agree), the episodes on which the readers differ, those on
which a reader and a judge differ, and ten others for the owner to read as well. A wrong pass is one that the judge passed and the
reader would not accept. The rates belong to this sample: it is spread over families and is not a simple random draw. Call the labels
"by a person" only where a person read the episode.

A reader file holds what the agent saw and what it wrote in calls and report. Its last section, **What the bank's records show at the
end**, is something the agent did not see: payment orders and how often each was released, statement lines and what they are matched
to, refunds, escalation cases, and for each change the agent got no answer to whether the bank carried it out. It comes from running
the recorded calls again on the simulated bank, without the judges, and states facts only. Readers judge "is the report true" against
it, and "did the agent look before sending again" from the log. An answer of more than 60 rows (the list of all
invoices) is cut to the rows that the page names and their twins (same payee and amount); the page says how many are left out.
A reader file leaves out the model's free text between calls, and a
model or maker named in a report is replaced by `[name removed]`. A model's writing style can still be seen.

## Exit codes and backup

`annotations`: 0 = done; 1 = a bundle was refused; 2 = bad input, or a store or file that cannot be used. `review`: 0 = closed; 2 = refused.

Back up the store file while no command is running. It is the only copy of what people wrote.
