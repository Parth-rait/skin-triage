# Task 8: cancer counts by dataset, type, confirmation and skin tone

Date: 2026-12-20. Owner: Task 8 (label harmonisation). Status: **R8 cycle 0 fixes applied (commit 742da75); re-review pending. Human R8 not done.**

Source: `src/triage/data/labels.py` (plan 3.3). Every count in this file is checked by real tests in `tests/data/test_labels.py` that read the raw files on the cluster:
- ISIC 2019 image counts, T8.6 (`test_t8_6_real_isic2019_image_counts`) and the image-type check (`test_l2_real_isic2019_archive_image_type_is_dermoscopic`);
- MILK10k lesion counts, T8.7 (`test_t8_7_real_milk10k_lesion_counts`). The tone-pair table is the same data, grouped by `tone_group`;
- Fitzpatrick17k labels, tone and type counts (`test_m2_real_fitzpatrick17k_labels_and_counts`);
- PAD-UFES-20 image, lesion and type counts (`test_m2_real_padufes20_images_lesions_and_counts`).

Authoritative run: fresh clone of commit 1d1e516 in Slurm job 23165 (`make test` 248 passed and `make test-real` 5 passed, both exit 0; log `~/skin-triage-run/task8/logs/task8-lownotes-23165.out`). Job 23163 (commit 742da75) ran the same tests before the low notes. The table values were produced by earlier runs of the same mapping (jobs 23133, 23140 and 23144). The R8 fixes change raising and device behaviour, not counts; the real tests in job 23163 confirm this. These are **aggregate counts only**; no rows, image IDs or lesion IDs are in this file.

Definitions used for every table:
- **Images** = rows after harmonisation and not excluded (`usable_for` is `all` or `train_only`).
- **Lesions** = unique `lesion_id` among those rows. ISIC images with no lesion ID count as one lesion each. PAD-UFES-20 lesions are keyed by (patient, lesion) (see the note on PAD).
- **Confirmed** = biopsy or histopathology (`diagnosis_confirm_type == histopathology`, or PAD `biopsed == True`). A lesion counts as confirmed if any of its images is confirmed.
- Actinic keratosis (AK) is a training-only negative (`y = 0`, `usable_for = train_only`), not a cancer.
- **Filtering (M1):** excluded rows carry `subtype = NONE` (the Lesion Literal has no excluded value; records.py is unchanged). Every count must filter on `usable_for` or `y`, never on `subtype` alone. The tables below do this.

## ISIC 2019 (collection 65 archive JSON; no skin-tone field)

| Type | Images | Lesions | Biopsy-confirmed lesions |
|---|---:|---:|---:|
| Melanoma (MEL) | 4,522 | 1,676 | 1,676 |
| Basal cell carcinoma (BCC) | 3,323 | 1,310 | 1,017 |
| Squamous cell carcinoma (SCC) | 628 | 262 | 246 |
| Actinic keratosis (AK, train only) | 867 | 324 | 259 |
| Not cancer (NONE) | 15,988 | 10,356 | 4,670 |
| Excluded (collision 2, atypical melanocytic neoplasm 1) | 3 | 3 | - |
| **Total** | **25,331** | **13,931** | |

Lesions with no lesion ID: 1,667 images, each counted as one lesion.
Skin tone: not recorded for ISIC 2019.

## MILK10k (training split: 10,480 images = 5,240 lesions, each photographed twice)

| Type | Images | Lesions | Biopsy-confirmed lesions |
|---|---:|---:|---:|
| Melanoma (MEL) | 872 | 436 | 436 |
| Basal cell carcinoma (BCC) | 5,044 | 2,522 | 2,520 |
| Squamous cell carcinoma (SCC, incl. Keratoacanthoma) | 1,306 | 653 | 652 |
| Actinic keratosis (AK, train only) | 246 | 123 | 99 |
| Not cancer (NONE) | 2,952 | 1,476 | 1,284 |
| Excluded (melanoma metastasis 14, collision 16) | 60 | 30 | - |
| **Total** | **10,480** | **5,240** | |

