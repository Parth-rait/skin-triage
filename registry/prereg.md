# Pre-registration: DRAFT

> **DRAFT. Not registered.** This file is completed and locked in Task 15, after the supervisor signs decisions D1–D3. It is then tagged `prereg-v1` and uploaded to a public registry. Until then nothing in it binds anyone.

- **Title:** Calibrated Deferral for Skin Cancer Triage Across Devices and Skin Tones
- **Authors:** Parth Rait, Archit Bhatia
- **Governing brief:** `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf` (version 2, 20 December 2026)
- **Implementation plan:** `plan.md` V4.0

## 1. Guarantee

A lesion is referred if its cancer score is at least λ. With probability at least 1 − δ, the share of cancers missed is at most β, where β = 0.05 and δ = 0.10. With n calibration cancers, λ is set by an exact binomial rule. Below 45 cancers no threshold can support the promise, so everyone is referred.

## 2. Confirmatory hypotheses (word for word from brief v2)

These three are pre-registered as confirmatory and Holm-corrected as one family. The rules in italics are proposals that need the supervisor's approval.

- **H1 Device.** A threshold calibrated on dermoscopy misses more than 5% of cancers on clinical photographs of the *same* lesions (MILK10k; replicated on MIDAS). *The camera is named as a cause only if the paired dermoscopy-to-clinical comparison also shows a rise.*
- **H2 Why it breaks.** On a new population (Brazil, PAD-UFES-20) a significant part of the excess comes from a different *mix of cancer types*, not only from image appearance; reweighting calibration to the target mix removes that part. *Supported only if the mix raises misses and the repair works.*
- **H3 Models.** A dermatology foundation model (PanDerm) breaks the guarantee less than a general model (DINOv2) or a CNN (EfficientNet-B3). *Supported only if PanDerm beats both.*

## 3. Pre-registered descriptive analyses (from brief v2)

- The confirmed cancers a new clinic must label, and the referrals that buys.
- The minimum sample per skin-tone group.
- Melanoma miss rate as a co-primary safety endpoint.
- A dark-skin test on DDI.

If a test fails to show a break, we report the interval and never say that the promise holds.

## 4. Still to complete in Task 15

- [ ] D1: how H2 is tested if the mix term lowers misses (supervisor)
- [ ] D2: one-sided repair check, with the TOST still reported (supervisor)
- [ ] D3: the H3 test set; the proposal is MILK10k clinical photos (supervisor)
- [ ] Data versions and archive checksums
- [ ] Exclusions and the label map, with its hash
- [ ] Split hashes
- [ ] The exact tests, margins and Holm family
- [ ] Sensitivity analyses (Task 20 list)
- [ ] What counts as a deviation
- [ ] H2 direction check and H1 power, recomputed from final counts
- [ ] Signatures and dates
