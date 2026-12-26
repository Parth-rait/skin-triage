# Review 14: Task 14 part A (figure toolkit F3–F11)

- **Branch:** `worktree-agent-afa6cd7a0cfb792a3`. **Implementer:** task-implementer (Haiku).
- **Agent reviewer:** code-reviewer (Haiku, independent). The orchestrator passed it the dataviz skill rules, since reviewer agents cannot load skills.
- **Human printed-size look (plan "Done when"):** NOT DONE.

## Orchestrator rulings before review (from plan 7.1 and 3.4)
- Title and population are required inputs; the figure code never invents them.
- Referral points carry intervals.
- The fixed colours are tested.
- matplotlib is declared in pyproject.
- Implementer jobs: red 23230; final 23232 (figures 197 passed, make test 506 passed, check_tracked 112 files).

## Cycle 0 (d41a81b): CHANGES_REQUIRED
**Reviewer jobs** (logs under `~/skin-triage-run/review14/`):
- 23239: reproduces 197 and 506 passed, 112 files clean.
- 23240 and 23248, mutants: sum check off (1 failed); n_min = 40 (17 failed); referral check skipped (16 failed); invented title (45 failed). All four killed.
- 23245: layout. 23246: probes.
- No dual axes. Colours match 7.1. `f12_guard` is correct.
- The palette validator could not run: no node module on the cluster.
- **The reviewer could not view the PNGs** (no download tool). The orchestrator will view them after the fixes.

**Findings and orchestrator rulings:**
- **H1** `waterfall_bars` accepts NaN parts, because `abs(NaN) > 1e-9` is False. **Fix:** check every part is finite before the sum, and add a NaN test per part.
- **H2** Titles and footers are not wrapped; a 192-character title runs far past the figure. **Fix:** wrap the title and the population footer to the figure width. Raise if the title needs more than 3 lines or the footer more than 2. Add a render-bounding-box test showing all text stays inside the figure.
- **M1** NaN positions are dropped silently (F3 threshold, F9 k, F11 predicted, F4 values). **Fix:** every x and y value must be finite or the function raises, with a test for each.
- **M2** The F7 label "guarantee: true mix" omits decision 05's second condition. **Fix:** "guaranteed only under the true mix and no appearance shift (decision 05; human review pending)". The plug-in label "plug-in, no guarantee" stays.
- **M3** Dashing is reserved for the promised 5% line. **Fix:** the F11 identity diagonal and the F9 n_min marker become solid thin grey lines with direct labels.
- **M4** F6 shows the referral rate as printed text, not a plot. **Ruling:** acceptable. Plan 6.1 says "printed with its referral rate, number of cancers and interval". The F6 note must print the referral rate with its interval **and** the number of cancers.
- **M5** Tests are weaker than their names. **Fix:**
  - T14.2 adds NaN cases;
  - the referral-beside test checks the drawn axes, not the Plan names;
  - the text-colour test checks every text artist.
- **L1** The F4 example is centred at 10% (it divides by 100, not 200). **Fix.**
- **L2** The F4 note is never drawn. **Fix:** draw it.
- **L3** F6 and F7 show no number of cancers. **Fix:** require `n_pos` and print it, per plan 6.1.
- **L4** F8 has no n_min rule. **Ruling:** apply it. A row whose cancer group has fewer than n_min cancers has a refer-all threshold, so it is drawn as "refer everyone (no comparison)" with no point.
- **L5** Light dermoscopy blue has low contrast (2.06:1). The colours are fixed by plan 7.1 and do not change. **Fix:** add secondary encoding, a different marker shape for dermoscopy and for clinical, so identity never rests on colour alone.
- **L6** An EXAMPLE_* object passed with example=False draws unstamped. **Fix:** raise when one of the module's EXAMPLE_* objects arrives with example=False. The T14.5 real-result test builds its own copy.

## Cycle 1 (a6baf7b): fixes green; orchestrator visual check found layout issues
- **Implementer:**
  - Red job 23251: 37 failed, 44 passed.
  - Job 23252 failed (a tick label crossed the edge by 26 px); fixed.
  - Final job 23254: figures 278 passed; make test 587 passed; check_tracked 114 files; COMPLETED 0:0.
