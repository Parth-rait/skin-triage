# Data card: milk10k (MILK10k training and test)

Status: **have** (raw archives staged; tar built and verified, Task 7).
Tar: `/scratch/$USER/triage/tars/milk10k.tar`, 364,851,200 bytes, sha256 `5f9e5af0c3113e7b91328249e46bfab5e1f6bb98474f97dd6114d39378e103cc`
(recorded in `registry/checksums/milk10k.tar.sha256`). Built and verified by Slurm job 23155.

## Version and source
- MILK10k training and test (challenge release). Files from `https://isic-archive.s3.amazonaws.com/challenges/milk10k/`.
- Diagnosis fields come from ISIC Archive API collection 425 (105 pages, 10,480 images). **The API covers the training images only.** The 958 test images are not in collection 425.
- Raw files and sha256 values: `configs/datasets.yaml` (dataset `milk10k`) and `registry/checksums/raw_archives.sha256`.

## Licence (quoted)
Per image: `copyright_license` is **CC-BY-NC** for all 10,480 training rows in collection 425 (API) and for all 10,480 training rows and all 958 test rows in the metadata CSVs (job 23160). The attribution for every row is `MILK study team` (job 23160).

The zip's licence file `licenses/CC-BY-NC.txt` is a CC BY-NC 4.0 legal code, titled "Attribution-NonCommercial 4.0 International" (19,352 bytes, sha256 `c099de4e7ae71269a11d9e331a42653772e7f24fee54137c7118d00af40d208d`). It is **byte-identical** to the ISIC 2019 `LICENSE.txt` (job 23210, log `~/skin-triage-run/task7/logs/task7-r7red-23210.out`, `LICENSE_BYTE_IDENTICAL True`). The zip's `attribution.txt` contains the text `MILK study team`.

## Who may use it
- Non-commercial use only, with attribution (CC BY-NC 4.0).
- Scope of this project for the supervisor to confirm. This card does not decide it.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts (from job 23155, log `~/skin-triage-run/task7/logs/build_tars2-23155.out`; job 23160 for the CSV licence counts)
- Training zip: 10,480 image entries (the zip also has 5,242 directories and 2 text files, which are not images).
- Test zip: 958 image entries.
- Training ground truth CSV: 5,240 rows (`AKIEC, BCC, BEN_OTH, BKL, DF, INF, MAL_OTH, MEL, NV, SCCKA, VASC` columns).
- Training metadata CSV: 10,480 rows. Supplement CSV: 10,480 rows. Test metadata CSV: 958 rows.
- Metadata CSV inside the tar (`milk10k/isic_archive_metadata.csv`): 10,480 rows, all CC-BY-NC.
- Distinct `lesion_id` in the metadata CSV: 5,240. Empty `lesion_id`: 0.
- Rows with an empty `diagnosis_3`: 158 (absent in the API).

## Tone scale (not merged with Fitzpatrick)
The metadata CSVs have a `skin_tone_class` column. Its scale is **milk10k_tone**, where 0 = dark (orchestrator ruling). It is never merged with the Fitzpatrick I–VI scale. The raw value distribution was not counted in Task 7.

## Known problems
1. **Challenge ground truth groups diagnoses.** The ground-truth columns are `AKIEC` and `SCCKA`. Under the challenge convention, `AKIEC` groups actinic keratosis with intraepithelial carcinoma, and `SCCKA` groups squamous cell carcinoma with keratoacanthoma (the convention is not re-derived here). The API splits these groups: `Solar or actinic keratosis` 246, `Squamous cell carcinoma in situ` 360, `Squamous cell carcinoma, Invasive` 622, `Keratoacanthoma` 324 (job 23139 API counts, log `~/skin-triage-run/task7/logs/task7-probe-23139.out`). Task 7 uses the API fields and does not use the challenge columns. Task 8 harmonises.
2. **Test images have no diagnosis here.** The 958 test images are not in collection 425, and no test ground truth is staged. The test tar member carries metadata only.
3. **Possible cross-dataset duplicates.** MILK10k lesions can share a lesion ID with ISIC 2019 (plan T9.2 expects 859). Deduplication is Task 9.
4. **Multiple images per lesion.** 10,480 training images share 5,240 lesion IDs. Calibration and test use one image per lesion (Task 9).
5. **Tone scale differs from Fitzpatrick.** See above. The two scales are kept apart.
6. **Do not use the packed challenge GroundTruth CSVs for diagnosis (review-07 F13).** `MILK10k_Training_GroundTruth.csv` (and the Supplement CSV, which has a `diagnosis_full` column) are carried in the tar for completeness only. Diagnosis comes from the API fields, as in item 1.
