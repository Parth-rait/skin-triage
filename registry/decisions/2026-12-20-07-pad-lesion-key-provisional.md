# Decision 2026-12-20-07: PAD-UFES-20 lesion key (PROVISIONAL)

- **Status:** PROVISIONAL orchestrator ruling, recorded because R8 finding H2 requires it. **Not approved by a human.** The supervisor must confirm it before Task 9 freezes the splits.
- **Plan text:** plan 2.1 gives "1,641 lesions" for PAD-UFES-20, from the published description. Plan 2 says that "PAD-UFES-20 and DDI numbers come from their published descriptions, so Task 8 must confirm them".

## Facts (independent recount, job 23151; implementer job 23140)
- 2,298 images; 1,641 distinct bare `lesion_id` values; 1,891 distinct `patient_id|lesion_id` pairs.
- 226 bare `lesion_id` values hold more than one diagnosis. No `patient_id|lesion_id` key holds more than one.
- So the bare `lesion_id` is reused across patients and does not identify a lesion.

## Ruling
- The PAD lesion key is `patient_id|lesion_id`: **1,891 lesions**. This corrects the count in plan 2.1. The rule "one image per lesion in calibration and testing" applies to this key.
- **Task 9 splits and clusters PAD by `patient_id`,** which is coarser than either lesion key. No lesion and no patient can then cross a split, whichever key a human prefers.
- This changes no label, threshold, β, δ, n_min or hypothesis.

## What a human must decide
Confirm the key, or choose another one, and record the approver here.
