#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=02:00:00
#SBATCH --job-name=triage-handoff-tests
# CPU only. Runs the three test suites and writes summary.txt. Submitted by start.sh.
# Every suite runs even if an earlier one fails. The job fails if any suite that ran failed.
set -uo pipefail
: "${REPO:?submit through start.sh}" "${ENV_DIR:?}" "${LOGS:?}" "${COMMIT:?}"
SCRATCH="${TRIAGE_SCRATCH:-/scratch/$USER}"
SUMMARY="$LOGS/summary.txt"

cd "$REPO" || exit 2
module load python || exit 2
# shellcheck disable=SC1091
source "$ENV_DIR/bin/activate" || exit 2
[ "$(git rev-parse HEAD)" = "$COMMIT" ] || { echo "wrong commit in $REPO"; exit 2; }
[ -z "$(git status --porcelain)" ] || { echo "$REPO has local changes"; exit 2; }

export PYTHONDONTWRITEBYTECODE=1 TRIAGE_GIT_COMMIT="$COMMIT"
CACHE="$SCRATCH/triage/cache"
WEIGHTS=no
if [ -d "$CACHE/checkouts" ]; then
  export TRIAGE_WEIGHTS_ROOT="$CACHE" TRIAGE_SOURCE_ROOT="$CACHE/checkouts"
  WEIGHTS=yes
fi

{
  echo "commit:  $COMMIT"
  echo "job:     ${SLURM_JOB_ID:-none} on $(hostname)"
  echo "started: $(date '+%F %T %Z')"
  echo "model weights found: $WEIGHTS"
} > "$SUMMARY"
python -m pip freeze > "$LOGS/packages.txt" 2>&1

FAILED=0
run_suite() {  # run_suite <make target>
  local target="$1" rc
  make "$target" PY="python" > "$LOGS/$target.log" 2>&1
  rc=$?
  [ "$rc" -eq 0 ] || FAILED=1
  {
    echo ""
    echo "$target: exit code $rc"
    grep -E '[0-9]+ (passed|failed|error)' "$LOGS/$target.log" | tail -1 || true
  } >> "$SUMMARY"
}

run_suite test
run_suite test-slow

# The real-data suite needs the project's staged public data. Without it, say so; never count it as a pass.
RAW="$SCRATCH/triage/raw"
MISSING=()
for path in "$RAW/isic_api/collection_65" "$RAW/isic_api/collection_425" "$RAW/isic2019" "$RAW/milk10k" \
            "$RAW/padufes20" "$HOME/skin-triage-run/persist/task9/verified_pairs.csv" \
            "$HOME/skin-triage-run/persist/task9/image_hashes.csv"; do
  [ -e "$path" ] || MISSING+=("$path")
done
if [ "${#MISSING[@]}" -eq 0 ]; then
  run_suite test-real
else
  { echo ""; echo "test-real: NOT RUN, data missing:"; printf '  %s\n' "${MISSING[@]}"; } >> "$SUMMARY"
fi

{
  echo ""
  if [ "$FAILED" -eq 0 ]; then echo "overall: every suite that ran passed"; else echo "overall: AT LEAST ONE SUITE FAILED"; fi
  echo "finished: $(date '+%F %T %Z')"
} >> "$SUMMARY"
cat "$SUMMARY"
exit "$FAILED"
