# Statistics reviewer packet

**Time:** about half a day (our estimate). **Prepared 26 December 2026 by an AI agent.** AI agents have checked this work, but no human statistician has.

**Who can do this:** someone comfortable with binomial tests, bootstrap methods and multiple testing, who did not write this code. You need access to the private repository. Please don't open any MILK10k or PAD-UFES-20 score file: the study isn't registered yet.

## The study in one minute

A tool scores each skin lesion from 0 to 1 and refers it if the score is at least a threshold λ. We choose λ so that, with probability at least 90%, it misses at most 5% of cancers. We then test whether that promise survives on other data.

- **H1:** the promise breaks on clinical photos of the same lesions (MILK10k, 3,287 cancers).
- **H2:** in Brazil, part of the break comes from a different mix of cancer types, and reweighting repairs that part (PAD-UFES-20, 822 units).
- **H3:** PanDerm holds the promise better than both DINOv2 and EfficientNet-B3.

The three are corrected together with Holm's method.

## What we need you to sign

| Part | Question | Suggested time |
|---|---|---|
| A | Is the threshold rule right? (review R4) | 45 min |
| B | Is the proof for the repair valid? (R5, decision 05) | 1 hour |
| C | Are the technical choices sound? | 1 hour |
| D | Could someone else run the tests from the registration alone? (R15) | 1 hour |

The supervisor wants all four parts finished before registration. Until B is approved, nobody may claim that the repair "keeps the promise".

---

## Part A. The threshold

**Rule.** Take n confirmed cancers, with β = 0.05 and δ = 0.10. Let r be the largest number with P(Binomial(n, β) ≤ r) ≤ δ. Then λ is the (r+1)-th smallest cancer score. If no such r exists, refer everyone.

1. **Please derive r and λ by hand for n = 77**, before reading `registry/decisions/review-04.md`, which has our answer.
2. Confirm that below 45 cancers everyone is referred, and that our 440 calibration cancers allow 15 misses.
3. Confirm that a score equal to λ is referred, and that this can only lower misses.

**A question we can't settle ourselves.** The rule assumes independent cancers. ISIC gives patient identities for only 369 patients, 30 of them with more than one lesion, and 11 of those patients appear in more than one data split. MILK10k has no patient identities at all. Is it enough to state this as a limit?

Code: `src/triage/guarantee/threshold.py`

☐ Correct ☐ Needs changes: ______________________

---

## Part B. The repair proof

**Claim.** Suppose the target's cancer mix m is known, and each cancer type's score distribution is the same in both places. Then the repaired threshold misses more than 5% with probability at most δ.

**Method.** Walk up a fixed grid of 2,401 thresholds. At each one, compute an upper bound on the overall miss rate: the mix-weighted sum of one-sided Clopper–Pearson bounds, each at level δ/3. Stop at the first grid point where this exceeds 5%, and keep the one before it.

**Argument in brief**
1. The true miss rate R(λ) never falls as λ rises. Let λ\* be the first grid point where R exceeds 5%. It is fixed, not random.
2. The method can only reach λ\* if the bound there is at most 5%.
3. That needs at least one of the three bounds to be below its true value at λ\*. Each does so with probability at most δ/3.
4. So the total probability of failure is at most δ.

**Please check**
- Does step 3 need the bounds to hold at every threshold at once, or only at λ\*? We claim only at λ\*.
- Was the grid fixed without looking at the data? It is even in log-odds from −12 to 12.
- Does it matter that the number of cancers of each type is treated as fixed?
- Are the two assumptions stated strongly enough? With an estimated mix we claim no guarantee.

Full proof: `registry/decisions/2026-12-20-05-reweighted-guarantee-proof.md`. Code: `src/triage/guarantee/reweight.py`

☐ Valid ☐ Valid with changes ☐ Not valid: ______________________

---

## Part C. Choices to confirm

M numbers refer to section 15 of `registry/prereg.md`. The draft lists ten technical choices. Nine are here; the tenth, the label map (M21), goes to a dermatologist.

| # | Question | Proposal | Agree? |
|---|---|---|---|
| M3 | Form of the H2 repair test | Bootstrap that refits the threshold every round. The power figures use a normal approximation | ☐ |
| M4b | What to resample in the Brazil data | Patients (639), not duplicate clusters | ☐ |
| M6 | How to pair the two photos of a lesion | Choose the clinical photo first, then the dermoscopy photo of that same lesion | ☐ |
| M7 | Bootstrap rounds | 10,000 | ☐ |
| M9 | Margin for the repair test | 1 percentage point | ☐ |
| M20 | Does "too few cancers, refer everyone" apply per cancer type as well? | No, only to patient groups | ☐ |
| M25 | Lower bound for the paired camera comparison | 2.5th percentile | ☐ |
| M26 | Source miss rates for the H2 mix test | ISIC test set at the ISIC threshold | ☐ |
| M27 | A cancer type with no calibration cases | Refer everyone and set p = 1 | ☐ |

### New: how to write the two H1 analyses

The supervisor has approved, for now, registering H1 both with and without photos rejected by the quality check. The camera or model may be blamed only if both show a break. **The registration draft doesn't include this yet.** Our suggestion:

- **Formal test:** count rejected cancer photos as misses. This gives the one H1 p-value in the Holm correction.
- **Second analysis:** leave rejected photos out. It has no place in the correction, but it must also show a break before we name a cause.

☐ Agree ☐ Change: ______________________

**Also needed:** a rule for the paired comparison when only one of a lesion's two photos is rejected. Your suggestion: ______________________

---

## Part D. The registration

Read `registry/prereg.md`, mainly sections 7 to 12 and 16. **Could a stranger run every test from it and get the same answer?**

☐ Yes ☐ No, unclear points: ______________________

### Known weak spots

Please say if any of these is worse than we think.

1. **The repair test can't see melanoma.** Melanoma is 4.4% of the Brazil cancers. If melanoma misses rose by 15 points, the test would still pass 99.1% of the time at the strictest level. We plan to print the melanoma count beside it.
2. **The two-sided equivalence test always fails.** It passed in none of the simulated scenarios at our sample size, because the repaired threshold sits about 3.75 points below 5%. We use a one-sided test and report both.
3. **The repair test passes slightly too often at its limit:** 6.8% against a nominal 5%, using the normal approximation. We found no such check of the bootstrap version in the draft.
4. **H3 has little power.** It needs a gap of about 5 to 12 points for 80% power.
5. **H2 will probably not be supported.** On ISIC data, Brazil's mix is expected to lower misses by about 3.3 points.

Power results: section 14 of `registry/prereg.md`. Earlier AI review: `registry/decisions/review-15.md`

---

## Later, if you're willing

- Review the H2 code and results (R17).
- Rerun the finished study yourself and confirm that the numbers match (R20).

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
