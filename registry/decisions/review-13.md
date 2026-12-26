# Review 13: Task 13 (fine-tuned EfficientNet-B3)

- **Branch:** `worktree-agent-a087cec3aee4c1381`. **Implementer:** task-implementer (Haiku).
- **Agent reviewer (R13):** code-reviewer (Haiku, independent).

## Implementer evidence
- Fail-first job 23528 (13 failed, NotImplementedError). make test 23547: 866 passed.
- GPU array 23550, all 5 seeds COMPLETED 0:0. Best epochs: 2, 6, 15, 2, 3. Training used ISIC train only (n_train 15,812–15,813; validation 1,757–1,758).

## Cycle 0 (ad829a4): CHANGES_REQUIRED (no critical or high findings)
**Reviewer jobs:**
- 23605: make test 866 passed, 2 skipped; check_tracked 150 clean; test-slow 5 passed; test-real 10 passed, 4 skipped.
- 23606 (analysis) and 23616 (skips), both COMPLETED 0:0. Logs in `~/skin-triage-run/review13/logs/`.

**Verified:**
- **Leakage:** training is ISIC train only (17,570 rows, 5,810 cancers). Group and image overlap is 0 across calib, test and train, and 0 between train and validation on all 5 seeds. Validation hashes match the checkpoints.
- **Settings match the plan table.** Rotation 30° is a judgement call (the plan table is "[my call]"); record it in the run record.
- **R13, overfitting:** yes, mild. Training loss falls to 0.02–0.16 while validation AUROC is flat or slightly down (0.004–0.006 below the peak) by the stop.
- **R13, right epoch:** yes. The kept epoch is the validation-AUROC argmax on all 5 seeds; early stopping fired on all 5.
- **Validation noise:** SE 0.009–0.011; the peak versus the next-best epoch is within 1 SE. Test AUROC is insensitive across seeds.
- **Recomputed test metrics:** exactly equal to the JSON (max difference 0.0). Biopsy-rule AUROC per seed: 0.9177, 0.9138, 0.9242, 0.9200, 0.9135; mean 0.9178. **Five-model mean probability: 0.9332.** Frozen EfficientNet-B3: 0.8784.
- **T13.2:** a resumed run matches an unbroken run exactly, including weights, optimiser, scheduler and RNG.
- **Target hygiene:** no label columns; no target metric anywhere.

**Findings and orchestrator rulings:**
1. **MEDIUM:** the primary metric (`isic_test_metrics`, biopsy mask `finetune.py:527`) has no test. **Fix:** a test with duplicate groups asserting n and cancers for all three rules.
2. **MEDIUM:** T13.3's last assertion compares a loaded score with itself (`test_finetune.py:125`). **Fix:** score with the live network before saving; assert the reloaded scores match within 1e-7.
3. **MEDIUM:** the local helpers dropped Task 12's guards:
   - no duplicate-group refusal in `binary_metrics`;
   - the leak alarm is a flag, not a raise above 0.98;
   - the key is `biopsy_rule`, not `biopsy_rule_test`.
   **Ruling:** align them with Task 12 (bfb4e19 / e26f989) now, with the same names, raises and refusals. Once Task 12 merges, replace the copies with imports from `heads.py` (tracked follow-up).
4. **MEDIUM:** no reporting rule for the 5 seeds. **Ruling:** use the rule the plan already gives for the frozen heads (plan Task 12: "The score is the mean of the five"). The fine-tuned model's score is the **mean probability of the 5 seed models**, which is like for like with the frozen 0.878. Per-seed numbers are reported beside it. This rule comes from the plan text, not from the results. **Fix:** implement the ensemble score and write the ISIC test metrics for it (three rules, CIs), plus a table per seed and ensemble beside the frozen rung. Save the target scores for the ensemble too, without any summary.
5. **LOW:** `RESUME_KEYS` omits patience, crop_frac and checkpoint_sha256. **Fix:** add them.
6. **LOW:** T13.2 asserts on weights only. **Fix:** also assert the optimiser, scheduler and RNG states.
7. **LOW:** the production path filters to train before the leakage guard. **Fix:** call the guard on the unfiltered frame.
8. **LOW:** record rotation 30° and fill 0 in the run record.
9. **LOW:** early-stopping validation includes unconfirmed cancers and AK rows. Note it in the results; no change.
10. **LOW:** a GPU resume is not bit-verified (cuDNN determinism is not set). Note it.
11. **LOW:** the CLI hard-codes `cuda`. Allow `--device`.

