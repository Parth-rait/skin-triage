#!/bin/bash
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --job-name=triage-handoff-env
# CPU only. Builds the Python environment offline from the fetched packages. Submitted by start.sh.
set -euo pipefail
: "${REPO:?submit through start.sh}" "${ENV_DIR:?submit through start.sh}"
echo "JOB_ID=${SLURM_JOB_ID:-none} NODE=$(hostname) ENV_DIR=$ENV_DIR"
ENV_DIR="$ENV_DIR" bash "$REPO/env/setup_cluster.sh"
# Written only if every check in setup_cluster.sh passed.
echo "$(date '+%F') job=${SLURM_JOB_ID:-none}" > "$ENV_DIR/READY"
echo "ENVIRONMENT READY"
