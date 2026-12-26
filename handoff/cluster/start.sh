#!/usr/bin/env bash
# Run on the Plaksha LOGIN node, from the unzipped kit folder:  bash start.sh
# It unpacks the code, fetches packages if needed, and submits the jobs. All tests run in Slurm, not here.
# Writes only under /scratch/$USER/triage and ~/skin-triage-run/handoff-<time>. Deletes nothing.
set -euo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRATCH="${TRIAGE_SCRATCH:-/scratch/$USER}"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOGS="$HOME/skin-triage-run/handoff-$STAMP"
RUN="$SCRATCH/triage/run/handoff-$STAMP"

say() { printf '%s\n' "$*"; }
stop() { printf 'STOPPED: %s\n' "$*" >&2; exit 1; }

command -v sbatch >/dev/null || stop "sbatch not found. Run this on the Plaksha login node."
command -v git >/dev/null || stop "git not found."
[ -d "$SCRATCH" ] || stop "$SCRATCH does not exist. Ask the cluster admins for a scratch folder."
(cd "$KIT" && sha256sum -c SHA256SUMS) || stop "a kit file is damaged or was edited. Ask for the zip again."

COMMIT="$(tr -d '[:space:]' < "$KIT/COMMIT")"
mkdir -p "$LOGS" "$RUN"
git clone -q "$KIT/repo.bundle" "$RUN/repo"
git -C "$RUN/repo" checkout -q --detach "$COMMIT"
[ "$(git -C "$RUN/repo" rev-parse HEAD)" = "$COMMIT" ] || stop "the unpacked code is not commit $COMMIT"
say "Code ready: commit $COMMIT"
say "Log folder: $LOGS"

# Reuse the project environment if it is complete; otherwise build a separate one on /scratch.
DEP=()
if [ -f "$HOME/envs/triage/READY" ]; then
  ENV_DIR="$HOME/envs/triage"
  say "Using the existing environment $ENV_DIR"
else
  ENV_DIR="$SCRATCH/triage/envtest/handoff"
  if [ -f "$ENV_DIR/READY" ]; then
    say "Using the environment built earlier: $ENV_DIR"
  else
    say "Fetching packages (about 185 MB, a few minutes)..."
    bash "$RUN/repo/env/fetch_wheels.sh" > "$LOGS/fetch_wheels.log" 2>&1 \
      || stop "package download failed. Send back $LOGS/fetch_wheels.log"
    ENV_JOB="$(sbatch --parsable --output="$LOGS/env-%j.log" \
      --export="ALL,REPO=$RUN/repo,ENV_DIR=$ENV_DIR" "$KIT/env_job.sh")"
    ENV_JOB="${ENV_JOB%%;*}"
    DEP=(--dependency="afterok:$ENV_JOB" --kill-on-invalid-dep=yes)
    say "Environment job submitted: $ENV_JOB"
  fi
fi

TEST_JOB="$(sbatch --parsable --output="$LOGS/tests-%j.log" ${DEP[@]+"${DEP[@]}"} \
  --export="ALL,REPO=$RUN/repo,ENV_DIR=$ENV_DIR,LOGS=$LOGS,COMMIT=$COMMIT,TRIAGE_SCRATCH=$SCRATCH" "$KIT/tests_job.sh")"
TEST_JOB="${TEST_JOB%%;*}"
printf '%s\n' "commit=$COMMIT" "env_job=${ENV_JOB:-none}" "test_job=$TEST_JOB" "env_dir=$ENV_DIR" "run_dir=$RUN" > "$LOGS/submitted.txt"

say "Test job submitted: $TEST_JOB"
say ""
say "Check progress:   squeue -u \$USER"
say "When it is gone:  bash $KIT/collect.sh $LOGS"
