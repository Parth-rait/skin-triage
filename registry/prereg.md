# Pre-registration: DRAFT

> **DRAFT. Not registered.** Nothing in this file binds anyone until (a) the supervisor has signed the decisions in section 15a with dates, (b) every item in section 15 is resolved or explicitly accepted, (c) the statistics reviewer has checked it, and (d) the commit is tagged `prereg-v1` as an annotated tag and uploaded to a public registry. Until then `make study` refuses to run (`src/triage/study/lock.py`). No tag has been created by Task 15.

- **Title:** Calibrated Deferral for Skin Cancer Triage Across Devices and Skin Tones
- **Authors:** Parth Rait, Archit Bhatia
- **Revision:** 2, 23 December 2026 (Task 15, statistics repair round). Revision 1 is `registry/prereg.md` at commit `2597890`, the head this task started from (the statistics-reviewed version is commit `ab1477f`). Section 20 lists every changed number.
- **Governing brief:** `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf` (version 2, 20 December 2026; sha256 71365b9517d52f4444abda6bf43f05858e36a06281cc782ed607b01055ce55f6). The brief outranks the plan. Its text was read on 23 December 2026 with PDFKit, and the wording in section 2 was checked against it.
- **Implementation plan:** `plan.md` version 4.0 (20 December 2026). Plan Parts 1 to 3, 5, 6, 11.3 and 12, and Tasks 15 to 20.
- **Signed decisions that bind this file:** `registry/decisions/` (dated files). Open decisions are in section 15.
- **Result files:** `registry/results/` (named in each section; section 19 gives the command, job and commit of each).

## 1. Guarantee

A lesion is referred if its cancer score is at least the threshold λ (`score >= λ`; a tie is referred). A miss is a biopsy-confirmed cancer whose score is below λ. With probability at least 1 − δ, the share of cancers missed is at most β, where β = 0.05 and δ = 0.10. With n calibration cancers, λ is the (r+1)-th smallest cancer score (0-indexed: `sorted[r]`), where r is the largest integer with P(Binomial(n, β) ≤ r) ≤ δ (`triage.guarantee.threshold.fit_threshold`). For n = 440, r = 15. Below n_min = 45 cancers no such r exists, so the group refers everyone (λ = −∞). The promise covers patients like the calibration data only.

## 2. Confirmatory hypotheses (word for word from brief v2)

These three are Holm-corrected as one family (section 10). The rules in italics are proposals that need the supervisor's approval (section 15).

- **H1 Device.** A threshold calibrated on dermoscopy misses more than 5% of cancers on clinical photographs of the *same* lesions (MILK10k; replicated on MIDAS). *The camera is named as a cause only if the paired dermoscopy-to-clinical comparison also shows a rise.*
- **H2 Why it breaks.** On a new population (Brazil, PAD-UFES-20) a significant part of the excess comes from a different *mix of cancer types*, not only from image appearance; reweighting calibration to the target mix removes that part. *Supported only if the mix raises misses and the repair works.*
- **H3 Models.** A dermatology foundation model (PanDerm) breaks the guarantee less than a general model (DINOv2) or a CNN (EfficientNet-B3). *Supported only if PanDerm beats both.*

The brief's evidence rules, which this file follows: one image per lesion in calibration and testing, biopsy-confirmed cancers only, a lesion-clustered bootstrap that refits the threshold each time, Wilson intervals, and every miss rate shown with its referral rate. Descriptive analyses (section 13) are not part of the family. If a test fails to show a break, the interval is reported, and the paper never says that the promise holds.

## 3. Data versions and checksums

The cluster paths are `~/skin-triage-run/` (scores, features, manifests) and `/scratch/$USER/triage/raw/` (archives). Checksums are sha256.

| Item | Version / file | sha256 | Source |
|---|---|---|---|
| Governing brief | `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf` | 71365b9517d52f4444abda6bf43f05858e36a06281cc782ed607b01055ce55f6 | this file |
| ISIC 2019 archive list | `registry/checksums/isic2019.tar.sha256` (in git) | see file | `registry/checksums/` |
| MILK10k archive list | `registry/checksums/milk10k.tar.sha256` | see file | `registry/checksums/` |
| PAD-UFES-20 archive list | `registry/checksums/padufes20.tar.sha256` | see file | `registry/checksums/` |
| Raw archive index (cluster) | `/scratch/parth.rait.pg26/triage/raw/SHA256SUMS.txt` | d0a91ea7dc2c4bf9ecef3f1f8aad9cf3dc3f52be512d6d576e2aeb3b20ba9738 | cluster |
| ISIC source split (registered) | `registry/splits/isic2019_source_seed0.csv` | ad22709022d90c20d13ea755064fdb8cc20680dcad800ed81286e81025272c3f | `registry/splits/SHA256SUMS.txt` |
| MILK10k target draw 0 | `registry/splits/milk10k_target_draw0.csv` | 1902f2d9bc0bd9a3f5e243e95b295f94a70cfe74e789aa2fd1fd6b5b33a70a4e | `registry/splits/SHA256SUMS.txt` |
| PAD-UFES-20 target draw 0 | `registry/splits/padufes20_target_draw0.csv` | 43748cb86078f8e4391b1e77a1efc123392903f04bae92f320b976362cdda34e | `registry/splits/SHA256SUMS.txt` |
| 200 target draws | `registry/splits/target_draws.sha256` | 6a1977531b0688fd6509368223bf54af7556e2d920c7fe26fb645f12fc540b19 | `registry/splits/SHA256SUMS.txt` |
| Split build report | `registry/splits/build_report.json` | e4a373b9d050cff1dbe070bed4356de9f9bd816a6adf29ecf08aafa56a81cc28 | `registry/splits/SHA256SUMS.txt` |
| Features v3 index | `~/skin-triage-run/features-v3/SHA256SUMS.txt` | fcad1ee24df11871e02a3a2b988eb3dc341e356244288d1754b84ada1495f851 | this file |
| Scores v3 index | `~/skin-triage-run/scores-v3/SHA256SUMS.txt` | fcdba4a127aa65642d2ab10286803ebd4a02b7b08dc9bb61405dac8e341daef9 | this file |
| Fine-tuned scores index | `~/skin-triage-run/scores-v3-finetuned/SHA256SUMS.txt` | 575ab41288613058a61eccf325e90d38e92336d50853e0962e1384e270bf6933 | this file |
| Fine-tuned manifest | `~/skin-triage-run/scores-v3-finetuned/MANIFEST.json` | 9fe2c43ec09db196b72eedf3f9537ab07946be9d8510686c4e9432040b8d9556 | this file |
| Fine-tuned checkpoints index | `~/skin-triage-run/task-13-finetune/ckpt-best/SHA256SUMS.txt` | b2ea12fb02d30c34d29a215382ee679886f014751a86a75fad4b324d2e7638b3 | this file |

The per-file hashes that the lock checks are in `registry/study_hashes.json`, which the code rebuilds (`triage.study.hash_registry`) whenever a registered file changes; this file refers to that file and does not repeat its count. The file-level sums above are the anchors a reader can check by hand.

**Data versions in use:** ISIC 2019 (25,331 images), MILK10k (10,480 training images = 5,240 lesions), PAD-UFES-20 (2,298 images), with the labels, duplicate rule and splits built in Tasks 8 and 9 (`registry/decisions/counts.md`). DDI and MIDAS are not in this data version: DDI is test-only and MIDAS access is not confirmed (section 15).

**Breach and repair (23 December).** The first hash job (24244) also hashed the 12 fine-tuned MILK10k and PAD-UFES-20 score files in `scores-v3-finetuned`. Their sha256 values are the ones in the index, and no value was shown, but the bytes were read, which decision 2026-12-23-18 forbids. The registry is now written by `triage.study.hash_registry` (the target checksums are copied and the files need not exist). The breach is disclosed in the Task 15 report.

**MILK10k has no patient identifier.** The MILK10k training metadata has no patient column (header read by `triage.study.report_numbers` task `milk` on the cluster, job 24786, `registry/results/h1_milk_header.json`). The split files' `patient_id` is blank in all 8,702 MILK10k rows (review-15 details, F11). Independence of MILK10k lesions across patients therefore cannot be checked, and the draft says so; lesions are the unit (section 15, C5).

## 4. Exclusions and the study flow

From `registry/splits/f1_study_flow.csv`, `registry/splits/build_report.json` (`excluded_by_reason`) and `registry/decisions/counts.md`:

- ISIC 2019: atypical melanocytic neoplasm 1, collision 2, contradictory duplicates 4 (2 pairs, pixel-identical). Source split: train 17,570, calib 3,943, test 3,811 (total 25,324).
- MILK10k: collision 32, melanoma metastasis 28 (excluded rows). MILK10k lesions also in ISIC 2019 (verified matches) are removed from the H1 test: 0 cancers removed beyond the lesion-ID rule; the cluster rule removes 5 BCC clusters (decision 09, F6).
- PAD-UFES-20: 26 images excluded as `contradictory_duplicate` (`build_report.json`; decision 2026-12-20-09, ruling 3). Those 26 are exactly the metadata rows absent from the draw-0 split (2,298 − 2,272). They include the 19 confirmed cancer images that section 8 counts as "not in the split". `counts.md` (line 177) calls the 10 groups behind them "patient-clusters"; they are duplicate clusters (section 8).
- Gate: every image first passes the quality gate (`gate.yaml`). The gate is still `not_ready` (Task 11). Whether gate-rejected cancers count as misses is open (section 15, M12).
- Actinic keratosis (AK) is a training-only negative: never a calibration or test row. Counting it as cancer is a sensitivity analysis (section 12).
- Unknown labels raise. Nothing is dropped silently.

## 5. Label map

Source: `src/triage/data/labels.py`, pinned by its sha256 **780c3105697292f507a283fbe1cd7c5ddf5f18dee2a8df8863c33bd6738143bd** (23 December 2026). The lock reads the copy at the tagged commit.

- `y = 1` for MEL, BCC and SCC; `y = 0` otherwise. Subtypes: MEL, BCC, SCC, AK (training negative only), NONE.
- ISIC 2019 and MILK10k use `diagnosis_3` (MEL: Melanoma NOS, in situ, invasive; BCC; SCC including keratoacanthoma; AK = solar or actinic keratosis). Judgement calls are listed in `registry/decisions/counts.md` (lentigo maligna; the diagnosis_3-missing whitelist). PAD-UFES-20 maps MEL, BCC, SCC, ACK, NEV and SEK by its own table.
- The label map is provisional until the human R8 reader signs it (section 15, M21).

## 6. Models and pipeline hashes

All frozen models use features-v3 and scores-v3. The fine-tuned model uses scores-v3-finetuned. Hashes are from each manifest (`~/skin-triage-run/scores-v3/<model>/manifest.json`, `features-v3/isic2019/<model>.manifest.json`). Commit of record for each: 75e313fdd51f44d7ac7022d4c1e404579e7e1393.

