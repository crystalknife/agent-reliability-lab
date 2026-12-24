# The first outside user

**Status:** built on 2026-12-23, run once on a real GPU on 2026-12-24, with version 1.1.0. Since the release of 1.2.0 the notebook installs that one; it has not run on a GPU again since. The aim: somebody who does not know the project can install version 1.1.0, run a suite, and
send the result in, also without a GPU of their own. Decisions are **CLAUDE DECIDED** unless marked **OWNER** and can be reversed in review.

## What a stranger ran into
We followed only the public pages, with the released package, on Windows (Git Bash, PowerShell 7, Windows PowerShell 5.1, `cmd`) and on Ubuntu,
and then took the archive as a maintainer would, in a throwaway copy.

| Where | What happened | Now |
|---|---|---|
| README, install | `pip install` outside a virtual environment is refused on current Ubuntu; there is no `python` command either | A line that makes the environment, and what to do if it fails |
| README and SUBMISSIONS, `~/finrel-runs` | Windows PowerShell 5.1 and `cmd` hand `~` over as it is: the runs went into a new folder named `~`, or were refused inside a checkout | Fixed in the program for the next release; a note for 1.1.0 |
| README, local model | The example has `--seeds 1`, a third of the suite. Such a run is refused as a submission, after hours of work | Said beside the example |
| SUBMISSIONS, section 1 | Asked for a checkout and `PYTHONPATH=src`. The installed package gives the same record | Asks for the package |
| SUBMISSIONS, section 2 | The example was `finrel-0.6-dev`: 1,905 episodes, a day or two on a free GPU. Nothing gave the size of the other suites | A table of sizes; the example is `finrel-0.2-dev` with 96 |
| SUBMISSIONS, section 2 | Not said: Ctrl-C ends a run for good without `--workers 1`; only `llama-server` runs can be resumed; replies are cut after 512 tokens; how much context a server needs | Said |
| SUBMISSIONS, section 2 | If the server is not there, or ends, the run goes on: every further episode is a `model_error`, in our test 63 of them within seconds, and the run cannot be repaired | Fixed in the program for the next release (OUT-10); a note for 1.1.0 |
| SUBMISSIONS, section 4 | A maintainer who followed it got a pull request that CI refuses: a new entry must be listed in `data-integrity/protected-data.sha256` | The step is there |
| The website's documents page | No link to the submission page | Links to it and to the free GPU guide |
| SUBMISSIONS and the issue form | They offer `finrel-0.5-dev`, which the README calls "not for reported results" | The page says to use `finrel-0.6-dev`; the form is unchanged |

What worked at once: the reference run, `verify`, `report`, the archive (also with the `tar` of Windows), a local model behind a small server, and
`submit --external` with and without `--reexecute`.

## Decisions

| # | Decision | Why |
|---|---|---|
| OUT-1 | The notebook plays `finrel-0.2-dev` whole, 96 episodes | A part of a suite is refused. The pilots used this suite, so its time on a free GPU is known. The next larger one has 801 episodes |
| OUT-2 | The default model is Gemma 4 26B; gpt-oss-20b is one word away in cell 1 | A submission needs 95% of its episodes to count. In the pilots all 32 of Gemma counted, and 30 of 32 of gpt-oss-20b (94%). In the notebook's test on a GPU it was 87 of 96 (91%), and the notebook said that this is too few |
| OUT-3 | The longer time is accepted: about 2.5 hours on Kaggle instead of 1.5 | A refused run costs a stranger more than an hour of waiting. On Colab 3.5 hours may be too long, so the guide recommends Kaggle |
| OUT-4 | The cells are plain Python and use the released package, not `gpu_pilot.sh` | The script plays the project's own plans from a commit of the repository. A test compares the shared pins, so they cannot drift apart |
| OUT-5 | The run is saved every time an episode has finished (looked at every 5 seconds), in one file | Machines end without warning. The file is small, and there is no timer to go wrong |
| OUT-6 | The run is stopped at the moment the model server ends | In the test without it, 63 of 96 episodes were lost to one dead server. With it none were, and the run went on after a restart |
| OUT-7 | The saved copy has no archive ending | Kaggle unpacks archives in an uploaded dataset |
| OUT-8 | A path that starts with `~` means the home folder in every `finbench` command | A folder named `~` is also dangerous: who deletes it in a careless way deletes the home folder |
| OUT-9 | **OWNER:** how a sender hands over the archive | The page promises "a maintainer answers with a way to send it", but none is written down. It must be private: the archive holds the model's text |
| OUT-10 | A run of a local model stops at the second failed connection in a row, unfinished, and `resume` goes on | Hosted runs do this after five failures. Here a refused connection means that no server is there. The first one is still recorded: if one episode makes the server crash, the run must be able to get past it. A reply with an error (a 500 of the server) does not count. Each worker counts for itself, as in hosted runs, so with several workers one episode per worker can be lost |
| OUT-11 | If the saved copies and the machine hold different runs of one model, the notebook stops and names them. It prints the id of the run it goes on with. Of the same run it takes what has the most episodes | It cannot know which one is meant, and a wrong choice looks like success. A field for the expected id would be one more thing for a first-time user |
| OUT-12 | The notebook ends a process that an earlier start left only if its command line names the notebook's folder | The system gives the number of an ended process out again |
| OUT-13 | A copy taken while the run plays leaves out `summary.json`; the last copy of a finished run has it | That file marks a finished run. Copied at the wrong moment, it would mark a copy that lacks the last episode, and the run could not go on |

## Checks
- `tests/test_free_gpu_notebook.py`: a valid notebook without outputs, every download pinned, the shared pins equal to those of `scripts/gpu_pilot.sh`, the
  whole suite, resumable.
- All cells were run on Linux (Python 3.14) against a stand-in for `llama-server`, `nvidia-smi` and the downloads, with the real wheel of version 1.1.0:
  a whole run; everything started again; the machine lost in the middle, with the saved copy in the folder and as an attached input; the server killed;
  the stop button; a file with another sha256; no GPU; a model that needs layers on the CPU; a change of the model; a server that never starts;
  a wrong file in the cache; copies of two runs; the process number of another program.
- Two of the archives, one from a resumed run, were taken with `submit --external` in a throwaway copy.

- **On a real GPU** (Kaggle, two Tesla T4, 2026-12-24, `gpt-oss-20b`, run `20261224T053522Z-b94499`): opened with the guide's Kaggle link, pointed at this branch, and started with
  **Save & Run All**. Everything took 1 h 11 min, of which the 96 episodes took 1 h 4 min. 87 of them counted. The only thing the guide had wrong was where Kaggle keeps the
  accelerator. The run is a test of the notebook and is not published as a result.

## Not checked
- Gemma 4 26B, the default model, with this notebook, and Colab itself. Their times are three times the pilots' times for a third of the suite.
- The two links with the file on `main`.
- Whether Kaggle keeps the output files of a version that failed. If not, the saved copy helps only in an open notebook.

`resume` now also prints each episode, as `run` does.
