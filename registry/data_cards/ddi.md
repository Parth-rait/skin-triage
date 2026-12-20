# Data card: ddi (Diverse Dermatology Images)

Status: **access pending.** No archive is staged, no tar is built, and no counts are recorded. DDI is **test-only** and **restricted** (a signed data-use agreement is required before access; see `configs/datasets.yaml`).

## The agreement (public text, quoted from a curl copy)
- Public project page: `https://ddi-dataset.github.io/`. Fetched with curl on the login node on **20 December 2026**. Copy: `~/skin-triage-run/task7/licence/ddi_project.html`, text extract `ddi_project.txt`.
- The page's section heading reads "Stanford University School of Medicine Diverse Dermatology Images Dataset Research Use Agreement". It says: "By registering for downloads from the Diverse Dermatology Images Dataset, you are agreeing to this Research Use Agreement, as well as to the Terms of Use of the Stanford University School of Medicine website".
- Clause 1 (verbatim): "Permission is granted to view and use the Diverse Dermatology Images Dataset without charge for personal, non-commercial research purposes only. Any commercial use, sale, or other monetization is prohibited."
- Clause 3 (verbatim): "You may make a verbatim copy of the Diverse Dermatology Images Dataset for personal, non-commercial research use as permitted in this Research Use Agreement. If another user within your organization wishes to use the Diverse Dermatology Images Dataset, they must register as an individual user and comply with all the terms of this Research Use Agreement."
- Clause 5 (verbatim): "YOU MAY NOT SHARE THE DOWNLOAD LINK to the Diverse Dermatology Images dataset to others. If another user within your organization wishes to use the Diverse Dermatology Images Dataset, they must register as an individual user and comply with all the terms of this Research Use Agreement."
- Clause 7 (verbatim): "The Diverse Dermatology Images Dataset has not been reviewed or approved by the Food and Drug Administration, and is for non-clinical, Research Use Only. In no event shall data or images generated through the use of the Diverse Dermatology Images Dataset be used or relied upon in the diagnosis or provision of patient care."
- Clause 9 (verbatim): "You will not make any attempt to re-identify any of the individual data subjects. Re-identification of individuals is strictly prohibited. Any re-identification of any individual data subject shall be immediately reported to the School of Medicine."
- Governing law (verbatim): "These Terms shall be governed by and interpreted in accordance with the laws of California."
- The public project page links to a sign-in portal. That portal is not linked here.

## Who may use it
- Only a registered individual, for personal, non-commercial research (clauses 1, 3). A second user in the same organisation must register individually (clauses 3, 5).
- No copies or redistribution (clause 4), no sharing of the download link (clause 5), no modification (clause 6), no re-identification (clause 9), and no diagnosis or patient care (clause 7).
- **Who accepts the agreement is a human decision** (review-07 human decision 4). The agent has not registered or accepted it. Shared scratch and agent access may conflict with clauses 3 and 5, so the person who accepts must decide how the data is held.
- Clause 7 bears on the Task 21 research app. That is a human decision (review-07 human decision 5).

## Steps for a person (the agent does not do these)
1. Open `https://ddi-dataset.github.io/`, follow the link to the dataset portal, and sign in as an individual.
2. Read the agreement and accept it only if you agree to it.
3. State the purpose as "non-commercial academic research, Plaksha University, skin-cancer triage calibration study" when asked.
4. Download the archive, create `/scratch/$USER/triage/raw/ddi` with mode 700, and upload the archive there.
5. Add a reviewed card update and a registry decision before any DDI row enters a split. `assert_no_leakage` (plan T9.5) permits DDI as `test` only.

## Version and source
- DDI: 656 images, 570 patients, as stated in `registry/data_access.md`. Not verified against an archive. The archive size is not stated on the page.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts
None. Access is pending.

## Known problems
1. **Access not granted.** Nothing can be built until a person accepts the agreement.
2. **Test-only.** DDI may be used as `test` only. Any other use raises `LeakageError` (plan T9.5).
3. **Possible cross-dataset duplicates.** DDI images could duplicate other datasets. Deduplication is Task 9.
4. **Tone scale.** Not verified against the DDI documentation, so `tone_scale` is null in `configs/datasets.yaml`.