| Model | Role | pipeline_hash | head_fingerprint |
|---|---|---|---|
| classic (logistic, classic features) | comparator (the brief's colour-and-texture baseline; no part in H3) | 64ba2c624d3ab0cef26ca030ebb22ecfeb7b06cb9218b9b086553a1d3e491307 | 832694965479195699ee49449869b03d586a227e46c2671cf71ccf480c61b6c8 |
| DINOv2 ViT-B/14 (frozen, linear head) | main model (H1 and H2 test model proposal, section 15) | ea4e67dfca54534ec3c12a5903ee1cd476eff4b45923d1056b06440741cc6847 | 053694c9bd3076d60c5a929c02df742614e7d37d9e458b670826e8c23b84dddf |
| EfficientNet-B3 (frozen, linear head) | CNN comparator (H3) | 36c71a0d6b02185b15ab90f3bd0a2418af15ea83781ea582474e024a2d747887 | 24afbf914aaf5239d4605b846443ef80dc06ec3268041cfba83a4b5fd46e111d |
| PanDerm-Base (frozen, linear head) | dermatology model (H3) | 8c54c2b56d24ef68ef205d67b6f11b616b6e4cbb25091b9168cccfe68706183d | eb63dadd0c9b44ce0f333fb390570a1dfc39a74d87cf46c6b13aac441f94ef03 |
| EfficientNet-B3, fine-tuned (5 seeds; ensemble = mean probability) | separately reported (H3 note, not in the family) | ensemble 03ca7d5594872727d039de983f5a106d349dd679fda8393985d729e66dc006da | see `scores-v3-finetuned/MANIFEST.json` |

- Head recipe: `triage.scoring.heads.fit_heads` (C chosen from `C_GRID`, 1e-4 to 1e1, one per decade; five seeds; class-balanced weights). Heads are fitted on ISIC `train` only, never on `calib`, `test` or any target. The four head weights are saved read-only in `~/skin-triage-run/heads-v3/` (one `<model>.npz` each, with `SHA256SUMS.txt`). Refits reproduced each recorded fingerprint exactly (jobs 24534 to 24537), and the saved weights reload to the same fingerprints (job 24538). Their checksums are pinned in `registry/study_hashes.json`.
- Checkpoints for the fine-tuned model: `task-13-finetune/ckpt-best/seed{0..4}-best.pt`; full checksums in `ckpt-best/SHA256SUMS.txt`.
- Fine-tuned score = mean probability of the five seed models; per-seed numbers are reported beside it (review-13, ruling 4).
- PanDerm-Base weights: CC-BY-NC-ND 4.0, academic research only. Weights stay on the cluster and are never in the app (plan 2.5).
- A model's score is valid only if its `pipeline_hash` matches the one above. A mismatch is ABSTAIN (plan 5.4, step 3).

## 7. Threshold rule (H1, H2, H3)

- For each model: `λ = fit_threshold(score of confirmed ISIC calib cancers, one image per group)`, β = 0.05, δ = 0.10 (`triage.guarantee.threshold`; the same rule as `calibration_threshold` in `src/triage/figures/compute.py`, which the F3 tables use).
- Calibration rows: ISIC `calib`, `usable_for == "all"`, one image per duplicate group (the image with the smallest sha256(image_id)). Cancers: `y == 1` and biopsy-confirmed.
- The bootstrap receives only confirmed cancers as its calibration input. `triage.stats.inference.bootstrap` filters on `y == 1` and does not check confirmation, so the caller must pass the confirmed cancers only.
- Refer if `score >= λ`. A miss is `score < λ` for a confirmed cancer. A tie at λ is referred, so ties can only lower misses (decision 2026-12-23-17).
- Non-cancers (the biopsy rule, decision 2026-12-21-16, provisional): all usable non-cancers in calibration and test are kept for AUROC and referral rates. They do not change λ or any miss rate.
- Each model gets its own λ. Sharing one threshold between models is refused (Task 18, T18.3).
- Below 45 calibration cancers the threshold is −∞ and every row is referred. The calibration set has 440 confirmed cancers (251 MEL, 152 BCC, 37 SCC, `counts.md`), so the rule is pooled over types. Per-type rules are not used (section 15, M20).

## 8. Which rows count in each test

Ruling 1 (review-15): H1 and H3 use every eligible MILK10k cancer, as plan 2.1, 2.3 and T9.2 give. The draw-0 test half is a sensitivity analysis. This is open for the supervisor (section 15, M5).

**The PAD-UFES-20 unit (review-15 F5).** The 822 units used in revision 1 were called "patients"; they are duplicate clusters. The per-type count of duplicate clusters is 36 MEL, 646 BCC, 140 SCC, summing to 822, but only **821 distinct clusters** exist, because one cluster holds two diagnoses and is counted under both types. Table 8.1 gives every candidate counting unit. Two choices are open: the counting unit and the resampling unit (section 15, M4a and M4b). A **duplicate group** (the unit of "one image per group") is a connected component of verified duplicate links: two images share an archive lesion ID, or their perceptual-hash distance is at most 4 and their full-image SSIM is at least 0.96 (decision 2026-12-20-09, ruling 1; the cut is the minimum SSIM of synthetic resaves, rounded down). Contradictory components are excluded (ruling 3).

**Table 8.1. PAD-UFES-20 target units, draw-0 split (pool 1,115 images, test 1,157 images; eligible = confirmed MEL, BCC or SCC).** Shares use the per-type sum as the denominator. Mix term = Σ (π_t − s_t) × mr_t with the DINOv2 ISIC full-train source shares s and out-of-fold miss rates mr (section 18). Source: `registry/results/h2_pad_units.json` (job 24688) and the mix recomputation in job 24693 (`registry/results/h2_unit_mix_check.json`).

| Counting unit | MEL | BCC | SCC | Sum by type | Distinct | MEL share | Mix term |
|---|---:|---:|---:|---:|---:|---:|---:|
| Duplicate clusters (the registered split's `cluster_id`) | 36 | 646 | 140 | 822 | 821 (1 cluster holds two types) | 4.38% | −0.03297 |
| Lesion keys `patient_id\|lesion_id` | 36 | 646 | 141 | 823 | 823 | 4.37% | −0.03295 |
| Patients (per patient and type) | 36 | 508 | 129 | 673 | 639 patients | 5.35% | −0.03193 |
| Eligible images (split rows) | 52 | 833 | 185 | 1,070 | 1,070 | 4.86% | −0.03260 |
| Brief's 1,089 images (all confirmed cancer images, metadata) | 52 | 845 | 192 | 1,089 | 1,089 | 4.78% | −0.03260 |

- The 1,089 brief images include 19 images (12 BCC, 7 SCC) that are not in the draw-0 split. These 19 are among the 26 images excluded as `contradictory_duplicate` (section 4): the 26 rows absent from the split are exactly those excluded rows (`build_report.json`). Counting the brief's 1,089 would therefore count images that the build excluded as contradictory duplicates, which is why the eligible split is the default.
- Revision 1 wrote "lesions would be 833". 833 is the eligible BCC image count. The eligible lesion keys are 823 (table above).
- The brief-style image mix term is **less negative** than the cluster mix term (−0.03260 against −0.03297). Revision 1 said "slightly more negative"; that was wrong.
- Excluded rows in the split file: 1,202 rows with a non-cancer label (ACK, NEV, SEK); 0 cancer rows without biopsy confirmation (`h2_pad_units.json`, `excluded`).

| Test | Rows | Unit | Notes |
|---|---|---|---|
| H1 main (the only H1 p-value in Holm) | every eligible MILK10k cancer: draw-0 pool and test, usable, biopsy-confirmed, duplicate clusters removed (3,287 = 216 MEL, 2,422 BCC, 649 SCC), clinical photographs, DINOv2 | one image per duplicate group (decision 09, ruling 4), by smallest sha256 of the clinical image | λ comes from ISIC `calib` only, so no MILK10k row is used for fitting. **Order (requirement R16.1, section 16): clinical first, then one image per group.** |
| H1 descriptive, other models | the same rows | as above | not in Holm; same interval |
| H1 paired control | the same lesions, both cameras | the order of R16.1: first keep the clinical images; then take one clinical image per duplicate group (smallest sha256); then take the dermoscopic image of that same lesion (smallest sha256 among its dermoscopic images) | cluster bootstrap over lesions, λ refit each round (section 9.2). The pairing rule is open (section 15, M6). |
| H3 | the same eligible clinical rows, all three models (D3 proposal) | the order of R16.1, as for H1 main | per-model λ; paired bootstrap (section 9.6) |
| H2 Part A (mix) | ISIC `train` out-of-fold scores (direction check, section 18); after the tag, the PAD-UFES-20 target units | ISIC: one image per group; PAD: the counting unit chosen in M4a, resampled by the unit chosen in M4b | the PAD rows are evaluated, never fitted (below) |
| H2 Part B (repair) | the PAD-UFES-20 confirmed cancers per type in the chosen unit (draft unit: 36 MEL, 646 BCC, 140 SCC) | as for Part A | the statistic, the rule and the test form are open (section 15, M1 to M3) |
| Sensitivity: test half | the draw-0 test half of the MILK10k rows (1,655 cancers) | one per cluster | reported beside H1, never replaces it |
| DDI (dark-skin test, Task 19) | DDI, test only, thresholds fixed beforehand | image level | not available now |
| MIDAS replication | 15 cm and 30 cm photos separately, only if ≥ 100 confirmed cancers | per camera | not available now (section 15, M19) |

**Does any step fit on PAD-UFES-20 target rows? No.** The source threshold for H2 Part B is fitted on ISIC `calib` (and the repair re-weights that source calibration by the target mix). The target mix is a count of the PAD confirmed cancers per type, which is a summary of target labels, not a fitted model or threshold. If the supervisor prefers an estimated mix from the unlabelled target probabilities (`estimate_mix_em`), that step fits on target rows and is a plug-in with no guarantee (section 15, M14).

**Order of selection (requirement R16.1, review-15 F6).** The filter to the clinical camera comes first, then one image per group. The reverse order would put half the lesions on the dermoscopic photo. Task 16 must test this (T16.6, section 16).

## 9. Exact tests

Every bootstrap in this file uses the lesion (or duplicate cluster) as the resampling unit, refits the threshold in every round, and uses the p-value convention in section 9.5. Seeds and streams are in section 19.

**9.1 H1 main test (DINOv2).** λ from section 7 (ISIC calibration only). Rows: all eligible MILK10k cancers (section 8). `misses = count(score < λ)`, `n = 3,287` (proposal, M12), `p_H1 = binom_p(misses, n, β = 0.05)` (one-sided exact binomial, `triage.stats.intervals.binom_p`). This is the one H1 p-value in the Holm family. Verdict: `h1_verdict(p_holm, paired_low)`. The verdict sentence for H1 is "this threshold misses more than 5% of clinical cancers", because the exact test fixes λ from ISIC (review-15 details, F11). Over the whole procedure, threshold and test together, the false alarm is conservative: 2.71% at α = 0.05 and 1.91% at α = 0.05/3 (section 14.2). Independence of lesions is assumed, not checked (section 3). The other three models use the same test and are reported as descriptive results.

**9.2 H1 paired control (F4, revision 2).** Clinical miss rate minus dermoscopy miss rate, for the same lesions, with the same λ in each round.
- **Unit:** the lesion (one row per lesion after the pairing rule in section 8). A lesion's clinical and dermoscopic images form one pair, and a shared-photo cluster is one unit (decision 09; proposal, M6).
- **Refit:** in every bootstrap round the ISIC calibration cancers are resampled with replacement (440 draws), λ is refit with `fit_threshold`, the target lesions are resampled with replacement, and the paired mean `mean(clinical miss − dermoscopy miss)` is computed at that round's λ.
- **Rounds:** 10,000 (proposal, M7; review-15 F12; revision 1 used 2,000).
- **Bound:** the 2.5th percentile of the round values (proposal, M25; linear interpolation, `numpy.percentile`). The camera is named as a cause only if this lower bound is above 0 (`h1_verdict`).
- The grid of power under invented scores, which uses the same procedure, is in section 14.5.

**9.3 H2 Part A (mix term, registered form).** `mix = Σ_t (target share_t − source share_t) × ½ (mr_s,t + mr_t,t)` (`triage.stats.decompose`). Target miss rates come from the PAD-UFES-20 target rows, read only after the tag. Source rates come from ISIC test at the ISIC λ. This is the registered source. The direction check in section 18 uses ISIC train out-of-fold rates, a different source (review-15 details, B; section 15, M26). One-sided p (`one_sided_p`) on the bootstrap draws. Each round refits λ_ISIC by `fit_threshold` on the resampled ISIC calibration cancers, resamples the ISIC test cancers (source rates), the calibration cancers (source shares) and the target units, and recomputes π from the resampled target units (section 9.8; proposal, M26 for the source). Rounds and seeds as in 9.2 and section 19. The direction check in section 18 is a descriptive pre-tag version with 2,000 rounds (section 15, C11).

**9.4 H2 Part B (repair): the candidate statistics (open, decision 2026-12-23-20).** At the repaired threshold λ* = `fit_reweighted(source calibration scores, target mix π)` (the last grid point before the first grid point at which the mix-weighted Clopper–Pearson upper bound at δ/3 exceeds β; if the first grid point already fails, λ* = −∞ and everyone is referred; grid: 2,401 points, logit-spaced from −12 to 12, `triage.guarantee.reweight.GRID`, fixed before any data). Symbols per cancer type t:
- π_t target share (table 8.1, the chosen unit; redrawn each round, section 9.8); s_t source share of the ISIC calibration cancers (251, 152, 37 of 440; redrawn each round);
- b_t source miss rate at λ*, estimated on ISIC test (251, 153, 37 confirmed cancers, one per group);
- r_t target miss rate at λ*, estimated on the target units;
- β = 0.05; margin 1 point = 0.01 (proposal, M9).

| Option | Statistic | Threshold | Mix used | Target outcome used | Coefficient on the melanoma miss rate r_MEL | Coefficient on a shift shared by all types |
|---|---|---|---|---|---|---|
| **A** (the plan's statistic) | T_A = Σ ½(π_t − s_t) r_t + Σ ½(π_t + s_t) b_t − β (= mix + source slack) | λ* (target mix π) | π and s | yes | ½(π_MEL − s_MEL) = −0.263 | 0 (because Σπ = Σs) |
| **B** (the patients' miss rate) | T_B = Σ π_t r_t − β (= MR(target) − 5%) | λ* (target mix π) | π only | yes | π_MEL = +0.044 | +1 |
| **C** (the reweighted source) | T_C = Σ π_t b_t − β (no target outcome) | λ* (target mix π) | π only | no | 0 | 0 |

Identities (checked by unit tests in jobs 24529, 24689 and 24759): T_A = mix + source slack; T_B − T_A = appearance term Σ ½(π_t + s_t)(r_t − b_t); T_B = Σ π r − β.

- Test (both rules, at α = 0.05 and at 0.05/3): one-sided passes when (T̂ − 0.01)/SE ≤ −z_(1−α); TOST passes when, in addition, (T̂ + 0.01)/SE ≥ z_(1−α). SE is the plug-in delta-method SE: var = Σ w_t² r_t(1−r_t)/n_target,t + Σ v_t² b_t(1−b_t)/n_source,t, with w and v the coefficients above.
- **The registered form of the test is open** (section 15, M3). The plan's Task 17 form is a bootstrap with threshold refit. Section 14 simulates a Wald (normal) approximation of that test; it is labelled as an approximation and is not the registered form.
- Two worlds are simulated, and both are reported (section 14.3): the **natural world**, in which the true source rates are the repaired threshold's own rates (no imposed shift), and the **imposed-excess grid**, in which the true excess is set at values from −2 to +2 points.
- A run in which λ* refers everyone counts as a failure (p = 1, plan Task 17, T17.4). It is never dropped. No run in section 14 refers everyone.
- Appearance is the shift between the target and source rates. The repair does not claim to remove appearance, so B is stricter than H2's wording (decision 2026-12-23-20).
- **Estimand (proposal, M1; review-15 details, F14).** Part B asks whether, at the repaired threshold, the overall miss rate over all target cancers together is at most 1 point above 5%, with the statistic chosen in M1. It does not estimate a melanoma miss rate.
- **Decision 2026-12-23-20, correction (24 December).** Option B barely reacts to melanoma. At the repaired threshold's own slack (job 24760, strictest level), B passes 99.8% with no shift and 99.1% with melanoma +15 points, but 3.0% with every type +5 points and 0.0% with every type +10. Melanoma is 4.4% of the PAD units, so +15 points moves the overall rate by 0.66 points. **No option protects melanoma:** with 36 melanomas in PAD-UFES-20 (below 45), no melanoma promise can be made or tested there. The proposal (M1) is therefore: B decides; the melanoma miss count at the repaired threshold, with its interval, is printed beside it; and the verdict sentence covers all cancers together, never melanoma alone.
- The brief's 95–98% pass rate belongs to statistic A. Revision 1's 75% and 23% belonged to B and must not be compared with it (section 15, M24).

**9.5 H2 p-value and P-value convention.** `h2_p(p_mix, p_repair) = max(p_mix, p_repair)` (`triage.stats.inference`). For a bootstrap p-value: `one_sided_p(s) = (1 + #(s ≤ 0)) / (n + 1)`; `noninf_p(s, m) = (1 + #(s ≥ m)) / (n + 1)` (for "below the margin"). Verdict from `h2_verdict(p_holm, mix_low, mix_high)`. The mix interval is the 2.5th to 97.5th percentile of the bootstrap draws (linear). The p-value convention (1 + count)/(n + 1) is used in every test. With 2,000 rounds the decision at α = 0.05/3 is count ≤ 32, and the simulation error of a p-value near 0.0167 is 0.29 point; with 10,000 rounds it is 0.13 point (review-15 details, F12). The registered rounds are 10,000 (M7).

**9.6 H3.** PanDerm against DINOv2, and PanDerm against EfficientNet-B3 (frozen linear probes). Each model at its own λ, refit in every round, on the same lesions. Statistics: `D_DINO = MR_DINO − MR_PanDerm` and `D_EFF = MR_EFF − MR_PanDerm` (positive = PanDerm misses less); one-sided p for each (`one_sided_p`); **H3 p = max of the two** (both must hold). The bootstrap is paired: in every round one calibration index and one target index are drawn, and the same indices are used for all three models. No margin is stated in the plan; the margin is 0 (proposal, M10). The fine-tuned EfficientNet-B3 is a separate descriptive comparison, not in the family.

Referral rates are reported with every miss rate. A model can miss less by referring more.

**9.7 Bootstrap and simulation rounds.** The registered tests use 10,000 bootstrap rounds (proposal, M7; review-15 F12). Simulations of power use fewer rounds where stated in section 14, and each such number is checked against 10,000 rounds (section 14.6, H3 validation).

**9.8 Rules stated without gaps (review-15 re-review, ruling 2).**
- *Part A refit.* In every round Part A refits the ISIC threshold λ_ISIC = `fit_threshold` on the resampled ISIC calibration cancers (one per group, confirmed). This is the λ of section 7, not the reweighted λ*. Part A's source shares s come from the same resampled calibration cancers, and its source rates b come from the resampled ISIC test cancers at λ_ISIC. This replaces the wording of 19.1 for Part A (proposal, M26 for the source).
- *Target mix in each round.* The target shares π are recomputed from the resampled target units in each round, and that π is passed to `fit_reweighted` in Part B. The threshold and the statistic therefore use the same mix in every round (proposal, M3 with M4b).
- *Source shares.* s_t is the share of type t among the confirmed ISIC calibration cancers (251, 152, 37 of 440), resampled in each round. The test shares are not used for s (decision 2026-12-23-20 defines s in calibration).
- *Refer-everyone round.* If `fit_reweighted` returns −∞, or a type has no calibration cancers, the round's statistic is +∞ for every option. It is not below the margin, so it adds to the p-value's count, and it is never dropped (proposal, M27).
- *ABSTAIN rows.* A row that ABSTAINs (plan 5.4: missing score, feature or hash) stays in n of its table, is counted and reported, and is never imputed or dropped. In a miss rate an ABSTAINed cancer counts as a miss (proposal, M12).
- *Exact random call.* The stream is `rng = numpy.random.default_rng(0)` for the registered bootstraps. A resample of k units is `rng.integers(0, k, size=k)`, with replacement, as in `triage.stats.inference._draw_rows`. In each round the calibration draw comes before the target draw. The simulations in section 14 use `numpy.random.default_rng(seed)` as stated there.
- *Unit of the paired control.* The lesion: one clinical and one dermoscopic image of the same lesion form one pair, and a shared-photo cluster is one unit (decision 09; O-7, C1; proposal, M6).
- *Usable.* A MILK10k row is usable when its label-table flag `usable_for` is `all`, with a cancer label (MEL, BCC, SCC) for cancers or a non-cancer label for the negatives, and no collision or metastasis exclusion. A cancer also needs a biopsy-confirmed diagnosis; a non-cancer counts whatever its confirmation type (decision 2026-12-21-16, the biopsy rule; proposal, M18). For H1, a target lesion whose cluster contains any ISIC 2019 image is excluded (decision 09, ruling 7; section 5).
- *No verdict until all three p-values exist.* The H1 verdict needs the H2 and H3 p-values, because the Holm step (section 10) compares the three. No hypothesis is given a verdict before all three p-values are computed.

**9.9 Resampling by patient (M4b, review-15 ruling 3).** Thirty-four patients hold two cancer types among the eligible units (673 patient-type pairs minus 639 patients; `h2_pad_units.json`, `patient_composition`; job 24895). Per-type resampling and patient resampling therefore conflict: a patient drawn into the BCC stratum cannot be drawn independently into the SCC stratum. Two schemes, one for each M4b answer:
- *Patient scheme (proposal if M4b is patient).* Draw 639 patients with replacement, `rng.integers(0, 639, size=639)`, carry each drawn patient's units, and compute the per-type counts from the drawn units. A two-type patient contributes to both types. Shares, rates and the mix are functions of the drawn set, so the number of units per type varies by round. Options A to C use the same formulas. The Wald form of the patient scheme is the cluster-robust variance in section 14.7.
- *Unit scheme (if M4b is duplicate cluster).* Resample clusters within each type separately, which is exact per type. The one cluster that holds two types is counted under each type, as in table 8.1, so it is drawn once per type.

## 10. Holm family and order

Family: {H1, H2, H3}, m = 3, one-sided level α = 0.05.

Order: sort the three p-values ascending. Step i (i = 1, 2, 3) rejects if `p_(i) < 0.05 / (m − i + 1)` (strict, as implemented in `holm` and the verdict functions); stop at the first failure. The reported adjusted p is `min(1, (m − i + 1) × p_(i))` with a running maximum (`triage.stats.inference.holm`). Each verdict comes from its adjusted p.

The registered rule is the strict one, as implemented. An exact tie is not rejected; whether a tie is rejected is a technical decision (section 15, M8). The family is {H1, H2, H3} with m = 3: three tests, one each for H1, H2 and H3 (review-15 details, F14).

## 11. Verdict sentences

Only the sentences in plan 1.4 are used. H1 verdicts: `breaks_camera` (p_Holm < 0.05 and paired lower bound > 0), `breaks_cause_unclear` (p_Holm < 0.05 and paired lower bound ≤ 0), `not_shown`. H2 verdicts (proposal, M8): `supported`, `mix_made_safer` (mix upper bound below 0), `repair_not_shown`, `not_shown`. H3: "PanDerm breaks the guarantee less" only if the family rejects H3; otherwise "not shown". **What H3 can and cannot find, in one sentence:** with 80% power it can find a PanDerm advantage of about 5 to 10 points in miss rate at α = 0.05 (about 7 to 12 points at α = 0.05/3), and it cannot find a difference of 1 to 2 points (power about 0.5% to 5%); a null H3 shows only that no difference of that size was found, not that PanDerm is no better (section 14.6). The sentence holds for the invented grid with common shifts of 0.2 to 0.5. With no common shift (s0 = 0) the 80% point is about 4 to 5 points at α = 0.05 (reviewer's sweep, jobs 24860 and 24864; not a grid value of this draft).

**Problem in `h2_verdict` (review-15 F7; a supervisor decision; merged code is not changed here).**
- The label `repair_not_shown` is returned whenever the Holm step fails and the whole mix interval is above 0. It does not check whether the repair passed. A repair that passed Part B, with the H2 p-value failing only because the mix part is not significant, would still read "repair not shown".
- The levels are not consistent. The mix interval is a two-sided 95% percentile interval (9.5), the one-sided tests are at α = 0.05 or 0.05/3, and the Holm step uses 0.05. The levels must be stated and made consistent (section 15, M8).

## 12. Sensitivity analyses (Task 20)

Each is reported beside the main result. None may overwrite a main result (T20.2). Items marked (proposal) are not in the plan.

1. Actinic keratosis counted as cancer (`y = 1` for AK in calibration and test only).
2. β = 2% and β = 10% (T20.1: β = 2% refers everyone below 114 cancers).
3. Gate-rejected cancers counted as misses (section 15, M12).
4. Unconfirmed cancers included (`confirmed` ignored).
5. The 859 MILK10k lesions that overlap ISIC 2019 included, to show what the leak would have done (not a confirmatory result).
6. The draw-0 test half only (1,655 cancers) instead of all eligible cancers, for H1 (the test half was the first draft's choice).
7. Non-cancer rule: all usable rows versus the biopsy rule (decision 2026-12-21-16).
8. (proposal) H2 direction at the calibration sample size (440 confirmed cancers), in addition to the full ISIC train.
9. (proposal) Single draw versus the 200 target draws.
10. Melanoma alone, the co-primary safety endpoint (brief), with its interval (216 eligible melanomas). Section 13 gives the per-type curve result that governs how it is read.
11. (proposal) Each H2 statistic option (A, B, C) and the one-sided rule and TOST rule beside each other, so that the choice is visible in the paper.

## 13. Descriptive analyses

- Per cancer type (MEL, BCC, SCC): misses, cancers, miss rate with Wilson interval, referral rate. Every missed cancer of every type is shown. A type under 45 cancers carries the note "too few cancers for a promise of its own". No per-type threshold is used (section 15, M11).
- **Melanoma alone under one pooled threshold (F3, revision 2).** A pooled threshold does not protect melanoma by itself. Measured on ISIC `train` out of fold, with the per-type curves of each frozen model, at the pooled threshold λ fitted from the registered calibration counts (251 MEL, 152 BCC, 37 SCC):
  - the true melanoma miss rate averages **5.9% (DINOv2)**, 5.9% (PanDerm), 6.0% (EfficientNet-B3) and 6.0% (classic);
  - with **nothing changed**, the melanoma-alone test at α = 0.05 reports "melanoma above 5%" in **19.9% of runs for DINOv2** (21.2% classic, 21.3% EfficientNet-B3, 19.1% PanDerm); at α = 0.05/3 it does so in 11.3% (DINOv2);
  - revision 1 gave 1.2%. That figure came from an independent-cancer model that gives every cancer the same chance of a miss. It understated the false alarm about sixteen-fold. The exact value under that model is 1.24% (α = 0.05), kept for comparison only.
  - Source: `registry/results/h1_f3_melanoma.json` (job 24563; 10,000 runs; seed 20261223). The curves are plug-in empirical curves, so the estimates carry the sampling error of the out-of-fold sample.
  - Consequence: a melanoma result against 5% is only interpretable with its per-type calibration; the paper cannot say that melanoma is protected by the pooled promise (section 15, M11).
- Referral and miss rates by skin-tone group (Fitzpatrick I–II, III–IV, V–VI; MILK10k 0–1, 2–3, 4–5; decision 2026-12-20-06, provisional). The two scales are never merged. An unknown tone uses the lowest group threshold (plan 6.1).
- The label budget: the confirmed cancers a new clinic needs for referrals to reach a given level (Task 19 `label_budget`, k grid 45 to 400).
- Dark-skin test on DDI, test only, thresholds fixed beforehand. DDI is not available now.
- The mix term's sign and interval per model (section 18).
- F4: repeated calibrations on ISIC (decision 2026-12-23-17, provisional). Descriptive only. Its title and caption must say that the two halves come from one pool, so the figure checks the code and shows scatter; it is not evidence about new patients.

## 14. Power

Every number below is from a file in `registry/results/` and names the job that made it (section 19 gives the command). The H2 and H3 grids use invented scores. H1 uses the eligible counts and the ISIC source rates only. Monte Carlo runs use a fixed seed.

**14.1 H1 main test, DINOv2, all eligible cancers (n = 3,287), exact power** (`registry/results/h1_power.json`, produced by `triage.study.power`, job 24292; unchanged from revision 1):

| True miss rate | 6% | 7% | 8% | 10% |
|---|---:|---:|---:|---:|
| α = 0.05/3 (Holm first step) | 66.0% | 99.7% | ≈100% | 100% |
| α = 0.05 | 80.5% | 99.9% | 100% | 100% |

Melanoma alone (n = 216): α = 0.05/3: 36.8% at 8%, 75.4% at 10%; α = 0.05: 56.4% and 87.9%. Sensitivity (test half, 1,655 cancers, α = 0.05): 52.7% at 6%, 95.5% at 7%. Counts: `registry/results/h1_counts_and_isic_rates.json` (job 24241); scenarios: `registry/results/h1_scenarios.json` (job 24304). The plan's 2.3 check is `registry/results/h1_power_check.txt` (job 24242).

**14.2 False alarms when nothing has changed (exact, not simulated).**
- Threshold's own sampling, all eligible cancers (n = 3,287), iid model, exact at α = 0.05 and α = 0.05/3 (n_cal = 440, r = 15): **2.71%** and **1.91%**. Revision 1 gave 2.4% by simulation (SE 0.15).
- Melanoma alone (n = 216), iid model: 1.24% at α = 0.05 and 0.39% at α = 0.05/3 (understated; section 13 gives the per-type value).
- Null boundary (true miss rate exactly 5%): all eligible cancers 4.73% (α = 0.05) and 1.65% (α = 0.05/3); melanoma alone 4.45% and 1.27%. Revision 1 gave 4.7%, 1.7%, 4.5% and 1.3%, which these agree with to rounding.
- Only the cancer mix changed, to the eligible MILK10k mix (ISIC `train` out-of-fold per-type distributions as source and target, no appearance change, threshold drawn from 251/152/37 calibration cancers each run): rejection ≈ 0 for all four models (below 10⁻²²) (revision 1, Monte Carlo, `registry/results/h1_scenarios.json`, job 24304). The mix change lowers the standardised miss rate, so under these assumptions the mix change produces no false alarm. The earlier "26%" came from invented scores and is not reproduced.
- Sources: `registry/results/h1_f3_melanoma.json` (`exact_iid_threshold_sampling`, job 24563) and `registry/results/h1_null_boundary.json` (job 24752).
- `registry/results/h1_scenarios.json` holds revision 1's Monte Carlo version of the threshold-sampling false alarms (2.4%, 1.2%). It is superseded by the exact values above and kept only for the record.
- The exact tail is `power.threshold_sampling_exact`: the threshold's true miss rate is Beta(r+1, n−r), so the target misses are beta-binomial, and the false alarm is `betabinom.sf(k−1, n_target, r+1, n_cal−r)`.

**14.3 H2 Part B: the three options at the repaired threshold's own slack (the natural world).** This is the main H2 table.

- **The natural world.** No shift is imposed. The true source rates at λ* are F_t(λ*) (invented Beta curves MEL Beta(2,2), BCC Beta(4,1), SCC Beta(2,2); the registered calibration counts 251/152/37 fix λ*). Appearance shifts are then added to the target rates: melanoma only (+2, +5, +10, +15 points) or all types (shared, +2, +5, +10, +15 points). Source rates are estimated from 251/153/37 ISIC test cancers and target rates from the target units; both binomial samples are simulated.
- Test: the Wald form in section 9.4 (an approximation of the registered bootstrap; M3).
- 10,000 runs per table, SE at most 0.5 point. Refer-everyone runs: 0 in every table. Clipped source rates: none in the natural world.
- Source: `registry/results/repair_natural_power.json` (job 24760, 822 units), `repair_natural_power_scale152.json` (job 24761, 1,250 units), `repair_natural_power_scale300.json` (job 24762, 2,466 units), `repair_natural_power_scale600.json` (job 24763, 4,932 units). Full tables: `registry/results/h2_natural_tables.txt` (job 24772).

Pass rate, one-sided, α = 0.05, draft unit (822 target units); the true statistic at the repaired threshold is in brackets, in points:

| Appearance | A (plan statistic) | B (patients' miss rate) | C (reweighted source) |
|---|---:|---:|---:|
| none (true A −3.75, B −3.75, C −3.75) | 0.952 | 0.999 | 0.988 |
| melanoma +5 (true A −5.1, B −3.5) | 0.975 | 0.999 | 0.985 |
| melanoma +15 (true A −7.7, B −3.1) | 0.997 | 0.996 | 0.987 |
| shared +2 (true B −1.8) | 0.942 | 0.941 | 0.986 |
| shared +5 (true B +1.3) | 0.925 | 0.073 | 0.986 |
| shared +10 (true B +6.3) | 0.879 | 0.000 | 0.987 |
| shared +15 (true B +11.3) | 0.822 | 0.000 | 0.988 |

- At α = 0.05/3 (strictest Holm level), A is 0.916 with no appearance and 0.989 with melanoma +15 (B 0.998 and 0.991; C 0.973 to 0.978 in every row of the table).
- **TOST passes 0.000 in every cell at 822 and 1,250 units**; at 2,466 units it is at most 0.005 except for B under shared +2 and +5 (0.031 and 0.082); at 4,932 units it is at most 0.116 (B, shared +5).
- The one-sided size at the boundary (B = +1 rows of the imposed grid) is 6.8% for B and 8.7% for C at α = 0.05 (`registry/results/repair_power.json`, job 24544); the Wald form is therefore slightly anti-conservative there.

**What this table says, plainly (for M1 and M2).**
1. At the repaired threshold's own slack (about −3.75 points: the repair refers more than the 5% promise needs), **all three options pass the one-sided check in 95% to 100% of runs** for every melanoma appearance up to +15 points. The check therefore does not detect melanoma appearance at all.
2. **Option B also passes nearly always with melanoma +15 (99.6%)**, because a melanoma appearance of +15 points adds only 0.66 points to the patient miss rate (melanoma is 4.4% of the PAD units). B is blind to the melanoma part of the excess and sees only a shared appearance from about +5 points.
3. **Option A passes more with a larger melanoma appearance**, because its true value falls (from −3.75 to −7.7 points at +15). A rewards missed melanomas, which is decision 2026-12-23-20's point.
4. **Option C is blind to appearance by design** (98.8%).
5. TOST passes in no cell at 822 or 1,250 units, and in at most 12% of runs in any cell reported here.

**The imposed-excess grid (secondary).** The same procedure with the true excess of C set at g points (the reweighted source miss rate minus 5%) and the other options' truths following from the appearance term. This shows how the options behave when the source is closer to 5%. Source: `registry/results/repair_power.json` (job 24544), `repair_power_scale152.json` (job 24545), `repair_power_scale300.json` (job 24546); imposed pivots `registry/results/h2_imposed_pivots.txt` (rebuilt by job 24786).

| Option | Appearance | g = −2 | g = −1 | g = 0 | g = +1 | B = +1 (size) |
|---|---|---:|---:|---:|---:|---:|
| A | none | 0.674 | 0.336 | 0.132 | 0.044 | 0.040 |
| A | MEL +15 | 0.976 | 0.891 | 0.739 | 0.525 | 0.665 |
| A | shared +15 | 0.410 | 0.218 | 0.108 | 0.044 | not generated |
| B | none | 0.998 | 0.885 | 0.403 | 0.072 | 0.068 |
| B | MEL +15 | 0.963 | 0.590 | 0.144 | 0.012 | 0.070 |
| B | shared +2 | 0.402 | 0.071 | 0.005 | 0.000 | 0.069 |
| C | none | 0.808 | 0.501 | 0.243 | 0.086 | 0.087 |
| C | MEL +15 | 0.805 | 0.499 | 0.243 | 0.090 | 0.174 |

- The imposed grid's g = −2 rows contain clipped source rates in 1.2% to 1.7% of runs (a rate set to 0; the realised truth is in the JSON as `truth_mean`). At g = −1 the share is 0.01% to 0.05%. No other row is clipped.
- **Why the two worlds differ.** The imposed grid starts at g = −2, but the repaired threshold's natural slack is about −3.75 points, so the natural world sits outside the grid. Both are reported.
- **Agreement with decision 2026-12-23-20's figures. The correction quotes, at the strictest level, for A, B and C: 91.6%, 99.8%, 97.6% (nothing); 98.9%, 99.1%, 97.8% (melanoma +15); 86.2%, 3.0%, 97.6% (every type +5); 77.3%, 0.0%, 97.6% (every type +10). The rows of job 24760 give the same values (section 14.3, α/3 column).** That decision quotes about 97% for A when nothing is wrong (review job 24457, strictest level) and 99.7% with melanoma +15. Our A at the strictest level gives 91.6% and 98.9%. The difference is the source sampling that our statistic includes (ISIC test counts are random in every run); the reviewer's version held the source rates fixed.

**14.4 Sample size.** Natural-world figures at each size and the imposed-grid crossings (`registry/results/h2_natural_tables.txt` and `registry/results/h2_h3_crossings.txt`, rebuilt by job 24786 from the jobs 24760–24763 and 24738):

| Target units | Natural world, A / B / C, one-sided α = 0.05, no appearance | TOST, natural, all options | Imposed grid: excess at which B first reaches 80% power (α = 0.05 / 0.05/3) |
|---|---|---|---|
| 822 (36/646/140) | 0.952 / 0.999 / 0.988 | 0.000 | −0.82 / −1.19 points |
| 1,250 (55/982/213) | 0.964 / 1.000 / 0.988 | 0.000 | −0.64 / −0.79 points |
| 2,466 (108/1,938/420) | 0.981 / 1.000 / 0.988 | ≤ 0.082 (B only, shared +5) | −0.28 / −0.56 points |
| 4,932 (216/3,876/840) | 0.987 / 1.000 / 0.990 | ≤ 0.116 | imposed grid not run at this size (the natural world was run, job 24763) |

- The revision 1 statement "about 1,250 clusters would be enough" is **withdrawn** as a general claim. What the table supports: in the natural world the one-sided check passes at 822 units already; the sample size changes the power only near the boundary, and at 1,250 units B has 80% power only if the true source excess is at least about 0.6 points below 5%. At the boundary itself (excess 0) B has 50% power at 1,250 units and 40% at 822.
- The sample size does not make the check discriminate: a larger n makes the check pass more often in the natural world, and TOST passes in no cell at 822 or 1,250 units.

**14.5 Paired camera control (F4, revision 2: registered bootstrap with refit).** Invented normal scores: dermoscopy z; clinical ρz + √(1−ρ²)w − δ (δ in SD units; δ > 0 means a camera that misses more). ISIC calibration: 440 cancers from the dermoscopy distribution. Target: 3,287 lesions. Rule: main one-sided exact test at α = 0.05/3 with the ISIC threshold, and the paired lower bound (2.5th percentile, proposal M25, over 10,000 bootstrap rounds, threshold refit each round) above 0. 3,000 runs per cell (SE at most 0.9 point). Source: `registry/results/camera_power.json` (jobs 24547 to 24552, rc 0 each).

| Camera shift δ (SD) | ρ = 0.5 | ρ = 0.7 | ρ = 0.9 |
|---|---:|---:|---:|
| 0.0 (false alarm, nothing changed) | 0.07% | 0.03% | 0.00% |
| 0.2 | 38.1% | 37.4% | 38.5% |
| 0.4 | 92.1% | 91.2% | 92.1% |
| 0.6 | 99.9% | 99.8% | 99.9% |

- Revision 1 (normal approximation of the bound) gave false alarms of 0.13%, 0.16%, 0.14% and powers of 37.7/37.3/37.6, 91.3/90.9/90.6 and 99.8/99.8/99.8 at δ = 0.2, 0.4 and 0.6. The grid was redone, so these are the registered values.
- The main test alone is at 2.1% false alarm at δ = 0; the paired bound alone is positive in 0.9% of runs at δ = 0 (ρ = 0.5). The bound adds little at δ = 0.2 (main test alone 38.3%).
- The first run of the grid did not pass the `alpha` argument into the rule; the default value was used in every run, so the numbers are unchanged. The path is now tested (`test_the_alpha_argument_reaches_the_pass_rule`; job 24759).

**14.6 H3 size and power on an invented grid (review-15 F8).** Three models. Calibration: 440 cancers per model, score N(0,1), shared lesion factor of correlation ρ. Target: 3,287 cancers per model with mean −(s0 + d_m); PanDerm d = 0; a larger d means that model misses more. Each model's λ is refit in every bootstrap round; one calibration index and one target index per round, shared by the three models. Test: section 9.6. Power is the rejection rate of "PanDerm beats both" at α = 0.05 and at α = 0.05/3, over 3,000 runs per cell with 1,000 bootstrap rounds per run (the registered test uses 10,000; see the validation below). Two values of s0 (0.2, 0.5) and two of ρ (0.5, 0.8) were run; no other values are reported. Source: `registry/results/h3_power.json` (jobs 24553 to 24557 and 24559 to 24562), H3 rows `registry/results/h3_power.json`.

| Scenario | Score shifts | α = 0.05 | α = 0.05/3 |
|---|---|---:|---:|
| Null: all three equal (size), ρ 0.5 to 0.8, s0 0.2 to 0.5 | d_dino = d_effnet = 0 | 0.33% to 0.90% | 0.00% to 0.10% |
| Partial null 1: PanDerm equal to DINOv2, EffNet 0.6 worse | d_dino = 0, d_effnet = 0.6 | 2.3% to 3.5% | 0.5% to 1.0% |
| Partial null 2: PanDerm equal to EffNet, DINOv2 0.6 worse | d_dino = 0.6, d_effnet = 0 | 2.3% to 3.5% | 0.3% to 0.9% |
| Alternative, d = 0.1 (miss-rate gap about 1.2 to 1.9 points) | d_dino = d_effnet = 0.1 | 4.2% to 5.0% | 0.5% to 1.1% |
| Alternative, d = 0.3 (gap about 4.2 to 6.2 points) | 0.3 | 42% to 63% | 20% to 37% |
| Alternative, d = 0.5 (gap about 8.1 to 11.5 points) | 0.5 | 91% to 99% | 76% to 93% |

- **Smallest difference with 80% power** (DINOv2 minus PanDerm true miss rate; `registry/results/h2_h3_crossings.txt`, job 24738), for s0 = 0.2 and 0.5 and ρ = 0.5 and 0.8: at α = 0.05, **5.4 to 9.6 points**; at α = 0.05/3, **6.9 to 12.0 points**. The worst cell is ρ = 0.5 with s0 = 0.5. Other s0 values are not reported.
- **What a null H3 means.** With PanDerm no better than both models, H3 is rejected in under 1% of runs at the strict level. A null result is therefore the likely outcome unless PanDerm misses about 5 to 12 points fewer than the comparators (depending on the cell). A null result means that the study did not show a difference of that size; it does not show that PanDerm is no better. The paper must say so, and the interval for the difference is what is reported.
- **Validation of the 1,000-round simulation against the registered 10,000 rounds** (ρ = 0.5, s0 = 0.2, d = 0.3, 300 runs; job 24572; `registry/results/h3_power_validation_rounds10000.json`): power 38.0% (SE 2.8) at α = 0.05 and 19.7% (SE 2.3) at α = 0.05/3, against 42.0% and 20.0% at 1,000 rounds with 3,000 runs. The difference at α = 0.05 (4.0 points) is 1.4 combined SE; no difference is claimed.

**14.7 H2 Part B with the target resampled by patient (M4b; review-15 ruling 3).** 639 patients (`patient_composition`, job 24895; 34 of them hold two types), the 822 duplicate-cluster units (draft unit 36/646/140), the natural world of 14.3, 10,000 runs, SE at most 0.5 point. Each patient's misses are drawn binomially over that patient's units of each type, independently given the rate (an assumption), and the target part of the SE is the patient-robust variance Σ_p (k_p − n_p r̂)² / (Σ n)² per type. Cross-type covariance from the two-type patients is not in the Wald SE (a limit). Source: `registry/results/repair_patient_power.json`, written by `report_numbers --task patientsim` on the units output (the same function ran in job 24896 before the move, and gives the same rows; the final-head rebuild is in the final job); table `registry/results/h2_patient_power_table.txt` (job 24897).

| Appearance | A one-sided α = 0.05 / 0.05/3 | B one-sided α = 0.05 / 0.05/3 | C one-sided α = 0.05 / 0.05/3 | TOST, all options, both levels |
|---|---|---|---|---|
| none (true slack −3.76) | 0.956 / 0.915 | 0.999 / 0.998 | 0.986 / 0.977 | 0.000 |
| melanoma +2 | 0.964 / 0.936 | 0.999 / 0.998 | 0.987 / 0.976 | 0.000 |
| melanoma +5 | 0.977 / 0.954 | 0.999 / 0.997 | 0.986 / 0.976 | 0.000 |
| melanoma +10 | 0.990 / 0.978 | 0.998 / 0.996 | 0.988 / 0.978 | 0.000 |
| melanoma +15 | 0.997 / 0.990 | 0.996 / 0.993 | 0.989 / 0.979 | 0.000 |
| shared +2 | 0.942 / 0.898 | 0.945 / 0.908 | 0.987 / 0.977 | 0.000 |
| shared +5 | 0.927 / 0.862 | 0.075 / 0.030 | 0.987 / 0.977 | 0.000 |
| shared +10 | 0.881 / 0.778 | 0.000 / 0.000 | 0.988 / 0.977 | 0.000 |
| shared +15 | 0.825 / 0.676 | 0.000 / 0.000 | 0.989 / 0.979 | 0.000 |

- Against 14.3 (822 units resampled one by one), the patient scheme moves the one-sided pass rates by at most about 1 point in the natural world (A none 0.956 against 0.952; B unchanged at 0.999; C 0.986 against 0.988), and TOST remains 0.000 in every cell at both levels.
- The sizes stay as in 14.3 at 822 units: TOST cannot pass with the repaired threshold 3.75 points below 5%, outside the margin, so more cases do not help (section 15, M2).

## 15. Open decisions

Section 15 holds every open item, in the order a meeting needs. **15a** items change a registered row, unit, test, verdict or claim. They are for **the supervisor** (15a.1: items to discuss, and items to confirm as a rule already in use) or **the human statistics reviewer** (15a.2: technical choices). **15b** asks questions that are not decisions: who checks, and how the work is presented. Each item keeps its number. Each states one question, the options, the proposal (an orchestrator proposal, not a choice; no agent chooses), and what it changes. Where a sentence of this draft depends on an open item, it says "(proposal, Mx)".

### 15a. Must be decided before registration

**15a.1 Supervisor: items to discuss (table; about half a page).**

| Item | Question | Options | Proposal | What changes |
|---|---|---|---|---|
| M1 | Which number does the H2 repair check test? Estimand: whether the overall miss rate over all target cancers together is at most 1 point above 5% (decision 2026-12-23-20; section 9.4) | A: the plan's statistic (mix plus slack); B: MR(target) − 5%; C: the reweighted source only | **B decides**, with the melanoma miss count and its interval printed beside it and a verdict sentence covering all cancers together. Consequences: A rewards missed melanomas (its weight on the melanoma rate is −0.26, so more melanoma misses lower A); B also fails when appearance is the cause, as a shared appearance of about +5 points does; C has no target outcome and so cannot see appearance | the Part B statistic, its power (14.3, 14.7), its verdict and the paper's sentence |
| M2 | Is the repair judged by the brief's TOST at ±1 point, or by one-sided 1 point with TOST beside it? (D2) | (a) TOST; (b) one-sided, TOST reported | (b) | under (a), H2 Part B is supported in **no cell** at 822 or 1,250 units. TOST fails because the repaired threshold sits about 3.75 points below 5%, outside the ±1 margin, so more cases do not help: the test passes only when the estimate is inside the margin, and the estimate is not (14.3, 14.4, 14.7) |
| M4a | What is one PAD-UFES-20 target unit? (review-15 F5: a supervisor choice) | duplicate cluster (822, 821 distinct); lesion key (823); patient (673 pairs, 639 patients); eligible image (1,070); brief's 1,089 images | duplicate cluster, for counting | counts, shares, mix term (−0.03297 / −0.03295 / −0.03193 / −0.03260 / −0.03260) and every H2 row |
| M5 | Does H1 use every eligible MILK10k cancer (3,287), or the draw-0 test half (1,655)? (ruling 1) | all eligible; test half | all eligible; H1 and H3 thresholds come from ISIC | the H1 and H3 rows: 80.5% at 6% vs 52.7% at 6% (α = 0.05) |
| M11 | Is melanoma alone a test, or only described? The pooled threshold reports "melanoma above 5%" in 11% to 21% of nothing-changed runs | (a) descriptive, with the per-type result beside it; (b) its own test with a per-type threshold; (c) its own test with the pooled threshold | (a) | the family (b adds a test) and the melanoma sentence |
| M12 | Do cancers rejected by the photo gate count as misses? (O-6) | (a) counted as misses; (b) excluded and reported | (a) | must be settled before H1's n is fixed (review-15 details, C); every miss rate moves by up to the rejected share (stop rule 10%) |
| M14 | If the cancer mix lowers misses, is that "mix made it safer, H2 not supported" (D1), or a second H2 test in the negative direction? | (a) report as mix made it safer; (b) test the negative direction | (a) (proposal, M14) | the family (b adds a second H2 test and p-value); the sign in 18.2 is provisional. Estimated target mixes (`estimate_mix_em`) would fit on target rows and carry no guarantee; whether to use them is a separate question for the supervisor |
| M16 | May H2 Part B say that the repair keeps the promise, given that the several-type proof (decision 2026-12-20-05) is not yet checked? | (a) yes, with the assumptions printed; (b) single-type only; (c) checked proof first | (a), with the reviewer's check (C13) before the tag | whether Part B may say "the repair keeps the promise" |
| M24 | Do the brief's figures that this draft changes stand, each with a dated decision? (review-15 details, F13) | accept each change with a dated decision; restore the brief's figure and say why | accept, each change dated in a decision file: H1 n 3,292 → 3,287; the brief's "mix-only up to 26%" is not reproduced (about 0 with ISIC curves); the brief's 95–98% belongs to A, not B | H1's n and the wording of the brief-based claims |
| M29 | Which dataset tests H3? (D3) | (a) MILK10k clinical photographs (the plan's proposal); (b) MIDAS, if access comes; (c) both | (a) | H3's rows, and whether H3 can run at registration |

Also to discuss, shorter (moved here from the technical list, because each changes what is claimed):
- **M8 H2 verdict labels, interval levels, Holm tie.** Keep the merged `h2_verdict` and change only the prose (options (a)), or change it (proposal, (b)): a separate label for "repair passed, Holm failed"; the mix interval at the level the one-sided tests use; an exact Holm tie not rejected. Changes the H2 verdict strings only. The Holm rule itself is strict, as implemented (section 10), and that is confirmed as a rule in use (C19 is merged into this item and no longer listed separately).
- **M10 H3 margin (O-10).** No margin (proposal) or a 1-point margin. Changes the H3 p-value and the power in 14.6.
- **M13 Models in the Holm family (O-25, O-26).** DINOv2 only (proposal) or all three frozen models for H1, a family of five: three H1 tests, H2 and H3 (review-15 details, F14). Changes the Holm thresholds and every verdict.
- **M15 Photo-gate cut-offs (decision 2026-12-21-15).** One cut-off set per reference group, with the joint 1% failure rate (proposal); one shared stricter set; per-measure rates. Changes which lesions are RETAKE or OUT_OF_SCOPE, and so every miss and referral rate.
- **M17 Sensor noise in the gate (D12).** Yes (proposal) or no. Changes the gate rejections and section 4.
- **M18 Non-cancer rows (decision 2026-12-21-16; O-15).** Biopsy rule (proposal: all usable non-cancers) or strict confirmed-only. Changes which rows enter referral rates and AUROC (strict: AUROC 0.70 to 0.85, not 0.81 to 0.91). Miss rates unchanged.
- **M19 MIDAS rows in calibration (O-3).** Test only (proposal) or also calibration. Changes whether a MIDAS row can set a threshold.
- **M28 Gate residuals (O-17).** Act (proposal: add a mean-luminance measure, decision 2026-12-21-15 option C, because a uniformly dark photo passes exposure) or accept as a recorded residual (a corrupt JPEG that still decodes is not integrity-checked). Changes the gate and the RETAKE rate.

**15a.1b Supervisor: confirm a rule already in use.**
- **M22 PAD lesion key (decision 2026-12-20-07; O-19).** `patient_id|lesion_id`, 823 eligible (proposal: confirm), or another key. Changes the lesion counts and the "one image per lesion" unit.
- **M23 Split rules (decisions 2026-12-20-08 and -09; O-18).** The 50/50 target split, source seed 0, and the duplicate rule (proposal: confirm), or a change. A change alters every split hash and row.

**15a.2 Human statistics reviewer: technical choices.**
- **M3 Form of the Part B test.** Bootstrap with threshold refit in every round (plan Task 17, proposal) or the Wald form used here for planning only. The merged `triage.stats.inference.bootstrap` cannot run Part B as written: its `fit` takes pooled scores, Part B needs scores by type, and `source_test` is never resampled. Task 17 must add the per-type resampling. Changes every Part B p-value and the power in 14.3, 14.4 and 14.7.
- **M4b Resampling unit for PAD-UFES-20.** Patient (proposal) or duplicate cluster; the two schemes are in section 9.9. Changes the bootstrap intervals and every Part A and Part B p-value. Changes the reviewer's power check as in 14.7 (639 patients rather than 821 clusters).
- **M6 Paired-control pairing.** The clinical image first, then the same lesion's dermoscopic image (proposal), or the smallest sha256 within each camera separately (revision 1; can pair two lesions in a shared-photo cluster). Changes the rows of the paired control.
- **M7 Bootstrap rounds.** 10,000 (proposal, review-15 F12) or 2,000 (plan Task 6). Changes the Monte Carlo error of every interval and p-value; the direction check stays at 2,000.
- **M9 Margin of the Part B statistic.** 1 point (proposal, the brief and plan) or another margin. Changes every Part B p-value and verdict.
- **M20 Per-type "refer everyone" (O-5, T14.3).** Groups only (proposal) or cancer types too. Changes the per-type table and figure F12.
- **M21 Label map (O-1).** Confirm the reader's decisions on lentigo maligna, the diagnosis_3 whitelist and the Fitzpatrick NONE entries (proposal), or change a label. A change alters counts, miss rates and the splits. Who checks the label map is asked in 15b (C20).
- **M25 Level of the paired bound.** The 2.5th percentile of the round values (proposal, a two-sided 95% lower bound) or the 5th percentile (one-sided 95%). Changes the camera verdict and its false alarm (14.5).
- **M26 Source rates for Part A.** ISIC test at the ISIC λ (proposal, section 9.3) or ISIC train out-of-fold (the direction check, section 18). Changes the Part A p-value.
- **M27 A type with no calibration cancers.** Refer everyone and p = 1 (proposal, stated here), or let the code's bound of 1.0 decide, which refers everyone silently. Changes the repair outcome for every target (review-15 details, C).

### 15b. Questions asked, and rules already in use

**Asked (the answer changes who signs off or how the work is presented).**
- **C10 (D8) Reviewers.** Who are the statistics reviewer and the second reviewer? Not yet named (review-06). Needed for review R15 and for M1 to M4b.
- **C12 Presentation of the two worlds.** Should section 14.3 present the natural world as the main H2 table, with the imposed grid secondary and the sizes in 14.4 (the proposal)?
- **C15 Target split fraction.** The 15% calibration rule stays (37 SCC, at least the 30 of plan 11.3). The 60/20/20 split is not used, because it applies only below 30 SCC (decision D6). Ask: confirm that 37 satisfies the rule.
- **C20 Who checks the label map?** The brief asks for a dermatologist to check the label map (section 5). Ask the supervisor who signs the label map: a dermatologist, or the supervisor's reader. Changes the label map (M21) and its counts.

**Rules already in use (confirm only).**
- **C1 (O-7) Camera pairing count.** Confirmed from labels: all 4,351 eligible MILK10k lesions have exactly one dermoscopy and one clinical image (`h1_counts_and_isic_rates.json`). The pairing rule itself is M6.
- **C2 (O-4, decision 2026-12-20-06) Skin-tone bins.** Fitzpatrick I–II, III–IV, V–VI and MILK10k 0–1, 2–3, 4–5. The M:0–1 group has fewer than 45 cancers and refers everyone. Changes only the skin-tone table.
- **C3 (O-16, decision 2026-12-23-17) F4.** Descriptive; title and caption as in section 13.
- **C4 (O-8, O-9) MIDAS and the tag.** MIDAS descriptive with no paired claim until its camera classes are defined; the tag is uploaded after tagging, because the anchor cannot catch someone who edits the tag and the anchor together.
- **C5 MILK10k independence.** Lesions are the unit; MILK10k has no patient identifier, so H1 and H3 cannot check patient-level independence (section 3).
- **C6 (moved to M28).** The gate residuals (O-17) are now M28, because they change the gate and the RETAKE rate.
- **C7 (O-13) Calibration variability.** Power reported with the threshold-sampling scenario (14.2); the shifted-population version waits for the tag.
- **C8 (O-23) Camera-rule shape.** The invented normal shape in 14.5 is an illustration only.
- **C9 (O-27) False-alarm figure.** The exact 2.71% beside the null boundary 4.73%, and the per-type melanoma figure in section 13.
- **C11 Direction check rounds.** 2,000 bootstrap rounds, descriptive and not registered (section 18).
- **C13 Several-type proof checker (M16).** The statistics reviewer checks the fixed-grid proof before the tag.
- **C14 H3 simulation rounds.** 1,000 rounds per run in the grid; the 10,000-round validation (14.6) is the check.
- **C16 (O-11) Test half.** Sensitivity analysis 6 in the all-eligible choice (M5); confirm that the test half is reported beside H1.
- **C17 (O-12) Single draw versus 200 target draws.** Sensitivity analysis 9; confirm it is reported beside the main result.
- **C18 (O-14) Power grids.** The H2, camera and H3 grids use invented, labelled assumptions; confirm that they are illustrations.

## 16. Stopping and missing-data rules

- **MIDAS absent or refused:** the MIDAS replication is reported as "not run". Nothing else is substituted. H1's replication clause is then not tested.
- **DDI absent:** the dark-skin test (Task 19) is reported as "not run".
- **A group with fewer than 45 cancers** (calibration): that group refers everyone, and the result says so. The group is not tested for a miss-rate claim.
- **(proposal) A target with fewer than 45 cancers:** the miss rate is reported with its interval, and no verdict is given.
- **A missing score, feature or pipeline hash:** the row is ABSTAIN (plan 5.4), counted and reported. It is never imputed or dropped silently. A file with a non-matching hash refuses the run (lock). So does a running package that differs from the pins in `env/freeze.txt`: every pinned package is checked, not only numpy and torch, and a package listed in both `env/freeze.txt` and `env/requirements-cluster.txt` with different versions refuses the run.
- **Bootstrap rounds:** no round is dropped. A round whose threshold refers everyone counts as a failure in the repair check (p = 1). In the direction check (section 18) an undefined round is dropped and counted; if fewer than 90% of rounds are defined, the run raises (`direction.direction_for_model`). The direction check drops undefined rounds, up to 10% of rounds, as coded in `direction.py`; revision 1 did not say so (review-15 details, C). A type with no calibration cancers refers everyone (M27). Half the calibration counts refer everyone in every run, with p = 1; revision 1 called these "undefined" (review-15 details, C).
- **No interim looks.** The study runs once after the tag. A repeat run after a bug fix is a deviation (section 17).

**Requirements for Task 16 (review-15 F6).**

- **R16.1 Order.** For the H1 main test, the H1 paired control and H3: first keep the clinical images; then take one clinical image per duplicate group (smallest sha256); then, for the paired control, take the dermoscopic image of that same lesion. The order is "clinical camera first, then one image per group". Reversing it puts half the lesions on the dermoscopic photo.
- **T16.6 (test to write in Task 16, `tests/study/test_h1.py`).** Given a frame with (a) one lesion holding one dermoscopic and one clinical image, (b) one duplicate group holding two clinical images and one dermoscopic image, and (c) one lesion holding only dermoscopic images: the selection returns only clinical rows; returns exactly one row for group (b), the clinical image with the smallest sha256; returns no row for lesion (c), which is counted as excluded (it has no clinical photo); and the dermoscopic image of lesion (a) is the one paired with its clinical image. A reversed order fails this test.

## 17. Deviations

A deviation is any change, after the tag, to: a threshold rule, β, δ, n_min, a label, a split, a feature or score file, a hash, a head, a checkpoint, a row rule (section 8), a test (section 9), the Holm order (section 10), or a sensitivity or descriptive analysis. Each deviation is logged in `registry/decisions/deviations.md` with the date, the reason, the approver, and the outputs that changed. A rerun that differs from this file is a deviation even if the numbers agree. `make study` refuses any run whose inputs differ from the tagged hashes.

Before the tag, changes are made to this DRAFT and each is dated in a decision file.

**The H2 and H3 statistic functions are written, tested, reviewed and registered before the tag (review-15 re-review, ruling 6).** Once M1 to M4b are decided, the functions that compute the H2 statistics (options A, B and C; Part A; Part B with the chosen resampling) and the H3 statistic (the paired bootstrap of 9.6) are written, tested, reviewed and registered in the tagged code before the tag. Writing them afterwards would make every choice in them a deviation. The studies themselves run only after the tag. Until then the functions in `src/triage/study/power_*.py` are simulation code; they are not the registered statistics, and no result from them is a registered result.

## 18. Pre-tag results (Task 15 draft; aggregates only; no target miss rate)

Every number below comes from a file in `registry/results/` or from the job named there. No MILK10k or PAD-UFES-20 score was read. The H2 numbers use ISIC `train` out-of-fold scores and PAD-UFES-20 label counts only. **No verdict on H2 is given before D1 (section 15a, M14) is signed.**

**18.1 H2 direction check (mix term; negative means the target mix would lower misses).** Source: `registry/results/h2_direction_<model>.json` (merge and direction jobs 24254, 24284, 24285, 24286; out-of-fold folds 24236–24240, 24258–24272). Interval: cluster bootstrap over ISIC train groups, 2,000 draws (section 15, C11), λ refit each round, and a multinomial redraw of the PAD counts (unit: the draft unit 36/646/140). Interval levels: 2.5th and 97.5th percentiles.

| Model | Operating point | λ | Mix term | 95% interval | Sign |
|---|---|---:|---:|---|---|
| DINOv2 ViT-B/14 | full train (2,055 cancers) | 0.1662 | −0.0330 | [−0.0450, −0.0233] | negative |
| DINOv2 ViT-B/14 | 440 cancers (calibration size) | 0.1471 | −0.0234 | [−0.0425, −0.0077] | negative |
| EfficientNet-B3 | full train | 0.1444 | −0.0349 | [−0.0471, −0.0253] | negative |
| EfficientNet-B3 | 440 cancers | 0.1215 | −0.0180 | [−0.0442, +0.0016] | unclear |
| PanDerm-Base | full train | 0.1420 | −0.0318 | [−0.0428, −0.0224] | negative |
| PanDerm-Base | 440 cancers | 0.1296 | −0.0221 | [−0.0493, −0.0083] | negative |
| classic | full train | 0.1924 | −0.0336 | [−0.0439, −0.0246] | negative |
| classic | 440 cancers | 0.1810 | −0.0316 | [−0.0459, −0.0104] | negative |

**18.2 What the sign means, under assumptions (provisional).** Under the draft unit, the PAD target mix has far more basal cell carcinomas (79%) and fewer melanomas (4%) than the ISIC calibration set (34% and 57%). The models miss melanomas most and basal cell carcinomas least in train, so on these assumptions the target mix would lower the expected miss rate by about 3 points. The sign of the mix term alone does not settle H2: the mix term can be negative while a positive excess comes from appearance. The mix term reaches zero when the target basal cell miss rate would be 15.4% (averaged form, other rates fixed), or 7.9% (source-only approximation) (review-15 details, F9). Assumptions:
1. The per-type miss rates measured in ISIC train carry over to PAD-UFES-20 patients (no appearance effect). This is the central assumption. If appearance changes miss rates by type, the sign can change. Only the registered test after the tag, with target scores, can measure that.
2. Out-of-fold train scores stand in for the calibration model's scores. λ is refit on the out-of-fold scores; the full train and the calibration-size operating points are both shown.
3. The target counts represent the target mix. The counting unit changes the mix term only slightly: −0.03297 (clusters), −0.03295 (lesion keys), −0.03193 (patients), −0.03260 (eligible images) and −0.03260 (the brief's 1,089 images) (table 8.1).
4. The uncertainty covers the threshold and the PAD counts, and the groups of ISIC train are resampled in the direction check. It does not cover the choice of model or the appearance term.
5. The repair (Part B) is judged on the statistic and rule decided in M1 to M4b. Section 14.3 shows the natural-world pass rates and section 14.4 the sizes.

Only if D1 is signed as option (a) would H2 Part A be reported as `mix_made_safer`, and H2 would not be supported on Part A. Before D1 is signed, no verdict on H2 is given (review-15 details, F9). **Outcome mapping when the registered test is run (proposal, M14 and M8):** a mix interval entirely above 0 gives `supported` or `repair_not_shown`, the Holm step deciding which; an interval entirely below 0 gives `mix_made_safer`; otherwise `not_shown`. This replaces the earlier sentence, which tied the result to the sign of an unregistered test. The H2 hypothesis wording stays as written in section 2. This is a finding for the paper only under the assumptions above and after D1.

**18.3 Source rates and sizes.** ISIC test, calibrated λ, per model (`registry/results/h1_counts_and_isic_rates.json`, written by `triage.study.power_run`, job 24241; revision 1): misses out of 441 cancers: DINOv2 11 (2.49%), EfficientNet-B3 14 (3.17%), PanDerm-Base 13 (2.95%), classic 16 (3.63%). The ISIC test per-type counts used in section 14 are 251 MEL, 153 BCC, 37 SCC.

**18.4 Other pre-tag results.** Melanoma per-type curve (section 13): `h1_f3_melanoma.json` (job 24563). MILK10k patient identifier: none (job 24786, `h1_milk_header.json`). Mix terms per counting unit (table 8.1): `h2_pad_units.json` (job 24688) and `h2_unit_mix_check.json` (job 24786). Null boundary: `h1_null_boundary.json` (job 24752; rebuilt by job 24786). PAD exclusions: `build_report.json` (`padufes20:contradictory_duplicate`: 26).

## 19. Reproducibility: seeds, streams, commands and rules

A stranger who reruns these commands gets the same numbers. Every stream is named here.

**19.1 Seeds and streams.**

| Item | Seed or stream | Order of draws within a run | Notes |
|---|---|---|---|
| ISIC source split | `seeds[0]` in `configs/study.yaml` = 0 | — | decision 2026-12-20-08 |
| Target draws (200) | `numpy.random.default_rng(numpy.random.SeedSequence([20261220, d]))`, d = 0 to 199 | — | decision 2026-12-20-08 |
| Direction check (section 18) | bootstrap `default_rng(0)`; multinomial PAD counts `default_rng(seed + 1)`; calibration-size subset: `default_rng(0)`, `choice` without replacement over the sorted row indices of the confirmed cancers, size 440, the other rows kept (`direction_run._direction_rows`; review-15 details, B) | per round: calibration resample, λ refit, target resample, PAD multinomial | `triage.study.direction`, `direction_run`; 2,000 rounds |
| F4 repeated calibrations | `SeedSequence([20261220, 4, r])`, r = 0 to 199 | — | decision 2026-12-23-17 |
| H1 paired control (registered) | `default_rng(0)` (plan Task 6 default) | per round: 440 calibration indices, λ refit, the target indices (n lesions), paired mean | 10,000 rounds; `triage.study.power_camera.paired_bootstrap` is the simulated form |
| H3 test (registered) | `default_rng(0)` (plan Task 6 default) | per round: 440 calibration indices (shared by the three models), then the target indices (shared), then λ and miss rates per model | 10,000 rounds; `triage.study.power_h3.paired_bootstrap` is the simulated form |
| H2 Part A (registered) | `default_rng(0)` (plan Task 6 default) | per round, in this order: calibration resample (cancers; gives λ_ISIC by `fit_threshold` and the source shares), ISIC test resample (source rates), target resample (units; gives the target rates and π), as in 9.8 | 10,000 rounds; not yet implemented (M3, M26) |
| H2 Part B (registered) | `default_rng(0)` (plan Task 6 default) | per round, in this order: calibration resample per type (gives λ* by `fit_reweighted` with the round's π, and the source shares), ISIC test resample per type (source rates), target resample per type or per patient (M4b; 9.9) | 10,000 rounds; not yet implemented (M3, M4b) |
| H1 power (section 14.1) | `SEED = 20261223`, 10,000 runs | exact (no stream) for the table; Monte Carlo checks with `numpy.random.default_rng(seed).binomial` | `triage.study.power` |
| Threshold-sampling false alarm (14.2) | exact, no stream | — | `threshold_sampling_exact` |
| H2 repair, natural world (14.3, 14.4) | `default_rng(20261223)`, one stream for all runs in a table | per run: calibration beta draws, then for each appearance in list order: source binomials (MEL, BCC, SCC), then target binomials | 10,000 runs; separate function from the imposed grid |
| H2 repair, imposed grid (14.3 secondary) | `default_rng(20261223)`, one stream for all runs | per run: calibration beta draws, then for each scenario in list order: source binomials, then target binomials | 10,000 runs; changing the list changes the numbers |
| Camera (14.5) | per cell `default_rng([20261223, round(1000 δ), round(1000 ρ)])` | per run: calibration normals (440), z (3,287), w (3,287), then one integer for the bootstrap seed | 3,000 runs, 10,000 rounds |
| H3 (14.6) | per cell `default_rng([20261223, round(1000 d_dino), round(1000 d_effnet), round(1000 ρ), round(1000 s0)])` | per run: u_c, e_c, u_t, e_t, then one integer for the bootstrap seed | 3,000 runs, 1,000 rounds (simulation) |
| F3 (section 13) | `default_rng(20261223)` | per run: the pooled draw (with replacement, by type), then the binomial | 10,000 runs |
| Percentiles | `numpy.percentile`, linear interpolation; intervals 2.5 and 97.5; the camera bound 2.5 | — | |
| p-values | `(1 + count) / (n + 1)` (`one_sided_p`, `noninf_p`); exact binomial `binom_p` | — | |
| Reweighted threshold grid | `GRID = expit(linspace(−12, 12, 2401))`, fixed before any data | — | `triage.guarantee.reweight` |
| Repair grid (imposed) | true excess g = −2, −1, 0, +0.5, +1, +2 points, and "B = +1" per appearance where its g is at least −3; appearances none, MEL +2/+5/+10/+15, shared +2/+5/+10/+15 | — | section 14.3 |
| Ties | a score equal to λ is referred (`score >= λ`); a miss is `score < λ` | — | decision 2026-12-23-17 |
| Rounding | none inside any computation; rates are shown to one decimal of a percent, power to 0.1 point; counts are integers. Section 18 shows four decimals; the JSON holds full precision (review-15 details, B) | — | |
| Dropped rounds | none in the registered tests; the direction check drops undefined rounds and raises below 90% defined | — | section 16 |
| Refer-everyone | λ = −∞ counts as a failure in the repair check (p = 1) and as "refer all" in every rate | — | section 16 |
| Software | Python 3.13.5 with numpy, scipy and pandas in `~/envs/triage`; the commit and job of each run are in the job log (`logs/*.out`, first line `HEAD <commit>`) | — | |

**19.2 Commands and jobs for each result file.** Module, arguments and job (all CPU jobs, account `general`, partition `rtx`, no GPU; all rc 0). Code history of the modules behind each file: `power_h3.py` and `power.py` are unchanged since `313fb14`; `power_repair.py` gained the natural-world function in `ca3cc3f` (the imposed grid is unchanged); `power_camera.py` changed only in `ca3cc3f`, where the `alpha` argument now reaches the rule (every earlier run used the default, so its numbers are unchanged); `power_f3.py` changed only its output (`2c89326`); `direction_units.py` changed in the PAD join (`e7a104c`).

| Result file | Command (module and arguments) | Job(s) |
|---|---|---|
| `repair_power.json` | `triage.study.power_repair --runs 10000 --pi-counts 36,646,140 --scale 1.0` | 24544 |
| `repair_power_scale152.json` | the same with `--scale 1.52` | 24545 |
| `repair_power_scale300.json` | the same with `--scale 3.0` | 24546 |
| `repair_natural_power.json`, `..._scale152`, `..._scale300`, `..._scale600` | the same with `--natural` and `--scale` 1.0, 1.52, 3.0, 6.0 | 24760, 24761, 24762, 24763 |
| `repair_patient_power.json` | `report_numbers --task patientsim` (639 patients, natural world, 10,000 runs, seed 20261223) | 24896 (first run, before the move to report_numbers) and the final-head rebuild |
| `camera_power.json` | `triage.study.power_camera --runs 3000 --rounds 10000 --seed 20261223 --deltas <two values> --rhos <one value>` (six jobs: δ pairs {0, 0.2} and {0.4, 0.6} for each ρ) | 24547 to 24552 |
| `h3_power.json` | `triage.study.power_h3 --scenario {null, partial_dino, partial_effnet, alt} [--alt-d d] --runs 3000 --rounds 1000` | 24553 to 24557, 24559 to 24562 |
| `h3_power_validation_rounds10000.json` | `triage.study.power_h3 --scenario alt --alt-d 0.3 --rhos 0.5 --s0s 0.2 --runs 300 --rounds 10000` | 24572 |
| `h1_f3_melanoma.json` | `triage.study.power_f3 --oof-dir <derived/task-15> --runs 10000` | 24563 |
| `h1_null_boundary.json` | `report_numbers --task null` (calls `power.exact_power` and `rejection_threshold`) | 24752 (first build), 24786 (module rebuild) |
| `h2_pad_units.json` | `triage.study.direction_units --pad-zip <raw zip> --split-csv registry/splits/padufes20_target_draw0.csv --direction-json registry/results/h2_direction_dinov2_vitb14.json` | 24688 |
| `h2_h3_crossings.txt` | `report_numbers --task crossings` (calls `power_h3.smallest_difference_80`; interpolates the B grid) | 24738 (first build), 24786 (module rebuild) |
| `h2_imposed_pivots.txt` | `triage.study.report_numbers --task pivots` (rebuilt) | 24753 (first build), 24786 (module rebuild) |
| `h2_natural_tables.txt` | `report_numbers --task natural` | 24772 (first build), 24786 (module rebuild) |
| `h2_unit_mix_check.json`, `h1_milk_header.json` | `report_numbers --task mix` and `--task milk` (mix terms from `h2_pad_units.json`; header line only) | 24693 (first build), 24786 (module rebuild) |
| `h1_power.json`, `h1_power_check.txt`, `h1_counts_and_isic_rates.json`, `h1_scenarios.json` (unchanged) | `triage.study.power`; `triage.study.power_run`; `triage.study.power_scenarios` (revision 1) | 24292, 24242, 24241, 24304 |
| `h2_direction_*.json` (unchanged) | `triage.study.direction_run` stages `oof-fold`, `merge`, `direction` | 24254, 24284–24286 (merge and direction); folds 24236–24240, 24258–24272 |

**Limit (resolved in revision 3).** The quoted text and JSON are rebuilt by `src/triage/study/report_numbers.py` (tasks crossings, natural, pivots, null, combine, mix, milk). Job 24786 ran it from the saved study output on commit 1ccdcc2, and reproduced the crossings, the null boundary and the mix terms exactly, with header wording the only difference. The earlier cluster helpers are superseded and their outputs did not change.

**19.3 Mutants.** The first mutant run (job 24751) killed 10 of 10 mutants on a green baseline (74 targeted tests passed at baseline). Each mutant changes one line and must fail the targeted tests:

| Mutant | Change | Result |
|---|---|---|
| M1 | A's weight on the target rate uses (π + s) | killed (5 failed) |
| M2 | B's weight uses the source share | killed (4 failed) |
| M3 | C's weight uses the target share | killed (4 failed) |
| M4 | TOST reduced to the one-sided rule | killed (1 failed) |
| M5 | the camera bootstrap does not refit λ | killed (2 failed) |
| M6 | the camera bound uses the 5th percentile | killed (2 failed) |
| M7 | H3 p-value uses min instead of max | killed (1 failed) |
| M8 | PAD clusters counted as the sum, not distinct | killed (1 failed) |
| M9 | F3 melanoma false alarm uses the BCC curve | killed (2 failed) |
| M10 | exact threshold-sampling tail off by one | killed (2 failed) |
| M11 | H3 uses a separate target index for each model | killed (1 failed) in job 24815, head 14e801f |

**19.4 Test and mutant jobs for revision 2 (for history; the current heads are in 19.6).** Red: `c3658f0`, 3 failures and 41 passed (job 24758). Green: `ca3cc3f`, 78 passed (job 24759). The final head and its suites, and the mutant run for M11, are listed in the Task 15 report.

**19.5 Revision 3 (24 December).** Tests for `report_numbers`: the red commit `1c32ff2` was committed but NOT run on the cluster before the implementation (a disclosed departure from the work cycle); the green run is job 24785 (8 passed, rc 0, on `1ccdcc2`). Rebuild of every quoted text and JSON file from saved output: job 24786 (rc 0, all seven tasks). The final head, its suites (make test, test-slow, test-real) and its mutants, including the four `report_numbers` mutants, are listed in the Task 15 report with their job IDs.

## 20. Changes from revision 1

Every changed number, old and new, with its source. "Old" is revision 1 (`2597890`), "new" is this revision.

| Item | Old (revision 1) | New (revision 2) | Source (new) |
|---|---|---|---|
| Threshold-sampling false alarm, all cancers, α = 0.05 | 2.4% (simulation, SE 0.15) | **2.71%** (exact) | `h1_f3_melanoma.json` (job 24563) |
| Melanoma false alarm with the threshold's own sampling | 1.2% | 1.24% exact (iid model), but the per-type value is **19.9%** (DINOv2) | `h1_f3_melanoma.json` (job 24563) |
| Null-boundary false alarms (all, α = 0.05 / 0.05/3; melanoma) | 4.7%, 1.7%; 4.5%, 1.3% | 4.73%, 1.65%; 4.45%, 1.27% | `h1_null_boundary.json` (job 24752) |
| Mean true melanoma miss rate at the pooled threshold | not stated | 5.9% (DINOv2) | `h1_f3_melanoma.json` (job 24563) |
| H2 repair, the old Q table (equal to option B with no appearance on the imposed grid), α = 0.05, g = −1 / 0 / +1 | 88.0% / 40.8% / 6.7% | 88.5% / 40.3% / 7.2% | `repair_power.json` (job 24544) |
| H2 repair at the natural slack, one-sided α = 0.05, no appearance: A / B / C | not computed | 95.2% / 99.9% / 98.8% (822 units) | `repair_natural_power.json` (job 24760) |
| H2 repair, TOST | 0% in every row | 0.000 at 822 and 1,250 units; ≤ 0.082 at 2,466 units (B only); ≤ 0.116 at 4,932 units | jobs 24760 to 24763 |
| "About 1,250 clusters would be enough" | stated | **withdrawn** as a general claim; section 14.4 gives the sizes | `h2_h3_crossings.txt` (job 24738); `h2_natural_tables.txt` (job 24772) |
| Camera false alarm, δ = 0 (ρ = 0.5 / 0.7 / 0.9) | 0.13% / 0.16% / 0.14% | 0.07% / 0.03% / 0.00% | `camera_power.json` (jobs 24547 to 24552) |
| Camera power at δ = 0.2 (ρ = 0.5 / 0.7 / 0.9) | 37.7 / 37.3 / 37.6% | 38.1 / 37.4 / 38.5% | same |
| Camera power at δ = 0.4 | 91.3 / 90.9 / 90.6% | 92.1 / 91.2 / 92.1% | same |
| Camera power at δ = 0.6 | 99.8 / 99.8 / 99.8% | 99.9 / 99.8 / 99.9% | same |
| PAD target counts (draft unit) | "822 patient clusters" (36 / 646 / 140) | 822 duplicate-cluster counts, **821 distinct clusters** | `h2_pad_units.json` (job 24688) |
| PAD lesion count | "lesions would be 833" | 823 eligible lesion keys (833 is the eligible BCC image count) | same |
| PAD resampling unit | not stated | open: patient or duplicate cluster (M4b) | section 15 |
| The 19 brief images "not in the split" | not explained | among the 26 excluded as contradictory duplicates | `build_report.json` |
| Mix term, brief's 1,089 images | "slightly more negative" than −0.0330 | **−0.03260, less negative** | job 24693 |
| Mix term, draft unit | −0.0330 | −0.03297 (unchanged in substance) | `h2_pad_units.json` (job 24688) |
| Bootstrap rounds, registered tests | 2,000 | 10,000 (direction check stays 2,000) | sections 9 and 15 |
| H3 power | not computed | 4.2% to 99.9% over the invented grid; 80% power at 5.4 to 12.0 points (s0 0.2 and 0.5 only) | `h3_power.json` (jobs 24553 to 24562); `h2_h3_crossings.txt` (job 24738) |
| Options A, B and C power | not computed (only the Q statistic, which is B) | section 14.3 (natural world) and the imposed grid | jobs 24544 to 24546, 24760 to 24763 |
| Melanoma and the pooled promise | "melanoma alone with its interval" only | per-type curve result in section 13 | job 24563 |
| Statement that MILK10k has patient IDs | not stated | none (no patient column) | job 24693 |
| Section 3, hash count | "77 entries" / "80 entries" | refer to the file, not a count (the file is changing) | this file |
| Section 4, PAD "patient clusters" | 10 patient clusters | 10 duplicate clusters (the `counts.md` wording is flagged) | `build_report.json` |
| H1 power and source-rate job IDs | not recorded | counts 24241, power 24292, scenarios 24304 (identified from file times and logs) | section 14.1 |
| M21, M22, M23 (label map, PAD key, split rules) | confirm only | **moved to 15a**: each changes registered rows or units | section 15 |
| M4b (PAD resampling unit) | not stated | new, open | section 15 |
| Items removed | the half-calibration repair rows (126/76/19 counts) | **removed**: not re-run in revision 2; reinstate if the supervisor asks | — |
| Items kept from revision 1 | the mix-only H1 result (≈ 0) | restored in section 14.2 | `h1_scenarios.json` (job 24304) |

Every other number in revision 1 (the H1 power table, the H2 direction check and the source rates) is unchanged.

**Revision 3 changes (24 December; review-15 details F9 to F14, sections B and C; decision 2026-12-23-20 correction).**

| Item | Revision 2 | Revision 3 | Where |
|---|---|---|---|
| M1 proposal | B decides, with A and the appearance term beside it | B decides; the melanoma count with its interval beside it; the verdict covers all cancers together | 9.4, 15a.1 |
| Verdict sentence for H1 | not stated | "this threshold misses more than 5% of clinical cancers" | 9.1 |
| Over-procedure false alarm | not stated | 2.71% and 1.91% at α = 0.05 and 0.05/3, conservative | 9.1, 14.2 |
| MILK10k patient_id | "no patient identifier" | blank in all 8,702 MILK10k rows (F11) | 3 |
| p-value convention | stated in 9.5 | plus rounds: 2,000 rounds give an error of 0.29 point at p ≈ 0.0167; 10,000 give 0.13 | 9.5 |
| Holm rule | ≤ in section 10, < in section 11 and in the code | strict < everywhere (as implemented) | 10 |
| H3 sentence | none | 5 to 10 points (α = 0.05) and 7 to 12 points (α = 0.05/3) found with 80%; 1 to 2 points not found | 11, 14.6 |
| Family | "family of six" | five for option (b) of M13 | 15a.2 |
| Duplicate group | used, not defined | defined (decision 2026-12-20-09) | 8 |
| Part B grid rule | highest passing point | last passing point before the first failure; refer everyone if the first fails | 9.4 |
| Part B estimand | not stated | overall miss rate over all cancers, against 5% plus 1 point | 9.4 |
| Part A source | not stated | ISIC test; direction check uses train out-of-fold (M26) | 9.3 |
| F9 pre-judgement | "the excess must come from appearance" | removed; tipping point 15.4% (averaged) or 7.9% (source only); no H2 verdict before D1 | 18.2 |
| Subset seed, rounding | not stated | default_rng(0); four decimals shown, full precision in JSON | 19.1 |
| Zero-calibration type; half counts | "undefined" | refer everyone, p = 1 (M27) | 16, 20 |
| Helper scripts | cluster-only | `src/triage/study/report_numbers.py`, job 24786 rebuilds every quoted file | 19.2 |
| Items moved | O-17 in confirm | M28 (must decide); O-1, O-19, O-18 in M21 to M23 (must decide) | 15 |
| New items | none | M24 to M28; C15 to C19 | 15 |
| Confirm numbering | C1 to C14 | C1 to C14 kept; C15 to C19 added | 15b |

**Revision 4 changes (24 December; review-15 re-review, rulings 1 to 8).**

| Item | Revision 3 | Revision 4 | Where |
|---|---|---|---|
| Open items in sentences | not tagged | tagged "(proposal, Mx)": n = 3,287 (M12), percentile (M25), Part A source (M26), estimand (M1), rounds (M7), margin (M9, M10), mix sign (M14) | 9.1, 9.2, 9.3, 9.4, 9.6, 9.7, 14.5, 15 |
| Mix-sign verdict | "no verdict before D1" only | mapping: entirely above 0 gives supported or repair not shown (Holm decides), entirely below 0 gives mix made it safer, otherwise not shown | 18.2 |
| Rules without gaps | scattered | Part A refit by λ_ISIC; π redrawn each round and passed to fit_reweighted; s from calibration; refer-everyone round is +∞ and counts; ABSTAIN stays in n; exact call `default_rng(0).integers(0, k, size=k)`; the unit of the paired control; "usable"; no verdict until all three p-values | 9.8 |
| Part A row in 19.1 | Part B wording | Part A and Part B rows match 9.8 and 9.9 | 19.1 |
| M4b, resampling by patient | open, no computation | 34 patients hold two types (673 patient-type pairs minus 639 patients; composition, job 24895); the patient scheme and the unit scheme; Part B power at 639 patients, both levels, options A to C; TOST 0.000 in every cell | 9.9, 14.7 |
| Patient count | not stated | 34 two-type patients (673 pairs minus 639 patients), settled; the reviewer's 39 was a slip | 9.9, 14.7 |
| Section 15 | one list, 23 then 29 items | discuss (table plus shorter list), confirm, technical; M8, M10, M13, M18, M28 moved to the supervisor; M22, M23 as confirm rules; C10, C12, C15 and the label-map checker asked (C20); C19 merged into M8 | 15 |
| M2 wording | "TOST fails" | "in no cell at 822 or 1,250 units", with the reason (the repaired threshold is about 3.75 points below 5%, outside the margin) | 15a.1 |
| M1 consequences | not stated | A rewards missed melanomas (weight −0.26); B also fails when appearance is the cause; C has no target outcome | 15a.1 |
| H3 sentence | for the grid | for the grid with common shifts of 0.2 to 0.5; with no common shift the 80% point is about 4 to 5 points at α = 0.05 (reviewer's sweep, jobs 24860 and 24864) | 11 |
| 4,932-unit row | "not reached on the grid" | the imposed grid was not run at this size; the natural world was (job 24763) | 14.4 |
| F9 citations for rounds | F9 | F12 | 9.2, 9.7, M7 |
| M14 note | missing in section 8 | the estimated-mix note moved into M14 | 8, 15 |
| M11 | "result in section 19.4" | killed (1 failed) in job 24815 on 14e801f | 19.3 |
| Section 17 | none | the H2 and H3 statistic functions are registered before the tag; the studies run after it | 17 |
