#!/bin/bash
# Raw-data staging for the skin-cancer triage project (public datasets).
#
# NETWORK FETCH ONLY. Per registry/decisions/2026-12-20-03, this runs on the Plaksha LOGIN node,
# because compute nodes cannot resolve external hosts (job 23051). It does: fetch -> sha256 (and MD5 where
# S3 gives a single-part ETag) in the same fetch step -> atomic mv. It does not unzip, zip-test or re-hash
# files that are already complete. Those checks run in slurm/verify_raw.sh (a CPU Slurm job).
#
# Writes to /scratch/$USER/triage/raw/<dataset>/. Archives stay zipped; nothing is extracted.
# Partial files are "<name>.part" and resume with curl -C -. A final name appears only after
# size (and MD5 where available) is verified, via an atomic mv. Existing final files are never
# deleted or overwritten; a size mismatch on a final file is reported, not fixed.
#
# Run from the login node in the background, at low priority:
#   cd "$HOME/skin-triage-run/data"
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

# rel_path | url | expected_bytes | expected_md5 ("-" if the server gives none)
# Sizes from HEAD on 20 Dec 2026. MD5 comes from the S3 ETag only for single-part objects
# (32 hex characters); multipart ETags (containing "-") are not used.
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

fetch_one() {  # rel url size md5
  local rel="$1" url="$2" size="$3" md5="$4"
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
  if [[ "${md5}" != "-" ]] && [[ "$(md5_of "${part}")" != "${md5}" ]]; then
    log "ERROR md5 mismatch for ${rel}; partial kept, not promoted"
    FAILED=1
    return 1
  fi

  local sha
  sha=$(sha256sum "${part}" | cut -d' ' -f1)
  mv -n "${part}" "${dest}" || { log "ERROR could not move ${rel} into place"; FAILED=1; return 1; }
  echo "${sha}  ${rel}" >> "${RAW_ROOT}/SHA256SUMS.txt"
  log "OK ${rel} sha256 ${sha}"
}

# ISIC Archive API v2: page through one collection into JSON pages. The API caps pages at 100
# items whatever limit is asked for. Each page is written as .part and renamed only after it
# parses as JSON. Existing pages are not re-read, except to follow their "next" link.
fetch_isic_api() {  # collection_id expected_count
  local cid="$1" expected="$2"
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
  log "OK isic_api/collection_${cid}: ${total} images in ${page} pages (checksum: slurm/verify_raw.sh)"
}

log "START host=$(hostname) user=${USER} raw_root=${RAW_ROOT} prefix=${PREFIX[*]}"

while IFS='|' read -r rel url size md5; do
  [[ -z "${rel}" ]] && continue
  fetch_one "${rel}" "${url}" "${size}" "${md5}"
done <<< "${MANIFEST}"

fetch_isic_api 65 25331
fetch_isic_api 425 10480

log "END failed=${FAILED}"
exit ${FAILED}
