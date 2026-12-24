# Release plan

**Status:** 24 December 2026. Release 1.2.0 is out. The owner asked for this plan. It turns [the next plan](NEXT_PLAN.md) into releases: that page says why each step
is worth it and when it is done, this one says what ships together and what it waits for. The owner started 1.3.0 on the same day ([state](OWN_AGENT.md)). Nothing
after it is approved yet: it starts with the owner's word.

## The releases

| Version | What a user gets | Ready when | Waits for the owner |
|---|---|---|---|
| **1.2.0** ([released](https://github.com/crystalknife/agent-reliability-lab/releases/tag/v1.2.0)) | A suite with a stricter check of the final report, results of four open models, the review page for bankers, the free-GPU notebook | Done on 2026-12-24 | Nothing |
| **1.2.x** | Corrections only: a fault in the package, or a wrong text on the site | A test shows the fault first | Nothing for the site; a word for the package |
| **1.3.0: bring your own agent** | A finished agent plays the simulated bank through MCP or plain HTTP, and a quick suite of 105 episodes ([N1](NEXT_PLAN.md)) | One person other than the author has done it from the instructions alone | The answers of 3 to 5 vendors to two questions; a person for the trial |
| **1.4.0: a result to decide on** | Honest bounds, limits agreed before the run, pass, fail or not enough evidence, and judges that were attacked on purpose (N2, N3) | The bound holds in a simulation; every harmful change is caught or listed | The go for N2 and N3 |
| **1.5.0: when something has gone wrong** | A new suite `finrel-0.9-dev`: stop, take over, recall (N4) | Every task is admitted, and an open model neither passes nor fails everything | A banker has read its three new rules |
| **The first study** | Models compared by a plan registered beforehand: the first result that may rank anything (N5) | The plan's own rules | The models, and a budget if hosted ones take part |

There are no dates. Building is quick, as the work so far shows; answers from people, free GPU hours and decisions are not. A step that is not ready does not hold back a correction.

**When to stop:** if nobody outside has tried 1.3.0 two months after its release, we stop building and ask why.

## Rules for every release
- Suites, environments, graders, oracles and metrics that were released never change. A repair is a new version beside the old one.
- A new minor version (1.x.0) brings new suites or commands. A patch (1.x.y) corrects. A run of a model is finished with the version that started it.
- No release without a green CI run on the exact commit, a changelog, and a trial of the package in an empty environment. The steps are in [RELEASE.md](../operations/RELEASE.md).
- A released file is never replaced. If one is broken, its release notes say so at the top, and the next patch follows. The site goes back with
  [the rollback procedure](../deployment/ROLLBACK_PROCEDURE.md).
- Everything runs for ₹0. What costs money waits for the owner.

## Release 1.2.0, step by step

| Step | State |
|---|---|
| The judges corrected and the suite admitted in full on the corrected code ([SCORE_REPAIR.md](SCORE_REPAIR.md)) | done |
| Version, changelog, documents and site brought up to date (#78) | done |
| CI green on `main` (`a8442f7`), the site online with that commit | done |
| Tag `v1.2.0`, wheel and dataset archive on GitHub; the wheel installed from there in an empty environment, one suite run and verified | done, 09:17 UTC |
| The notebook moves to the new wheel, whose sha256 it checks | done; not yet run on a GPU with it |

## What only the owner can do for the next one
1. Send the [review page](https://agent-reliability-lab.pages.dev/review/) to at least two people who work in bank payments.
2. Ask three to five vendors: *Does your agent release payments, or only prepare them? Would you run this test, and what would stop you?*
3. Find one person, other than the author, who tests an agent of their own with [the guide](../operations/OWN_AGENT.md) alone.

PyPI is set up since 24 December 2026, and `pip install finrel` gives 1.2.0 ([how](../operations/RELEASE.md), step 5).

## Decisions

| # | Decision | Why |
|---|---|---|
| RP-1 | **CLAUDE DECIDED:** 1.3.0 is the smallest step that lets a stranger test their own agent, and nothing else is added to it | Until that works, nobody outside can use FinRel for their own product |
| RP-2 | **CLAUDE DECIDED:** N2 and N3 ship together | Limits for a pass or fail are worth only as much as the judges behind them |
| RP-3 | **CLAUDE DECIDED:** no dates | Every date would depend on people who have not been asked yet |
| RP-4 | **OWNER decided (2026-12-24):** 1.3.0 starts now (NP-1), before the vendors were asked | It is the largest step so far. The vendors' answers can still change it |
