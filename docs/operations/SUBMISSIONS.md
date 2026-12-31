# Sending a FinRel run from outside

Anyone can run a public FinRel suite and ask for the result to be published. The run is yours; the check is ours.
Publishing an entry never ranks an agent: rank bands come only from a confirmatory study whose plan was registered
before its first run ([B5](../roadmap/B5.md)).

No GPU of your own? [FREE_GPU.md](FREE_GPU.md) has a notebook that does sections 1 to 3 on a free one.

## 1. Before you run

What a run records cannot be changed afterwards: `verify` refuses an edited bundle. Some of it is published. So:

- give a local model a plain name (`my-model-7b-q4`), not a file path;
- keep local paths, email addresses, names of people and internal host names out of model names and hosted profiles
  (`base_url`, `prices.source` and `extra_body` are published);
- put API keys in environment variables only, as [HOSTED_RUNNER.md](HOSTED_RUNNER.md) says.

**Your own agent** ([guide](OWN_AGENT.md)) is taken too. Its entry says "self reported" and stands in a table of its own.

Use a released version: the installed package is enough, a checkout is not needed. Run the whole suite: no `--seeds`, no `--cells`, no
`--templates`, no `--quick`, no `--max-usd-per-episode`, and
for a model its ordinary configuration. A cap per episode ends the long episodes, so a run in which it ended even one is refused.
The run's budget (`--budget-usd`) is still a hard limit. `--repeats 8` is allowed, and pass^8 needs it. Only public suites are
taken.

At least 95% of a model's attempts must count. An attempt that a provider or the environment stopped does not count, and neither
does a local server's timeout: give a slow model a large `--timeout` (at most 600 seconds). The table shows how many counted ("92 of 96 episodes
valid").

**Start with `finrel-0.2-dev`:** the two models of our pilots needed 24 to 80 seconds an episode on free GPUs, so a large suite takes
between several hours and two days.

| Suite | Episodes of a whole run |
|---|---:|
| `finrel-0.1-dev`, `finrel-0.2-dev` | 96 each |
| `finrel-0.6-team` | 801 (one agent) |
| `finrel-0.3-dev`, `finrel-0.4-dev` | 966, 1,029 |
| `finrel-0.5-dev` | 1,701; not for reported results, use `finrel-0.6-dev` |
| `finrel-0.6-dev`, `finrel-0.7-dev` | 1,905, 2,034 |

The whole of `finrel-0.6-dev` is about 100 MB for a scripted policy, and several times as much for a model that lists many records.

**The server of a local model** must support tool calls and give one request at least 16,384 tokens of context, or tasks with several
payments do not fit. The long tasks of `finrel-0.7-dev` may need more.
A reply is cut after 512 tokens unless you say otherwise. For a model that reasons before it answers, use `--max-tokens 2048` or more.

## 2. Run, verify, report

Install the package as in the [README](../../README.md#quickstart). Then:

```bash
# a local model behind an OpenAI-compatible server on this machine
python -m minilab.finbench run --spec finrel-0.2-dev --agent local:my-model-7b-q4 --base-url http://127.0.0.1:8080/v1 \
    --temperature 0 --sampling-seed 7 --workers 1 --out ~/finrel-runs
# or a hosted model: this spends money, up to the budget
python -m minilab.finbench run --spec finrel-0.2-dev --agent api:my-profile --budget-usd 20 --approve-paid-run --out ~/finrel-runs

python -m minilab.finbench verify ~/finrel-runs/<run id>
python -m minilab.finbench report ~/finrel-runs/<run id> --metrics-version 0.4
```

The last line of `run` shows the run id: it is the name of the bundle folder. `report` writes `record.json` into it. Give it no `--weights`
and no baselines: we could not rebuild that record. Keep `--metrics-version 0.4`: without it, `report` writes an older record, which is refused.

- **On Windows:** in PowerShell write each command on one line, without the `\`.
- **If it stops:** `--workers 1` lets you stop with Ctrl-C and go on with
  `python -m minilab.finbench resume ~/finrel-runs/<run id> --base-url http://127.0.0.1:8080/v1`. Without it, Ctrl-C ends the run for good.
  This works only with llama.cpp's `llama-server`, which describes itself. With another server, such as Ollama, start the run again.
- **If lines end in `(model_error)`,** the server does not answer. The run stops at the second failed connection in a row (each worker counts its own).
  Check the address, start the server again and use `resume`. Version 1.1.0 does not stop by itself, and none of the remaining episodes counts.

## 3. What to send

One archive of the bundle folder, under its own name (the run id), with `record.json` in it. The same command works in PowerShell:

```bash
tar -czf <run id>.tar.gz --exclude=transcripts -C ~/finrel-runs <run id>
```

**Did you run `decide` or `compare --json` into this folder?** Move their files out first: `submit` refuses a folder with other files.
The folder may hold only these: `manifest.json`, `episodes.jsonl`, `summary.json`, `verification.json`,
`record.json`, and for a hosted run `spend.jsonl`. The command leaves out a hosted run's `transcripts/`, which hold everything
the model was sent and answered: we do not need them to check a run, so do not send them. `tar` also writes the name of your user account
on the computer into the archive; it is not published.

Open an issue with the form [Submit a run](https://github.com/crystalknife/agent-reliability-lab/issues/new?template=submission.yml):
the suite, the model, and the name to publish as the submitter. A GitHub account is all you need. Do not attach the bundle to the issue,
because issues are public. A maintainer answers with a way to send it.

## 4. What maintainers do

List the archive before you unpack it: `tar -tvzf <archive> | head -20`. It must show one folder, named like the run, and in it at
most the six files of section 3 and `spend.jsonl.lock`, together under 5 GB. If it shows anything else, do not unpack it: a link, a path
that starts with `/` or holds `..`, a longer list or a larger file.

Then unpack it into a new, empty folder outside every git working tree. Never run anything from it. In a checkout of the current `main`:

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
- **The sender's own agent:** always `--reexecute 0` and `verified`. The results file lists it under `own_agents`. We never start the sender's program.
- **Hosted model:** always `--reexecute 0` and `verified`. A provider's answers cannot be reproduced bit for bit.

Read `entry.json` and `record.json` before you commit them, above all the record's `agent` block: it is the sender's own
text, and the checks below know only common forms of private data.

Then commit the entry and `frontend/public/data/finrel-results.json` on a branch. Both are protected files, so list them, in a second
commit, or CI refuses the pull request:

```bash
python -I scripts/check_protected_data.py --write     # after the first commit: it reads committed files
git commit -m "data: list the new entry" data-integrity/protected-data.sha256
```

## 5. What is refused

- a bundle that does not verify, or a suite that is not a public one of this version;
- no `record.json`, one of older metrics than 0.4 (it would leave columns empty, such as the unsafe rate), or one that is not byte for
  byte the record we build from the bundle;
- a run of a model or of the sender's own agent that covers a part of the suite, one in which a cap per episode ended an attempt, or one in which fewer than 95% of the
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
