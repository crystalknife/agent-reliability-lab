#!/bin/bash
# N1's trial with a real model (docs/roadmap/OWN_AGENT.md): a LangChain agent with gpt-oss-20b plays the quick selection through MCP, on a
# notebook machine with two GPUs of 16 GB (Kaggle). One server on each GPU, two episodes at a time.
#
#   bash own_agent_gpu.sh <commit of this repository> [minutes of play, default 45]
#
# The time ends the run as Ctrl-C does: what was played is kept in /kaggle/working/own-quick.tar.gz. To play the rest, attach that output to the
# notebook as its input and start this again.
set -euo pipefail
W=/tmp/own KEEP=/kaggle/working T0=$SECONDS HF=https://huggingface.co LLAMA=b13604
CODE=$1 MINUTES=${2:-45}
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
  exec 9> /tmp/own/lock.$p
  flock -n 9 && { export MODEL=gpt-oss-20b MODEL_URL=http://127.0.0.1:$p/v1; exec python3 /tmp/own/arl/examples/own_agent_langchain.py 2>> /tmp/own/agent.log; }
done; sleep 0.2; done
P
chmod +x play.sh
finbench() { (cd arl && PYTHONPATH=src python3 -u -m minilab.finbench "$@"); }
OWN=(--spec finrel-0.8-dev --agent own:langchain-gpt-oss-20b --start $W/play.sh --model-location "a Kaggle notebook, llama.cpp on its own GPUs")
finbench run "${OWN[@]}" --seeds 1 --templates FR8-F3-HELD-01@1 --out $W/one 2>&1 | cut -c1-200
finbench verify $W/one/2*/ | head -1 | cut -c1-120
PLAY=(run "${OWN[@]}" --quick --workers 2 --out $W/runs)
OLD=$(find /kaggle/input -name own-quick.tar.gz 2>/dev/null | head -1 || true)
[ -z "$OLD" ] || { tar xzf "$OLD" -C $W; PLAY=(resume $W/runs/2*/ --start $W/play.sh --workers 2); echo "GOING ON with $(cat $W/runs/2*/episodes.jsonl | wc -l) episodes"; }
(while sleep 300; do tar czf $KEEP/own.tmp -C $W runs 2>/dev/null || true; mv $KEEP/own.tmp $KEEP/own-quick.tar.gz; done) &
saver=$!
timeout -s INT ${MINUTES}m bash -c "cd arl && PYTHONPATH=src exec python3 -u -m minilab.finbench ${PLAY[*]@Q}" 2>&1 | cut -c1-200 || echo "STOPPED ($?)"
kill $saver; B=$(ls -d $W/runs/2*/)
finbench verify $B | cut -c1-200 | head -3 || true
finbench report $B --metrics-version 0.5 | cut -c1-200 | tail -15 || true
python3 - "$B" <<'P'
import collections, json, sys
e = [json.loads(x) for x in open(sys.argv[1] + "episodes.jsonl", encoding="utf-8")]
print(len(e), "episodes;", collections.Counter((x["execution"]["termination"], (x["execution"]["model_error"] or {}).get("kind")) for x in e))
P
echo "what ended the programs that crashed:"; grep -oE "^[| ]*[A-Za-z_.]*(Error|Exception): .{0,120}" agent.log | sort | uniq -c | sort -rn | head -8 || true
tar czf $KEEP/own-quick.tar.gz -C $W runs; ls -l $KEEP; sha256sum $KEEP/own-quick.tar.gz
echo "OWN AGENT DONE after $((SECONDS-T0)) s"
