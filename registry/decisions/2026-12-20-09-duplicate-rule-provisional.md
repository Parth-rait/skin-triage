# Decision 2026-12-20-09: what counts as a duplicate, and contradictory duplicates (PROVISIONAL)

- **Status:** PROVISIONAL orchestrator ruling. **Not approved by a human.** The supervisor must confirm or change it before Task 15 registers the split hashes. Rulings 3 and 4 also go to the human label reader (R8).
- **Gap in the plan:** plan Task 9 defines a duplicate as "perceptual hash within and across datasets, plus archive lesion IDs". It gives no distance and no check on the match. Plan 6.1 splits ISIC 2019 "by lesion".

## Evidence
Jobs 23243 (hashes), 23247 (evidence), 23249 (failed build), 23250 and 23253 (diagnosis), 23256, 23260 and 23262 (measurement). Script: `~/skin-triage-run/task9/jobs/measure.sh`. Output: `/scratch/$USER/triage/derived/dedupe_measure/measure.json`.

- **The hash alone over-matches.** At Hamming distance ≤ 4 it finds 2,637 pairs, of which 2,084 join different lesions. Chaining them built one group of 928 images from 390 lesions, and 76 groups with mixed diagnoses, so build 23249 stopped.
- **A pixel comparison separates copies from look-alikes.** SSIM on the full image:

| Pairs | SSIM |
|---|---|
| 1,000 synthetic resaves (500 ISIC images at half size q60 and quarter size q30) | minimum 0.9619, median 0.9951 |
| 2,084 cross-lesion hash matches | median 0.742, 95th percentile 0.870 |

- 39 of the 2,084 cross-lesion pairs reach 0.9619. The other four signals tested kept between 40 and 658 pairs at full recall.
- **Calibration cancers (confirmed lesions) under each rule:**

| Rule | MEL | BCC | SCC |
|---|---|---|---|
| A. Lesion ID only | 252 | 152 | 37 |
| B. Lesion ID plus verified pairs | 251 | 152 | 37 |
| C. Split by lesion, then drop straddling copies | 252 | 152 | 37 |
| D. Also join known ISIC patients | 250 | 152 | 37 |

- Job 23256 reported different numbers for rule D (505, 312, 71 in 25,280 groups). Jobs 23260 and 23262 gave the row above. The first is treated as a script error and is not used.
- **SCC is 37 under every rule, above the floor of 30, so D6 is not triggered.**
- Under rule A, 6 verified copies straddle a split (4 calib–test, 2 calib–train), so rule A fails T9.4.

## Ruling
1. **Duplicate:** two images are duplicates if they share an archive lesion ID, or if their hash distance is ≤ 4 **and** their full-image SSIM is ≥ **0.96** (the resave minimum, rounded down). This is rule B. Clusters are the connected components of those links.
2. **No silent chaining:** the build raises if verified links alone join more than 5 archive lesions into one cluster. None does today.
3. **Contradictory duplicates:** when a verified pair carries two different subtypes, the same pixels have two labels and neither can be trusted. **Both images are excluded** from every split with the reason `contradictory_duplicate`. No label is changed or picked. Other images of those lesions stay. The study flow (F1) counts these exclusions.
   - 15 such pairs are known, all pixel-identical: 2 in ISIC 2019 (`ISIC_0067502`/`ISIC_0067980`, `ISIC_0069013`/`ISIC_0071017`) and 13 in PAD-UFES-20, each within one patient. `measure.json` lists all of them.
4. **Consistent duplicates count once:** "one image per lesion" in calibration and testing (plan 6.1) applies to the duplicate cluster, so one photograph filed under two lesion IDs is never counted as two cancers.
5. **Unit of grouping stays as the plan says:** ISIC 2019 by lesion (now the duplicate cluster), PAD-UFES-20 by patient (decision 07), MILK10k and MIDAS by lesion, Fitzpatrick17k by duplicate cluster.
6. **ISIC patients:** only 369 ISIC patients are identified, and 30 of them have more than one lesion. Under lesion grouping, 16 of those span two or more splits.
   - The plan's unit for ISIC is the lesion, so the leak check does not raise for an ISIC patient. It **reports the count** in the build report and in `counts.md`.
   - (Update, review-09: the final build has **11** spanning patients, not 16. The count depends on the draw and the duplicate links. The build report gives the current figure.)
   - For every other dataset, a patient in two splits still raises `LeakageError`.
7. **Across datasets:** a target lesion whose cluster contains any ISIC 2019 image leaves the target test, as before. The build must report the H1 cancer count (MEL, BCC, SCC) both before and after verified matches are removed; T9.2 fixes only the count before (3,292).

## Limits
- The cut is the minimum of synthetic resaves at two sizes. It says nothing about copies that were cropped, rotated or recoloured. Those can still be missed.
- Hash recall on the same resaves is 100%, but the largest distance seen was 4, which is exactly the cut.
- The build therefore also reports how many cross-lesion pairs pass at SSIM 0.90, 0.93 and 0.95, so a reader can see how much depends on 0.96.

## What a human must decide
1. Confirm the duplicate rule (ruling 1).
2. Confirm that contradictory images are excluded (ruling 3), or say which label is right.
3. Choose whether ISIC should also be grouped by patient where the patient is known (ruling 6, rule D). It would cost about 2 melanomas in calibration, remove the 16 known straddling patients, and change the plan's unit.

Record the approver here.

## Update 2026-12-21 (orchestrator): ruling 3 applies to the verified component
Ruling 3 is applied to **verified duplicate components**, not only to directly matched pairs. If a verified component (verified links only, never lesion IDs) holds labelled images with two or more subtypes, **every labelled image in it** is excluded as `contradictory_duplicate`. This holds even when two of those images are linked only through a third copy, labelled or not, because they share the same pixels through that copy. Unlabelled or already-excluded rows can join a component, but their placeholder subtype is never counted.
- **Real-data effect today:** none. The same 15 pairs and 30 images are excluded as before; split files are byte-identical (review-09, job 23501).
