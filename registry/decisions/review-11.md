# Review 11: Task 11, quality gate

## Implementation (ac91424, branch worktree-agent-ad4b06645c83d0f4a): code ready for review; gate not ready for use
- Files: `src/triage/scoring/gate.py`, `configs/gate.yaml`, `tests/scoring/test_gate.py`, `slurm/gate.sh`.
- **Implementer jobs** (CPU; logs in `~/skin-triage-run/task-11-gate/logs/`):
  - 23426 red: 22 failed, 1 passed, 2 skipped. FAILED 1:0, as expected.
  - 23428 green: 23 passed, 2 skipped.
  - 23429 ISIC train fit: tar checksum checked, 17,570 train images, 0 failures, 7,761 non-train rows never decoded.
  - 23444 fresh clone: make test 869 passed, 4 skipped, 18 deselected; 146 tracked files clean.
- **Fitted on ISIC train** (cluster file `isic2019_train_fit.json`): short side ≥ 450 px; blur ≥ 3.83; black share ≤ 0.398; white share ≤ 0.00042. Joint rejection 2.9%.
- **Pending:**
  - the clinical reference (no Fitzpatrick17k images yet);
  - the ISIC scope reference (DINOv2 ISIC features were not ready when the fit ran; they are now);
  - T11.3 (photo source needs Parth's approval) and T11.5;
  - the cut-off method questions in provisional decision 15.
- **Rule notes from the implementer:** a `tar -tf | head` listing of the 9.7 GB tar on the login node; background `sleep` on the Mac while waiting. Nothing downloaded; no GPU used.
- Sent to `safety-reviewer` for R11 on the code. The fitted values will be re-reviewed once decision 15 is settled.

## Cycle 0 review (ac91424): CHANGES_REQUIRED
- **Reviewer:** `safety-reviewer` (Haiku, independent). Logs `~/skin-triage-run/review11/`.
  - 23447: fresh clone, make test 869 passed, 4 skipped, 18 deselected, 146 files clean; HEAD verified. COMPLETED 0:0.
  - 23448: probes and 18 mutants; 15 killed. M10, M17 and M18 survived; M16 is equivalent. COMPLETED 0:0.
- **No route found:** corrupt, empty, truncated, wrong-type and random input all give RETAKE without raising; oversized JPEG, BMP and PNG headers are refused before decode; a NaN measure gives RETAKE; a wrong pipeline_hash raises; `load_gate` refuses.
- **Findings:**
  - **H1:** a 1 × 50,000 px image passes the pixel cap, but the resize to a 512 short side makes it about 13e9 px, so `check()` raises MemoryError. This is a denial-of-service path, and it breaks "never raises".
  - **H2:** NaN cut-offs make every measure pass, so status PASS.
  - **M3:** a Gate with no scope measure, or no measures at all, passes everything.
  - **M4:** an exception inside a measure escapes `check()`.
  - **M5:** a NaN reference group is hidden by `min()`, and the result depends on order.
  - **M6:** unknown or duplicate reference group names are accepted, so a target dataset could become a reference (a leak path).
  - **L7:** NaN features are accepted when fitting the scope reference.
  - **M8:** the fit's decode-failure branch is untested (M10 survives), so a silent drop is possible.
  - **M9:** M17 (fit accepts NaN) and M18 (blur on the original, not the 512 copy) survive.
  - **L10:** no image-format allowlist.
  - **L11:** `gate.yaml` cites the squashed fit commit and has no sha256 for the fit outputs.
  - **L12:** the fit path's leakage guard is untested, and an unknown commit is accepted.
- Today no caller uses the gate and `load_gate` always refuses, so no live route to MONITOR exists. The findings must still be fixed before any caller is built.

**Orchestrator ruling:** all twelve accepted.
- The format allowlist goes in `gate.py` only. The matching change in `features.py` `decode_image` (Task 10's file) is a follow-up, so two tasks don't edit one file.
- `check()` gets an outer guard: any exception gives RETAKE. Each named defect must also be fixed directly and tested; the guard is not the fix.
- The reviewer's advice on decision 15 is added to that record for the supervisor. The cut-off method is not changed in this cycle.
- **Rule note:** the reviewer used `sleep` inside `hpc_run` twice; disclosed.

## Notes added 2026-12-21 (orchestrator, prompted by an outside review pasted by Parth)
- **H1 memory figure, derivation:** a 1 × 50,000 px image, resized to a 512 px short side with the aspect ratio kept, becomes 512 × 25,600,000 = 1.31e10 px. Stored as RGB uint8 (3 bytes per pixel), one copy needs about 39 GB; float32 would be 4× that. The fix must refuse extreme aspect ratios **before** any resize, and a test must show peak memory stays bounded.
- **Open Images fetch bug:** `~/skin-triage-run/task-11-gate/openimages_build.sh` compared the list's `OriginalMD5` with `md5sum` hex after lowercasing it. Open Images gives `OriginalMD5` in **base64**, so every download failed: 2,031 MD5_FAIL, 0 kept. The script ran unattended on the login node for 72 minutes after its agent ended. The orchestrator stopped it (PIDs 673645 and 673735) and removed its `.part` files. **Fix:** compare base64 of the binary digest (`md5sum` hex → `xxd -r -p | base64`, or `openssl md5 -binary | base64`). Never lowercase base64. Stop after N consecutive failures instead of running through the whole list.
- **Follow-up from L10 is now tracked in `registry/tasks.yaml`** under Task 10: `features.py decode_image` needs the same format allowlist and aspect-ratio guard before any caller decodes untrusted uploads (Task 21).

## Cycle 1 implementation (f791d8a, 2026-12-21)
- **Commits:** 8d58b40 (the fit ran from this commit), a899593, a3b5a88, and f791d8a (merge of main 855c3ce).
- **Red job 23479:** 51 failed, 26 passed.
- **Mutants, job 23506:** M10 killed (1 failed); M17 killed (3 failed); M18 killed (1 failed).
- **Final make test, job 23508** (fresh clone of f791d8a): 928 passed, 4 skipped, 18 deselected; check_tracked 152 files clean; MAKE_TEST_EXIT=0.
- **Fixes:** every finding from H1 to L12 has a named test; see the implementer report in the session. H1 uses two engineering limits in `gate.py`, not fitted values: MAX_ASPECT = 8 and WORK_MAX_PIXELS = 4,194,304. They did not change the ISIC fit (0 failures).
- **gate.yaml** now cites 8d58b40 and the sha256 of both fit outputs. **Merge with `--no-ff`, never squash**, or the citation breaks again.
- **Risks for the reviewer:**
  - Pillow reports some phone JPEGs as `MPO`, which the JPEG/PNG allowlist refuses. That matters for clinical photos (T11.5).
  - The implementer ran `python3 -V` and `python3 -c 1` on the login node. Logged.

### Open Images integrity: orchestrator ruling
- With base64 decoding fixed, the list's `OriginalMD5` still matched only 1 of 70 files. The S3 ETag equalled the served file's MD5 on 4 of 4 probes. So the mirror's files are intact, but they differ from the original Flickr uploads that `OriginalMD5` describes.
- **Ruling:**
  - Transfer integrity is checked by the **single-part S3 ETag** (no `-`) equalling the MD5 of the downloaded bytes. A multipart or missing ETag counts as a failure.
  - Every kept file's sha256 is recorded in `MANIFEST.csv`, which fixes the set for reproducibility.
  - `OriginalMD5` agreement is reported as a count, not used as a gate.
  - The licence filter (CC-BY 2.0, exact match) and the non-skin label exclusions are unchanged.
- **This is not urgent:** T11.3 also needs the clinical pool and the ISIC scope reference to be fitted, so it cannot run yet in any case.

## Cycle 1 review (f791d8a): CHANGES_REQUIRED (safety-reviewer, 2026-12-21)
**Headline:** no input, injected fault or adversarial file reached PASS through `check()`, and no exception escaped it.
- **Probes, job 23522:** 67 cases, including a 30,000 × 30,000 PNG decompression bomb, which gave RETAKE in 0.01 s.
- **Mutants:** 11 of 12 killed (jobs 23523 and 23527).
- **ISIC header scan under the new limits, job 23524:** all 17,570 accepted. The largest aspect ratio is 1.55.
- **make test, job 23521:** 928 passed; check_tracked 152 files clean.
- **Named tests run against cycle 0 code, jobs 23517 and 23526:** 52 failed, 30 passed.

**Findings and orchestrator rulings:**
1. **HIGH (latent):** `Gate` keeps the caller's mutable cut-off dict, and `_fails` does not check the cut-off itself. A NaN or inf cut-off set after construction gives PASS (probes C1–C4).
   - **Fix:** freeze a copy of the cut-offs (a read-only mapping), and make `_fails` return True when a cut-off is not finite.
   - **Tests:** a NaN set after construction gives RETAKE, and mutating the original dict has no effect.
2. **MEDIUM:** three named tests also pass on cycle 0 (M5 order, M9 blur, L12 leakage guard). The WORK_MAX_PIXELS test fails only on a missing attribute.
   - **Fix:** make the M5 test catch the real defect, a NaN group changed after construction, checked in both orders.
   - M9 and L12 guard code that was already right; keep them as regression tests and label them so.
3. **MEDIUM, MPO:**
   - **Ruling: accept MPO** (phone JPEGs with an embedded second frame). Decode **frame 0 only**, with all header checks on frame 0. A test pins the frame-0 decode (a two-frame MPO whose second frame is out of bounds still gives the frame-0 result) and kills mutant G.
   - Refusing MPO would reject ordinary iPhone photos as RETAKE, which blocks T11.5 and clinical use.
4. **MEDIUM, 16-bit memory:** a 7,000 × 7,000 16-bit PNG peaks at about 2.2 GB, because `features.decode_image` makes int64 and float64 copies.
   - **Ruling for gate.py:** the pixel cap before decode depends on bit depth: 50 MP for 8-bit, 12.5 MP for 16-bit and other wide modes. A test bounds peak memory on a 16-bit input.
   - Streaming the conversion in `features.py` joins the **Task 10 decode follow-up** (it blocks Task 21).
5. **LOW:** `WORK_MAX_PIXELS` can never trigger when MAX_ASPECT = 8 (the largest working copy is 2.1 MP). **Ruling:** remove it and its test, and say in a comment why the aspect limit is enough.
6. **LOW:** an 8:1 noise strip passes quality by design, so only the scope measure can refuse it. Document this in gate.py.
7. **LOW:** a JPEG that decodes but is corrupted is not integrity-checked. This is a residual risk with no route found. Document it.
8. **LOW, `slurm/openimages_build.sh`:** bring it into line with the ETag ruling.
   - A single-part ETag must equal the MD5 of the downloaded bytes; a missing or multipart ETag is a failure (today a missing checksum is silently accepted, line 95).
   - Record sha256 in MANIFEST.csv.
   - Cap total draws at 1,000 as well as 50 consecutive failures.
9. **INFO, carried to Task 21 (app):**
   - reason codes are not user-facing text;
   - `internal_error` is logged and never blamed on the photo;
   - `oversized` wording must not call the photo poor;
   - PASS means "quality and scope passed", not "safe".

**Process:** the reviewer typed `python3 -V` and `python3 -c 1` on the login node; auto mode denied both and nothing ran. It also used `sleep 3` in `hpc_run`, and cancelled its own four clone-race jobs (23516, 23518, 23519, 23520). Logged.

## Cycle 2 implementation (9a0a437, 2026-12-21)
- **Commit:** 9a0a437 (normal merge of main as e4bdb67; no squash).
- **Jobs:**
  - red3 (new tests on f791d8a), job 23552: 26 failed;
  - green: 110 passed;
  - fresh-clone suites, job 23553: make test 962 passed, 4 skipped; make test-slow 5 passed; make test-real 9 passed, 4 skipped; check_tracked clean; worst exit 0;
  - mutants, job 23555: B, C, E, F, H, I, J, K and L killed; A, D and G not applied (the scripts target cycle 1 lines). The header and decode mutants were **unread** when the cluster connection dropped.
- **Finding 1, orchestrator confirmation of the design:** the gate freezes a **copy** of the cut-offs. Writing to the caller's dict afterwards has no effect, and a non-finite value inside the gate (reachable only through `object.__setattr__`) gives RETAKE. So the reviewer's probes C1, C3 and C4 now show PASS correctly: they change the caller's dict, which the gate no longer reads. **The cycle 2 reviewer must rewrite those probes to attack the frozen copy.**
- **MPO** is accepted, frame 0 only, with tests. **Bit-depth cap:** wide modes get max_pixels // 4; the 16-bit 7000² peak test is bounded at 64 MB. WORK_MAX_PIXELS is removed.
- **Open Images under the ETag ruling:**
  - BUILD_OK: kept 100, tried 100; ETag missing 0, multipart 0, mismatch 0; OriginalMD5 agreed 1 of 100 (counted only).
  - Log `~/skin-triage-run/task-11-gate/logs/openimages-build-r11c2.log`.
  - The cluster copy of the script (sha256 49ee7821…) equals the repo file at 9a0a437. The earlier partial run was moved aside, not deleted.
  - The Open Images data card is still to do (ledger).
- **Process:** the implementer ran `python3 --version` on the Mac (deviation 9).
- **Job 23555, read after the connection returned:** the header mutant (frame-0 header) and the decode mutant (last frame) were both **killed**; the decode control passed. The cycle 2 implementation is ready for its safety re-review.

## Cycle 2 review (9a0a437): CHANGES_REQUIRED, low findings only (safety-reviewer, 2026-12-21)
**Headline:** no photo-reachable route to PASS or to a raised exception.
- **Probes, job 23608:** 91 cases. Covered:
  - the frozen copy attacked through `object.__setattr__`, `dataclasses.replace`, copy and pickle;
  - MPO frame-1 bombs and corruption;
  - 16-bit header lies;
  - injected exceptions everywhere.
- **Mutants, jobs 23609 and 23623:** 20 of 21 killed. N7 survived (see F3).
- **Suites, job 23602:** make test 962 passed; test-slow 5 passed; test-real 9 passed, 4 skipped; worst exit 0.
- **Open Images, job 23612:**
  - 100 of 100 files pass `sha256sum -c` against MANIFEST.csv, and all are CC-BY 2.0;
  - a stub-curl drill confirms the ETag rule and both stops (50 consecutive failures; 1,000 draws).

**Findings and rulings, all to fix:**
1. **F1 (low, in-process only):** a float subclass with lying comparisons, put in via `object.__setattr__`, gives PASS. **Fix:** `_check` takes `float(c)` from each cut-off and requires `type(...) is float` and finite at check time.
2. **F2 (low, in-process only):** `measures` and `max_pixels` are not re-validated per call. **Fix:** re-validate the required measure names and stages, and `max_pixels`, inside `_check` on every call. Note that Python cannot fully prevent `object.__setattr__`.
3. **F3 (test gap):** mutant N7 (the non-finite clause removed from `_fails`) survives. **Fix:** direct tests that `_fails` gives True for a NaN or inf cut-off.
4. **F4:** the ETag comes from a separate HEAD request, not from the GET that delivered the bytes. **Fix:** capture headers with `-D` on the GET.
5. **F5:** no `curl --max-time`. **Fix:** add it.
6. **F6:** remove the stale cluster copy `~/skin-triage-run/task-11-gate/openimages_build.sh` (sha 67826bb6…). Record the sha of the script that ran in the Open Images data card.
7. **F7 (info):** an 8:1 strip relies on scope; already documented.
8. **F8 (info):** the diff f791d8a..9a0a437 shows `splits.py` only because main (including the reviewed and merged Task 9 F-chain fix) was merged into the branch. **No Task 9 change was made on this branch.**

## Cycle 3 implementation (c8f9fd1, 2026-12-21)
- **Commits:** 828035d (normal merge of main) and c8f9fd1.
- **Jobs:**
  - red 23628: 8 failed;
  - green 23630: 124 passed;
  - suites 23634: make test 976 passed, 4 skipped; test-slow 5 passed; test-real 9 passed, 4 skipped; worst 0;
  - mutants 23635 and 23658: all 21 killed, **N7 included**;
  - stub drill 23657 on the committed script: 8 modes, all match, including redirect handling;
  - probes 23636: 91 cases, 4 "unexpected", all explained. C_j and C_l refuse with a different exception type; E_png_hdr_1x1 gives RETAKE unreadable; C_u gives RETAKE `internal_error`. The status is always RETAKE.
- **Fixes:**
  - F1: sanitized exact-float cut-offs at check time;
  - F2: `_validate` on every check, with `max_pixels` an int > 0;
  - F3: direct `_fails` tests for non-finite cut-offs;
  - F4: ETag from the same GET (`curl -D`), reset on each `HTTP/` line;
  - F5: `--max-time 120`;
  - F6: the stale script moved to `~/skin-triage-run/task-11-gate/old/` (sha 67826bb6…).
- **For the Open Images data card:** the script that **built** the 100 kept images is sha `49ee78216b04…cee3ef` (the c2 version, the same as `git show 9a0a437:slurm/openimages_build.sh`). The new script (sha `659b783a…`) did not build them.

## Cycle 3 review (c8f9fd1): APPROVED for the code (safety-reviewer, 2026-12-21)
**Jobs:**
- 23662 suites: make test 976 passed; test-slow 5; test-real 9 passed, 4 skipped; check_tracked 152 clean; N7 killed.
- 23668 probes: 117 cases; `check()` raised 0 times; 6 unexpected, all explained below.
- 23664: ISIC header scan, 17,570 of 17,570 accepted.
- 23665: Open Images drill, 9 of 9 modes match.
- 23669: F6 verified.

**Routes to PASS found (scope is unfitted, so PASS means quality stage only):**
1. **A corrupt JPEG that still decodes** (E1 seed 3): 64 random bytes mid-file, and it decodes. A documented residual (`gate.py:69–70`); Pillow exposes no integrity signal. **For the supervisor:** record it as an accepted residual, or require an integrity check.
2. **Uniformly dark photos** (E4: every pixel 0–11): exposure counts only exact 0 and 255, per plan.md's definition. **This is a spec-level issue for the supervisor, linked to decision 15.** A dark-photo rule needs a dated decision, not a code change.
3. **RGBA with alpha = 0** (E6): `decode_image` drops alpha, so the hidden RGB is scored. **Follow-up:** a transparency policy (refuse, or composite onto a background). It belongs with the Task 10 decode follow-up.
4. **The `fails` side not validated (ATK_C1 and C2, in-process only):** `_validate` checks the stage but not `fails`, and `_fails` treats any side other than "low" as high, so it fails open. **Follow-up (low, before the gate goes live):** check `fails` ∈ {low, high}, pin the required sides, and have an unknown side return True.

**Other follow-ups (low):** a positive semi-definite check in ScopeReference; the probe harness expects TypeError but gets AttributeError (harness only).

**Merged into main as 4bf58f6 (normal merge; the fit commit 8d58b40 is in main's history, so the gate.yaml citation holds).**
- **Task 11 is not finished.** `gate.yaml` stays `not_ready`. Remaining:
  - the Fitzpatrick17k clinical pool and the ISIC scope reference (they need the Fitzpatrick17k-C images and the deep-rung hash follow-up);
  - T11.3 (the 100 Open Images photos are ready);
  - T11.5 on clinical photos;
  - the plan's "Done when" rejection report by dataset, camera, tone and cancer type, with the stop rule above 10%;
  - the four follow-ups above;
  - the Open Images data card (built by script sha 49ee78216b04…cee3ef).
- **Main regression after the merge, job 23671** (fresh clone of 63ac41e; COMPLETED 0:0): make test 1011 passed, 4 skipped; check_tracked 157 clean; test-slow 5 passed; test-real 9 passed, 4 skipped.

## Follow-ups that need no person (branch `worktree-agent-a8ef01030fcc1db80`): in progress, not reviewed
- **Done so far (84bcc1c):** the pass/fail side of each measure is pinned and an unknown side fails; shape, symmetry and semi-definite checks on the scope reference; drift tests that keep the gate's header limits equal to the hardened decoder's; the Open Images data card (100 photos, all CC BY 2.0, per-photo author, title, link and sha256; job 24218: 100 of 100 files verified).
- Old gate against new on 35 synthetic files (24223): no RETAKE became PASS; seven PASS became RETAKE, all from the hardened decoder's rules.
- **Orchestrator rulings:**
  - An all-zero scope matrix gives every photo distance 0, so everything would pass. It must be refused: strictly positive definite is required. This is a fail-open fault, not a question for the supervisor.
  - The implementer reported that no ISIC DINOv2 features exist. They do: `features-v3/isic2019/dinov2_vitb14.parquet`. **T11.3 therefore waits only for decision 15** (how the scope cut-off is fitted), not for a job.
- **Still to run:** mutants and the full suites on the final head, then an independent safety review.
- **Rule breach, disclosed:** `python3 -` once on the Mac with empty input; a second attempt was blocked.
- **Implementation finished (d319b65), sent to an independent `safety-reviewer`.** 24246 gate tests 178 passed, 2 skipped; fresh clone merged with main: 24247 make test 1476 passed, 3 skipped, 192 files clean; 24248 test-slow 6; 24249 test-real 14. Mutants (24250, 24251): 20 of 21 killed; number 11, the check after the fit, survives and is argued to be equivalent. 24252: old gate against new, no RETAKE became PASS.
- The scope matrix must now be strictly positive definite at construction, load and fit (red f9280db: 5 failed as intended).

## Follow-ups, safety review of d319b65: CHANGES_REQUIRED, narrowed by decision 2026-12-23-19
- **Reviewer:** `safety-reviewer` (independent). Logs `~/skin-triage-run/review11d/`.
- **No photo and no file gives a wrong PASS.** Old and new gate agree on all 52 crafted inputs. Suites on the merged tree: make test 1476 passed, 3 skipped (24275); test-slow 6 and test-real 14 (24276). Data card: 100 of 100 rows match manifest, source list and files (24279). The 1e-12 floor cannot refuse a correct reference: a real-size fit stays at least 650 times above it. Mutants: 22 of 26 killed, three equivalent (mutant 11 included), one test gap.
- **Rulings:**
  - **F1, fix the honest-mistake part:** a reference keeps its own read-only float64 copies, so that changing the caller's array later has no effect.
  - **F1, tiny but valid reference:** a precision scaled by 1e-200 is accepted, and everything would then pass. Nothing builds such a reference today, and `load_gate` refuses. **Requirement for the future `ready` path:** the reference file, its cut-off and the model hash are bound together by one recorded sha256, checked at load, and the reference is tested against known in-field and out-of-field features before use. Goes with decision 15.
  - **F4, fix:** refuse complex, boolean and object arrays.
  - **F5, fix:** an overflow in the eigenvalue step raises GateError.
  - **F6, fix:** a test with all five measures and one cut-off missing.
  - **F2 and F3: out of scope** (weights changed in memory, objects rewritten with `object.__setattr__`, lying subclasses). Recorded as limitations and passed to Tasks 21, 29 and 32.
- **Closing rule:** the orchestrator, who wrote none of it, checks this last diff and merges.
- **Rule breach, disclosed:** one `python3 -V` attempt on the login node, blocked and not retried.
- **Fixes at 2a3657a, checked by the orchestrator:** the code change is right (own read-only copies, refused array types, GateError on a failed eigenvalue step). 24314 gate tests 194 passed, 2 skipped; 24316 make test 1492, 3 skipped; 24317 test-slow 6; 24318 test-real 14. 24315: six of seven mutants killed; number 37 is argued equivalent.
- **Not merged yet:** four older tests were rewritten because the arrays are now read-only. They were the only tests that one non-finite group distance is never hidden by the other group, and that a non-finite scope value gives RETAKE. The code still does both, but no test would notice if it stopped. Returned for tests that reach those rules through bad features or an overflow.

## Follow-ups: APPROVED and merged (181255d)
- **Basis:** the safety reviewer found no photo and no file that gets a wrong PASS (d319b65). The orchestrator, who wrote none of it, read the remaining diff: the fixes at 2a3657a and the restored tests at 181255d.
- **The two guards have tests again,** reached by honest routes: NaN and infinite features, and an overflow in one group only, in both orders, with permissive and strict cut-offs. 24324: all four mutants killed on a green baseline.
- **Jobs (COMPLETED 0:0):** 24323 gate tests 202 passed, 2 skipped; 24325 fresh clone, make test 1500 passed, 3 skipped, 193 files clean. test-slow and test-real passed on 2a3657a (24317, 24318), and `gate.py` has not changed since.
- **The gate stays `not_ready`.** Remaining, all outside the agents' control:
  - decision 15 (supervisor): how the cut-offs are fitted. T11.3 waits only for this;
  - the Fitzpatrick17k-C images (Parth, from the authors): the clinical reference, T11.5 and the rejection report;
  - then the `ready` path, with reference, cut-off and model bound by one checksum.
- **Post-merge regression, job 24326** (fresh clones of 060630a; COMPLETED 0:0, 5:39): make test 1500 passed, 3 skipped; 193 files clean; test-slow 6; test-real 14; split checksums OK.
