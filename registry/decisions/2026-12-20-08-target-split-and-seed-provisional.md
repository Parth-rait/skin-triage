# Decision 2026-12-20-08: target pool/test fraction and source-split seed (PROVISIONAL)

- **Status:** PROVISIONAL orchestrator ruling. **Not approved by a human.** The supervisor must confirm or change it before the preregistration records the split hashes (Task 15).
- **Gap in the plan:** plan Task 9 defines `make_target_split(df, draw) -> pool | test` and plan 6.1 says "Target splits repeat over 200 draws", but no fraction is given. Plan 6.1 also says "Five seeds per head" without naming the seed for the single registered ISIC source split.

## Ruling
1. **Target split:** 50% `pool`, 50% `test`. Units are groups, never images: lesions for MILK10k and MIDAS, patients for PAD-UFES-20 (decision 07), duplicate clusters for Fitzpatrick17k.
   - Stratify by cancer type and confirmation.
   - Draw `d` (0–199) uses `numpy.random.default_rng(numpy.random.SeedSequence([20261220, d]))`, so every draw can be rebuilt exactly.
   - **DDI is never split.** It is `test` only, and any other request raises `LeakageError`.
2. **Source split** (ISIC 2019, 70/15/15 by lesion, stratified by type and confirmation): it uses `seeds[0]` from `configs/study.yaml`, which is 0. That one split is registered. The five seeds remain for the heads (Task 12).

## Reasons
- Task 19's `label_budget` draws up to k = 400 local cancers from the pool. A 50% pool gives MILK10k about 1,600 confirmed cancers and PAD-UFES-20 about 400 lesions, enough for the k grid, while keeping a test half of the same size.
- A fixed SeedSequence makes every draw reproducible on any machine. This meets T9.6, which runs as two cluster runs per decision 01.

## What a human must decide
Confirm both choices, or change them, and record the approver here.
