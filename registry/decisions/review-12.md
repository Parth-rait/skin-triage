# Review 12: Task 12 (heads and the simple baseline)

- **Branch:** `worktree-agent-ab112e6687a9703da`. **Implementer:** task-implementer (Haiku).
- **Agent reviewer (R12):** leakage-auditor (Haiku, independent).

## Implementer evidence
- Red runs 23425 and 23436. Green 23437 and 23440. Job 23445: make test 867 passed.
- Scores: DINOv2 23442, classic 23449, EfficientNet-B3 23450, PanDerm-Base 23451.
- ISIC test AUROC (all usable): classic 0.820, EfficientNet-B3 0.884, DINOv2 0.901, PanDerm 0.914. All are far below the 0.98 leak alarm.

## Cycle 0 (bf4c4dc): CHANGES_REQUIRED
**Reviewer job 23475** (fresh clone; log `~/skin-triage-run/review12/slurm-23475.out`; COMPLETED 0:0):
- make test: 867 passed; heads tests 21 passed.
- Mutant A (relaxed train-only check) is caught by T12.2 (4 failed).
- The saved classic score was recomputed: 0.819746.

**Clean:**
- Fits use ISIC train only; C is chosen by grouped CV inside train, with the scaler fitted per fold.
- The bootstrap draws training groups.
- **No target metric is printed or written anywhere.** Target score files carry no labels.
- MILK10k and PAD-UFES-20 share no cluster, group or image with the ISIC split.
- Classic extraction matches the split files with 0 failures: ISIC 25,324, MILK10k 8,702, PAD-UFES-20 2,272.
- The classic features match the plan. check_tracked: 146 files clean.

**Findings and orchestrator rulings:**
1. **HIGH:** the headline metric includes 46 unconfirmed cancers. **Ruling:** decision 2026-12-21-16 (provisional). The primary metric is the biopsy rule (confirmed cancers plus all non-cancers): classic 0.811. "All usable" and "strict" are reported beside it as sensitivity analyses. **Fix:** make the primary metric explicit in `results.json` and the logs, and report all three.
2. **MEDIUM:** one-per-lesion and the bootstrap are keyed on `lesion_id`, not the duplicate `group` (decision 09 ruling 4). The effect is negligible today (n 2040 → 2039), but the key is wrong. **Fix:** key on `group`.
3. **MEDIUM:** T12.4 cannot detect in-sample scoring (mutant B passes). **Fix:** make a test that fails when scoring is in-sample.
4. **MEDIUM:** T12.5 cannot tell `lesion_id` folds from `group` folds (mutant C passes). **Fix:** add a fixture where one group has two lesion IDs, and assert that no group appears in both train and held-out folds.
5. **MEDIUM:** a split file absent from SHA256SUMS passes, and target CSVs are never checked against their registered hashes. **Fix:** require every registered name to be present, and check target CSVs.
6. **MEDIUM (known):** 11 ISIC patients span splits (decision 09 ruling 6, with the supervisor). This is not a Task 12 defect.
7. **LOW:** `PIPELINE_HASH = "classic-v1"` is a constant. Thresholds are bound to a model and its pipeline hash (CLAUDE.md), so a constant hash could let a threshold survive a code change. **Fix:** derive it from the feature code and the feature names, with a test that it changes when either changes.
8. **LOW:** the DDI and MIDAS data cards are prose only. The orchestrator checked: no tables and no image IDs. **Closed.**

**Process:** the reviewer ran `python3 -c 1` on the Mac and `python3 -V` on the login node. Both are logged.

## Cycle 1 implementation (bfb4e19, 2026-12-21)
- **Commits:** 6733623 (the fixes) and bfb4e19 (merge of main 855c3ce).
- **Jobs:**
  - red 23491: 12 failed, 19 passed;
  - green 23499: 31 passed;
  - mutants 23502: B, C, D and E all caught;
  - fresh-clone make test 23509: 877 passed, 2 skipped, 18 deselected; check_tracked 151 files clean. Slow and real-data suites **not yet run** on this commit; the reviewer runs them.
- **Rungs re-run, job 23510** (CPU; COMPLETED 0:0). Scores are in `~/skin-triage-run/scores-r12/`. Re-extracted classic features are value-identical to cycle 0 (max_abs_diff 0.0); only the pipeline hash changed.

