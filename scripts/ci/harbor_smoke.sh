#!/usr/bin/env bash
# Two FinRel episodes in Harbor (docs/roadmap/HARBOR.md): its `oracle` agent, which plays solve.sh, must get reward 1,
# and its `nop` agent, which never calls the bank, must get none. Needs Docker and Python 3.12 or newer; no model.
set -euo pipefail

cd "$(dirname "$0")/../.."
work=$(mktemp -d)
log=$work/log

task() { dirname "$(grep -lE "^world = \"$2[\"@]" "$1"/*/task.toml | head -n 1)"; }   # <folder> <fault>: the folder's name does not say it

report() {
  rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "harbor smoke failed; the last lines:"
    { cat "$log"
      find "$work/jobs" \( -name exception.txt -o -name test-stdout.txt \) -exec tail -n 15 {} + 2>/dev/null || true
    } | tail -n 60
  fi
}
trap report EXIT

{
  pip wheel . --no-deps -w "$work/dist"
  python -m venv "$work/venv"
  "$work/venv/bin/pip" install --quiet harbor==0.31.0
  PYTHONPATH=src python -m minilab.finbench harbor --suite finrel-0.8-dev --templates FR8-F1-PAY-01@1 --seeds 1 \
    --wheel "$work"/dist/finrel-*.whl --out "$work/all"
  mkdir "$work/two"
  for world in none response_lost; do cp -r "$(task "$work/all" $world)" "$work/two/"; done
} >"$log" 2>&1

run() {   # <job name> <agent> <tasks>
  "$work/venv/bin/harbor" run -p "$3" -a "$2" -e docker -n 2 -y --job-name "$1" -o "$work/jobs" >>"$log" 2>&1
}

check() { # <job name> <trials expected> <agent>
  python - "$work/jobs/$1" "$2" "$3" >>"$log" 2>&1 <<'EOF'
import json, sys
from pathlib import Path

job, expected, agent = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
trials = sorted(job.glob("*/result.json"))
assert len(trials) == expected, f"{len(trials)} trial results in {job}, expected {expected}"
for path in trials:
    rewards = (json.loads(path.read_text("utf-8")).get("verifier_result") or {}).get("rewards") or {}
    print(path.parent.name, rewards)
    if agent == "oracle":
        assert rewards.get("reward") == 1, f"{path.parent.name}: no reward 1"
    else:
        assert not rewards.get("reward"), f"{path.parent.name}: an agent that did nothing was rewarded"
        # the verifier must have run and refused: a broken build would give no reward either
        said = path.parent / "verifier" / "test-stdout.txt"
        assert said.is_file() and "not scored" in said.read_text("utf-8"), f"{path.parent.name}: no refusal by the verifier"
EOF
}

run oracle oracle "$work/two"
check oracle 2 oracle
run nop nop "$(task "$work/two" none)"
check nop 1 nop
grep -E "^[^ ]+__[^ ]+ \{" "$log" || true
echo "harbor smoke passed"