- **Orchestrator visual check.** The orchestrator viewed all nine **EXAMPLE** PNGs from job 23254. These are invented data, not patient images. It found:
  - **V1 F4:** the panel note "200 repeated calibrations" overlaps the "promised 5%" label (text collision). The miss-rate histogram bins do not line up with the discrete grid of k/n values, so gaps are uneven. **Fix:** place the note so it cannot collide with the promise label, and add a bounding-box test that no two text artists overlap in any figure. Align the bins to steps of 1/n_cancers.
  - **V2 F5 and F10:** "refer everyone" rows leave the referral panel empty, but refer everyone means 100% referral. **Fix:** draw a referral entry for those rows, "100% (refer everyone)", as text at 100% or a marker with no interval because it is exact, and test it. In F5 the dashed promise line also runs through the "refer everyone" text. **Fix:** draw the line behind the text and give the text a white background box, or place the text clear of the line. The text-overlap test covers this.
  - **V3 F8:** the x-axis "difference in miss rate" does not name the contrast. **Fix:** add a required input `contrast` (for example "clinical − dermoscopy") and print it in the axis label. Missing raises.
  - **V4 (low):** a large empty band sits between the title and the plot in most figures. **Fix:** tighten the reserve, keeping the bounding-box tests green.
- **No problems seen:**
  - no dual axes;
  - the colours match 7.1;
  - the dashes are only the promise line;
  - n is shown per group;
  - the n_min rule is visible in F5 and F10;
  - the F6 waterfall arithmetic reads correctly (5.0 → −0.4 → +1.2 → +2.1 → 7.9);
  - the EXAMPLE stamp and population footer are on every figure.
- Still needed after these fixes: the agent re-review, then the **human printed-size look**.

## Cycle 2 (29ecbf8): visual fixes V1–V4
- **Implementer:**
  - Red job 23255: 28 failed, 6 passed.
  - Jobs 23257 and 23258 failed; both fixed.
  - Final job **23261**: figures 312 passed; make test 621 passed; check_tracked 115 files; COMPLETED 0:0.
- **Disclosed extras:**
  - F8's refer-everyone rows also show 100% referral.
  - F5 and F10 have a wider gap between their two panels.
  - The overlap test ignores tick labels that matplotlib does not draw.
- **Orchestrator visual check** of the EXAMPLE PNGs for F4, F5, F8 and F10 (job 23261):
  - V1: the F4 note no longer collides with the promise label, and the bins are even.
  - V2: "100% (refer everyone)" appears in the referral panel, and the F5 text is clear of the promise line.
  - V3: the F8 axis now reads "difference in miss rate (clinical − dermoscopy)".
  - V4: the empty band is reduced.
  - All four are resolved.
- **Next:** an agent R14 re-review of 29ecbf8, which should also judge the overlap-test refinement, then merge. **The human printed-size look is still NOT DONE.**

## Cycle 2 re-review (29ecbf8): CHANGES_REQUIRED; orchestrator rulings
**Reviewer jobs** (logs under `~/skin-triage-run/review14b/`), all COMPLETED 0:0:
- 23264: figures 312 passed.
- 23265: make test 621 passed, 115 tracked files clean.
- 23266: 16 mutants, 15 killed, 1 survived (mutant h, swapped F6 interval).
- 23267: probes.

The implementer's numbers reproduce. The overlap test's tick-label exclusion hides no label that matplotlib draws, so that refinement is accepted.

Two normal repair cycles are used, so the orchestrator rules and authorises **one final narrow cycle**:
- **F1 (high), accepted.** `_fit_inside` returns silently when text is still outside the figure. Re-measure after the loop and raise `ValueError`. Wrap or cap row labels, group names and the F8 contrast. Test with the reviewer's three long inputs.
- **F2 (medium), accepted.** A copy of an EXAMPLE object with `example=False` draws unstamped. Compare content, not identity, and raise. Test with `deepcopy`.
- **F3 (medium), accepted.** Pin the exact F6 referral text, so a swapped interval fails.
- **F4, F5, F6, F7, F9 (low), accepted:** name the PDF test for what it checks; measure the rendered title gap; pin `match="finite"` for NaN and infinity; check explicitly that the F6 interval brackets the observed value; assert 300 dpi in the PNG.
- **F8 (low), documentation only.** State in the F6 docstring that "observed" is derived from β plus the parts. Task 17 must pass its own observed rate and compare them.
- **F10, F11:** no change.
- `explain.py`, F12 and F13 are Task 14 part B, as planned.

After the fix, the same reviewer checks these items only, then merge. **The human printed-size look is still NOT DONE.**

## Final narrow cycle (8a4d4ec): fixes green, two items returned by the orchestrator
- **Implementer jobs** (logs under `~/skin-triage-run/task14/repair14A/logs/`):
  - Red 23281: 21 failed, 329 passed.
  - 23285, 23291 and 23294: failures fixed along the way.
  - Final fresh clone 23299: figures 350 passed; make test 659 passed; 118 tracked files clean.
  - Mutant h is now killed (2 failed).
