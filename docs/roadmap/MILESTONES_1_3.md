# Milestones for release 1.3.0

**Status:** started on 24 December 2026, after the owner approved [the complete plan](COMPLETE_PLAN.md). They were built side by side, each on its own branch, and joined in #88. **Released in 1.3.0 on 28 December 2026, with the owner's yes.**

| Milestone | Pull request | What a user can do afterwards | Done when | State on 28 December |
|---|---|---|---|---|
| **P0. Your own agent** | #80 | Let a finished agent play the simulated bank | [Its page](OWN_AGENT.md): the trial's last 45 episodes, and one outside person | Trial complete: 105 episodes, verified. **An outside person is still needed** |
| **P1. Harder forms** | #86 | Play about 30 payment faults in four forms, from "as today" to "raw error, no advice, and the bank pays twice" | One command says by a rule fixed beforehand whether a form is harder. Its run with a model needs free GPU hours | Done with one open model: a bank that pays twice [is harder](HARDER_FORMS.md#what-an-open-model-did), the other two forms are not shown to be. Provisional without a strong model (paid) |
| **P2. A result to decide on** | #85 | Get pass, fail or not enough evidence against limits agreed beforehand; see what broke after a change | The bound holds in at least 95% of simulations. An agent that pays twice fails, and the payment is named | Done |
| **P3. Judges on trial** | #87 | See how often our two judges miss a fault or reject correct work | Every harmful change is caught or listed; three to five correct ways for each family pass; planted mistakes are found | Done. [Gaps found](JUDGES_ON_TRIAL.md); closing them needs a new version of the suite |
| **P4. Harbor** | #83 | Run FinRel with a tool that people already have | The same verdict for the same episode as in our own runner | Done, also run in Harbor itself |
| **C1. Casework: the engine** | #84 | Nothing yet by itself: second bank, colleague, judge, scoring and statistics of the Bank-World paper | Its statistics give the paper's own table 3 from the paper's published counts. Two example tasks pass the paper's tests | Done |
| **C2. Casework: 50 tasks** | #84 | Play all 50 kinds of work | Every task passes the paper's tests, and somebody who has not seen the answer solves it | Done. All 50 are [solved blind](CASEWORK.md#the-blind-test); it found faults in 10 tasks, which are corrected |
| **C3. Casework: the judge** | #84 | Know how far the judge can be trusted | Two open models judge the same attempts; their agreement and their errors on solutions with a known fault are published. Needs free GPU hours | **Published after 1.3.0:** [the first run](CASEWORK_FIRST_RUN.md). Its findings changed the suite to 0.2-dev |
| **R. Release 1.3.0** | #88 | `pip install finrel` gives all of it | [The release steps](../operations/RELEASE.md) | Done |

**Order.** P0 is the base of all branches. P1 to P4 and C1 do not wait for each other. C2 follows C1, C3 follows C2. P1's run, P0's rest and C3 share the free GPU hours of the week from 26 December, in this order: P0, P1, C3.

**If something is not ready,** it is left out of 1.3.0 and named in its notes. P1's answer and C3's figures may follow in a patch release, because they need GPU hours; until then the notes say "not measured yet".

## Independent review
On 28 December three agents that had written nothing of the release read it, each one part, and had to show every finding. All findings are repaired, each with a test.

| Part | Reviewer | Found | The worst |
|---|---|---|---|
| Casework | Sonnet, high | 1 blocker, 4 major, 2 minor | A playing model was told no tool's arguments, so every result would have been worthless. Our tests had used a stand-in for the model; now some go through a real HTTP server |
| Verdicts and money | Opus, high | 1 blocker, 2 major, 4 minor | `decide` crashed on a nearly perfect run, and the crash read as "fail" ([more](DECISION.md#what-an-independent-review-found)) |
| Your own agent, Harbor | Sonnet, high | 4 minor | A record of an own agent could be relabelled as a model's |

A fourth agent (Sonnet, medium) then read only the repairs. It found most of them sound, and 1 major and 4 minor mistakes that they had brought or left. The worst: if the server of the colleague's model refused everything, fixed texts silently took over
under the model's name. They are repaired too, with tests. Two limits stay and are written into the guides: a changed final report still passes casework's `verify`, and the mark in a Harbor folder's name can be worked out by somebody who has the package.

They also checked and confirmed: 7,260 episodes of all nine released suites are the same as before, apart from the checksums of two changed code files; the statistics of `decide` and of casework, by implementations of their own; the amounts of six casework tasks, by hand.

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
