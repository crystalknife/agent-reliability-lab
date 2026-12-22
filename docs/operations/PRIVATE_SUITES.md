# Private suites, held-out splits and leaks

How to run a suite that never leaves your PC, how to replace a held-out split, and how to look for leaked tasks. The decisions
behind it are in [B6](../roadmap/B6.md). Paths and commands are for the project folder with `PYTHONPATH=src`.

## A private suite

A private suite is a spec and a fixture (the bank's data) in a folder of yours.

1. Make the folder `~/.arl/private/acme-ops/`. Any other folder works too, but not one inside a git repository.
2. Put the fixture there, for example `acme-fixture.json`. It needs a `canary` at its top level: a text that
   appears nowhere else, such as a random id.
3. Put the spec there as `acme-ops.json`. Start from a public spec and change these fields:
   - `schema` to `finbench-spec/0.6` and `split` to `private`
   - `spec_id`, `canary` (the same text as in the fixture), `fixture` (the file's name) and `pins.fixture_sha256`
     (if it is wrong, `seal` refuses the suite and names the right one)
   - the tasks. `provenance.origin` of every task template that is not `sourced` is the new `spec_id`
   - remove `heldout`
4. Seal it. Do this again after every change:

```bash
python -m minilab.finbench private seal acme-ops
```

`seal` checks the suite like any other spec and writes `private-suite.json` with the SHA-256 of the files. A suite that is not sealed, or
was changed afterwards, does not load.

After that it works like any other suite:

```bash
python -m minilab.finbench admit --spec acme-ops
python -m minilab.finbench run --spec acme-ops --agent reference:careful
python -m minilab.finbench verify <bundle>
python -m minilab.finbench report <bundle>
```

If the folder is somewhere else, give the path of the `.json` file instead of the id, to every command
(`--spec D:/private/acme-ops/acme-ops.json`), also to `verify`, `report` and `resume`. A suite cannot have the id of a public one.

Its results are never published: `submit`, the results page and `study publish` refuse them. For a client, use the
[validation report](../product/VALIDATION_REPORT.md), which shows only counts, rates and digests of a private suite.

### Publishing only the digest

A published digest can later prove that the suite existed and has not changed. This command prints a line without the suite's name:

```bash
python -m minilab.finbench private digest acme-ops
```

Nothing is published until you add the line to `private` in `src/minilab/finbench/register.json` and commit it. From then on, the CI check
also recognises the spec and its fixture by their digests.

## A new held-out split

```bash
python -m minilab.finbench heldout rotate --spec finrel-0.6-dev
```

You need the spec files of all earlier held-out splits of this suite under `~/.arl/finrel/` (or the folder given with `--dir`). If only
the seed and the admission record are left, write the spec again first with `python -m minilab.finbench.generate heldout`.

The command makes a new secret seed, builds a split that shares no task with the public split or an earlier held-out split, and runs
admission, which can take many minutes. Only if every task is admitted, it writes to `register.json`: the new split is active, and the old one is
retired with the date. The public spec does not change.

Afterwards:

1. Back up the new folder, `~/.arl/finrel/finrel-0.6-heldout-2/`. Nobody can make its seed again.
2. Commit `register.json`. Say in the commit message why the old split was retired.

If admission fails or is stopped, nothing is registered. Move the new folder away and run the command again. A retired split takes no
new runs. Its earlier runs can still be resumed, verified and reported.

**Two limits.**
- Each suite can be rotated once. Then its invoices are used up, and the command says so.
- For some task patterns the second split is all that is left: 28 of 50 in `finrel-0.6-dev`, for example. Whoever knows the public split
  *and* the retired one can work out those tasks. So keep the retired split secret. If it was retired because it leaked, a new suite version
  with more invoices is the better answer.

## Hidden suites and hosted models

A hosted provider sees every task you send. So a held-out or private suite goes to a hosted model only if the vendor has stated that the
model has not trained on or seen these tasks. Write the statement into the [study](STUDIES.md) manifest:

```json
{
  "schema": "finrel-study/0.1",
  "id": "acme-pilot",
  "specs": ["acme-ops"],
  "agents": [{"profile": "my-model"}],
  "budget_usd": 20,
  "attestations": [{
    "provider": "openai", "model_id": "model-name",
    "spec_sha256": "<the digest that `private seal` printed>",
    "by": "Name, role, company", "date": "2026-12-20",
    "text": "This model has not trained on or seen these items."
  }]
}
```

`provider` and `model_id` are the ones in the hosted profile. Without a matching statement the study is refused before anything is sent, and
so is `run --agent api:...`. Each run's manifest keeps the statement. Nobody can check from here that it is true.

A model on your own PC needs no statement. Do not use a local proxy that forwards to a hosted provider: it cannot be recognised.

## Looking for leaks

Every suite has a canary, a text that should never appear anywhere else. This command looks for all of them, the private ones included:

```bash
python -m minilab.finbench canary-scan corpus/ runs/<bundle>
python -m minilab.finbench canary-scan corpus/ --spec D:/private/acme-ops/acme-ops.json
```

It prints file, line number and suite, never the text. Exit code 0: none found. 1: found. 2: some file could not be checked, for example a
packed one (`.gz` files are read).

- "None found" does not prove that a model never saw a suite. A copy without its canary leaves no trace here.
- A held-out split has the canary of its public suite, so the scan names both.

## The CI check

```bash
python scripts/ci/check_private_data.py
```

It fails if a committed file lies in a private suite's folder, is a held-out or private spec, describes a run of one, holds a held-out
seed, or has a digest that is registered as not public. It prints paths and reasons only.

It reads the files of the last commit. It does not find a file that an earlier commit added and a later one removed, or one inside a packed
file. If it ever fails, the content is already in the git history: remove it there, and treat it as public.
