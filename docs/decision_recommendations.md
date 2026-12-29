# Recommendations on the supervisor decision pack

**Status: approved for now by the supervisor; named confirmation still needed.** They come from the project supervisor, whose name is withheld at Archit Bhatia's request, and were passed on by Archit on 26 December 2026. An AI agent summarised them and checked them against `registry/prereg.md`. The decision record is `registry/decisions/2026-12-26-supervisor-decisions-DRAFT.md`. If the two files differ, the decision record is the one to follow.

Read this beside section 15 of `registry/prereg.md`, which gives the full options. (The decision pack sent to the supervisor is kept outside the repo).

## Four points raised, now answered

**The supervisor answered these on 26 December 2026; the answers, and what is still to settle, are in the decision record.** In short: (1) register both H1 analyses; (2) H3 stays a formal test; (3) no non-clinician may replace the dermatologist; (4) the noise check and stress test are in. The 1% rejection target covers all checks combined, but never loosens a safety check. The text below explains why each point was raised.

### 1. A5 and A6 together could make H1 "break" without the model missing more

A6 recommends the stricter shared cut-offs. A5 counts every rejected cancer photo as a miss. Together, rejected photos feed straight into the H1 result.

**Illustration:** with 3,287 cancers, H1 is declared broken at the strictest level at a miss rate of about 5.9%. DINOv2 misses 2.5% on the ISIC test set. If it missed the same share on clinical photos, rejecting about 3.4% of the cancer photos would be enough to declare a break.

The risk is real because the only fitted cut-offs come from dermoscopy. They reject 2.9% of the dermoscopy photos they were fitted on, and one of them rejects any photo with more than 0.04% pure-white pixels. The decision file already warns that this would reject many good phone photos.

**Suggested fix, for the supervisor and statistics reviewer:** register both numbers, with and without rejected photos, and blame the camera or the model only if the break also holds without them.

### 2. Calling H3 "exploratory" changes the registered tests

The brief makes H3 one of three formal tests, corrected together. Calling it exploratory removes it from that set and makes the H1 and H2 thresholds less strict. "Formal, but likely inconclusive" needs no such change. Moving it out needs the supervisor's signed approval.

### 3. Requiring a dermatologist could block registration

The plan lets the supervisor check the label map if no dermatologist is available. The recommendation removes that fallback. Choose one: name a dermatologist, or keep the fallback and state it as a limit in the paper.

### 4. "If feasible" cannot be registered

The noise check and stress test need a yes or no before registration, because the photo check is used in calibration and testing.

## Part A

| # | Recommended | Against the draft | Condition or wording to add |
|---|---|---|---|
| A1 | (a) | Same | A safer mix is not evidence that any one person's melanoma risk is protected |
| A2 | B | Same | Print melanoma misses and their interval. A pass does not show that reweighting caused the result, or that it corrected differences in image appearance |
| A3 | (b) | Same | Fix the direction and pass rule before target results are opened. Registration does this. Report the two-sided result too |
| A4 | (a) | Same | The pooled promise is not a melanoma guarantee (see the note below) |
| A5 | (a) | Same, with additions | Report the rejection rate separately and define what happens to a rejected photo. If it always goes to clinical review, evaluate and document that workflow. **See point 1** |
| A6 | Stricter shared cut-offs until clinical reference photos exist | **Differs:** the draft proposes one set per camera type | Measure central and overall darkness; add average-brightness and damaged-JPEG checks; keep the noise check. **See points 1 and 4** |
| A6 exception | Allow Fitzpatrick17k | Not in the draft | Only if the development half is kept apart from an untouched test half, and this is documented before registration |
| A7 | (c) no claim until the proof is checked | Close to the draft, which also wants the check before registration | Any later claim must state the assumptions: the true Brazilian mix is known, and image appearance does not change |

**Note on A4.** The melanoma figures hold. With 36 melanomas and no misses, the 90% upper bound on the miss rate is about 6.2%, above 5%. It takes 45 with no misses to get below 5%. This assumes independent cases and a threshold fixed beforehand.

**Still open in A6:**
- Answered: the 1% target covers all checks together, and a safety check is never loosened to meet it. If it is exceeded, pause and revise the plan.
- A damaged-JPEG check needs a different image decoder, so it is new code to test and review.
- Every new check must be fitted without target data.

## Part B

The recommendation is to agree with all 14 proposals. These notes add conditions:

| Item | Condition | Status in the repo |
|---|---|---|
| D3, H3 dataset | Keep MILK10k; call H3 exploratory or likely inconclusive | See point 2 |
| M5, all eligible H1 cancers | Data stays held out; duplicates and clustering handled correctly | Overlaps with ISIC are removed and duplicates grouped. **Clustering by patient cannot be checked**, because MILK10k has no patient IDs. State this as a limit |
| M13, H1 model | DINOv2 only; others exploratory | Matches the draft, which calls the others descriptive |
| M8 and M24 | Fix the H2 labels; date corrected figures | Matches the draft |
| M18, harmless lesions | Count all usable ones, with biopsy-only results beside them | Matches the draft |
| C2, skin tone | Keep the scales separate. Fitzpatrick type is an imperfect proxy. "Everyone referred" is a fallback, not evidence of performance | Groups match; add the two statements to the protocol and paper |
| M22, Brazil lesion key | Patient ID plus lesion ID | Matches the draft |
| M23, splits | Keep them if they were set without looking at target results | The records support this: split decisions are dated 20 December, and target scores have been closed since. Two agents read score files only to compute checksums; no value was shown |

## Part C

- Name the statistics and data/code reviewers, and complete their checks before registration.
- A dermatologist checks the label map and gives any clinical sign-off (see point 3).
- Resolve licence conflicts before redistribution or demo use. **DDI may need settling sooner**, because its terms on personal use and individual registration affect who may open the data now.

## Wording for the protocol and paper

- This is a preregistered retrospective evaluation, not clinical validation.
- A pooled pass is not proof that melanoma is protected.
- Rejected photos, uncertainty in small groups and the melanoma limit are stated in both the protocol and the results.

## Approval

| Item | Approved by | Date | Changes |
|---|---|---|---|
| Part A | | | |
| Part B | | | |
| Points 1 to 4 | | | |
