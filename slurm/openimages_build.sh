#!/bin/bash
# Task 11 T11.3 photo set: 100 CC-BY 2.0 Open Images V7 validation photos with no person or skin label.
# Runs on the login node with curl, gawk, sort, shuf, md5sum, sha256sum, xxd, base64 only (no Python).
# Integrity rule (R11 cycle 1 finding 8): the S3 ETag of a single-part object (no "-") must equal the MD5 of the
# downloaded bytes. A missing, multipart or mismatched ETag is a failure. The list's OriginalMD5 (base64 of the binary
# MD5) is compared too, but only as a count; it does not decide a draw.
# Stop rules: abort (exit 5) after MAX_CONSEC consecutive failures; stop after MAX_DRAWS total draws (exit 4 if short).
# Each image is one GET (curl -D saves its headers, so the ETag belongs to the bytes kept). --max-time 120 s per
# attempt is an engineering limit, not a data threshold.
set -euo pipefail

D=/scratch/$USER/triage/raw/openimages_nonskin
M=$D/meta
IMG=$D/images
SEED=20261221
LICENCE="https://creativecommons.org/licenses/by/2.0/"
N_WANT=100
MAX_CONSEC=50
MAX_DRAWS=1000
cd "$M"

# 1. Plain copies (CRLF removed) of the metadata; the originals stay untouched.
tr -d '\r' < validation-images-with-rotation.csv > images.csv
tr -d '\r' < oidv7-val-annotations-human-imagelabels.csv > labels.csv
tr -d '\r' < oidv7-class-descriptions.csv > class.csv

# 2. Exclusion label names -> MIDs. All 23 must be found.
cat > excl_names.txt <<'EOF'
Person
Man
Woman
Boy
Girl
Child
Human face
Human head
Human body
Human hand
Human arm
Human leg
Human foot
Human ear
Human nose
Human mouth
Human eye
Human hair
Beard
Moustache
Skin
Tattoo
Baby
EOF
gawk -F, 'NR==FNR{want[$0]=1; next} ($2 in want){print $1","$2}' excl_names.txt class.csv | sort -u > excl_mids.csv
NFOUND=$(wc -l < excl_mids.csv)
if [ "$NFOUND" -ne 23 ]; then echo "ERROR: found $NFOUND of 23 exclusion label names" >&2; cat excl_mids.csv >&2; exit 3; fi

# 3. Images with a positive (Confidence 1) human-verified exclusion label.
gawk -F, 'NR==FNR{mid[$1]=1; next} FNR>1 && ($3 in mid) && ($4+0==1){print $1}' excl_mids.csv labels.csv | sort -u > excluded_ids.txt

# 4. Candidates: exact licence match. Fields: ID, OriginalURL, License, Author, AuthorProfileURL, Title, OriginalMD5.
gawk -v FPAT='([^,]*)|("[^"]*")' -v LIC="$LICENCE" '
  function uq(s) { gsub(/^"|"$/, "", s); return s }
  FNR == 1 { next }
  { if (uq($5) == LIC && uq($3) != "")
      print uq($1) "\t" uq($3) "\t" uq($5) "\t" uq($7) "\t" uq($6) "\t" uq($8) "\t" uq($10) }' images.csv | sort -u > licence_candidates.tsv
awk -F'\t' 'NR==FNR{ex[$1]=1; next} !($1 in ex)' excluded_ids.txt licence_candidates.tsv > eligible.tsv

