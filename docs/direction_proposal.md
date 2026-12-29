# What we do next: a proposal to edit

**Written by Claude, 26 December 2026, for Archit and Parth to review and change.** Parth agreed with the direction on 27 December, in a reply passed on by Archit, and asked for three changes, which are now included. The supervisor has not approved it, and nothing in the study has changed. Edit anything; each part ends with a line for your changes.

## The idea in short

While we wait for the cluster and for reviewers, do the work that needs neither. I suggest this order:

1. **Design the photo check.** It is the largest unfinished piece before registration.
2. **Prepare short packets for the two reviewers and the dermatologist.** We need all three people, and a clear one-hour task is easier to say yes to.
3. **Start the paper**: introduction, related work and methods, with no results.

The plan has the study registered by 28 February 2027. The code is ahead of schedule; people and approvals are what could make us late.

---

## 1. Photo check: set limits by harm, not by percentage

**Problem.** Today each limit is the most extreme 1% of dermoscopy training photos. That says which photos are *unusual*, not which are *too poor to judge*. Your supervisor also ruled that we can't loosen a limit just to reject fewer photos.

**Idea.** Find the point where poor quality starts to make the model miss cancers, and set the limit there.

1. Take real ISIC **training** photos only.
2. Make them steadily worse in fixed steps: darker, brighter, blurrier, noisier, more compressed.
3. Score each version with a model that never trained on that lesion.
4. Set the limit at the last step where we can rule out a rise in missed cancers of more than **1 percentage point**, the margin used in H2. The exact rule is below.
5. Then measure how many good photos the limits reject. If it is more than 1% of good clinical photos, pause and revise the plan, as ruled.

The same runs provide the noise stress test. They also give the paper a useful figure: missed cancers against photo quality.

### The 1-point rule, fixed before any run

Added on 27 December at Parth's request. **This is a proposal: the supervisor must approve it and the statistics reviewer must check it before anything is run.**

One point is only about 21 of the 2,055 confirmed training cancers, so a simple count could cross the line by chance. The rule therefore allows for uncertainty:

1. **Compare each cancer with itself.** Use one photo per lesion, and score the original and the damaged version with the same model. Keep the referral threshold fixed.
2. **Measure the rise** in missed cancers at each damage step, in percentage points.
3. **Calculate a one-sided 95% upper bound** on that rise, by resampling lesions 10,000 times with a fixed seed.
4. **Go from mild to severe damage.** A step is acceptable only if its upper bound is 1 point or less. Stop at the first step that fails, and set the limit at the last acceptable step.
5. **Repeat for each kind of damage and each of the three models.** Use the strictest limit.
6. **If even the mildest step fails, set no limit.** Record the result and pause, as the supervisor ruled for the 1% cap.

The rule is cautious: when the data can't rule out harm, the step fails. As a rough guide, if 2% of cancers changed between referred and missed, a step would pass only if the measured rise were about 0.5 points or less.

**Fix in the design, before running:** the damage steps, the random seed, and how a damage step becomes a limit on the measured value, because photos start from different quality. Melanoma misses are also reported separately at each step.

**These limits are provisional.** They come from dermoscopy photos. They can't be treated as final for clinical photos until they have been checked on real ones.

**New checks**

| Check | How it would work | Main risk |
|---|---|---|
| Brightness | Average brightness of the whole photo, and of its centre | **May reject darker skin more often.** See below |
| Central darkness | Share of black pixels in the central area, so dark dermoscope corners don't count | The size of the central area must be fixed in advance |
| Noise | Standard estimate of fine-grain noise | Hair and skin texture can look like noise |
| Damaged JPEG | Look for a file that is cut short or broken, and compare two image decoders | Some damage will still get through; we should say so |

**The risk I'd watch most: skin tone.** A brightness limit learned from mostly light skin could reject good photos of dark skin. Each rejected cancer counts as a miss, so the tool would look worse for the people it already serves least. I suggest reporting rejections by skin tone before any limit is accepted, and judging "too dark" by lost detail, not by brightness alone.

**Limits of this idea**
- Artificial damage is not the same as a real bad photo. A clinician should still look at a sample.
- One photo check serves three models, which may fail at different points. I suggest using the strictest of the three.
- Step 3 means recomputing image features, so it needs a GPU. The current cluster kit runs CPU tests only.

**Can do now:** the written design, the tests and the code. **Must wait:** running anything, setting any limit, and clinical photos.

**Decisions for you or your supervisor**
- [ ] Set limits by missed cancers instead of the 1% rule? This changes the plan, so it needs approval.
- [ ] Approve the 1-point rule above, including how it handles uncertainty?
- [ ] Use the strictest of the three models?

**Your changes:** ______________________

---

## 2. Packets for the people we need

One or two pages each, readable without knowing the project.

| Person | What we ask | Rough time (my estimate) |
|---|---|---|
| Statistics reviewer | Check the threshold rule, the repair proof and ten technical choices | Half a day |
| Data and code reviewer | Check the labels, splits and features, and rerun the tests | Half a day |
| Dermatologist | Check which diagnoses count as cancer, and a few unclear labels | 1 hour |

I can also draft two emails for you or Parth to send: a reminder to the Fitzpatrick17k-C authors about the images, and a request to a dermatologist.

**Your changes:** ______________________

---

## 3. Start the paper

These parts don't depend on results, so they are safe to write now:

- **Introduction:** a safety promise made on one kind of photo may not hold on another.
- **Related work:** confirm that each paper we cite exists and says what we claim, and check what is really new.
- **Methods:** the threshold, the three tests and the repair, taken from the registration draft.
- **Limits:** no melanoma promise, no clinical validation, and small groups for darker skin.

Results stay blank until the study is registered and run.

**Suggested angle.** H2 and H3 may well come out negative or unclear. So I'd build the paper on H1 and on a wider question: *when does a safety promise stop holding, and what does it cost to restore it?* That holds up whichever way the results go. The hypotheses themselves stay exactly as written.

**Your changes:** ______________________

---

## What I would not do now

- Open any MILK10k or PAD-UFES-20 score, even to check something.
- Add new models, diffusion or research agents. They are optional and would delay registration.
- Set final photo limits before clinical photos arrive.
- Change `main`. Everything stays on our branch.

## Suggested order

| Step | Work | Waiting on |
|---|---|---|
| 1 | Photo check design, one or two pages | Nothing |
| 2 | Reviewer and dermatologist packets | Drafted in `docs/review_packets/`; waiting on named people |
| 3 | Related work and introduction | Nothing |
| 4 | Photo check tests and code | Your agreement on part 1 |
| 5 | Run the tests, then the photo-quality runs | Cluster; GPU for the second |
| 6 | Set provisional photo limits | The runs in step 5 |
| 7 | Write, test and independently review the H2 and H3 statistics (Tasks 17 and 18). Use made-up data only, and open no target results | The supervisor's named decisions; the statistics reviewer |
| 8 | Finish the photo check and the registration | Steps 6 and 7, clinical photos, reviewers, named approval |

Step 7 doesn't depend on steps 1 to 6, so it can start as soon as the decisions are named.

**Overall changes or a different direction:** ______________________
