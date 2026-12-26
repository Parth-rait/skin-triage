# Review 10: Task 10, features (code preparation, decision 10)

- **Branch:** `task-10-features`, first commit 926d56e. **Implementer:** task-implementer (Haiku).
- **Status:** rulings sent back before the independent review. Not reviewed, not merged.
- **Implementer jobs:** red 23270 and 23273 (34 failed each) and the red stage of 23289 (43 failed); final fresh clone 23298 (make test 351 passed, 119 files clean; real-weights tests 3 passed; COMPLETED 0:0). CPU only. No project image was processed.

## Orchestrator rulings before review
1. **Image IDs.** The `stem` rule already uses `download.image_id_from_member`, so the 2,074 ISIC `_downsampled` files get the right ID. (The first version of this record, d910379, wrongly called this a defect; the orchestrator had not read the function.) The remaining risk is the default: PAD-UFES-20 needs `basename`, and a forgotten setting would silently break its join. **Fix:** derive the ID rule from a required dataset name (ISIC 2019 and MILK10k: stem; PAD-UFES-20: basename). Unknown datasets raise, and no default exists. This matches Task 9's `dedupe.py`.
2. **EfficientNet-B3 input size: 288, not 320.** Plan Task 10 says "each model's own published input size". The weights' `config.json` gives `input_size` 288 and a separate `test_input_size` 320. timm's default data config and the model card's own example use 288, and plan Task 13 fine-tunes at "the size in the weights' own timm config". Using 288 in both keeps frozen and fine-tuned comparable. This is an orchestrator call, made before any score exists, and goes on the supervisor list. The implementer used 320 because the orchestrator's brief had said so.
3. **Tar identity.** For a registered dataset, the tar's sha256 must equal `registry/checksums/<dataset>.tar.sha256`, or the run stops.
4. **PanDerm facts accepted as published:** 768 numbers (class token after the final LayerNorm), bilinear, standard deviation 0.228 for the first channel. The strict loader stays.
5. **Output location:** features go to `/home` (plan 5.2) and the manifest records it. `OUT` stays a required argument.
6. **Sidecar files** (`.csv`, `.json`, `.txt`) inside archives may be skipped if listed in the manifest. Any other unknown member raises.

## Limits that stay open
- T10.1 and T10.2 are shown on CPU only. They must be repeated on the GPU after the smoke test.
- The PanDerm checkpoint is missing, so R10's question about zero missing weights cannot be answered yet.
- Two numerics tests and the guard tests were added after the red run, so nobody saw them fail first. The reviewer should run mutants on them.

## Rulings applied (1f15f62), still before review
- **Jobs** (logs under `~/skin-triage-run/task10/logs/`):
  - Red 23302: 20 failed, 32 passed.
  - 23304 failed on a test error about `crop_pct`; fixed.
  - Final fresh clone 23306: make test 363 passed; real-weights tests 3 passed; 121 tracked files clean; COMPLETED 0:0.
- A tar whose sha256 does not match the registered one is refused before any image is read (shown in 23306).
- **crop_pct ruling:** 1.0, from the pinned weights' `config.json`. timm's registry default of 0.875 is not used.
- **Mutants:** 11 of 12 killed. M5 survived: no test shows that the DINOv2 pin check is wired into loading. Returned to the implementer, together with the same check for PanDerm and for the checkpoint sha256.
- Next: an independent code review, once a reviewer slot is free. The human data and code reviewer (D8) must also sign R10.

## Wiring gap closed (2e70aaa), ready for review
- Job 23316 (fresh clone): make test 369 passed; real-weights tests 3 passed; 121 tracked files clean; COMPLETED 0:0.
- Mutants M5, M13, M14 and M15 (code pin and checkpoint checks for DINOv2 and PanDerm) are all killed by the tests aimed at them.
- Job 23315 failed because `/home` had reached its file limit (decision 12), not because of the code.