- The nine EXAMPLE PNGs are pixel-identical to the previous version, so the earlier visual check still holds.
- **Accepted:** F1, F3, F4, F5 (gap bound 0.45 in), F6, F8, F9.
- **Returned:**
  - **F2:** the guard compares labels too, so example data with only a new `population` still draws unstamped. It must compare the plotted data and ignore labels.
  - **F7:** the code has no explicit check that the F6 interval contains the observed value; only a test on the example was added.
- Next: these two items, then the independent reviewer, then merge.

## Final check (471a461): reviewer verdict CHANGES_REQUIRED on one medium item; orchestrator ruling
- **Implementer:** red 23303 (13 failed, 361 passed); final 23305 (figures 374 passed; make test 683 passed; 119 files clean). PNGs pixel-identical.
- **Reviewer jobs** (logs under `~/skin-triage-run/review14b/logs/`):
  - 23311: figures 374 passed.
  - 23312: make test 683 passed.
  - 23313 and 23319: mutants h, r2, r3, r4 and r5 all killed. 23313 stopped early on the `/home` file limit (decision 12); 23319 reran the rest.
  - 23314: probes.
- **Confirmed fixed:** F1–F7 and F9; F8 is documented. The helper changes weaken no earlier test. The merge is conflict-free and touches 9 files, all figures code, their tests or pyproject.

**The reviewer's remaining findings, and the ruling (made openly against the verdict):**
1. **Medium:** example data whose rows are reversed, columns reordered, types cast or extra fields added still draws unstamped with `example=False`. **Ruling: accepted as a known limit, not fixed here.** The guard exists to catch an honest mistake, and it now refuses plain copies and relabelled copies. Beating it takes rearranging invented data and then marking it real. This is the same threat model as decision 02, where chasing bypasses one by one was also stopped. The stronger protection belongs at the source and is **required in part B**: `make figures` may draw a real figure only from a file in `registry/results/`, and must check its recorded hash.
2. **Low:** add tests for the F7 stage-name and F11 dataset-name overflow routes. The code already raises. Goes to part B.
3. **Low:** two expected warnings in one test. Goes to part B.

**Part A is merged.** Task 14 stays open for part B (`explain.py`, F12, F13, F1, F2, the ISIC versions and `make figures`) and for the **human printed-size look, NOT DONE**.

**Post-merge regression** on main at fe0a558: job 23331, COMPLETED 0:0, cn02. make test 683 passed, 123 tracked files clean; make test-slow 5 passed; make test-real 5 passed. Logs: `~/skin-triage-run/main/logs/regress-fe0a558-23331*`.

## Part B, stage 1 (branch `task-14b`, head 37a7703): built, not yet sent to review
- `explain.py`, F1, F2, F12, F13 and `make figures` with hash checks. Job 23944 (COMPLETED 0:0): figure tests 479 passed; make test 1174 passed, 4 skipped; 165 files clean; `make figures` drew F1 and F2 from hash-checked files. Mutants in 23944 and 23946 (COMPLETED 0:0): all six killed.
- umap-learn 0.6.1 is installed beside the project environment, not in it (job 23939).
- **Returned to the implementer before review:**
  1. F1 prints "excluded: collision lesion" twice for two different categories. Labels must be distinct.
  2. The compute code for the real F3, F4, F11, F12 and F13 is not written.
  3. F4 follows provisional decision 17.
- **Accepted:** the F12 guard now takes only the canonical name `isic2019` and refuses MILK10k until the tag `prereg-v1` exists. This tightens a part A test.
- **Disclosed slips:** a find/grep over /scratch, cancelled after two minutes; repeated log polling; red tests edited inside implementation commits.

## Part B, stage 1 round 2 (bb87128): orchestrator look, rulings; statistics review opened
- **Implementer, job 23969 (COMPLETED 0:0):** figure tests 508 passed, 1 skipped (UMAP, run separately: 1 passed); slow F4 simulation 1 passed; make test 1202 passed, 5 skipped; 168 files clean; `make figures` drew F1 and F2. New-code mutants: all four killed, one only after a weak test was strengthened (77df9b1, disclosed).
- **The orchestrator checked the F1 and F2 counts against the source CSVs:** they match, and every image total adds up. This is not the human printed-size look, which is still NOT DONE.
- **Rulings:**
  1. **F12 must not hide misses.** It shows cancers missed at one pooled threshold, so a type with fewer than 45 cancers can still have misses. Drawing it as "refer everyone: no misses shown" would conceal them. Every missed cancer of every type is shown and counted. A type under 45 gets the added note "too few cancers for a promise of its own (n = …)". T14.3 is about drawing a rate for a group; F12 draws no rate.
  2. **F1 must be a flow of counts** (plan 7.2), one column per dataset: in the archive, minus each exclusion with its reason, usable, then where they go. Exclusions must be readable at a glance. Plain names (ISIC 2019, MILK10k, PAD-UFES-20), no internal wording ("rows hashed", "contradictory_duplicate"), correct singulars, and it fits one page. MILK10k's 1,718 images set aside for overlapping ISIC are shown as set aside, not counted as used. Every count in the CSV stays available, in the figure or its caption.
  3. **F2 must let a reader compare the mix.** Show each type's share of that dataset's cancers on one shared 0–100% scale, with counts printed. Give the cancer share of lesions and the actinic keratosis count as text. The title states the finding.
  4. Minor, F12: align the rows and draw no empty axes.
