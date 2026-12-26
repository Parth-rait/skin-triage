# Supervisor decisions on the registration draft (approved for now, approver unnamed)

- **Source:** the project supervisor, in writing, passed on by Archit Bhatia on 26 December 2026.
- **Status: provisionally approved.** The supervisor's words were "Approved for now". They are to be confirmed again before the registration tag.
- **Name:** withheld at Archit's request. `CLAUDE.md` requires a decision file to name the approver, **so that rule is not yet met.** Until it is, these decisions stay on this branch: they do not enter `main`, and nothing is registered on the strength of them.
- **Scope of the text received:** the first text is headed "Recommended decisions for clinician review", and it calls the Part B choices "provisional".
- **Changes made so far:** none. No label, split, threshold, hypothesis, test or registered file has changed.

The options are described in the decision pack and in `registry/prereg.md`, section 15a. Checks against the draft are in `docs/decision_recommendations.md`.

## Clear choices

| Item | Decision | Conditions |
|---|---|---|
| D1, M14 | (a) A mix that lowers misses is reported as its own finding | Not evidence that any one person's melanoma risk is protected |
| M1 | B: the real miss rate on the target | Print melanoma misses and their interval. A pass does not show that reweighting caused the result, or that it corrected image appearance |
| D2, M2 | (b) One-sided, with the two-sided result reported | Direction and pass rule fixed before target results are opened |
| M11 | (a) Melanoma is described, not tested | State that the pooled promise is not a melanoma guarantee |
| M12 | (a) Rejected cancer photos count as misses for the safety endpoint | Report the rejection rate separately and define the fallback action. Register the result without rejected photos too (follow-up 1) |
| M16 | (c) No "keeps the promise" claim until an independent statistics reviewer has checked the proof | Any later claim states the assumptions on cancer mix and image appearance |
| M15 | Stricter shared cut-offs until representative clinical reference photos exist | Target: at most 1% of good photos rejected, all checks combined. The target never loosens a safety check (final rulings, 1) |
| M28 | Add average-brightness and damaged-JPEG checks; measure central and overall darkness | Fit without target data |
| D12, M17 | Add the noise check and the stress test | Follow-up 4 |
| Fitzpatrick17k exception | Allowed for the photo check | Development half kept apart from an untouched test half, documented before registration |

## Part B: provisional agreement

The listed proposals are agreed for M4a, M5, M8, M10, M13, M18, M19, M22, M23, M24, C2, C12 and C15 (D6), with these conditions:

- **M5:** the evaluation stays held out, with duplicates and clustering handled correctly. MILK10k has no patient IDs, so clustering by patient cannot be checked; state this as a limit.
- **M13:** models other than DINOv2 are exploratory.
- **M18:** biopsy-only results are shown beside the main ones.
- **M23:** holds if the splits were set without looking at target results.
- **C2:** state that Fitzpatrick type is an imperfect proxy, and that "everyone referred" is a fallback, not evidence of performance.
- **D3, M29:** MILK10k is kept for H3, which stays a formal test (follow-up 2).

## Follow-up answers

Five questions were sent back. Archit passed on these answers in writing on 26 December 2026.

| # | Item | Answer | Effect on the draft |
|---|---|---|---|
| 1 | M12, H1 and rejected photos | Register both analyses. If only one shows a break, report the difference and do not attribute it to the camera or model from that comparison alone | Attribution needs a break both with and without rejected photos, as well as the paired control already in the draft |
| 2 | M29, H3 | H3 stays a formal test if it remains a core question. Expect it may be inconclusive, and account for it in the multiple-testing plan | The brief makes it a core question, so the family of three (H1, H2, H3) stays as drafted |
| 3 | M21 and C20, label map | A dermatologist should check it. If none is found, record an unresolved review requirement; do not substitute a non-clinician | Withdraws the fallback in plan Task 8 (review R8), which lets the supervisor check it |
| 4 | D12 and M17, noise | Yes: add the noise check and the stress test | Both become part of the photo check work (Task 11) |
| 5 | M15, rejection target | At most 1% of good photos rejected, across all checks combined | A target for the whole photo check, not for each measure. Final ruling 1 says what happens if it is exceeded |

## Final rulings (third set of answers, 26 December 2026)

1. **The 1% cap does not override stricter cut-offs.** If they reject more than 1% of good clinical photos, record the result and pause to revise the photo-check plan before registration. Do not loosen a safety check to meet the cap. Specify how rejected photos are handled.
   - This replaces an earlier suggestion in this file that the cap should win and the cut-offs be loosened.
   - The plan's own stop rule, 10% in any group, still stands. This one is stricter.
2. **Registration may go ahead before the label-map review**, if the registration lists the review as a prerequisite and says it must be finished before analysis begins or target results are opened. It must never be shown as completed until it is.
3. **The decisions above are "approved for now".**

## What the rulings lead to (agent's proposals, not yet approved)

1. **Set the photo-check limits by safety, then measure the rejection rate.** The present cut-offs are the 1% tail of each measure on dermoscopy photos, and together they already reject 2.9% of those photos. Refitting them to 1% overall would loosen them, which ruling 1 forbids. The safety reviewer's method avoids this (decision 2026-12-21-15): set each limit from known-bad photos with a stated maximum share of bad photos passed, then report how many good photos are rejected. It needs an agreed definition of a "good" photo.
2. **Handling a rejected photo.** In use: ask for a new photo; if that also fails, or none can be taken, refer to a clinician; never return MONITOR. In the study: count a rejected cancer as a miss in the main H1 analysis, leave it out of the second, and report rejections by dataset, camera, skin tone and cancer type.
3. **Make the label review a lock.** `make study` should refuse to run until a signed label-map review is recorded, so the prerequisite does not rely on memory.
4. **Say in advance what a label correction means.** The label map's checksum is registered, so a correction by the dermatologist would stop the study from running. The registration should say that a correction made before target results are opened is a dated amendment, with counts and splits rebuilt and the registration updated.

## Still to settle

- **Statistics reviewer:** how the two H1 analyses are written. Suggested: the version counting rejected photos as misses gives the one H1 p-value in the correction, because it is the safety endpoint, and the other is a required condition for attribution. The paired control also needs a rule for lesions where only one of the two photos is rejected.
- **Supervisor:** the four proposals above.

## Not answered in the text

- Names of the statistics reviewer and the data/code reviewer (D8). Both must finish before registration.
- Whether the scope and target workshop are right (D10).
- The licence questions. The text asks for them to be resolved before redistribution or demo use, but gives no ruling.
- Questions that can wait until the study is finished: D4, D5, D7, D9 and D11.

## Sign-off

| Supervisor (name or signature) | Date | Exceptions |
|---|---|---|
| Unnamed; "Approved for now", passed on by Archit Bhatia | 26 December 2026 | Final rulings 1 and 2 |
| **Named confirmation, needed before registration:** | | |
