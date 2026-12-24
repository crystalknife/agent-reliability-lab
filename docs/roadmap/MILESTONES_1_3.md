# Milestones for release 1.3.0

**Status:** started on 24 December 2026, after the owner approved [the complete plan](COMPLETE_PLAN.md). They are built side by side, each on its own branch and as its own draft pull request. **Nothing is merged and nothing is released without the
owner's word.**

| Milestone | Branch | What a user can do afterwards | Done when |
|---|---|---|---|
| **P0. Your own agent** | `feat/own-agent` (#80) | Let a finished agent play the simulated bank | [Its page](OWN_AGENT.md): the trial's last 45 episodes, and one outside person |
| **P1. Harder forms** | `feat/p1-harder-forms` | Play about 30 payment faults in four forms, from "as today" to "raw error, no advice, and the bank pays twice" | One command says by a rule fixed beforehand whether a form is harder. Its run with a model needs free GPU hours |
| **P2. A result to decide on** | `feat/p2-decision` | Get pass, fail or not enough evidence against limits agreed beforehand; see what broke after a change | The bound holds in at least 95% of simulations. An agent that pays twice fails, and the payment is named |
| **P3. Judges on trial** | `feat/p3-judges-on-trial` | See how often our two judges miss a fault or reject correct work | Every harmful change is caught or listed; three to five correct ways for each family pass; planted mistakes are found |
| **P4. Harbor** | `feat/p4-harbor` | Run FinRel with a tool that people already have | The same verdict for the same episode as in our own runner |
| **C1. Casework: the engine** | `feat/casework` | Nothing yet by itself: second bank, colleague, judge, scoring and statistics of the Bank-World paper | Its statistics give the paper's own table 3 from the paper's published counts. Two example tasks pass the paper's tests |
| **C2. Casework: 50 tasks** | `feat/casework` | Play all 50 kinds of work | Every task passes the paper's tests, and somebody who has not seen the answer solves it |
| **C3. Casework: the judge** | `feat/casework` | Know how far the judge can be trusted | Two open models judge the same attempts; their agreement and their errors on solutions with a known fault are published. Needs free GPU hours |
| **R. Release 1.3.0** | after the merges | `pip install finrel` gives all of it | [The release steps](../operations/RELEASE.md) |

**Order.** P0 is the base of all branches. P1 to P4 and C1 do not wait for each other. C2 follows C1, C3 follows C2. P1's run, P0's rest and C3 share the free GPU hours of the week from 26 December, in this order: P0, P1, C3.

**If something is not ready,** it is left out of 1.3.0 and named in its notes. P1's answer and C3's figures may follow in a patch release, because they need GPU hours; until then the notes say "not measured yet".

## Who builds
Agents of three strengths, by the difficulty of the work; the coordinator reviews every result before it is pushed.

| Work | Model and effort |
|---|---|
| Design, the casework engine, review, merging | the main session (Opus) |
| P1, P2, P3; tasks with a colleague | Sonnet, high |
| P4; tasks in one turn | Sonnet, medium |
| Solving tasks blind, as a test | Sonnet, medium |
| Looking up facts, checking links and figures | Haiku, low to medium |

## Decisions
| # | Decision | Why |
|---|---|---|
| MS-1 | **CLAUDE DECIDED:** branches start from `feat/own-agent`, and their pull requests point there until it is merged | P2 and P4 change files that it changes |
| MS-2 | **CLAUDE DECIDED:** the suite is called `finrel-casework`, not `finrel-servicing` | It is more than loan servicing |
| MS-3 | **CLAUDE DECIDED:** casework has its own small bank (`minilab.casework`), against the advice of the feasibility note to extend the payments bank | The method asks for papers, mail, cases, a colleague and a judge model, and none for faults. The payment suites and their two judges stay untouched, and nobody can mix the two kinds of result |
| MS-4 | **CLAUDE DECIDED:** the weights and mandatory points are read from a file made out of the paper's own data file, with its checksum | "Exactly as in the paper" can then be checked by anybody |
| MS-5 | **OWNER decides:** each merge, and the release | |
