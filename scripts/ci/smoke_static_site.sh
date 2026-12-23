#!/usr/bin/env bash
# Post-deployment smoke test for the static frontend.
#   scripts/ci/smoke_static_site.sh BASE_URL [EXPECTED_COMMIT]
# Environment:
#   SMOKE_HEALTHZ=1        also check /healthz (the container image; Cloudflare Pages has no such route).
#   SMOKE_API=1            also check the public API (Cloudflare Pages; the container image serves static files only).
set -euo pipefail
base="${1:?usage: smoke_static_site.sh BASE_URL [EXPECTED_COMMIT]}"; base="${base%/}"
expected="${2:-}"
PY=$(command -v python3 || command -v python) || { echo "FAIL python not found"; exit 1; }
fail=0
ok()  { echo "ok   $*"; }
bad() { echo "FAIL $*"; fail=1; }
get() { curl -sS --max-time 20 "$@"; }
code() { curl -s -o /dev/null --max-time 20 -w '%{http_code}' "$@"; }

[ "$(code "$base/")" = 200 ] && get "$base/" | grep -q '<div id="root">' && ok "/ serves the app shell" || bad "/ (app shell)"
[ "$(code "$base/experiments/exp-001/trials")" = 200 ] && ok "SPA fallback on a deep route" || bad "SPA fallback"

if get "$base/data/manifest.json" | "$PY" -c 'import json,sys; m=json.load(sys.stdin); assert isinstance(m, list) and m; print(len(m))' >/tmp/n 2>/dev/null; then
  ok "/data/manifest.json lists $(cat /tmp/n) experiments"
else
  bad "/data/manifest.json"
fi

if version=$(get "$base/version.json" 2>/dev/null) && commit=$(echo "$version" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["commit"])' 2>/dev/null); then
  if [ -z "$expected" ] || [ "$commit" = "$expected" ]; then ok "/version.json commit $commit"; else bad "/version.json commit $commit != expected $expected"; fi
else
  bad "/version.json"
fi

assets=$(get "$base/" | grep -oE '/assets/[A-Za-z0-9._-]+\.(js|css)' | sort -u || true)
[ -n "$assets" ] || bad "no assets referenced by index.html"
asset_fail=0
for a in $assets; do
  [ "$(code "$base$a")" = 200 ] || { bad "asset $a"; asset_fail=1; continue; }
  if [[ "$a" == *.js ]] && get "$base$a" | grep -qE '(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|BEGIN [A-Z ]*PRIVATE KEY'; then
    bad "credential-shaped string in $a"; asset_fail=1
  fi
done
[ -n "$assets" ] && [ "$asset_fail" = 0 ] && ok "$(echo "$assets" | wc -l | tr -d ' ') assets load; no credential-shaped strings in bundles"

if [ "${SMOKE_HEALTHZ:-0}" = "1" ]; then
  [ "$(code "$base/healthz")" = 200 ] && ok "/healthz" || bad "/healthz"
fi

if [ "${SMOKE_API:-0}" = "1" ]; then
  if health=$(get "$base/api/v1/health" | "$PY" -c 'import json,sys; h=json.load(sys.stdin); print(h["status"], h["commit"]); sys.exit(h["status"] != "ok" or sys.argv[1] not in ("", h["commit"]))' "$expected" 2>/dev/null); then
    ok "/api/v1/health $health"; else bad "/api/v1/health ${health:-(no answer)}"; fi
  [ "$(code "$base/api/v1/no-such-endpoint")" = 404 ] && ok "/api/v1 refuses an unknown endpoint" || bad "/api/v1 on an unknown endpoint"
  if get "$base/api/v1/live" | "$PY" -c 'import json,sys; r=json.load(sys.stdin); assert isinstance(r["experiments"], list)' 2>/dev/null; then
    ok "/api/v1/live lists the live runs"; else bad "/api/v1/live"; fi
  if get -N "$base/api/v1/episodes/lookalike.careful/stream?pace=50" | grep -q '^event: end'; then ok "/api/v1 streams an episode"; else bad "/api/v1 stream"; fi
fi

[ "$fail" = 0 ] && echo "SMOKE PASSED: $base" || { echo "SMOKE FAILED: $base"; exit 1; }
