# Photo check design (Task 11): draft for review

**Written by Claude, 27 December 2026, for Archit, Parth, the supervisor and the statistics reviewer.** This is a proposal. Nothing has been run, no limit has been set and no code has changed.

## In short

The photo check should reject a photo when its quality is poor enough to make the models miss cancers. Today it rejects photos that are merely unusual. This design:

1. damages good training photos in fixed steps and measures when missed cancers start to rise;
2. turns that point into a limit;
3. measures how many good photos the limit rejects, overall and by skin tone.

**Expect a pause.** The present limits already reject 2.9% of the dermoscopy photos they were set on, and the supervisor has ruled that a safety check is never loosened to reach the 1% target. So the check may well reject more than 1% of good clinical photos. If it does, we stop and revise the plan before registration. Decision 1 at the end could avoid part of this.

---

## 1. What the check measures

| Measure | Fails when | Status |
|---|---|---|
| Short side, in pixels | Too small | Exists |
| Blur: variance of the Laplacian | Too low | Exists |
| Pure black share, whole photo | Too high | Exists |
| Pure white share, whole photo | Too high | Exists |
| Pure black share, centre | Too high | **New** |
| Average brightness, centre | Too low | **New** |
| Average brightness, centre | Too high | **New** (a separate measure, because the code allows one failing side each) |
| Noise | Too high | **New** |
| Damaged JPEG | Damage found | **New**, see section 5 |
| Scope: is this a skin lesion? | Too far from the reference photos | Exists; not covered here |

**Definitions to freeze**
- **Centre:** a disc in the middle, with a diameter of 70% of the short side. This leaves out the dark corners made by a dermoscope.
- **Brightness:** the mean grey value from 0 to 255, using the same grey conversion as the blur measure.
- **Noise:** Immerkær's estimate (1996) on the same 512-pixel working copy as the blur measure. Noise that disappears when the photo is shrunk is not counted.

**Noise can hide blur.** Noise raises the Laplacian variance, so a blurred and noisy photo can pass the blur measure. That is why section 2 includes a combined test.

---

## 2. The damage test

**Photos:** ISIC 2019 **training** photos only. Use one photo for each of the 2,055 confirmed cancers, and the same number of non-cancers chosen with a fixed seed.

**Damage** is applied to the 512-pixel working copy, so a step means the same for every photo. The undamaged working copy is the comparison. Image size is the exception: it starts from the original.

| Damage | Steps, mild to severe | Limit it sets |
|---|---|---|
| Darker, in camera stops | 0.5, 1, 1.5, 2, 3, 4 | Brightness (low), black share in the centre |
| Brighter, in camera stops | 0.5, 1, 1.5, 2, 3, 4 | Brightness (high), white share |
| Gaussian blur, sigma in pixels | 0.5, 1, 2, 3, 4, 6 | Blur |
| Gaussian noise, sigma out of 255 | 2, 5, 10, 15, 20, 30 | Noise |
| Smaller image, short side in pixels | 448, 384, 320, 256, 192, 128 | Short side |
| JPEG compression, quality | 90, 70, 50, 30, 20, 10 | None; reported only |
| Blur and noise together | The same step of each | None; shows whether noise hides blur |

These steps are my starting values. They must be fixed before the first run and not changed after seeing results.

**Scoring:** DINOv2, EfficientNet-B3 and PanDerm. Each photo is scored by a scoring layer that never trained on that lesion, using the existing five folds. The code keeps only the fold scores, not the five layers, so they must be refitted with the same seeds and must first reproduce the saved scores. The referral threshold stays at each model's ISIC value.

**Size of the job:** roughly 500,000 photo scores. At the speed of the last PanDerm run (25,331 photos in 4 min 33 s), that is about 1.5 hours of GPU time. The other models and the damage step may be slower.

---

## 3. From damage to a limit

**Step 1: find the first harmful step.** For each model and each kind of damage:
- Compare each cancer's undamaged and damaged versions, and calculate the rise in missed cancers.
- Calculate a one-sided 95% upper bound on the rise, from 10,000 resamples of lesions with a fixed seed.
- Go from mild to severe. A step is acceptable if the upper bound is 1 point or less. The first step that isn't is the **first harmful step**.

**Step 2: turn it into a limit.** Photos start with different quality, so one damage step gives a range of measured values. Set the limit so that **at most 5% of photos at the first harmful step still pass**. This gives the "stated maximum false-PASS rate" that the safety reviewer asked for in decision 2026-12-21-15.

**Step 3: combine.** Use the strictest limit across the three models. A limit is never looser than today's value, unless decision 1 changes that.

**Special cases**

| What happens | What we do |
|---|---|
| The mildest step is already harmful | Set no limit. Record it and pause |
| No step is harmful | Keep today's limit. For a new measure, set no limit and ask the supervisor |
| The limit rejects many undamaged photos | Keep it, report it and apply the 1% rule in section 4 |

**Also reported at every step:** melanoma misses on their own, cancers newly missed and newly caught, and the share of non-cancers referred. Damage could push scores **up**, which hides harm: no extra cancers are missed, but nearly everyone is referred.

---

## 4. Are good photos rejected, and whose?

