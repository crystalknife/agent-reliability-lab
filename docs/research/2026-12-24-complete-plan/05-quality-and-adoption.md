# What makes an agent benchmark one of the best, and where FinRel falls short

24 December 2026. Question 5 of the research round. **[C]** = read at the source (web pages partly through a fetch tool that answers questions about the page). **[S]** = abstract, search result or second hand. **[R]** = calculated here, or read in the repository (branch `feat/own-agent`, eb0441c). No mark: my judgement.

## Findings first

1. **Package FinRel for Harbor now, not later.** Our notes put it off because Harbor "asks for parity runs". That holds only for adapters inside Harbor's own repository. Harbor Hub, open to everyone since 15 December 2026, lets any account publish [C]. One package can then be run from Harbor, Inspect, Prime Intellect's verifiers and OpenEnv.
2. **Strong models may cost nothing.** The plan says they need paid calls. Kaggle gives accounts a free allowance for hosted models, Claude and Gemini among them. Users reported $10 a day and $100 a month in March 2026 [C]. One minute in the owner's account settles it.
3. **Our held-out splits protect less than we say.** They come from the same public templates. Training on reworded copies raises held-out scores by 10 to 11 points at realistic rates [S]. Whole situations must stay unseen, not only their numbers.
4. **Wrongly rejected answers are the unchecked half of our scoring.** An audit of 20 benchmarks found that official graders reject 31% of valid solutions [C]. N3 only tests whether bad runs are caught.
5. **The plan's 14 to 19 points is right for a sample, too pessimistic for the full suite.** With all 678 episodes, 57 situations should separate two models by about 10 to 14 points [R, estimate]. GPU time was overestimated two to four times.
6. **A pass limit of 52 per 1,000 fails good agents.** One that loses money in 1% of situations fails 44% of the time [R]. N2 needs this sentence.
7. **No banking operations benchmark appears in the newest OpenAI and Anthropic releases we read** [C]. The place is open. But benchmarks got there through companies, labs or independent evaluators, not through a lone author's launch.

## 1. Scorecard

