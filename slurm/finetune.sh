#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --gres=gpu:2g.48gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=11:00:00
#SBATCH --array=0-4%1
#SBATCH --job-name=triage-finetune
# Logs go to logs/ under the directory the job is submitted from (create it first).
#SBATCH --output=logs/%x-%A_%a.out
#SBATCH --error=logs/%x-%A_%a.err
# Task 13: fine-tuned EfficientNet-B3, one array task per seed (seed = SLURM_ARRAY_TASK_ID, configs/study.yaml seeds
# 0..4). `%1` keeps one GPU job at a time (QOS limit). Each task trains, then scores ISIC 2019, MILK10k and
# PAD-UFES-20 with its best checkpoint, then reports ISIC test metrics and draws the curves.
#
# Required environment (pass with sbatch --export=ALL,RUN_DIR=...):
#   RUN_DIR   a clean git checkout of the commit being run (a fresh clone of the bundle). Never edited while running.
#   TRIAGE_GIT_COMMIT is set from RUN_DIR; the checkpoint records it.
# Resumable: re-submit the same command after a kill or a time-out. A finished seed is skipped (its last.pt is
# complete); scoring is resumable through features.extract.
#
# Exit status is the real status of the first failing step (training, scoring or report). Nothing ends on an echo.
set -uo pipefail

: "${RUN_DIR:?set RUN_DIR to a clean checkout of the commit}"
SEED="${SLURM_ARRAY_TASK_ID:?must run as a Slurm array job}"
cd "$RUN_DIR" || exit 2
git rev-parse --verify -q HEAD >/dev/null || { echo "RUN_DIR is not a git checkout" >&2; exit 2; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "RUN_DIR has uncommitted changes to tracked files; refusing to run" >&2; exit 2; fi
if [ -n "$(git ls-files --others -- src/ ':(exclude,glob)src/**/__pycache__/**')" ]; then echo "RUN_DIR has untracked files under src/; refusing to run" >&2; exit 2; fi
export TRIAGE_GIT_COMMIT="$(git rev-parse HEAD)"

SCRATCH="/scratch/$USER/triage"
CACHE="$SCRATCH/cache"
TARS="$SCRATCH/tars"
RAW="$SCRATCH/raw"
CKPT="$SCRATCH/run/task-13-finetune/ckpt/seed$SEED"
SCORES="$SCRATCH/run/task-13-finetune/scores/seed$SEED"
CURVES="$HOME/skin-triage-run/task-13-finetune/curves"
OUT="$HOME/skin-triage-run/task-13-finetune/results"
LOCAL="${TMPDIR:-/tmp}/t13-$SLURM_JOB_ID"
mkdir -p "$CKPT" "$SCORES" "$CURVES" "$OUT" "$LOCAL"
trap 'rm -rf "$LOCAL"' EXIT

export HF_HOME="$CACHE/hf"
export TORCH_HOME="$CACHE/torch"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TRIAGE_WEIGHTS_ROOT="$CACHE"
export TRIAGE_LOCAL_TMP="$LOCAL"
export TRIAGE_PARTS_ROOT="$SCRATCH/run/parts"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$RUN_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

module load python
source "$HOME/envs/triage/bin/activate"

echo "JOB_ID=${SLURM_JOB_ID:-none} TASK=$SEED NODE=$(hostname) COMMIT=$TRIAGE_GIT_COMMIT DATE=$(date -Is)"
nvidia-smi -L || true

# The ISIC tar is read once per task into node-local storage, after its registered checksum is checked.
TAR_ISIC="$TARS/isic2019.tar"
want="$(cut -d' ' -f1 "$RUN_DIR/registry/checksums/isic2019.tar.sha256")"
have="$(sha256sum "$TAR_ISIC" | cut -d' ' -f1)"
if [ "$have" != "$want" ]; then echo "isic2019.tar sha256 $have does not match the registered $want" >&2; exit 2; fi
tar -xf "$TAR_ISIC" -C "$LOCAL" isic2019/ISIC_2019_Training_Input.zip || exit 2
ZIP="$LOCAL/isic2019/ISIC_2019_Training_Input.zip"

python -m triage.scoring.finetune train --seed "$SEED" --raw-root "$RAW" --zip "$ZIP" \
  --weights-root "$CACHE" --out-dir "$CKPT" --workers "${SLURM_CPUS_PER_TASK:-8}"
rc_train=$?
echo "TRAIN_EXIT=$rc_train"
if [ "$rc_train" -ne 0 ]; then exit "$rc_train"; fi

BEST="$CKPT/best.pt"
rc_score=0
for pair in isic2019:"$TAR_ISIC" milk10k:"$TARS/milk10k.tar" padufes20:"$TARS/padufes20.tar"; do
  ds="${pair%%:*}"
  tar_path="${pair#*:}"
  python -m triage.scoring.finetune score --ckpt "$BEST" --dataset "$ds" --tar "$tar_path" \
    --out "$SCORES/$ds.parquet" --weights-root "$CACHE" --local-tmp "$LOCAL"
  rc=$?
  echo "SCORE_${ds}_EXIT=$rc"
  if [ "$rc" -ne 0 ]; then rc_score=$rc; break; fi
done
if [ "$rc_score" -ne 0 ]; then exit "$rc_score"; fi

python -m triage.scoring.finetune report --scores "$SCORES/isic2019.parquet" --raw-root "$RAW" \
  --out "$OUT/seed${SEED}_isic_test.json"
rc_report=$?
echo "REPORT_EXIT=$rc_report"
cp -f "$CKPT/history_seed$SEED.csv" "$CURVES/" 2>/dev/null
python -m triage.scoring.finetune curves --curve-dir "$CURVES" --out "$OUT/curves.png"
rc_curves=$?
echo "CURVES_EXIT=$rc_curves"
if [ "$rc_report" -ne 0 ]; then exit "$rc_report"; fi
exit "$rc_curves"
