#!/bin/bash
# Raw-data staging for the skin-cancer triage project.
#
# Downloads PUBLIC archives and CSVs into /scratch/$USER/triage/raw/<dataset>/.
# Archives stay zipped (no extraction here; extraction is Task 7's job).
# Also pages the ISIC Archive API (collections 65 and 425) into JSON pages
# so that diagnosis_3 can be read without the challenge files' merged labels.
#
# Resumable: partial files are "<name>.part"; curl resumes them with -C -.
# A final name appears only after its size (and md5 where the server gives
# one) is verified, via an atomic mv. Existing final files are never deleted
# or overwritten; a size mismatch on a final file is reported, not fixed.
#
# Run as a Slurm job (compute node, if it has internet):
#   sbatch slurm/download_raw.sh          (from ~/skin-triage-run/data)
# OR, if compute nodes have NO internet (see logs of the net-check job), run on
# the LOGIN node in the background (downloads are the documented I/O exception):
#   nohup bash slurm/download_raw.sh > ~/skin-triage-run/data/logs/download_raw.nohup.log 2>&1 &
#
#SBATCH --job-name=download_raw
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=06:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err

set -u

RAW_ROOT="/scratch/${USER}/triage/raw"
LOG="${RAW_ROOT}/download.log"
SUMS="${RAW_ROOT}/SHA256SUMS.txt"
FAILED=0

mkdir -p "${RAW_ROOT}" || { echo "cannot create ${RAW_ROOT}" >&2; exit 2; }
touch "${LOG}" "${SUMS}"

log() { echo "$(date -Is) $*" | tee -a "${LOG}"; }

# rel_path | url | expected_bytes | expected_md5 ("-" if the server gives none)
# Sizes from HEAD on 20 Dec 2026. MD5 is taken from the S3 ETag where the object
# is a single part (32 hex characters); multipart ETags (contain "-") are not used.
MANIFEST=$(cat <<'EOF'
isic2019/ISIC_2019_Training_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Input.zip|9771618190|-
isic2019/ISIC_2019_Training_GroundTruth.csv|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_GroundTruth.csv|1291479|2c02bdcc6e7f36d355f4f86b210595ae
isic2019/ISIC_2019_Training_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Metadata.csv|1214351|8ca5fdef200ffd8579f48c823b504f7e
milk10k/MILK10k_Training_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Input.zip|329178994|-
milk10k/MILK10k_Training_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Metadata.csv|2419289|b8f5107b310fe72d713e7317c7fac885
milk10k/MILK10k_Training_Supplement.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Supplement.csv|561469|435efa0f0bc2486ed6aede3901969c8e
milk10k/MILK10k_Training_GroundTruth.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_GroundTruth.csv|293506|95faf4083a504708bcab03eb61abbeb9
milk10k/MILK10k_Test_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Test_Input.zip|30593019|54f54602e88a31e543096291fcaa741a
milk10k/MILK10k_Test_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Test_Metadata.csv|221979|740de3a09ecad65c7d9284b251c2069f
fitzpatrick17k/fitzpatrick17k.csv|https://raw.githubusercontent.com/mattgroh/fitzpatrick17k/master/fitzpatrick17k.csv|4104341|-
fitzpatrick17k/Fitzpatrick17k-C.csv|https://zenodo.org/api/records/12739457/files/Fitzpatrick17k-C.csv/content|4304252|028e4fc67f64526b264a92d5b0e57909
EOF
)

md5_of() { md5sum "$1" | cut -d' ' -f1; }

record_sum() {  # $1 = final path, $2 = relative name
  local sha
  sha=$(sha256sum "$1" | cut -d' ' -f1)
  if ! grep -q "  $2\$" "${SUMS}"; then
    echo "${sha}  $2" >> "${SUMS}"
  fi
  log "SHA256 $2 $sha"
}

