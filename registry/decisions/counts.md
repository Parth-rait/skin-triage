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
