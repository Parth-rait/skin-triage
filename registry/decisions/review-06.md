# Review 06: Task 6, Statistics

| Field | Value |
|---|---|
| Implementer (agent / model) | `statistics-engineer`, Haiku (self-reported `claude-haiku-5-5`) |
| Reviewer (agent / model) | `stats-reviewer`, Haiku, independent context |
| Human reviewer | Plan R6 names only `stats-reviewer`. The human statistics reviewer is not yet named (D8). They should still see this before Task 15 |
| Branch | `worktree-agent-a6055143f4375b698`: 4f11b14, then merge 4f809b5 (brings in 667acfa, Task 4's threshold.py), then 9d67485 |
| Merge into main | after Task 4. See the end of this file |
| Files | src/triage/stats/{intervals,decompose,inference}.py, tests/stats/{test_stats,test_bootstrap}.py |
| Verdict | **APPROVED** (R6, plus a verified follow-up cycle) |

## Evidence
- **Failing first:** job 23081, `26 failed, 1 passed` (stubs).
- **Implementer:** job 23084, `27 passed`; fresh clone 23088, `141 passed`. After the follow-ups: 23104, `32 passed` (tests/stats); fresh clone 23105, `166 passed, 1 deselected`.
- **Reviewer, independent script** (`r6_check.py`, does not import the project for its reference values): job 23097 and job 23108, `SUMMARY checks=56 pass=56 fail=0`. Reviewer fresh clone of 9d67485: `167 passed in 6.39s`.
- **Recomputed independently:**
  - Wilson(5, 48) = (0.045322, 0.221674).
  - Exact upper tails: (100, 1000) = 8.41e-11; (50, 1000) = 0.520259; (192, 3292) = 0.0173928; (193, 3292) = 0.0143715. So the T6.2 inequality holds.
  - T6.3 gives mix 0.020, appearance 0.060, slack −0.014, excess 0.066. T6.4 gives mix −0.0339.
  - Holm agrees with a brute-force calculation on 300 random inputs; T6.11 gives H2 = 0.09.
  - noninf_p and one_sided_p give 1/1002.
- **Bootstrap:** the threshold is refit every round (400 fits in 400 rounds), on cancers only (y == 1). Resampling is by lesion on both sides, and a fixed seed gives identical output. The negative control patches the real resampler to draw rows instead of lesions; T6.12 then fails (width ratio 0.91), so the test can tell the two apart.

## Findings and fixes (follow-up cycle)
1. LOW: `cluster` was trusted. Now documented as lesion-level, a missing column raises, and the default `fit` is tested against `fit_threshold`.
2. MEDIUM: the negative control did not call `bootstrap()`. Now it does.
3. LOW: NaN in `h1_verdict` was handled silently. NaN or None now raises, in `h2_verdict` too.
4. LOW: `standardise` did not check that the mix sums to 1. Now it does.

## Remaining limitations
- The study code (Tasks 16–17) must pass `lesion_id` as the cluster column. R16 and R17 must check this.
- pyproject.toml does not declare numpy, scipy or pandas. The orchestrator fixes this at integration.
- Process deviation: the implementer ran one Mac `python3` text edit (`process-deviations.md`).

## Post-merge regression
Job **23114** (CPU, rtx), a fresh clone of main at 7a85ba3 (Tasks 2, 3, 4 and 6 merged, plus the declared dependencies). Log: `~/skin-triage-run/main/logs/main-regress-7a85ba3-23114.out`.
`186 passed, 2 deselected in 33.14s`; `check_tracked: 69 tracked files, no violations`; EXIT=0. Slow tests: `2 passed`; SLOW_EXIT=0.
