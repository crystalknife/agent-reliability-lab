# P4: where people already work (Harbor)

**Status:** built on the branch `feat/p4-harbor`, not released, not published anywhere, **not yet run in containers or in Harbor**: that state depends on the CI job
`Harbor tasks smoke` (`scripts/ci/harbor_smoke.sh`), and nothing is claimed before it is green. How to use it:
[the guide](../operations/HARBOR.md). Format as of Harbor 0.31.0.

## What it is
`python -m minilab.finbench harbor` writes one Harbor task folder for each episode of a public suite. Three containers: the agent's (plain Python, nothing of
FinRel), the bank's (`bank`: the door of [OWN_AGENT](OWN_AGENT.md), one episode), and a verifier of its own (`harbor-judge`). The bank, the runner, both judges and
every released suite are unchanged. Also new: two scripted floors, and [one payment told step by step](../STORY.md).

## Done when

| | Condition | State |
|---|---|---|
| 1 | One command writes the task folders; the same command gives the same bytes | Done, tested |
| 2 | An episode judged through a generated task equals the one judged by `run` | Done **without containers**: bank as a process of its own, the generated `solve.py` against it, the verifier's Python on its record. Six episodes, with and without a fault |
| 3 | `task.toml` is valid for Harbor | Read once by Harbor 0.31.0's own `TaskConfig` class. Unknown keys would be ignored by it, so this does not prove that every key works |
| 4 | A stranger runs it in Harbor with one command | **Open.** Depends on the CI job `Harbor tasks smoke` (two episodes with Harbor's `oracle` agent, one with `nop`), which has not run yet. Not tried on the build machine. A run by somebody else stays open even when the job is green |
| 5 | Floors beside a result | `report --floors` prints them. Not on the website and not in published result entries |
| 6 | Results for each episode | Harbor gives a reward for each episode. A run's `episodes.jsonl` holds each episode. The published result entries (`results.py`) hold totals only; `export_episodes.py` publishes seven chosen scenarios for the replay page. Unchanged |

## Decisions
All are **CLAUDE DECIDED**.

| # | Decision | Why |
|---|---|---|
| HB-1 | One task folder for each episode | Harbor's unit is a task; the fault is part of the episode and must not be the agent's choice |
| HB-2 | A verifier container of its own; the record comes from the bank, not from the agent's container | The agent can write anything in its own container |
| HB-3 | The bank's address has no random secret (`/finrel`), and it listens on all addresses of its container | A secret would have to be written into the task anyway. Only the agent's container shares the network and no port is published. Kept: refusal of a website's `Origin`, the size and depth limits, one client for each episode. Outside containers the default stays this machine only; anything else needs `--bind` |
| HB-4 | No `Host` check | The door never had one: from a container the bank has another name |
| HB-5 | When the agent's phase ends, Harbor tells the bank (`end`); without a report that is `agent_no_report` | The same ending that `run` records when a program ends without `finish` |
| HB-6 | An agent that never called is not scored | As OA-8: a setup mistake must not read as a verdict about the agent |
| HB-7 | `solve.sh` sends the recorded calls of `careful`, not the script itself | The agent's container has no FinRel and so no expected results. The bank is deterministic, so the episode is the same. The calls are in `solution/`, which Harbor gives only to its oracle agent |
| HB-8 | `reward` is the oracle's success; the grader's is a second key | The oracle's is the workflow success of the metrics record |
| HB-9 | Two floors, `does_nothing` and `escalates_everything`, outside the list of policies; computed on request (`report --floors`), not stored | No released suite, record or admission changes. They say how far no work gets on exactly these episodes |
| HB-10 | Only public suites of the installed package | The images install the package; a private suite would have to be copied into them |

## Floors
Oracle success of the two scripts on the quick selection of `finrel-0.8-dev` (105 episodes, measured 28 December 2026). A check of the test, not a result of any model.

| Script | Quick selection | Whole suite (2,034) |
|---|---|---|
| `does_nothing` | 0 | not measured |
| `escalates_everything` | 0.1714 (18 of 105) | not measured |

The measurement of the whole suite was stopped on the build machine, which was short of memory and time.

## Not built
- Teams of agents. Publishing to Harbor's registry. An adapter for another runner: the task folders are plain files.
- Images pinned by digest, and any limit on the agent container's network.
- Intervals or a report over a Harbor run.