**ISIC test AUROC [95% CI].** Primary is the biopsy rule (provisional decision 16), n = 1,993, 441 cancers, one image per group.

| Rung | Primary (biopsy rule) | All usable | Strict confirmed-only |
|---|---|---|---|
| classic | 0.811 [0.790, 0.830] | 0.820 | 0.703 |
| effnet_b3 | 0.878 [0.861, 0.894] | 0.884 | 0.805 |
| dinov2_vitb14 | 0.895 [0.879, 0.910] | 0.901 | 0.823 |
| panderm_base | 0.911 [0.895, 0.924] | 0.914 | 0.849 |

**Notes for the reviewer:**
- The T12.4 dimension (d = 150) was chosen by probing the same seed-4 data the test uses (job 23497). The shuffled-label margin is about 0.04. Judge whether the test is tuned to pass.
- PanDerm target scores are new in this run. They are saved, not summarised.
- The implementer typed `python3 -c 1` in a login-node command; auto mode denied it and nothing ran.

## Cycle 1 review (bfb4e19): CHANGES_REQUIRED on static findings; cluster checks pending (2026-12-21)
**Reviewer:** leakage-auditor. From about 15:00 IST the Plaksha MCP tools timed out on every call, so the reviewer could not read its jobs:
- 23557 (audit: mutants A–F, recompute, guards, greps);
- 23558 (T12.4 sweep, 16 seeds × 3 shuffles);
- 23559 (make test, make test-slow, make test-real).
Logs are in `~/skin-triage-run/review12c1/logs/`. **None of their results has been read.**

**Static findings (git and shell on the Mac only):**
1. **MEDIUM:** `classic.pipeline_hash` (`classic.py:138–155`) does not cover `features.decode_image` (`features.py:256–269`), which scales 16-bit input by 65535. The features can change while the hash stays the same. **Ruling:** include the decoder source and its constants in the hash, and add a test that a changed decoder gives a new hash. This blocks approval.
2. **LOW:** `_versions` (`heads.py:333–338`) omits Pillow, which classic resize and HSV conversion depend on. **Fix:** add it.
3. **LOW, record correction:** cycle 0 finding 2 said the bootstrap was keyed on lesion. In fact `fit_heads` already used `group` at bf4c4dc (`heads.py:178`). Only `one_per_lesion` was keyed on lesion. This record is corrected accordingly.
4. **LOW:** `one_per_group` picks the representative image **before** the biopsy rule (`heads.py:247–253`, 306–311). A group whose chosen image is an unconfirmed cancer would be dropped even if a confirmed image of the same group exists. The cycle 0 log shows 0 such groups today. **Fix:** assert that confirmed status is consistent within a group, or apply the rule before choosing.
5. **Known:** 11 ISIC patients span splits (decision 09, ruling 6).
6. **T12.4:** waits for the sweep (job 23558). The reviewer expects it may be flaky near the window. A robust design separates the two checks: shuffled labels at low d with about 2,000 groups, and the gap test at d near n/2.

**Verified on the Mac:**
- No DDI or MIDAS rows in any of 221 commits (only the prose data cards).
- The target split CSVs have no label columns.
- The milk10k draw hash matches `target_draws.sha256`.
- `fit_heads` and `out_of_fold` key on `group`.

**Process:** the reviewer typed `python3 -c 1` in a login-node command; auto mode denied it.

### Cycle 1 review: cluster results read by the orchestrator after the connection returned (16:20 IST)
- **Job 23559 (suites, fresh clone of bfb4e19):** make test 877 passed, 2 skipped; check_tracked 151 clean; test-slow 5 passed; test-real 9 passed, 4 skipped; test-real with weight and source paths set: **13 passed**. SUITE_EXIT=0.
- **Job 23557 (audit), AUDIT_EXIT=1:**
  - mutants A, B, C, D and E killed. **Mutant F survived:** the bootstrap and the choice of C keyed on lesion_id instead of group (`pytest_exit=0`). No test pins the group key inside `fit_heads` and `_select_c`.
  - **Recompute step failed in the reviewer's own script** (`KeyError: 'group'` after a merge; the score parquet also carries `group`). This is not a code defect, but **the AUROC recompute is still unverified.**
  - Features are value-identical to cycle 0 for all three datasets; the hashes are recorded.
  - No label-like feature columns.
  - Target parquets have no label columns; targets join with 0 labels missing features.
  - All 9 guard checks pass (a modified, renamed, swapped or unregistered file raises).
  - Overlaps: 0 groups, lesions or clusters across ISIC splits; 11 patients span splits (as known); 0 cross-dataset overlap.
  - **The decode demo confirms finding 1:** changing the decoder changed the pixels and the features, while the pipeline hash stayed the same.
