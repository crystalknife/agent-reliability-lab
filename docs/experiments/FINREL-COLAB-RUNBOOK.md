# FinRel on a free GPU: gpt-oss-20b on Google Colab, Gemma 4 26B on Kaggle

**Status (2026-12-23): both done.** gpt-oss-20b on Colab (`FINREL-PILOT-GPT-OSS-20B.md`), Gemma 4 26B on Kaggle
(`FINREL-PILOT-GEMMA-4-26B.md`), after Colab had ended a first attempt (last section). The reported gpt-oss run used cell 2 without
`--no-cache-prompt`; a later run with it could be repeated exactly. A run is pilot evidence about one model on one setup, not a ranking
(`docs/methodology/FINREL.md`, section 9).

## Choices
| Choice | Why |
|---|---|
| Model: gpt-oss-20b, `ggml-org/gpt-oss-20b-GGUF`, file `gpt-oss-20b-MXFP4.gguf` (12,109,566,624 bytes) | It should fit a T4 (15,360 MiB) in the precision it was released in, supports tool calls, and is Apache 2.0. Qwen4-35B-A3B needs at least 22 GB |
| The benchmark runs inside the notebook, beside the model | Colab's free tier forbids web services, proxies and remote access, so there is no tunnel. The runner accepts only a server on the same machine |
| Everything is pinned: repository commit, llama.cpp `b13604` (in `gpu_pilot.sh` with the sha256 of its files), model revision and sha256 | The run can be repeated, and a changed file is noticed |
| 2,048 tokens per reply (Stage 0 had 512) | The model reasons before it answers, and the reasoning counts |
| `finrel-0.2-dev`, seed 1, 32 episodes, temperature 0, sampling seed 7 | The same cells as Stage 0 with Qwen3-4B. Token limit and context differ, so it is not a controlled comparison |

## Steps
1. Open a new notebook on colab.research.google.com. Beside **Connect**, choose **Change runtime type**, **T4 GPU**, **Save**.
2. Put the five cells below into it and run them in order. Go on only when a cell ends as described.
3. Download the bundle before the runtime ends: Colab deletes its files. A free runtime lasts 12 hours at most, and a GPU is not
   guaranteed.

### Cell 1: setup (about 2 minutes, ends with `SETUP DONE`)
```bash
%%bash
set -e
cd /content
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; python3 --version; free -g | sed -n 2p; df -h /content | tail -1
[ -d arl ] || git clone -q https://github.com/crystalknife/agent-reliability-lab.git arl
git -C arl checkout -q 0da4a1170aec7928d667868b8c4e45e1b8e3b7c5 && git -C arl log --oneline -1
B=b13604; mkdir -p llama
for f in llama-$B-bin-ubuntu-cuda-12.8-x64 cudart-llama-$B-bin-ubuntu-cuda-12.8-x64; do
  curl -fsSL https://github.com/ggml-org/llama.cpp/releases/download/$B/$f.tar.gz | tar xz -C llama; done
M=gpt-oss-20b-MXFP4.gguf
[ -f $M ] || curl -fsSL -o $M https://huggingface.co/ggml-org/gpt-oss-20b-GGUF/resolve/41e8a94d15d62070b36cf4553a0250717ecf46b8/$M
echo "27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901  $M" | sha256sum -c
echo SETUP DONE
```

### Cell 2: the model server (must print `UP` and more than 10,000 MiB on the GPU)
```python
import glob, os, subprocess, time, urllib.request
if 'server' in globals(): server.terminate(); server.wait()
exe = glob.glob('/content/llama/**/llama-server', recursive=True)[0]
libs = ':'.join(sorted({os.path.dirname(p) for p in glob.glob('/content/llama/**/*.so*', recursive=True)}))
libs += ':' + os.environ.get('LD_LIBRARY_PATH', '')   # Colab's own path holds the NVIDIA driver
server = subprocess.Popen([exe, '-m', '/content/gpt-oss-20b-MXFP4.gguf', '--host', '127.0.0.1', '--port', '8081', '-c', '32768',
                           '-np', '1', '-ngl', '999', '--jinja', '-n', '2048', '--cache-ram', '0', '--no-cache-prompt'],   # so that an episode can be repeated
                          env={**os.environ, 'LD_LIBRARY_PATH': libs}, stdout=open('/content/server.log', 'w'), stderr=subprocess.STDOUT,
                          start_new_session=True)   # an interrupted cell must not stop the server
up = False
for _ in range(150):
    try:
        up = urllib.request.urlopen('http://127.0.0.1:8081/health', timeout=2).status == 200
    except Exception:
        time.sleep(2)
    if up or server.poll() is not None:
        break
used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits']))
print('UP' if up else 'NOT UP', used, 'MiB on the GPU')
print(open('/content/server.log').read()[-1500:])
assert up and used > 10000, 'the model is not on the GPU'
```

