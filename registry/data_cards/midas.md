# Data card: midas (Multimodal Image Dataset for AI-based Skin Cancer)

Status: **access pending.** No archive is staged, no tar is built, and no counts are recorded. MIDAS is **restricted** (a signed data-use agreement is required before access; see `configs/datasets.yaml`).

## Public statements (from curl copies, fetched 20 December 2026)
- MIDAS dataset page: `https://aimi.stanford.edu/datasets/mra-midas-Multimodal-Image-Dataset-for-AI-based-Skin-Cancer`. Copy: `~/skin-triage-run/task7/licence/midas_aimi.html`. Its "Terms & Conditions" and "License" sections are behind a sign-in link (the page links to `/saml/login?destination=/datasets/mra-midas-...`). **The MIDAS terms were not read.**
- AIMI commercial-use page: `https://aimi.stanford.edu/datasets-commercial-use`. Copy: `~/skin-triage-run/task7/licence/aimi_commercial.html`. Read on **20 December 2026**. It says (verbatim): "The datasets have been available for free and are shared broadly under a license that is restricted to non-commercial purposes." It also says that commercial entities can license AIMI datasets for an annual fee. This page is about AIMI datasets in general. It does not quote MIDAS's own terms.

## Who may use it
- The AIMI statement above restricts the datasets to non-commercial purposes. The MIDAS access terms (a third-party access site, reached from the dataset page) must be read by the person who accepts them. **The agent has not read them.**
- Who accepts the terms is a human decision (review-07 human decision 6).

## Steps for a person (the agent does not do these)
1. Open the MIDAS dataset page above and select "Download here". That leads to the access site. The agent does not link or use it.
2. Sign in or register there as an individual, and read the access requirements yourself. Accept them only if you agree.
3. Use the same purpose wording as for DDI: "non-commercial academic research, Plaksha University, skin-cancer triage calibration study".
4. Download the data, create `/scratch/$USER/triage/raw/midas` with mode 700, and upload it there. Never place MIDAS-derived rows in git.

## Version and source
- MIDAS: the patient counts that appear in `registry/data_access.md` (796 patients; 734 Stanford, 62 Cleveland Clinic) are **unverified** and are not used here. The size and image count were not verified.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts
None. Access is pending.

## Known problems
1. **Access not granted.** Nothing can be built until a person accepts the terms.
2. **Terms unread.** The MIDAS access requirements were not read by the agent.
3. **Tone scale.** Not verified, so `tone_scale` is null in `configs/datasets.yaml`.
4. **Possible cross-dataset duplicates.** MIDAS may overlap other datasets. Deduplication is Task 9.