# 5. Fixed-seed shuffle; draw in that order until 100 downloads pass the ETag check (at most MAX_DRAWS draws).
shuf --random-source=<(yes "$SEED") eligible.tsv > shuffled.tsv
mkdir -p "$IMG"
: > draws.log
q() { printf '"%s"' "${1//\"/\"\"}"; }
echo "ImageID,file,sha256,License,Author,AuthorProfileURL,Title,OriginalURL" > MANIFEST.csv
n=0; tried=0; md5_missing=0; md5_checked=0; md5_agree=0; dl_fails=0
etag_missing=0; etag_multipart=0; etag_mismatch=0; consec=0
fail_draw() {
  # $1 = log line, $2 = partial file to remove
  echo "$1" >> draws.log
  rm -f "$2"
  consec=$((consec + 1))
  if [ "$consec" -ge "$MAX_CONSEC" ]; then
    echo "ABORT: $consec consecutive failures after $tried draws (kept $n)" >&2
    exit 5
  fi
}
while IFS=$'\t' read -r id url lic author prof title md5; do
  [ "$n" -ge "$N_WANT" ] && break
  [ "$tried" -ge "$MAX_DRAWS" ] && break
  tried=$((tried + 1))
  out="$IMG/$id.jpg"
  src="https://s3.amazonaws.com/open-images-dataset/validation/$id.jpg"
  hdr="$out.hdr"
  # One GET both fetches the bytes and saves their response headers (-D). --max-time bounds each attempt.
  if ! curl -fsSL --retry 2 --max-time 120 -D "$hdr" -o "$out.part" "$src"; then
    rm -f "$hdr"
    dl_fails=$((dl_fails + 1))
    fail_draw "DOWNLOAD_FAIL $id" "$out.part"
    continue
  fi
  # Integrity (R11 cycle 1 finding 8): the S3 ETag of a single-part object is the MD5 of its bytes.
  # A missing ETag, a multipart ETag (contains "-") or a mismatch is a failure, and the file is discarded.
  # The ETag is taken from the final response block of this GET (R11 cycle 2 F4): an HTTP/ line resets it.
  etag=$(tr -d '\r"' < "$hdr" | awk 'tolower($1) ~ /^http\// { e = "" } tolower($1) == "etag:" { e = $2 } END { print e }') || etag=""
  rm -f "$hdr"
  fsum=$(md5sum "$out.part" | cut -d' ' -f1)
  if [ -z "$etag" ]; then
    etag_missing=$((etag_missing + 1))
    fail_draw "ETAG_MISSING $id" "$out.part"
    continue
  elif [[ "$etag" == *-* ]]; then
    etag_multipart=$((etag_multipart + 1))
    fail_draw "ETAG_MULTIPART $id" "$out.part"
    continue
  elif [ "$etag" != "$fsum" ]; then
    etag_mismatch=$((etag_mismatch + 1))
    fail_draw "ETAG_MISMATCH $id" "$out.part"
    continue
  fi
  # OriginalMD5 agreement is reported as a count only; it does not decide the draw.
  if [ -n "$md5" ]; then
    md5_checked=$((md5_checked + 1))
    got=$(printf '%s' "$fsum" | xxd -r -p | base64 -w0)
    if [ "$got" = "$md5" ]; then md5_agree=$((md5_agree + 1)); fi
  else
    md5_missing=$((md5_missing + 1))
  fi
  mv "$out.part" "$out"
  sha=$(sha256sum "$out" | cut -d' ' -f1)
  echo "OK $id" >> draws.log
  printf '%s,%s.jpg,%s,%s,%s,%s,%s,%s\n' "$id" "$id" "$sha" \
    "$(q "$lic")" "$(q "$author")" "$(q "$prof")" "$(q "$title")" "$(q "$url")" >> MANIFEST.csv
  n=$((n + 1))
  consec=0
done < shuffled.tsv

if [ "$n" -ne "$N_WANT" ]; then echo "ERROR: only $n of $N_WANT downloaded after $tried draws" >&2; exit 4; fi

