# finrel-casework: how to use it

50 pieces of bank work, scored by the method of the Bank-World paper ([what is the same and what is not](../roadmap/CASEWORK.md)). A language model judges part of the work, so a result depends on the judge: always name it.

This is `finrel-casework-0.2-dev` with `casework-judge/0.2`, not yet in a release ([what changed](../roadmap/CASEWORK.md#what-the-first-run-changed-02)). `finrel-casework-0.1-dev` is played with finrel 1.3.0; its results are not comparable with these.

## Look at a task
```bash
python -m minilab.casework list
python -m minilab.casework show SQ-22     # request, papers and what is scored: contains the answer
```

## Do a task yourself, or let an agent with a terminal do it
```bash
python -m minilab.casework work my-try --task MQ-10
python -m minilab.casework work my-try open_record '{"id": "M-1001"}'
python -m minilab.casework work my-try --say "26,775.00 can be released now. Which account is it for?"
```
In a task with a colleague (MQ), `--say` sends a message and shows the answer; the attempt ends when your message asks nothing and the colleague has nothing to add. In a task in one turn (SQ) it is the final report and ends the attempt.

## Let a model play
The model runs behind an OpenAI-compatible address on this computer (llama.cpp, Ollama, vLLM).
```bash
A=my-model@http://127.0.0.1:8081/v1
J=judge-model@http://127.0.0.1:8082/v1
python -m minilab.casework play --agent $A --colleague $J --attempts 8 --out runs/my-model
python -m minilab.casework judge runs/my-model --judge $J
python -m minilab.casework verify runs/my-model
python -m minilab.casework score runs/my-model
```
- **It can be stopped at any time.** The same command goes on where it was.
- **`verify`** plays every record again and compares the bank's answers, the checks and the end. It cannot show who wrote a message: a final report that was changed afterwards still fits. So a result is as trustworthy as the person who ran it.
- **Without `--colleague`** a fixed text plays the colleague. It knows a question only by certain words, so an agent that asks in an unusual way may get no answer. Name this in a result.
- **Eight attempts for each task** are the paper's number. With fewer, `score` leaves out the measures it cannot give.
- **A run that was interrupted** goes on with the same command. `score` says how many attempts were not played, not judged, or ended early; name these numbers with the result. It also says how often fixed texts stood in for the colleague's model.
- **A second judge:** the same `judge` command with another model and `--name second`. `score` then shows how far they agree.

## Try the judge first
A judge that waves everything through makes every result worthless.
```bash
python -m minilab.casework controls --out runs/controls
python -m minilab.casework judge runs/controls --judge $J
python -m minilab.casework score runs/controls
```
These are solutions whose right verdict is known: correct ones, and some with one fault that only a reader can see, such as a letter that calls a requested release done. The answer says how much correct work the judge rejects and how many faults it misses.

## What a score means
- **1** means that every point was met. **0** means that a mandatory one failed, for example money moved before the approval, however good the rest was.
- A score describes one model, with one colleague and one judge, on these 50 public tasks. It is not a ranking, it cannot be compared with the Bank-World paper, and it does not say that an agent is fit for a bank.
- No banker has read the tasks yet. A [first run](../roadmap/CASEWORK_FIRST_RUN.md) of 0.1-dev found mistakes of ours, which 0.2-dev repairs; more may remain.
- **Choose the judge with care.** On solutions with a known fault, gpt-oss-120b misses 16% and Claude Haiku 5.5 1%. Small open models that run on one GPU agree less with each other.

## On a free GPU
`scripts/casework_gpu.sh` runs all of this on Kaggle with two open models. Its first run is part of [these results](../roadmap/CASEWORK_FIRST_RUN.md).
