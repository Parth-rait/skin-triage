# Review 07: Task 7 (download and data cards)

- **Branch:** `worktree-agent-ac705d3e7d671d741`. **Implementer:** data-engineer (Haiku).
- **Agent data reviewer (R7):** code-reviewer (Haiku, independent).

## Cycle 0 (reviewed 0977970): CHANGES_REQUIRED (cards; one test gap)
**Implementer:**
- Red runs 23141 and 23152.
- Green job 23154: 236 passed.
- Real build job 23155: four tars, VERIFY fail=0.
- Final verify job 23162: rebuild identical ×4; make test 236 passed; check_tracked 93 files.

**Reviewer:**
- **Job 23167** (fresh clone of 0977970, COMPLETED 0:0; log `~/skin-triage-run/review7/logs/r7_review-23167.out`):
  - make test: 236 passed; check_tracked 93 files clean.
  - `verify()` passes on all four canonical tars.
  - padufes20 and fitzpatrick17k_c were rebuilt from raw and are byte-identical to their recorded sha256. ISIC and MILK10k were checked by `verify()` and raw sha256 only.
  - Raw sha256 check: all OK. Raw tree: 373 files, 13,766,403,627 bytes; only the empty stray file is gone.
- **Mutants, job 23180:**
  - skipping the hash check: caught (T7.1, T7.3);
  - `except BaseException` → `Exception`: caught (T7.3);
  - no unlink of the `.part` file: caught (T7.3);
  - **direct write instead of `os.replace`: NOT caught.**
- **Licences checked against the primary sources,** fetched on the login node:

| Card | Licence correct | Quotes and details |
|---|---|---|
| isic2019 | yes (22,428 / 2,903 recounted) | known problem #2 is wrong: see F3 |
| milk10k | yes | correct |
| padufes20 | yes (CC BY 4.0) | attribution "Data in Brief 2020" unverified |
| fitzpatrick17k_c | conclusion correct (UNRESOLVED, stricter terms applied) | one quote not found; date wrong |
| ddi | substance correct | "agreement not read" is wrong; the agreement is public |
| midas | substance correct | wrong page cited |

- All six cards answer No to sending images to an outside service.

**Findings and orchestrator rulings:**
- **F1** Fitzpatrick17k-C card: quote the exact Zenodo licence sentence, add the record title, and give publication 2024-06-11 and v1.1 2024-07-14. **Fix.**
- **F2** DDI card: quote the public agreement (clauses 1, 3, 5, 7, 9 and governing law) with its URL and read date. **Fix.**
- **F3** ISIC card: the challenge CSVs use `_downsampled` IDs for 2,074 rows. Only the API uses base IDs. **Fix the card,** and state the join rule: strip `_downsampled` before joining a challenge CSV to API metadata. Task 8 already uses the API only; Task 9 must follow the join rule.
- **F4** Licence policy. **Ruling (provisional; a human must confirm):**
  - For every package, the project applies the **most restrictive licence stated anywhere for that package**. ISIC 2019 is therefore treated as CC-BY-NC as a whole, as its ATTRIBUTION.txt says. Per-image CC-0 is recorded, but nothing relies on it. This matches the Fitzpatrick17k-C handling.
  - In `configs/datasets.yaml`, `restricted` means that a **signed data-use agreement is required** (DDI, MIDAS). Non-commercial terms are carried in `licence`. Document this in the yaml and in the Pydantic field description.
- **F5** The atomic rename is untested. **Fix:** add a test that fails if `os.replace` is bypassed. For example, make the final write raise mid-way and assert that no final tar exists and a retry succeeds, or monkeypatch `os.replace` and assert it was called with the `.part` path.
- **F6** MIDAS card: cite the AIMI commercial-use page correctly; mark "796 / 734 / 62" as unverified or remove it. **Fix.**
- **F7** Fitzpatrick17k-C card: record the `fitzpatrick` value counts from job 23167, and document `-1` as "unknown". Task 8 already maps -1 to an unknown tone at labels.py:296; nothing is dropped. **Fix.**
- **F8** PAD card: mark "Data in Brief 2020" as unverified, and cite the Mendeley record and the DOI given on the page. **Fix.**
- **F9** ISIC and MILK10k cards: say that the two LICENSE texts are byte-identical. **Fix.**
- **F10** `zip_image_ids` silently skips members that are not .jpg. **Fix:** allow only known sidecar names (ATTRIBUTION.txt, LICENSE.txt and any others actually present); raise on any other member. Make `summarise` consistent.
- **F11** `download_raw.sh` greps the `next` link on the login node. **Ruling:** acceptable. Finding the next page URL is part of carrying out the network fetch under decision 03: it computes nothing and parses no data. Record that in a comment. **Fix** the stale path comments.
- **F12** DDI and MIDAS cards: add an explicit "Who may use it" section. **Fix.**
- **F13** ISIC and MILK10k cards: say that the packed challenge GroundTruth CSVs must not be used for diagnosis. **Fix.**

