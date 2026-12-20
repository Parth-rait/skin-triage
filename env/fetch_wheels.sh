#!/usr/bin/env bash
# NETWORK FETCH ONLY. Run on the Plaksha LOGIN NODE, never in a compute job.
# Downloads every pinned wheel from env/requirements-cluster.txt into the wheelhouse.
# Installing, unpacking and testing run in Slurm (env/setup_cluster.sh, slurm/install_env.sh).
# Decision 2026-12-20-03.
#
# torchvision 0.28.0+cu130 is not on the default index, so the PyTorch cu130 index is added.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WHEELS="/scratch/$USER/triage/wheels"
export PIP_CACHE_DIR="/scratch/$USER/triage/cache/pip"
mkdir -p "$WHEELS" "$PIP_CACHE_DIR"

module load python

# Strip the "# --no-deps" comments so pip download reads plain requirement lines.
DL_REQS="$(mktemp)"
sed 's/[[:space:]]*#.*$//' "$REPO_DIR/env/requirements-cluster.txt" | grep -v '^[[:space:]]*$' > "$DL_REQS"
EXPECTED="$(wc -l < "$DL_REQS")"

IONICE=""
if command -v ionice >/dev/null 2>&1; then IONICE="ionice -c3"; fi

# shellcheck disable=SC2086
nice -n 19 $IONICE python3 -m pip download --no-deps -d "$WHEELS" \
  --extra-index-url https://download.pytorch.org/whl/cu130 -r "$DL_REQS"
rm -f "$DL_REQS"

echo "pinned requirements: $EXPECTED"
echo "wheels in $WHEELS: $(ls "$WHEELS" | wc -l)"
ls "$WHEELS" | grep -c 'torchvision-0.28.0+cu130' | grep -q '^1$' || { echo "FETCH FAIL: torchvision wheel missing"; exit 1; }
echo "FETCH OK"
