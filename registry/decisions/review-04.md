# Review 04: Task 4, Threshold and decision

| Field | Value |
|---|---|
| Implementer (agent / model) | `statistics-engineer`, Haiku (self-reported `claude-haiku-5-5`) |
| Reviewer (agent / model) | `stats-reviewer`, Haiku, independent context. Plus a `safety-reviewer` pass on `decide()` (see the end of this file) |
| **Human statistics reviewer** | **REQUIRED by plan R4 and still PENDING.** Nobody is named yet (D8). Until they sign, Task 4 is APPROVED by the agents but not DONE |
| Branch / merge | `worktree-agent-a6112f5fdb55ba70a`: 667acfa → 07b1489 → 2399aa7. Merged into main as **cd95535** |
| Files | src/triage/guarantee/{threshold,decide}.py, tests/guarantee/{test_threshold,test_decide}.py |
| Verdict | **APPROVED by stats-reviewer** after 2 repair cycles |

## n = 77 derived by hand (the plan asks for this)
Binomial(77, 0.05), using exact fractions:
- P(X ≤ 0) = 0.019263
- P(X ≤ 1) = 0.097327, which is ≤ 0.10
- P(X ≤ 2) = 0.253457, which is > 0.10

So r = 1, and λ is the **2nd smallest** cancer score (sorted[1], 0-indexed). A lesion is referred when score ≥ λ, so a score equal to λ is referred.

## Recomputed independently (scipy and exact fractions, no project import)
- **tolerated_misses at β = 0.05:** n = 0 or 44 gives −1; n = 45 or 76 gives 0; n = 77 gives 1; n = 143 gives 3; n = 441 gives 15.
- **At β = 0.02:** n = 113 gives −1 and n = 114 gives 0. **At β = 0.10:** n = 21 gives −1 and n = 22 gives 0.
- **Float against exact arithmetic:** for n = 0 to 440 at β = .05, .02 and .10 there are 0 mismatches. The closest float value to δ is 2.2e-5 away (n = 233), job 23094.
- **cp_upper:** (0, 45) = 0.0498815; (1, 100) = 0.0383395; (3, 3) = (0, 0) = 1.0.
- **Simulation of the guarantee:**
  - Reviewer, Beta(2, 5) scores, 5,000 draws: n = 77 gives 0.1028 (analytic 0.0973; bound 0.1083); n = 441 gives 0.0722 (analytic 0.0703).
  - T4.12, 20,000 draws: n = 441 gives 0.07000, and n = 77 gives 0.09705, both within the bound of 0.10416.

## Review cycles
1. **R4 cycle 0** (jobs 23092, 23094): the statistics are correct. `decide()` was missing validation: β, δ and tolerated were unchecked, thresholds outside [0, 1] were accepted, a string score was coerced, the key/group pairing was unchecked, and the grid had gaps.
   - The orchestrator ruled: β and δ are **arguments**, not hard-coded, because Task 20 reruns with β = 2% and 10%.
2. **Cycle 1** (job 23101): one wrong MONITOR remained. It came from the **orchestrator's own** "all"-key ruling, which let a requested group "all" reach the ungrouped artifact. The oracle also imported the project's `tolerated_misses`.
3. **Cycle 2** (job 23112): the ungrouped artifact is now keyed by `None`; a set mixing `None` and named keys gives ABSTAIN; the oracle is scipy-only. Result: `154 passed, 2 deselected`; slow tests `2 passed`; probes `failures: 0 of 39`. **APPROVED.**

## Interface note for later tasks
`decide(gate, score, group, artifacts: dict[str | None, CalibrationArtifact], pipeline_hash, beta=0.05, delta=0.10) -> Decision`. The ungrouped artifact is keyed by `None`.

## Remaining
- The human statistics reviewer must sign R4 (plan R4).
- Process deviation: the implementer ran one Mac `python3` text edit (`process-deviations.md`).

## Post-merge regression
Job **23114** (CPU, rtx), a fresh clone of main at 7a85ba3 (Tasks 2, 3, 4 and 6 merged, plus the declared dependencies). Log: `~/skin-triage-run/main/logs/main-regress-7a85ba3-23114.out`.
`186 passed, 2 deselected in 33.14s`; `check_tracked: 69 tracked files, no violations`; EXIT=0. Slow tests: `2 passed`; SLOW_EXIT=0.

## Safety review of decide() (safety-reviewer, job 23117): CHANGES_REQUIRED, fixes in progress
Four routes reached MONITOR wrongly, all through adversarial Python objects:
- a dict subclass that lies through `__getitem__` or `values()`;
- a float subclass that lies through `__float__`;
- an empty pipeline hash;
- a key object with a forged hash.
One exception escaped `decide()` (a score whose `__float__` raises). The Decision validator accepted a NaN threshold.
The refer-all check does run before min() on main, as the coordinator's probe showed.
Fixes have been sent to the implementer. Task 4 stays APPROVED (statistics) but not DONE until this pass is closed and the human R4 signs.

## Safety fixes and re-review: APPROVED
- Fix commit 2ad61d2. Red run 23122: 27 failed. Fresh clone 23124: 204 passed, 69 files. Slow tests 23125: 2 passed.
- Safety re-review, job **23127**: **APPROVED**. All 37 old probes and 26 new probes either refuse the bad input or refer; legitimate inputs still work.
- Low note, accepted: a numpy `np.str_("PASS")` gate now gives ABSTAIN, because the gate must be an exact `str`. This is the safe direction.
- Merged into main as **98ed9c4**.

## Post-merge regression at 98ed9c4
Job **23132** (CPU, rtx, cn02), a fresh clone of the main bundle. Log: `~/skin-triage-run/main/logs/regress-98ed9c4-23132.out`.
`204 passed, 2 deselected in 34.56s`; `check_tracked: 72 tracked files, no violations`; MAKE_TEST_EXIT=0. Slow tests: `2 passed, 204 deselected`; MAKE_TEST_SLOW_EXIT=0. Job exit 0:0.

## Status
Approved by agents (statistics R4 and safety). **DONE is waiting on** the human statistics reviewer signing R4. That reviewer is to be named under D8.
