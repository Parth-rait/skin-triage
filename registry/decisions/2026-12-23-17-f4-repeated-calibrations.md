# Decision 2026-12-23-17 (PROVISIONAL): what "repeated calibrations" means in figure F4

Status: provisional, set by the Opus orchestrator. **The supervisor confirms it before Task 15.** Plan 7.2 describes F4 as a "histogram of miss rate over repeated calibrations" and answers "does the method work before any shift?", but it does not define the repeats. F4 is descriptive. It is not part of H1–H3 or the Holm family, and it changes no split, threshold or registered test.

## Definition
- **Pool:** ISIC 2019 `calib` + `test` rows. No head was trained on them. One image per group, by the same rule the calibration uses. No target data.
- **Repeats:** 200. Repeat r shuffles the pool's groups with `SeedSequence([20261220, 4, r])` and gives half to calibration and half to evaluation, so each calibration is about the size used in the study.
- **Each repeat:** set the threshold on the calibration half with the existing `triage.guarantee` code (β = 0.05, δ = 0.10, n_min = 45), then record misses, cancers, miss rate and referral rate on the other half.
- **Model:** DINOv2 in the figure, the plan's reference model. EfficientNet-B3 and PanDerm go in the results table.
- The committed split files are not changed. This is a separate resampling, used only for F4.

## What the figure must say
- The promise is about the **true** miss rate: it exceeds 5% in at most 10% of calibrations. The figure shows an **observed** rate on a finite evaluation half. Observed rates scatter more, so more than 10% of repeats can sit above 5% even when the method works.
- The figure therefore prints the observed share of repeats above 5% **beside the share expected** when the two halves are exchangeable. That expectation comes from the exact distribution of misses given the calibration rule (beta-binomial / negative hypergeometric), not a normal approximation.
- The 200 repeats reuse one pool, so they are not independent. No p-value or confidence interval is computed from them, and the caption says so.
- The title must not claim that the promise "holds" or is "proved".

## Revision 1, 2026-12-23 (orchestrator, after the independent statistics review; still PROVISIONAL)
**The first version overclaimed.** It said F4 shows whether the method works before any shift, and that observed beside expected is a fair test of it. It is not. Randomly splitting one pool makes the two halves exchangeable by construction, so correct code gives the expected share for ANY scores, good or bad. F4 cannot fail for a scientific reason. It checks that the procedure and the code behave as designed, and shows a reader how much the measured rate scatters. The definition of the repeats above does not change.

**What F4 must now say**
- Title: what was measured, "Measured miss rates vary widely between calibrations, even when nothing changes" (corrected 2026-12-23: the rates centre at about 3 to 4%, not at 5%). Never "works", "holds", "kept" or "proved".
- Caption: both halves come from the same ISIC pool, so this is an illustration and a code check, not evidence that the promise survives new patients. That is what H1 and H2 test.
- Print three numbers, clearly separated:
  1. observed share of repeats with a measured miss rate above 5%;
  2. share expected by chance for the measured rate (exact);
  3. the design figure: the chance that the TRUE miss rate exceeds 5%, P(Bin(n, 0.05) ≤ r), at most 10% by construction. This, not number 1 or 2, is what the promise is about.
- Numbers 1 and 2 may exceed 10% without anything being wrong.
- **Ties:** an evaluation cancer whose score equals the threshold is referred, so ties can only lower the misses. With tied cancer scores, number 2 is an upper bound and is printed as "at most". The number of tied cancer scores goes in the results table.

**For the supervisor:** approve this reading, or drop F4 from the paper. It was descriptive already and touches no hypothesis.