**Reviewer process note:** the reviewer's first curl of the public licence pages ran on the Mac (into scratch only). It re-fetched them on the login node, and those copies are the ones quoted. No Python ran on either.

**Human decisions (added to the supervisor list):**
1. Fitzpatrick17k-C licence: CC BY 4.0 or the inherited CC BY-NC-SA 3.0?
2. ISIC per-image CC-0 against the whole-set CC-BY-NC (provisional ruling F4).
3. Confirm that this project's use is non-commercial research.
4. DDI: clause 1 (personal use) and clause 3 (individual registration), given shared scratch and agents. Who accepts?
5. DDI clause 7 (not for diagnosis or patient care) and the Task 21 research app.
6. MIDAS: who reads and accepts the Redivis terms?

## Cycle 1 (05341ac code; e602b42 card line): CHANGES_REQUIRED (PAD card; 2 small items)
**Implementer:**
- Red job 23210 (F10).
- Fresh clone, job 23211: 308 passed; check_tracked 108 files; verify fails on 0 of the 4 tars; milk10k, padufes20 and fitzpatrick17k_c rebuild identically; the F5 mutant is caught.
- The isic2019 rebuild in job 23211 raised `OSError: [Errno 14] Bad address`. In job 23214, two retries were both byte-identical to the canonical tar.

**Reviewer job 23217** (own fresh clone; log `~/skin-triage-run/review7/logs/r7_cycle1-23217.out`, COMPLETED 0:0):
- make test: 308 passed, 10 deselected; check_tracked 108 files, no violations.
- verify(): 0 of 4 tars fail.
- Three rebuilds byte-identical.
- The F5 mutant (os.replace bypass) is caught; the F10 mutant (allowlist disabled) is caught; a synthetic `.png` member raises DownloadError.
- Checksum files, tars and `restricted` values unchanged.

**Licence quotes,** checked against the reviewer's raw login-node copies: F1 (Zenodo and README), F2 (DDI clauses and governing law) and F6 (AIMI) all match.

**Errno 14:** the failure was at `open(out, "wb")` (EFAULT on a Lustre /scratch client), not in the data or code. The failure path is safe: `.part` was removed, nothing was promoted, and the canonical tar is unchanged and verified. **Ruling:** no code change. If it recurs, keep the log and tell the cluster admins.

**Required:**
1. **PAD card (F8) is wrong.** The static Mendeley HTML does contain the licence ("Licence / CC BY 4.0", the JSON-LD `license` with url `http://creativecommons.org/licenses/by/4.0`, and the full name "Creative Commons Attribution 4.0 International"), datePublished 2020-07-07 and DOI 10.17632/zr7vgbcyr2.1. Quote these and remove the "not quotable" and "not in static copy" claims. "Data in Brief 2020" stays unverified.
2. ISIC card line 5: say "raised OSError at open(out, 'wb')", not "on write".
3. Add an explicit `.png` member case to the zip-member tests, plus one docstring line noting that sidecar names are accepted at any depth.

## Cycle 2 (6939971): fixes accepted, merged
- **Implementer job 23222** (fresh clone, COMPLETED 0:0; log `~/skin-triage-run/task7/logs/task7-c1-23222.out`):
  - make test: 309 passed, 10 deselected; check_tracked 108 files clean;
  - verify(): 0 of 4 tars fail;
  - the allowlist-disabled mutant fails the new `.png` test and the unknown-member test.
- **Orchestrator check:**
  - The diff contains only the three required items: the PAD card, ISIC card line 5, and the `.png` test plus a docstring line.
  - On the login node, `grep -F` on the implementer's raw copy `~/skin-triage-run/task7/licence/mendeley_raw.html` (sha256 prefix 6ef1e0f8e0b95e3b, matching the card) finds every quoted string: the JSON-LD licence 1×, `full_name` 1×, `datePublished` 1×, DOI 10.17632/zr7vgbcyr2.1 4×, article DOI 1×, `Licence</h2>` 1×.
  - These match the reviewer's own cycle-0 raw copy.
- **Merged into main as 7c24960.** Post-merge regression job **23228** (log `~/skin-triage-run/main/logs/regress-7c24960-23228.out`):
  - make test: 309 passed, 10 deselected; check_tracked 108 files, no violations;
  - make test-slow: 5 passed;
  - make test-real: 5 passed;
  - COMPLETED 0:0.

## Status
- **R7 APPROVED at agent level; Task 7 DONE** for the four public datasets. R7 is the data reviewer, and plan R7 asks for no human reader.
- **Licence questions** stay open for the supervisor; they do not block Task 9.
- DDI, MIDAS and the Fitzpatrick17k-C images are added when access arrives.
