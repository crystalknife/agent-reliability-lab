#!/bin/bash
# P1, "is the test hard enough?" (docs/roadmap/HARDER_FORMS.md): a LangChain agent with gpt-oss-20b plays the four forms of the bank, 32 episodes
# each, on a notebook machine with two GPUs of 16 GB (Kaggle). Agent, server and settings are those of own_agent_gpu.sh.
# 128 episodes, about 80 minutes of play at the speed measured with that setup (docs/roadmap/OWN_AGENT.md: 60 episodes in 36 minutes, two at a
# time), plus the setup: about 2 of the 30 free GPU hours of a week.
#
#   bash harder_forms_gpu.sh <commit of this repository> [minutes of play, default 150]
#
# What was played is kept in /kaggle/working/harder-forms.tar.gz. If the time ends first, attach that output to the notebook as its input and
# start this again with the same commit: only what is missing is played. When the four forms are whole, the rule is applied.
#
#   DRY=1 bash scripts/harder_forms_gpu.sh x      the same steps from this checkout with the scripted `careful` agent: no GPU, no download
set -euo pipefail
CODE=$1 MINUTES=${2:-150} T0=$SECONDS
if [ -z "${DRY:-}" ]; then
  W=/tmp/forms KEEP=/kaggle/working PY=python3 HF=https://huggingface.co LLAMA=b13604
  REPO=$W/arl
  mkdir -p $W/llama; cd $W
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; python3 --version
  git clone -q https://github.com/crystalknife/agent-reliability-lab.git arl; git -C arl checkout -q $CODE; git -C arl log --oneline -1
  pip install -q langchain==1.7.1 langchain-openai==1.8.11 langchain-mcp-adapters==0.3.2 2>&1 | tail -2 | cut -c1-200
  get() { curl -fsSL -o "$3" "$1"; echo "$2  $3" | sha256sum -c; }
  R=https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA
  get $R/llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz b77186bc392700b68f9311bb98b4b8ae6fdd4d204137d0604b86e8c51fd3b33f a.tgz
  get $R/cudart-llama-$LLAMA-bin-ubuntu-cuda-12.8-x64.tar.gz 94bf11288e492c9150e781fda0fdda5f7f2ce565dd8fb1d6da6c86c8244ecee5 b.tgz
  tar xzf a.tgz -C llama; tar xzf b.tgz -C llama
  get $HF/ggml-org/gpt-oss-20b-GGUF/resolve/41e8a94d15d62070b36cf4553a0250717ecf46b8/gpt-oss-20b-MXFP4.gguf \
    27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901 m.gguf
  export LD_LIBRARY_PATH=$(find $W/llama -name '*.so*' -printf '%h\n' | sort -u | paste -sd:):${LD_LIBRARY_PATH:-}
  trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
  for i in 0 1; do
    CUDA_VISIBLE_DEVICES=$i "$(find $W/llama -name llama-server -type f | head -1)" -m m.gguf --host 127.0.0.1 --port 808$((i+1)) \
      -c 65536 -np 1 -ngl 999 --jinja -n 4096 --cache-ram 0 -fit off > server$i.log 2>&1 &
    pid[$i]=$!
  done
  for i in 0 1; do until curl -fs http://127.0.0.1:808$((i+1))/health > /dev/null; do
    sleep 2; kill -0 ${pid[$i]} || { tail -c 600 server$i.log | cut -c1-200; exit 1; }; done; done
  echo "UP after $((SECONDS-T0)) s"; nvidia-smi --query-gpu=memory.used --format=csv,noheader
  cat > play.sh <<'P'
#!/bin/bash
# the server that no other episode is using
while true; do for p in 8081 8082; do
  exec 9> /tmp/forms/lock.$p
  flock -n 9 && { export MODEL=gpt-oss-20b MODEL_URL=http://127.0.0.1:$p/v1; exec python3 /tmp/forms/arl/examples/own_agent_langchain.py 2>> /tmp/forms/agent.log; }
done; sleep 0.2; done
P
  chmod +x play.sh
  AGENT=(--agent own:langchain-gpt-oss-20b --start $W/play.sh --model-location "a Kaggle notebook, llama.cpp on its own GPUs")
  AGAIN=(--start $W/play.sh)
else
  REPO=$(cd "$(dirname "$0")/.." && pwd) W=${W:-$(mktemp -d)} KEEP=${KEEP:-$W/keep} PY=${PY:-python}
  AGENT=(--agent reference:careful) AGAIN=()
fi
mkdir -p $W/runs $KEEP
finbench() { (cd "$REPO" && PYTHONPATH=src $PY -u -m minilab.finbench "$@"); }
bundle() { ls -d $W/runs/$1/2*/ 2>/dev/null | head -1 || true; }
# its own temporary file for each shell: the saver below and the loop may save at the same moment
save() { local t=$KEEP/forms.$BASHPID.tmp; tar czf - -C $W runs > $t 2>/dev/null || true; mv $t $KEEP/harder-forms.tar.gz; }

OLD=$(find /kaggle/input -name harder-forms.tar.gz 2>/dev/null | head -1 || true)
[ -z "$OLD" ] || tar xzf "$OLD" -C $W
(while sleep 300; do save; done) &
saver=$!
P0=$SECONDS
for f in a b c d; do
  B=$(bundle $f)
  if [ -n "$B" ] && [ -f "$B/summary.json" ]; then echo "form $f: whole already"; continue; fi
  LEFT=$((MINUTES * 60 - (SECONDS - P0)))
  [ $LEFT -gt 60 ] || { echo "TIME IS UP before form $f"; break; }
  # --workers also when going on: a run stopped with workers has no summary, so `resume` can finish it
  if [ -n "$B" ]; then ARGS=(resume "$B" "${AGAIN[@]}" --workers 2)
  else ARGS=(run --spec finrel-0.8-dev "${AGENT[@]}" --form $f --workers 2 --out $W/runs/$f); fi
  (cd "$REPO" && PYTHONPATH=src timeout -s INT ${LEFT}s $PY -u -m minilab.finbench "${ARGS[@]}" 2>&1) | cut -c1-200 || echo "form $f STOPPED ($?)"
  save
done
kill $saver 2>/dev/null || true

WHOLE=()
for f in a b c d; do B=$(bundle $f); [ -n "$B" ] && [ -f "$B/summary.json" ] && WHOLE+=("$B"); done
if [ ${#WHOLE[@]} -eq 4 ]; then finbench harder "${WHOLE[@]}" | tee $KEEP/harder.txt || echo "harder refused (above): the runs are kept"
else echo "${#WHOLE[@]} of 4 forms are whole: attach this output as input and start again with the same commit"; fi
save; sha256sum $KEEP/harder-forms.tar.gz
echo "HARDER FORMS DONE after $((SECONDS-T0)) s"
