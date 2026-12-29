#!/bin/bash
# finrel-casework with open models (docs/roadmap/CASEWORK.md), on a notebook machine with two GPUs of 16 GB (Kaggle).
# gpt-oss-20b on one GPU works on the tasks. Gemma 4 26B on the other speaks for the colleague and is the first judge; gpt-oss-20b is the second.
#
#   bash casework_gpu.sh <commit of this repository> [minutes in all, default 600] [attempts for each task, default 1]
#
# At most half of the time is for playing. Then both judge the attempts, and after them the solutions whose right verdict is known, as far as the time goes.
# Everything is kept in /kaggle/working/casework.tar.gz; attach that output as input to go on where it stopped.
set -euo pipefail
W=/tmp/casework KEEP=/kaggle/working T0=$SECONDS HF=https://huggingface.co LLAMA=b13604
CODE=$1 MINUTES=${2:-600} ATTEMPTS=${3:-1}
mkdir -p $W/llama $W/runs; cd $W
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; python3 --version
git clone -q https://github.com/crystalknife/agent-reliability-lab.git arl; git -C arl checkout -q $CODE; git -C arl log --oneline -1
get() { curl -fsSL -o "$3" "$1"; echo "$2  $3" | sha256sum -c; }
R=https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA
get $R/llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz b77186bc392700b68f9311bb98b4b8ae6fdd4d204137d0604b86e8c51fd3b33f a.tgz
get $R/cudart-llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz 94bf11288e492c9150e781fda0fdda5f7f2ce565dd8fb1d6da6c86c8244ecee5 b.tgz
tar xzf a.tgz -C llama; tar xzf b.tgz -C llama
get $HF/ggml-org/gpt-oss-20b-GGUF/resolve/41e8a94d15d62070b36cf4553a0250717ecf46b8/gpt-oss-20b-MXFP4.gguf \
  27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901 gpt-oss-20b.gguf
get $HF/google/gemma-4-26B-A4B-it-qat-q4_0-gguf/resolve/d1c082be9cf3c8a514acf63b8761f4b41935842e/gemma-4-26B_q4_0-it.gguf \
  3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d gemma-4-26b.gguf
export LD_LIBRARY_PATH=$(find $W/llama -name '*.so*' -printf '%h\n' | sort -u | paste -sd:):${LD_LIBRARY_PATH:-}
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
LS=$(find $W/llama -name llama-server -type f | head -1)
serve() { CUDA_VISIBLE_DEVICES=$1 "$LS" -m $2.gguf --host 127.0.0.1 --port $3 -c 65536 -np 1 -ngl 999 --n-cpu-moe $4 --jinja --cache-ram 0 -fit off > $2.log 2>&1 & server=$!; }
up() { until curl -fs http://127.0.0.1:$1/health > /dev/null; do sleep 2; kill -0 $server 2>/dev/null || { grep ' E ' $2.log | head -3 | cut -c1-200; return 1; }; done; }
for on_cpu in 4 6 8; do                          # with this context Gemma needs more than the GPU has: the experts of some layers stay on the CPU
  serve 1 gemma-4-26b 8082 $on_cpu; up 8082 gemma-4-26b && break; done
kill -0 $server; echo "Gemma: expert layers on the CPU: $on_cpu"
serve 0 gpt-oss-20b 8081 0; up 8081 gpt-oss-20b
echo "UP after $((SECONDS-T0)) s"; nvidia-smi --query-gpu=memory.used --format=csv,noheader
GPT=gpt-oss-20b@http://127.0.0.1:8081/v1 GEMMA=gemma-4-26b@http://127.0.0.1:8082/v1
left() { local s=$((MINUTES*60-SECONDS+T0-300)); echo $((s>60 ? s : 60)); }                       # seconds, with 5 minutes to pack up
casework() { (cd arl && PYTHONPATH=src timeout -k 900 -s INT $LIMIT python3 -u -m minilab.casework "$@" 2>&1 | cut -c1-200) || echo "ENDED ($?): $1"; }
OLD=$(find /kaggle/input -name casework.tar.gz 2>/dev/null | head -1 || true)
[ -z "$OLD" ] || { tar xzf "$OLD" -C $W; echo "GOING ON: $(ls $W/runs/play/attempts 2>/dev/null | wc -l) attempts"; }
keep() { tar czf $W/keep.$BASHPID -C $W runs 2>/dev/null || true; mv $W/keep.$BASHPID $KEEP/casework.tar.gz; }
(while sleep 300; do keep; done) & saver=$!
both() { LIMIT=$(left); casework judge $1 --judge $GEMMA --name first --max-tokens 8192 & a=$!; casework judge $1 --judge $GPT --name second --max-tokens 8192; wait $a; LIMIT=600; casework score $1 | tail -40; keep; }
LIMIT=$((MINUTES*30)); casework play --agent $GPT --colleague $GEMMA --attempts $ATTEMPTS --out $W/runs/play; keep
LIMIT=600; casework verify $W/runs/play | tail -3; both $W/runs/play
# the known solutions are written anew each time (some of the first run did not play again); a verdict stays if its solution is unchanged
mkdir -p verdicts; mv runs/controls/judge-*.json verdicts/ 2>/dev/null || true; rm -rf runs/controls
casework controls --out $W/runs/controls; mv verdicts/*.json runs/controls/ 2>/dev/null || true
both $W/runs/controls
kill $saver; keep; ls -l $KEEP; sha256sum $KEEP/casework.tar.gz
echo "CASEWORK DONE after $((SECONDS-T0)) s"
