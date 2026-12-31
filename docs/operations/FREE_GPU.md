# Run a model on a free GPU

[`notebooks/finrel_free_gpu.ipynb`](../../notebooks/finrel_free_gpu.ipynb) runs one open model on the whole of `finrel-0.2-dev`, checks the
run, and packs it for a [submission](SUBMISSIONS.md). You need a Kaggle or Colab account of your own, and nothing else: no key, no
payment, no GPU at home.

**Tested once on a real GPU,** on Kaggle on 2026-12-24 with `gpt-oss-20b`: the whole notebook took 1 h 11 min
([what was checked](../roadmap/OUTSIDE_USER.md)). Gemma and Colab have not been tried with this notebook, only with the project's own script.
If a cell fails, please [open an issue](https://github.com/crystalknife/agent-reliability-lab/issues).

## Rules
- **Free GPUs only.** Nothing in the notebook costs money. Do not buy anything for it.
- **One account per person.** [Kaggle's terms](https://www.kaggle.com/terms) forbid a second account and sharing one.
  [Colab](https://research.google.com/colaboratory/faq.html) forbids several accounts to get around its limits.
- **Keep the notebook and its files private.** The run, the saved copy and the archive hold everything that the model wrote. Before the first
  run, check that the notebook (Kaggle: **Share**) or the Drive folder (Colab) is not public and not shared. Keep it so afterwards.
- **A result describes one model on one setup.** It is not a ranking. Ranks come only from a study registered before its first run.

## How long it takes
The suite is 96 episodes: 32 combinations of a task and a fault, with 3 seeds each. The time of `gpt-oss-20b` on Kaggle was measured. The others are three times
the time of a pilot with 32 of them.

| Model (cell 1) | Download | Kaggle, GPU T4 x2 | Colab, one T4 | Counted in the pilot |
|---|---|---|---|---|
| `gpt-oss-20b` | 12 GB | 1 h 11 min, measured | about 1.5 hours | 30 of 32 episodes; on Kaggle 87 of 96 |
| `gemma-4-26b` (default) | 14 GB | about 2.5 hours | about 3.5 hours, on the free tier perhaps too long | 32 of 32 episodes |

**For a submission, at least 95% of the episodes must count:** 92 of 96. An episode that the model server broke off does not.
gpt-oss-20b reached 94% in the pilot and 91% in the test of this notebook, because it sometimes writes a reply that the server cannot
read. So expect its run to be refused. That is why
`gemma-4-26b` is the default, best on Kaggle. The last cell says how many counted.

## Kaggle (better: it runs without an open tab)
1. [Open the notebook in Kaggle](https://kaggle.com/kernels/welcome?src=https://github.com/crystalknife/agent-reliability-lab/blob/main/notebooks/finrel_free_gpu.ipynb),
   or download the file, choose **Create → New Notebook** and then **File → Import Notebook**.
2. In the menu at the top choose **Settings → Accelerator → GPU T4 x2** and confirm. In the same menu check that the internet is on. Kaggle
   offers both only after you have verified a phone number.
3. Choose the model in cell 1, then **Save Version → Save & Run All**. You can close the tab. The limit is 12 hours.
4. Open the finished version. Its **Output** tab has the file `<run id>.tar.gz`, and the last lines of its log say how many episodes counted.

Running the cells one by one works too, but Kaggle ends an open notebook after 20 idle minutes.

## Colab
1. [Open the notebook in Colab](https://colab.research.google.com/github/crystalknife/agent-reliability-lab/blob/main/notebooks/finrel_free_gpu.ipynb).
2. Choose **Runtime → Change runtime type → T4 GPU**.
3. Recommended: click the folder icon on the left, then **Mount Drive**, and set `KEEP` in cell 1 as its comment says. Colab deletes its
   machine, with all files, when a session ends, and it can end one early. A pilot was lost that way after 65 minutes.
4. Choose **Runtime → Run all** and keep the tab open. At the end download `<run id>.tar.gz` before the session ends.

## If it stops
The notebook saves the run each time episodes have finished, and once more when the run ends or stops, as `finrel-<model>.saved` in the folder
`KEEP`. A line that ends in `saved` means that those episodes are in the copy. An episode that finished after the last such line is played
again if the machine is lost.

| What happened | What to do |
|---|---|
| The run or the server stopped, the machine is still there | Start cell 3, then cell 5. It goes on after the last finished episode |
| The notebook was restarted, the machine is still there | Run all cells again. Nothing is downloaded or played twice |
| The machine is gone, and you have the `.saved` file | Put it where `KEEP` points (Colab: upload it, or use Drive). On Kaggle choose **Add Input** and pick the notebook's earlier output, or a private dataset with the file. Run all cells |
| The machine is gone, without the file | Run all cells: it starts from the beginning |

**Different runs:** if the saved copies and the machine hold more than one run of the model, the notebook stops and names them instead of choosing
one. Keep the one to go on with and remove the other. Of several copies of the same run it takes the one with the most episodes.

Go on with the same model and an unchanged notebook: a run that is finished with other settings is refused. To start a new run on
purpose, delete the `.saved` file and the folder `/tmp/finrel/runs`.

## Another model
Add a line to `MODELS` in cell 1: a name, the folder on Hugging Face with a fixed revision (`/resolve/<40 characters>`), the sha256 that the
file's page shows, and the file name. It must be one GGUF file, support tool calls, and fit the GPU with a context of 32,768 tokens. The third cell stops when
less than 10,000 MiB of the GPU are in use, so for a file smaller than about 10 GB lower the number in `assert used > 10000`. The name is
published; do not put anything private into it.

A run that an older copy of the notebook started (package 1.1.0 or 1.2.0) has to be finished with that copy: 1.3.0 refuses it.

The notebook uses the released package 1.3.0 and `llama-server` b13604, both checked by their sha256. Its settings are temperature 0, sampling
seed 7, at most 2,048 tokens a reply, and no prompt cache, so that an episode can be repeated on the same setup. The project's own runs use
[`scripts/gpu_pilot.sh`](../../scripts/gpu_pilot.sh), described in the [runbook](../experiments/FINREL-COLAB-RUNBOOK.md).
