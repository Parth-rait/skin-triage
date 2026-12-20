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
