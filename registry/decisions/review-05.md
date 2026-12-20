# Review 05: Task 5 (mix repair and estimate)

- **Branch:** `worktree-agent-a6acf777d4aa3929c`. **Implementer:** statistics-engineer (Haiku).
- **Agent reviewer:** stats-reviewer (Haiku, independent).
- **Human statistics reviewer (R5 and decision 05):** NOT DONE.

## Cycle 0: CHANGES_REQUIRED
**Implementer:**
- Red 23102.
- Green 23107: 25 passed; T5.5 share 0.0000.
- Fresh clone 23113: 159 passed; slow 2 passed.

**Reviewer:** jobs 23119 (make test 159 passed, slow passed) and 23121 (Saerens EM max error 0.004).

**Findings:**
1. The guarantee for several cancer types was unproven. **Ruling:** valid by a fixed-sequence (Learn-then-Test) argument, written up as decision 2026-12-20-05. The human statistics reviewer must confirm it.
2. T5.5 was too weak to catch a broken repair (share 0 even under a bad method). It needed a near-binding scenario and a negative control.

## Cycle 1 (0d2fa38): CHANGES_REQUIRED (wording and test scope only)
**Implementer:**
- The docstring now states the guarantee and its assumptions and cites decision 05.
- T5.5 is split into three slow tests.
- Fresh clone 23142: make test 211 passed; slow 5 passed.

**Reviewer job 23150** (own fresh clone; log `~/skin-triage-run/r5b/slurm-23150.out`):
- make test 211 passed; slow 5 passed.
- T5.5 reproduced: base share 0.0000; ×5 stress 0.0025 (max true miss 0.0555); plug-in controls 0.4830 and 0.5100.

**Proof check:** decision 05, steps 4–7, holds under iid calibration scores per type and the true mix. The code matches: alpha = δ/K, fixed GRID, low-to-high scan, stop at first failure.

**Mutants** (in scratch copies):

| Mutant | T5.5 | Caught by |
|---|---|---|
| δ instead of δ/K | not caught (shares 0.0085 and 0.0205, within δ) | T5_2, reference walk, refer_all tests |
| No stop at first failure | not caught | defensive test only; equivalent under monotone CP |
| High-to-low scan | caught (near-binding) | T5_1, T5.5 near-binding, control |

**Required:** T5.5 comments must say that its bound is a loose sanity check that cannot tell δ/K from δ, and that the reference-walk test is the detector for that mutant. Sent to the implementer.

## Cycle 2 (023e934): comments only, accepted
- **The change:** a comment block above T5.5, as required. It says:
  - the 0.1131 bound is a loose sanity check, not a power test;
  - T5.5 cannot tell δ/K from δ;
  - T5_2, the reference-walk test and the refer-all tests detect that mutant and must never be weakened;
  - ×5 is a stress scenario.
- **Orchestrator check:** the diff from 0d2fa38 to 023e934 in `tests/guarantee/test_reweight.py` adds 14 lines, all of them comments or blank. Against main, the branch touches only the four Task 5 files.
- **Implementer job 23168:** make test 273 passed; slow 5 passed.
- The reviewer's cycle 1 verdict said the proof is sound and the code needs no change. The only requirement was this comment, and it is met.
- **Merged into main as 44bad95.** Post-merge regression job **23179** (fresh clone; log `~/skin-triage-run/main/logs/regress-44bad95-23179.out`):
  - make test: 273 passed, 10 deselected; check_tracked 92 files, no violations;
  - make test-slow: 5 passed;
  - make test-real: 5 passed;
  - COMPLETED 0:0.

## Status
- Agent-level APPROVED and merged.
- **DONE waits for the human statistics reviewer,** who must sign R5 and confirm decision 05.
