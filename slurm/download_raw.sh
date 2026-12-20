#!/bin/bash
# Raw-data staging for the skin-cancer triage project (public datasets).
#
# NETWORK FETCH ONLY. Per registry/decisions/2026-12-20-03, this runs on the Plaksha LOGIN node,
# because compute nodes cannot resolve external hosts (job 23051). On the login node it does only:
# fetch -> size check -> sha256 of a newly fetched file -> atomic mv. Nothing else runs here.
# The md5 checks (S3 single-part ETags), the ISIC API JSON validation and counts, the zip tests and
# all re-hashing run in the Slurm CPU jobs: slurm/verify_raw.sh and the dataset build
# (python -m triage.data.download build, which checks every raw file against configs/datasets.yaml).
#
# Writes to /scratch/$USER/triage/raw/<dataset>/. Archives stay zipped; nothing is extracted.
# Partial files are "<name>.part" and resume with curl -C -. A final name appears only after
# the size is verified, via an atomic mv. Existing final files are never deleted or overwritten;
# a size mismatch on a final file is reported, not fixed.
#
# Run from the login node in the background, at low priority:
#   cd "$HOME/skin-triage-run/<branch>"
#   setsid nohup bash slurm/download_raw.sh > logs/download_raw.nohup.log 2>&1 < /dev/null &
# Re-running is safe: complete files are skipped by size only.
#
# The PAD-UFES-20 zip is fetched by slurm/fetch_padufes20.sh (same rules).

set -u

RAW_ROOT="/scratch/${USER}/triage/raw"
LOG="${RAW_ROOT}/download.log"
FAILED=0

# Low priority for every network and disk action in this script.
PREFIX=(nice -n 19)
if command -v ionice >/dev/null 2>&1; then PREFIX=(nice -n 19 ionice -c3); fi

mkdir -p "${RAW_ROOT}" || { echo "cannot create ${RAW_ROOT}" >&2; exit 2; }
touch "${LOG}"

log() { echo "$(date -Is) $*" | tee -a "${LOG}"; }

# rel_path | url | expected_bytes
# Sizes from HEAD on 20 Dec 2026. md5 values are kept in configs/datasets.yaml (checked in Slurm).
MANIFEST=$(cat <<'EOF'
isic2019/ISIC_2019_Training_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Input.zip|9771618190
isic2019/ISIC_2019_Training_GroundTruth.csv|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_GroundTruth.csv|1291479
isic2019/ISIC_2019_Training_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Metadata.csv|1214351
milk10k/MILK10k_Training_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Input.zip|329178994
milk10k/MILK10k_Training_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Metadata.csv|2419289
milk10k/MILK10k_Training_Supplement.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Supplement.csv|561469
milk10k/MILK10k_Training_GroundTruth.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_GroundTruth.csv|293506
milk10k/MILK10k_Test_Input.zip|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Test_Input.zip|30593019
milk10k/MILK10k_Test_Metadata.csv|https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Test_Metadata.csv|221979
fitzpatrick17k/fitzpatrick17k.csv|https://raw.githubusercontent.com/mattgroh/fitzpatrick17k/master/fitzpatrick17k.csv|4104341
fitzpatrick17k/Fitzpatrick17k-C.csv|https://zenodo.org/api/records/12739457/files/Fitzpatrick17k-C.csv/content|4304252
EOF
)

fetch_one() {  # rel url size
  local rel="$1" url="$2" size="$3"
  local dest="${RAW_ROOT}/${rel}" part="${RAW_ROOT}/${rel}.part"
  mkdir -p "$(dirname "${dest}")"

  # Complete final file: size check only. No hashing on reruns.
  if [[ -e "${dest}" ]]; then
    if [[ "$(stat -c %s "${dest}")" == "${size}" ]]; then
      log "SKIP complete ${rel} (size ${size})"
      return 0
    fi
    log "ERROR existing ${rel} has the wrong size; left untouched"
    FAILED=1
    return 1
  fi

  if [[ -e "${part}" ]] && [[ "$(stat -c %s "${part}")" == "${size}" ]]; then
    log "RESUME ${rel}: partial file already has full size"
  else
    log "GET ${rel} (${size} bytes) from ${url}"
    "${PREFIX[@]}" curl -fL -C - --retry 5 --retry-delay 15 --retry-all-errors -sS -o "${part}" "${url}"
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

  local sha
  sha=$(sha256sum "${part}" | cut -d' ' -f1)
  mv -n "${part}" "${dest}" || { log "ERROR could not move ${rel} into place"; FAILED=1; return 1; }
  echo "${sha}  ${rel}" >> "${RAW_ROOT}/SHA256SUMS.txt"
  log "OK ${rel} sha256 ${sha}"
}

# ISIC Archive API v2: page through one collection into JSON pages, following the "next" link.
# The login node does not parse JSON. Reading the next-page URL with grep is part of the network
# fetch (decision 2026-12-20-03, review-07 F11): it computes nothing and parses no data. The URL has
# no quotes inside it, so one plain text match finds it. Pages are written as .part and renamed
# when curl succeeds. The page count, JSON validity and image count are checked in Slurm.
fetch_isic_api() {  # collection_id
  local cid="$1"
  local outdir="${RAW_ROOT}/isic_api/collection_${cid}"
  mkdir -p "${outdir}"
  local url="https://api.isic-archive.com/api/v2/images/search/?collections=${cid}&limit=100"
  local page=0 file part next
  while [[ -n "${url}" ]]; do
    file=$(printf "%s/page_%04d.json" "${outdir}" "${page}")
    part="${file}.part"
    if [[ ! -e "${file}" ]]; then
      log "GET ISIC API collection ${cid} page ${page}"
      if ! "${PREFIX[@]}" curl -fsS --retry 5 --retry-delay 15 --retry-all-errors -m 300 -o "${part}" "${url}"; then
        log "ERROR ISIC API page ${page} for collection ${cid}; rerun to resume"
        FAILED=1
        return 1
      fi
      mv -n "${part}" "${file}"
    fi
    next=$(grep -o '"next": *"[^"]*"' "${file}" | head -n 1 | sed 's/^"next": *"//; s/"$//')
    url="${next}"
    page=$((page + 1))
  done
  log "OK isic_api/collection_${cid}: ${page} pages fetched (count and JSON checks: Slurm build)"
}

log "START host=$(hostname) user=${USER} raw_root=${RAW_ROOT} prefix=${PREFIX[*]}"

while IFS='|' read -r rel url size; do
  [[ -z "${rel}" ]] && continue
  fetch_one "${rel}" "${url}" "${size}"
done <<< "${MANIFEST}"

fetch_isic_api 65
fetch_isic_api 425

log "END failed=${FAILED}"
exit ${FAILED}
