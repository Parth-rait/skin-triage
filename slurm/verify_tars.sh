#!/bin/bash
#SBATCH --job-name=verify_tars
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=03:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
#
# Task 7 final evidence. CPU Slurm job, no network. Run from a fresh clone of the commit under test:
#   cd ~/skin-triage-run/task7/<clone> && sbatch slurm/verify_tars.sh
# 1. verify() each canonical tar in /scratch/$USER/triage/tars against the committed registry/checksums.
# 2. rebuild each dataset to a temporary directory WITHOUT --record. fetch() raises ChecksumError if the
#    rebuilt sha256 differs from the committed record. Then compare the rebuilt file with the canonical tar.
# 3. delete the temporary directory and run make test.

set -u

export TRIAGE_RAW_ROOT="/scratch/${USER}/triage/raw"
CANON="/scratch/${USER}/triage/tars"
TMP="$(mktemp -d "/scratch/${USER}/triage/tars_rebuild.XXXXXX")"
trap 'rm -rf "${TMP}"' EXIT

module load python >/dev/null 2>&1 || true
source "${HOME}/envs/triage/bin/activate"
export PYTHONPATH="${PWD}/src"

NAMES="isic2019 milk10k padufes20 fitzpatrick17k_c"
rc=0

echo "== 1. verify canonical tars against committed checksums"
python - "${CANON}" <<'EOF' || rc=1
import sys
from pathlib import Path
from triage.data.download import verify, ChecksumError
bad = 0
for name in "isic2019 milk10k padufes20 fitzpatrick17k_c".split():
    path = Path(sys.argv[1]) / f"{name}.tar"
    try:
        verify(name, path)
        print(f"VERIFY_OK {name} {path}")
    except ChecksumError as exc:
        bad += 1
        print(f"VERIFY_FAIL {name}: {exc}")
print(f"VERIFY_CANON fail={bad}")
sys.exit(1 if bad else 0)
EOF

echo "== 2. rebuild to ${TMP} without --record, then compare with the canonical tars"
for name in ${NAMES}; do
  if ! python -m triage.data.download build --name "${name}" --dest "${TMP}"; then
    echo "REBUILD_FAIL ${name}"
    rc=1
    continue
  fi
  a=$(sha256sum "${TMP}/${name}.tar" | cut -d' ' -f1)
  b=$(sha256sum "${CANON}/${name}.tar" | cut -d' ' -f1)
  if [[ "${a}" == "${b}" ]]; then
    echo "REBUILD_SAME ${name} sha256=${a}"
  else
    echo "REBUILD_DIFFERENT ${name} rebuilt=${a} canonical=${b}"
    rc=1
  fi
  rm -f "${TMP}/${name}.tar"
done

echo "== 3. make test"
make test PY=python || rc=1

echo "VERIFY_TARS_EXIT=${rc}"
exit ${rc}