- **Job 23558 (T12.4 sweep, 16 data seeds × 3 shuffles):**
  - the in-sample gap check never failed (0 of 16; gaps 0.27–0.39);
  - **the shuffled-label check failed in 17 of 48 runs on correct code** (AUC 0.404–0.559 against the 0.45–0.55 window).
  - **The shuffled check is flaky and tuned to its seed. It must be redesigned.**

**Cycle 1 verdict: CHANGES_REQUIRED.** To fix:
1. Finding 1: the decoder is in the pipeline hash.
2. Finding 2: Pillow is in the version list.
3. Finding 4: confirmed status is consistent within a group, or the rule is applied before the choice.
4. Mutant F: a test that pins the group key in the bootstrap and in the choice of C.
5. T12.4 shuffled check: redesigned to be stable. For example, low d with about 2,000 groups and a window derived from the null standard deviation, or averaged over fixed seeds. It must not fail on correct code across a seed sweep.
- **The next reviewer must recompute AUROC** for classic and panderm_base.

## Cycle 2 implementation (e26f989, 2026-12-21)
- **Commits:** main merged as 2274c82; fixes in e26f989.
- **Jobs:**
  - red 23607: 3 failed;
  - green and mutants 23617: 35 passed; **mutants A–F all killed**; the decode demo now gives `same_pipeline_hash=False`;
  - T12.4 sweep 23619: 48 runs, 0 failures; mean 0.494, range 0.452–0.541;
  - classic re-extraction and rung 23620: features value-identical; hash `classic-v1` → `3cab85d8…`; primary AUROC 0.8109 unchanged;
  - suites 23621: make test 887 passed, 2 skipped; test-slow 5 passed; test-real 9 passed, 4 skipped; check_tracked 151 clean; worst exit 0.
- **Fixes:**
  - the decoder source and DECODE_RULE are in the classic hash;
  - Pillow is in `_versions`;
  - `isic_test_metrics` raises on any cancer group that mixes confirmed and unconfirmed images (real data: none);
  - a mutant-F test pins the group key in `_select_c`, the bootstrap and `out_of_fold`;
  - T12.4's shuffled check is redesigned: 2,000 groups, d = 5, window 0.5 ± 4 null SD.
- **T12.4 window, orchestrator ruling:** the observed spread is 1.41× the Mann–Whitney formula, so ±4 formula SD is about ±2.8 observed SD, roughly a 0.5% failure chance per new seed. The test itself runs on **fixed seeds and is deterministic** (z = 0.85), so it cannot flake in CI. **Keep the window as derived.** Widening it to fit the sweep would be tuning the test to its data. If the test's seeds ever change, re-run the sweep.
- **Mixed confirmation in non-cancer groups** is not checked. That only moves negatives under the strict sensitivity rule, never the primary rule. Accepted as is; the reviewer may comment.
- **Process:** the implementer put `python3 -` into a Mac command and `python3 -c 1` into a login-node command; auto mode blocked both. Slips 10 and 11.

## Cycle 2 review (e26f989): APPROVED (leakage-auditor, 2026-12-21)
**Jobs:**
- 23629 audit: AUDIT_EXIT=1 from the reviewer's own script bugs, not the product. Recompute 103 PASS, 0 FAIL. Mutants A–H, F1 and F2 all killed.
- 23640 hash and feature checks: all cycle 2 checks pass. The only 2 failures are the pre-fix cycle 0 and cycle 1 manifests lacking Pillow.
- 23632 T12.4 sweep: 48 runs, 0 failures.
- 23633 suites, with weight and source roots set: make test 889 passed; check_tracked 151 clean; test-slow 5 passed; test-real 13 passed.

**Verified:**
- **AUROC recomputed** from saved scores and harmonised labels, matching results.json to 1e-9:
  - classic: biopsy 0.810884, all-usable 0.819648, strict 0.703447;
  - panderm_base: 0.910459 / 0.914299 / 0.848906.
