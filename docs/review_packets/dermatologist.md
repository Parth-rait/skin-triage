# Label check for a skin cancer study: dermatologist packet

**Time:** about an hour (our estimate). **Prepared 26 December 2026 by an AI agent; no clinician has checked it yet.**

## What we ask

We are testing a research tool that sorts photos of skin lesions into *refer to a dermatologist* or *monitor*. It is not used on patients. We need a dermatologist to confirm which diagnoses we count as cancer.

This matters because the study measures **how many cancers the tool misses**. If a diagnosis is in the wrong group, every result shifts. The check must be finished before we open any study results.

You don't need any technical knowledge, and there are no patient images to review. The diagnoses come from public research datasets.

**Please do three things:**
1. Tick or correct the grouping in Part 1.
2. Answer the eight questions in Part 2.
3. Check the short background table in Part 3.

---

## Part 1. How we group diagnoses

The ISIC 2019 and MILK10k names are listed exactly as they appear in the data.

| Group | Diagnoses included | Agree? | Correction |
|---|---|---|---|
| **Melanoma** (cancer) | Melanoma, NOS; melanoma in situ; melanoma invasive | ☐ | |
| **Basal cell carcinoma** (cancer) | Basal cell carcinoma | ☐ | |
| **Squamous cell carcinoma** (cancer) | Squamous cell carcinoma, NOS; invasive; in situ; keratoacanthoma | ☐ | |
| **Actinic keratosis** (kept apart) | Solar or actinic keratosis | ☐ | |
| **Not cancer** | Nevus; seborrheic keratosis; pigmented benign keratosis; lichen planus like keratosis; solar lentigo; ink-spot lentigo; mucosal melanotic macule; dermatofibroma; hemangioma; angiokeratoma; pyogenic granuloma; clear cell acanthoma; juvenile xanthogranuloma; porokeratosis; trichoblastoma; epidermal nevus; infundibular or epidermal cyst; sebaceous hyperplasia; mastocytosis; molluscum; supernumerary nipple | ☐ | |
| **Left out of the study** | Atypical melanocytic neoplasm; melanoma metastasis; collision lesions (two diagnoses in one lesion) | ☐ | |

