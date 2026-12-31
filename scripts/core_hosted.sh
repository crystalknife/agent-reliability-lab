#!/usr/bin/env bash
# One scoring run of docs/experiments/FINREL-CORE-1-RUNS-PLAN.md on Kaggle's free allowance: 71 situations, four attempts each, one model.
#   bash scripts/core_hosted.sh <gemma|gpt-oss|haiku|hydrogen> <budget in USD, all days together> [<folder of an unfinished run>]
# Needs MODEL_PROXY_URL and MODEL_PROXY_API_KEY, which Kaggle sets in a notebook for benchmark tasks. The key is never printed.
set -euo pipefail
cd "$(dirname "$0")/.."; export PYTHONPATH=src PYTHONUTF8=1
model=$1 budget=$2 old=${3:-} out=${OUT:-/kaggle/working/core-$1}
mkdir -p "$out"
python3 - "$out/profiles.json" <<'P'
import json, os, sys
MODELS = {  # list prices per million tokens, checked on 31 December 2026 against the cost that Kaggle reports with each answer
    "gemma": ("google/gemma-4-31b", 0.15, 0.15, 0.6), "gpt-oss": ("openai/gpt-oss-120b", 0.09, 0.09, 0.36),
    "haiku": ("anthropic/claude-haiku-5-5", 0.1, 0.1, 0.5), "hydrogen": ("google/gemini-4-hydrogen", 1.5, 0.075, 7.5)}
json.dump({"schema": "finbench-hosted-profiles/0.1", "profiles": [
    {"id": k, "provider": "openai", "model_id": m, "base_url": os.environ["MODEL_PROXY_URL"].rstrip("/"),
     "credential_ref": "env:MODEL_PROXY_API_KEY", "temperature": None,
     "prices": {"input": i, "cached_input": c, "output": o, "checked": "2026-12-31", "source": "Kaggle's cost per answer; cached input of Hydrogen: Google's price list"},
     "max_output_tokens": 8000, "typical_output_tokens": 1000, "timeout_s": 600, "max_retries": 1, "notes": "Kaggle free allowance"}
    for k, (m, i, c, o) in MODELS.items()]}, open(sys.argv[1], "w"))
P
git rev-parse HEAD
limit="timeout -k 5m -s INT 11h"      # Kaggle ends a background run after 12 hours; what was played by then is packed and can be resumed
paid="--profiles $out/profiles.json --approve-paid-run --budget-usd $budget --workers ${WORKERS:-4}"
if [ -n "$old" ]; then cp -r "$old" "$out/"; $limit python3 -u -m minilab.finbench resume "$out/$(basename "$old")" $paid || true
else $limit python3 -u -m minilab.finbench run --spec finrel-core-1 --agent "api:$model" --repeats 4 $paid --out "$out" || true; fi
cd "$(dirname "$out")"; tar czf "$(basename "$out").tar.gz" "$(basename "$out")"; sha256sum "$(basename "$out").tar.gz"
