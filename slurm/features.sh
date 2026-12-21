#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --gres=gpu:2g.48gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=11:00:00
#SBATCH --job-name=triage-features
# Task 10: feature extraction, one job per dataset and model (plan.md Task 10).
# OUT is required. Features are written under $HOME (/home), per plan 5.2 (decision 2026-12-20-10).
#
# Required environment (pass with sbatch --export):
#   MODEL     dinov2_vitb14 | effnet_b3 | panderm_base
#   DATASET   isic2019 | milk10k | padufes20. Sets the image-id rule and the registered tar checksum.
#   TAR       path to the dataset tar (under /scratch/$USER/triage/raw or tars); never a path from git
#   OUT       output Parquet path under $HOME (/home), plan 5.2
# Optional:
#   MODE          extract (default) | benchmark. Benchmark uses synthetic random images only.
#   PANDERM_CKPT  path to the human-supplied PanDerm checkpoint (panderm_base only)
#   BATCH_SIZE, CHUNK_IMAGES, CROP_FRAC
#
# Resumable: re-submit the same command after a kill or a time-out. Finished chunks are skipped.
# Written but NOT submitted (Task 10 code preparation, decision 2026-12-20-10). Do not submit before Task 9
# is approved and T3.1 to T3.3 have passed.
set -euo pipefail

: "${MODEL:?set MODEL}"
MODE="${MODE:-extract}"
# RUN_DIR must be a clean git checkout of the commit being run (a fresh clone of the bundle).
: "${RUN_DIR:?set RUN_DIR to a clean checkout of the commit}"
cd "$RUN_DIR"
git rev-parse --verify -q HEAD >/dev/null || { echo "RUN_DIR is not a git checkout" >&2; exit 2; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "RUN_DIR has uncommitted changes to tracked files; refusing to run" >&2; exit 2; fi
if [ -n "$(git ls-files --others -- src/ ':(exclude,glob)src/**/__pycache__/**')" ]; then echo "RUN_DIR has untracked files under src/; refusing to run" >&2; exit 2; fi
export TRIAGE_GIT_COMMIT="$(git rev-parse HEAD)"

export HF_HOME="/scratch/$USER/triage/cache/hf"
export TORCH_HOME="/scratch/$USER/triage/cache/torch"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export XFORMERS_DISABLED=1
export TRIAGE_WEIGHTS_ROOT="/scratch/$USER/triage/cache"
export TRIAGE_SOURCE_ROOT="/scratch/$USER/triage/cache/checkouts"
export TRIAGE_LOCAL_TMP="${TMPDIR:-/tmp}"
export TRIAGE_PARTS_ROOT="/scratch/$USER/triage/run/parts"

export PYTHONDONTWRITEBYTECODE=1  # no .pyc under src/ (a re-run must not see them as untracked)
export PYTHONPATH="$RUN_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

module load python
source "$HOME/envs/triage/bin/activate"

echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) MODEL=$MODEL MODE=$MODE DATE=$(date -Is)"
nvidia-smi -L || true

PANDERM_ARGS=()
if [ "$MODEL" = "panderm_base" ]; then
  : "${PANDERM_CKPT:?panderm_base needs PANDERM_CKPT (human-supplied file)}"
  PANDERM_ARGS=(--panderm-checkpoint "$PANDERM_CKPT")
fi

if [ "$MODE" = "benchmark" ]; then
  python -m triage.scoring.features benchmark --model "$MODEL" --batch-sizes "${BATCH_SIZES:-8,16,32}" \
    --images "${BENCH_IMAGES:-64}" "${PANDERM_ARGS[@]}" --crop-frac "${CROP_FRAC:-0.8}"
  exit 0
fi

: "${DATASET:?set DATASET: isic2019, milk10k or padufes20}"
: "${TAR:?set TAR}"
: "${OUT:?set OUT}"
python -m triage.scoring.features extract --model "$MODEL" --tar "$TAR" --out "$OUT" \
  --batch-size "${BATCH_SIZE:-32}" --chunk-images "${CHUNK_IMAGES:-256}" \
  --dataset "$DATASET" --crop-frac "${CROP_FRAC:-0.8}" "${PANDERM_ARGS[@]}" ${INCLUDE_UNLABELLED:+--include-unlabelled}
echo "EXTRACT_DONE JOB_ID=${SLURM_JOB_ID:-none} OUT=$OUT"