fetch_one() {  # rel url size md5
  local rel="$1" url="$2" size="$3" md5="$4"
  local dest="${RAW_ROOT}/${rel}" part="${RAW_ROOT}/${rel}.part"
  mkdir -p "$(dirname "${dest}")"

  if [[ -e "${dest}" ]]; then
    if [[ "$(stat -c %s "${dest}")" == "${size}" ]] && { [[ "${md5}" == "-" ]] || [[ "$(md5_of "${dest}")" == "${md5}" ]]; }; then
      log "SKIP complete ${rel}"
      record_sum "${dest}" "${rel}"
      return 0
    fi
    log "ERROR existing ${rel} does not match expected size/md5; left untouched"
    FAILED=1
    return 1
  fi

  if [[ -e "${part}" ]] && [[ "$(stat -c %s "${part}")" == "${size}" ]]; then
    log "RESUME ${rel}: partial file already has full size, verifying"
  else
    log "GET ${rel} (${size} bytes) from ${url}"
    curl -fL -C - --retry 5 --retry-delay 15 --retry-all-errors -sS -o "${part}" "${url}"
    local rc=$?
    if [[ ${rc} -ne 0 ]]; then
      log "ERROR curl exit ${rc} for ${rel}; partial kept for resume"
      FAILED=1
      return 1
    fi
  fi

  if [[ "$(stat -c %s "${part}")" != "${size}" ]]; then
    log "ERROR size mismatch for ${rel}: got $(stat -c %s "${part}"), expected ${size}; partial kept"
    FAILED=1
    return 1
  fi
  if [[ "${md5}" != "-" ]] && [[ "$(md5_of "${part}")" != "${md5}" ]]; then
    log "ERROR md5 mismatch for ${rel}; partial kept, not promoted"
    FAILED=1
    return 1
  fi

  if [[ "${rel}" == *.zip ]] && ! python3 -m zipfile -t "${part}" >/dev/null 2>&1; then
    log "ERROR zip integrity test failed for ${rel}; partial kept, not promoted"
    FAILED=1
    return 1
  fi

  mv -n "${part}" "${dest}" || { log "ERROR could not move ${rel} into place"; FAILED=1; return 1; }
  log "OK ${rel}"
  record_sum "${dest}" "${rel}"
}

# ISIC Archive API v2: page through images of one collection into JSON pages.
# Each page file is written as .part and renamed only after it parses as JSON.
fetch_isic_api() {  # collection_id expected_count
  local cid="$1" expected="$2"
  local outdir="${RAW_ROOT}/isic_api/collection_${cid}"
  mkdir -p "${outdir}"
  # The API caps page size at 100 items whatever limit is asked for.
  local url="https://api.isic-archive.com/api/v2/images/search/?collections=${cid}&limit=100"
  local page=0 file part next
  while [[ -n "${url}" ]]; do
    file=$(printf "%s/page_%04d.json" "${outdir}" "${page}")
    part="${file}.part"
    if [[ ! -e "${file}" ]]; then
      log "GET ISIC API collection ${cid} page ${page}"
      if ! curl -fsS --retry 5 --retry-delay 15 --retry-all-errors -m 300 -o "${part}" "${url}"; then
        log "ERROR ISIC API page ${page} for collection ${cid}; rerun to resume"
        FAILED=1
        return 1
      fi
      if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "${part}" 2>/dev/null; then
        log "ERROR ISIC API page ${page} for collection ${cid} is not valid JSON; partial kept"
        FAILED=1
        return 1
      fi
      mv -n "${part}" "${file}"
    fi
    next=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("next") or "")' "${file}")
    url="${next}"
    page=$((page + 1))
  done

  local total
  total=$(python3 - "${outdir}" <<'EOF'
import glob, json, sys
n = 0
for f in sorted(glob.glob(sys.argv[1] + "/page_*.json")):
    n += len(json.load(open(f))["results"])
print(n)
EOF
)
  if [[ "${total}" != "${expected}" ]]; then
    log "ERROR ISIC API collection ${cid}: ${total} images, expected ${expected}"
    FAILED=1
    return 1
  fi
  log "OK isic_api/collection_${cid}: ${total} images in ${page} pages"
  local sha
  sha=$(cat "${outdir}"/page_*.json | sha256sum | cut -d' ' -f1)
  if ! grep -q "  isic_api/collection_${cid}\$" "${SUMS}"; then
    echo "${sha}  isic_api/collection_${cid} (concatenated page_*.json, in page order)" >> "${SUMS}"
  fi
  log "SHA256 isic_api/collection_${cid} ${sha}"
}

log "START host=$(hostname) user=${USER} raw_root=${RAW_ROOT}"

if command -v module >/dev/null 2>&1; then
  module load python >/dev/null 2>&1 || true
fi

while IFS='|' read -r rel url size md5; do
  [[ -z "${rel}" ]] && continue
  fetch_one "${rel}" "${url}" "${size}" "${md5}"
done <<< "${MANIFEST}"

fetch_isic_api 65 25331
fetch_isic_api 425 10480

log "END failed=${FAILED}"
du -sh "${RAW_ROOT}" 2>/dev/null | tee -a "${LOG}"
exit ${FAILED}
