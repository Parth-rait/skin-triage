#!/bin/bash
# PAD-UFES-20 zip fetch (CC BY 4.0), network fetch only. Login node, low priority, per
# registry/decisions/2026-12-20-03. Fetch -> sha256 in the same step -> atomic mv. No unzip, no zip test
# here; those run in slurm/verify_raw.sh (CPU Slurm job).
#
# Source: Mendeley Data public API "Download All" route for DOI 10.17632/zr7vgbcyr2 version 1. It redirects
# to Mendeley's S3 zip, which has no login or challenge. The public-files/.../file_downloaded URLs are behind a
# Cloudflare bot challenge and are NOT used here.
#
# Output: /scratch/$USER/triage/raw/padufes20/zr7vgbcyr2-1.zip
#
# Run from the login node in the background:
#   cd "$HOME/skin-triage-run/<branch>"   (the repo clone on the cluster)
#   setsid nohup bash slurm/fetch_padufes20.sh > logs/fetch_padufes20.log 2>&1 < /dev/null &

set -u

URL="https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1"
EXPECTED_BYTES=3593344681
DIR="/scratch/${USER}/triage/raw/padufes20"
DEST="${DIR}/zr7vgbcyr2-1.zip"
PART="${DEST}.part"
SUMS="${DIR}/SHA256SUMS.txt"

PREFIX=(nice -n 19)
if command -v ionice >/dev/null 2>&1; then PREFIX=(nice -n 19 ionice -c3); fi

mkdir -p "${DIR}" || exit 2
# No touch of ${SUMS}: an empty SHA256SUMS.txt was left behind by an earlier run (review-data-staging, note c).
# The line is appended only when a new archive is fetched.

if [[ -e "${DEST}" ]]; then
  if [[ "$(stat -c %s "${DEST}")" == "${EXPECTED_BYTES}" ]]; then
    echo "SKIP complete ${DEST} (size ${EXPECTED_BYTES})"
    exit 0
  fi
  echo "ERROR existing ${DEST} has the wrong size; left untouched" >&2
  exit 1
fi

ok=0
for try in $(seq 1 40); do
  if "${PREFIX[@]}" curl -fL -C - --retry 3 --retry-delay 10 --retry-all-errors -sS -o "${PART}" "${URL}"; then
    ok=1
    break
  fi
  echo "curl failed try=${try}; retrying (partial kept for resume)"
  sleep 20
done
if [[ ${ok} -ne 1 ]]; then
  echo "ERROR download failed after retries" >&2
  exit 1
fi

if [[ "$(stat -c %s "${PART}")" != "${EXPECTED_BYTES}" ]]; then
  echo "ERROR size mismatch: got $(stat -c %s "${PART}"), expected ${EXPECTED_BYTES}; partial kept" >&2
  exit 1
fi

SHA=$("${PREFIX[@]}" sha256sum "${PART}" | cut -d' ' -f1)
mv -n "${PART}" "${DEST}" || { echo "ERROR could not move into place" >&2; exit 1; }
echo "${SHA}  padufes20/zr7vgbcyr2-1.zip" >> "${SUMS}"
echo "OK ${DEST} sha256 ${SHA}"
