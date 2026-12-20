#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --gres=gpu:2g.48gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:10:00
#SBATCH --job-name=triage-smoke
# GPU smoke test for ~/envs/triage. Never request gpu:1g.24gb (no node offers it).
set -euo pipefail

cd "$HOME/skin-triage-run/task3"

export PIP_CACHE_DIR="/scratch/$USER/triage/cache/pip"
export HF_HOME="/scratch/$USER/triage/cache/hf"
export TORCH_HOME="/scratch/$USER/triage/cache/torch"

module load python
source "$HOME/envs/triage/bin/activate"

TIME_LIMIT="$(scontrol show job "$SLURM_JOB_ID" | grep -o 'TimeLimit=[^ ]*' || echo unknown)"
echo "JOB_ID=$SLURM_JOB_ID NODE=$(hostname) TIME_LIMIT=$TIME_LIMIT DATE=$(date -Is)"
echo "--- nvidia-smi -L"
nvidia-smi -L
echo "GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
echo "DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)"

START=$(date +%s)
set +e
python slurm/smoke_test.py
RC=$?
set -e
echo "ELAPSED_S=$(( $(date +%s) - START ))"
echo "SMOKE EXIT=$RC"
exit "$RC"