| Check | Photos | Status |
|---|---|---|
| Dermoscopy photos rejected | ISIC training originals | Available |
| Clinical photos rejected (T11.5: at least 90% must pass) | Clinical photos of MILK10k lesions that are also in ISIC training, which are in no test | Quality measures can be checked now. The full test also needs the scope reference, which waits for the Fitzpatrick images. **Check only; never used to set a limit** |
| At most 1% of good clinical photos rejected | Fitzpatrick17k-C, untouched test half | Waiting for images |

**"Good photo" needs a definition.** Proposed: a clinician who can't see the check's answer marks a random sample as "clear enough to judge" or not.

**Skin tone.** A brightness limit learned from mostly light skin could reject good photos of darker skin.
- Report rejections by skin tone, with counts and intervals. Never merge the MILK10k and Fitzpatrick scales.
- Log the centre's light-to-dark range beside its brightness. A photo of dark skin with clear detail should not fail just for being dark.
- **Pause if** any group loses more than 10% (the plan's rule), or if a darker group's rejection rate is more than 2 points above the lightest group's (my proposal).
- If a group is too small to judge, say so. Don't report it as fair. ISIC has no skin tone data, and MILK10k has very few dark-skin photos.

---

## 5. Damaged JPEG files

My earlier proposal was to compare two image decoders. **That may not work:** common decoders are often built on the same library, so they can repair a damaged file in the same way.

Test it before relying on it:
1. Take 1,000 intact ISIC training files and damage copies in three ways: cut short, 64 random bytes changed, and a block set to zero.
2. Try a check of the file's structure, the decoder's own warnings, and a comparison of two decoders.
3. Keep a method only if it flags **no more than 1 in 1,000** intact files. Report the share of damaged files it catches.

Some damage will always get through, and we should say so. A method that needs a new software package also needs approval.

---

## 6. What happens to a rejected photo

- **In use:** ask for a new photo. If that also fails, or none can be taken, refer to a clinician. Never return "monitor".
- **In the study:** a rejected cancer counts as a miss in the main H1 analysis. The second analysis leaves it out. Rejections are reported by dataset, camera, skin tone and cancer type.

**This affects H1.** If DINOv2 missed 2.5% of cancers on clinical photos, as it does on ISIC, then rejecting about another 3.4% would be enough to show that the promise "breaks". That is why both analyses are registered.

---

## 7. Tests to write first

| # | Test |
|---|---|
| P1 | A photo with every pixel between 0 and 11 gives RETAKE (it passes today) |
| P2 | Dark corners alone don't fail the centre measures |
| P3 | Each measure moves in the right direction at every damage step |
| P4 | A blurred and noisy photo that passes the blur measure is caught by the noise measure |
| P5 | A brightness, noise or centre measure that raises an error or gives a non-finite value gives RETAKE |
| P6 | The limit rule gives hand-worked answers on made-up data, including all three special cases |
| P7 | The damage test refuses any photo outside ISIC training |
| P8 | A lesion is never scored by a layer that trained on it |
| P9 | The same seed gives identical results |
| P10 | The check still refuses to run while any limit is missing |

The existing gate tests must keep passing. The image decoding code is part of the registered pipeline hash, so it isn't edited.

---

## 8. Limits of this design

- Artificial damage isn't the same as a real bad photo.
- All limits come from dermoscopy, so they are **provisional** until checked on real clinical photos.
- One kind of damage at a time says little about photos with several problems.
- The rule can only see harm of about 1 point or more, averaged over all cancers. Melanoma alone could be worse.

## 9. Order of work

| Step | Work | Needs |
|---|---|---|
| 1 | Agree this design and the decisions below | Supervisor, statistics reviewer, Parth |
| 2 | Write the tests and code | Step 1 |
| 3 | Run the JPEG test and the damage test | Cluster, GPU, ISIC, model weights, saved ISIC features |
| 4 | Set provisional limits and have them reviewed independently | Step 3 |
| 5 | Check clinical photos and skin tone | Fitzpatrick17k-C images, a clinician |
| 6 | Freeze the check in the registration | Step 5 |

## 10. Decisions needed

**Supervisor**
- [ ] **1. May a limit set by harm replace today's limit, even if it is looser?** Today's values mark the most extreme 1% of dermoscopy photos and were never tested for safety. For example, today's white limit fails a photo with more than 0.04% pure white pixels, which could reject many good phone photos. I suggest yes, but only where the damage test shows no harm.
- [ ] **2.** Set limits by missed cancers, with the 1-point rule?
- [ ] **3.** Allow at most 5% of photos at the first harmful step to pass?
- [ ] **4.** Pause if a darker group's rejection rate is more than 2 points above the lightest group's?
- [ ] **5.** Accept the definition of a good photo, and who marks the sample?

**Statistics reviewer**
- [ ] **6.** Is the paired bound right, and is resampling reliable when few cancers change?
- [ ] **7.** Should the rule use the net rise, or only newly missed cancers, which is stricter?
- [ ] **8.** Is taking the strictest of three models enough, with no further correction?

**Parth**
- [ ] **9.** Does this fit your code? `out_of_fold` in `heads.py` doesn't keep the five fold layers, so are you happy for us to add a function that does?

**Changes:** ______________________