- **Statistics review of `compute.py` at bb87128 runs in parallel.** The layout work must not touch `compute.py` except for ruling 1.

## Part B, stage 1 round 3 (6e6be81): F2 and F12 accepted, F1 returned
- **Implementer, job 23987 (COMPLETED 0:0, fresh clone):** figure tests 522 passed, 1 skipped; UMAP 1 and slow 1 passed; make test 1216 passed, 5 skipped; 170 files clean; all 10 mutants killed, including one that hides F12 misses again.
- **Orchestrator look at the renders:**
  - **F12: accepted.** Every miss is drawn. Small fix: print "score" with the number under each tile.
  - **F2: accepted.** Small fix: the axis says "counts in brackets", but the brackets hold the percentages.
  - **F1: returned.** The report called the overflow fixed, but the real render still has text crossing the box edges in nine boxes.
- **F1 rulings:**
  1. No text may cross its box. Add a test on the REAL CSV that compares each text's rendered extent with its box.
  2. Draw a real flow with arrows: archive → usable → where the images go, with exclusions branching to the side.
  3. The title must not call MILK10k's 1,718 set-aside images usable. Usable for the study: 10,420 − 1,718 = 8,702 (draw 0: 4,330 + 4,372). Use the dataset names, not internal ids.
  4. **Actinic keratosis is a training negative only (plan 3.3).** "Used: training only" is right for ISIC 2019 and wrong for MILK10k and PAD-UFES-20, which train nothing. There it reads "Actinic keratosis: left out of the main analysis, kept for the sensitivity check".
  5. Wording: "1 image", not "1 images"; "Collision lesion, at least one malignant part" and "Collision lesion, benign parts only"; leave out rows with zero images, and say so in the caption.

## Statistics review of `compute.py` at bb87128: CHANGES_REQUIRED
- **Reviewer:** `stats-reviewer` (independent). Logs `~/skin-triage-run/review14b/logs/`. The orchestrator checked sacct and the mutant table.
- **The formulas are right.** The exact miss distribution matches brute force in 164 small cases and the code on 9,180 grid points. Threshold convention, Wilson intervals, F3, F11, seeds and group split match an independent implementation on 50,325 synthetic values (23976, COMPLETED 0:0).
- **Tests are too weak:** they kill only 12 of 34 statistical mutants (23994; that job's FAILED 4:0 came from a wrong directory in the reviewer's own last step, rerun in 24001).
- **Rulings, all accepted:**
  - **F-1:** ties. Per decision 17 revision 1: "at most", with the tie count recorded, and a test on tied scores.
  - **F-2:** `biopsy_rows` and `_pool` silently drop rows from other datasets. They must raise. Nothing is dropped silently (CLAUDE.md).
  - **F-3:** the F13 column check becomes an allowlist: `image_id`, `pipeline_hash`, `archive` and `f0…fN` only.
  - **F-4:** F11 raises when there are fewer than two bins, and the bin counts must add up to all rows.
  - **F-5:** golden tests with hand-computed values, the 44/45 boundary, a score equal to the threshold, unconfirmed cancers, one image per group in calibration, seeds, β and δ. Every non-equivalent mutant must be killed. Equivalent, as argued by the reviewer: m11 and m22. m34 needs an explicit argument or a test.
  - **F-6:** pass β and δ from `load_study()`, do not rely on defaults.
  - **F-7:** the target name check looks anywhere in the file name; the row check stays the real guard.
  - **F-9:** the F11 caption states the biopsy rule (decision 16) and that the curve describes those rows, not every patient.
  - F-8: no change (redundant but harmless guard).
- **Decision 17 was flawed and is revised:** F4 cannot test the method. The error was the orchestrator's.
- **Rule breach, disclosed:** `python3 -V` once on the login node.

## Part B, round 3 result (e5de657): F1 text fixed, flow still wrong; handed to a fresh implementer
- Job 24003 (COMPLETED 0:0): figure tests 532 passed, 1 skipped; `make figures` exit 0. Not run on this head: make test, slow tests, mutants. The statistics rulings are not started.
- **Orchestrator look at the real F1:** no text crosses its box, and the wording and totals are right. Two errors of logic remain:
  1. The down arrows chain training → calibration → test (and pool → test), as if each fed the next. They are parallel parts of one group.
  2. Actinic keratosis branches off "cancers and non-cancers" (10,174), but it is not part of that number. A reader cannot make the counts add up.
