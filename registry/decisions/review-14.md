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