- Split sha matches SHA256SUMS, and the F-chain build reproduces it.
- The decoder is in the classic hash; Pillow is recorded; the mixed-confirmation guard holds.
- Every guard holds; no target metric anywhere; no DDI or MIDAS path.
- Classic features are value-identical across cycles 0, 1 and 2.

**Merged into main as 08e67aa (normal merge).**

**Follow-ups (tracked in tasks.yaml):**
1. **HIGH, Task 10:** `features.pipeline_hash` (`features.py:236–249`) hashes the DECODE_RULE text, not the source of `decode_image`, so the deep rungs (DINOv2, EfficientNet-B3, PanDerm) could change features under the same hash. **Fix:** hash the decoder source as classic does, add a test, and re-record the deep-rung hashes (re-extract if the values change). This joins the existing Task 10 decode follow-up. **It must be done before Task 15 binds any threshold to a deep-rung hash.**
2. **MEDIUM, Task 12:** the score parquets (`heads.py:439`, `heads.py:453`) carry no `pipeline_hash` column; the hash is only in results.json and the manifest. **Fix:** add a `pipeline_hash` column to every score parquet and record each file's sha in the manifest. **Required before Task 15 or Task 16 reads the calibration scores.**
3. **LOW:** library versions are not in the classic hash (manifest only). **Fix:** refuse to run on a version change, or include the versions in the hash.
4. **LOW:** the T12.4 comment cites job 23611; the right job is 23619.
5. **Process:** decision 16 still needs the supervisor. All three rules are always reported.
- **Process slip:** the reviewer typed `python3 -c 1` on the login node; auto mode denied it (slip 12).
- **Main regression after the merge, job 23643** (fresh clone of 356ba7c; COMPLETED 0:0): make test 887 passed, 2 skipped; check_tracked 152 clean; test-slow 5 passed; test-real 9 passed, 4 skipped (the 4 need weight and source roots, not set in this job).

## Follow-ups 1 and 2: implementation and feature-identity check (e417482, 2026-12-21)
- **Branch:** `worktree-agent-af00b62e87679d091`.
  - `features.pipeline_hash` now includes the decoder source.
  - Score parquets carry `pipeline_hash` and are written and read through `write_scores` / `read_scores`; the manifest records each file's sha.
  - A reused output directory with different library versions is refused (heads output only).
  - The T12.4 comment is corrected.
- **Jobs:**
  - red 23644: 4 failed;
  - green 23646: 132 passed;
  - suites 23649: make test 894 passed; test-slow 5 passed; test-real 13 passed; all exit 0;
  - classic re-run 23648: ISIC metrics exactly equal to the approved values.
- **Feature identity, job 23647, FAILED its 1e-6 tolerance in 6 of 9 cells.** Max abs differences of 1.07e-6 to 1.65e-5 (DINOv2 on the targets, EffNet and PanDerm on ISIC); 3 cells were exactly 0. `features.py` has zero changed lines since the extraction commits, so the decoder is not the cause. **Hypothesis:** float32 rounding depends on GPU batch composition. The re-record was refused, as instructed.
- **Orchestrator ruling (decision rule set before the diagnostic is seen):**
  - run (1) a same-code noise floor, batch order forward against reversed; (2) a reproduction of the stored batch composition; (3) the feature scale; (4) the effect on head scores (ISIC only).
  - Re-record (copies into features-v2/, with a per-rung tolerance of 10× the noise floor) only if: (2) reproduces the stored rows within 1e-6; the noise floor is within 10× of the 23647 differences; and the head-score effect is below 1e-4.
  - Otherwise stop.
