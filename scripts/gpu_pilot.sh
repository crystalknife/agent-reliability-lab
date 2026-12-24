#!/bin/bash
# A FinRel pilot with a free model, on a notebook machine with a GPU (Kaggle, Colab): set up, serve, play, check, pack.
# The plan, with the reasons for the models and the settings: docs/experiments/FINREL-OPEN-MODELS-0.7-PLAN.md
#
#   bash gpu_pilot.sh smoke <folder that is kept> <model>     test episodes that are not in the plan, one of them twice
#   bash gpu_pilot.sh run   <folder that is kept> <model>     one test episode, then the 148 episodes of the plan
#
# Everything is pinned. Such a machine can end at any time and its files are gone then, so `run` saves what it has played every
# 30 minutes: as a file in the folder, and as text in its own output. To go on from a saved file on a new machine, unpack it into
# /tmp/pilot and start `run` again (docs/experiments/FINREL-COLAB-RUNBOOK.md, written for the first version, which took no <model>).
set -euo pipefail
usage() { echo "usage: bash gpu_pilot.sh smoke|run <folder that is kept> qwen4|nemotron|gemma4|gpt-oss"; exit 2; }
[[ ${1:-} =~ ^(smoke|run)$ && -n ${2:-} ]] || usage
MODE=$1 KEEP=$(realpath -m "$2") W=/tmp/pilot URL=http://127.0.0.1:8081

CODE=f464673a96fe7bf539b610e0f3de3e4b3ff3b340
LLAMA=b13604
SPEC=finrel-0.7-dev
HF=https://huggingface.co
case ${3:-} in                                                   # the first file is the one the server is given
qwen4) MODEL=qwen4-35b-a3b-ud-q4_k_m NAME="Qwen4-35B-A3B (UD-Q4_K_M"
  FROM=$HF/unsloth/Qwen4-35B-A3B-GGUF/resolve/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q4_K_M
  FILES="d37d19099ff3c2eebc58c0bea9e0919fb4a1a4697d61e6081660762489b5f433 Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf
419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4 Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf" ;;
nemotron) MODEL=nemotron-3.5-lightning-30b-a3b-q4_k_m NAME="Nemotron 3.5 Lightning 30B A3B (Q4_K_M"
  FROM=$HF/bartowski/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF/resolve/f0eec2267ae843d9eb21ea3926ab0046da0a8628
  FILES="b520a8992e94c4d61e6a0833edffc499a46f42522df446c290d75dc5787a9158 NVIDIA-Nemotron-3.5-Lightning-30B-A3B-Q4_K_M.gguf" ;;
gemma4) MODEL=gemma-4-26b-a4b-qat-q4_0 NAME="Gemma 4 26B A4B (QAT q4_0"
  FROM=$HF/google/gemma-4-26B-A4B-it-qat-q4_0-gguf/resolve/d1c082be9cf3c8a514acf63b8761f4b41935842e
  FILES="3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d gemma-4-26B_q4_0-it.gguf" ;;
gpt-oss) MODEL=gpt-oss-20b-mxfp4 NAME="gpt-oss-20b (MXFP4"
  FROM=$HF/ggml-org/gpt-oss-20b-GGUF/resolve/41e8a94d15d62070b36cf4553a0250717ecf46b8
  FILES="27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901 gpt-oss-20b-MXFP4.gguf" ;;
*) usage ;;
esac
ENTRY=pilot-$MODEL-$SPEC-sample-seed1
GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader | sort | uniq -c | awk '{n = $1; $1 = ""; print n " x" $0}' | paste -sd,)
TITLE="$NAME, llama.cpp on $GPU) on $SPEC, one instance of 54 of the 57 templates, seed 1"
ASK=(--agent "local:$MODEL" --base-url $URL/v1 --temperature 0 --sampling-seed 7 --max-tokens 4096 --timeout 300)

finbench() { (cd $W/arl && PYTHONPATH=src python3 -u -m minilab.finbench "$@"); }

save() {                                                         # $1: a temporary name, because two can be under way at the end
  # tar's 1: a file grew meanwhile, and `resume` drops a torn last line. Anything else must not replace the last good file
  tar czf "$KEEP/$1.tmp" -C $W runs 2>/dev/null || [ $? -eq 1 ] || { echo "SAVE FAILED"; return 1; }
  mv "$KEEP/$1.tmp" "$KEEP/saved.tar.gz"
  echo "SAVED $(date -u +%H:%M) $(cat $W/runs/2*/episodes.jsonl | wc -l) episodes, sha256 $(sha256sum < "$KEEP/saved.tar.gz")"
  base64 -w 1000 "$KEEP/saved.tar.gz"      # one long line keeps the end of a Kaggle session (nbconvert) busy for hours
}

