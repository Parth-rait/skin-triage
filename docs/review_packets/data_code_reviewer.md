# Data and code reviewer packet

**Time:** about half a day (our estimate). **Prepared 26 December 2026 by an AI agent.** AI agents wrote and reviewed this work. No independent person has checked it, and that is what we're asking for.

**Who can do this:** someone comfortable with Python and machine-learning data splits, who did not write this code. You need access to the private repository. A cluster login helps but isn't essential.

**Please don't**
- open any MILK10k or PAD-UFES-20 score file, because the study isn't registered yet;
- open the DDI images or labels, which are under a personal data agreement;
- fix anything yourself. Tell us, so that the change can be reviewed.

## The project in one minute

We train models to score photos of skin lesions, using ISIC 2019. We set a safety threshold on one part of that data, then test it on photos from other cameras and countries. The results are only fair if **no lesion appears in both training and testing**, and if labels and files are what we say they are.

## What we need you to sign

| Part | Question | Review | Suggested time |
|---|---|---|---|
| A | Can the software environment be rebuilt from nothing? | R3 | 30 min |
| B | Do our data cards match each dataset's licence? | R7 | 1 hour |
| C | Could any lesion have leaked between training and testing? | R9 | 1.5 hours |
| D | Were the image features computed correctly? | R10 | 45 min |

---

## Part A. Environment

**Read:** `env/setup_cluster.sh`, `env/fetch_wheels.sh`, `env/requirements-cluster.txt`

- [ ] Every package has a fixed version.
- [ ] The scripts would work for a new user, not only for the person who wrote them.
- [ ] `slurm/install_env.sh` changes into `~/skin-triage-run/task3`. A new user won't have that folder, so the job would stop there. Is that acceptable, or should it be fixed?

**Our evidence:** job 23074 rebuilt the environment from nothing, and the package list was identical. See `registry/decisions/cluster.md`.

**If you have a cluster login:** the kit in `handoff/cluster/` rebuilds the environment if needed and runs the tests. This is the best check of Part A.

☐ Approved ☐ Changes needed: ______________________

---

## Part B. Data cards and licences

**Read:** the seven cards in `registry/data_cards/`. Compare each with the licence on the dataset's own web page.

| Dataset | Our reading | Matches? |
|---|---|---|
| ISIC 2019 | Treated as CC BY-NC throughout, although 2,903 images are marked CC-0 | ☐ |
| MILK10k | CC BY-NC | ☐ |
| PAD-UFES-20 | CC BY 4.0 | ☐ |
| Fitzpatrick17k-C | Sources disagree (CC BY 4.0 or CC BY-NC-SA 3.0). We follow the stricter one | ☐ |
| DDI | Personal research agreement; test use only; nothing derived from it is shared | ☐ |
| MIDAS | No access yet | ☐ |
| Open Images (100 non-skin photos) | CC BY 2.0 | ☐ |

The supervisor decides the open licence questions. We only need you to say whether each card reports its source accurately.

☐ Approved ☐ Changes needed: ______________________

---

## Part C. Duplicates, splits and leaks

This is the most important part.

**Read:** `src/triage/data/dedupe.py`, `src/triage/data/splits.py`, `registry/decisions/2026-12-20-09-duplicate-rule-provisional.md`

**What we did**
- Split ISIC 2019 by lesion: 17,570 training, 3,943 calibration and 3,811 test images.
- Treated two photos as duplicates if they share a lesion ID, or if they look nearly identical (a perceptual hash distance of 4 or less **and** a similarity score of 0.96 or more).
- Removed from testing the 859 MILK10k lesions that are also in ISIC 2019.
- Excluded 30 images where the same photo carried two different diagnoses.

**Please check**
- [ ] Pick a few lesions with several photos in `registry/splits/isic2019_source_seed0.csv`. Each should be in one split only.
- [ ] Is 0.96 a sensible cut-off? At 0.90, 55 cross-lesion pairs would match. At 0.96, 39 do.
- [ ] Do the tests in `tests/data/test_splits.py` really catch a planted leak?

**Two known weak spots: do you agree with our decisions?**
1. **Patients can cross splits in ISIC.** Of 369 identified patients, 11 have lesions in more than one split. We split by lesion, because most images have no patient identity. ☐ Agree ☐ Disagree
2. **One suspicious pair was kept.** ISIC_0062849 and ISIC_0063077 look alike and sit in calibration and training. We decided they are different lesions: the records give a different age, sex and body site. Please look at both on the public ISIC Archive. ☐ Agree ☐ Disagree

**Our evidence:** `registry/decisions/review-09.md`. An independent AI check found no lesion, duplicate group or Brazilian patient crossing splits, apart from the pair above.

☐ Approved ☐ Changes needed: ______________________

---

## Part D. Image features

**Read:** `src/triage/scoring/features.py`, `src/triage/scoring/crop.py`, `configs/models.yaml`

- [ ] Each model uses its own published input size and colour normalisation.
- [ ] The same crop is used for every dataset.
- [ ] A changed crop, model or decoder changes the recorded pipeline hash.
- [ ] **PanDerm loads with no missing weights.** The plan asks for this by name. `load_panderm_weights` in `features.py` stops on any missing weight except the two in the replaced final layer, and the load check passed (job 23430). Please confirm that this exception is right.
- [ ] A test is skipped, not failed, when model weights are absent. Check that skipped tests are never reported as passed.

**Our evidence:** all nine feature sets (three models, three datasets) finished with no failed images. See `registry/decisions/review-10.md`.

☐ Approved ☐ Changes needed: ______________________

---

## Later, if you're willing

Before the code is made public, check the full history for images, restricted data, passwords and personal paths (R24).

## Sign-off

| | |
|---|---|
| Name and role | |
| Did you write any of this code? | ☐ No ☐ Yes |
| Date | |
| Part A | ☐ Approved ☐ Changes needed |
| Part B | ☐ Approved ☐ Changes needed |
| Part C | ☐ Approved ☐ Changes needed |
| Part D | ☐ Approved ☐ Changes needed |
| Comments | |
