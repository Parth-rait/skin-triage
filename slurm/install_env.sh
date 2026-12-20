#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:45:00
#SBATCH --job-name=triage-env
# CPU-only environment build. Run as a Slurm job, not on the login node.
set -euo pipefail

cd "$HOME/skin-triage-run/task3"
echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) DATE=$(date -Is)"

# Compute nodes have no outbound internet (cn02 cannot resolve pypi.org), so packages are
# installed on the login node. This CPU job validates the environment: asserts only.
# To rebuild from nothing, run `bash env/setup_cluster.sh` on the login node instead.
export SKIP_PIP=1
bash env/setup_cluster.sh

module load python
source "$HOME/envs/triage/bin/activate"
TORCH_VER="$(python -c 'import torch; print(torch.__version__)')"

# The marker is written only after every assertion in setup_cluster.sh has passed.
echo "$(date -I) torch=$TORCH_VER job=${SLURM_JOB_ID:-none}" > "$HOME/envs/triage/READY"
echo "READY written: $(cat "$HOME/envs/triage/READY")"
echo "INSTALL EXIT=0"
