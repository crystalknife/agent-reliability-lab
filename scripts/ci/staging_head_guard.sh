#!/usr/bin/env bash
# Is the commit being deployed still the head of the branch? Fails CLOSED.
#   staging_head_guard.sh REPO_URL BRANCH EXPECTED_SHA
# Exit 0 with a decision, written as stale=false|true to $GITHUB_OUTPUT when it is set:
#   - the branch head equals EXPECTED_SHA                      -> stale=false (deploy)
#   - the branch head is a different, well-formed commit SHA   -> stale=true  (skip, with a notice)
# Exit 1, writing no decision, when the lookup fails, returns nothing, returns more than one ref, or
# returns anything that is not exactly "<40-hex SHA><TAB>refs/heads/BRANCH". A lookup error is never
# treated as "stale".
# GIT overrides the git executable (used by tests/test_staging_head_guard.py).
set -euo pipefail

usage="usage: staging_head_guard.sh REPO_URL BRANCH EXPECTED_SHA"
url="${1:?$usage}"
branch="${2:?$usage}"
expected="${3:?$usage}"
git_bin="${GIT:-git}"
sha_re='^[0-9a-f]{40}$'

fail() { echo "::error title=Staging head check failed::$1"; exit 1; }

[[ "$expected" =~ $sha_re ]] || fail "expected commit is not a full 40-character SHA"

# Explicit status check: no pipeline, so a git failure cannot be masked by a later command.
if ! out=$("$git_bin" ls-remote --exit-code -- "$url" "refs/heads/$branch"); then
  fail "git ls-remote failed for refs/heads/$branch; refusing to decide whether $expected is current"
fi

[ -n "$out" ] || fail "git ls-remote returned no output for refs/heads/$branch"
[[ "$out" != *$'\n'* ]] || fail "git ls-remote returned more than one ref for refs/heads/$branch"
[[ "$out" == *$'\t'* ]] || fail "git ls-remote returned malformed output (no tab separator)"

head="${out%%$'\t'*}"
ref="${out#*$'\t'}"
[[ "$head" =~ $sha_re ]] || fail "git ls-remote returned a malformed commit SHA"
[ "$ref" = "refs/heads/$branch" ] || fail "git ls-remote returned an unexpected ref"

if [ "$head" = "$expected" ]; then
  stale=false
  echo "refs/heads/$branch is at $head: deploying."
else
  stale=true
  echo "::notice title=Staging deploy skipped::$branch is now at $head; $expected is stale and will not be deployed."
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "### Staging deploy skipped: $expected is no longer the head of $branch ($head)." >> "$GITHUB_STEP_SUMMARY"
  fi
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "stale=$stale" >> "$GITHUB_OUTPUT"
fi
