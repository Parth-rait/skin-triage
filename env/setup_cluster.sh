#!/usr/bin/env bash
# Idempotent build of ~/envs/triage on Plaksha.
# Run inside a CPU Slurm job (slurm/install_env.sh), never on the login node.
# Never touches ~/envs/aftershock, ~/envs/dl or ~/envs/parc-full.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_DIR="$HOME/envs/triage"
CONSTRAINTS="$REPO_DIR/env/constraints.txt"
REQS="$REPO_DIR/env/requirements-cluster.txt"

export PIP_CACHE_DIR="/scratch/$USER/triage/cache/pip"
export HF_HOME="/scratch/$USER/triage/cache/hf"
export TORCH_HOME="/scratch/$USER/triage/cache/torch"
mkdir -p "$PIP_CACHE_DIR" "$HF_HOME" "$TORCH_HOME"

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

# SKIP_PIP=1 runs only the assertions (used by the CPU validation job, which has no internet).
if [ "${SKIP_PIP:-0}" != "1" ]; then
  # Main packages. Constraints stop any replacement of torch or numpy.
  pip install --no-cache-dir -c "$CONSTRAINTS" -r "$REQS"

  # timm, torchvision, huggingface_hub and safetensors are installed with --no-deps,
  # so they cannot pull in another torch. torchvision 0.28.0+cu130 is not on the default
  # PyPI index, so that one step also reads the PyTorch cu130 index (--no-deps keeps torch out).
  pip install --no-deps --no-cache-dir -c "$CONSTRAINTS" timm huggingface_hub safetensors
  pip install --no-deps --no-cache-dir -c "$CONSTRAINTS" \
    --extra-index-url https://download.pytorch.org/whl/cu130 torchvision==0.28.0+cu130

  # Runtime deps that timm and huggingface_hub need, added only when missing.
  for pair in tqdm:tqdm requests:requests filelock:filelock fsspec:fsspec \
              packaging:packaging typing_extensions:typing-extensions; do
    mod="${pair%%:*}"
    pkg="${pair##*:}"
    if ! python -c "import $mod" >/dev/null 2>&1; then
      echo "missing $mod, installing $pkg"
      pip install --no-cache-dir -c "$CONSTRAINTS" "$pkg"
    fi
  done
  # Requirements of huggingface_hub 2.8.0 (pip check reported them missing).
  pip install --no-cache-dir -c "$CONSTRAINTS" "click>=8.4.2" "hf-xet>=1.8.0,<2.0.0" "httpx2>=2.0.0,<3"
else
  echo "SKIP_PIP=1: assertions only"
fi

# ---- assertions ----
SP="$ENV_DIR/lib/python3.13/site-packages"
[ -d "$SP" ] || { echo "ASSERT FAIL: $SP missing"; exit 1; }

if find "$SP" -maxdepth 1 \( -name 'torch' -o -name 'torch-*' \) | grep -q .; then
  echo "ASSERT FAIL: torch found inside venv site-packages"; exit 1
fi
if find "$SP" -maxdepth 1 -name 'nvidia*' | grep -q .; then
  echo "ASSERT FAIL: nvidia-* found inside venv site-packages"; exit 1
fi
echo "ASSERT OK: no torch or nvidia-* in venv site-packages"

TORCH_FILE="$(python -c 'import torch; print(torch.__file__)')"
case "$TORCH_FILE" in
  /opt/ohpc/*) echo "ASSERT OK: torch.__file__=$TORCH_FILE" ;;
  *) echo "ASSERT FAIL: torch.__file__=$TORCH_FILE does not start with /opt/ohpc/"; exit 1 ;;
esac
TORCH_VER="$(python -c 'import torch; print(torch.__version__)')"
TV_VER="$(python -c 'import torchvision; print(torchvision.__version__)')"
echo "torch=$TORCH_VER torchvision=$TV_VER"

FILE_COUNT="$(find "$ENV_DIR" | wc -l)"
echo "file count of $ENV_DIR: $FILE_COUNT"
if [ "$FILE_COUNT" -ge 30000 ]; then
  echo "ASSERT FAIL: file count $FILE_COUNT >= 30000 (T3.4)"; exit 1
fi
echo "ASSERT OK: T3.4 file count $FILE_COUNT < 30000"
echo "SETUP OK"
