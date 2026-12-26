#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=02:00:00
#SBATCH --job-name=triage-gate
# Task 11: quality gate. CPU only (no --gres). Two modes:
#   MODE=test  run tests/scoring/test_gate.py in the clean clone RUN_DIR
#   MODE=fit   fit the ISIC train reference (blur and exposure) from the ISIC tar; train rows only
# Required: RUN_DIR (a clean clone of the commit). Logs: the wrapper's #SBATCH --output path.
set -euo pipefail

MODE="${MODE:?set MODE=test or MODE=fit}"
: "${RUN_DIR:?set RUN_DIR to a clean clone of the commit}"
cd "$RUN_DIR"
git rev-parse --verify -q HEAD >/dev/null || { echo "RUN_DIR is not a git checkout" >&2; exit 2; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "RUN_DIR has uncommitted changes to tracked files; refusing to run" >&2; exit 2; fi
export TRIAGE_GIT_COMMIT="$(git rev-parse HEAD)"

export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$RUN_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export TRIAGE_LOCAL_TMP="/scratch/$USER/triage/run/task-11-gate/tmp"
mkdir -p "$TRIAGE_LOCAL_TMP"

module load python
source "$HOME/envs/triage/bin/activate"

echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) MODE=$MODE COMMIT=$TRIAGE_GIT_COMMIT DATE=$(date -Is)"

case "$MODE" in
  test)
    python -m pytest -q -rs tests/scoring/test_gate.py
    ;;
  fit)
    OUT="${OUT:-$HOME/skin-triage-run/task-11-gate/out}"
    mkdir -p "$OUT"
    python -m triage.scoring.gate fit-isic \
      --tar "/scratch/$USER/triage/tars/isic2019.tar" \
      --splits registry/splits/isic2019_source_seed0.csv \
      --checksum registry/checksums/isic2019.tar.sha256 \
      --values-csv "$OUT/isic2019_train_values.csv" \
      --json-out "$OUT/isic2019_train_fit.json"
    ;;
  *)
    echo "unknown MODE=$MODE" >&2
    exit 2
    ;;
esac
echo "DONE exit=0"
