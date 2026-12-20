# Data access register (raw staging)

Checked on 20 December 2026 by the data-engineer agent. Raw files live only on the Plaksha cluster at
`/scratch/parth.rait.pg26/triage/raw/` (not backed up, purged without warning). Archives stay zipped.
Checksums are in `registry/checksums/raw_archives.sha256`. No image or image-derived data is in git.

Status key: `have` (downloaded, size and checksum recorded), `needs_human` (a person must act),
`refused` (not done on purpose), `pending` (queued or unverified).

**Outside services:** no image may go to any outside service, for any dataset.

## Summary

| Dataset | Status | Files on cluster | Size on disk |
|---|---|---|---|
| ISIC 2019 training | have | 3 files | about 9.8 GB |
| ISIC Archive metadata, collection 65 (ISIC 2019) | have | 254 JSON pages | small |
| MILK10k training and test | have | 6 files | about 0.36 GB |
| ISIC Archive metadata, collection 425 (MILK10k) | have | 105 JSON pages | small |
| Fitzpatrick17k labels (original) | have | 1 CSV | 4 MB |
| Fitzpatrick17k-C labels | have | 1 CSV | 4 MB |
| PAD-UFES-20 | have | 1 zip (3 nested image zips with 2,298 PNGs, plus metadata.csv) | about 3.6 GB |
| Fitzpatrick17k-C images | needs_human | none | none |
| DDI | needs_human | none | none |
| MIDAS | needs_human | none | none |
| PanDerm-Base weights | needs_human (optional) | none | none |
| Fitzpatrick17k original images | refused (not scraped) | none | none |

Total on disk: about 13.1 GB (9.5 GB for ISIC, MILK10k and Fitzpatrick17k, plus 3.6 GB for PAD-UFES-20).

## Public datasets

