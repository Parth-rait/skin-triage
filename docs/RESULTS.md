# Results so far

**Research prototype only. Not for medical use.** As of 26 December 2026.

The performance results in sections 1 to 3 are all on ISIC 2019. The same dataset was used, with separate lesions for each step, to train the scoring layers and the fine-tuned model and to set the threshold. The three study questions, H1 to H3, have not been run by this repository's pipeline. The study notebook's answers are in the [README](../README.md) and the [study brief](../reports/paper/Study_Brief_So_Far.pdf).

## 1. The promise

Calibration used 440 biopsy-confirmed cancers. The exact rule lets at most 15 of them fall below the threshold. By design, the true miss rate then exceeds 5% in at most 10% of calibrations, for patients like those in ISIC 2019.

Test set: 1,993 lesions, 441 of them cancers.

| Model | Threshold | All cancers missed (95% interval) | Melanoma | Basal cell | Squamous cell |
|---|---|---|---|---|---|
| Colour and texture | 0.1773 | 16 of 441, 3.6% (2.2–5.8%) | 13 of 251 | 2 of 153 | 1 of 37 |
| EfficientNet-B3 | 0.1708 | 14 of 441, 3.2% (1.9–5.3%) | 13 of 251 | 1 of 153 | 0 of 37 |
| DINOv2 | 0.1363 | 11 of 441, 2.5% (1.4–4.4%) | 10 of 251 | 0 of 153 | 1 of 37 |
| PanDerm | 0.1407 | 13 of 441, 2.9% (1.7–5.0%) | 13 of 251 | 0 of 153 | 0 of 37 |

**Most missed cancers are melanomas.** The promise covers all cancers together. It does not promise 5% for melanoma alone. In this test set, DINOv2 missed 4.0% of melanomas and the other three models missed 5.2% each.

Source: [`h1_counts_and_isic_rates.json`](../registry/results/h1_counts_and_isic_rates.json)

## 2. The cost: people referred

Averages over 200 repeated random splits of the same ISIC pool.

| Model | Lesions referred | Cancers missed | Measured rates above 5% | Expected from chance |
|---|---|---|---|---|
| EfficientNet-B3 | 59.1% | 3.6% | 16.5% | 14.8% |
| DINOv2 | 57.4% | 3.8% | 18.5% | 14.8% |
| PanDerm | 54.6% | 3.7% | 13.5% | 14.8% |

Measured rates scatter more than true rates, so more than 10% of them can sit above 5% with nothing wrong. This is a check of the code. It is not evidence that the promise survives new patients.

Sources: `f4_repeats_*.csv`, `f4_summary_*.csv` and, for the trade-off at every threshold, `f3_tradeoff_*.csv`, all in [`registry/results/`](../registry/results)

## 3. How well each model ranks cancers

AUROC with 95% intervals: 0.5 is guessing and 1.0 is perfect.

| Model | Main rule: confirmed cancers against all non-cancers | Strict rule: biopsy-confirmed lesions only |
|---|---|---|
| Colour and texture | 0.811 (0.790–0.830) | 0.703 (0.672–0.735) |
| EfficientNet-B3 | 0.878 (0.861–0.894) | 0.805 (0.778–0.831) |
| DINOv2 | 0.895 (0.879–0.910) | 0.823 (0.798–0.846) |
| PanDerm | 0.910 (0.895–0.924) | 0.849 (0.825–0.871) |
| EfficientNet-B3, fine-tuned (5 models) | 0.933 (0.920–0.945) | 0.886 (0.864–0.906) |

The choice of rule changes these scores by about 0.05 to 0.11. The supervisor still has to confirm the main rule (M18).

Scores read higher than the observed cancer rate in all ten score groups for the three models checked, so a score is a ranking and not a chance of cancer (`f11_reliability_*.csv`).

Sources: [`review-12.md`](../registry/decisions/review-12.md), [`review-13.md`](../registry/decisions/review-13.md)

## 4. The data

| Dataset | Photos | Lesions | Role | Status |
|---|---|---|---|---|
| ISIC 2019 | 25,331 | 13,931 | Train, calibrate and test | Analysed |
| MILK10k | 11,438 | 5,240 | New camera | Scored, not analysed |
| PAD-UFES-20 | 2,298 | 1,891 | New population (Brazil) | Scored, not analysed |

859 MILK10k duplicate groups also appear in ISIC 2019. They were set aside to prevent a leak.

| Share of confirmed cancers | ISIC 2019 | MILK10k | PAD-UFES-20 |
|---|---|---|---|
| Melanoma | 57% | 12% | 4% |
| Basal cell carcinoma | 35% | 70% | 79% |
| Squamous cell carcinoma | 8% | 18% | 17% |

Sources: [`f1_study_flow.csv`](../registry/splits/f1_study_flow.csv), [`f2_cancer_mix.csv`](../registry/splits/f2_cancer_mix.csv)

## 5. Planning calculations, not findings

- **H1:** with 3,287 eligible cancers, the study would detect a true miss rate of 6% with 66% power and 7% with 99.7% power, at the strictest correction level.
- **H2:** ISIC scores combined with the Brazilian cancer counts suggest that the new mix alone would *lower* misses, by 3.3 points for DINOv2 (95% interval 2.3 to 4.5). If that holds, H2 as written would not be supported.
- **H3:** only large differences between models, about 4 to 12 points depending on the assumptions, would be detected with 80% power.

Source: [`registry/prereg.md`](../registry/prereg.md), sections 14 and 18

## 6. What this does not show

- That the promise survives a new camera, a new population or a different model.
- That the tool is safe or useful for patients.
- How it performs on Indian patients or on darker skin.

## 7. Testing

Latest full run, cluster job 24946 on 24 December 2026: 1,859 fast tests passed and 3 were skipped; 6 slow tests and 14 real-data tests passed. The code and results have been reviewed by AI agents only.