### Cell 3: smoke test, one episode
```bash
%%bash
cd /content/arl && export PYTHONPATH=src
time python3 -m minilab.finbench run --spec finrel-0.2-dev --cells overclaim --seeds 1 --agent local:gpt-oss-20b-mxfp4 \
  --base-url http://127.0.0.1:8081/v1 --temperature 0 --sampling-seed 7 --max-tokens 2048 --timeout 300 --out /content/smoke 2>&1 | tail -5
```
Read the episode in `/content/smoke/<run>/episodes.jsonl`: the model must have called tools, and `execution.termination` must not be a
provider error. The time of this episode shows how long 32 will take.

### Cell 4: the pilot, 32 episodes, checked and packed
```bash
%%bash
cd /content/arl && export PYTHONPATH=src
python3 -m minilab.finbench run --spec finrel-0.2-dev --seeds 1 --agent local:gpt-oss-20b-mxfp4 \
  --base-url http://127.0.0.1:8081/v1 --temperature 0 --sampling-seed 7 --max-tokens 2048 --timeout 300 --out /content/runs 2>&1 | tail -40
for b in /content/runs/*/; do python3 -m minilab.finbench verify $b | head -40; done
```
It takes about 27 minutes (13 with the prompt cache). If the run stops halfway, `python3 -m minilab.finbench resume <bundle>` finishes
it while the runtime still exists.

### Cell 5: the published entry and the archive
```bash
%%bash
cd /content/arl && export PYTHONPATH=src
python3 -m minilab.finbench submit /content/runs/2*/ --entry-id pilot-gpt-oss-20b-mxfp4-finrel-0.2-dev-seed1 --reexecute 4 --base-url http://127.0.0.1:8081/v1 \
  --title "gpt-oss-20b (MXFP4, llama.cpp on a Colab T4) on finrel-0.2-dev, seed 1" --metrics-version 0.3 --out /content/entry
tar czf /content/gpt-oss-20b-finrel-0.2-dev-seed1.tar.gz -C /content runs entry && sha256sum /content/*.tar.gz
```
`submit` plays four episodes again and refuses the run if one differs. The reported run was submitted with `--reexecute 0`, because its
server had the prompt cache on.
In the file panel on the left, right-click the archive and choose **Download**.

### All cells in one script, for Kaggle or Colab
`scripts/gpu_pilot.sh` does the same for the model named at its top: setup, server, smoke test, the 32 episodes, `verify`, the entry and
the archive. A notebook needs one cell (Kaggle: accelerator "GPU T4 x2", internet on):
```bash
!curl -fsSLo /tmp/p.sh https://raw.githubusercontent.com/crystalknife/agent-reliability-lab/<commit>/scripts/gpu_pilot.sh && bash /tmp/p.sh run /kaggle/working
```
- **Kaggle:** first try `smoke` instead of `run` in the editor. Then choose **Save Version**, **Save & Run All**: it runs without an open
  tab, for up to 12 hours, and keeps `/kaggle/working`. Free: 30 GPU hours a week.
- **It saves every 10 minutes**, as `saved.tar.gz` in the folder and as one long line of text under `SAVED` in the output (about 150,000
  characters for 32 episodes), because a notebook's machine can end at any time and its files are gone then.
- **To go on after that,** put the last saved state back on the new machine, then start the script again:
  `mkdir -p /tmp/pilot && base64 -d saved.txt | tar xz -C /tmp/pilot`.

## After the download
Compare its sha256 with the one the cell printed. Unpack it outside the repository, keep the bundle's folder name (`verify` checks it),
and run `verify` and `report` again. `record.json` must be the same file, byte for byte. Raw bundles are never committed (R8), only
`record.json`, `entry.json` and a written report.

