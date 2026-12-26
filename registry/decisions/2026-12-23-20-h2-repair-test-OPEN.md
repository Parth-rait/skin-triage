# Decision 2026-12-23-20: what H2's repair test measures (OPEN, supervisor and human statistics reviewer)

**Status: OPEN. No agent may choose.** Found by the independent statistics review (R15), confirmed by the orchestrator from the formula. It must be settled before registration, together with D2.

## The fault
Plan Task 17, Part B, tests whether `MR(target) - 5% - appearance` is below 1 point at the repaired threshold. With the plan's own decomposition (3.5) this equals `mix + source slack`. Write π for the target share of a cancer type, s for its share in calibration, r for its target miss rate and b for its source miss rate:

`T = Σ ½(π - s)·r + Σ ½(π + s)·b - 5%`

For melanoma, π = 4.4% and s = 57%, so the weight on the target's melanoma miss rate is -0.26. **Every extra missed melanoma in Brazil makes the repair look better.** With invented scores the test passes about 97% of the time when nothing is wrong, and 99.7% when melanoma misses rise by 15 points (review job 24457, strictest Holm level).

## Options
| | What is tested at the repaired threshold | For | Against |
|---|---|---|---|
| A | The plan's formula, T | Matches the plan's text and the brief's 95-98% | Rewards missed melanomas; cannot tell a good repair from a bad one |
| B | The real miss rate on the target: `MR(target) - 5%` below 1 point | Measures what a patient experiences; more misses always count against it | Also fails when appearance is the cause, which the repair does not claim to fix. Power at the strictest level: 75% if the repaired miss rate is 4%, 23% if exactly 5% |
| C | Only the reweighted source: `Σ π·b - 5%` | Isolates the mix | Uses no target outcome, so it says nothing about whether the repair worked in Brazil |

**Orchestrator's proposal: B decides, with A and the appearance term reported beside it.** H2's wording says reweighting "removes that part", meaning the mix part, so B is a stricter claim than the hypothesis makes. That is why a person must decide.

## Also affected
- The brief's equivalence test (TOST) fails under A whatever the sample size, because the repaired threshold sits well below 5% on purpose. The draft's statement that about 1,250 patient clusters would be enough applies to B only and is withdrawn as a general claim.
- The brief's 95-98% belongs to A. The draft's 75% and 23% belong to B. They must not be compared.

## Correction, 2026-12-24 (orchestrator): option B barely sees melanoma
The table above says that under B "more misses always count against it". True, but weak for melanoma. Melanoma is 4.4% of the PAD-UFES-20 cancers, so 15 points more missed melanomas move the overall rate by only 0.66 points.

Simulated with no imposed excess, 822 units, one-sided, strictest level (job 24760, `registry/results/repair_natural_power.json` on the statistics branch):

| What changes in Brazil | A | B | C |
|---|---|---|---|
| Nothing | 91.6% pass | 99.8% | 97.6% |
| Melanoma misses +15 points | 98.9% | 99.1% | 97.8% |
| Misses +5 points for every type | 86.2% | 3.0% | 97.6% |
| Misses +10 points for every type | 77.3% | 0.0% | 97.6% |

- **B is the only option that fails when the tool gets worse overall.** A and C mostly still pass.
- **None of the three protects melanoma.** With 36 melanomas in PAD-UFES-20, fewer than 45, no melanoma promise can be made or tested there.
- **Proposal, revised:** B decides; the melanoma miss count at the repaired threshold, with its interval, is always printed beside it; and the verdict sentence says that it covers all cancers together, not melanoma. Still for a person to decide.
- The brief's equivalence test passes 0% at 822 units under all three.