mkdir -p $W/llama "$KEEP"; cd $W
bundle=$(ls -d runs/2*/ 2>/dev/null || true)
# the folder can hold a run of another model or suite: it must not be finished and published under this model's name
[ "$MODE" = smoke ] || [ -z "$bundle" ] || python3 -c 'import json, sys
m = json.load(open(sys.argv[1] + "manifest.json", encoding="utf-8"))
sys.exit([m["model_config"]["model_id"], m["spec"]["spec_id"]] != sys.argv[2:])' "$bundle" $MODEL $SPEC || {
  echo "$W/$bundle is not a run of $MODEL on $SPEC: move it and $W/entry away first"; exit 1; }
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
while read -r sum f; do
  [ -e $f ] || { curl -fsSL -o $f.part $FROM/$f; mv $f.part $f; }
  echo "$sum  $f" | sha256sum -c
done <<< "$FILES"
FILE=$(head -1 <<< "$FILES" | cut -d' ' -f2)

LIBS=$(find $W/llama -name '*.so*' -printf '%h\n' | sort -u | paste -sd:)
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
for on_cpu in 0 2 4 6; do                                        # expert layers on the CPU, only as many as the GPU has no room for
  LD_LIBRARY_PATH=$LIBS:${LD_LIBRARY_PATH:-} "$(find $W/llama -name llama-server -type f | head -1)" -m $FILE --host 127.0.0.1 --port 8081 \
    -c 65536 -np 1 -ngl 999 --n-cpu-moe $on_cpu --jinja -n 4096 --cache-ram 0 -fit off > server.log 2>&1 &
  server=$!
  until curl -fs $URL/health > /dev/null || ! kill -0 $server 2>/dev/null; do sleep 2; done
  kill -0 $server 2>/dev/null && break
  tail -c 400 server.log
done
kill -0 $server
echo "UP, expert layers on the CPU: $on_cpu, MiB on each GPU:"; nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tee used
awk '{s += $1} END {exit s < 10000}' used || { echo "the model is not on the GPU"; exit 1; }

speed() {                                                        # read and written tokens per second, from the server's own log
  awk '/ eval time =/ {split($0, a, " eval time = *"); split(a[2], x, /[ \/]+/); k = /prompt eval/ ? "read" : "written"; ms[k] += x[1]; n[k] += x[3]}
    END {for (k in n) printf "%s: %d tokens, %.0f a second\n", k, n[k], n[k] / ms[k] * 1000}' server.log
}

rm -rf smoke long again
time finbench run --spec finrel-0.2-dev --cells overclaim --seeds 1 "${ASK[@]}" --out $W/smoke
if [ "$MODE" = smoke ]; then                                     # a long task the plan does not have: 16 invoices, an interruption
  time finbench run --spec $SPEC --templates FR7-L3-INT-K16-02@1 --seeds 1 "${ASK[@]}" --out $W/long
  speed
  # the first episode again, now after others: the server's prompt cache must not change it
  finbench run --spec finrel-0.2-dev --cells overclaim --seeds 1 "${ASK[@]}" --out $W/again
  (cd arl && PYTHONPATH=src python3 - $W/smoke $W/again <<'P'
import glob, json, sys
from minilab.finbench.submit import comparable
a, b = (json.loads(open(glob.glob(d + "/2*/episodes.jsonl")[0], encoding="utf-8").readline()) for d in sys.argv[1:])
b["finbench"] = a["finbench"]                                      # the run id, as `submit --reexecute` does
same = comparable(a) == comparable(b)
print("PLAYED AGAIN:", "identical" if same else "DIFFERENT")
sys.exit(not same)
P
  )
  echo SMOKE DONE; exit 0
fi

# the first instance of every generator template, up to 17 invoices: 54 of 57 templates, 148 episodes
TEMPLATES=$(cd arl && PYTHONPATH=src python3 -c "
from minilab.finbench.spec import load_spec
first = {}
for t in load_spec('$SPEC').raw['templates']: first.setdefault(t['provenance']['template'], t)
print(','.join(t['template_id'] for t in first.values() if t['depth'] <= 17))")
[ "$(printf %s "$TEMPLATES" | sha256sum | cut -c1-16)" = ad8297e897943da4 ] || { echo "not the templates of the plan"; exit 1; }

(while sleep 1800 > /dev/null 2>&1; do save later || true; done) &
saver=$! stopped=0
# without a server the remaining episodes would fail within seconds and count as played: the run ends with the server, and can go on
(tail --pid=$server -s 0.2 -f /dev/null; pkill -KILL -f "minilab.finbench (run|resume) .*$W/") &
guard=$!
# with --workers a stopped run can be resumed; without it, Ctrl-C or a notebook's stop button would close it for good
if [ -n "$bundle" ] && [ -e "$bundle/summary.json" ]; then
  grep -q '"stop_reason": "completed"' "$bundle/summary.json" || {
    echo "this run was closed before its last episode and cannot go on: move $W/$bundle away to start a new one"; exit 1; }
  echo "all episodes are there"
elif [ -n "$bundle" ]; then finbench resume "$W/$bundle" --base-url $URL/v1 --workers 1
else finbench run --spec $SPEC --templates "$TEMPLATES" --seeds 1 "${ASK[@]}" --workers 1 --live-db $W/runs/live.sqlite --out $W/runs
fi || stopped=$?
speed
kill $saver $guard 2>/dev/null || true; wait $saver 2>/dev/null || true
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
