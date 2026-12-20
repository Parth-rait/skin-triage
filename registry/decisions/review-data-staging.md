# Review: raw data staging (before Task 7)

- **Work:** branch `worktree-agent-a420708bc8d118128`, commits cb48321, 928d2a9 and 8465566, merged into main as 3b3e9f3.
- **Scope:** public datasets fetched early, on the user's instruction of 2026-12-20 (decision 04).
- **Files:** `slurm/{download_raw,fetch_padufes20,verify_raw}.sh`, `registry/data_access.md`, `registry/checksums/raw_archives.sha256`.
- **Implementer:** data-engineer (Haiku). **Reviewer:** data reviewer (Haiku, independent).

## Cycle 0: CHANGES_REQUIRED
- Fitzpatrick17k was labelled MIT. It is CC BY-NC-SA 3.0.
- The ISIC per-image licences were missing, including the CC-0 images.
- A zip test ran on the login node.
- The scripts contained personal paths.
- The sizes and counts were wrong.

## Cycle 1: APPROVED (re-review of 8465566)
- **Verify job 23130** (CPU, rtx, cn02): CHECKSUM_RESULT pass=15 fail=0, every zip including the nested ones passes testzip, VERIFY_STATUS PASS, exit 0:0. Log: `~/skin-triage-run/data/logs/verify_raw-23130.out`. Job 23128 had run out of memory at 4 GB; this was not a data error.
- **Licences:**
  - Fitzpatrick17k: CC BY-NC-SA 3.0, from the README; the repo has no LICENSE file.
  - ISIC collection 65 (ISIC 2019): 22,428 CC-BY-NC and 2,903 CC-0.
  - ISIC collection 425 (MILK10k): 10,480 CC-BY-NC.
- **Raw tree:** 374 files, 13,766,403,627 bytes, no `.part` files, no DDI or MIDAS content.
- **Tracked files:** no personal paths and no binaries.

## Low notes carried into Task 7 (not blocking)
a. `download_raw.sh` runs md5 on the login node for single-part S3 files (largest: 329 MB). Decision 03 names only sha256 of a newly fetched file. Task 7's `fetch()` must keep any hashing beyond that inside Slurm.
b. `download_raw.sh` decodes the ISIC API pages with small `json.load` calls on the login node. This is tiny, but strictly outside decision 03. Task 7 moves parsing into Slurm.
c. An empty stray file exists at `/scratch/$USER/triage/raw/padufes20/SHA256SUMS.txt`. Project-created and harmless; leave it for Task 7's cleanup.

## Still needs a human
DDI, MIDAS, the Fitzpatrick17k-C images and PanDerm (see `task1-checklist.md`). R7 asks whether each data card matches its licence text. That check falls to the data reviewer in Task 7.

## Post-merge regression at 3b3e9f3
Job **23135** (CPU, rtx). Log: `~/skin-triage-run/main/logs/regress-3b3e9f3-23135.out`. Result: `204 passed, 2 deselected`; `check_tracked: 77 tracked files, no violations`; slow tests `2 passed`; exit 0:0.
