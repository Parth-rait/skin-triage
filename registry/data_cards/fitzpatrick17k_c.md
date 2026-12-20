# Data card: fitzpatrick17k_c (Fitzpatrick17k-C labels only)

Status: **have, labels only.** The images are **needs_human** (the authors must supply them). The tar holds the label CSV only.
Tar: `/scratch/$USER/triage/tars/fitzpatrick17k_c.tar`, 4,311,040 bytes, sha256 `137a4e73e46967fd8c5597d7891c466c4f252aa46514f2cc4c1ba81639725da0`
(recorded in `registry/checksums/fitzpatrick17k_c.tar.sha256`). Built and verified by Slurm job 23155.

## Version and source
- `Fitzpatrick17k-C.csv` (4,304,252 bytes, md5 `028e4fc67f64526b264a92d5b0e57909`, sha256 `bfc28411147693a910b2b409bf449f4f6e61002f29926626eab3589c442fd219`) from Zenodo record 12739457, `https://zenodo.org/records/12739457`. The record has no written description of this file. The record date is not stated.
- Images come from the original atlas sites (DermaAmin, Atlas Dermatologico). Per `registry/data_access.md`, many links are broken, and the original images were **not** scraped (refused). The authors are the people to ask (see `registry/data_access.md`).

## Licence: CONFLICT, UNRESOLVED
Two sources disagree. This card does not resolve it. The supervisor must decide. **Until then, the more restrictive term applies (orchestrator ruling; reviewer note).**

1. **Zenodo record 12739457** (read 20 December 2026 via a page summary, not a byte-exact copy). Rights: "Creative Commons Attribution 4.0 International," with the link `https://creativecommons.org/licenses/by/4.0/legalcode`. The License section says the metadata files are under "the Creative Commons Attribution 4.0 International (CC BY 4.0) License," at `https://creativecommons.org/licenses/by/4.0/`. The `.csv` label files are listed as "CC BY 4.0 (metadata)".
2. **Fitzpatrick17k repository README** (`https://raw.githubusercontent.com/mattgroh/fitzpatrick17k/master/README.md`, read 20 December 2026). The sentence reads: "This work is licensed under a Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported License", with the link `http://creativecommons.org/licenses/by-nc-sa/3.0/`. The repository has no LICENSE file.

The Fitzpatrick17k-C labels appear to copy content from the Fitzpatrick17k labels (the `md5hash`, `url` and Fitzpatrick label columns). Whether the CC BY-NC-SA 3.0 terms bind that inherited content, and whether the Zenodo CC BY 4.0 label can apply to it, is a legal question. **Decision needed from the supervisor.** This card does not answer it.

## Who may use it
- Until the conflict is resolved: treat it as non-commercial, share-alike at most (CC BY-NC-SA 3.0 terms).

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service. There are no images in this tar.

## Counts
- `Fitzpatrick17k-C.csv` data rows: **11,394** (job 23155, log `~/skin-triage-run/task7/logs/build_tars2-23155.out`). The earlier aggregator figure (11,394) is confirmed by the CSV.
- Columns include `filepath`, `filename`, `diag`, `fst`, `partition`, `md5hash`, `fitzpatrick`, `label`, `nine_partition_label`, `three_partition_label`, `qc`, `url`, `url_alphanum`, `orig_img_name`, `new_img_name`. Value counts for `fitzpatrick` were not taken in Task 7.

## Tone scale
The `fitzpatrick` column is on the **fitzpatrick_I_VI** scale (I to VI, VI = dark). It is never merged with the MILK10k tone scale. Whether the values run 1 to 6 was not counted.

## Known problems
1. **No images.** The `filepath` column refers to image files that are not staged. Images are needs_human.
2. **Licence conflict.** See above. Unresolved.
3. **Broken or external links.** The `url` column points to the original atlas sites. No URL is fetched. Scraping is refused.
4. **Upstream labels not packed.** The original Fitzpatrick17k label CSV (`fitzpatrick17k/fitzpatrick17k.csv`, 16,577 data rows, staged but not packed here, not one of the four datasets in Task 7) has the same licence question.
5. **Possible cross-dataset duplicates.** Fitzpatrick17k images can duplicate other datasets (for example ISIC or PAD-UFES-20). Deduplication is Task 9.
6. **Diagnosis mapping.** The `label` column is kept raw. Task 8 maps it, and the mapping includes exclusions (for example mycosis fungoides, Kaposi sarcoma, collision lesions, melanoma metastasis) per plan 3.3.