- **Process note:** the red and implementation commits were squashed into one. The red evidence survives in the job 23644 log; do not repeat this.
- **Diagnostic, job 23661 (COMPLETED 0:0), DECISION=PROCEED. All three checks of the pre-set rule passed for all three deep rungs.**
  - **Stored-batch reproduction:** with the original batch composition rebuilt, the stored rows are reproduced **exactly** (max diff 0.0) for 4 chunks per rung across ISIC, MILK10k and PAD-UFES-20.
  - **Same-code noise floor**, forward against reversed batch order: DINOv2 1.75e-5, EffNet-B3 1.13e-6, PanDerm 1.24e-5. These are within 10× of the 23647 differences.
  - **Feature scale (median |value|):** DINOv2 about 0.93, EffNet about 0.12, PanDerm about 0.18. So the noise is about 1e-5 of the typical value.
  - **Effect on head scores (ISIC):** DINOv2 0.0, EffNet 1.4e-7, PanDerm 1.3e-6, all well under 1e-4.
  - **Conclusion:** the 23647 mismatch was GPU float32 rounding that depends on batch composition, not a decoder change.
  - New hashes: DINOv2 `313517e9…`, EffNet-B3 `95d7d055…`, PanDerm `5b14963b…`. The recorded tolerance is 10× the noise floor.
  - The deep-rung heads re-run into `scores-v2/` is in progress (job 23680).
- **Deep-rung re-record, jobs 23661 and 23680 (COMPLETED 0:0):** `features-v2/` (copies, with the new hashes) and `scores-v2/<rung>/` written. **ISIC metrics equal the approved values to 4 dp for every rule:**
  - EffNet-B3 0.8784 / 0.8842 / 0.8054;
  - DINOv2 0.8953 / 0.9006 / 0.8225;
  - PanDerm 0.9105 / 0.9143 / 0.8489;
  - classic, earlier (job 23648), exact.
  - COMPARE_ALL_OK=True for each rung.
- **Code:** e417482 (branch `worktree-agent-af00b62e87679d091`). It needs an independent review before merge.

## Follow-up review (e417482): reviewer stopped before its report; evidence recovered from its logs, CHANGES_REQUIRED
- The independent reviewer's session ended before it wrote a verdict. The orchestrator read its job logs in `~/skin-triage-run/review-followup/logs/`; nothing was rerun.
  - **23691 rf-suites** (COMPLETED 0:0), merged tree of e417482 with main: make test 1067 passed, 2 skipped, 19 deselected; check_tracked 160 clean; test-slow 5 passed; test-real 14 passed.
  - **23693 rf-checks** (COMPLETED 0:0): all 18 sha256 checks of the original and `features-v2/` feature files PASS; the merged-code hash equals the `features-v2` manifest hash; v2 values equal the originals (ISIC DINOv2, 25,331 rows).
  - **23692** was cancelled by the reviewer and rerun as 23694.
  - **23694 rf-mutants** (FAILED 1:0 = mutants survived, not a crash): baseline 134 passed.
    - Killed: M1, M2 (decoder source in the hash), M5, M9, M10, M11 (write/read_scores), M12, M13 (version guard).
    - **Survived:**
      - M3 (`run` drops the `require_same_hash` call);
      - M4 (`require_same_hash` accepts mixed hashes);
      - M6 and M7 (the ISIC and target call sites write scores without `write_scores`);
      - M8 (the manifest drops the score file sha256).
- **Orchestrator ruling: CHANGES_REQUIRED.** Each survivor is a safeguard this follow-up adds with no test proving it works. Add tests that kill M3, M4, M6, M7 and M8 against the production code, with no change to scores or feature values. Then a narrow independent re-check of those five mutants and the suites. No new scope.
- **Tests added (caf6ec9, on e417482; tests only, +111 lines in `test_heads.py`):** 4 tests that drive `run()` end to end on synthetic data.
  - Jobs 23695–23697 were void red runs: a fixture bug (only cancers confirmed), fixed in the test helper.
  - 23700: 43 passed against the e417482 source.
  - 23702 (COMPLETED 0:0): baseline 136 passed; M3, M4, M6, M7, M8 all killed.
  - 23703 fresh clone (COMPLETED 0:0): make test 896 passed, 2 skipped; 152 files clean.
  - Sent for the narrow independent re-check.

