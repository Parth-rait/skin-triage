# Data card: ddi (Diverse Dermatology Images)

Status: **access pending.** No archive is staged, no tar is built, and no counts are recorded. DDI is **test-only** and **restricted**.

## Who must act (a person, not the agent)
1. Open the public project page `https://ddi-dataset.github.io/` and follow its link to the dataset portal.
2. Read the Research Use Agreement yourself and accept it only if you agree to its terms. The agent has not read or accepted it.
3. State the purpose as "non-commercial academic research, Plaksha University, skin-cancer triage calibration study" when asked.
4. Download the archive, then create `/scratch/$USER/triage/raw/ddi` with mode 700, and upload the archive there.
5. Add a reviewed card update and a registry decision before any DDI row enters a split (Task 9 `assert_no_leakage` permits DDI as `test` only).

## Version and source
- DDI: 656 images, 570 patients, as stated in `registry/data_access.md`. The archive size is not stated on the portal, and the counts are not yet verified against an archive.
- Public project page: `https://ddi-dataset.github.io/`. The dataset portal requires sign-in and is not linked here.

## Licence and terms
- The governing text is the **Stanford Diverse Dermatology Images Research Use Agreement** (`registry/data_access.md`). Per that file: non-commercial research only; do not share or redistribute the download link; do not attempt re-identification; the agreement is not for patient care; California law governs.
- The agreement text was **not read** by the agent. Its exact wording must be quoted here by the person who accepts it.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts
None. Access is pending.

## Known problems
1. **Access not granted.** Nothing can be built until a person accepts the agreement.
2. **Test-only.** DDI may be used as `test` only. Any other use raises `LeakageError` (plan T9.5).
3. **Possible cross-dataset duplicates.** DDI images could duplicate other datasets. Deduplication is Task 9.
4. **Tone scale.** Not yet verified against the DDI documentation, so `tone_scale` is null in `configs/datasets.yaml`.
