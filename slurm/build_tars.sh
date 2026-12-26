#!/bin/bash
#SBATCH --job-name=build_tars
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=03:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
#
# Task 7: build and verify the four public dataset tars (isic2019, milk10k, padufes20, fitzpatrick17k_c).
# CPU Slurm job, no network (decision 2026-12-20-03). Run from the root of the code clone:
#   cd ~/skin-triage-run/task7/repo && sbatch slurm/build_tars.sh
# Raw input: /scratch/$USER/triage/raw (staged by slurm/download_raw.sh and slurm/fetch_padufes20.sh).
# Output: /scratch/$USER/triage/tars/<name>.tar. The first build records the sha256 in
# registry/checksums/<name>.tar.sha256 (--record). Later runs verify against that record.
# Each dataset prints TAR and COUNT lines. The last step re-verifies every tar with verify().

set -u

export TRIAGE_RAW_ROOT="/scratch/${USER}/triage/raw"
export TRIAGE_TARS_ROOT="/scratch/${USER}/triage/tars"
mkdir -p "${TRIAGE_TARS_ROOT}" logs

module load python >/dev/null 2>&1 || true
source "${HOME}/envs/triage/bin/activate"
export PYTHONPATH="${PWD}/src"

rc=0
python -m triage.data.download check-config || rc=1
for name in isic2019 milk10k padufes20 fitzpatrick17k_c; do
  echo "== build ${name}"
  nice -n 10 python -m triage.data.download build --name "${name}" --record || rc=1
done

echo "== re-verify every tar against its recorded sha256"
python - <<'EOF' || rc=1
import sys
from triage.data.download import verify, default_tars_root, ChecksumError
bad = 0
for name in ("isic2019", "milk10k", "padufes20", "fitzpatrick17k_c"):
    path = default_tars_root() / f"{name}.tar"
    try:
        verify(name, path)
        print(f"VERIFY_OK {name} {path}")
    except ChecksumError as exc:
        bad += 1
        print(f"VERIFY_FAIL {name}: {exc}")
print(f"VERIFY_SUMMARY fail={bad}")
sys.exit(1 if bad else 0)
EOF

echo "BUILD_TARS_EXIT=${rc}"
exit ${rc}