Yardsticks: the Agentic Benchmark Checklist (ABC) and BetterBench, both as described in ["How to Create a Benchmark"](https://arxiv.org/abs/2612.05127) (4 Dec 2026) [C]; and [Epoch AI's review rubric v1.1](https://epoch.ai/data/benchmark-reviews-documentation/methodology) (7 Dec 2026) [C]. Epoch's is the best outside test: it gives public verdicts, and most of its first 15 were "Flawed" [S].

| Criterion | Source | FinRel today [R] | Gap | Smallest fix | Size |
|---|---|---|---|---|---|
| Outcome checked in the final state, no model as judge | ABC | Yes, two judges | None | Keep | - |
| Bad runs are rejected | ABC, Epoch | Scripted bad agents, two judges | No systematic attack | N3 as planned | M |
| **Good runs are accepted** | Fidian audit; Epoch counts both errors | Careful policy passes | Different correct paths untested. The status-check rule (POL-3) fails 35 to 46% of pilot episodes | 3 to 5 different correct solutions per family; both judges must pass them | M |
| Under 20% scoring defects in 50 random tasks | Epoch | Never measured | No outside reader | Publish 50 random tasks with full traces; ask two practitioners | S to prepare |
| Do-nothing and trivial agents score near zero | ABC | Nothing 0; escalate-all 7 to 8%, but 100% on F3 and D1 | Known only in a position paper | Put floors beside every result; add cases to F3 and D1 where escalating is wrong | S, then M |
| Human baseline, same interface | ABC, Epoch | Console built, no session | Nobody knows if people can do it | 5 people, 10 tasks each, called a feasibility check | S to prepare |
| Written or checked by practitioners | Both | None | The largest hole in validity | The two bankers already asked for | Owner |
| Models given a fair chance | Epoch | 4-bit, temperature 0, one prompt | Scores may be too low | Makers' settings; one second harness (Harbor) | M |
| At least 5 runs per model | Epoch, 2612.05127 | One | No pass^k | 5 runs of the quick set | GPU time |
| Clustered uncertainty, corrected tests | ABC | Yes, better than most | Default weights leave 30.7 effective situations | Equal weights as headline (N2) | S |
| Headroom at both ends | Epoch | Four open models: 26 to 52% | No strong model | See finding 2 | S, owner |
| Unseen tasks and refresh | ABC | None for 0.8-dev; older splits share templates | See section 5 | Sealed situations | M |
| Settings, prompt, scoring public | Epoch | Yes, pinned | Published records hold totals, **no outcome per episode** | A table: episode, situation, verdict | S |
| Versions change with every score change | Epoch | Yes | None | Keep | - |
| Weaknesses stated | ABC | Yes, 14 in each record | None | Keep | - |
| Retirement rule | 2612.05127 | None | No end written down | Example: retire a level when three models from three makers pass 90% | S |
| Paper | Inspect's register | None | Blocks the register | Short paper on method and pilots | M |

**Where FinRel is already strong:** exact replay, two judges, admission tests, pre-registration, clustered statistics and honest limits. In a survey of 445 benchmark papers only 16% used statistical tests [C, 2612.05127]. **Where it is weak:** everything that needs another person or a strong model.

### Audits that matter for us
- **[Fidian](https://arxiv.org/abs/2612.39507)** (23 Dec 2026) [C]: 20 benchmarks, 17 models, about 50,000 runs. 31% of valid solutions rejected, 20% of accepted ones invalid. 5 of 20 met its bars.
- **[Epoch on Terminal-Bench 4](https://epoch.ai/benchmarks/terminal-bench-4/review)** (4 Sep 2026) [C]: Flawed. Defects in 30 of 66 tasks: 19 pass wrong work, 11 fail right work, often through unstated requirements. That is POL-3's risk.
- **[Epoch on Vending-Bench 2](https://epoch.ai/benchmarks/vending-bench-2/review)** (21 Oct 2026) [C]: Flawed, partly because one tool reported success and did nothing. In FinRel every such fault must stay deliberate and documented.
- **[OpenAI on SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)** (23 Feb 2026) [C]: 59.4% of 138 audited tasks had material flaws, after human checks.
- **[Scale AI](https://arxiv.org/abs/2609.34262)** (28 Sep 2026) [C]: confirmed cheating on one benchmark rose from 24% to 73% between two models, mostly by reaching the reference solution. **Our wheel ships the expected results.** An agent on the same machine can read them.

## 2. How the leading benchmarks got used

**AutomationBench (Zapier), our closest relative.** Simulated business apps, checks on the final state, some finance work. Launched 20 April 2026. Eleven weeks later [Artificial Analysis](https://artificialanalysis.ai/articles/announcing-zapier-automationbench-aa) ran its private part (6 Jul 2026) [C]. OpenAI and Anthropic now cite it. [Version 1.5](https://zapier.com/blog/behind-the-scenes-automationbench-1-5/) (7 Dec 2026) [C] uses pass^5 as headline and repaired over-strict checks. The [public set](https://github.com/zapier/AutomationBench) went from 600 to 30 tasks and is called no predictor of the official score [C]. A company stands behind it.

**Terminal-Bench.** [Launched 19 May 2025](https://www.tbench.ai/news/announcement) with 80 tasks by Stanford and the Laude Institute; [cited in the Claude 4 release](https://www.anthropic.com/news/claude-4) three days later [C]. It then built Harbor, the format others use, and kept repairing: [28 of 89 tasks](https://arxiv.org/abs/2611.08417) [C].

**tau-bench (Sierra).** June 2024. [In Anthropic's October 2024 announcement](https://www.anthropic.com/news/3-5-models-and-computer-use) beside SWE-bench Verified [C]. The [third version](https://arxiv.org/abs/2603.04370) added banking knowledge in March 2026 and repaired over 75 older tasks [S]. Neither new release below names it.

**Vending-Bench (Andon Labs, a start-up).** Two Hacker News posts in April 2025 got 14 and 5 points. [xAI used it for Grok 4](https://spacexsi.com/news/grok-4) on 9 July 2025 [C]. Stories about odd model behaviour later got [196](https://news.ycombinator.com/item?id=48803762) and [179](https://news.ycombinator.com/item?id=50960488) points [C].

**What makers cite now** [C]: [Claude Opus 5.6](https://www.anthropic.com/news/claude-opus-5-6) (21 Dec 2026) names Terminal-Bench 4.1, AutomationBench 1.5, FrontierCode and, for finance, FrontierFinance. [GPT-6 Astra](https://openai.com/index/gpt-6-astra/) (Sep 2026) names OSWorld 2.0, AutomationBench and Terminal-Bench 4.0. Neither names GAIA, tau-bench or SWE-bench Verified.

**In common:** a check without opinion, room above the best model at launch, a known name or an independent evaluator, a maintainer who repairs, and one number that is easy to repeat.

| Lever | One author without money? |
|---|---|
| Runs in tools people already use | **Yes.** The best one |
| Short true stories with a replay ("the bank paid, the reply was lost, the model paid again") | **Yes.** FinRel has traces |
| Fast, public repairs and clear versions | **Yes** |
| Own audit against Epoch's rubric, then a mail to Epoch | Yes; no request procedure was found, so they may not answer |
| A cheap run (minutes, few dollars) | Yes: the quick set of 105 |
| Independent evaluator with a sealed set | Only by asking, once a sealed set exists |
| Brand, launch partner, paid experts | No |

**Against us:** 63% of 231 benchmarks in 2025 releases were used by one builder only [S, already in our notes]. I found no lone author among these stories. The realistic first aim is use by agent builders and vendors, not a line in a release note.

## 3. Integration

Versions on 24 December 2026: Harbor 0.31.0, inspect_ai 0.3.298, inspect_evals 0.30.0, inspect_harbor 1.0.1, OpenEnv 1.2.0, verifiers 0.5.2 [C, GitHub].

### Harbor: do this first (M, about one milestone)
**Rules** [C, [docs](https://docs.harborframework.com/llms.txt)]: a task is a folder with `task.toml`, `instruction.md`, `environment/`, `solution/solve.sh` and `tests/test.sh`. The test writes the reward to a file. MCP servers can be declared and run in a neighbouring container. [Publishing](https://docs.harborframework.com/harbor-hub/publish.md) is one command and private by default. A listing among Harbor's own adapters is extra: a pull request, every reference solution passing, and parity runs on both sides.

**The precedent is exact.** Harbor's [tau3-bench adapter](https://github.com/harbor-framework/harbor/tree/main/adapters/tau3-bench) puts the environment behind MCP in a second container and scores with the original evaluator. The same agent got 65.4 there and 64.1 in the original [C].

**What to build:**
1. A mode of the agent door that serves one episode on the container network. Today it listens only on 127.0.0.1, uses a random address, starts the agent itself and allows one client [R].
2. Closing the episode when an agent stops without `finish`, through Harbor's collect step.
3. A generator that writes one folder per episode: 105 for the quick set, 678 for all.
4. `solve.sh`, which plays the careful policy through the door.
5. A verifier in its own container that replays the episode and asks the second judge.

**Fit:** good. The bank is deterministic, and faults depend on calls, not on the clock. Bank, plans and answers stay out of the agent's container. This closes the hole that an agent can read the package.

**Same results?** The verdict on a given episode: yes, same bank and same judge. A model's score: **no**. Another harness means another prompt and loop, and that alone can move scores by about 20 points [C, 2611.08417]. Publish it as "agent plus harness", never in one table with FinRel's own runner.

**Risks to test first:** clients that open several MCP connections; clients that repeat a call by themselves, which in FinRel can be a second payment; the 0.25-second rule for one turn. It needs Docker; free GitHub runners should do, as the owner's computer is small.

### Inspect (M, needs the paper)
Since 8 May 2026 [inspect_evals](https://github.com/UKGovernmentBEIS/inspect_evals/blob/main/EVAL_REGISTER.md) takes no code, only entries that point to an outside repository [C]. The [register](https://github.com/UKGovernmentBEIS/inspect_evals/blob/main/register/README.md) wants an arXiv link, a pinned commit, `@task` functions and logs of two models over all samples [C]. These can be small: an accepted entry used two local Qwen 2.5 models [C]. Build a thin package that calls the model through Inspect but keeps FinRel's own loop and judge. Then prompt, loop and verdicts are FinRel's own. Do not use Inspect's tool loop: it cuts tool output at 16 KiB by default [C]. Without the paper, `inspect_harbor` already runs Harbor sets [C].

### Hugging Face (S as a dataset, no real ranking)
A dataset with a card needs only the owner's account. The [benchmark feature](https://huggingface.co/docs/hub/eval-results.md) is a beta with an allow-list, and ranks models, not agents [C]. Harbor is on its [list of frameworks](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/eval.ts) [C]. Post the card and the outcomes per episode. Leave out expected results: a dataset there is easy to crawl.

### Environment hubs (nothing extra now)
[OpenEnv](https://github.com/openenv/OpenEnv) and [verifiers](https://github.com/PrimeIntellect-ai/verifiers) both load Harbor tasks [C]. Verifiers names support for Harbor 0.24, single-step tasks, with prebuilt images for verifiers, so test it. These hubs serve training. Tasks used for training must not be used for ranking.

### Kaggle: a trial of one hour, before anything is spent
- Kaggle has a [Harbor starter template](https://github.com/Kaggle/kaggle-benchmark-harbor-starter-template) (28 Nov 2026) and a [quota command](https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md) for hosted models [C].
- **Allowance:** the documentation's example shows $5 a day and $100 a month; a [user's screen](https://github.com/Kaggle/kaggle-benchmarks/issues/76) in March showed $10 and $100 [C]. Neither is a promise.
- **Limits:** the token for local use covers only some models; the rest run on Kaggle [C]. Some calls are [blocked by country](https://github.com/Kaggle/kaggle-benchmarks/issues/44) [C].
- **What it could buy:** by our notes' prices the quick set costs about $8 to $14 on a Sonnet-class model, the full suite $54 to $90 [R]. Reasoning may cost more.
- **Owner's step:** log in, run `kaggle benchmarks quota` and `kaggle benchmarks tasks models`, read the terms.

## 4. Statistics

I recalculated the plan from the totals of the four 0.7 pilots (148 or 110 episodes, 54 or 46 situations). It rests on more data than before, but no strong model.

**The plan's numbers**

| Plan says | Result |
|---|---|
| 57 situations separate 14 to 19 points | **Right** for a sample with 2 to 3 episodes per situation (13.7 to 18.6) |
| About 24 points as weighted today | About right (22.6; 30.7 effective situations) |
| 120 situations: 10 to 15 points | Right for one planned comparison (9.5 to 12.8). Four models, all pairs: 12 to 16 |
| At most 52 or 154 per 1,000 after no loss | **Right** |
| 24 GPU hours for 480 episodes | **Too high.** At the measured 0.7 to 1.25 minutes: 6 to 10 hours. Sampling with reasoning may be slower |

**Independent situations needed** (80% power, 5% error, equal weights) [R]

| Gap | Sample, one comparison | Full suite, one comparison | Full suite, four models, all pairs |
|---|---|---|---|
| 15 points | 48 to 88 | 27 to 49 | 41 to 75 |
| 10 points | 108 to 197 | 60 to 109 | 92 to 168 |
| 5 points | 430 to 785 | 239 to 436 | 368 to 672 |

"Full suite" means about 12 episodes per situation. It assumes that situations explain about a fifth of the variation, as in three of the four pilots. For Nemotron it was about 70%, and there more episodes hardly help. Five points is out of reach. A sign-flip simulation agrees roughly: 57 situations found a true 15-point gap in 78% of trials.

**Templates, instances or repeats?**
1. First use the full suite instead of a sample. It takes about 8 to 14 GPU hours per model and lowers the smallest visible gap by about a quarter.
2. Then add situations. Beyond about 12 episodes per situation nothing else helps much.
3. Repeats add little to comparing models. They are needed for pass^k. Five runs of the quick set are 525 episodes, about 6 to 11 GPU hours.

So N6's sentence that other numbers add little is right beyond the full suite, not below it.

**The safety limit (N2)** also needs the bad cases:

| Situations | Upper bound per 1,000 after 0, 1, 2, 3 losses | Agent that loses in 1% of situations passes a limit of 52 |
|---|---|---|
| 57 | 52, 81, 107, 131 | 56% of the time |
| 120 | 25, 39, 52, 64 | 88% |

The bound treats our situations as random draws from the situations of real work. They were chosen by hand. The report should say this beside the number.

**The first public ranking must have:** a plan registered before the run; equal weights; the full suite; 5 runs of the quick set at the makers' settings; one harness and one budget; the scored share per model; floors and the careful policy in the table; groups instead of ranks; accepted and rejected runs both checked; two practitioners who have read the rules; at least one strong model. Until then, call results pilots.

## 5. Keeping it from being solved by reading

| Measure | Evidence | Use for FinRel |
|---|---|---|
| New numbers, same situations | [Reworded copies help almost as much as exact ones](https://arxiv.org/abs/2602.12413) (12 Feb 2026) [S] | Stops copying of answers, not learning of the trick. Keep, claim less |
| **Unseen situations** | OpenAI now advises privately written tasks [C]; AutomationBench does it [C]. But [a private set stops only direct leaks](https://arxiv.org/abs/2608.29463) [S] | The main measure |
| Answers out of the agent's reach | Scale AI: cheating fell to 11% and 0% in later versions [C] | Harbor package |
| Canary strings | They mark, but cannot stop a crawler [C, 2612.05127] | Already there. Keep |
| Refresh | Recommended, with rules written before [C, 2612.05127] | Once a year, or when a level is full |

**Proposal: keep the 63 new situations of N6 sealed.** The 57 public ones stay for practice and debugging. Sixty-three sealed situations separate two models by about 10 to 13 points with a full set, 13 to 18 with a sample [R]. The price: we lose the finer comparison that 120 together would give. Twenty or thirty sealed ones would not carry a ranking (14 to 26 points).

Publish for the sealed set: its checksum, the families, the number of cases, and results by family. Let two practitioners read it under a promise. Retire a sealed set by publishing it. The weak point is trust: only the owner can run it. Sending it to a model provider also shows it to them, so use terms that exclude training. This inference from training studies to agent tasks is mine; nobody has tested it on FinRel.

## What I could not find or check
- Kaggle's real allowance for this account, its terms on publishing results, and whether FinRel can be installed there.
- Whether real agent programs work with the door from another container. Nothing was built or run.
- Any case of a lone author's agent benchmark reaching a release note. Not found is not proof.
- Outcomes per episode of the pilots are not in the published records, so the share explained by situations comes from interval widths. It should be calculated from the raw files.
- BenchJack, the contamination papers and Epoch's list of 15 were read only as abstracts or summaries.
- LangSmith and Braintrust were not examined; METR's time horizons, GAIA and OSWorld not in depth. HAL's harness is archived (last change July 2026) [C].