## Cycle 1 implementation (17f2052, 2026-12-21)
- **Commits:** 7e6323e (merge of main), 5f242f7 (tests first), 17f2052 (fixes).
- **Jobs:**
  - red 23637: 19 failed;
  - green and suites 23641: finetune tests 34 passed; make test 885 passed, 2 skipped; test-slow 5 passed; test-real 10 passed, 4 skipped; worst exit 0;
  - ensemble 23645, COMPLETED 0:0: checkpoint sha256 values match their manifests (5 of 5); failure files empty; one hash per parquet; all six cross-checks against the reviewer's numbers OK. No retraining and no GPU.
- **Ensemble (mean probability of the 5 seeds), ISIC test, one image per group:**

| Rule | n / cancers | AUROC [95% CI] | AUPRC |
|---|---|---|---|
| **biopsy_rule_test (primary)** | 1,993 / 441 | **0.9332 [0.9201, 0.9448]** | 0.8254 |
| all_usable_test | 2,039 / 487 | 0.9374 [0.9255, 0.9483] | 0.8457 |
| strict_confirmed_test | 1,140 / 441 | 0.8862 [0.8643, 0.9058] | 0.8559 |
| Frozen EfficientNet-B3, biopsy rule (Task 12) | 1,993 / 441 | 0.8784 [0.8610, 0.8936] | 0.6845 |

- Per-seed AUROC under the biopsy rule: 0.9177, 0.9138, 0.9242, 0.9200, 0.9135. The table is at `~/skin-triage-run/task-13-finetune/results/ensemble_table_r13c0.md`.
- Target ensemble scores are saved, not summarised.
- **Notes for the reviewer:**
  - The metric helpers are copied verbatim from heads.py at e26f989. **Task 12 is now merged on main (08e67aa), so check the copies against main's `heads.py`.** The orchestrator's preference is to replace them with imports next cycle.
  - Rotation 30° with fill 0 is recorded in the results notes; the old checkpoints predate the metadata key.
- **Process:** `python3 -V` on the login node and `python3 --version` on the Mac, both denied by auto mode (slips 13 and 14).

## Cycle 1 review (17f2052): CHANGES_REQUIRED, one medium (code-reviewer, 2026-12-21)
**Jobs:**
- 23652: make test 885 passed; test-slow 5; test-real 10 passed, 4 skipped; check_tracked clean.
- 23653 mutants: M1–M7 killed. M2b survived (expected; see finding 7).
- 23659 analysis: the ensemble was recomputed independently. Biopsy AUROC 0.933185 [0.9201, 0.9448], all-usable 0.937417, strict 0.886216, all matching. Checkpoint sha256 values match (5 of 5), the failure files are empty, and all refusals raise.
- 23660: hygiene; no target metric.

**All 11 cycle 0 findings are fixed.** The metric helpers are identical to main's `heads.py` apart from blank lines.

**Findings and rulings:**
1. **MEDIUM:** `one_per_group` is defined twice (`finetune.py:203` and `:548`; pyflakes F811). **Ruling:** delete all the copies and **import** `one_per_group`, `binary_metrics`, `check_not_leaking`, `isic_test_metrics` and the constants from `triage.scoring.heads` (main 08e67aa), as cycle 0 ruling 3 said.
2. **LOW:** `rotation_deg` and `rotation_fill` are missing from RESUME_KEYS. **Fix:** add them, with parametrised tests.
3. **LOW:** the ensemble output drops `pipeline_hash`. **Fix:** carry an ensemble hash (derived from the member hashes and checkpoint sha256 values) into the output; refuse members with mismatched hashes where they must agree. Use `write_scores` once the hash follow-up merges; until then, add the column directly.
4. **LOW (optional):** run a CPU check that each production `best.pt` reproduces its recorded `best_val_auroc`.
5. **LOW:** FROZEN_B3 is hard-coded. **Fix:** read it from the Task 12 result file (`~/skin-triage-run/scores-r12/effnet_b3/results.json`), or verify it against that file.
6. **LOW, cosmetic:** blank lines; the redundant import at :560; FineTunedEnsemble should refuse a duplicate member.
7. **INFO:** keep the `best_val_probs` assertion (`test_finetune.py:180–181`), which is what kills M2.

