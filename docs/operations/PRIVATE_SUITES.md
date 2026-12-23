# Private suites, held-out splits and leaks

How to run a suite that never leaves your PC, how to replace a held-out split, and how to look for leaked tasks. The decisions
behind it are in [B6](../roadmap/B6.md). Paths and commands are for the project folder with `PYTHONPATH=src`.

## A private suite

A private suite is a spec and a fixture (the bank's data) in a folder of yours.

1. Make the folder `~/.arl/private/acme-ops/`. Any other folder works too, but not one inside a git repository.
2. Put the fixture there, for example `acme-fixture.json`. It needs a `canary` at its top level: a text that
   appears nowhere else, such as a random id. Use at least 16 plain letters (no accents), digits, `.`, `_` or `-`.
3. Put the spec there as `acme-ops.json`. Start from a public spec and change these fields:
   - `schema` to `finbench-spec/0.6` and `split` to `private`. Do this first. Outside `~/.arl/private`, a file that still says `public`
     is an ordinary public suite: nothing stops it from going to a hosted model
   - `spec_id`, `canary` (the same text as in the fixture), `fixture` (the file's name) and `pins.fixture_sha256`
     (if it is wrong, `seal` refuses the suite and names the right one)
   - the tasks. `provenance.origin` of every task template that is not `sourced` is the new `spec_id`. Copied tasks keep
     `state: admitted`, although nobody has admitted them in your suite: run `admit` before you trust a result
   - `pre_registration.expectations_sha256`, if tasks were added, removed or renamed, or have other expectations (`seal` names the right
     one here too), and `expectation_changes` to `[]`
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

`admit` prints a verdict for every task. With a small suite it then says `minimum slice: NOT met` and ends with exit code 1, because a public
suite must cover more kinds of tasks and faults than yours may have. The verdicts still count, and `run` does not need the slice.

If the folder is somewhere else, give the path of the `.json` file instead of the id, to every command
(`--spec D:/private/acme-ops/acme-ops.json`), also to `verify`, `report` and `resume`. A suite cannot have the id of a public or held-out one,
in any mix of capital and small letters.

Its results are never published: `submit`, the results page and `study publish` refuse them, and `study register-plan` writes no plan for
it. For a client, use the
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

You need the spec files of all earlier held-out splits of this suite under `~/.arl/finrel/` (or the folder given with `--dir`). A
suite's first split can be written again from its seed and admission record with `python -m minilab.finbench.generate heldout`. A
split made by `rotate` cannot: take its file from the backup.

The command makes a new secret seed, builds a split that shares no task with the public split or an earlier held-out split, and runs
admission, which can take many minutes. Only if every task is admitted, it writes to `register.json`: the new split is active, and the old one is
retired with the date. The public spec does not change.

Afterwards:

1. Back up the whole new folder, `~/.arl/finrel/finrel-0.6-heldout-2/`. The seed alone does not bring the split back, so the spec file must
   be in the backup too.
2. Commit `register.json`. Say in the commit message why the old split was retired.

If admission fails or is stopped, nothing is registered. The same holds if somebody else changed this suite's entries in `register.json`
in the meantime. Move the new folder away and run the command again. A retired split takes no
new runs. Its earlier runs can still be resumed, verified and reported.

**Two limits.**
- Each suite can be rotated once. Then its invoices are used up, and the command says so.
- For some task patterns the second split is all that is left: 28 of 50 in `finrel-0.6-dev`, for example. Whoever knows the public split
  *and* the retired one can work out those tasks. So keep the retired split secret. If it was retired because it leaked, a new suite version
  with more invoices is the better answer.

## Hidden suites and hosted models

A hosted provider sees every task you send. So a held-out or private suite goes to a hosted model only if the vendor has stated that the
model has not trained on or seen these tasks, and that the vendor will not train on them or keep them for that. Write the statement into the [study](STUDIES.md) manifest:

```json
{
  "schema": "finrel-study/0.2",
  "id": "acme-pilot",
  "specs": ["acme-ops"],
  "agents": [{"profile": "my-model"}],
  "budget_usd": 20,
  "attestations": [{
    "provider": "openai", "model_id": "model-name",
    "spec_sha256": "<the digest that `private seal` printed>",
    "by": "Name, role, company", "date": "2026-12-20",
    "text": "This model has not trained on or seen these items. We will not train on them or keep them for that purpose."
  }]
}
```

- `provider` and `model_id` are the ones in the hosted profile. If the profile has a `base_url` of its own, the tasks go to that address and not
  to the provider's. The statement must then name the same `base_url`, and it must come from whoever runs that address.
- `attestations` needs `finrel-study/0.2`, which is otherwise the same as 0.1.
- Without a matching statement the study is refused before anything is sent, and so is `run --agent api:...`. `study plan` warns about it. The
  same holds for a retired held-out split.
- A statement for a suite that is public or not in the study is refused, so that no name is published by mistake.
- Each run's manifest keeps the statement. The tool checks only that there is one with these fields. It does not read the text, and nobody can
  check from here that it is true.

A model on your own PC needs no statement. Do not use a local proxy that forwards to a hosted provider: it cannot be recognised.

## Looking for leaks

Every suite has a canary, a text that should never appear anywhere else. This command looks for all of them, the private ones included:

```bash
python -m minilab.finbench canary-scan corpus/ runs/<bundle>
python -m minilab.finbench canary-scan corpus/ --spec D:/private/acme-ops/acme-ops.json
```

It prints file, line number and suite, never the text. Exit code 0: none found. 1: found. 2: something could not be checked: a packed file or an
archive (zip, tar, 7z, Word, Excel, PDF and so on, whatever its name is), an unreadable file or folder, or a link to a folder. The rest is
still checked. A text packed with gzip is read. Texts may be in UTF-8, UTF-16 or UTF-32.

It knows every private suite that lies directly in a folder of `~/.arl/private`, whatever the file is called, and says so if one cannot be read.
Name a suite that is anywhere else, also one folder deeper, with `--spec`.

- "None found" does not prove that a model never saw a suite. A copy without its canary leaves no trace here, and neither does one that
  spells the canary another way, such as base64.
- A held-out split has the canary of its public suite, so the scan names both.

## The CI check

```bash
python scripts/ci/check_private_data.py
```

It prints paths and reasons only. It fails if a committed file

- lies in a private suite's folder,
- holds a held-out or private spec, at any depth of a JSON file,
- is a JSON file about a suite that is not a committed public one: a run's manifest, a record, an admission, a comparison, a study,
  or the summary of a run whose manifest is not committed,
- holds a held-out seed: 64 hex digits, alone or beside the word "seed" (also `seed-2: 0x...` or `seed=b'...'`),
- is JSON that is nested too deeply to be read,
- has a digest that is registered as not public.

It does **not** find:

- a file that an earlier commit added and a later one removed, or anything in the text of a commit message;
- what is inside a packed file or a picture;
- tasks without the spec around them: an `episodes.jsonl` alone, a list of templates, a quoted instruction;
- a fixture alone, unless its digest is registered;
- a spec that still says `public`, or one in another form than a JSON file: JSON lines, JSON with comments, YAML;
- a seed that stands beside another word, in another form than hex, split into groups, or after a name that ends in a number
  (`SEED1 = "..."`, because the digests of public states are written like that).

If it ever fails, the content is already in the git history: remove it there, and treat it as public.