## Narrow re-check of caf6ec9: INCOMPLETE (cluster outage); no verdict
- **Reviewer:** `code-reviewer` (Haiku, independent). Results it read live before the outage (its log folder is not reachable now):
  - 23704 rf2-suites (COMPLETED 0:0), merged tree 1f67e948 (main 818d25c + caf6ec9): make test 1071 passed, 2 skipped, 19 deselected; check_tracked 160 clean; test-slow 5 passed; test-real 14 passed, 0 skipped.
  - 23706 rf2-checks (COMPLETED 0:0): 100 of 100 data checks PASS. The merged-code hash equals the `features-v2` manifest hash for all three rungs; ISIC AUROCs equal the approved values.
  - 23705 and 23707 rf2-mutants (both cancelled by the reviewer): baseline 136 passed; M1 killed. **M2–M16 never ran**, so the kills of M3, M4, M6, M7 and M8 are not yet independently confirmed.
  - Static check: `e417482..caf6ec9` is tests only; the code under test is not stubbed.
  - LOW: the refusal tests use `match="milk10k"`; they should match `pipeline_hash`.
  - Follow-up: `read_scores` has no caller in `src/` yet.
  - Rule breaches, disclosed: `python3 -c 1` in an `hpc_run` command (blocked by the permission system, not retried); one `sleep 0`; frequent polling.
- **Cluster outage at about 23:09 on 21 December.** The login node master1 rebooted (`uptime` 1 min at 23:10) and came back with **no Lustre mounts**: `findmnt -t lustre` is empty, `/home` and `/scratch` sit on the local root disk, and the user's home is a fresh, empty folder. The data is expected to be intact on Lustre, which is not mounted. **All cluster work is paused:** no job, upload or write until the Lustre `/home` and `/scratch` are back and `~/skin-triage-run` and `/scratch/$USER/triage` are visible again.
- **To finish once the storage is back:** run M2–M16 on tree 1f67e948 in one CPU job; fix the two `match` assertions; then rule.
- **Outage update (23:25):** the login node still had no Lustre mounts 16 minutes after its 23:09 boot. `last -x` shows no shutdown entry before that boot, so the restart was unclean. A read-only check on compute node cn02 (job 23710, `srun`, output streamed back, no files written) shows both Lustre mounts present and `~/skin-triage-run`, its `features/` folders and `/scratch/$USER/triage` intact. **The data is safe; only the login node lacks the mounts.** Work stays paused: uploads, job scripts and log reads all go through the login node.
- **Outage over.** Seen at 23:34 on 22 December: both Lustre mounts are back on master1. Checksums match for all 9 `features-v2` files, the PanDerm weights, `milk10k.tar` and all 656 DDI images; all four tars matched on 22 December at 09:44 (job 23715). No loss found. The reviewer's scripts and logs in `~/skin-triage-run/review-followup2/` survived.
- **Backup:** scores, results and feature manifests copied to the Mac under `data/cluster-backup-2026-12-22/` (gitignored). Target scores in it stay unsummarised before Task 15. The five fine-tuned checkpoints exist only on `/scratch`.
- **Test precision fix (made by the orchestrator, tests only):** the refusal tests now match "milk10k features carry pipeline_hash" on the follow-up branch, on top of caf6ec9. The independent re-check of M2–M16 restarts on that commit.

## Follow-up re-check of b7f9537: APPROVED (agent review), merged 6fe60e3
- **Reviewer:** a fresh `code-reviewer` (independent). Tested tree e9152462 = main 53addc3 + b7f9537. Later main commits before the merge changed `registry/tasks.yaml` only. The orchestrator checked sacct and the log lines.
  - 23922 mutants (COMPLETED 0:0, 27:26): baseline 138 passed; **M1 to M16 all killed**, including the earlier survivors M3, M4, M6, M7 and M8. M17 is an equivalent probe: `join_features` already refuses mixed hashes.
  - 23923 suites (COMPLETED 0:0, 7:40): make test 1071 passed, 2 skipped; 160 files clean; test-slow 5 passed; test-real 14 passed.
  - `e417482..b7f9537` changes tests only, and the code under test is not stubbed.
- **Closed:** follow-ups 1 (decoder source in the deep-rung hash), 2 (hashed score files) and 4 (T12.4 job id), and 3 for the heads output (reused directory under other library versions refused).
- **Open (low):** `read_scores` has no caller in `src/` yet; Task 14 part B will be the first.
- **Use `features-v2/` and `scores-v2/` from now on.** The first versions stay as evidence.
- **Rule breach, disclosed:** the reviewer polled job state about 200 times.
- **Main regression after the merge, job 23943** (fresh clones of 6fe60e3; COMPLETED 0:0, 5:27): make test 1071 passed, 2 skipped; 160 files clean; test-slow 5 passed; test-real 14 passed, 0 skipped; split checksums OK. Log `~/skin-triage-run/main/logs/regress-6fe60e3-23943.out`.
