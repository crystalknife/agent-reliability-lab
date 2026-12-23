# Running a study

A study is several agents on one or more suites, run, compared and published as one thing. This is the operator's guide, from
the first estimate to a published confirmatory result. The runner itself, its budgets and its errors are in
[HOSTED_RUNNER.md](HOSTED_RUNNER.md); why it works this way is in [B5](../roadmap/B5.md).

**No model study has been run yet.** A study of real models needs the owner's model list, budget and API keys.

## 1. The manifest

```json
{
  "schema": "finrel-study/0.1",
  "id": "stage1-pilot",
  "specs": ["finrel-0.6-dev"],
  "agents": [{"profile": "model-a"}, {"profile": "model-b"}, {"reference": "careful"}],
  "configurations": ["single"],
  "seeds": [1],
  "repeats": 1,
  "budget_usd": 50,
  "workers": 4
}
```

| Field | Meaning | Default |
|---|---|---|
| `id` | The study's name: its folder and the start of its entry ids. Lower-case letters, digits, `.`, `_`, `-` | required |
| `specs` | Suites by id. Only a held-out or private suite may be given by the path of its file | required |
| `agents` | `{"profile": id}`, a hosted model from the profiles file; or `{"reference": policy}`, a scripted policy | required |
| `configurations` | `single`, and for `finrel-0.6-team` also `maker_checker` and `three_desk`. A profile then sits at every desk; a reference agent names the team's policy (`careful_pair`, `careful_team`) | `["single"]` |
| `seeds` | Seeds of the suite, for models | the suite's |
| `repeats` | How often a model plays each cell. pass^8 needs 8 | 1 |
| `budget_usd` | The most the whole study may spend. Required with a profile | none |
| `max_usd_per_episode` | The most one episode may spend | none |
| `workers` | Processes that play episodes at the same time | 1 |
| `attestations` | Only with `"schema": "finrel-study/0.2"`, which is otherwise the same as 0.1. A vendor's statement that its model has not trained on or seen a suite, and will not be trained on it. A hosted model gets a held-out or private suite only with one ([how](PRIVATE_SUITES.md#hidden-suites-and-hosted-models)) | none |

A scripted policy plays its whole grid once, whatever `seeds` and `repeats` say: it does the same thing every time, so repeats
of it say nothing about reliability. The file never holds a key; profiles name an environment variable.

A combination that a suite does not have (a team configuration on a suite without teams) is left out for that suite. An agent, suite or
configuration that fits nowhere is refused, so a typing mistake cannot shrink a study unnoticed.

## 2. Plan, run, look

```bash
python -m minilab.finbench study plan study.json                                  # the cost of every run and the total; sends nothing
python -m minilab.finbench study run study.json --out ~/finrel-studies --approve-paid-run
python -m minilab.finbench study status ~/finrel-studies/stage1-pilot
```

`plan` adds up the same estimates as `run --dry-run`, and warns about runs of hidden suites that would not start (a missing attestation, a
retired split). `run` refuses, before it sends or writes anything, without
`--approve-paid-run`, a budget and every key.

The runs go one after another, each on `workers` processes. All of them charge one ledger, `<out>/<id>/spend.jsonl`. Every
request is reserved there before it is sent, so the budget holds for any number of workers. An episode starts only when the
budget left covers its worst case and those of the episodes in flight.

**Stopping and continuing.** The same `study run` command continues a study after any stop. It never plays a finished episode again.

| What happened | What the study does | What you do |
|---|---|---|
| The budget ran out | Stops. The run is resumable | Raise `budget_usd` in the manifest and run the command again |
| Ctrl-C | Lets the episodes in flight finish, then stops. A second Ctrl-C ends them at once | Run the command again |
| The process was killed, or the PC restarted | Finished episodes are on disk | Run the command again |
| A provider failed five times in a row, or refused the key or the account (HTTP 401, 402; 403 except from OpenRouter) | Goes on with the next run | Repair the cause (the key, the credit), or wait for the provider. Then run the command again |
| An attempt was excluded in a study with a registered plan | Stops before the next run, because the study can no longer give rank bands | See "Attempts that do not count" in section 4 |
| `spend.jsonl` is missing | Refuses, because it no longer knows what was spent | Put the file back, or start a study with a new `id` |
| The study's folder was moved or renamed | Refuses to go on with a run that was stopped, because its spending record is tied to the folder's path. Nothing is sent | Move the folder back. Move it only when every run is complete |
| `status` says `failed` | The run was finalised without all its episodes. It is never run again by itself | Look at the bundle. Move its folder away to run it again |

Between two sessions only `budget_usd` and `workers` may change. Any other change is another study and needs its own `id`.

**Size and time.** An episode of a scripted policy takes about 50 kB. A model's can take several times that, so 8 repeats of
`finrel-0.6-dev` (15,240 episodes) need 1 to 4 GB on disk. A run of more than 20,000 episodes is refused at the start, because its
bundle would be too large to verify. Verifying replays every episode, on one processor core: for 8 repeats, from a quarter of an hour
on an idle PC to more than an hour on a busy one. `compare` verifies each bundle once (twice in a team suite), and `publish` does so
again and once more for each entry.

**Workers.** For a hosted model, choose what the provider's rate limit allows. Each worker counts the provider's failures in a row by
itself, so with N workers an outage can cost up to about 5 x N failed requests before the run stops. For scripted policies, about the number of
processor cores. A local model server usually answers one request at a time, so workers do not help there.

## 3. Compare

