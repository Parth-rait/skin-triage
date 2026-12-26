#!/usr/bin/env bash
# Run on the login node when the jobs have finished:  bash collect.sh ~/skin-triage-run/handoff-<time>
# Packs the logs into one file to send back. It holds test logs only: no images, data or model files.
set -euo pipefail
LOGS="${1:?give the log folder that start.sh printed}"
LOGS="$(cd "$LOGS" && pwd)"
case "$(basename "$LOGS")" in handoff-*) ;; *) echo "STOPPED: $LOGS is not a handoff-<time> folder" >&2; exit 1 ;; esac
JOBS=""
[ ! -f "$LOGS/submitted.txt" ] || JOBS="$(sed -n 's/^[a-z]*_job=\([0-9][0-9]*\)$/\1/p' "$LOGS/submitted.txt" | paste -sd, -)"
if [ -n "$JOBS" ] && command -v sacct >/dev/null; then
  sacct -j "$JOBS" --format=JobID,JobName%24,State,ExitCode,Elapsed,NodeList > "$LOGS/jobs.txt" 2>&1 || true
  cat "$LOGS/jobs.txt"
fi
if [ -f "$LOGS/summary.txt" ]; then cat "$LOGS/summary.txt"; else echo "No summary.txt: the test job has not started, or failed early."; fi
OUT="$LOGS.tar.gz"
tar -czf "$OUT" -C "$(dirname "$LOGS")" "$(basename "$LOGS")"
echo ""
echo "Send back this file: $OUT"
