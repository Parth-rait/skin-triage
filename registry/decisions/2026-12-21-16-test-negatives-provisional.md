# Decision 2026-12-21-16: which non-cancers count in ISIC calibration and test (PROVISIONAL)

- **Status:** PROVISIONAL orchestrator ruling. **Not approved by a human.** The supervisor must confirm it before Task 15 registers the analysis.
- **Plan text:** plan 3.3, biopsy rule: "Calibration and testing use biopsy-confirmed cancers only." It restricts the **cancers**. It says nothing about the non-cancer rows.

## Evidence (R12, job 23475; classic rung, ISIC test, one image per lesion)

| Rule | n | Cancers | AUROC |
|---|---|---|---|
| All usable rows (cancers confirmed or not) | 2,040 | 487 | 0.8197 |
| **Biopsy rule:** confirmed cancers plus all non-cancers | 1,994 | 441 | **0.8110** |
| Strict: confirmed rows only, cancers and non-cancers | 1,141 | 441 | 0.7038 |

The choice of negatives moves AUROC by about 0.1, so it is material and must be registered.

## Ruling
1. **Primary:** the biopsy rule. Cancers must be biopsy-confirmed; non-cancers are included whatever their confirmation type. This is the plan's text, read literally. The miss rate (the guarantee) depends only on cancers, so it is unaffected. AUROC and the referral rate do depend on the negatives.
2. **Sensitivity analyses, always reported beside the primary:** all usable rows, and strict confirmed-only.
3. The same rule applies to calibration: λ is fitted on confirmed cancers only (already true), and the referral rate is reported under both negative sets.

## What a human must decide
Confirm the primary rule, or choose the strict one. Record the approver here.

## Correction, 2026-12-23: the table above is from review cycle 0
It kept one image per lesion. The approved code keeps one per duplicate group (decision 09, ruling 4), and one group spans two lesion IDs, so each count is one lower. **Current, approved values** (ISIC test, 441 confirmed cancers; `scores-v3`): all usable rows n = 2,039 (487 cancers); biopsy rule n = 1,993; strict n = 1,140. AUROC for biopsy rule / strict: classic 0.811 / 0.703, EfficientNet-B3 0.878 / 0.805, DINOv2 0.895 / 0.823, PanDerm 0.910 / 0.849. The question for the supervisor does not change.
