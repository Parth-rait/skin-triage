# Decision 2026-12-20-06: skin-tone group bins (PROVISIONAL)

- **Status:** PROVISIONAL orchestrator ruling. **Not approved by a human.** The supervisor must confirm it or change it before the preregistration is finalised and before Task 19 (skin-tone results).
- **Why it is needed:** neither the plan nor the preregistration defines the bins. Plan line 289 gives only the examples `"F:V-VI"` and `"M:0-1"`; Task 4 tests use `F:I-II` and `F:V-VI`. Task 8 needs a definition in order to produce `tone_group`.

## Ruling
- **Fitzpatrick (I–VI, VI = dark):** `F:I-II`, `F:III-IV`, `F:V-VI`.
- **MILK10k tone (0–5, 0 = dark):** `M:0-1`, `M:2-3`, `M:4-5`.
- The two scales are never merged (CLAUDE.md, T8.5). A missing tone gives `tone_group = None`, so decide() uses the lowest group threshold.
- `tone_value` (the raw level) is kept on every row, so the bins can be changed later without recomputing labels.

## Reasons
- `M:0-1` is the plan's own example. Pairs mirror the Fitzpatrick grouping.
- Per-level MILK groups are unusable: tone 0 has 6 lesions in total (counts.md, job 23140), far below n_min = 45.
- Even `M:0-1` holds few cancers (MEL 16, BCC 20, SCC 1 confirmed or unconfirmed). Under n_min = 45 that group will "refer everyone". That is the correct, safe behaviour and must be shown in F10.

## What a human must decide
Confirm these bins, or choose others (for example, pooling MILK 0–2). Record the choice in the preregistration and as a dated decision naming the approver.
