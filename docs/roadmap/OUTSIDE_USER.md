# The first outside user

**Status:** built on 2026-12-23, not yet run on a real GPU. The aim: somebody who does not know the project can install version 1.1.0, run a suite, and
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
| SUBMISSIONS, section 2 | If the server is not there, or ends, the run goes on: every further episode is a `model_error`, in our test 63 of them within seconds, and the run cannot be repaired | Said. The program is unchanged (below) |
| SUBMISSIONS, section 4 | A maintainer who followed it got a pull request that CI refuses: a new entry must be listed in `data-integrity/protected-data.sha256` | The step is there |
| The website's documents page | No link to the submission page | Links to it and to the free GPU guide |
| SUBMISSIONS and the issue form | They offer `finrel-0.5-dev`, which the README calls "not for reported results" | The page says to use `finrel-0.6-dev`; the form is unchanged |

What worked at once: the reference run, `verify`, `report`, the archive (also with the `tar` of Windows), a local model behind a small server, and
`submit --external` with and without `--reexecute`.

## Decisions

| # | Decision | Why |
|---|---|---|
| OUT-1 | The notebook plays `finrel-0.2-dev` whole, 96 episodes | A part of a suite is refused. The pilots used this suite, so its time on a free GPU is known. The next larger one has 801 episodes |
| OUT-2 | The default model is gpt-oss-20b; Gemma 4 26B is one word away in cell 1 | It fits one T4. But only 30 of 32 episodes counted in its pilot, and a submission needs 95%, so notebook, guide and last cell say so |
| OUT-3 | **OWNER:** whether Gemma 4 26B should be the default | All its 32 episodes counted, so its run is more likely to be accepted. It takes about 2.5 hours instead of 1.5, and on Colab perhaps too long |
| OUT-4 | The cells are plain Python and use the released package, not `gpu_pilot.sh` | The script plays the project's own plans from a commit of the repository. A test compares the shared pins, so they cannot drift apart |
| OUT-5 | The run is saved every time an episode has finished (looked at every 5 seconds), in one file | Machines end without warning. The file is small, and there is no timer to go wrong |
| OUT-6 | The run is stopped at the moment the model server ends | In the test without it, 63 of 96 episodes were lost to one dead server. With it none were, and the run went on after a restart |
| OUT-7 | The saved copy has no archive ending | Kaggle unpacks archives in an uploaded dataset |
| OUT-8 | A path that starts with `~` means the home folder in every `finbench` command | A folder named `~` is also dangerous: who deletes it in a careless way deletes the home folder |
| OUT-9 | **OWNER:** how a sender hands over the archive | The page promises "a maintainer answers with a way to send it", but none is written down. It must be private: the archive holds the model's text |

## Checks
- `tests/test_free_gpu_notebook.py`: a valid notebook without outputs, every download pinned, the shared pins equal to those of `scripts/gpu_pilot.sh`, the
  whole suite, resumable.
- All cells were run on Linux (Python 3.14) against a stand-in for `llama-server`, `nvidia-smi` and the downloads, with the real wheel of version 1.1.0:
  a whole run; everything started again; the machine lost in the middle, with the saved copy in the folder and as an attached input; the server killed;
  the stop button; a file with another sha256; no GPU; a model that needs layers on the CPU; a change of the model; a server that never starts.
- Two of the archives, one from a resumed run, were taken with `submit --external` in a throwaway copy.

## Not checked
- **A real GPU, a real model, Kaggle and Colab themselves.** The flags, files and pins are those of the pilots. Times are three times the pilots' times for a
  third of the suite.
- The two links that open the notebook, which need a sign-in and the file on `main`.
- Whether Kaggle keeps the output files of a version that failed. If not, the saved copy helps only in an open notebook.

## Left for later
- `run` with a local model should stop, and stay resumable, after several server failures in a row, as it does for hosted models.
- `resume` prints no progress.