| Dataset | Status | Source URL (verified) | Licence | Size (bytes) | sha256 | Outside services? |
|---|---|---|---|---|---|---|
| ISIC 2019 training images | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Input.zip | CC-BY-NC (challenge page); per-image licence in the Archive | 9,771,618,190 | `5075020b…886df1` | No |
| ISIC 2019 ground truth | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_GroundTruth.csv | CC-BY-NC | 1,291,479 | `aa88e963…cdcd` | No |
| ISIC 2019 metadata | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Metadata.csv | CC-BY-NC | 1,214,351 | `d93994a8…9316` | No |
| ISIC Archive, collection 65 (diagnosis_3) | have | https://api.isic-archive.com/api/v2/images/search/?collections=65 (JSON, 100 per page) | per image (`copyright_license`) | 254 pages, 25,331 images | concat `d55c5ca4e9790de59237d6b1684764391cc88ca8a9577acc14a71b80cd95ffcb` | No |
| MILK10k training images | have | https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Input.zip | CC-BY-NC | 329,178,994 | `f4e0a864…cb29` | No |
| MILK10k training metadata | have | …/milk10k/MILK10k_Training_Metadata.csv | CC-BY-NC | 2,419,289 | `081c88f274fe560c679b507f4400cc329edd3e28a53437048092fd860dc1cf1c` | No |
| MILK10k training supplement | have | …/milk10k/MILK10k_Training_Supplement.csv | CC-BY-NC | 561,469 | `14d12d1b8c13d48e0068d70cfaed884b28691394019fb00339c41063bc749b5e` | No |
| MILK10k training ground truth | have | …/milk10k/MILK10k_Training_GroundTruth.csv | CC-BY-NC | 293,506 | `82059a9351efbbc74ac028ab221c17a4838dd4ba8cbbaaf79f51ce3a435ea29c` | No |
| MILK10k test images | have | …/milk10k/MILK10k_Test_Input.zip | CC-BY-NC | 30,593,019 | `eeaf12f3…b895` | No |
| MILK10k test metadata | have | …/milk10k/MILK10k_Test_Metadata.csv | CC-BY-NC | 221,979 | `a5c5ab90…1a29` | No |
| ISIC Archive, collection 425 (MILK10k) | have | https://api.isic-archive.com/api/v2/images/search/?collections=425 (JSON) | per image | 105 pages, 10,480 images | concat `bd2b414c…679d8` | No |
| Fitzpatrick17k labels | have | https://raw.githubusercontent.com/mattgroh/fitzpatrick17k/master/fitzpatrick17k.csv | MIT (repo licence) | 4,104,341 | `851dfaab…4a1cd` | No |
| Fitzpatrick17k-C labels | have | https://zenodo.org/records/12739457 (file Fitzpatrick17k-C.csv; Zenodo md5 matched) | CC BY 4.0 | 4,304,252 | `bfc28411…d219` | No |
| PAD-UFES-20 (images and metadata) | have | https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1 (redirects to Mendeley's S3 zip; the "Download All" route) | CC BY 4.0 | 3,593,344,681 (zip) | zip `e8c7e17b…e933c`; metadata.csv `14d14523…9527` | No |

The MILK10k metadata, supplement and ground truth files are single-part in S3, so their S3 ETag (MD5) was checked
during download. The sha256 values above are the full values from the checksum file.

Notes:
- The old `isic-challenge-data.s3.amazonaws.com/2019/…` links now return a "Moved" page, so the canonical
  `isic-archive.s3.amazonaws.com/challenges/2019/…` links were used.
- The ISIC Archive API has no CSV export in its public OpenAPI schema (the only paths are
  `/collections/`, `/images/`, `/images/search/`, `/lesions/`). diagnosis_3 is read from each JSON page at
  `metadata.clinical.diagnosis_3`. Task 7 builds the CSV. The API caps pages at 100 items.
- The ISIC 2019 Input zip and the MILK10k Input zip are multipart in S3, so no MD5 is available. Their
  sizes were checked, sha256 is recorded, and a full zip CRC test passed (job 23096). The MILK10k training zip
  has 15,724 entries but only 10,480 .jpg/.jpeg names. The other 5,244 entries were not checked; Task 7 must list them.
- The collection 65 "concat" checksum covers the JSON pages as fetched on 20 December. The archive can change,
  so re-fetching later may give different bytes.

## Datasets that need a person (or are not fetched)

### PAD-UFES-20 — `have` (fetched 20 Dec via the Mendeley public API)
- Record: https://data.mendeley.com/datasets/zr7vgbcyr2/1 (DOI 10.17632/zr7vgbcyr2.1)
- Licence: CC BY 4.0 (from the Mendeley page). Attribution: Pacheco et al., Data in Brief 2020.
- Downloaded: `https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1`, which redirects to Mendeley's
  S3 zip. It is one 3,593,344,681-byte zip holding `images/imgs_part_1..3.zip` (911 + 659 + 728 = 2,298 PNGs,
  all nested zips pass the test) and `metadata.csv`. The inner metadata.csv sha256 equals the API value.
- Path: `/scratch/parth.rait.pg26/triage/raw/padufes20/zr7vgbcyr2-1.zip`. Zip test and counts: job 23118 (outer) and job 23120 (nested), both COMPLETED exit 0.
- Not used: the `public-files/.../file_downloaded` URLs returned a Cloudflare bot-challenge page ("Just a moment..."),
  so those were not used and no challenge was bypassed.
- Still open: the zip is not extracted (Task 7's job). The nested zips were tested in memory only.

### DDI (Diverse Dermatology Images) — `needs_human`
- Portal: https://stanfordaimi.azurewebsites.net/datasets/ (dataset ID 35866158-8196-48d8-87bf-50dca81df965),
  project page https://ddi-dataset.github.io/ and https://aimi.stanford.edu/datasets/ddi-diverse-dermatology-images.
- Terms: "Stanford University School of Medicine Diverse Dermatology Images Dataset Research Use Agreement".
  Non-commercial research only. Do not share or redistribute the download link. Do not attempt re-identification.
  Terms are governed by California law. The agreement also says the data is not for patient care.
- Size: 656 images, 570 patients. No file size is listed. Contact: roxanad@stanford.edu.
- Steps (you do these yourself; the agent does not register or accept the agreement):
  1. Open the portal dataset page above and sign in or register.
  2. Read the Research Use Agreement and accept it yourself, only if you agree to its terms.
  3. When it asks for the purpose, state: "non-commercial academic research, Plaksha University, skin-cancer triage calibration study".
  4. Download the archive to your Mac.
  5. Create the cluster folder as mode 700: `mkdir -p /scratch/parth.rait.pg26/triage/raw/ddi && chmod 700 /scratch/parth.rait.pg26/triage/raw/ddi`.
  6. Upload the archive into that folder with the MCP upload tool.
  7. Never place DDI files or DDI-derived rows in git. DDI is test-only.

### MIDAS (Multimodal Image Dataset for AI-based Skin Cancer) — `needs_human`
- Record: https://aimi.stanford.edu/datasets/mra-midas-Multimodal-Image-Dataset-for-AI-based-Skin-Cancer
  (the page has a "Download here" option, which goes to Redivis at https://stanford.redivis.com/AIMI).
- Terms: not verified (the Redivis access requirements). The AIMI page says non-commercial use only.
- Size: not verified. The paper reports 796 patients (734 Stanford, 62 Cleveland Clinic).
- Steps:
  1. Open the record above and select "Download here".
  2. Sign in or register on Redivis and read the access requirements yourself. Accept the terms only if you agree.
  3. Use the same research purpose wording as for DDI.
  4. Download the data, then do the same as DDI: mode 700 folder `/scratch/parth.rait.pg26/triage/raw/midas/`,
     upload, and never put MIDAS-derived rows in git.

### Fitzpatrick17k-C images — `needs_human`
- The labels are downloaded (see above). The **images** come from the original atlas sites (DermaAmin, Atlas
  Dermatologico), listed in the Fitzpatrick17k repository. Many original links are broken.
- Ask the authors (Kumar Abhishek, Aditi Jain, Ghassan Hamarneh; project page https://derm.cs.sfu.ca/critique)
  for the image set, and say the purpose is non-commercial academic research.
- Note: the 11,394-image count is from an aggregator and is unverified. Task 7 should count the CSV rows.
- Note: the derm.cs.sfu.ca page does not host the -C files. The Zenodo record does.

### PanDerm-Base weights — `needs_human` (optional)
- Link (from https://github.com/SiyuanYan1/PanDerm): https://drive.google.com/file/d/17J4MjsZu3gdBP6xAQi_NMDVvH65a00HB/view?usp=sharing
  (the link resolves; its file size is not verified).
- Licence: CC-BY-NC-ND 4.0. Academic non-commercial research only. Never in the web app. Do not share or modify the weights.
- The Hugging Face link in that README is for DermLIP_PanDerm, a different model.
- Not downloaded. It was not in this download set, and Task 1 lists it as a person-only step.

### Fitzpatrick17k original images — `refused`
- Not scraped from third-party atlas websites, per the instruction. The option is to obtain them from the
  original sources (see the Fitzpatrick17k-C item above).

## Cluster-side job record (20 December)

| Item | Job or PID | Result |
|---|---|---|
| Compute-node internet check | Slurm job 23051 (cn02, rtx, no GPU, 3 min) | **FAIL**: DNS does not resolve external hosts on compute nodes |
| Raw download (first run) | PID 1420999 on master1 (login node), nohup | Stopped by hand while paging (see note), then resumed |
| Raw download (second run) | PID 1539094 on master1, nohup, log `…/raw/download.log` | `END failed=0` |
| Zip test (ISIC 2019 input, MILK10k input and test) | Slurm job 23096 (rtx, CPU, 2 cores, 4 GB, 1 h) | COMPLETED, exit 0, 29 s. ZIP_TEST_OK for all three. JPEG counts: ISIC 2019 input 25,331; MILK10k training 10,480; MILK10k test 958 |
| PAD-UFES-20 zip download | login-node nohup script `~/skin-triage-run/data/pa_fetch.sh` (curl, nice 10) | Completed on the first try: 3,593,344,681 bytes |
| PAD-UFES-20 outer zip test and sha256 | Slurm job 23118 (rtx, CPU, 2 cores, 4 GB, 30 min) | COMPLETED, exit 0. ZIP_TEST_OK, 3 nested zips and 1 csv |
| PAD-UFES-20 nested zip test and counts | Slurm job 23120 (rtx, CPU, 2 cores, 12 GB, 45 min) | COMPLETED, exit 0. All testzip None; 2,298 PNGs; inner metadata.csv sha matches the API |

Note on the first run: I stopped PID 1420999 by hand while it was paging the ISIC API. I misread the 100-item page
cap as a loop bug; it was normal paging. The first run had also failed the MILK10k training input on an MD5 check
(the S3 ETag is multipart, so the check was wrong). Both are fixed in the repo script. The second run resumed from
the existing files, and no page or archive was lost.

Login-node downloads: the compute nodes cannot reach the internet, so `slurm/download_raw.sh` ran on the login
node with `nohup`. Downloads are the documented I/O exception.

## Re-running

Compute nodes have no internet, so run the script on the login node (idempotent: it skips complete files and
resumes partial ones):

```
cd ~/skin-triage-run/data && setsid nohup bash slurm/download_raw.sh > logs/download_raw.nohup.log 2>&1 < /dev/null &
```

The script's `#SBATCH` lines are for documentation only; it is not submitted as a job.
