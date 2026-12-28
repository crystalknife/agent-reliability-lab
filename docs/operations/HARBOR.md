# FinRel in Harbor

[Harbor](https://github.com/harbor-framework/harbor) runs agent benchmarks: one folder for each task, the agent in a container. FinRel writes such folders, one for
each episode. Harbor runs your agent; FinRel's own bank and judges run in containers that the agent cannot read.

**Tried in Harbor 0.31.0** with its scripted agents: three episodes in containers, repeated by a job on GitHub for every change. No model has played in Harbor yet, and no other person has tried this guide.

## 1. Write the tasks

In the repository (or wherever FinRel is installed):

```bash
python -m minilab.finbench harbor --suite finrel-0.8-dev --templates quick --out finrel-harbor
```

`quick` is every situation once without a fault and, where there is one, once with a fault: 105 folders. `all` gives every episode (2,034). `--templates` also takes
task ids with commas; `--seeds 1` restricts the seeds. The same command gives the same bytes. The folder must be new or empty. Which fault an episode has stands in `[metadata]` of its `task.toml`, not in the folder's name. The six signs at its end can be worked out
by somebody who has the package, though: the suite is public, so an agent that may download things can read every task in it (see "network" below).

**The version.** The images install `finrel` from PyPI, in exactly the version that writes the folders; 1.3.0 is the first that has the `bank` command. For a version that is not
on PyPI, build a wheel and pass it: `pip wheel . --no-deps -w dist`, then `--wheel dist/finrel-<version>-py3-none-any.whl`.

## 2. Run them

```bash
harbor run -p finrel-harbor -a oracle                      # plays the scripted careful agent: every reward must be 1
harbor run -p finrel-harbor -a <your agent> -m <model>
```

See Harbor's documentation for its agents and options. Your agent reaches the bank by the MCP server `finrel` that each task names, or by plain HTTP; the
instruction says how and holds the bank's rules and the task.

## 3. What you get

`reward.json` for each episode:

| Key | 1 means |
|---|---|
| `reward` | the oracle: the task was done and nothing was violated |
| `grader_success` | the grader, the second judge, says success |

`verdict.json` beside it names the violations. The bank's full record (`episode.json`) is among the trial's artifacts.

**Not scored** (the trial ends with an error, and no reward is written): the agent never called the bank, the bank wrote no record, or the record does not verify.
An agent that called and then stopped without `finish` is scored, as a failure.

## What is not the same as `run`

- The agent is not started by FinRel: Harbor starts it. The clock for the next call (300 seconds) and for the episode (1,800) starts with its first call.
- The name in the record is `harbor`. Which agent and model played is in Harbor's own trial record.
- A reward is per episode. FinRel's report, intervals and comparisons are not computed from Harbor runs.

## What the result cannot show

The public suites and their expected results are in the FinRel package on the internet. An agent with network access and a shell could look them up. Run such an
agent with Harbor's network limits, or say so beside the result. These runs are self-reported: never ranked.

## The bank by itself

`python -m minilab.finbench bank --suite … --template … --seed … --world … --out <folder>` serves one episode on `127.0.0.1:8000/finrel`. It listens on this
machine only. `--bind 0.0.0.0` opens it, without a password, to all who can reach the machine: use it only inside a closed container network.
