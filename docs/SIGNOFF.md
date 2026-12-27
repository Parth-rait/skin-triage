# Sign-off sheet

**Nothing on this sheet has been decided or signed.** The proposals come from the draft registration, [`registry/prereg.md`](../registry/prereg.md) section 15a, which has the full consequences of each option.

A signature here is not enough on its own. Each decision also needs a dated file in [`registry/decisions/`](../registry/decisions) naming the person who made it.

## 1. State of the work

| State | Tasks |
|---|---|
| Done (2) | 2 project skeleton, 6 statistics toolkit |
| Reviewed by AI agents, human review pending (9) | 3 cluster set-up, 4 guarantee, 5 reweighting, 7 data download, 8 labels, 9 splits, 10 features, 12 model scores, 13 fine-tuning |
| In progress (3) | 11 photo quality check, 14 figures, 15 registration |
| Waiting for people (1) | 1 data access, reviewers and supervisor |
| Not started (9) | 16 to 24: the three studies, skin tone and cost, sensitivity checks, app, web page, paper, release |

## 2. Supervisor: decide these first

| Item | Question | Options | Proposal | Decision |
|---|---|---|---|---|
| M1 | Which number decides whether the H2 repair worked? | A: the plan's statistic, which rewards missed melanomas. B: overall target miss rate minus 5%. C: the reweighted source only, which cannot see changes in appearance | B, with the melanoma misses printed beside it. B has a limit too: it also fails when appearance is the cause (a shared shift of about 5 points) | |
| M2 | How is the repair judged? | (a) Equivalence within ±1 point, as in the brief. (b) One-sided, at most 1 point worse, with equivalence also reported | (b). Under (a) the repair is never supported, because the repaired threshold is safer than 5% | |
| M11 | Is melanoma tested on its own? | (a) Described only. (b) Own test and own threshold. (c) Own test, shared threshold | (a) | |
| M14 | What if the new cancer mix lowers misses? | (a) Report "the mix made it safer, H2 not supported". (b) Add a test in that direction | (a) | |
| M16 | May H2 say "the repair keeps the promise" before the proof for several cancer types is checked? | (a) Yes, with assumptions printed. (b) Single type only. (c) Check the proof first | (a), with the statistics reviewer's check before registration | |
| M29 | Which dataset tests H3? | (a) MILK10k clinic photos. (b) MIDAS, if access comes. (c) Both | (a) | |

## 3. Supervisor: also needed before registration

| Item | Question | Proposal | Decision |
|---|---|---|---|
| M4a | What counts as one PAD-UFES-20 unit? | One duplicate group (822) | |
| M5 | Does H1 use all 3,287 eligible MILK10k cancers, or the 1,655 in the test half? | All 3,287 | |
| M8 | Change the H2 verdict labels, interval levels and handling of ties? | Yes, as set out in the draft | |
| M10 | Does H3 need a minimum margin? | No margin | |
| M12 | Do cancers rejected by the photo check count as misses? | Yes | |
| M13 | Which models does H1 test? (H3 compares all three either way) | DINOv2 only, giving three main tests. Testing all three models would give five | |
| M15 | How are the photo check's cut-offs set? | One set per reference group, with a joint 1% failure rate | |
| M17 | Add sensor noise to the photo check? | Yes | |
| M18 | Which non-cancers count? | All usable non-cancers | |
| M19 | May MIDAS be used to set a threshold? | No, test only | |
| M24 | Accept the figures that differ from the brief? | Yes, each with a dated decision | |
| M28 | Add a brightness measure to the photo check? | Yes | |
| M22 | Confirm the PAD-UFES-20 lesion key (patient and lesion ID together) | Confirm | |
| M23 | Confirm the split and duplicate rules | Confirm | |
| C12 | Show the realistic H2 scenarios as the main table, with the invented grid second? | Yes | |
| C15 | Is the 15% calibration share enough, with 37 squamous cell cancers? | Yes, the plan asks for at least 30 | |
| C1 to C18, the rest | Confirm the rules already in use, listed in [`prereg.md`](../registry/prereg.md) section 15b | Confirm | |

Also ask: who signs the label map, a dermatologist or the supervisor's own reader (C20)? How should the ISIC, MILK10k and PanDerm non-commercial licences be handled (D11)?

**Supervisor:** name ______________________ signature ______________________ date ____________

## 4. Statistics reviewer

| To check | Reference | Result |
|---|---|---|
| Threshold rule and reweighting | [`review-04.md`](../registry/decisions/review-04.md), [`review-05.md`](../registry/decisions/review-05.md) | |
| Statistics toolkit (task 6) | [`review-06.md`](../registry/decisions/review-06.md) | |
| Proof for several cancer types | [`2026-12-20-05`](../registry/decisions/2026-12-20-05-reweighted-guarantee-proof.md), item C13 | |
| Technical choices M3, M4b, M6, M7, M9, M20, M21, M25, M26, M27 | [`prereg.md`](../registry/prereg.md) section 15a.2 | |
| Power and direction calculations | [`review-15.md`](../registry/decisions/review-15.md) | |

**Statistics reviewer:** name ______________________ signature ______________________ date ____________

## 5. Second reviewer and label map

| To check | Reference | Result |
|---|---|---|
| Label map (M21) | [`review-08.md`](../registry/decisions/review-08.md) | |
| Data, splits and leak checks | [`review-07.md`](../registry/decisions/review-07.md), [`review-09.md`](../registry/decisions/review-09.md) | |
| Cluster set-up and features | [`review-03.md`](../registry/decisions/review-03.md), [`review-10.md`](../registry/decisions/review-10.md) | |
| Model scores and fine-tuning | [`review-12.md`](../registry/decisions/review-12.md), [`review-13.md`](../registry/decisions/review-13.md) | |

**Second reviewer:** name ______________________ signature ______________________ date ____________

## 6. Data still missing

| Data | Needed for | If it does not come |
|---|---|---|
| Fitzpatrick17k-C images (licence conflict also unresolved) | Photo check and skin-tone analysis | The check cannot be finished as planned |
| MIDAS access | Repeating H1 | The repeat is reported as "not run" |

## 7. Order after sign-off

1. Record each decision in a dated file.
2. Write, test and review the H2 and H3 statistics.
3. Finish the photo check.
4. A person tags and uploads the registration.
5. Run H1, H2 and H3 once.
6. Do the sensitivity checks, then the app, paper and release.
