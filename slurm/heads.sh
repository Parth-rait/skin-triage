#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --job-name=triage-heads
# Task 12: CPU only, no GPU. One job per step (plan Task 12).
#
# Required environment (pass with sbatch --export):
#   MODE      classic | heads
#   RUN_DIR   a clean git checkout of the commit being run (a fresh clone of a bundle)
#   OUT       output directory under $HOME (heads) or $HOME (classic). Never inside ~/skin-triage-run/features.
# MODE=classic (baseline image features from a dataset tar):
#   DATASET   isic2019 | milk10k | padufes20
#   TAR       the dataset tar under /scratch/$USER/triage/tars (checked against registry/checksums)
#   SPLIT_CSV registry split file for that dataset
# MODE=heads (fit on ISIC train, score ISIC calib/test and targets):
#   RUNG      label for this rung, e.g. classic, dinov2_vitb14, effnet_b3
#   FEATURES  features Parquet for the rung (ISIC rows must be covered)
#   ISIC_SPLIT  registry/splits/isic2019_source_seed0.csv
#   RAW_ROOT  /scratch/$USER/triage/raw (ISIC API pages for labels)
#   EXTRA_ARGS optional, e.g. "--target milk10k <split.csv> <features.parquet>"
set -euo pipefail

: "${MODE:?set MODE: classic or heads}"
: "${RUN_DIR:?set RUN_DIR to a clean checkout of the commit}"
: "${OUT:?set OUT}"
cd "$RUN_DIR"
git rev-parse --verify -q HEAD >/dev/null || { echo "RUN_DIR is not a git checkout" >&2; exit 2; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "RUN_DIR has uncommitted changes to tracked files; refusing to run" >&2; exit 2; fi
if [ -n "$(git ls-files --others -- src/ ':(exclude,glob)src/**/__pycache__/**')" ]; then echo "RUN_DIR has untracked files under src/; refusing to run" >&2; exit 2; fi
export TRIAGE_GIT_COMMIT="$(git rev-parse HEAD)"

export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$RUN_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"

module load python
source "$HOME/envs/triage/bin/activate"

echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) MODE=$MODE COMMIT=$TRIAGE_GIT_COMMIT DATE=$(date -Is)"
mkdir -p "$OUT"

case "$MODE" in
  classic)
    : "${DATASET:?set DATASET}"; : "${TAR:?set TAR}"; : "${SPLIT_CSV:?set SPLIT_CSV}"
    python -m triage.scoring.classic --dataset "$DATASET" --tar "$TAR" --split-csv "$SPLIT_CSV" --out-dir "$OUT"
    ;;
  heads)
    : "${RUNG:?set RUNG}"; : "${FEATURES:?set FEATURES}"; : "${ISIC_SPLIT:?set ISIC_SPLIT}"; : "${RAW_ROOT:?set RAW_ROOT}"
    python -m triage.scoring.heads --rung "$RUNG" --features "$FEATURES" --isic-split "$ISIC_SPLIT" \
      --raw-root "$RAW_ROOT" --out-dir "$OUT" ${EXTRA_ARGS:-}
    ;;
  *)
    echo "unknown MODE $MODE" >&2; exit 2
    ;;
esac
echo "HEADS_DONE JOB_ID=${SLURM_JOB_ID:-none} MODE=$MODE OUT=$OUT"
