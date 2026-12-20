# Task 8: cancer counts by dataset, type, confirmation and skin tone

Date: 2026-12-20. Owner: Task 8 (label harmonisation). Status: **Task 8 implemented; not yet reviewed** (R8 pending).

Source: `src/triage/data/labels.py` (plan 3.3), run on the Plaksha cluster from a fresh clone of commit 804ab67 in job 23140 (script `~/skin-triage-run/task8/scripts/counts_job.py`, log `~/skin-triage-run/task8/logs/task8-fresh2-23140.out`). Earlier run with the same counts: job 23133. These are **aggregate counts only**; no rows, image IDs or lesion IDs are in this file.

Definitions used for every table:
- **Images** = rows after harmonisation and not excluded (`usable_for` is `all` or `train_only`).
- **Lesions** = unique `lesion_id` among those rows. ISIC images with no lesion ID count as one lesion each. PAD-UFES-20 lesions are keyed by (patient, lesion) (see the note on PAD).
- **Confirmed** = biopsy or histopathology (`diagnosis_confirm_type == histopathology`, or PAD `biopsed == True`). A lesion counts as confirmed if any of its images is confirmed.
- Actinic keratosis (AK) is a training-only negative (`y = 0`, `usable_for = train_only`), not a cancer.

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

MILK10k tone, by lesion (usable lesions; tone 0 = darkest, 5 = lightest; scale "milk", never merged with Fitzpatrick):

| Tone | MEL | BCC | SCC | AK | NONE |
|---|---:|---:|---:|---:|---:|
| 0 | 0 | 1 | 0 | 0 | 5 |
| 1 | 16 | 19 | 1 | 19 | 49 |
| 2 | 117 | 77 | 9 | 17 | 275 |
| 3 | 193 | 1,716 | 435 | 71 | 745 |
| 4 | 87 | 496 | 167 | 14 | 299 |
| 5 | 23 | 213 | 41 | 2 | 103 |

Tone 0 has only 6 lesions. The tone group bins are pending a decision (see below).

Unconfirmed MILK10k cancer lesions: 3 (BCC 2 at tones M:3 and M:4, SCC 1 at M:3). Their tone groups are small, so they do not change the confirmed tone picture.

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

**Note on PAD lesions:** `lesion_id` repeats across patients (1,641 distinct values; 1,891 distinct patient-lesion pairs, and 226 `lesion_id` values hold mixed diagnoses). The lesion key is therefore `patient_id|lesion_id`, giving **1,891 lesions, not the 1,641 in registry/data_access.md**. This needs a decision before Task 9 (leak checks).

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

## Labels needing human review

**PENDING_REVIEW labels: none.** Every raw label in the four public datasets matched a rule in plan 3.3 or an explicit table entry. No label was dropped or sent to PENDING_REVIEW.

Judgement calls to confirm (recorded in the code's mapping tables and the Task 8 report):
1. **Lentigo maligna** (Fitzpatrick17k, 83 images): mapped to MEL because plan 3.3 lists it there. The Task 8 brief listed it as an example of an ambiguous label. Reviewer to confirm.
2. **Diagnosis_3 missing** (ISIC 2019: 253 images; MILK10k: 126 images = 63 lesions): mapped to NONE only when diagnosis_1 is "Benign" and diagnosis_2 is one of five benign groups (vascular, fibro-histiocytic, inflammatory or infectious, benign-other, exogenous). Any other benign group raises. Needed to reproduce the planned NONE counts (15,988 and 1,476). Reviewer to confirm.
3. **MILK10k tone groups**: per-level groups `M:0` to `M:5`, with no pooling. Plan 3.3 gives only the example "M:0-1". The real bins are a scientific definition and are still open.
4. **PAD-UFES-20 lesion key**: `patient_id|lesion_id` (1,891 lesions) against plan 2.1's 1,641. Needs a decision.
5. **Fitzpatrick17k benign labels**: 103 benign or non-neoplastic labels mapped to NONE by explicit list. Each was checked against the file's `three_partition_label` (benign or non-neoplastic). The file has 114 distinct labels, all covered.