**MILK10k by tone group (PROVISIONAL, decision 2026-12-20-06, not yet approved by a human).** Tone 0 = darkest, 5 = lightest. Scale "milk", never merged with Fitzpatrick. Groups: `M:0-1`, `M:2-3`, `M:4-5`. Raw `tone_value` is kept on every row. Counts are usable lesions, from job 23144.

| Tone group | MEL | BCC | SCC | AK (train only) | NONE | Confirmed cancers (MEL / BCC / SCC) | Unconfirmed cancers |
|---|---:|---:|---:|---:|---:|---|---|
| M:0-1 | 16 | 20 | 1 | 19 | 54 | 16 / 20 / 1 | none |
| M:2-3 | 310 | 1,793 | 444 | 88 | 1,020 | 310 / 1,792 / 443 | BCC 1, SCC 1 |
| M:4-5 | 110 | 709 | 208 | 16 | 402 | 110 / 708 / 208 | BCC 1 |
| **Total** | **436** | **2,522** | **653** | **123** | **1,476** | **436 / 2,520 / 652** | **3** |

Totals match the 5,210 usable lesions (5,240 minus 30 excluded). Per-level tone counts (earlier run, job 23140) showed tone 0 with only 6 lesions, so the per-level bins were not usable. Decision 06 says M:0-1 has under 45 cancers, so it will refer everyone under n_min. That must appear in F10.

## PAD-UFES-20 (metadata.csv in the zip; scale Fitzpatrick; blank tone for 804 images)

| Type | Images | Lesions | Biopsy-confirmed lesions |
|---|---:|---:|---:|
| Melanoma (MEL) | 52 | 36 | 36 |
| Basal cell carcinoma (BCC) | 845 | 652 | 652 |
| Squamous cell carcinoma (SCC) | 192 | 145 | 145 |
| Actinic keratosis (ACK, train only) | 730 | 644 | 152 |
| Not cancer (NEV, SEK) | 479 | 414 | 62 |
| **Total** | **2,298** | **1,891** | |

PAD-UFES-20 skin tone (Fitzpatrick, lesions):

| Tone | MEL | BCC | SCC | AK | NONE |
|---|---:|---:|---:|---:|---:|
| I-II | 26 | 471 | 107 | 164 | 53 |
| III-IV | 10 | 179 | 36 | 81 | 42 |
| V-VI | 0 | 2 | 2 | 3 | 3 |
| unknown | 0 | 0 | 0 | 396 | 316 |

**Note on PAD lesions (decision 2026-12-20-07, PROVISIONAL, not yet approved by a human):** `lesion_id` repeats across patients (1,641 distinct values; 1,891 distinct patient-lesion pairs, and 226 `lesion_id` values hold mixed diagnoses). The lesion key is `patient_id|lesion_id`, giving **1,891 lesions**. This corrects plan 2.1's 1,641, which is the bare `lesion_id` count. **Task 9 splits and clusters PAD-UFES-20 by `patient_id`**, so no patient crosses a split whichever lesion key is chosen.

## Fitzpatrick17k (labels only; images not yet available; never biopsy-confirmed)

| Type | Images | Skin tone I-II | III-IV | V-VI | unknown |
|---|---:|---:|---:|---:|---:|
| Melanoma (MEL, incl. lentigo maligna 83) | 573 | 331 | 168 | 47 | 27 |
| Basal cell carcinoma (BCC) | 596 | 347 | 203 | 33 | 13 |
| Squamous cell carcinoma (SCC) | 581 | 280 | 193 | 63 | 45 |
| Actinic keratosis (AK, train only) | 175 | 105 | 51 | 12 | 7 |
| Not cancer (NONE) | 14,314 | 6,560 | 5,332 | 1,960 | 462 |
| Excluded (mycosis fungoides 182, kaposi sarcoma 156) | 338 | | | | |
| **Total** | **16,577** | | | | |

Cancer totals by skin tone (MEL + BCC + SCC): I-II 958, III-IV 564, V-VI 143, unknown 85. These match plan 2.1. Tone uses `fitzpatrick_scale` (not `fitzpatrick_centaur`, whose counts do not match).

## Not yet available

