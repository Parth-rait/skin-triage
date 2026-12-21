# Data access register (raw staging)

Checked on 20 December 2026 by the data-engineer agent. Raw files live only on the Plaksha cluster at
`/scratch/$USER/triage/raw/` (not backed up, purged without warning). Archives stay zipped.
Checksums are in `registry/checksums/raw_archives.sha256`. Integrity was checked by the CPU job `slurm/verify_raw.sh`
(job 23130, VERIFY_STATUS PASS). No image or image-derived data is in git.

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
| DDI | have (staged 2026-12-21, test-only) | `/scratch/$USER/triage/raw/ddi/` (mode 700) | per-file sha256 list on the cluster; metadata `a26ee40c…7cdd2c` (re-saved copy) |
| MIDAS | needs_human | none | none |
| PanDerm-Base weights | have (2026-12-21) | `/scratch/$USER/triage/cache/panderm/` | `be1e0fb1…ac1ff1` |
| Fitzpatrick17k original images | refused (not scraped) | none | none |

Total on disk: 13,766,403,627 bytes (13.77 GB), as measured by the reviewer in job 23123.

## Public datasets

| Dataset | Status | Source URL (verified) | Licence | Size (bytes) | sha256 | Outside services? |
|---|---|---|---|---|---|---|
| ISIC 2019 training images | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Input.zip | Per image: 22,428 CC-BY-NC and 2,903 CC-0 (collection 65 JSON, job 23130). Challenge page: CC-BY-NC | 9,771,618,190 | `5075020b…886df1` | No |
| ISIC 2019 ground truth | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_GroundTruth.csv | CC-BY-NC (challenge page) | 1,291,479 | `aa88e963…cdcd` | No |
| ISIC 2019 metadata | have | https://isic-archive.s3.amazonaws.com/challenges/2019/ISIC_2019_Training_Metadata.csv | CC-BY-NC (challenge page) | 1,214,351 | `d93994a8…9316` | No |
| ISIC Archive, collection 65 (diagnosis_3) | have | https://api.isic-archive.com/api/v2/images/search/?collections=65 (JSON, 100 per page) | Per image (`copyright_license`): 22,428 CC-BY-NC, 2,903 CC-0 | 254 pages, 25,331 images | concat `d55c5ca4e9790de59237d6b1684764391cc88ca8a9577acc14a71b80cd95ffcb` | No |
| MILK10k training images | have | https://isic-archive.s3.amazonaws.com/challenges/milk10k/MILK10k_Training_Input.zip | CC-BY-NC (challenge page) | 329,178,994 | `f4e0a864…cb29` | No |
| MILK10k training metadata | have | …/milk10k/MILK10k_Training_Metadata.csv | CC-BY-NC | 2,419,289 | `081c88f274fe560c679b507f4400cc329edd3e28a53437048092fd860dc1cf1c` | No |
| MILK10k training supplement | have | …/milk10k/MILK10k_Training_Supplement.csv | CC-BY-NC | 561,469 | `14d12d1b8c13d48e0068d70cfaed884b28691394019fb00339c41063bc749b5e` | No |
| MILK10k training ground truth | have | …/milk10k/MILK10k_Training_GroundTruth.csv | CC-BY-NC | 293,506 | `82059a9351efbbc74ac028ab221c17a4838dd4ba8cbbaaf79f51ce3a435ea29c` | No |
| MILK10k test images | have | …/milk10k/MILK10k_Test_Input.zip | CC-BY-NC | 30,593,019 | `eeaf12f3…b895` | No |
| MILK10k test metadata | have | …/milk10k/MILK10k_Test_Metadata.csv | CC-BY-NC | 221,979 | `a5c5ab90…1a29` | No |
| ISIC Archive, collection 425 (MILK10k) | have | https://api.isic-archive.com/api/v2/images/search/?collections=425 (JSON) | Per image: 10,480 CC-BY-NC | 105 pages, 10,480 images | concat `bd2b414c…679d8` | No |
| Fitzpatrick17k labels | have | https://raw.githubusercontent.com/mattgroh/fitzpatrick17k/master/fitzpatrick17k.csv | **CC BY-NC-SA 3.0** (repo README, "Licensing" section: "licensed under … Attribution-NonCommercial-ShareAlike 3.0 Unported"). The repo has no LICENSE file (404) | 4,104,341 | `851dfaab…4a1cd` | No |
| Fitzpatrick17k-C labels | have | https://zenodo.org/records/12739457 (file Fitzpatrick17k-C.csv; Zenodo md5 matched) | CC BY 4.0 (Zenodo record) | 4,304,252 | `bfc28411…d219` | No |
| PAD-UFES-20 (images and metadata) | have | https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1 (redirects to Mendeley's S3 zip; the "Download All" route) | CC BY 4.0 | 3,593,344,681 (zip) | zip `e8c7e17b…e933c`; metadata.csv `14d14523…9527` | No |

The MILK10k metadata, supplement and ground truth files are single-part in S3, so their S3 ETag (MD5) was checked
during download. The sha256 values above are the full values from the checksum file.

Notes:
- The old `isic-challenge-data.s3.amazonaws.com/2019/…` links now return a "Moved" page, so the canonical
  `isic-archive.s3.amazonaws.com/challenges/2019/…` links were used.
- The ISIC Archive API has no CSV export in its public OpenAPI schema (the only paths are
  `/collections/`, `/images/`, `/images/search/`, `/lesions/`). diagnosis_3 is read from each JSON page at
  `metadata.clinical.diagnosis_3`. Task 7 builds the CSV. The API caps pages at 100 items.
- **Licences travel with the data.** Each ISIC image has its own `copyright_license` and `attribution` in the
  collection JSON. Task 7 must carry them into the data cards and any per-row table, and must not apply the
  dataset-level licence to a CC-0 image, nor the reverse. The 2,903 CC-0 images are in collection 65 only.
- The ISIC 2019 Input zip and the MILK10k Input zip are multipart in S3, so no MD5 is available. Their sizes
  were checked, sha256 is recorded, and a full zip test passed (jobs 23096 and 23130).
- Zip entry breakdown (job 23130, from the zip directory listing):
  - **ISIC 2019 Input:** 25,334 entries = 25,331 `.jpg` + 1 directory + 2 text files
    (`ATTRIBUTION.txt`, `LICENSE.txt`).
  - **MILK10k training:** 15,724 entries = 10,480 `.jpg` + 5,242 directories + 2 text files
    (`attribution.txt`, `licenses/CC-BY-NC.txt`). The 5,244 non-image entries are 5,242 directory entries and 2 licence/attribution text files.
  - **MILK10k test:** 1,441 entries = 958 `.jpg` + 481 directories + 2 text files. The 483 extra entries are 481 directories and 2 text files.
  - Task 7 must read the attribution and licence text files, and must not treat the directory entries as images.
- The collection 65 "concat" checksum covers the JSON pages as fetched on 20 December. The archive can change,
  so re-fetching later may give different bytes.
- The Fitzpatrick17k licence was earlier recorded as MIT. That was wrong. The README licence statement is the source.

## Datasets that need a person (or are not fetched)

### PAD-UFES-20 — `have` (fetched 20 Dec via the Mendeley public API)
- Record: https://data.mendeley.com/datasets/zr7vgbcyr2/1 (DOI 10.17632/zr7vgbcyr2.1)
- Licence: CC BY 4.0 (from the Mendeley page). Attribution: Pacheco et al., Data in Brief 2020.
- Fetch script: `slurm/fetch_padufes20.sh` (login node, `nice -n 19 ionice -c3`, sha256 in the fetch step, atomic mv).
  Source: `https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1`, which redirects to Mendeley's S3 zip.
- The zip is one 3,593,344,681-byte file holding `images/imgs_part_1..3.zip` (911 + 659 + 728 = 2,298 PNGs; all
  nested zips pass the test) and `metadata.csv`. The inner metadata.csv sha256 equals the API value.
- Path: `/scratch/$USER/triage/raw/padufes20/zr7vgbcyr2-1.zip`. Zip tests: jobs 23118 (outer), 23120 (nested) and 23130 (`verify_raw.sh`).
- Not used: the `public-files/.../file_downloaded` URLs returned a Cloudflare bot-challenge page ("Just a moment..."),
  so those were not used and no challenge was bypassed.
- Still open: the zip is not extracted (Task 7's job).

### DDI (Diverse Dermatology Images) — `have` (staged 2026-12-21)
- **Staged 2026-12-21:** Parth registered, accepted the agreement and downloaded to the Mac (229 MB, below the 5 GB line). The orchestrator uploaded it to `/scratch/$USER/triage/raw/ddi/` (mode 700): 656 PNG files, each verified against a sha256 list made on the Mac before upload, plus the metadata. Counts: 171 malignant, 485 benign; skin-tone groups 12/34/56 = 208/241/207, matching the published dataset. `images/ddi_metadata.csv` is the original download and the canonical table; the root copy is a re-saved version of the same rows. The Mac copy in the repository root is gitignored and is deleted only after Parth confirms.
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
  4. Check the archive size first. Do step 5, then: at 5 GB or more, run the download yourself on the cluster login node into that folder (decision 2026-12-20-11); below that, downloading to the Mac is fine. Never share the link.
  5. Create the cluster folder as mode 700: `mkdir -p /scratch/$USER/triage/raw/ddi && chmod 700 /scratch/$USER/triage/raw/ddi`.
  6. If it went to the Mac, upload the archive into that folder with the MCP upload tool, then delete the Mac copy.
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
  4. Check the size, then download as for DDI (at 5 GB or more, straight to the cluster): mode 700 folder `/scratch/$USER/triage/raw/midas/`,
     and never put MIDAS-derived rows in git.

### Fitzpatrick17k-C images — `needs_human`
- The labels are downloaded (see above). The **images** come from the original atlas sites (DermaAmin, Atlas
  Dermatologico), listed in the Fitzpatrick17k repository. Many original links are broken.
- Ask the authors (Kumar Abhishek, Aditi Jain, Ghassan Hamarneh; project page https://derm.cs.sfu.ca/critique)
  for the image set, and say the purpose is non-commercial academic research.
- Note: the 11,394-image count is from an aggregator and is unverified. Task 7 should count the CSV rows.
- Note: the derm.cs.sfu.ca page does not host the -C files. The Zenodo record does.

### PanDerm-Base weights — `have` (fetched 2026-12-21, decision 14)
- **Fetched 2026-12-21** after Parth approved: `/scratch/$USER/triage/cache/panderm/panderm_bb_data6_checkpoint-499.pth`, 343,298,382 bytes, sha256 `be1e0fb1…ac1ff1`, mode 600. Recorded in `configs/models.yaml`.
- Link (from https://github.com/SiyuanYan1/PanDerm): https://drive.google.com/file/d/17J4MjsZu3gdBP6xAQi_NMDVvH65a00HB/view?usp=sharing
  (the link resolves; its file size is not verified).
- Licence: CC-BY-NC-ND 4.0. Academic non-commercial research only. Never in the web app. Do not share or modify the weights.
- The Hugging Face link in that README is for DermLIP_PanDerm, a different model.
- (Before 2026-12-21: not downloaded; Task 1 listed it as a person-only step.)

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
| PAD-UFES-20 zip download | login-node nohup, earlier draft of the same logic (`pa_fetch.sh`) | Completed on the first try: 3,593,344,681 bytes. Re-run later through `slurm/fetch_padufes20.sh`: SKIP complete |
| PAD-UFES-20 outer zip test and sha256 | Slurm job 23118 (rtx, CPU, 2 cores, 4 GB, 30 min) | COMPLETED, exit 0. ZIP_TEST_OK, 3 nested zips and 1 csv |
| PAD-UFES-20 nested zip test and counts | Slurm job 23120 (rtx, CPU, 2 cores, 12 GB, 45 min) | COMPLETED, exit 0. All testzip None; 2,298 PNGs; inner metadata.csv sha matches the API |
| Integrity verify (`slurm/verify_raw.sh`, review repair) | Slurm job 23128 (4 GB) | OUT_OF_MEMORY at 48 s (the nested PAD-UFES-20 zip is read into memory). Not a data error |
| Integrity verify, re-run | **Slurm job 23130** (rtx, CPU, 2 cores, 12 GB, 1 h) | COMPLETED, exit 0. CHECKSUM_RESULT pass=15 fail=0; all zip and nested tests `testzip=None`; VERIFY_STATUS PASS |

Note on the first run: I stopped PID 1420999 by hand while it was paging the ISIC API. I misread the 100-item page
cap as a loop bug; it was normal paging. The first run had also failed the MILK10k training input on an MD5 check
(the S3 ETag is multipart, so the check was wrong). Both are fixed in the repo script. The second run resumed from
the existing files, and no page or archive was lost.

Login-node downloads: the compute nodes cannot reach the internet, so `slurm/download_raw.sh` runs on the login
node with `nohup`. Downloads are the documented I/O exception. The login node only fetches, and computes the sha256
of each file it downloads in the same step. Zip tests and rehashing of existing files run in `slurm/verify_raw.sh`.

## Re-running

**Fetch (login node, low priority, idempotent: complete files are skipped by size, partial files resume):**

```
cd "$HOME/skin-triage-run/data"
setsid nohup nice -n 19 ionice -c3 bash slurm/download_raw.sh > logs/download_raw.nohup.log 2>&1 < /dev/null &
setsid nohup nice -n 19 ionice -c3 bash slurm/fetch_padufes20.sh > logs/fetch_padufes20.log 2>&1 < /dev/null &
```

`ionice` is used only where it is installed. The scripts have no `#SBATCH` header: compute nodes have no DNS (job 23051),
so nothing that touches the network is submitted as a Slurm job.

**Verify (Slurm, CPU):**

```
cd "$HOME/skin-triage-run/data"
cp registry/checksums/raw_archives.sha256 raw_archives.sha256   # from the repo
sbatch slurm/verify_raw.sh
```

## Model weights (Task 10)

Fetched on the Plaksha login node with curl and git clone (decision 2026-12-20-03). Weights live under
`/scratch/$USER/triage/cache/` (the torch and hf caches, plus `checkouts/`), never in git. Each sha256 was computed in the same login-node step.
Records: `configs/models.yaml`. Fetch date: 20 December 2026.

| Model | Status | Source and pin | File and URL | Bytes | sha256 | Licence |
|---|---|---|---|---|---|---|
| DINOv2 ViT-B/14 | have | facebookresearch/dinov2 commit `7764ea0f912e53c92e82eb78a2a1631e92725fc8` | `torch/dinov2_vitb14/dinov2_vitb14_pretrain.pth`, https://dl.fbaipublicfiles.com/dinov2/dinov2_vitb14/dinov2_vitb14_pretrain.pth | 346,378,731 | `0b8b82f85de91b424aded121c7e1dcc2b7bc6d0adeea651bf73a13307fad8c73` | Apache 2.0 for code and weights (dinov2 README.md line 660, MODEL_CARD.md line 32) |
| EfficientNet-B3 (timm, ImageNet) | have | Hugging Face `timm/efficientnet_b3.ra2_in1k` revision `0366a75518620e0f2077789202073759f2d61393` | `hf/effnet_b3/model.safetensors`, https://huggingface.co/timm/efficientnet_b3.ra2_in1k/resolve/0366a75518620e0f2077789202073759f2d61393/model.safetensors | 49,335,454 | `279d2a53898aa89dab43fd6bd7df9f706aea4cb9cf916223988bbcb8e5850469` | Apache 2.0 (model card metadata) |
| EfficientNet-B3 config | have | same revision | `hf/effnet_b3/config.json` | 639 | `d3413ca359c4c5283bbabbba46ef66a265a14031b0b86132de9aa59f84b8d363` | Apache 2.0 |
| PanDerm-Base | needs_human | SiyuanYan1/PanDerm commit `fd7a80748ba7fc3e203fed88f909f4689d0d6f24` (code only, cloned under `/scratch/$USER/triage/cache/checkouts/PanDerm`) | checkpoint not fetched. Human download from the Google Drive link in the PanDerm README; expected name `panderm_bb_data6_checkpoint-499.pth` | none | none yet (recorded when the human places the file) | CC-BY-NC-ND 4.0, academic research only (plan 2.5). Place the file under `/scratch/$USER/triage/cache/panderm/` |

The DINOv2 and PanDerm repositories are cloned under `/scratch/$USER/triage/cache/checkouts/` at the pins above. Their code is
loaded from those checkouts and is not copied into this repository (PanDerm is CC-BY-NC-ND).