```bash
python -m minilab.finbench study compare ~/finrel-studies/stage1-pilot
```

It writes `compare-<suite>.json` for each suite with at least two finished agents, and `multiagent-<suite>--<agent>.json` for each
agent that worked both alone and in a team. Without a registered plan the comparison is **exploratory**: it can be published, and it never
ranks anybody.

## 4. From a pilot to a confirmatory study

1. **How large must it be?** From the spread the pilot measured:
   ```bash
   python -m minilab.finbench study plan-size ~/finrel-studies/stage1-pilot --delta 0.10
   ```
   More seeds or repeats do not replace generator templates. If the suite has too few, plan for a larger difference.
2. **Write the plan.** Every pair of agents on success, at a family-wise alpha of 0.05, with the size and its justification:
   ```bash
   python -m minilab.finbench study register-plan ~/finrel-studies/stage1-pilot --spec finrel-0.6-dev --delta 0.10 --out plan.json
   ```
   It refuses when the suite is too small for the difference you ask for. A plan file is never overwritten.
3. **Register it.** Commit the line it prints to `results/finrel-studies/registered-plans.json` and merge. The commit is the proof
   of the date. Do not change the plan file afterwards: its SHA-256 is what was registered.
4. **Run it on a later day (UTC)**, with a new `id`, exactly the plan's suite, seeds, repeats and agents:
   ```bash
   python -m minilab.finbench study run confirmatory.json --out ~/finrel-studies --approve-paid-run \
       --plan plan.json --plan-sha256 <the registered digest>
   ```
   A plan that is not registered, was registered the same day, or describes another study is refused before anything is sent. A study that
   was started without a plan cannot take one later.

The pilot's episodes are never part of the confirmatory result.

**Two judges.** The grader and the oracle can judge an episode of a model differently. `verify` and the record say how many there are, and
the oracle's verdict counts. Read those episodes of the pilot before you write the plan: many of one kind can mean that one of the
two is wrong.

**Who is in the plan.** Models only. `register-plan` leaves the pilot's scripted policies out, because they are not candidates. A plan
that names both models and scripted policies is refused. One that names scripted policies only is accepted, as a test of the pipeline, and
never gives rank bands. Each model is there in one setup: two profiles of one model cannot be told apart in a plan. Without `--agents`,
`register-plan` wants the comparison of the whole pilot: a model whose run is not finished must not drop out unnoticed.

**A plan written by hand.** Before anything is sent, `study run` refuses a plan that could never give rank bands: one that leaves out a pair of
its models on success, does not state `design.seeds` and `design.repeats`, or asks for more generator templates than the suite has.

**Attempts that do not count.** An attempt that ends because of the provider or a spending cap, and not because of the agent, is
*excluded*. One excluded attempt in a cell that two agents share means that this pair is not tested, and the study then publishes
**no rank bands**. Running the cell again does not repair that
([why](../methodology/FINREL_CONFIRMATORY_PLAN.md#what-the-result-means)). So, before a paid confirmatory run:

- set `max_retries` to 4 or 5 in every profile. A confirmatory study is refused with less. The fifth failure in a row stops the run
  before the attempt is given up, and the attempt is played again when you continue;
- leave `max_usd_per_episode` out. The study's budget is still a hard limit;
- make sure that the provider account has credit for the whole study. A refused key or account (HTTP 401, 402; 403 except from
  OpenRouter) stops the run before an attempt is lost. Any other refused request (4xx, except 429) excludes the attempt. So does an
  OpenRouter 403, which can mean a spent key limit: give the key no limit below the study's budget;
- expect that a provider's own content filter can exclude an attempt. Nothing here can prevent that, so look for it in the pilot.

`study run` counts the excluded attempts after each run and stops before it pays for the next one. It names the run and the number.
Read those episodes first. Then you have two choices:

- **Finish without a ranking.** Give the same command with `--without-bands`, each time you run it. The study keeps its plan and is
  published without rank bands.
- **Rank later.** Leave this study unfinished, repair the cause, and register a new plan for a new study. If exclusions cannot be
  avoided, the new plan must first state how they count ([R13](../roadmap/DECISIONS.md)). Nothing here applies such a method yet.

`study compare` says so too when a study can no longer be ranked.

## 5. Publish

```bash
python -m minilab.finbench study publish ~/finrel-studies/stage1-pilot
python -m minilab.finbench.results
```

`publish` refuses a study with a held-out or private suite. It needs every run of the study to be complete, so that nobody chooses among its runs. It verifies and compares the bundles
again, writes one entry per run to `results/finrel/` (with metrics 0.4) and the study's files to `results/finrel-studies/<id>/`. Scripted runs
are re-executed in part. Hosted runs cannot be, so their entries say `verified`, not `reproduced`. If it stops half way, run
it again.

Commit both folders and `frontend/public/data/finrel-results.json` together. The results file shows rank bands only when a study meets
every condition listed at the top of `src/minilab/finbench/results.py`. If a study claims a plan that is not registered, or its runs are
not the planned ones, the build stops and names the reason. It also stops when a comparison reached fewer generator templates than
the plan's minimum. A confirmatory study with excluded attempts is still published, without rank bands.

## 6. What a study can and cannot show

- A study of reference policies checks the pipeline. It is never evidence about a language model.
- Rank bands: a band holds the agents that were not separated from the band's first agent. That does not show that they are equal, and
  two agents of one band can still differ in their own comparison.
- The registration date is only as good as the commit that holds it, and nobody can prove that a run was not left out. Reviewers check the
  git history and the study's folder.
