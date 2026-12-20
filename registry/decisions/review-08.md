# Review 08: Task 8 (Labels)

- **Branch:** `worktree-agent-a1e5eb8bae9136c4b`. **Implementer:** data-engineer (Haiku).
- **Agent reviewer:** code-reviewer (Haiku, independent).
- **Human R8 (dermatologist, trained reader or supervisor):** NOT DONE.

## Cycle 0 (reviewed 4506dee): CHANGES_REQUIRED
**Reproduced:**
- Job 23148: `make test` 235 passed, 4 deselected; check_tracked 84 files, no violations; `make test-real` 2 passed.
- Negative control (Keratoacanthoma mapped to NONE in a scratch copy): T8.1 fails, as it should.

**Independent recount from raw files with the reviewer's own script** (jobs 23151, 23153, 23156, 23157):
- T8.6 ISIC 2019 images: 4,522 / 3,323 / 628 / 867 / 15,988 / 3.
- T8.7 MILK10k lesions: 436 / 2,522 / 653 / 123 / 1,476 / 30.
- MILK10k tone pairs and Fitzpatrick tone totals (958 / 564 / 143 / 85; MF 182, KS 156) match counts.md.
- PAD: 1,641 bare IDs and 1,891 patient|lesion keys.
- The Fitzpatrick17k NONE whitelist (103 labels) equals the authors' non-malignant partition exactly.
- No d1/d3 hierarchy violations in the real data.

**Findings and orchestrator rulings:**
- **H1** A row that is not benign but has a missing diagnosis_3 becomes PENDING_REVIEW instead of raising. **Fix:** raise `UnknownLabel`, and rewrite the test that enshrines the old behaviour.
- **H2** The PAD lesion key changes plan 2.1 without a recorded decision. **Fixed by record:** decision 2026-12-20-07 (provisional; the human must confirm). Task 9 splits PAD by patient.
- **M1** Excluded rows carry subtype NONE. **Ruling:** do not change `records.py` now, because Lesion is a reviewed Task 2 interface. Excluded rows keep `y = None` and `usable_for = "excluded"`. Add tests that assert this for every exclusion reason. Document that any count must filter on `usable_for` or `y`. A dedicated EXCLUDED subtype is recorded in ideas.md for a human to consider.
- **M2** The Fitzpatrick and PAD counts have no tracked source. **Fix:** add `real` tests for the Fitzpatrick17k map and counts and for the PAD counts. counts.md cites the tests and jobs, not an untracked script path.
- **M3** T8.1 names Bowen's disease, but no source uses that label. **Ruling:** in the ISIC Archive taxonomy, Bowen's disease is "Squamous cell carcinoma in situ". Document this in the test and keep T8.1 asserting it. Add no invented labels.
- **M4** The wording of the benign-fallback whitelist is broader than the ISIC data. **Fix:** say exactly where each of the five groups occurs. The whitelist itself goes to the human R8 reader.
- **M5** The d1/d3 hierarchy is not enforced. **Fix:** raise if a Malignant d1 maps to NONE or AK, or a Benign d1 maps to a cancer. Test first.
- **L1** `_clean` turns `pd.NA` into "<NA>". **Fix:** treat `pd.NA` as missing, with a test.
- **L2** ISIC device is hard-coded to "dermoscopy". **Fix:** take it from the archive's image-type field if present; otherwise document the assumption with a test.

**Judgement calls for the human R8 reader:**
- lentigo maligna mapped to MEL;
- the benign fallback (d1 "Benign" with five d2 groups);
- the provisional tone bins (decision 06);
- the plan's "[my call]" exclusions (atypical melanocytic neoplasm, melanoma metastasis);
- Fitzpatrick NONE entries that are genetic or histiocytic conditions;
- the PAD key (decision 07);
- how excluded rows are represented.
