# Decision 2026-12-21-15 (PROVISIONAL): how the Task 11 gate cut-offs are fitted

Status: provisional, set by the Opus orchestrator. **Needs the supervisor's approval before Task 15 (registration).** The plan says only: "Set all cut-offs so that 1% of each reference group fails [my call]." The Task 11 implementer found three places where that sentence does not decide the method. The gate stays `not_ready` until these are settled and the clinical reference exists.

## Q1. One cut-off per group, or one shared cut-off?
- **Proposal:** each reference group (ISIC train dermoscopy; Fitzpatrick17k clinical pool) gets its own quality cut-offs. The scope step finds the nearer group, and that group's cut-offs then judge the photo. A clinical photo is never judged by dermoscopy standards, which is the reason the plan has two groups.
- Alternative: the stricter of the two cut-offs for every photo. This would reject many good phone photos (ISIC's white-pixel cut-off is 0.04%).

## Q2. Is "1% fails" per measure or for the whole gate?
- With four quality measures at 1% each, 2.9% of ISIC train fails at least one (job 23429).
- **Proposal:** 1% for the whole gate per group. Each measure's share is lowered (Bonferroni-style, then adjusted) until the joint failure share on the fit set is 1%, so the plan's sentence holds as a person would read it.

## Q3. Scope cut-off without in-sample bias
- A Mahalanobis distance computed on the same images used to fit the mean and covariance runs low in 1,536 dimensions. A cut-off at the in-sample 99th percentile would then reject more than 1% of new ISIC photos.
- **Proposal:** cross-fit within ISIC train (5 folds by lesion group). Fit the mean and covariance on 4 folds, compute distances on the fifth, and set the 99th-percentile cut-off on these out-of-fold distances. Use a shrinkage covariance (Ledoit–Wolf), because 1,536 dimensions is large.

## Also for the supervisor
- `exposure_black` is fitted at 0.398: a photo with about 40% pure-black pixels still passes on ISIC. This is likely dermoscopy vignetting. It must be checked against the clinical reference before the gate is used.
- `short_side` reaches 0% rejection at 450 px because of ties in a discrete variable; any photo below 450 px on its short side gets `RETAKE`.
- The 50,000,000-pixel decode cap is an engineering limit, not fitted.
- **T11.3 needs 100 everyday non-skin photos.** Proposed source: Open Images V7 validation images with a per-image CC-BY licence. Approved by Parth on 2026-12-21 ("dowland these all on the hpc"); being fetched onto the cluster.

## Safety reviewer's advice (R11, advice only; the supervisor decides)
- **Q1:** the group is chosen by the scope distance, so a poor photo near the clinical pool would be judged by lenient clinical cut-offs. Until the clinical reference exists, use the stricter of the two groups for blur, short side and exposure, and log which group judged each photo. A photo almost equally near both groups should go to RETAKE or REFER, not to a coin flip.
- **Q2:** lowering a low-side cut-off such as blur makes it *more* lenient. 1% is a usability target, not a safety one. Set blur and exposure cut-offs against a known-bad set (graded synthetic blur, photos a clinician judged unreadable), with a stated maximum false-PASS rate.
- **Q3:** agrees with out-of-fold fitting and Ledoit–Wolf, with lesion-grouped folds. Warns that a dermoscopy-only 99th percentile may send every clinical photo to OUT_OF_SCOPE; accept it only after T11.5 runs.
- **Exposure:** a frame about 40% pure black passing is not safe for clinical use. Use a lower cut-off, or a second rule on the lesion-centred crop, decided with clinical data.

## Option for the supervisor (2026-12-21, from an outside review pasted by Parth)
- **Problem:** the 0.398 black cut-off probably reflects the dark corners a dermoscope leaves around its round field of view (the vignette), not under-exposure. Good dermoscopy photos have large black corners, so a 1% tail fitted on them lands very high. A badly exposed clinical photo could then pass.
- **Option A:** measure exposure inside a centred disc only, for example the central 70% of the short side, or after masking the dermoscope circle. Then refit.
- **Option B:** keep the plan's definition and rely on the plan's own stop rule. Task 11 "Done when": if any group (dataset, camera, skin tone, cancer type) loses more than 10%, stop and fix the gate before scoring.
- Either way, the cut-off must be checked on clinical photos (T11.5) before Task 15.
- **Option A changes the plan's definition of a measure, so it needs the supervisor.**

## Added 2026-12-21 (R11 cycle 3 safety review): two routes to PASS that only the rules can close
- **Uniformly dark photos pass.** A photo with every pixel at 0–11 passes, because exposure counts only exact 0 and 255 (plan.md's definition). **Option C:** add a dark or bright mean-luminance measure with its own 1% cut-off, refitted on clinical photos.
- **A corrupt JPEG that still decodes can pass.** **Options:** accept it as a recorded residual, or require a decoder integrity signal (Pillow gives none; another decoder would be needed).
- Both need the supervisor before the gate can return PASS in any study run.