# 6. Counts and README.
sha_of() { sha256sum "$1" | cut -d' ' -f1; }
rows=$(($(wc -l < images.csv) - 1))
cand=$(wc -l < licence_candidates.tsv)
excl_in_cand=$(awk -F'\t' 'NR==FNR{ex[$1]=1; next} ($1 in ex)' excluded_ids.txt licence_candidates.tsv | wc -l)
elig=$(wc -l < eligible.tsv)
ids_img=$(awk -F, 'NR>1{print $1}' images.csv | sort -u | wc -l)
ids_lab=$(awk -F, 'NR>1{print $1}' labels.csv | sort -u | wc -l)
ids_both=$(comm -12 <(awk -F, 'NR>1{print $1}' images.csv | sort -u) <(awk -F, 'NR>1{print $1}' labels.csv | sort -u) | wc -l)
cat > README.md <<EOF
# Open Images V7 validation: 100 everyday non-skin photos (Task 11, T11.3)

Not in git. Raw images and metadata live under /scratch on the cluster only.

## Sources (fetched on the login node, $(date -I))
- Image list with licences and authors: https://storage.googleapis.com/openimages/2018_04/validation/validation-images-with-rotation.csv
  sha256 $(sha_of "$M/validation-images-with-rotation.csv")
  Note: the V7 image list URL (.../v7/oidv7-val-images-with-rotation.csv) returned HTTP 403, so the 2018_04 list was used. It has $ids_img unique validation IDs.
- Human-verified image-level labels (validation): https://storage.googleapis.com/openimages/v7/oidv7-val-annotations-human-imagelabels.csv
  sha256 $(sha_of "$M/oidv7-val-annotations-human-imagelabels.csv"), $ids_lab unique IDs. $ids_both IDs are in both files.
- Class descriptions (names to MIDs): https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv
  sha256 $(sha_of "$M/oidv7-class-descriptions.csv")
- Images: https://s3.amazonaws.com/open-images-dataset/validation/<ImageID>.jpg (CVDF mirror). Each file must pass the ETag check: a single-part S3 ETag equal to the MD5 of the bytes. Its sha256 goes in MANIFEST.csv.

## Filters
1. License is exactly $LICENCE
2. Exclude any image with a positive (Confidence 1) human-verified label for: Person, Man, Woman, Boy, Girl, Child, Human face, Human head, Human body, Human hand, Human arm, Human leg, Human foot, Human ear, Human nose, Human mouth, Human eye, Human hair, Beard, Moustache, Skin, Tattoo, Baby. Deviation: the V7 vocabulary has no Human beard class, so the same concept Beard (/m/015h_t) and Moustache (facial hair) are used. The 23 MIDs are in excl_mids.csv (all 23 found). Excluded IDs: excluded_ids.txt.
3. Random draw: sort the eligible IDs, then shuf --random-source=<(yes $SEED). Draw in that order until $N_WANT files pass. Stop after $MAX_CONSEC consecutive failures or $MAX_DRAWS draws.

## Counts
- Image list rows: $rows
- Licence-exact candidates: $cand
- Of these, excluded by the person or skin labels: $excl_in_cand
- Eligible: $elig
- Draws tried: $tried. Download failures: $dl_fails. ETag failures: missing $etag_missing, multipart $etag_multipart, mismatch $etag_mismatch.
- OriginalMD5 agreement (count only, not a gate): $md5_agree of $md5_checked checked. Files with no OriginalMD5 in the list: $md5_missing.
- Downloaded and kept: $n

## Files
- MANIFEST.csv: attribution per image (ImageID, file, sha256, License, Author, AuthorProfileURL, Title, OriginalURL)
- draws.log: every draw in order (OK, DOWNLOAD_FAIL, ETAG_MISSING, ETAG_MULTIPART, ETAG_MISMATCH)
- excluded_ids.txt, eligible.tsv, shuffled.tsv, excl_mids.csv
- images/: the kept JPEGs
EOF
echo "BUILD_OK kept=$n tried=$tried kept=$n dl_fails=$dl_fails etag_missing=$etag_missing etag_multipart=$etag_multipart etag_mismatch=$etag_mismatch md5_agree=$md5_agree md5_checked=$md5_checked eligible=$elig candidates=$cand excluded_in_candidates=$excl_in_cand rows=$rows"
