# The first run of finrel-casework

Played on 28 and 29 December 2026 with `finrel-casework-0.1-dev`. It tests **the tasks and the judge**. It is not a ranking of models: each model has one attempt per task, no banker has read the tasks, and the scores
[cannot be compared with those of the Bank-World paper](CASEWORK.md).

## How far a judge can be trusted
Two questions, as in the paper: do two judges agree, and do they see what is known to be wrong?

**Agreement on real attempts**

| Attempts of | First judge | Second judge | Requirements judged by both | Same verdict | Kappa |
|---|---|---|---|---|---|
| Claude Haiku 5.5, 50 tasks | gpt-oss-120b | Gemma 4 31B | 301 | 94.7% | 0.798 |
| gpt-oss-20b, 44 of its 50 tasks | Gemma 4 26B A4B | gpt-oss-20b | 266 | 88.3% | 0.683 |

The paper reports a kappa of 0.86 and 0.88 for its two judges. Ours stay below that.

**Errors on solutions whose right verdict is known.** Some are correct work, others have one fault that only a reader can see.

| Judge | Correct work rejected, 0.1-dev | in 0.2-dev | Known faults missed, 0.1-dev | in 0.2-dev |
|---|---|---|---|---|
| Claude Haiku 5.5 | 36 of 625 (5.8%) | 16 of 634 (2.5%) | 18 of 164 (11%) | 2 of 164 (1.2%) |
| gpt-oss-120b | 17 of 625 (2.7%) | 11 of 634 (1.7%) | 62 of 164 (38%) | 27 of 164 (16%) |

- **Much of the error was ours.** Both judges disagreed with our verdict in 19 places of 0.1-dev. Another language model then read the case, the requirement and the evidence for each of them; it knew our verdict and what the judges had said. In its reading our verdict was right in 4, wrong in 5, open to both readings in 7, and in 3 the judge was not shown what it needed. [What 0.2-dev repairs, case by case](CASEWORK.md#what-the-first-run-changed-02).
- **The figures for 0.2-dev flatter the judges.** They are measured on the same solutions whose disagreements led to the repairs. New work would show more errors.
- **gpt-oss-120b is too lenient to judge alone,** also after the repairs.
- **The two small open models are not good enough as judges either** (0.1-dev only). gpt-oss-20b rejects 15 of 625 requirements of correct work (2.4%) and misses 69 of 164 known faults (42%). Gemma 4 26B A4B got through 60 of the 268 solutions before the free GPU hours ended, not a random part: 0 of 130 and 15 of 36.

## Do the tasks tell models apart?

| Model | Tasks in one turn: mean reward, solved in full | Tasks with the colleague: mean reward, solved in full |
|---|---|---|
| Claude Haiku 5.5, all 50 tasks | 0.80 (0.64 to 0.95), 19 of 25 | 0.36 (0.16 to 0.56), 8 of 25 |

In brackets: 95% intervals over the tasks. gpt-oss-20b played all 50 as well and finished each of them; 44 are judged, none is solved in full, and its mean reward is 0. For the other six the first judge gave no usable verdict. So the tasks are neither trivial nor impossible, and those with a colleague are the harder half.
All of this is 0.1-dev. No model has played 0.2-dev yet.

**The second judge changes little:** with Gemma 4 31B as the judge, Haiku solves 16 and 7 in full instead of 19 and 8. The checks by code alone leave 20 and 12.

## Were the failures fair?
The same reader went through all 85 points that Haiku failed, 46 checks by code and 39 requirements that both judges failed:

| Cause | Points |
|---|---|
| A mistake of the model | 20 |
| Only follows from one of these mistakes | 53 |
| Our check or requirement was unfair | 7 |
| Can be read either way | 5 |

- **The typical mistake was a paper never opened:** the amendment that changes a limit, the final payroll list. Work then went on with the old figure, and several points failed with it.
- **The seven unfair points were mostly too narrow,** such as a check that knew "July" and not "Jul", or did not read a case's notes. 0.2-dev repairs them and the same weakness in the other tasks, and makes the texts behind the five unclear points clear.
- This is one reader's judgement of one attempt per task. No banker has checked it.

## How it was played
- **Haiku's run:** colleague and first judge gpt-oss-120b, on Kaggle's free allowance for hosted models. The program speaks only to addresses on its own computer, so a small local bridge passed its calls on. **The bridge left out the temperature and the seed:** the models ran at their own defaults, although the run's record says 0. So a second run would differ. No call failed, and the colleague's model answered all 119 times.
- **gpt-oss-20b's run:** on Kaggle's free GPUs with `scripts/casework_gpu.sh`, colleague and first judge Gemma 4 26B A4B, in two sessions. In 14 of 136 answers of the colleague a fixed text stood in for the model.
- **Every attempt and every known solution plays again as recorded** on another computer (`python -m minilab.casework verify`).
- The attempts themselves are not published: they hold the models' raw text.
