# Data card: midas (Multimodal Image Dataset for AI-based Skin Cancer)

Status: **access pending.** No archive is staged, no tar is built, and no counts are recorded. MIDAS is **restricted**.

## Who must act (a person, not the agent)
1. Open the public project page `https://aimi.stanford.edu/datasets/mra-midas-Multimodal-Image-Dataset-for-AI-based-Skin-Cancer` and select the download option. That option leads to a third-party access site, which the agent does not link or use.
2. Sign in or register on that site, and read its access requirements yourself. Accept the terms only if you agree to them. The agent has not read or accepted them.
3. Use the same research purpose wording as for DDI: "non-commercial academic research, Plaksha University, skin-cancer triage calibration study".
4. Download the data, create `/scratch/$USER/triage/raw/midas` with mode 700, and upload it there. Never place MIDAS-derived rows in git.

## Version and source
- MIDAS: the paper reports 796 patients (734 Stanford, 62 Cleveland Clinic), per `registry/data_access.md`. The size and image count were not verified.
- Public project page: the AIMI page above.

## Licence and terms
- The AIMI page states non-commercial use only. The access requirements on the third-party site were **not verified** and were not read by the agent. The person who accepts them must quote them here.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts
None. Access is pending.

## Known problems
1. **Access not granted.** Nothing can be built until a person accepts the terms.
2. **Terms unverified.** The access requirements were not read.
3. **Tone scale.** Not verified, so `tone_scale` is null in `configs/datasets.yaml`.
4. **Possible cross-dataset duplicates.** MIDAS may overlap other datasets. Deduplication is Task 9.