- **Exact layout, per dataset:**
  - Box 1, "In the archive". Side boxes: each exclusion, and "No label" where it is not zero.
  - Box 2, "Labelled and usable" = archive − exclusions − no label: ISIC 2019 25,324; MILK10k 10,420; PAD-UFES-20 2,272. Second line inside the box: "of which actinic keratosis: N", then "(training only)" for ISIC 2019, or "(kept for the sensitivity check)" for the other two. Side box: "Set aside: also in ISIC 2019" where it is not zero (MILK10k 1,718).
  - Bottom row, side by side, each with its own arrow from box 2: training / calibration / test, or pool / test. These sum to box 2 minus the set-aside images.
  - Tests: those two sums hold on the real CSV and are what is drawn; no arrow joins two boxes of the bottom row.
  - Headings: "ISIC 2019: 25,324 images in the study", "MILK10k: 8,702", "PAD-UFES-20: 2,272".

## Part B, round 4 (e00dc90): F1 accepted; statistics fixes in; two examples wrong
- **Jobs, checked by the orchestrator:** 24028 (COMPLETED 0:0, fresh clone): make test 1271 passed, 5 skipped; test-slow 6; `make figures` and UMAP exit 0. 24024: 33 of 34 statistical mutants killed; m22 is equivalent. 24029: 12 of 12 figure mutants killed. Red 24006: 26 failed as intended.
- **F1 accepted.** The counts add up in every band and the flow is correct.
- **Found by looking, reported by nobody:**
  1. **EXAMPLE F3 is impossible.** Its miss rate falls as the threshold rises. A lesion is referred when its score is at least the threshold, so misses can only rise and referrals can only fall. The invented numbers date from part A, and part A's review and the orchestrator missed them too. **Ruling:** `plan_f3` raises unless the miss rate never decreases and the referral rate never increases with the threshold. Correct the example.
  2. **EXAMPLE F4 contradicts itself:** it prints 12% of repeats above 5% over a histogram with nearly half above. **Ruling:** `plan_f4` recomputes the observed share from the plotted values and raises if the printed one differs. Correct the example so that all its numbers belong to one consistent invented case.
  3. **The F4 title suggested in decision 17 is wrong.** Measured rates do not scatter around 5%. The rule tolerates about 3 to 4% of misses at these sample sizes, so they centre below the line. **New title:** "Measured miss rates vary widely between calibrations, even when nothing changes".
  4. The same kind of check for F11: the bin counts must add up to the n printed above the panel.
- **Disclosed slips:** an empty test file in commit 3fd3462, restored in the next; perl used for text edits on the Mac.

## Part B, round 5 (b715f47): F3 and F4 correct; F9's example impossible
- **Jobs, checked by the orchestrator:** 24043 (COMPLETED 0:0, fresh clone): make test 1289 passed, 5 skipped; test-slow 6; `make figures` and UMAP exit 0. 24042: 3 of 3 new-check mutants killed. Red 24034: 10 failed as intended.
- **EXAMPLE F9 is impossible.** Miss rate and referral rate both fall as k grows. For one model, fewer referrals means a higher threshold, which means more misses. With k near 45 the rule tolerates no misses, so it refers nearly everyone and misses about 1/(k + 1), roughly 2%. As k grows, referrals fall and misses rise towards, but stay below, 5%. The implementer listed "miss and referral fall with more cancers" as a passed check. The numbers date from part A, and the orchestrator missed them there.
- **Rulings:**
  1. Rebuild EXAMPLE F9 from one synthetic run of the real threshold code, and freeze it. Test its shape: at the smallest k the miss rate is far below 5% and referrals are highest; at the largest k referrals are clearly lower and misses higher.
  2. No hard monotonic check in `plan_f9`: the exact rule moves in small steps, so real curves can wiggle. Do refuse a table in which the miss rate falls clearly while the referral rate also falls clearly, from the smallest to the largest k. Define "clearly" as non-overlapping intervals.
  3. F11: `make.py` derives the printed n from the bins it is meant to check, so the check proves nothing for a real figure. The results table must carry its own row count, written by `compute.f11_table`.
- **Low, not fixed:** some invented intervals (F5, F10) are narrower than their n allows. The stamp says EXAMPLE, and real figures compute theirs.
- **Open question for Task 16 and the supervisor:** T14.3 draws a cancer type with fewer than 45 cases as "refer everyone". Where one pooled threshold judges every type, that is not what happens to those patients (the same point as ruling 1 for F12). It does not arise for MILK10k, whose types are all large enough, but it could for MIDAS.

