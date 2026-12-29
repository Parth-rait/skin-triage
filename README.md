# Does the promise hold?

**A skin-cancer triage tool can promise to miss at most 5% of cancers, with 90% confidence. We set that promise on dermoscope images and tested it, unchanged, on a new camera, a new country and a new hospital.**

On the familiar images it held: 2.5% of cancers were missed. On ordinary clinic photos of the very same lesions it broke: 16.9% were missed, and 41% of melanomas.

> **Research on public images. Not a medical tool.** Nothing here should guide anyone's care.

**See everything at once: [open the results site](https://parth-rait.github.io/skin-triage/).** It is one self-contained page with every result, the system architecture, an interactive version of the threshold rule and the test record. It contains no images of patients. To use it offline, download `skin-triage-site.html` from the [latest release](https://github.com/Parth-rait/skin-triage/releases/latest) and open it in a browser.

Archit Bhatia and Parth Rait · Plaksha University · December 2026

---

## The answers

The hypotheses and pass rules were frozen before the MILK10k, Brazil and MIDAS results were opened. P values are Holm-corrected for three tests; intervals are 95%.

| Question | Answer | What we found |
|---|---|---|
| **H1.** Does a new camera break the limit? | **Supported** (P < 0.001) | 574 of 3,287 cancers missed on clinic photos: **17.5%** (16.2 to 18.8%) |
| **H2.** Does correcting for Brazil's cancer mix restore it? | **Not shown** (P = 1.0) | Misses **rose** from 9.8% to 17.3% |
| **H3.** Does a skin-specific model hold up better? | **Not shown** (P = 1.0) | PanDerm 17.7%, DINOv2 16.9%, EfficientNet-B3 13.1% |

**Why DINOv2 shows 17.5% under H1 but 16.9% under H3.** H1 counts a cancer as missed when the quality check rejected its clinic photo, because a rejected photo is never referred: 574 of 3,287 = 17.5%. Every other comparison, H3 included, uses accepted photos only: 551 of 3,264 = 16.9%.

![Cancers missed by test set](reports/figures/fig1-test-sets.png)

*Figure 1. Cancers missed by the primary model (DINOv2) at its fixed threshold, among images the quality check accepted. Rose bars break the 5% limit. In MIDAS, 126 of 394 cancer photos at 15 cm were rejected; counting those as missed gives 38.6%.*

---

## How it works

![System architecture](reports/figures/architecture.png)

1. **Check.** A quality check measures size, blur, darkness and glare, then asks whether the image looks like a skin lesion. A failed image gets no score.
2. **Score.** A frozen image model turns the photo into numbers (DINOv2: 1,536). A logistic-regression classifier, five fits averaged, trained on 70% of ISIC 2019 lesions, turns them into a cancer score from 0 to 1.
3. **Decide.** The threshold λ is set once on about 440 confirmed ISIC 2019 cancers. The exact rule allows the largest number of misses r with P(Bin(n, 0.05) ≤ r) ≤ 0.10: for 440 cancers r = 15, so the 16th lowest cancer score becomes λ. At or above λ: refer. Below: monitor. With fewer than 45 cancers no promise is possible and everyone is referred.

The classifier and the threshold used ISIC 2019 only; nothing from Brazil, MIDAS or DDI played a part in any setting. The study's quality check also used some MILK10k images, which were kept out of every test.

### Two builds of one design

| | This repository | Study notebook |
|---|---|---|
| Job | Data, splits, scoring, the threshold rule, statistics and the study lock, with tests and reviews | Runs H1 to H3 and the further analyses end to end |
| Image models | DINOv2 ViT-B/14, PanDerm-Base, EfficientNet-B3, colour and texture, fine-tuned EfficientNet-B3 | DINOv2 ViT-B/14 (primary), PanDerm-Base, EfficientNet-B3, ConvNeXt-Base, MONET, colour and texture |
| Threshold | 440 ISIC 2019 cancers; λ = 0.136 for DINOv2 | 437 ISIC 2019 cancers after the quality check; λ = 0.148 |
| Quality check | Built and tested; switched off until its reference images arrive | On: six measures plus a skin-lesion check |
| Runs on | Plaksha HPC cluster (Slurm) | Jupyter notebook |

The study brief without patient photos is [`reports/paper/Study_Brief_So_Far.pdf`](reports/paper/Study_Brief_So_Far.pdf).

---

## What else we found

![Melanomas missed](reports/figures/fig2-melanoma.png)

*Figure 2. Melanoma was hit hardest: 86 of 211 missed on clinic photos, against 4 of 214 through the dermoscope. The 5% promise covers all cancers together, so it can hide a failure on one type.*

![Camera or threshold](reports/figures/fig3-camera-or-threshold.png)

*Figure 3. Camera or threshold? With one fixed threshold the dermoscope also referred far more benign lesions (85% against 46%). Matched at 46% referred, the gap shrinks from 16.5 to 5.4 points (2.4 to 8.9). These matched thresholds are set on the test lesions, so they explain the gap; a clinic could not use them.*

![Brazil decomposition](reports/figures/fig4-brazil.png)

*Figure 4 (H2). In Brazil the images, not the cancer mix, caused the excess (percentage points relative to the 5% limit). The mix pulled misses down, so correcting for it made things worse: 9.8% became 17.3% with the standard correction and 25.0% with the exact one.*

![Local recalibration](reports/figures/fig5-recalibration.png)

*Figure 5. The repair works, at a price. Resetting the threshold on 45 or more local biopsy-confirmed cancers brought typical misses under 5% (median of 200 repeats), but then 62% to 79% of benign lesions were referred, and the limit still broke in 3.5% to 15.5% of repeats.*

**A second hospital (MIDAS).** Same biopsied lesions photographed three ways:

| View | Cancers | Photos rejected | Missed, rejected counted | Missed, accepted only | Benign referred |
|---|---:|---:|---:|---:|---:|
| Dermoscope | 404 | 4 | 2.0% | 1.0% | 90% |
| Clinic photo, 15 cm | 394 | 126 | 38.6% | 9.7% | 72% |
| Clinic photo, 30 cm | 397 | 294 | 77.3% | 12.6% | 80% |

**Stability.** Over 20 random re-divisions of ISIC 2019, the clinic-photo miss rate had a median of 8.9% (range 4.1 to 19.2%) and broke the limit in 18 of 20. Our 16.9% is near the high end, so both figures should be quoted.

---

## Every model

Each model at its own threshold, on images the quality check accepted (study notebook). **Bold:** above the 5% limit.

| Model | AUROC, ISIC | Missed: ISIC | MILK10k clinic | Brazil | MIDAS 15 cm | Benign referred: ISIC | MILK10k | Brazil | MIDAS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DINOv2 (primary) | 0.89 | 2.5 | **16.9** | **9.8** | **9.7** | 44 | 46 | 41 | 72 |
| PanDerm | 0.91 | 1.6 | **17.7** | 2.4 | 2.2 | 45 | 48 | 59 | 84 |
| EfficientNet-B3 | 0.88 | 4.1 | **13.1** | **6.2** | **7.5** | 47 | 72 | 63 | 86 |
| ConvNeXt ᵃ | 0.90 | 3.0 | 4.9 | **5.5** | **7.1** | 39 | 75 | 39 | 76 |
| Colour and texture ᵃ | 0.79 | **5.5** | 0.0 | 0.1 | 1.1 | 58 | 100 | 100 | 99 |
| MONET ᵇ | 0.90 | 2.7 | **13.1** | 5.0 | 1.5 | 42 | 51 | 52 | 85 |

ᵃ Additional model, not part of H3. ᵇ Added after the results were opened; overlap between MONET's training images and these test images has not been ruled out. Fine-tuning did not fix the camera problem either: DINOv2 with LoRA missed 16.8% on clinic photos, and a fine-tuned EfficientNet-B3 missed 3.2% only by referring 89% of benign lesions.

### This repository's pipeline on ISIC 2019

![AUROC with intervals](reports/figures/fig6-auroc.png)

*Figure 6. AUROC with 95% bootstrap intervals; 1,993 test lesions, 441 of them cancers.*

![Trade-off at every threshold](reports/figures/fig7-tradeoff.png)

*Figure 7. Lowering the threshold refers more people and misses fewer cancers. Rings mark each model's calibrated λ: DINOv2 missed 11 of 441 (2.5%), PanDerm 13, EfficientNet-B3 14.*

![The rule on 200 re-splits](reports/figures/fig8-repeats-dinov2.png)

*Figure 8. The rule on 200 random re-splits of ISIC 2019 (DINOv2): 37 of 200 measured miss rates landed above 5% (18.5%). Measurement noise alone puts about 14.8% there; the true rate is above 5% in 8.1% by design. On average 57.4% of lesions were referred. This checks the code; it does not show the promise survives new patients.*

### Reproducibility: two pipelines, written separately, agree

| ISIC 2019 test | AUROC, repository | AUROC, study | Missed, repository | Missed, study |
|---|---:|---:|---:|---:|
| **DINOv2** | **0.895** | **0.893** | **11 of 441** | **11 of 440** |
| PanDerm | 0.910 | 0.909 | 13 of 441 | 7 of 440 |
| EfficientNet-B3 | 0.878 | 0.877 | 14 of 441 | 18 of 440 |
| Colour and texture | 0.811 | 0.790 | 16 of 441 | 24 of 440 |

Both pipelines read the same 25,331 ISIC 2019 images and find the same 3,287 MILK10k cancers. Ranking agrees to within 0.002 for the three deep models. Missed counts differ by a few cancers because each pipeline draws its own split, threshold set and quality check; the two colour-and-texture baselines use different hand-made features.

---

## Tests

| | |
|---|---|
| Fast tests | **1,859 passed**, 3 skipped, 0 failed (cluster job 24946, fresh clones of the code in this repository) |
| Slow and real-data tests | **6 + 14 passed** |
| Planted bugs (mutants) caught | **92 of 92** |
| Tracked files checked clean | **263**: no patient images, data rows or personal paths |
| Independent rerun (job 25265, Archit's account) | 1,856 passed, 1 failed: the test needs commit `8d58b40` (tag `gate-fit-8d58b40`), which was missing from the GitHub copy |

![Tests per cluster run](reports/figures/fig9-tests.png)

*Figure 9. Fast tests passed at each full cluster run, labelled by Slurm job number.*

```bash
make test        # fast tests + tracked-file hygiene check
make test-slow   # simulations
make test-real   # checks on the real data files (Plaksha cluster only)
make figures     # redraws the study-flow and cancer-mix figures from checked files
```

The tests cover the exact rule (allowed misses, the right order statistic, the 45-cancer floor, bad scores refused), leaks (no lesion in two splits; a planted leak must raise an error; MILK10k images that duplicate ISIC 2019 are set aside), labels (an unseen diagnosis raises an error that names it; nothing is dropped silently), statistics (intervals, Holm correction, bootstrap, decomposition and power, checked by simulation) and hygiene.

---

## Find your way around

| To see | Go to |
|---|---|
| Everything, interactive | [the results site](https://parth-rait.github.io/skin-triage/), or `skin-triage-site.html` in the [latest release](https://github.com/Parth-rait/skin-triage/releases/latest) |
| The study brief, no patient photos | [`reports/paper/Study_Brief_So_Far.pdf`](reports/paper/Study_Brief_So_Far.pdf) |
| The figures on this page | [`reports/figures/`](reports/figures) |
| This repository's ISIC results, with sources | [`docs/RESULTS.md`](docs/RESULTS.md), [`registry/results/`](registry/results) |
| The study design | [`docs/spec/`](docs/spec), [`plan.md`](plan.md), [`registry/prereg.md`](registry/prereg.md) |
| Decisions and reviews | [`registry/decisions/`](registry/decisions), [`docs/SIGNOFF.md`](docs/SIGNOFF.md) |
| Data sources and licences | [`registry/data_cards/`](registry/data_cards) |

| Code | What it does |
|---|---|
| [`src/triage/data/`](src/triage/data) | Download, label map, duplicate removal, lesion-level splits |
| [`src/triage/scoring/`](src/triage/scoring) | Crop, frozen features, classifiers, quality check |
| [`src/triage/guarantee/`](src/triage/guarantee) | Exact threshold, reweighting, refer or monitor |
| [`src/triage/stats/`](src/triage/stats) | Intervals, tests, bootstrap, decomposition |
| [`src/triage/study/`](src/triage/study) | Study lock, power calculations |
| [`src/triage/figures/`](src/triage/figures) | Study flow, cancer mix, trade-offs |

## Data

| Dataset | Role | Cancers analysed |
|---|---|---|
| ISIC 2019 | Training, threshold, familiar-image test | 440 in the test set |
| MILK10k | New camera: each lesion photographed with a dermoscope and a clinic camera | 3,287 |
| PAD-UFES-20 | New country: Brazil, smartphone photos | 704 accepted |
| MIDAS | New hospital: dermoscope, 15 cm and 30 cm views | 394 to 404 per view |
| DDI | Skin tone, test only | 71 accepted |

Only counts, rates and charts appear in this repository and on the site: no patient images, Parquet files, checkpoints or DDI- or MIDAS-derived rows. Each dataset keeps its own licence and terms.

## Limits

- Research on existing public images, not a tool for clinical use.
- The size of the break depends on the model and the data split.
- Melanoma groups outside ISIC 2019 and MILK10k are small; skin-tone groups under 45 cancers cannot support any limit.
- The camera-or-threshold split, the 20 re-divisions, mixed-camera training and label-free warnings were added after the results were opened. They suggest; they do not prove.
- No biostatistician or dermatologist has reviewed this work yet. The code was written and reviewed by Claude agents under the authors' direction.

The results site is published from the latest release by `.github/workflows/pages.yml`; it is kept out of the repository itself because the repository's file check (`tools/check_tracked.py`) allows only text, PDF and paper-figure PNG files. It uses the Instrument Sans font under the SIL Open Font License 1.1.
