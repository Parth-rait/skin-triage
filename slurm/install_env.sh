#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --job-name=triage-env
# CPU job that builds the venv OFFLINE from the wheelhouse (decision 2026-12-20-03).
# The wheelhouse must exist first: run env/fetch_wheels.sh on the login node.
# Optional: ENV_DIR=/path sbatch slurm/install_env.sh  (default ~/envs/triage).
set -euo pipefail

cd "$HOME/skin-triage-run/task3"
ENV_DIR="${ENV_DIR:-$HOME/envs/triage}"
echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) ENV_DIR=$ENV_DIR DATE=$(date -Is)"

bash env/setup_cluster.sh

# shellcheck disable=SC1091
module load python
source "$ENV_DIR/bin/activate"
TORCH_VER="$(python -c 'import torch; print(torch.__version__)')"

# The marker is written only after every assertion in setup_cluster.sh has passed.
echo "$(date -I) torch=$TORCH_VER job=${SLURM_JOB_ID:-none}" > "$ENV_DIR/READY"
echo "READY written: $(cat "$ENV_DIR/READY")"
echo "INSTALL EXIT=0"