## Part B, round 6 (8544a9e): F9 example right, F9 rule too strict; independent review opened
- **Jobs, checked by the orchestrator:** 24065 (COMPLETED 0:0, fresh clone): make test 1297 passed, 5 skipped; test-slow 6; `make figures` and UMAP exit 0. 24067: 3 of 3 mutants killed, after a survivor was closed (disclosed).
- F11's row count is now written by `compute.f11_table` and read by `make.py`. Accepted.
- **F9 rule returned.** Ruling 2 of round 5 said no hard monotonic check. `plan_f9` refuses ANY dip in the miss rate or rise in referrals between neighbouring points, and the report did not say it departed from the ruling. **It would reject correct data:** the number of tolerated misses rises in steps, so the expected miss rate (r + 1)/(k + 1) falls from 2.2% at k = 45 to 1.6% at k = 60 before it rises. Real averages also wiggle.
  - **Fix:** exactly ruling 2. Refuse only when, from the smallest to the largest k, BOTH rates fall and both pairs of intervals do not overlap. Test that the true expected curve for k = 45, 60, 80, 100, 150, 200, 300, 400 is accepted.
  - The code comment has the direction backwards: with more cancers the threshold moves UP, so referrals fall and misses rise.
- The final independent review starts on 8544a9e in parallel; the F9 fix gets a narrow check at its end.

## Part B, F9 rule corrected (6c79b7f)
- Follows ruling 2 of round 5. Red 24070: 2 failed as intended. 24072 (COMPLETED 0:0, fresh clone): make test 1298 passed, 5 skipped; test-slow 6; `make figures` and UMAP exit 0. 24073: both mutants killed (too strict, too loose).
- The true expected curve is accepted (2.17% at k = 45, 1.64% at 60, 3.74% at 400), and the old impossible example is refused.
- **Implementer's question, answered: yes.** Both rates clearly RISING is just as impossible, because for one model misses and referrals always move in opposite directions. Add the mirror case. It is batched with the final reviewer's findings.
- The final reviewer is told to check `8544a9e..6c79b7f` as well.

