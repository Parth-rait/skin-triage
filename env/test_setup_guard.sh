#!/usr/bin/env bash
# Tests the ENV_DIR guard in env/setup_cluster.sh. Uses GUARD_ONLY=1, which exits right
# after the guard, so no venv, mkdir or pip command runs. Safe to run anywhere on Plaksha.
set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SETUP="$REPO_DIR/env/setup_cluster.sh"
TESTDIR="/scratch/$USER/triage/envtest"
NONVENV="$TESTDIR/guardtest_nonvenv"
fails=0

expect() {  # expect <want-exit> <ENV_DIR value>
  local want="$1" dir="$2" got
  GUARD_ONLY=1 ENV_DIR="$dir" bash "$SETUP" >/dev/null 2>&1
  got=$?
  if [ "$got" = "$want" ]; then
    echo "PASS exit=$got want=$want ENV_DIR=$dir"
  else
    echo "FAIL exit=$got want=$want ENV_DIR=$dir"
    fails=$((fails + 1))
  fi
}

# Temporary non-empty directory with no pyvenv.cfg. Only this exact path is removed.
mkdir -p "$NONVENV" && echo "data" > "$NONVENV/not_a_venv.txt"

echo "--- must be REFUSED (exit 2)"
expect 2 "$HOME/envs/dl"
expect 2 "$HOME/envs/aftershock"
expect 2 "$HOME/envs/parc-full"
expect 2 "/tmp/x"
expect 2 "$HOME/envs/triage/../dl"
expect 2 "/scratch/$USER/triage/wheels"
expect 2 "/scratch/$USER/triage/raw"
expect 2 "/scratch/$USER/triage/cache"
expect 2 "/scratch/$USER/triage/envtest/a/b"
expect 2 "$NONVENV"

echo "--- must be ACCEPTED (exit 0)"
expect 0 "$HOME/envs/triage"
expect 0 "/scratch/$USER/triage/envtest/triage"

rm -rf -- "$NONVENV"
echo "temp dir removed: $NONVENV"

echo "FAILURES=$fails"
[ "$fails" -eq 0 ] && echo "GUARD TEST OK" && exit 0
echo "GUARD TEST FAILED" && exit 1
