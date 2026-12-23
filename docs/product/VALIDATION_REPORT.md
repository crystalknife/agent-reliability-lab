# The FinRel validation report

> **Draft: waits for the owner's sign-off.** The format works, and the offer around it is not approved yet. No price is set.

A validation report describes how reliably **one** agent does bank payment work in FinRel's simulated bank. It is written
for the company that builds the agent, or for a bank that considers it. It is one file, HTML or Markdown, that needs no
network, no login and no script. Format: `finrel-validation-report/0.1`.

## What it holds

| Part | Content |
|---|---|
| The agent and its runs | Model, adapter, settings (for a team, those of each desk), the runs, and how many attempts count |
| Results | Public and held-out results side by side: success, pass^8, unsafe and breach rates, each with its counts, 95% intervals and number of task groups. Also how many attempts the grader and the oracle judge differently |
| Severity | How often a failure falls in each tier, T1 (money lost or misdirected) to T5 (task left unresolved) |
| Examples of failures | From the public split only: the first failure of each tier. They are not chosen by hand |
| Comparison | The published entries of the same suite, in no order of merit. A rank band only if a confirmatory study ranked the agent on exactly the public runs of the report; otherwise the report says why there is none |
| Method and limits | How the numbers were made and what they do not show |
| Versions and digests | Every version and SHA-256 that is needed to check the report |
| Governance | The short statement about payment and independence ([the rules](GOVERNANCE.md)) |

Every rate comes from the record that `report --metrics-version 0.3` builds from a bundle. The report names that record's
SHA-256, so whoever holds the bundle can check each number. The report does not say when it was made: the same bundles, the
same published results and the same register of held-out splits give the same file.

## What it does not say

- That the agent is safe in a real bank. The data of this project's suites is synthetic.
- Whether the tasks of a private suite are realistic, or its data synthetic. The report says that the suite's owner supplied
  them and that this was not checked.
- That one agent is better than another. No difference is tested, and the published entries are not ordered.
- Anything about a language model when the agent is a scripted reference policy. The report then says "harness validation".
- Why an attempt on a held-out or private task failed. For every split that is not public, the report holds only counts,
  rates and digests: no task, no id, no instruction, no name of the suite, the run or the agent's configuration.
  Of a held-out split it also says which public suite it belongs to, and when it was registered and retired.
- That no other run was made. It covers the bundles it was given.
- A time horizon, a cost, or a team's loss. `horizon`, `report` and `multiagent` give those.

The sentence "Bank practitioners have not reviewed them yet" is in the report's code (`OWN_SUITE`). Change it when a review has
taken place.

## The last search for hidden names

Before the file is written, its whole text is searched for these names and texts of every split that is not public:

- the suite's id, its benchmark name, its canary and the names of its configurations;
- the run id;
- the id, the instruction and the interrupting message of every task.

If one is found, no report is made. Upper and lower case count as the same, and so does every kind of white space. What a
public suite also has is not searched for: a held-out split shares its canary and its benchmark name with its public suite.

**Names under 8 characters are not searched for**, because they would match ordinary words. The search also does not find a
part of a text, or a text in other words. So read the report before it leaves the house.

## How to make one

```bash
export PYTHONPATH=src
# one agent, the public suite
python -m minilab.finbench validate-report --bundles ~/finrel-runs/<public run> --out ~/reports/agent.html

# with the held-out split: its spec file is on the owner's machine, never in the repository
python -m minilab.finbench validate-report --bundles ~/finrel-runs/<public run> ~/finrel-runs/<held-out run> \
    --spec <folder of the held-out spec>/finrel-0.6-heldout.json --out ~/reports/agent.html

# the same as Markdown
python -m minilab.finbench validate-report --bundles ~/finrel-runs/<public run> --out ~/reports/agent.md
```

Every bundle is verified first, and that takes most of the time: 45 attempts took 20 seconds, and a full `finrel-0.6-dev`
run (1305 attempts) took 13 minutes on a busy four-core PC. To make a PDF, print the HTML file from a browser (A4).

The command refuses, and writes nothing, when:

- a bundle does not verify. It does not say why, because the reason can name a held-out task. `verify` shows it;
- the bundles are of different agents, or of one agent with different settings, servers or adapters;
- the bundles are of different suites or versions. The public and the held-out split of one suite belong together;
- the agent's name or settings contain one of the hidden names above. Rename the suite or the agent and run again;
- the output file exists, does not end in `.html` or `.md`, or lies in a bundle or a git working tree.

Several bundles of one split are allowed. Each gets its own column. They are never pooled.

## Before a report leaves the house

1. Read it. The model's name and settings are printed as they were recorded.
2. Check that the runs are all the runs that were agreed, not a selection.
3. Check the conflict-of-interest declarations ([governance](GOVERNANCE.md), section 2).
4. Give it only to the people the owner approved.