A third dataset, PAD-UFES-20 from Brazil, uses six codes. We map MEL, BCC and SCC to the cancers above (its SCC already includes Bowen's disease), ACK to actinic keratosis, and NEV (nevus) and SEK (seborrheic keratosis) to not cancer. ☐ Agree

**Two rules**
- The study's main results count only cancers confirmed by biopsy. ☐ Agree
- Actinic keratosis helps train the tool as "not cancer" but is left out of the main results. We then repeat the analysis counting it as cancer, to see how much that changes. ☐ Agree

---

## Part 2. Eight questions

| # | Question | What we do now | How many | Your answer |
|---|---|---|---|---|
| 1 | Should **squamous cell carcinoma in situ** count as a cancer the tool must not miss? | Yes, as SCC | 176 biopsy-confirmed lesions in MILK10k | |
| 2 | Should **keratoacanthoma** count as squamous cell carcinoma? | Yes | Included in MILK10k's 652 confirmed SCC lesions | |
| 3 | Should **lentigo maligna** count as melanoma? | Yes | 83 images in Fitzpatrick17k | |
| 4 | Is it right to keep **actinic keratosis** out of the main results? | Yes, as above | 324 lesions in ISIC 2019, 123 in MILK10k, 644 in PAD-UFES-20 | |
| 5 | Is it right to **leave out** atypical melanocytic neoplasm, melanoma metastasis and collision lesions? | Yes | 3 lesions in ISIC 2019, 30 in MILK10k | |
| 6 | Some lesions have only a broad label. May we treat these five as **not cancer**, if the data also says "Benign"? (a) Benign soft tissue, vascular; (b) benign soft tissue, fibro-histiocytic; (c) inflammatory or infectious diseases; (d) benign, other; (e) exogenous | Yes | 253 images in ISIC 2019, 63 lesions in MILK10k | |
| 7 | Does anything in the **"not cancer"** row carry enough cancer risk to be moved or left out? Porokeratosis and trichoblastoma are two we'd like you to look at | No | | |
| 8 | Fitzpatrick17k also includes genetic and other systemic conditions, which we call "not cancer". Is that right? Please look at **neurofibromatosis, tuberous sclerosis, xeroderma pigmentosum, Langerhans cell histiocytosis, nevus sebaceous** and **actinic porokeratosis**. The full list is in the appendix | Yes | 14,314 images, 103 labels | |

Fitzpatrick17k's diagnoses are not confirmed by biopsy, so we only use it for descriptive results. We leave out its mycosis fungoides (182 images) and Kaposi sarcoma (156 images), because the study covers only three cancers. ☐ Agree

---

## Part 3. Background table for the paper

This explains errors to non-clinical readers. It is not diagnostic guidance. Please correct anything wrong or misleading.

| | Melanoma | Basal cell carcinoma | Squamous cell carcinoma |
|---|---|---|---|
| Starts in | Pigment cells | Deep skin cells | Surface skin cells |
| Danger | Highest; can spread early | Rarely spreads; damages locally | Can spread, less often than melanoma |
| Often looks like | Uneven dark patch, several colours | Pearly or pink bump, visible vessels, ulcer | Scaly, crusted or ulcerated patch |
| Often confused with | Mole, seborrheic keratosis | Harmless bump, scar | Actinic keratosis, eczema |
| On darker skin | Often on palms, soles and nails | Often pigmented, so mistaken for melanoma | Often in scars or unexposed skin |

**Corrections:** ______________________

---

## What happens with your answers

- We record any change with its date and reason. If a diagnosis moves group, we rebuild the counts and data splits before opening any results.
- Until you sign, the study says plainly that this review has not been done. We don't replace it with a non-clinician's opinion.
- You are checking labels only. You are not approving the tool for use on patients.

## Sign-off

| | |
|---|---|
| Name and role | |
| Date | |
| Result | ☐ Agree ☐ Agree with the corrections above ☐ Do not agree |
| May we name you in the paper's acknowledgements? | ☐ Yes ☐ No |
| Comments | |

---

## Appendix. Fitzpatrick17k labels we treat as "not cancer"

Spelling is as in the dataset.

acanthosis nigricans; acne; acne vulgaris; acquired autoimmune bullous diseaseherpes gestationis; acrodermatitis enteropathica; allergic contact dermatitis; aplasia cutis; becker nevus; behcets disease; calcinosis cutis; cheilitis; congenital nevus; dariers disease; dermatofibroma; dermatomyositis; disseminated actinic porokeratosis; drug eruption; drug induced pigmentary changes; dyshidrotic eczema; eczema; ehlers danlos syndrome; epidermal nevus; epidermolysis bullosa; erythema annulare centrifigum; erythema elevatum diutinum; erythema multiforme; erythema nodosum; factitial dermatitis; fixed eruptions; folliculitis; fordyce spots; granuloma annulare; granuloma pyogenic; hailey hailey disease; halo nevus; hidradenitis; ichthyosis vulgaris; incontinentia pigmenti; juvenile xanthogranuloma; keloid; keratosis pilaris; langerhans cell histiocytosis; lichen amyloidosis; lichen planus; lichen simplex; livedo reticularis; lupus erythematosus; lupus subacute; lyme disease; lymphangioma; milia; mucinosis; mucous cyst; myiasis; naevus comedonicus; necrobiosis lipoidica; nematode infection; neurodermatitis; neurofibromatosis; neurotic excoriations; neutrophilic dermatoses; nevocytic nevus; nevus sebaceous of jadassohn; papilomatosis confluentes and reticulate; paronychia; pediculosis lids; perioral dermatitis; photodermatoses; pilar cyst; pilomatricoma; pityriasis lichenoides chronica; pityriasis rosea; pityriasis rubra pilaris; porokeratosis actinic; porokeratosis of mibelli; porphyria; port wine stain; prurigo nodularis; psoriasis; pustular psoriasis; pyogenic granuloma; rhinophyma; rosacea; sarcoidosis; scabies; scleroderma; scleromyxedema; seborrheic dermatitis; seborrheic keratosis; stasis edema; stevens johnson syndrome; striae; sun damaged skin; syringoma; telangiectases; tick bite; tuberous sclerosis; tungiasis; urticaria; urticaria pigmentosa; vitiligo; xanthomas; xeroderma pigmentosum.
