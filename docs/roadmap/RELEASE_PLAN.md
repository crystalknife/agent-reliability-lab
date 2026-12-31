# Release plan

**Status:** 31 December 2026. Release 1.3.0 is out, and the fixed suite of 1.4.0 is frozen. The owner asked for this plan. It turns [the next plan](NEXT_PLAN.md) into releases: that page says why each step
is worth it and when it is done, this one says what ships together and what it waits for. **On 24 December the owner approved [the complete plan](COMPLETE_PLAN.md) and asked for its next steps in the next release.** They are in 1.3.0; [the milestone page](MILESTONES_1_3.md) says what was built and what is open.

## The releases

| Version | What a user gets | Ready when | Waits for the owner |
|---|---|---|---|
| **1.2.0** ([released](https://github.com/crystalknife/agent-reliability-lab/releases/tag/v1.2.0)) | A suite with a stricter check of the final report, results of four open models, the review page for bankers, the free-GPU notebook | Done on 2026-12-24 | Nothing |
| **1.2.x** | Corrections only: a fault in the package, or a wrong text on the site | A test shows the fault first | Nothing for the site; a word for the package |
| **1.3.0** ([released](https://github.com/crystalknife/agent-reliability-lab/releases/tag/v1.3.0))**: your own agent, a result to decide on, and bank work by Bank-World's method** | P0 to P4 and P6 of the plan: test your own agent; harder forms of the main test; pass, fail or not enough evidence; judges that were put on trial; a package for Harbor; the suite `finrel-casework` | Every milestone on the [milestone page](MILESTONES_1_3.md) meets its "done when", or is left out and said so. Done on 2026-12-28; open: a model's run on `finrel-casework` | Nothing |
| **1.4.0: results that can be cited** ([plan](RELEASE_1_4.md), approved on 28 December, being built: judges, bank and `finrel-core-1` are done and frozen, the first of four models has a [result](../experiments/FINREL-CORE-1-RESULTS.md)) | Stricter judges, the harder bank as standard, `finrel-core-1` fixed for 12 months, results of a strong model with repeats | Its milestones M0, M1, M2 and M4 meet their "done when" | A yes to the release |
| **1.5.0: somebody answers, and something goes wrong** | P5 and P7: a payments bank with a colleague and "prepare only"; stop, take over, recall | Every task is admitted | A banker has read the new rules; two or three more vendors have said how they deploy |
| **Later** | P8 and P10, if P6 or P7 shows that such tasks tell agents apart | as in the plan | One word for each |
| **The first study** | Models compared by a plan registered beforehand: the first result that may rank anything (P11) | The plan's own rules | The models, and a budget if hosted ones take part |

There are no dates. Building is quick, as the work so far shows; answers from people, free GPU hours and decisions are not. A step that is not ready does not hold back a correction.

**When to stop:** if nobody outside has tried 1.3.0 two months after its release (28 February 2027), we stop building and ask why. This holds for 1.4.0 too, whatever is half built.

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
4. Say yes to each merge and to the next release, when they are ready.

PyPI is set up since 24 December 2026, and `pip install finrel` gives the newest release, 1.3.0 ([how](../operations/RELEASE.md), step 5).

## Decisions

| # | Decision | Why |
|---|---|---|
| RP-1 | **OWNER decided (2026-12-24):** the approved steps go into the next release. Before, 1.3.0 was to hold N1 alone | Their words: "we can use it for the next release". A milestone that is not ready is left out and does not hold back the others |
| RP-2 | **CLAUDE DECIDED:** N2 and N3 ship together | Limits for a pass or fail are worth only as much as the judges behind them |
| RP-3 | **CLAUDE DECIDED:** no dates | Every date would depend on people who have not been asked yet |
| RP-4 | **OWNER decided (2026-12-24):** 1.3.0 starts now | The vendors' answers can still change it |