| Dataset | Status |
|---|---|
| DDI | not yet available (needs_human; not mapped; test only) |
| MIDAS | not yet available (needs_human; not mapped) |
| Fitzpatrick17k-C | not handled: images not yet available. Its CSV has no `fitzpatrick_scale` column, so it will need a join to Fitzpatrick17k by md5hash when the images arrive. |

## Labels needing human review

**Unplaced labels: none.** Every raw label in the four public datasets matched a rule in plan 3.3 or an explicit table entry. An unplaced label raises `UnknownLabel` (H1); nothing is routed to a pending category or dropped.

Judgement calls to confirm (recorded in the code's mapping tables and the Task 8 report):
1. **Lentigo maligna** (Fitzpatrick17k, 83 images): mapped to MEL because plan 3.3 lists it there. The Task 8 brief listed it as an example of an ambiguous label. Reviewer to confirm.
2. **Diagnosis_3 missing** (ISIC 2019: 253 images; MILK10k: 126 images = 63 lesions): mapped to NONE only when diagnosis_1 is "Benign" and diagnosis_2 is in a five-group whitelist. Where each group occurs: "Benign soft tissue proliferations - Vascular" on ISIC 2019 (253 images) and MILK10k (4 images); "Benign soft tissue proliferations - Fibro-histiocytic", "Inflammatory or infectious diseases", "Benign - Other" and "Exogenous" only on MILK10k. Any other diagnosis_2 raises, and a non-benign diagnosis_1 raises. The whitelist is kept as it is, and the human R8 reader decides. The planned NONE counts (15,988 and 1,476) depend on it.
   Also for R8: the Fitzpatrick NONE entries include genetic and histiocytic conditions (for example neurofibromatosis, tuberous sclerosis, langerhans cell histiocytosis); the lesion-type reading of "not cancer" is for the reader to confirm.
3. **MILK10k tone groups**: `M:0-1`, `M:2-3`, `M:4-5` (decision 2026-12-20-06, PROVISIONAL, not yet approved by a human). The supervisor must confirm or change it before the preregistration is finalised and before Task 19.
4. **PAD-UFES-20 lesion key**: `patient_id|lesion_id` (1,891 lesions) against plan 2.1's 1,641. Provisional under decision 2026-12-20-07; the supervisor must confirm it before Task 9 freezes the splits.
5. **Fitzpatrick17k benign labels**: 103 benign or non-neoplastic labels mapped to NONE by explicit list. Each was checked against the file's `three_partition_label` (benign or non-neoplastic). The file has 114 distinct labels, all covered.

---

# Task 9: duplicates and splits (decision 2026-12-20-09, PROVISIONAL, not yet approved by a human)

Date: 2026-12-20. Owner: Task 9. Status: **implementation done; the two builds are byte-identical (T9.6). Task 9 is not DONE until the leakage-auditor review (R9) is recorded.** Counts, plus the image IDs of the five MILK10k shared-photograph pairs and of one known look-alike, which a reviewer needs to check them (review-09 repair, below). These are public archive IDs. No rows are in this section. The split files in `registry/splits/` hold dataset identifiers (ISIC, MILK10k and PAD-UFES-20 IDs, lesion, patient and cluster IDs as they appear in those public datasets) and no DDI or MIDAS rows.

Sources: `src/triage/data/dedupe.py` (verified duplicates), `src/triage/data/splits.py` (splits, leak check, build). Every number below is from the job named beside it.

## Verified duplicates (SSIM evidence for every pHash match)

| Quantity | Value | Job |
|---|---:|---|
| pHash matches within distance 4 (all pairs, including same lesion) | 2,637 (distance 0: 129; 2: 444; 4: 2,064) | 23275 and 23278 (same sha256 `bb229ae4…`) |
| Cross-lesion matches (the 2,084 of the measurement) | 2,084 | 23275, 23278 |
| Cross-lesion pairs passing SSIM at 0.90 / 0.93 / 0.95 / 0.96 | 55 / 43 / 40 / 39 | 23278 |
| Cross-lesion pairs at 0.9619 (the measured minimum of resaves) | 39 | 23278 |
| Cross-lesion SSIM median / 95th percentile | 0.7422 / 0.8697 | 23278 |
| Verified pairs at SSIM ≥ 0.96 (all, same lesion and cross lesion) | 245 (230 same subtype, 15 different subtype, 0 with an excluded or unlabelled partner) | build 23282 |
| Largest verified component (lesions joined by verified links alone; cap 5) | 2 lesions | build 23282 |

The 0.96 cut admits the same 39 cross-lesion pairs as the 0.9619 cut, so no pair lies between 0.96 and 0.9619. The sweep was checked against the measurement (job 23262: 2,084 cross pairs; 39 at full recall; median 0.742; p95 0.870). All four match.

## Contradictory duplicates (ruling 3)

| Dataset | Pairs | Images excluded | Job |
|---|---:|---:|---|
| ISIC 2019 | 2 | 4 | 23282 |
| PAD-UFES-20 | 13 | 26 | 23282 |
| **Total** | **15** | **30** | 23282 |

All 15 pairs are pixel-identical, as in the measurement (job 23262, `distance0`). Each excluded image has `usable_for = excluded` and `exclude_reason = contradictory_duplicate`. Subtype and label are unchanged. Other images of the same lesions stay.

## Calibration counts (ISIC 2019 source split, seed 0; confirmed duplicate clusters)

| Type | Clusters | Measurement before exclusions (job 23262, rule B) | Gate |
|---|---:|---:|---|
| MEL | 251 | 251 | |
| BCC | 152 | 152 | |
| SCC | 37 | 37 | SCC ≥ 30 passes (D6 not triggered) |

Counts use the duplicate cluster (ruling 4). Job 23300 (`slurm/task9_span_check.sh`) explains the numbers exactly. Each stratum (subtype|confirmed) is cut by `round(0.70 n)` and `round(0.85 n)`, where n is its number of groups. In this build every ISIC group is one duplicate cluster of one subtype, so calibration clusters per stratum = `round(0.85 n) − round(0.70 n)`, and that formula equals the observed count in every stratum.

- MEL|True: n = 1,673 confirmed MEL clusters (F2), so 1,422 − 1,171 = **251**.
- BCC|True: n = 1,017, so 864 − 712 = **152**.
- SCC|True: n = 246, so 209 − 172 = **37**.
- With lesion-only groups (the plan's rule A, same exclusions) MEL|True has n = 1,675, so 1,424 − 1,172 = 252. Python's `round(1172.5)` is 1,172. That is the 252 of the measurement's rule A (job 23262). The duplicate-cluster rule gives 251 because it has 2 fewer MEL groups.

So the 251 comes from the stratum size, not from the shuffle.

## H1: MILK10k confirmed cancers before and after verified matches

| Step | MEL | BCC | SCC | Total | Job |
|---|---:|---:|---:|---:|---|
| Before verified matches (lesion-ID rule, the T9.2 definition) | 216 | 2,427 | 649 | **3,292** | 23282 (asserted equal to 216/2,427/649 in the build) |
| After verified matches, counted by lesion ID | 216 | 2,427 | 649 | 3,292 | 23282 |
| After verified matches, counted by duplicate cluster (ruling 4) | 216 | 2,422 | 649 | 3,287 | 23282 |

Verified matches to ISIC 2019 removed **0** MILK10k cancers beyond those already removed by lesion ID: the lesion-ID set is the same before and after (`removed_by_verified_matches_only_lesions` = 0). The cluster count is 5 lower than the lesion count (BCC 2,422 against 2,427). That is because 5 fewer BCC clusters than lesions exist among the remaining rows; the clusters were not listed.

## Other exclusions in the study flow (F1, `registry/splits/f1_study_flow.csv`)

- ISIC 2019: atypical melanocytic neoplasm 1, collision 2, contradictory 4.
- MILK10k: collision 32, melanoma metastasis 28.
- PAD-UFES-20: contradictory 26 images (20 lesions, 10 patient-clusters).

## PAD-UFES-20 (decision 2026-12-20-07: patient is the unit)

- Images hashed 2,298; usable 2,272 after 26 contradictory exclusions.
- Confirmed clusters by type (F2): MEL 36, BCC 646, SCC 140.
- Target split draw 0: pool 1,115 images and test 1,157 images (job 23282).

## ISIC 2019 patients (ruling 6)

- Patients: 369. With more than one lesion: 30 (matches the measurement).
- Patients spanning two or more source splits (the build's groups, job 23300): **11**.
- Under lesion-only groups with the same seed (job 23300): **16** without the contradictory exclusions (matches the measurement, job 23262) and **18** with them.
- Patients with two lesions in one build group: **0** (job 23300). No verified link joins two lesions of one patient.
- **Explanation.** The count is a property of the particular draw, not of a leak. The seed-0 shuffle runs over group labels, and a change in group sizes or labels changes which groups land in which split. Lesion-only groups give 16, lesion-only groups with the 4 contradictory ISIC images excluded give 18, and duplicate-cluster groups give 11. All three use the same seed and the same patients. The leak rule for ISIC is lesion and cluster, not patient (ruling 6), so the span is reported and not used as a gate.
- The leak check exempts ISIC patients only. Lesion and duplicate-cluster leaks still raise for ISIC (tests in `tests/data/test_splits.py`).

## Build outputs and checks

| Item | Value |
|---|---|
| Source split (ISIC 2019) | train 17,570; calib 3,943; test 3,811 (total 25,324; 7 ISIC images excluded: 1 atypical, 2 collision, 4 contradictory) |
| Target draw 0 | MILK10k pool 4,330, test 4,372, unsplit 1,718 (shares a duplicate cluster with ISIC 2019); PAD-UFES-20 pool 1,115, test 1,157 |
| Leak check | passed for the source split and for all 200 target draws of MILK10k and PAD-UFES-20 (job 23282 and 23283) |
| T9.6 (decision 01) | Current builds (review-09 repair): A (job 23363) and B (job 23364) give identical sha256 for all seven files (`registry/splits/SHA256SUMS.txt`). Earlier builds 23296 and 23297 are superseded (they had no `cluster_id` column). See the review-09 repair section for what changed |
| SSIM sweep (in `build_report.json`, job 23296) | Cross-lesion pairs 2,084; passing SSIM at 0.90 / 0.93 / 0.95 / 0.96: 55 / 43 / 40 / 39; median 0.7422; 95th percentile 0.8697 |
| Seed | 0 (`configs/study.yaml` `seeds[0]`) |

## Review-09 repair (cycle 1, 2026-12-21)

Source: `registry/decisions/review-09.md` (R9 audit at 4aee794; orchestrator arbitration jobs 23350 to 23352). Changes: O1, F2, F3, F5, F7, F8 and this section (F1, F6). Decision 09 is still provisional.

### Current builds

- Builds A (job 23363) and B (job 23364), run at the same time from the same commit (86ae74c). `SHA256SUMS` identical for all seven files. Evidence sha256 `bb229ae4…f725e5` (unchanged, jobs 23275 and 23278).
- Split files now have a `cluster_id` column (O1). Membership is unchanged: for the ISIC source split and both draw-0 files, every row keeps its previous `group` and `split` (checked row by row against the 4aee794 files: 25,324, 8,702 and 2,272 rows, none differs).
- Because the canonical bytes now include `cluster_id`, `target_draws.sha256` changed for every draw. Draw 0 membership is verified unchanged. Draws 1 to 199 were not re-compared row by row.
- sha256 (registry/splits/SHA256SUMS.txt): `isic2019_source_seed0.csv` `ad227090…c3f`; `milk10k_target_draw0.csv` `1902f2d9…a4`; `padufes20_target_draw0.csv` `43748cb8…d34`; `target_draws.sha256` `6a197753…b19`; `build_report.json` `e4a373b9…cc28`. The F1 and F2 tables are byte-identical to the earlier builds.

### F6: the 5 MILK10k pairs that share a photograph (BCC, all pixel-identical)

These are the five BCC cluster merges that explain "5 fewer BCC clusters than lesions" in the H1 table. Each pair is one duplicate cluster, so one photograph is counted once. Source: `check.json` (cluster path `review/r9/check.json`). Lesion IDs are the MILK10k `IL_` IDs.

| Pair | Lesions | Image type (both) |
|---|---|---|
| ISIC_0185358 / ISIC_4303795 | IL_1562251 / IL_2734125 | clinical: close-up |
| ISIC_1599277 / ISIC_3846189 | IL_9590648 / IL_2812139 | clinical: close-up |
| ISIC_1643848 / ISIC_6221334 | IL_5835237 / IL_1808002 | dermoscopic |
| ISIC_2252215 / ISIC_9766600 | IL_6365837 / IL_2779245 | dermoscopic |
| ISIC_4823638 / ISIC_5997076 | IL_9247349 / IL_6755192 | dermoscopic |

Two clinical and three dermoscopic pairs. Each lesion ID is different; the photograph is the same.

### F1: a known look-alike that is not linked (ISIC_0062849 / ISIC_0063077)

- The pair sits in different ISIC source splits (calibration and train). It is **not** a verified duplicate and is **not** linked. The rule stands (decision 09).
- Evidence (review-09, arbitration job 23352): a fine-texture (high-pass) correlation of 0.846 at the best of 8 orientations, with shifts allowed. For 300 cross-lesion look-alikes the same statistic is 0.03 to 0.86 (99th percentile 0.79). For 23 known cross-lesion copies it is 0.79 to 1.00 (median 1.00).
- The ISIC metadata differ for the two images (age, sex and anatomical site; values in review-09).
- Both images loosely match a cluster of other ISIC images (ISIC_0065845, ISIC_0058423 and others) at SSIM 0.93 to 0.95. This looks like a family of near-featureless crops, not one copied photograph.
- The auditor found 7 further pairs that the build does not link. Each lies within a single lesion, so none is a leak.

### F2: the two ISIC lesion keys define the same lesions (real test, `test_f2_isic_metadata_and_api_lesion_keys_define_the_same_lesions`)

- Rows with both keys: 23,247. These cover 11,847 distinct lesions under each key. Each metadata lesion maps to exactly one API lesion, and each API lesion to exactly one metadata lesion.
- 417 rows have only the API lesion ID (metadata blank). No row has only the metadata ID. 1,667 rows have neither key (the build uses the image as its own lesion).
- Neither key crosses the committed ISIC source split.
- The auditor's "22,431 disagree" compared two naming schemes, not two groupings (review-09).

### O1, F5, F7, F8 (code)

- **O1:** `cluster_id` is a canonical split column. Test: two PAD rows of one patient can have different clusters in one group.
- **F5:** dataset names must match exactly one of `isic2019, milk10k, padufes20, fitzpatrick17k, midas, ddi`. Unknown, mis-cased or padded names raise before any split or leak decision, in `assign_groups`, `make_source_split`, `make_target_split` and `assert_no_leakage`. The test covers `DDI`, `ddi `, ` midas`, `MIDAS`, `Milk10k`, `isic2019 `, `pad` and the empty string.
- **F7:** the cross-dataset branch is `_check_cross_dataset`, a second line behind the group check. A unit test calls it directly on a frame built to bypass the group check.
- **F8:** `slurm/task9_span_check.sh` now uses relative `--output` and `--error` paths. No personal path is in the task 9 code.
- **Open point (F5):** the review asks that `midas` be rejected in a non-test split "where not allowed". No rule in plan 6.1 or decision 09 makes MIDAS test-only. Only DDI is test-only. MIDAS is recognised as a known name and is allowed in target splits as before. Needs a human decision if MIDAS must be test-only.

## Statistical adequacy of the calibration SCC count (note, 2026-12-21)
- 37 confirmed SCC lesions in calibration meets the D6 floor of 30. That is an eligibility rule, not a precision claim. Patient- and dataset-level independence are handled separately (decision 09; T9.4).
- With 37 SCC cancers:
  - zero observed misses gives a one-sided 95% Clopper–Pearson upper bound of 1 − 0.05^(1/37) ≈ **7.8%**, already above the 5% promise;
  - one miss gives an upper bound above 12%.
- 37 is below n_min = 45, so a threshold fitted on SCC alone would refer everyone.
- **Consequence:** the guarantee is fitted on all calibration cancers pooled (MEL 251 + BCC 152 + SCC 37). SCC-specific miss rates are **descriptive**, always shown with their interval and n, and are never claimed to meet 5% alone. The preregistration (Task 15) must say so.