## Cycle 0 review (2e70aaa): CHANGES_REQUIRED
- **Reviewer:** code-reviewer (Haiku, independent). Logs under `~/skin-triage-run/review10/logs/`.
- **Jobs:**
  - 23336: fresh clone, make test 369 passed, 121 files clean; `-m real` 8 passed. (The implementer's "3 passed" covers `tests/scoring` only; the other 5 are the existing data tests, so the two agree.)
  - 23338: numeric comparison, COMPLETED 0:0.
  - 23348: 14 mutants, baseline 60 passed.
  - 23337 and 23339 were void because of the reviewer's own script errors.
- **Independent numbers:** features recomputed without importing our scoring code differ by exactly 0.0 for DINOv2 and EfficientNet-B3 on 5 synthetic images. The definitions match the pinned official code.

**Findings and orchestrator rulings**
- **H1 (high), accepted with a change.** MILK10k's tar also holds 958 unlabelled test images, and they would enter the feature file unmarked. **Fix:** every row records its source `archive` (train or test), the manifest counts rows per archive, and MILK10k test images are skipped by default and counted as `unlabelled_archive`. The extractor must not read labels: features stay independent of them. Joining to labels one-to-one is checked downstream, in Task 12.
- **M1, accepted.** Part files go to `/scratch`; only the final Parquet, the failures file and the manifest go to `/home` (decision 12).
- **M2, accepted.** Add tests that kill mutants A (feature order), C (crop rounding on odd sizes), G (decode rule in the hash), J (row accounting), L (RGB conversion) and M (finished parts are skipped). Mutant I is masked by a second guard and needs nothing.
- **M2b, accepted.** Decode tests on CMYK, RGBA, transparent palette, 16-bit greyscale, truncated JPEG and broken PNG. Each must give a correct RGB image or a logged failure. A 16-bit image must never be silently clipped.
- **M3, accepted.**
  - The manifest records the full runtime: Python, torch, torchvision, timm, Pillow, NumPy, pyarrow, CUDA, cuDNN, device and GPU.
  - Library versions stay out of `pipeline_hash`.
  - Checking the runtime when a threshold is used belongs to Task 12 and Task 21 and is noted there. It needs no change to `decide()`.
- **M4, accepted.** A lock file stops two jobs writing the same output. On resume, each finished part is read and checked, and redone if damaged.
- **M5, accepted.** Declare the packages as an optional `features` extra in pyproject.toml. Torch is listed as provided by the cluster and is never installed by pip.
- **L1:** keep the benchmark mode, which the plan's GPU discipline needs. Merge the numerics field into the runtime block.
- **L3, accepted.** Correct the wording: timm's registry gives `crop_pct` 0.875; we use 1.0 from the weights' `config.json`.

## Repair cycle 1 (b0c263f): fixes in, back to the same reviewer
- **Implementer jobs:**
  - Red 23362: 17 failed, 68 passed.
  - Green 23365 (fresh clone): make test 768 passed; 129 tracked files clean; real tests 4 passed.
  - Mutants 23368: the reviewer's A, C, G, J, L and M, plus stale-lock and damaged-part, all killed.
- **768 tests, up from 369:** main now carries the figure toolkit (683 tests at fe0a558), and Task 10 adds about 85.
- **Not run by the implementer this cycle:** the `features.sh` checks. The cluster tools timed out.

## Cycle 2 review (b0c263f): CHANGES_REQUIRED
- **Reviewer:** code-reviewer (Haiku, independent, same as cycle 0). Logs under `~/skin-triage-run/review10/logs/`.
- **Jobs:**
  - 23370: fresh clone, make test 768 passed, 14 deselected, 129 files clean; `-m real` 9 passed (the record above says 4 for `tests/scoring`; the other 5 are the existing data tests, as in cycle 0). COMPLETED 0:0.
  - 23371: 19 mutants and decode/lock probes, baseline 85 passed. COMPLETED 0:0.
  - 23372: `features.sh` checks on synthetic tars. Clean bench 0; dirty tree refused (2); wrong checksum refused (1); default extract skips the 3 MILK10k test images; `INCLUDE_UNLABELLED=1` includes them. COMPLETED 0:0.
  - 23373: cleanup.
- **Met:** H1, M1, M2b, M3, M5, L1, L3. All decode probes give RGB or a logged failure; 16-bit is scaled, not clipped.
- **Mutants:** 14 of 19 killed. Survivors: A (DINOv2 concatenation order), J (row accounting check disabled), P4 (part consistency check always true), and I (masked by a second guard, as ruled in cycle 0).
- **Conflict with the implementer's record:** job 23368 says A and J were killed. The reviewer shows the A tests use only the stub projection, so the real wrapper (features.py:171-173) never runs, and no J test injects a mismatch. The reviewer's mutants hit the production code, so their result stands.

**Orchestrator rulings (second failed repair: arbitrated here, per protocol)**
- **Required:**
  - **F1:** a test injects a row-count or ID mismatch into a chunk result and expects `FeatureError` (kills J).
  - **Mutant A:** a test runs the real DINOv2 wrapper concatenation on a tiny fake backbone and checks the class token comes first, then the mean patch token (kills A without downloading weights).
  - **F2:** non-finite feature values are rejected in the part check and again at finalise; the chunk is redone; a test proves it.
  - **F3:** tests for a readable part with a wrong ID set, a wrong failure count and a wrong hash, each redone (kills P4).
  - **F4:** create the lock with `O_CREAT|O_EXCL`; take over only on proof of death; a lock from another host with job_id `none` counts as live. Small, and it protects real output.
  - **F5:** declare `safetensors` in the `features` extra.
- **Optional in this cycle:** F6 (warn on any MILK10k archive whose name contains "Test" and is not the registered one), F7 (refuse untracked files under `src/`).
- No other changes. The numeric comparison from 23338 stands; the wrapper code must not change except as F-items require.

## Repair cycle 2 (559b37f): fixes in, back to the same reviewer
- The branch was squashed and rebased onto main b4e9fce: Task 10 is now one commit. Against b0c263f, the task files change by 263 insertions and 18 deletions (features.py, test_features.py, pyproject.toml, features.sh).
- **Implementer jobs:**
  - 23393: red attempt void (the test file lacked an import; 8 failed, 89 passed).
  - 23394 red stage: 5 failed, 92 passed against the cycle-1 features.py. The F3 and mutant-A tests pass on the old code; their red evidence is the mutant runs.
  - 23394 green (fresh clone): make test 780 passed, 14 deselected; 129 tracked files clean; `-m real tests/scoring` 4 passed.
  - 23394 mutants: A, J, P4, part-finite-check-removed and job-`none`-treated-as-dead all killed.
  - 23394 features.sh: clean bench 0; tracked edit refused (2); untracked file under `src/` refused (2, F7); wrong checksum refused (1).
- **Done:** F1–F5 required items, and the optional F6 and F7.
- **Not run:** a successful default extract through `features.sh` (needs a registered checksum; covered by a unit test instead). Slurm accounting state for 23394 not read by the implementer.
- **Rule break:** `python3 -c 1` on the Mac in cycle 1, disclosed again. Logged in process-deviations.

## Cycle 3 review (559b37f): CHANGES_REQUIRED, lock code only
- **Reviewer:** the same code-reviewer. Logs in `~/skin-triage-run/review10c/logs/`.
- **Jobs:** 23396 fresh clone, make test 780 passed, 14 deselected, 129 files clean; `-m real` 9 passed. 23397 mutants: baseline 97 passed; A, J, P4, Q1–Q4 and Q6 killed; Q5 (F6 warning removed) survived. 23399 probes and features.sh checks; 23400 F7 control; 23401 cleanup. All COMPLETED 0:0.
- **Met:** F1, F2, F3, F5, F7; F4 in part. The model wrapper code is unchanged since the numerics check.
- **Findings:**
  - N1 (medium): a lock takeover deletes the stale path without checking it still holds the record it read, so a concurrent run's fresh lock can be deleted (probe T1).
  - N2 (medium): if writing the lock record fails after the exclusive create, the lock file is left behind (probe L6). A new process recovers, because the pid is dead.
  - N3 (low): the F6 warning has no test (Q5 survives).
  - N4 (low): `features.sh` misses a gitignored file under `src/` (`--exclude-standard`).
  - N5 (info): "real 4 passed" is `tests/scoring` only; `-m real` over the whole suite gives 9. Both counts are right; no change needed.

**Orchestrator ruling**
- Fix N1–N4 in one narrow cycle. N1: take over by atomically renaming the stale file to a unique name, check that its content equals the record read, then delete it; otherwise back off and refuse. N2: unlink the lock on any exception during create and write, then re-raise. Each gets a test with the same interleaving or failure as the reviewer's probe.
- **To bound the churn:** verification is narrow. The reviewer reruns probes T1 and L6, mutant Q5, mutants that undo each new fix, and a fresh clone. A new finding outside these four items is recorded as a follow-up, not a new cycle, unless it is high severity or changes a feature value.
- Context: the plan allows one GPU job at a time, and extraction jobs are submitted only by the orchestrator, so a real concurrent start is unlikely. The fix is still cheap and protects output written once and used everywhere.

## Repair cycle 3 (3270e58): lock fixes in, back to the reviewer for a narrow check
- One commit on 559b37f: features.py, test_features.py, features.sh:34 (+123/-12).
- **Implementer jobs:** red 23402 (2 failed, 1 passed: N1 and N2 tests fail on the cycle-2 code); green 23403 COMPLETED 0:0 (make test 783 passed, 14 deselected, 129 files clean; `-m real tests/scoring` 4 passed; N4 probe refused a gitignored file under `src/`); mutants 23403/23404: N1 check forced true, N2 cleanup removed, N3 warning emptied and N4 `--exclude-standard` restored all killed. The first N3 mutant in 23403 was a broken edit and is void; 23404 replaces it.
- **Accepted deviation:** when the renamed stale file is not the record proven dead, the other run's lock is restored with `os.link` (never overwrites) and this run refuses. My ruling said "put nothing back", which would have left that run without its lock. Hard links work on `/scratch` and `/home` (both Lustre; checked by the orchestrator with `ln` on the login node).
- **Known limit, accepted:** a third run creating a lock in the short window between the rename and the link makes the link fail; the run then stops and names the moved file. This needs three simultaneous starts on one output; under one GPU job at a time this does not happen.
- **Rule note:** the implementer used two `sleep` calls in `hpc_run` while waiting; disclosed, no loop.

## Cycle 4 review (3270e58): APPROVED (agent review)
- **Reviewer:** the same code-reviewer, narrow scope per the cycle-3 ruling. Orchestrator checked sacct and the summary lines.
  - 23405 fresh clone: make test 783 passed, 14 deselected, 129 files clean; `-m real` 9 passed. COMPLETED 0:0.
  - 23406 probes and features.sh: T1 (Y's lock intact, X refused, no stale file left), L6 (no lock after a write failure, rerun starts); gitignored and untracked files under `src/` refused; dirty tree refused. COMPLETED 0:0.
  - 23407 mutants, baseline 100 passed: rename check forced true, unlink-on-failure removed, F6 warning emptied, link restore removed: all killed. The `--exclude-standard` mutant is killed by the features.sh check. COMPLETED 0:0.
  - 23408 cleanup.
- **Follow-ups (not blocking, per the ruling):** F-R1, the three-run window between rename and link (reasoned only); F-R2, a non-`FileExistsError` link failure leaves the moved file (links verified on `/scratch` and `/home`); F-R3, the fd is not closed if `os.fdopen` fails.
- **Merged** into main as ca74e5f.
- **Post-merge regression:**
  - 23409 (COMPLETED 0:0, 3:23): make test 846 passed, 2 skipped, 18 deselected; 142 tracked files clean; test-slow 5 passed; test-real 9 passed, 4 skipped; split sha256 all OK.
  - The 6 skips are Task 10 tests that need `TRIAGE_WEIGHTS_ROOT` and `TRIAGE_SOURCE_ROOT`, which `features.sh` sets and plain `make` does not (job 23411 shows the reasons).
  - 23412, same commit with those paths set (COMPLETED 0:0, 2:23): `-m real` 13 passed; fast suite 848 passed, 18 deselected, none skipped.
  - Logs: `~/skin-triage-run/main/logs/post-merge10-23409.out`, `pm10-skips-23411.out`, `pm10-real-env-23412.out`.
- **Follow-up F-R4 (process):** a real-marked test skips silently when the paths are unset, so `make test-real` can look green while not running. Either the Makefile sets the paths or real tests fail when they are missing. Until then, every regression sets them.
- **Still needed for DONE:** the human code reviewer (D8) signs R10; PanDerm weights need Parth's approval (Task 1.4).

## Post-merge: GPU benchmark 23413 and a defect from N4
- Job 23413 (GPU, `2g.48gb`, cn02, COMPLETED 0:0, 0:16), clean clone of ca74e5f, synthetic images only, 512 images:
  - DINOv2 ViT-B/14: 257 / 274 / 271 / 274 images/s at batch 16 / 32 / 64 / 128; torch peak memory 0.53 / 0.68 / 0.97 / 1.57 GB. nvidia-smi peak 3,124 MiB. Throughput is flat from batch 32: the GPU is not the limit.
  - EfficientNet-B3: **refused**, exit 2, "RUN_DIR has untracked files under src/".
- **Defect:** the DINOv2 run wrote `__pycache__` under `src/`, and the N4 check (no `--exclude-standard`) counts it, so any second run or resume in the same checkout is refused. None of the reviews ran two models or a resume in one checkout. Sent to the implementer as a narrow fix (branch `task-10-fix-pycache`): set `PYTHONDONTWRITEBYTECODE=1` and exclude only `__pycache__` from the `src/` check. Real extraction waits for this fix and the EfficientNet benchmark.

## Pycache fix (f5b9d67): reviewed by the orchestrator, merged f423553
- Diff: `slurm/features.sh` only. `PYTHONDONTWRITEBYTECODE=1`; the `src/` check ignores only `src/**/__pycache__/**`. Any other untracked or gitignored file under `src/` is still refused.
- Implementer job 23415 (CPU, COMPLETED 0:0): pycache present then second run, exit 0 both; gitignored `.pth`, untracked `.py` and loose `.pyc` under `src/` all exit 2; mutant (exclude removed) killed; make test 848 passed, 18 deselected, 142 files; `-m real tests/scoring` 4 passed.
- **Independent check: the failing scenario reproduced on the GPU.** Job 23416 (GPU, COMPLETED 0:0, 0:39), clean clone of f423553: DINOv2, then EfficientNet-B3, then DINOv2 again in one checkout, all exit 0; no untracked file under `src/` afterwards.
  - DINOv2: 260 / 277 / 271 / 271 images/s at batch 16 / 32 / 64 / 128; peak 0.53–1.57 GB.
  - EfficientNet-B3: 260 / 357 / 344 / 344 images/s; peak 0.53–3.91 GB.
- A shell-only, 3-line fix reviewed against the exact failure that found it; no separate agent review was run. Recorded openly here.

## Real feature extraction started (decision 10 conditions met: Task 9 agent-approved, T3.1–T3.4 passed)
- Run checkout `/scratch/$USER/triage/run/extract-f423553` (clean clone of f423553). Outputs under `~/skin-triage-run/features/<dataset>/<model>.parquet` with a manifest and failures file each. One GPU job at a time, chained with `afterany`.
- 23417 milk10k / DINOv2: COMPLETED 0:0, 1:07. Inputs 11,438; rows 10,480; failures 0; unlabelled test archive skipped 958. tar sha256 matches the registry; pipeline_hash `d6be0395…7de228`.
- Queued: 23418 milk10k / EfficientNet-B3, 23419 padufes20 / DINOv2, 23421 padufes20 / EfficientNet-B3, 23422 isic2019 / DINOv2, 23423 isic2019 / EfficientNet-B3.
- PanDerm waits for Parth's approval of the weights download (Task 1.4).

## Extraction progress (21 December)
- 23418 milk10k / EfficientNet-B3: rows 10,480, failures 0, unlabelled skipped 958.
- 23419 padufes20 / DINOv2 and 23421 padufes20 / EfficientNet-B3: rows 2,298 each, failures 0.
- 23422 isic2019 / DINOv2 running; 23423 isic2019 / EfficientNet-B3 queued.
- **PanDerm** (decision 14), run checkout `extract-ae0d8c6`: 23430 load-and-benchmark check (after 23423), then 23431 milk10k (only if 23430 succeeds), 23432 padufes20, 23433 isic2019, one at a time.
- Job 23427 `dlhw-all2` (GPU) runs under the same account but is not part of this project; it was not touched.
- Update: 23422 isic2019 / DINOv2 and 23423 isic2019 / EfficientNet-B3 done, 25,331 rows each, failures 0. PanDerm check 23430 passed (load with the registered sha256; 325–341 images/s; peak 0.50–1.40 GB). 23431 milk10k / PanDerm 10,480 rows and 23432 padufes20 / PanDerm 2,298 rows, failures 0. 23433 isic2019 / PanDerm running.
- Update: 23433 isic2019 / PanDerm COMPLETED 0:0 (4:33), 25,331 rows, failures 0. **All nine feature sets exist** (3 datasets × DINOv2, EfficientNet-B3, PanDerm), every one with 0 failures. Task 10's "Done when" is met for every available dataset (MIDAS and DDI are test-only and are extracted separately when needed; Fitzpatrick17k has no images).

## Main was red from ae0d8c6 until 385d4e6 (2026-12-21)
- **Cause:** `tests/scoring/test_features.py::test_config_lists_the_three_models_with_expected_widths` still expected `panderm_base` to be `needs_human` with no checksum. Decision 14 (approved by Parth) set it to `ready` with sha256 `be1e0fb1…1ff1`. The Task 9 fix agent found it in its job 23487, where the same assertion fails on main at 824f499.
- **Fix (orchestrator, 385d4e6):** a mechanical sync with decision 14. The test now asserts `ready` and the exact registered sha256; no other change.
- **Main regression job 23488** (fresh clone; log `~/skin-triage-run/main/logs/regress-385d4e6-23488.out`; COMPLETED 0:0): make test 846 passed, 2 skipped, 18 deselected; check_tracked 147 files, no violations; make test-slow 5 passed; make test-real 9 passed, 4 skipped (the 4 need `TRIAGE_WEIGHTS_ROOT` and `TRIAGE_SOURCE_ROOT`).
- **Lesson:** a task that changes a config (Task 1.4) must run `make test` on main before committing.

## Decode follow-up: opened 2026-12-23, scheduled before Task 15 (orchestrator ruling)
- **Why now:** since 6fe60e3 the decoder source is part of every deep-rung `pipeline_hash`. Hardening `decode_image` later would change every hash after registration has bound thresholds to them.
- **Scope:** format allowlist; aspect-ratio and pixel guards read from the header before decoding; MPO handled as frame 0, explicitly; 16-bit conversion in bounded memory; a transparency rule.
- **Transparency rule:** an image whose alpha channel is fully opaque is accepted as now. Any other transparency is refused as a logged failure, never silently flattened.
- **Hard condition:** no study image may change. Every image in the ISIC, MILK10k and PAD-UFES-20 tars that decodes today must decode to a byte-identical RGB array with the new code, and none may become refused. If even one changes, stop and report: that would be a scientific change needing the supervisor.
- **If the condition holds:** features cannot change, so nothing is re-extracted. Copies carrying the new hash go to `features-v3/` and `scores-v3/`, and ISIC metrics must equal the approved values exactly.
- Task 14B's real ISIC figures wait for `scores-v3/`.
- **Interim (branch `worktree-agent-a87b3fb22268ddfa0`, 7f9616d):** code and tests written; not reviewed. Red 23949: 13 failed for the intended reasons (23948 had a fixture bug). Green 23951 (fresh clone): make test 1091 passed, 4 skipped; test-slow 5; test-real 14.
  - Mutants 23956: G1–G9 killed. The run then stopped on a search-text error in the mutant script; G10, H1–H3 and W1 still to run. sacct shows COMPLETED 0:0 only because the script ended in `echo`; its real exit was 1.
  - Limits chosen: JPEG, PNG and MPO only; 50 MP (12.5 MP for 16-bit); aspect ratio at most 8:1.
  - **The hard condition is undecided:** the all-image comparison, job 23964, is still running. Nothing is written to v3 until it is clean.
- **Process:** the orchestrator's ban on waiting loops made agents stop early or poll hundreds of times. Bounded waits (`timeout 100`, 15 s sleeps) are now allowed.
- **The hard condition holds (job 23964, COMPLETED 0:0, COMPARE_EXIT=0):** old and new decoder give byte-identical RGB arrays for all 39,067 images: ISIC 25,331; MILK10k 11,438 (test archive included); PAD-UFES-20 2,298. VIOLATIONS=0, counts as expected.
  - Real formats: JPEG RGB everywhere except PAD-UFES-20, which is PNG (858 RGB, 1,440 RGBA, all fully opaque).
  - Largest real image 12,075,624 pixels (limit 50,000,000); largest aspect ratio 1.55 (limit 8).
- **Mutants complete:** G1–G9 in 23956, and G10, H1–H3 and W1 in 23967 (MUTANTS_EXIT=0). All 14 killed.
- The v3 restamp, job 23970, waited over an hour on an 8 h request. The orchestrator lowered it to 2 h 30 min (expected need about 50 min).

## Decode follow-up, review of 7f9616d: CHANGES_REQUIRED
- **Reviewer:** `code-reviewer` (independent). Logs `~/skin-triage-run/review10e/logs/`. Key lines checked by the orchestrator.
- **Study data is safe:** its own comparison (24005) found 1,500 ISIC, 1,500 MILK10k and all 2,298 PAD-UFES-20 images identical. The author's full comparison script was read and judged sound. Gate (24016): 518 samples, no RETAKE became PASS, nothing raised.
- Suites on the merged tree (24004): make test 1093 passed, 2 skipped; test-slow 5; test-real 14.
- **The restamp job 23970 was cancelled by the orchestrator before it started.** The fixes below change the hash, so its output would have been void. Nothing was written to v3.

**Findings and rulings**
1. **F1 (high), accepted.** Damaged PNG files make Pillow raise ValueError or SyntaxError, which `extract` does not catch, so one bad file stops a whole run (31 of 7,000 fuzzed files, and a 20 MB text chunk). It was there before this change. **Fix:** inside `decode_image`, let OSError through and turn every other `Exception` into ImageDecodeError with the original as its cause. Do not widen `extract`.
2. **F2 (high), silently incomplete images.**
   - **PNG, accepted:** a file whose header claims more rows than its data holds decodes with black rows. **Fix:** check that the decompressed data has exactly the length the header implies (interlaced files included), reading in bounded chunks. Refuse otherwise.
   - **JPEG, known limit:** a JPEG cut in the middle and closed with a valid end marker is padded by the library, which reports nothing. Detecting that needs an entropy decoder of our own. Ordinary cut-off files, without the marker, are refused already. **Ruling:** not fixed here. DECODE_RULE must stop promising "never a partial image" for JPEG. It becomes an open hazard for Task 21 (upload checks) and the risk file, Task 30. No study image is known to be affected; the reviewer could not test for it.
3. **F3 (medium), accepted.** 16-bit colour PNGs lose precision and their alpha silently. **Fix:** read the bit depth from the header and refuse 16-bit colour, grey-alpha and RGBA. 16-bit grey stays as it is. No study image has this format.
4. **F4 (medium), accepted.** Kill m01, m03, m04, m08, m12, m22 and m28. Equivalent, as argued: m15a, m23, m25, m26.
5. **F5 (medium), accepted.** `test_dinov2_correct_pin_imports_then_checks_the_checkpoint` fails when the whole file runs with both weight paths set. A test-isolation fault, also on main. Fix the fixture.
6. **F6 (low), to settle before Task 15:** whether the fine-tuned model's scores are bound to a decoder version. The implementer and the reviewer disagree. Check `finetune.py` and state the answer with line numbers.
- These refusals affect no study image and only make the decoder stricter, so they need no supervisor decision. **The hard condition is re-run on all 39,067 images with the fixed code before any restamp.**
- **Rule breaches, disclosed:** `python3 -c 1` on the login node; one plain sleep. After the permission check refused an edit of the reviewer's own script on the cluster, it wrote a second script that did the same job. Nothing outside its folder was touched, but a refusal should be reported, not worked around.

## Decode follow-up, repair cycle 1 (7fa4fc0): fixes in, back to the same reviewer
- **Commits:** 2b3ef9b red (24033: 11 failed as intended), b885543 implementation, 46ff95b test fixes, 7fa4fc0 merge of main (no `src` or `tests` change).
- **Rulings 1 to 5 done.** Every error that is not an OSError inside `decode_image` becomes ImageDecodeError; PNG data must have exactly the length its header implies, interlaced files included; 16-bit colour and alpha PNGs are refused; the JPEG limit is stated in DECODE_RULE; the test-isolation fault is fixed.
- **The hard condition holds again, all 39,067 images identical** (24051 ISIC 25,331; 24052 MILK10k 11,438; 24053 PAD-UFES-20 2,298; COMPARE_EXIT=0 each; checked by the orchestrator).
- Crafted files (24054, 68 cases) and fuzz (24055): no error other than OSError escapes. Mutants (24048 to 24050): all killed except m23, m25 and m26 (equivalent) and m15 (does not compile, so it counts as neither).
- Suites on the final head (24068): full `test_features.py` 139 passed; make test 1111 passed, 2 skipped; test-slow 5; test-real 14.
- **Ruling 6, answered:** the fine-tuned model's SCORES are bound to the decoder through `extract` and `pipeline_hash`. Its CHECKPOINTS are not: the training record stores no decoder hash. Harmless today, because every training image decodes identically. **Follow-up for Task 13 (low):** record the decoder hash at the next training run. Its score tables need the v3 stamp before Task 15 uses them.
- The restamp is written as separate jobs of 30 minutes or less and waits for the re-review.

## Decode follow-up, re-review of 7fa4fc0: the fixes hold; CHANGES_REQUIRED on one sentence and the restamp scripts
- **Reviewer:** the same `code-reviewer`. Logs `~/skin-triage-run/review10f/logs/`.
  - Suites (24086): full `test_features.py` 139 passed; make test 1111, 2 skipped; test-slow 5; test-real 14.
  - Own comparison with a new seed (24087): 1,500 ISIC, 1,500 MILK10k and 2,298 PAD-UFES-20 images identical.
  - Crafted files and 7,000 fuzzed files (24089): no error other than OSError escapes.
  - PNG length check (24103): 319 of 320 checks passed on files from its own encoder. The one failure was a wrong expectation in the reviewer's script.
  - Mutants (24090, 24091, 24104): all killed except the three equivalent ones and m15 (does not compile).
- **Rulings.** All text and behaviour of the decoder is settled here, so that the hash changes only once more.
  - **R1, fix:** the JPEG sentence in DECODE_RULE also covers a header that claims more rows than the data holds.
  - **R3, keep and pin:** a PNG whose orientation data (eXIf) is damaged is refused. Its true orientation is unknown, and refusing is the safe answer. Add a test. No study image is affected.
  - **R2, fix in `extract`, not in the decoder:** turning every unexpected error into a logged failure could let a programming mistake fail every image quietly. `extract` must stop with FeatureError when more than 1% of the inputs fail, after writing the failures file. The study data has zero failures. This does not change the hash.
  - **R4, fix:** the restamp pins one commit and checks HEAD against it; writes the commit and the comparison log into the v3 manifest; refuses to run without that comparison; fails when an expected dataset file is missing; and uses real raises, not `assert`.
- **The all-image comparison stays valid** only if the source of `decode_image` is unchanged from 46ff95b. The author proves that by comparing the source text of the function. If the function changes at all, the comparison is run again.
- The orchestrator checks this last diff, then merges. The restamp pins the merge commit on main.

## Decode follow-up: APPROVED and merged (c55d74c)
- **Basis:** the independent reviewer confirmed the fixes at 7fa4fc0 and left two conditions, R1 and R4. The orchestrator, who wrote none of this code, read the remaining diff `7fa4fc0..c55d74c`: the JPEG sentence, the 1% stop in `extract` (at least 5 failures and more than 1%, with the failures file written first) and tests. `decode_image` is byte-identical to 46ff95b, so the 39,067-image comparison stands.
- **Jobs, checked by the orchestrator (all COMPLETED 0:0):** 24121 suites on a fresh clone: full `test_features.py` 146 passed; make test 1118, 2 skipped; test-slow 5; test-real 14. 24122: nine mutants killed on a green baseline (24112 was void: its baseline was red). 24123: 12 of 12 guard tests for the restamp.
- **Restamp:** pinned to the merge commit on main, in jobs of 30 minutes or less, after the post-merge regression is green.
- **Post-merge regression, job 24129** (fresh clones of 75e313f; COMPLETED 0:0, 5:39): make test 1118 passed, 2 skipped; 161 files clean; test-slow 5; test-real 14; split checksums OK. The v3 restamp started on this commit.

## v3 restamp: done and checked (pinned commit 75e313f)
- **Outputs, read-only, each with SHA256SUMS.txt:** `~/skin-triage-run/features-v3/` and `~/skin-triage-run/scores-v3/`. **Use v3 from now on.** Older versions stay as evidence.
- **Hashes:** DINOv2 `ea4e67df…`, EfficientNet-B3 `36c71a0d…`, PanDerm `8c54c2b5…`, classic `64ba2c62…`.
- **Jobs:** 24139 guard; 24141 record and verify; 24142 and 24144 classic features with strict comparison; 24150 classic, 24153 DINOv2, 24155 EfficientNet-B3 and 24156 PanDerm heads: all COMPLETED 0:0. 24140 failed on a path error; 24152 and 24154 failed on a checkout race. None of the three wrote anything, and all were rerun.
- **Orchestrator's own check, job 24164,** with a separate script:
  - all 9 deep feature files equal the ORIGINAL extraction value for value;
  - all 16 score files equal v2, and each carries the hash of its features;
  - both checksum lists verify.
  - The job exited 1 on four `results.json` comparisons. That was a fault in the check, which did not exclude file paths. A plain diff shows that only paths and hashes differ, and every metric is identical. The 12 AUROC values also equal the Mac backup taken before the restamp.
- **Fine-tuned model:** its five best checkpoints are copied from /scratch, which can be purged, to `~/skin-triage-run/task-13-finetune/ckpt-best/` with checksums. Its score tables still carry the old hash and need the same restamp before Task 15.
- **Rule breach, disclosed:** one `python3 -c 1` attempt on the login node, blocked by the permission check and not retried.
