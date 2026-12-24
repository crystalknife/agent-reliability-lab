# Sending a FinRel run from outside

Anyone can run a public FinRel suite and ask for the result to be published. The run is yours; the check is ours.
Publishing an entry never ranks an agent: rank bands come only from a confirmatory study whose plan was registered
before its first run ([B5](../roadmap/B5.md)).

## 1. Before you run

What a run records cannot be changed afterwards: `verify` refuses an edited bundle. Some of it is published. So:

- give a local model a plain name (`my-model-7b-q4`), not a file path;
- keep local paths, email addresses, names of people and internal host names out of model names and hosted profiles
  (`base_url`, `prices.source` and `extra_body` are published);
- put API keys in environment variables only, as [HOSTED_RUNNER.md](HOSTED_RUNNER.md) says.

Use a clean checkout of a released version, and run the whole suite: no `--seeds`, no `--cells`, no `--templates`, no `--max-usd-per-episode`, and
for a model its ordinary configuration. A cap per episode ends the long episodes, so a run in which it ended even one is refused.
The run's budget (`--budget-usd`) is still a hard limit. `--repeats 8` is allowed, and pass^8 needs it. Only public suites are
taken.

At least 95% of a model's attempts must count. An attempt that a provider or the environment stopped does not count, and neither
does a local server's timeout: give a slow model a large `--timeout`. The table shows how many counted ("92 of 96 episodes
valid").

The whole of `finrel-0.6-dev` is 1,905 episodes. That is about 100 MB for a scripted policy, and several times as much for a model
that lists many records.

## 2. Run, verify, report

```bash
export PYTHONPATH=src
# a local model behind an OpenAI-compatible server on this machine
python -m minilab.finbench run --spec finrel-0.6-dev --agent local:my-model-7b-q4 --base-url http://127.0.0.1:8080/v1 --out ~/finrel-runs
# or a hosted model: this spends money, up to the budget
python -m minilab.finbench run --spec finrel-0.6-dev --agent api:my-profile --budget-usd 20 --approve-paid-run --out ~/finrel-runs

python -m minilab.finbench verify ~/finrel-runs/<run id>
python -m minilab.finbench report ~/finrel-runs/<run id> --metrics-version 0.4
```

`report` writes `record.json` into the bundle. Give it no `--weights` and no baselines: we could not rebuild that record.

## 3. What to send

One archive of the bundle folder, under its own name (the run id), with `record.json` in it:

```bash
tar -czf <run id>.tar.gz --exclude=transcripts -C ~/finrel-runs <run id>
```

The folder may hold only what the tools write: `manifest.json`, `episodes.jsonl`, `summary.json`, `verification.json`,
`record.json`, and for a hosted run `spend.jsonl`. The command leaves out a hosted run's `transcripts/`, which hold everything
the model was sent and answered: we do not need them to check a run, so do not send them.

Open an issue with the form [Submit a run](https://github.com/crystalknife/agent-reliability-lab/issues/new?template=submission.yml):
the suite, the model, and the name to publish as the submitter. A GitHub account is all you need. Do not attach the bundle to the issue,
because issues are public. A maintainer answers with a way to send it.

## 4. What maintainers do

List the archive before you unpack it: `tar -tvzf <archive> | head -20`. It must show one folder, named like the run, and in it at
most the six files of section 3 and `spend.jsonl.lock`, together under 5 GB. If it shows anything else, do not unpack it: a link, a path
that starts with `/` or holds `..`, a longer list or a larger file.

Then unpack it into a new, empty folder outside every git working tree. Never run anything from it:

```bash
export PYTHONPATH=src
python -m minilab.finbench submit <bundle> --external --submitter "Example Lab" --entry-id example-lab-my-model-finrel-0.6-dev --title "my-model on finrel-0.6-dev" --reexecute 0
python -m minilab.finbench.results
python -m minilab.finbench.results --check
```

`submit --external` checks the files first (section 5) and then verifies the bundle. Do not run `verify` or `report` on it
before that: they take files that are much larger.

- **Reference policy:** use `--reexecute 5`. At least one cell must be run again and match. The entry says `reproduced`.
- **Local model:** `--reexecute 0` publishes it as `verified`. It says `reproduced` only if a maintainer runs the same model
  on the same server build (`--base-url`) and the sampled cells match.
- **Hosted model:** always `--reexecute 0` and `verified`. A provider's answers cannot be reproduced bit for bit.

Read `entry.json` and `record.json` before you commit them, above all the record's `agent` block: it is the sender's own
text, and the checks below know only common forms of private data.

## 5. What is refused

- a bundle that does not verify, or a suite that is not a public one of this version;
- no `record.json`, one of older metrics than 0.4 (it would leave columns empty, such as the unsafe rate), or one that is not byte for
  byte the record we build from the bundle;
- a model's run of a part of the suite, one in which a cap per episode ended an attempt, or one in which fewer than 95% of the
  attempts count;
- any other file or folder in the bundle, any link, an `episodes.jsonl` over 4 GiB, any other file over 256 MiB, any JSON file or
  line of one over 4 MiB, more than 20,000 episodes, more than 2,000,000 lines in the spend ledger;
- a hosted run whose spend ledger can be read, but lacks a request that the episodes show: each reply of a paid model needs at least one, in its
  episode and at its desk;
- a submitter who is not named;
- a reference run of which no cell was run again, or whose cells differ;
- a record or entry that shows a local path, an email address or something like a credential, a text of more than 2,000 characters, or a number that
  is not finite;
- a time horizon from synthetic or unchecked baseline times.

## 6. What is published, and what never is

Published: `record.json` (metrics, versions, digests and the agent block) and `entry.json` (title, submitter, date and how
it was checked). A published entry is never replaced.

Never published: episodes, model text, transcripts, the spend ledger, a local server's address or model file path.

`verified` means that the bundle is complete, that every episode replays, and that the scores follow from the episodes. It
does not prove that the named model produced them: someone who writes a whole bundle by hand, with matching digests, is not
found out by it. `verify` does not cover `spend.jsonl` either, so the published cost is what the sender's own ledger says. A ledger
with fewer requests than the episodes show is refused (section 5). Without a ledger, or with one that cannot be read, a run is
taken and shows no cost. Not noticed: an amount that was changed, and a missing request that was sent again after a
failure. A run that nobody here can repeat rests on the sender's word.