## Part B stage 1, final review of 6c79b7f: CHANGES_REQUIRED
- **Reviewer:** a fresh `code-reviewer` (independent). Logs `~/skin-triage-run/review14c/logs/`. No real figure has been drawn yet, so none of the gaps below has touched real data.
- **Sound:** 50,325 values match the independent implementation; 33 of 34 statistical mutants killed, m22 equivalent; Grad-CAM and attention map match its own toy models; hash chain; F1 totals recomputed from the split files. Merged with main: make test 1300 passed, 3 skipped; test-slow 6; test-real 14.
- **Rulings (numbers are the reviewer's):**
  1. **Accepted.** `wilson` gives a lower bound of about 5e-17 for zero events, so a real F3 would be refused at threshold 1.0. The implementer's round 6 claim that these intervals always contain their point was wrong. Fix at the source, `triage/stats/intervals.py`: exactly 0.0 at zero events and exactly 1.0 when all are events, tested for n = 1 to 3000. This edits Task 6's merged file: nothing else in it may change, and the re-review checks that.
  2. **Accepted.** `load_features` refuses DDI and MIDAS by name and by row; `plan_f13` refuses a table with no stated origin.
  3. **Accepted.** Every compute function that takes rows refuses other datasets first, `calibration_threshold` included.
  4. **Accepted.** F12 tiles are never written inside the repository, except when the content is exactly the built-in EXAMPLE_F12. The `example` flag alone is not trusted. Resolve the final .pdf and .png paths, links included.
  5. **Accepted.** F12 raises unless, per type, the tiles drawn equal `n_missed`.
  6. **Accepted.** `write_results` takes only names from a fixed list, no path separators, and no `image_id` or other per-image column.
  7. **Accepted and widened.** DDI and MIDAS are refused in every figure. Before the tag `prereg-v1`, a real (unstamped) figure may be drawn only from ISIC, or from the F1 and F2 counts. F5 to F10 exist to show target results, so their real versions are refused outright until the tag exists.
  8. **Accepted.** Read the dataset column alone first; refuse before loading any score.
  9. **Accepted, with a different fix.** Requiring names that start with `ISIC_` would not work: all 8,702 MILK10k images in the study have names that start with `ISIC_`. Instead, every row's image must be in the registered `registry/splits/isic2019_source_seed0.csv` (sha256 checked) with the same split. No MILK10k study image is in that file (checked by the orchestrator).
  10. **Accepted.** One row count per dataset, or raise.
  11. **Partly now.** Clear GIT_DIR and similar variables, and require the repository found to be this one. Checking that the tag points at the registered commit belongs to `study/lock.py` in Task 15, and is noted there.
  12. **Accepted.** Check every requested input before drawing the first figure; refuse a results table with more than one row where one is expected. Listed files that a run does not use are normal; correct the wording.
  13. **Trust note, no change.**
  14. **Accepted.** `attention_map` puts the model in eval mode, as `grad_cam` does.
- **F13, decided: its real version waits for registration.** ISIC 2019 holds only dermoscopy, so a map "by camera" needs MILK10k. That uses no scores or diagnoses, but Task 15 says "ISIC only, plus target counts" before the tag. This replaces the orchestrator's earlier permission. F13 is descriptive and loses nothing by waiting.
- F9's mirror case (both rates clearly rising) is added in the same round.
- **Rule breaches, disclosed:** `python3 -c 1` once and activating the environment once on the login node; a stray empty file on the Mac, removed.

## Part B stage 1, repair after the final review (cd87abd): back to the same reviewer
- **One shared guard,** `src/triage/figures/guard.py`, now serves every loader, compute function, figure, `make` and the result writer. Each probe the reviewer got through is a test. `wilson` returns exact end points; nothing else in Task 6's file changed (checked by the orchestrator).
- **Jobs, checked by the orchestrator (all COMPLETED 0:0):** 24148 fresh clone merged with main: make test 7584 passed, 5 skipped; test-slow 6; test-real 9 passed, 5 skipped (the model paths were not exported); `make figures` and UMAP exit 0. 24146: 21 of 21 guard mutants killed. 24147: 33 of 34 statistical mutants, m22 equivalent. 24149: real F3, F4, F11 and F12 drawn unstamped end to end on invented scores with registered ISIC ids.
- **Rulings on the stated interpretations:**
  - Membership in the registered split is checked where rows come from files. Accepted.
  - Compute functions refuse target rows even after the tag. Accepted for now; Tasks 15 and 16 open that deliberately.
  - Only the built-in EXAMPLE_F12 may be written inside the repository. Accepted.
- **Low, to tidy:** about 6,000 of the 7,584 tests are one interval check repeated per n. Fold them into a few looped tests, so that the test count stays meaningful.
- **Rule breach, disclosed:** `python3 -c 1` once on the login node.

## Part B stage 1, re-review of cd87abd: CHANGES_REQUIRED on one route and two small items
- **Reviewer:** the same `code-reviewer`. Logs `~/skin-triage-run/review14d/logs/`. All jobs COMPLETED 0:0 except 24160, a fault in its own probe, rerun as 24163.
- **Holds:** every earlier probe is refused; a legitimate git worktree still works; correct ISIC-shaped data passes for F3, F4 and F11 in all four scenarios. `wilson` differs from the old version only at its end points, for every n up to 300. Suites on the tree merged with main: make test 7586 passed, 3 skipped; test-slow 6; test-real 14; figures 643. Own guard mutants: 24 of 29 killed.
- **Rulings:**
  1. **HIGH, accepted.** Calling `plots.render` directly with a real F12 plan writes patient tiles inside the repository. Put the output check at the lowest point, where files are written (`style.save`), for every plan that carries image tiles.
  2. **MEDIUM, accepted.** `plan_f12` refuses a threshold of exactly 0.0, which is valid. Accept 0 to 1, and minus infinity (refer everyone, no misses).
  3. **MEDIUM, accepted.** Tests for a DDI-named score file and for a split file that does not match its recorded checksum (mutants c01 and g12).
  4. **LOW, accepted.** One test each for c03 and g01 (c14 is redundant by design). Duplicate image ids in a loaded score file raise.
  5. A split file edited together with its checksum list is accepted. Task 15's registration anchor covers that; noted there.
  6. Fold the roughly 6,000 repeated interval tests into loops, as planned.
- **Closing rule:** the orchestrator, who wrote none of this code, checks this last diff and merges. No further full review unless the diff goes beyond these items.
- **Rule breach, disclosed:** `python3 -c 1` once on the login node.

## Part B stage 1: APPROVED and merged (e5b0df4)
- **Basis:** the independent reviewer confirmed cd87abd except for one route and small items. The orchestrator, who wrote none of this code, read the whole remaining diff `cd87abd..e5b0df4`, and it stays within rulings 1 to 6. The output check runs in `style.save` and again before drawing in `render`.
- **Jobs, checked by the orchestrator (all COMPLETED 0:0), fresh clone merged with main:** 24192: make test 1404 passed, 3 skipped (the ~6,000 repeated interval tests are now loops); test-slow 6; test-real 14; `make figures` and UMAP exit 0. 24193: 25 of 25 guard mutants killed. 24194 and 24195: the reviewer's 29; c14 survives (redundant by design), and c15 has no target because its code moved to `style.save`, where another mutant covers it. 24196: end-to-end route. 24197: 33 of 34 statistical mutants, m22 equivalent.
- **Rule breaches, disclosed:** `python3 -V` once on the Mac, `python3 -c 1` once on the login node.
- **Still open for Task 14:** stage 2 (real ISIC F3, F4, F11 and F12), a check of those figures, and the human printed-size look. Real F13 waits for registration.

## Part B stage 2: first real ISIC tables (code 122d3b8, scores-v3)
- **Jobs:** 24202 DINOv2 (tables and figures), 24203 EfficientNet-B3, 24204 PanDerm (tables): COMPLETED 0:0. 24199 to 24201 stopped on a stray apostrophe in the script and wrote nothing; the orchestrator fixed it in a copy, `s2-tables-main.sh`. Output: `/scratch/$USER/triage/run/task-14b/stage2-122d3b8/`.
- **Checked by the orchestrator:** 440 calibration + 441 test cancers = 881 in the F4 pool; F11 bins add up to 1,993; F3 end points are exactly 0 and 1; F4's printed 18.5% is 37 of 200 rows; checksums verify; no image id in any file. ISIC only.

| ISIC 2019 (biopsy rule) | DINOv2 | EfficientNet-B3 | PanDerm |
|---|---|---|---|
| Referrals at the largest 0.01-grid threshold with test misses of 5% or less | 50.2% | 56.3% | 46.7% |
| F4: mean measured miss rate | 3.8% | 3.6% | 3.7% |
| F4: mean referral rate | 57.4% | 59.1% | 54.6% |
| F4: repeats above 5%, observed (expected by chance 14.8%) | 18.5% | 16.5% | 13.5% |
| F11: mean score against real cancer rate | 30.5% / 22.1% | 32.1% / 22.1% | 30.2% / 22.1% |

- **Reading:** the first row picks its threshold on the test set, so it only describes the trade-off; the F4 rows use the calibrated rule. On ISIC the price of the promise is referring more than half of the lesions. The scores overstate the cancer risk, as expected from heads trained with balanced class weights. The threshold uses only the order of the scores, so this does not affect the promise, but **the score must never be shown to a user as a probability** (Tasks 21, 22 and 30).
- **Display rulings before these are final:**
  1. F3: 101 overlapping dots hide the interval. Draw a line with its band; markers only when there are 15 points or fewer.
  2. F3 and F11: plain names ("ISIC 2019", "DINOv2"), not internal ids.
  3. Titles state the finding. F11: "The score overstates cancer risk on ISIC 2019". F3: "On ISIC 2019, missing at most 5% of cancers means referring about half of all lesions". Both are computed from the data, so that they cannot be wrong if the numbers change.
  4. The aggregate tables of all three models go to `registry/results/` with checksums, and `make figures` draws F3, F4 and F11 for DINOv2 from them.
- **Post-merge regression, job 24198** (fresh clones of 122d3b8; COMPLETED 0:0, 5:38): make test 1404 passed, 3 skipped; 176 files clean; test-slow 6; test-real 14; split checksums OK.

## Part B stage 2: display round APPROVED (b3361e9); real F12 drawn on the cluster
- **Display round:** the orchestrator, who wrote none of it, read the whole diff and looked at the renders. All 12 files in `registry/results/` match the job output byte for byte, and none holds a per-image row. 24210 (COMPLETED 0:0, fresh clone): make test 1422 passed, 3 skipped; `make figures` drew F1, F2, F3, F4 and F11; 19 of 19 mutants killed. Red 24207: 14 failed as intended. 24208 and 24209 failed on test fixtures and an overlong caption; both fixed.
- **Real F12, job 24206** (COMPLETED 0:0, on 122d3b8), DINOv2 at the calibrated ISIC threshold: **11 of 441 test cancers missed (2.5%): melanoma 10 of 251, squamous cell carcinoma 1 of 37, basal cell carcinoma 0 of 153.** All 11 are drawn. The model is the one that made the scores: recomputed features differ by at most 3.4e-6 relative. 24205 failed on an import and drew nothing.
  - Output: `~/skin-triage-run/task-14b/private-f12/` (folder mode 700, files 600). No agent has opened or downloaded it, and the log holds no image id. **Only a person may look at it, on the cluster.**
- **Open for Task 14:**
  - the human look at every figure at printed size, F12 included: **NOT DONE**;
  - F4's caption should name the model (DINOv2); batched with the human's comments;
  - the real F13, after registration.
- **Post-merge regression, job 24211** (fresh clones of bf823fe; COMPLETED 0:0, 5:40): make test 1422 passed, 3 skipped; 190 files clean; test-slow 6; test-real 14; split checksums OK.
- The five real figures (F1, F2, F3, F4, F11) were sent to Parth on 23 December for the printed-size look.