## Cycle 2 implementation (06bdf1e, 2026-12-21)
- **Commits:** d341782 (merge of main), 085c0fa (tests, red), 06bdf1e (fixes). Not squashed.
- **Jobs:**
  - red 23666: 20 failed, 30 passed;
  - green 23667: pyflakes clean (F811 0, F401 0); finetune tests 50 passed; make test 936 passed, 2 skipped; test-slow 5; test-real 10 passed, 4 skipped; worst 0;
  - validation check 23670 (CPU, 5 production `best.pt`): recomputed validation AUROC is within 1e-4 of the recorded value on all seeds (worst 7.08e-05, seed 4);
  - ensemble regeneration 23673: ISIC biopsy AUROC 0.933185, unchanged; ISIC scores identical to job 23645 (max diff 0); one pipeline_hash per output; FROZEN_B3 read from the Task 12 results and checked (0.8784 [0.861, 0.8936]).
- **Fixes:**
  - the helpers are imported from `heads` (identity tested);
  - rotation keys are in RESUME_KEYS;
  - the ensemble hash is built from the member hashes and checkpoint sha256 values, and refuses missing or mixed hashes;
  - `--frozen-results`;
  - the ensemble refuses duplicate members.
- **Note:** the ensemble hash is the same for all three datasets. That is correct: a pipeline hash identifies the pipeline, not the dataset, exactly as for the features.

## Cycle 2 review (06bdf1e): APPROVED (code-reviewer, 2026-12-21)
**Jobs:**
- 23675 suites: pyflakes clean; make test 936 passed, 2 skipped; test-slow 5; test-real 10 passed, 4 skipped; worst 0.
- 23676 mutants: 14 killed (M1–M10 and M12–M15). M11 survived (L1). M2b not applied (a harness issue).
- 23679 analysis: all checks pass.

**Verified:**
- The helpers are imported from `heads` (sha256 identical to main).
- **Ensemble ISIC biopsy AUROC 0.933185 [0.9201, 0.9448]** (all-usable 0.937417, strict 0.886216), recomputed independently.
- The ensemble `pipeline_hash` equals the documented construction, and all 13 refusal cases raise.
- The 5 checkpoint sha256 values match; the validation check holds (worst 7.08e-05).
- No target statistic anywhere; target ensemble parquets carry no labels.

**Merged into main (normal merge).**

**Low follow-ups:**
- L1: test that the ensemble hash is independent of member order (mutant M11 survives).
- L2: the reviewer's harness only.
- L3: there is no cross-member pipeline-equality check beyond the checkpoint sha (by design).
- **Process:** the reviewer sent `python3 -c 1` on the login node; auto mode blocked it (slip 15).
- **Main regression after the merge, job 23681** (fresh clone of 94e5de2; COMPLETED 0:0): make test 1060 passed, 4 skipped; check_tracked 160 clean; test-slow 5 passed; test-real 9 passed, 5 skipped (the skips need weight and source roots).

## Score tables restamped as v3 (2026-12-23, pinned commit 75e313f)
- **Output, read-only with checksums:** `~/skin-triage-run/scores-v3-finetuned/` (seed0 to seed4 and the ensemble, three datasets each, MANIFEST.json). **Use these from now on.** They were on /scratch only, which can be purged. The source tables are unchanged.
- **Source:** the approved run, 23673 (ensemble biopsy-rule AUROC 0.9331854735021157). New ensemble hash `03ca7d55…` (was `3d3b117c…`).
- **Jobs:** 24166 (COMPLETED 0:0) reproduced all 15 seed hashes and the 3 ensemble hashes at the old commits before anything was written; 24168 (COMPLETED 0:0) wrote the copies. 24165 looked for a function that did not exist at that older commit. 24167 was refused by its own check, because a plain mean differed by 1.2e-7 from the pipeline's own order of adding; the implementer deleted its partial output.
- **Orchestrator's own check, job 24171** (COMPLETED 0:0, 43 of 43): every value equals its source, the ensemble equals the mean of the five seeds, one hash per member, six different hashes, checksums verify, and all 15 failure files are empty.
- **Rule breach, disclosed:** one `python3 -c 1` attempt on the login node, blocked and not retried.
