#!/bin/bash
# A FinRel pilot with a free model, on a notebook machine with a GPU (Kaggle, Colab): set up, serve, play, check, pack.
#
#   bash gpu_pilot.sh smoke <folder that is kept>     one test episode
#   bash gpu_pilot.sh run   <folder that is kept>     the test episode, then the 32 episodes of the pilot
#
# Everything is pinned. Such a machine can end at any time and its files are gone then, so `run` saves what it has played every
# 10 minutes: as a file in the folder, and as text in its own output. To go on from a saved file on a new machine, unpack it into
# /tmp/pilot and start `run` again (docs/experiments/FINREL-COLAB-RUNBOOK.md).
set -euo pipefail
[[ ${1:-} =~ ^(smoke|run)$ && -n ${2:-} ]] || { echo "usage: bash gpu_pilot.sh smoke|run <folder that is kept>"; exit 2; }
MODE=$1 KEEP=$(realpath -m "$2") W=/tmp/pilot URL=http://127.0.0.1:8081

CODE=ec5abe0f16ad64f5bf1555ed23511893d59be166
LLAMA=b13604
FILE=gemma-4-26B_q4_0-it.gguf
FROM=https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf/resolve/d1c082be9cf3c8a514acf63b8761f4b41935842e
SHA256=3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d
MODEL=gemma-4-26b-a4b-qat-q4_0
ENTRY=pilot-$MODEL-finrel-0.2-dev-seed1
GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader | sort | uniq -c | awk '{n = $1; $1 = ""; print n " x" $0}' | paste -sd,)
TITLE="Gemma 4 26B A4B (QAT q4_0, llama.cpp on $GPU) on finrel-0.2-dev, seed 1"
ASK=(--agent "local:$MODEL" --base-url $URL/v1 --temperature 0 --sampling-seed 7 --max-tokens 2048 --timeout 300)

finbench() { (cd $W/arl && PYTHONPATH=src python3 -u -m minilab.finbench "$@"); }

save() {                                                         # $1: a temporary name, because two can be under way at the end
  # tar's 1: a file grew meanwhile, and `resume` drops a torn last line. Anything else must not replace the last good file
  tar czf "$KEEP/$1.tmp" -C $W runs 2>/dev/null || [ $? -eq 1 ] || { echo "SAVE FAILED"; return 1; }
  mv "$KEEP/$1.tmp" "$KEEP/saved.tar.gz"
  echo "SAVED $(date -u +%H:%M) $(cat $W/runs/2*/episodes.jsonl | wc -l) episodes, sha256 $(sha256sum < "$KEEP/saved.tar.gz")"
  base64 -w0 "$KEEP/saved.tar.gz"; echo
}

mkdir -p $W/llama "$KEEP"; cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; python3 --version; free -g | sed -n 2p; df -h $W "$KEEP"
[ -d arl ] || git clone -q https://github.com/crystalknife/agent-reliability-lab.git arl
git -C arl checkout -q $CODE; git -C arl log --oneline -1
if [ ! -e llama/done ]; then
  while read -r sum f; do                                        # the digests are those of the release page
    curl -fsSL -o $f https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA/$f
    echo "$sum  $f" | sha256sum -c; tar xzf $f -C llama; rm $f
  done <<FILES
b77186bc392700b68f9311bb98b4b8ae6fdd4d204137d0604b86e8c51fd3b33f llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz
94bf11288e492c9150e781fda0fdda5f7f2ce565dd8fb1d6da6c86c8244ecee5 cudart-llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz
FILES
  touch llama/done
fi
[ -e $FILE ] || { curl -fsSL -o $FILE.part $FROM/$FILE; mv $FILE.part $FILE; }
echo "$SHA256  $FILE" | sha256sum -c

LIBS=$(find $W/llama -name '*.so*' -printf '%h\n' | sort -u | paste -sd:)
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
for on_cpu in 0 2 4 6; do                                        # expert layers on the CPU, only as many as the GPU has no room for
  LD_LIBRARY_PATH=$LIBS:${LD_LIBRARY_PATH:-} "$(find $W/llama -name llama-server -type f | head -1)" -m $FILE --host 127.0.0.1 --port 8081 \
    -c 32768 -np 1 -ngl 999 --n-cpu-moe $on_cpu --jinja -n 2048 --cache-ram 0 --no-cache-prompt -fit off > server.log 2>&1 &
  server=$!
  until curl -fs $URL/health > /dev/null || ! kill -0 $server 2>/dev/null; do sleep 2; done
  kill -0 $server 2>/dev/null && break
  tail -c 400 server.log
done
kill -0 $server
echo "UP, expert layers on the CPU: $on_cpu, MiB on each GPU:"; nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tee used
awk '{s += $1} END {exit s < 10000}' used || { echo "the model is not on the GPU"; exit 1; }

rm -rf smoke
time finbench run --spec finrel-0.2-dev --cells overclaim --seeds 1 "${ASK[@]}" --out $W/smoke
echo SMOKE DONE
[ "$MODE" = run ] || exit 0

(while sleep 600 > /dev/null 2>&1; do save later || true; done) &
saver=$! stopped=0
bundle=$(ls -d runs/2*/ 2>/dev/null || true)
# with --workers a stopped run can be resumed; without it, Ctrl-C or a notebook's stop button would close it for good
if [ -n "$bundle" ] && [ -e "$bundle/summary.json" ]; then
  grep -q '"stop_reason": "completed"' "$bundle/summary.json" || {
    echo "this run was closed before its last episode and cannot go on: move $W/$bundle away to start a new one"; exit 1; }
  echo "all episodes are there"
elif [ -n "$bundle" ]; then finbench resume "$W/$bundle" --base-url $URL/v1 --workers 1
else finbench run --spec finrel-0.2-dev --seeds 1 "${ASK[@]}" --workers 1 --out $W/runs; fi || stopped=$?
kill $saver 2>/dev/null || true; wait $saver 2>/dev/null || true
cp server.log runs/
save last
[ $stopped = 0 ] || { tail -c 1000 server.log; echo "STOPPED EARLY (exit $stopped): what was played is saved, start again to go on"; exit 1; }
bundle=$(ls -d runs/2*/)
finbench verify "$W/$bundle" | cut -c1-300
submit() { finbench submit "$W/$bundle" --entry-id $ENTRY --title "$TITLE" --metrics-version 0.3 --out $W/entry "$@"; }
[ -e entry/$ENTRY/entry.json ] || submit --reexecute 4 --base-url $URL/v1 || {
  echo "not reproduced (the reason is above): the entry says verified"; submit --reexecute 0; }
tar czf "$KEEP/$ENTRY.tar.gz" -C $W runs entry
ls -l "$KEEP"; sha256sum "$KEEP/$ENTRY.tar.gz"
echo PILOT DONE
