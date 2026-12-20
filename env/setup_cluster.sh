#!/usr/bin/env bash
# Build or validate a triage venv from the pinned wheelhouse. OFFLINE: no network needed.
#
# Wheels come from /scratch/$USER/triage/wheels, fetched on the login node by env/fetch_wheels.sh.
# Run this inside a CPU Slurm job (slurm/install_env.sh). Decision 2026-12-20-03.
#
# Usage:  ENV_DIR=/path/to/venv bash env/setup_cluster.sh   (default ENV_DIR=~/envs/triage)
# Never touches ~/envs/aftershock, ~/envs/dl or ~/envs/parc-full.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_DIR="${ENV_DIR:-$HOME/envs/triage}"

# ---- ENV_DIR guard: runs before any venv, mkdir or pip command ----
# Allowed: exactly $HOME/envs/triage, or exactly one level under /scratch/$USER/triage/envtest/.
# Refused: everything else (the wheelhouse, raw/, cache/ too), any env named aftershock, dl or
# parc-full, and any non-empty directory that is not a venv (no pyvenv.cfg).
RESOLVED_ENV="$(realpath -m -- "$ENV_DIR")"
ALLOWED_MAIN="$(realpath -m -- "$HOME/envs/triage")"
ALLOWED_TESTDIR="/scratch/${USER:-unknown}/triage/envtest"
case "$(basename "$RESOLVED_ENV")" in
  aftershock|dl|parc-full)
    echo "REFUSED: ENV_DIR=$RESOLVED_ENV names another project's env ($(basename "$RESOLVED_ENV")). Never touched." >&2
    exit 2 ;;
esac
if [ "$RESOLVED_ENV" = "$ALLOWED_MAIN" ]; then
  :
elif [ "$(dirname "$RESOLVED_ENV")" = "$ALLOWED_TESTDIR" ] && [ "$(basename "$RESOLVED_ENV")" != "" ]; then
  :
else
  echo "REFUSED: ENV_DIR=$RESOLVED_ENV is not $ALLOWED_MAIN and not exactly one level under $ALLOWED_TESTDIR/" >&2
  exit 2
fi
if [ -d "$RESOLVED_ENV" ] && [ -n "$(ls -A -- "$RESOLVED_ENV")" ] && [ ! -f "$RESOLVED_ENV/pyvenv.cfg" ]; then
  echo "REFUSED: ENV_DIR=$RESOLVED_ENV exists, is non-empty and has no pyvenv.cfg (not a venv)" >&2
  exit 2
fi
echo "ENV_DIR guard OK: $RESOLVED_ENV"
if [ "${GUARD_ONLY:-0}" = "1" ]; then
  exit 0
fi

WHEELS="/scratch/$USER/triage/wheels"
CONSTRAINTS="$REPO_DIR/env/constraints.txt"
REQS="$REPO_DIR/env/requirements-cluster.txt"

export PIP_CACHE_DIR="/scratch/$USER/triage/cache/pip"
export HF_HOME="/scratch/$USER/triage/cache/hf"
export TORCH_HOME="/scratch/$USER/triage/cache/torch"
mkdir -p "$PIP_CACHE_DIR" "$HF_HOME" "$TORCH_HOME"

[ -d "$WHEELS" ] || { echo "ASSERT FAIL: wheelhouse $WHEELS missing (run env/fetch_wheels.sh on the login node)"; exit 1; }

module load python

# Create the venv only if it is absent. It sees the system PyTorch.
if [ ! -f "$ENV_DIR/bin/activate" ]; then
  python3 -m venv --system-site-packages "$ENV_DIR"
  echo "created venv $ENV_DIR"
else
  echo "venv exists, reusing $ENV_DIR"
fi
# shellcheck disable=SC1091
source "$ENV_DIR/bin/activate"

# Split the pins: lines marked "# --no-deps" are installed with --no-deps, the rest normally.
DEPS_REQS="$(mktemp)"
NODEPS_REQS="$(mktemp)"
grep -v -- '# --no-deps' "$REQS" > "$DEPS_REQS" || true
grep -- '# --no-deps' "$REQS" | sed 's/[[:space:]]*#.*$//' > "$NODEPS_REQS" || true

pip install --no-index --no-cache-dir --find-links "$WHEELS" -c "$CONSTRAINTS" -r "$DEPS_REQS"
pip install --no-index --no-deps --no-cache-dir --find-links "$WHEELS" -c "$CONSTRAINTS" -r "$NODEPS_REQS"
rm -f "$DEPS_REQS" "$NODEPS_REQS"

# ---- assertions ----
SP="$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
[ -d "$SP" ] || { echo "ASSERT FAIL: site-packages $SP missing"; exit 1; }
case "$SP" in "$ENV_DIR"/*) ;; *) echo "ASSERT FAIL: site-packages $SP is not inside $ENV_DIR"; exit 1 ;; esac

if find "$SP" -maxdepth 1 \( -name 'torch' -o -name 'torch-*' \) | grep -q .; then
  echo "ASSERT FAIL: torch found inside venv site-packages"; exit 1
fi
if find "$SP" -maxdepth 1 -name 'nvidia*' | grep -q .; then
  echo "ASSERT FAIL: nvidia-* found inside venv site-packages"; exit 1
fi
echo "ASSERT OK: no torch or nvidia-* in venv site-packages ($SP)"

TORCH_FILE="$(python -c 'import torch; print(torch.__file__)')"
case "$TORCH_FILE" in
  /opt/ohpc/*) echo "ASSERT OK: torch.__file__=$TORCH_FILE" ;;
  *) echo "ASSERT FAIL: torch.__file__=$TORCH_FILE does not start with /opt/ohpc/"; exit 1 ;;
esac
echo "torch=$(python -c 'import torch; print(torch.__version__)') torchvision=$(python -c 'import torchvision; print(torchvision.__version__)')"

pip check || { echo "ASSERT FAIL: pip check reported broken requirements"; exit 1; }
echo "ASSERT OK: pip check clean"

pip freeze --local | sort > "$ENV_DIR/freeze-local.txt"

FILE_COUNT="$(find "$ENV_DIR" | wc -l)"
echo "file count of $ENV_DIR: $FILE_COUNT"
if [ "$FILE_COUNT" -ge 30000 ]; then
  echo "ASSERT FAIL: file count $FILE_COUNT >= 30000 (T3.4)"; exit 1
fi
echo "ASSERT OK: T3.4 file count $FILE_COUNT < 30000"
echo "SETUP OK env=$ENV_DIR"