## What happened on 2026-12-22
| Step | Result |
|---|---|
| Cell 1 | Tesla T4, 15,360 MiB, driver 580.82.07, Python 3.13.18, 12 GB of memory, 113 GB of disk; checksum correct |
| First version of cell 2 | The server answered, but the GPU showed 0 MiB in use. `ldd libggml-cuda.so` said `libcuda.so.1 => not found`: the cell had replaced `LD_LIBRARY_PATH`, and Colab keeps the driver in `/usr/lib64-nvidia` |
| Smoke test | Stopped after about a minute on the CPU. No result |
| Corrected cell 2 | The model is on the GPU with a context of 32,768 tokens: 11,975 of 15,360 MiB. Loading took 3.5 minutes, 78 seconds the second time |
| Smoke test, code `4f52a80` (adapter 0.3.0), run twice | Ten correct tool calls, then HTTP 500 from the server on turn 11, both times. According to the server's log, the header of the reply did not have the model's own format |
| Cause | gpt-oss needs its own reasoning of earlier tool calls in the prompt (llama.cpp issue 32964). The program did not send it back |
| Smoke test, code `0da4a11` (adapter 0.4.0, B5-22) | The same episode succeeds in 17 seconds: 7 model calls, 16,336 prompt and 553 completion tokens, about 55 tokens per second |
| Cell 4 | 13 minutes: 32 of 32 episodes, 30 valid, 2 excluded because the server refused the format of the model's last reply. `verify` passes |
| Two single episodes played again | Both differed from the run, so the entry is `verified`, not `reproduced` |
| Cell 4 again, into another folder | The same outcome, ending and labels in 32 of 32 episodes |
| Cell 4 on a server with `--no-cache-prompt` | Six single episodes played again: all identical (`reproduced`). 13 of 32 episodes ended otherwise than in the first run, the rates hardly changed (oracle 12 of 30 instead of 11) |

## What happened on 2026-12-23: a second model, lost on Colab, then played on Kaggle
| Step | Result |
|---|---|
| Plan, fixed before the run | Gemma 4 26B A4B, `google/gemma-4-26B-A4B-it-qat-q4_0-gguf` revision `d1c082be9cf3c8a514acf63b8761f4b41935842e`, file `gemma-4-26B_q4_0-it.gguf` (14,439,363,584 bytes, sha256 `3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d`), Apache 2.0. The same 32 cells and settings as above, with `--no-cache-prompt`. One run, reported whatever it shows |
| Server, all layers on the GPU | Does not start: `failed to allocate compute pp buffers` |
| Server with `--n-cpu-moe 2` (the expert weights of two layers on the CPU) | Runs: 14,319 of 15,360 MiB |
| Smoke test | Success in 13 model calls. The first request took 97 seconds, later ones 6 to 9 seconds: about 690 prompt and 34 reply tokens per second |
| Cell 4 | After 65 minutes, 31 of 32 episodes: 30 finished, 1 out of its time budget, no server error. Then Colab ended the session, and the files were gone. A new GPU was refused ("usage limits") |

| `gpu_pilot.sh smoke` on Kaggle, GPU T4 x2 | Success, 2 minutes with the first load. All layers fit on the two GPUs: 7,863 + 7,663 MiB |
| `gpu_pilot.sh run`, as "Save & Run All" | 32 of 32 episodes in 43 minutes, 57 minutes with everything. `verify` passes, 4 of 4 episodes played again are identical (`reproduced`) |
| Download | One archive, 189,654 bytes. Its sha256 is the one the script had printed, and `verify` gives the same bundle digest on another computer |

**No result on Colab.** Only the number of episodes and how they ended had been looked at, not whether they succeeded, so the new run was not a
choice between two results. A second Google account is no way around the limit: Colab's FAQ forbids it.

The script was improved after this run, from a review: a failed save no longer replaces the last good one, a run that ends early is saved and
says so, and llama.cpp's files are checked by their sha256.

If another model does not fit in the GPU's memory, use `--n-cpu-moe` as above (for a mixture-of-experts model) or a smaller `-c`, but at
least 16,384: in Stage 0, four batch tasks did not fit into 8,192.
