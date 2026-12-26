# Review 15, statistics review of ab1477f: findings F9 to F14 and sections B and C in detail

Copied by the orchestrator from the reviewer's report of 23 December 2026, because review-15.md held only a summary. Rulings are in review-15.md.

## Findings
- **F9, section 18 pre-judges D1.** "The excess must come from appearance (or it is absent)" does not follow: the mix term can be negative while a positive excess comes from appearance. Tipping point: the target BCC miss rate would have to reach 15.4% to make the mix term zero (averaged form, other rates fixed); the source-only approximation gives 7.9%. Assumption 3 had the wrong direction. Do not state "H2 is not supported" before D1 is signed.
- **F10, threshold-sampling false alarm.** Exact beta-binomial (n_cal = 440, r = 15, N = 3,287): 2.71% at 0.05 and 1.91% at 0.05/3. State the level.
- **F11, H1 wording and independence.** The exact test fixes λ, so the verdict should say "this threshold misses more than 5% of clinical cancers". Over the whole procedure it is conservative (1.9% and 2.7%). `patient_id` is blank in all 8,702 MILK10k rows: lesion independence cannot be checked, and the draft must say so.
- **F12, bootstrap p-values.** The code uses (1 + count)/(n + 1); the draft did not say so. With 2,000 rounds the decision at 0.05/3 is count ≤ 32, and the simulation error at p = 0.0167 is 0.29 points. Use at least 10,000 rounds (0.13 points) and state the convention.
- **F13, brief figures changed without a decision.** The brief's "95-98%" fits statistic A, not B. The "mix-only up to 26%" is not reproduced (about 0 with real ISIC curves). The brief's 3,292 is now 3,287. Each needs a dated decision, not a silent change.
- **F14, section 15.** O-11 missing; O-12 cited but not listed; O-14 cited in review-15 but not in the draft. "Family of six" does not add up (three H1 models + H2 + H3 = five); "the other two" against "the other three". Section 10 uses ≤, section 11 uses <, the code uses <. Items that change registered rows belong in 15a: O-18, O-19, O-1, O-17, O-15. Missing from 15a: the Part B estimand; the PAD unit with counts; the paired bound's level; which source rates Part A uses (ISIC test in section 9, train out-of-fold in section 18); the brief's question on a 60/20/20 split (plan 11.3 applies it only below 30 SCC; there are 37); H1's n (3,292 or 3,287).

## B. Where a stranger would not get one answer
- The reweighted grid (2,401 points, logit -12 to 12, `guarantee/reweight.py`) and the "highest passing point" rule are only in code.
- The one-sided p convention.
- The percentile method (linear interpolation), the random streams and their order, and the seeds for H1, H2 (seed + 1 for the multinomial) and H3.
- "Duplicate group" is defined only in decision 09 (SSIM at 0.96).
- Section 9 takes Part A's source rates from ISIC test; section 18 uses train out-of-fold.
- The 440-cancer subset in the direction check is a random draw whose seed is not stated.
- Rounding: section 18 gives four decimals; the JSON holds full precision.

## C. Cases with no stated outcome
- A type with no calibration cancers: its bound is 1.0, so the repair silently refers everyone.
- Direction bootstrap rounds with a missing type are dropped, up to 10% (`direction.py`). Not in the draft.
- Half calibration counts refer everyone in every run. The draft said "undefined"; it should say "refer everyone, p = 1".
- H1's n is fixed before the photo gate exists. Whether gate-rejected cancers count (O-6) must be decided before n is fixed.
