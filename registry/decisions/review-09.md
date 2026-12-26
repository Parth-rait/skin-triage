# Review 09: Task 9, duplicates, splits and leak checks

- **Branch:** `worktree-agent-a7ca84a2da5b1d6d8`, HEAD 4aee794. **Implementer:** data-engineer (Haiku).
- **Agent reviewer:** leakage-auditor (Haiku), in progress. **Human data reviewer (D8):** NOT DONE, not named yet.
- **Rules applied:** provisional decisions 07, 08 and 09. Not merged.

## Implementer evidence
- Red: 23269 (31 failed, 17 passed) and 23295 (1 failed, 49 passed).
- Failed on the way: 23274 (pandas mask bug and a message wording, fixed) and 23279 (split files not committed yet).
- Pixel evidence: 23275 and 23278, same sha256 `bb229ae4ee8d…f725e5`. (The agent's written report has one wrong character in this hash; the file and `build_report.json` agree.)
- Builds A and B: 23296 and 23297, byte-identical (T9.6, decision 01).
- Final fresh clone: 23301, make test 358 passed, real T9.2 passed, COMPLETED 0:0.

## Numbers (`registry/splits/build_report.json`)
- Calibration cancers: 251 MEL, 152 BCC, 37 SCC. SCC is at least 30, so D6 is not triggered.
- H1 cancers on MILK10k: 3,292 by lesion ID. Verified matches with ISIC remove none beyond the 859 shared lesions. **3,287 by duplicate cluster**: 5 pairs of BCC lesions inside MILK10k share a photograph.
- Contradictory duplicates: 15 pairs (2 ISIC, 13 PAD-UFES-20); 30 images excluded.
- 11 ISIC patients span splits, out of 30 with more than one lesion.

## Orchestrator findings before the audit
- **O1 (must fix).** The split files carry `group` but not `cluster_id`. Decision 09 ruling 4 counts one image per duplicate cluster, and for PAD-UFES-20 `group` is the patient, so later tasks could not apply the rule. **Fix:** add `cluster_id` to the split files, rebuild twice, and add a test that PAD rows of one patient can have different clusters.
- **O2.** `image_hashes.csv` and `verified_pairs.csv` existed only on `/scratch`, which can be wiped. The orchestrator copied both to `~/skin-triage-run/persist/task9/` with matching sha256.

Both go back to the implementer together with the audit findings, as one repair cycle.

## R9 agent audit (4aee794): CHANGES_REQUIRED; orchestrator arbitration
- **Auditor:** leakage-auditor (Haiku). Logs under `~/skin-triage-run/review9/`.
- **Auditor jobs, all COMPLETED 0:0:**
  - 23307: independent duplicate search over all 39,067 images, 8 orientations, 3,165,371 candidate pairs.
  - 23308: rebuild.
  - 23309: make test 358 passed; test-real 6 passed; all 7 sha256 sums OK.
  - 23310: 10 planted faults, 8 caught.
  - 23329: independent counts.
- The rebuild and all 200 draw hashes are byte-identical to the committed files.

**Orchestrator arbitration.** Jobs 23350 (failed on the orchestrator's own `_downsampled` slip), 23351 (failed on the orchestrator's own pandas errors) and **23352 (COMPLETED 0:0)**. Script `~/skin-triage-run/review9/scripts/r9_arbiter.py`; logs `arb-counts-23352.log` and `arb-texture-23352.log`.
- **F1, the ISIC_0062849 / ISIC_0063077 pair crossing calib and train: not a duplicate.** This holds for three independent reasons:
  1. **Fine texture.** A high-pass correlation, at the best of 8 orientations and with shifts allowed, gives 0.846. For the 300 cross-lesion look-alikes it is 0.03–0.86 (99th percentile 0.79); for 23 known cross-lesion copies it is 0.79–1.00 (median 1.00).
  2. **Metadata.** The ISIC metadata gives different people and sites: 70, male, anterior torso, against 45, female, lower extremity.
  3. **Look-alike cluster.** Both images also loosely match a cluster of other ISIC_005xxxx–007xxxx images (ISIC_0065845, ISIC_0058423 and others) at SSIM 0.93–0.95, the mark of a family of near-featureless crops rather than one copied photograph.
  - **Ruling:** the build's rule stands. The pair is listed in counts.md as a known look-alike, not linked.
  - The other 7 pairs the auditor found and we did not link are each within a single lesion already, so no leak.
- **F2, lesion keys: resolved.** The metadata and API lesion IDs define the same lesions: 11,847 each, every one matching exactly one of the other. 417 rows have only the API ID; none has only the metadata ID. Neither key crosses a split. The auditor's "22,431 disagree" compared two naming schemes, not two groupings.
- **Calibration melanoma 199 against 251: auditor script error.** With the auditor's own rule (ground-truth MEL, histopathology), the count is 735 rows, 251 lesions, 251 metadata lesions and 251 groups.
- **F4, labels: resolved, and the project's counts stand.** MILK10k's challenge file folds 176 confirmed squamous cell carcinomas *in situ* into its AKIEC class. Task 8 maps them to SCC, the plan's "SCC 649" includes them, and that mapping is already on the R8 list for the human label reader. The 14 melanoma-class lesions the project lacks are metastases, excluded by plan 3.3. Every ISIC 2019 ground-truth class matches the harmonised subtype on every image.
- **Target draws 0–5:** an independent check finds no lesion, group or PAD-patient crossing, and no MILK10k lesion shared with ISIC.

**Returned to the implementer:**
- O1: `cluster_id` column.
- F3: a real-data test that rebuilds the ISIC source split and draw 0 from raw and compares the committed sha256.
- F5: dataset names must be known exactly; unknown, mis-cased or padded names raise.
- F6: list the 5 MILK10k shared-photograph BCC pairs in counts.md.
- F7: document that the cross-dataset branch is a second line behind the group check.
- F8: no personal path in `slurm/task9_span_check.sh`.
- F1: counts.md records the look-alike pair with this evidence.
- F2: a real-data test that the two ISIC lesion keys define the same lesions.
- F9 is the orchestrator's: decision 09 now notes that 11 patients span splits in the final build.
- The auditor again ran `python3 -c 1` twice on the login node. It is logged.

## Repair cycle 1 (ab085b1): fixes in, back to the auditor
- **Implementer jobs:**
  - Red 23361: 14 failed, 55 passed.
  - Builds 23363 and 23364: run at the same time, all seven sha256 identical.
  - 23366 failed: a test bug and a wrong count in the F2 assertion, both fixed.
  - **Final fresh clone 23369, COMPLETED 0:0:** make test 748 passed, 135 tracked files clean; make test-real 9 passed; split sha256 OK.
- **`cluster_id` added:** every row keeps its group and split, checked row by row for the source split and both draw-0 files. The file hashes change only because a column was added.
- **MIDAS:** the implementer rightly did not make it test-only. Only DDI is test-only (plan 6.1). The orchestrator's brief was loosely worded; MIDAS stays a target dataset.

## Re-audit of ab085b1, first attempt: INCOMPLETE (no verdict)
- The auditor read the new code and uploaded both trees, but submitted no jobs before stopping. Code reading found no new defect: `cluster_id` is a split column (splits.py:57), the exact-name dataset guard is called at every entry (splits.py:85, 240, 257, 311), and `SEED_ROOT` is at splits.py:47.
- Not yet verified by any run: row-by-row membership (old vs new), mutants m7 and m8, the F5 probes, the fresh clone and an independent checker.
- Sent back to the same auditor with four parallel CPU jobs to run. No verdict is recorded until they are done.

## Re-audit of ab085b1: APPROVED (agent review)
- **Auditor:** leakage-auditor (Haiku, independent). Logs in `~/skin-triage-run/review9/`. All four jobs COMPLETED 0:0 (checked by the orchestrator with sacct and the log summary lines).
  - 23389, fresh clone: make test 748 passed, 14 deselected; test-real 9 passed; 135 tracked files clean; all 7 split sha256 OK.
  - 23390, membership: ISIC source (25,324 rows) and target draws 0, 1, 57, 199 (10,974 rows each) identical between 4aee794 and ab085b1 on dataset, image_id, group and split. `MEMBERSHIP_IDENTICAL True`. The only change is the new `cluster_id` column.
  - 23391, mutants: m7 (seed changed) is now caught by `test_f3_real_rebuild_of_source_and_target_draw0_matches_committed_sha256` (1 failed, 8 passed in the real-marked set). m8 is equivalent (the group check fires first), as already documented. F5 probes: 'DDI', 'ddi ', 'Milk10k' and '' raise; 'midas' in the pool is accepted.
  - 23392, independent checker on the committed files: 0 crossings of lesion, group, cluster or PAD patient between splits; 0 target rows share a group or cluster with ISIC; PAD `cluster_id` and `group` are distinct (O1). Of the auditor's own 118 verified pairs present in the splits, 1 crosses splits: ISIC_0062849/ISIC_0063077, the look-alike pair ruled in the arbitration.
- **Not checked:** the F1 texture evidence (accepted from 23352), T9.6 (Mac vs cluster hashes), the full counts.md text for F6/F1 (grepped only), membership for draws other than 0, 1, 57, 199 (covered by the target_draws sha256).
- **Merged** into main as b2022ed. Post-merge regression 23395 (cn02, COMPLETED 0:0, 3:08): make test 748 passed, 14 deselected, 135 tracked files clean; test-slow 5 passed; test-real 9 passed; all 7 split sha256 OK. Log `~/skin-triage-run/main/logs/post-merge9-23395.out`.
- **Still needed for DONE:** the human data reviewer (D8) signs R9, and the supervisor confirms provisional decisions 08 and 09.

## Post-approval finding (2026-12-21, orchestrator, prompted by an outside review pasted by Parth)
- **F-chain:** `mark_contradictions` (`src/triage/data/splits.py:135`) compares only directly verified pairs. Take a chain where A–B agree and B–C disagree, with A–C not a verified pair (hash > 4 or SSIM < 0.96). B and C are excluded, but A keeps its label, even though A shares a verified duplicate component with C, which carries a different label. Decision 09 ruling 3 means "the same pixels must not carry two labels", so the check must work on the **verified component**, not the pair.
- **Effect on the splits:** grouping already uses connected components (`dedupe.components`), so no cluster is ever split across sets. The gap affects only which images are labelled usable. Whether the real data has such a chain is **not yet measured**.
- **Ruling:** Task 9 is reopened for one narrow fix, test first:
  - (a) A labelled image is excluded as `contradictory_duplicate` if its verified component (verified links only, not lesion IDs) holds labelled images of two or more subtypes.
  - (b) A test plants the A–B–C chain.
  - (c) A real-data job reports how many images this adds.
  - If the number is 0, the split files and their hashes must come out byte-identical. If it is above 0, the splits get a new version and decision 09 is updated (plan Task 9: "a split change needs a new version and a decision record").

## F-chain fix: implemented and reviewed (2026-12-21)
**Implementer:** commit 1907045.
- New `contradictory_components`: verified links only, no lesion IDs.
- Red job 23477: 3 failed. Green job 23478: 71 passed.
- Real rebuild, job 23481: 0 extra images; all 7 split files byte-identical to the registry.

**Narrow R9 review (leakage-auditor): APPROVED.**
- Real rebuild, job 23501: all 7 files OK against `SHA256SUMS.txt`, and identical between fix and base. 15 contradictory components, each of 2 labelled rows. Extra exclusions 0; labels changed 0.
- Mutants, all killed:
  - pair-only checking (job 23493);
  - lesion IDs counted as links (job 23494, also caught by the real F3 hash);
  - placeholder subtype counted (jobs 23495 and 23496).
- Tests: job 23490, `test_splits` 75 passed. Job 23507: check_tracked 145 files clean. The only `make test` failure was the stale features test, fixed on main in 385d4e6.

**Merged into main as 28b47af.**

**Low follow-ups (non-blocking; for the next Task 9 touch):**
1. Correct the module docstring (`splits.py:10–13`): the checking is component-level, and the placeholder NONE is **not** compared.
2. Add the committed test for an already-excluded row bridging two labelled rows. The reviewer's scratch test passed (job 23492).
3. A dedicated sentinel for the unlabelled placeholder, instead of `NONE`.
4. Register the `real` pytest marker.
- **Main regression after the merge, job 23511** (fresh clone of 28b47af; log `~/skin-triage-run/main/logs/regress-28b47af-23511.out`; COMPLETED 0:0): make test 852 passed, 2 skipped, 18 deselected; check_tracked 147 files clean; make test-slow 5 passed; make test-real 9 passed, 4 skipped.
