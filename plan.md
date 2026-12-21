# Calibrated Deferral for Skin Cancer Triage: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to build this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Measure how far a "we miss at most 5% of cancers" promise breaks when the camera, population or skin tone changes, explain why, and price the repair.

**Architecture:** Public photos are cleaned, split and scored by frozen image models. A separate guarantee layer, which never sees a neural network, turns scores into refer / monitor. Study code then tests H1–H3 on locked data, and a small CPU web app shows each decision with the guarantee behind it.

**Tech stack:** Python 3.13, PyTorch 2.13 (cluster module), timm, scikit-learn, SciPy, pandas + Parquet, Pydantic, matplotlib, pytest, Slurm, FastAPI + Gradio.

**Spec:** `/Users/parthrait/Desktop/Project_Brief_Skin_Cancer_Triage.pdf`. It outranks this file and everything else.

**Version:** 4.0, 20 December 2026. Replaces v1 (`docs/superpowers/plans/2026-12-20-skin-triage-master-plan.md`) and the pasted v2, v3 and v3.1.

**Status:** plan only. Nothing is built.

---

# 0. How to use this file

## 0.1 Reading order

| You are | Read |
|---|---|
| New to the project | Parts 1–4 |
| Building a task | Part 5, Part 6, then only your task in Part 9 |
| Reviewing a task | That task's **Review** line, then Part 10 |
| The supervisor | Parts 1, 2 and 12 |

## 0.2 Labels

- **Task 1–28**: a unit of work. **T4.2**: test 2 of Task 4. **R4**: the review of Task 4. **F1–F13**: a figure. **D1–D10**: a decision someone must make.
- **[my call]**: a choice that is not in the brief. Check these first. If the full 27-page proposal fixes a value, use the proposal's.

## 0.3 Status board

Update this table when a phase closes. It is the only place progress is recorded.

| Phase | Tasks | Needs | Status |
|---|---|---|---|
| 0. Set-up | 1–3 | Nothing | Not started |
| 1. Guarantee core | 4–6 | Task 2 | Not started |
| 2. Data | 7–9 | Tasks 1, 2 | Not started |
| 3. Scores | 10–14 | Phase 2, Task 3 | Not started |
| **Gate: register** | 15 | Phases 1–3, supervisor | Not started |
| 4. Study | 16–20 | Task 15 | Not started |
| 5. Delivery | 21–24 | Phase 4 | Not started |
| 6. Diffusion (optional) | 25 | Phase 4 frozen, D4 | Not started |
| 7. Research agents (optional) | 26–28 | Phase 4 frozen, D5 | Not started |
| 8. Pilot readiness | 29–35 | Phase 5, D11 | Not started |

Phases 0–5 deliver the whole brief. Phases 6 and 7 are extras. Phase 8 is the end point: software ready for a clinical pilot (decision 2026-12-21-13).

---

# 1. The project

## 1.1 The question

A triage tool sorts each skin lesion into **refer** or **monitor**. A statistical method can promise: *with probability at least 90%, the tool misses at most 5% of cancers.* That holds only if new patients resemble the data used to set the threshold. This project measures what happens when they don't.

## 1.2 Hypotheses, word for word from the brief

- **H1 Device.** "A threshold calibrated on dermoscopy misses more than 5% of cancers on clinical photographs of the same lesions (MILK10k; replicated on MIDAS)."
- **H2 Why it breaks.** "On a new population (Brazil, PAD-UFES-20) a significant part of the excess comes from a different mix of cancer types, not only from image appearance; reweighting calibration to the target mix removes that part."
- **H3 Models.** "A dermatology foundation model (PanDerm) breaks the guarantee less than a general model (DINOv2) or a CNN (EfficientNet-B3)."

The three are one Holm-corrected family. Everything else is descriptive.

## 1.3 The system on one page

```
 photo ─► S1 quality gate ─► S2 crop ─► S3 frozen model + head ─► cancer score (0–1)
             │ fail                        DINOv2 / PanDerm / EffNet-B3      │
             ▼                                                              ▼
     RETAKE / OUT OF SCOPE                                    S4 guarantee layer (β 5%, δ 10%)
                                                                            │
                                                     S5  REFER / MONITOR + audit row
                                                                            │
        H1 camera ─── H2 why ─── H3 models ─── cost ─── skin tone ◄─────────┘
```

## 1.4 What each answer will look like

| Result | Sentence we can write |
|---|---|
| H1 holds, paired control agrees | "The promise breaks on clinical photos, and the camera is a cause." |
| H1 holds, paired control does not | "The promise breaks, but we cannot blame the camera." |
| H1 not shown | "We could not show a break", with the interval. Never "the promise holds" |
| H2 supported | "Part of the failure comes from a different cancer mix, and reweighting removes that part." |
| H2 mix term negative | "The new cancer mix made the tool safer." H2 is not supported |
| H3 not shown | "A dermatology model was not shown to hold up better." |

Every one of these is publishable if the test was registered first.

## 1.5 Not doing

- No clinical use, and no claim about Indian patients: there is no biopsy-proven Indian cancer set. Phase 8 makes the software ready for a pilot after the paper; it does not run one and the paper claims nothing clinical.
- No Mamba, Jamba, model fusion, clinic simulator, generated cancer images or Lingshu in this paper.
- No AI agent may change a label, split, threshold or registered result.

---

# 2. Facts checked on 20 December 2026

ISIC 2019, MILK10k and Fitzpatrick17k numbers were counted from their public records, and the cluster was checked directly. PAD-UFES-20 and DDI numbers come from their published descriptions, so Task 8 must confirm them.

## 2.1 Cancers available

| Dataset | Size | Melanoma | BCC | SCC | Note |
|---|---|---|---|---|---|
| ISIC 2019, images | 25,331 | 4,522 | 3,323 | 628 | Many photos per lesion |
| **ISIC 2019, lesions** | **13,931** | **1,676** | **1,310** | **262** | 1,667 images have no lesion ID and count as one lesion each |
| ISIC 2019, biopsy-confirmed lesions | – | 1,676 | 1,017 | 246 | Used for calibration and testing |
| MILK10k, lesions | 5,240 | 436 | 2,522 | 653 | Each lesion photographed both ways |
| **MILK10k, usable for H1** | – | **216** | **2,427** | **649** | 3,292 cancers after removing ISIC overlap and unconfirmed cases |
| PAD-UFES-20, images | 2,298 | 52 | 845 | 192 | 1,641 lesions, so fewer independent cancers |
| Fitzpatrick17k, original images | 16,577 | 573 | 596 | 581 | Corrected release has 11,394 images in total |
| DDI | 656 | count in Task 8 | | | 207 are types V–VI, 48 of those malignant |
| MIDAS | unknown until access | | | | |

Fitzpatrick17k cancers by skin type, before cleaning: 958 (I–II), 564 (III–IV), **143 (V–VI)**, 85 unknown.

## 2.2 What these numbers change

1. **859 MILK10k lesions are also in ISIC 2019**, including half the melanomas (220 of 436). They must leave the H1 test.
2. **The merged label problem is solved.** The archive's `diagnosis_3` field separates actinic keratosis (123 lesions) from early SCC (180 lesions).
3. **Calibration is smaller than it looks.** 15% of confirmed ISIC lesions is about 441 cancers: 251 melanoma, 153 BCC and only **37 SCC**. SCC is the weak link in the H2 repair.
4. **The cancer mix differs sharply.** Melanoma is about 57% of confirmed ISIC cancers, 7% of usable MILK10k and 5% of PAD-UFES-20.

## 2.3 Will the tests work?

Simulated with invented scores and the real counts above, 500–600 runs each. These show how the tests behave, not how the models will perform.

| Check | Result | What we do |
|---|---|---|
| H1 when nothing changed | Wrongly says "broken" 1.5–3.0% of the time | Acceptable |
| H1 when only the cancer mix changed | Says "broken" up to 26% of the time | Blame the camera only if the paired control agrees |
| Camera rule (both tests must agree), mix change only | Wrongly blames the camera in 0.4% of runs | Use it as written in Task 6 |
| H1 power, 3,292 cancers | 64% at a true 6% miss rate, over 99% at 7% | Enough |
| Melanoma alone, 216 cancers | 37% at 8%, 75% at 10% | Report with its interval; don't promise a verdict |
| H2 repair, two-sided ±1 point check | Passes **0%** of the time even when the repair is perfect | Don't rely on it |
| H2 repair, "no more than 1 point too high" | Passes 95–98% when the repair works, even at the strictest Holm level | Use this, beside the referral rate |
| Cost of the repair | Harmless lesions referred rose from about 40% to 55–71% | Always report referrals with misses |

## 2.4 Cluster

- `module load python` gives Python 3.13.5 and PyTorch 2.13.0 (CUDA 13.0). **Only torch and numpy are present**: torchvision, timm, scikit-learn, SciPy, pandas, Pillow and pytest must be installed in your own environment.
- GPU request: `--account=general --partition=rtx --gres=gpu:2g.48gb:1`. The 24 GB option in the cluster guide is not offered by any node.
- `/home`: about 10 GB and 54,000 files left. `/scratch`: plenty of space, wiped without warning.

## 2.5 Licences

| Item | Licence | Consequence |
|---|---|---|
| ISIC 2019 | Mostly CC-BY-NC, some CC-0 | Non-commercial; attribute |
| MILK10k | CC-BY-NC | Same |
| DINOv2 ViT-B/14 | Apache 2.0 | Used in the web app |
| PanDerm-Base | CC-BY-NC-ND 4.0, academic research only | Never in the app; don't share modified weights |
| DDI, MIDAS | Read the agreement you sign | Assume nothing derived may be shared |

---

# 3. How we model cancer

## 3.1 The three cancers

| | Melanoma (MEL) | Basal cell carcinoma (BCC) | Squamous cell carcinoma (SCC) |
|---|---|---|---|
| Starts in | Pigment cells | Deep skin cells | Surface skin cells |
| Danger | Highest; can spread early | Rarely spreads; damages locally | Can spread, less often than melanoma |
| Often looks like | Uneven dark patch, several colours | Pearly or pink bump, visible vessels, ulcer | Scaly, crusted or ulcerated patch |
| Typical lookalike | Mole, seborrheic keratosis | Harmless bump, scar | Actinic keratosis, eczema |
| On darker skin | Often on palms, soles and nails | Often pigmented, so mistaken for melanoma | Often in scars or unexposed skin |

This is background for reading errors, not diagnostic guidance. A dermatologist should check it before it appears in the paper.

**Why types matter:** a threshold has one miss rate per type. The overall miss rate is the average of those, weighted by how common each type is. Change the mix and the overall rate moves, even if the model behaves identically. That is H2.

## 3.2 What the model predicts

Two outputs from the same frozen features:

1. **Cancer score**, 0 to 1. The only number the threshold uses.
2. **Eight-class probabilities** (MEL, BCC, SCC, actinic keratosis, nevus, benign keratosis, dermatofibroma, vascular). Used to estimate a new clinic's cancer mix and to read errors, never to decide.

## 3.3 Label map

`y = 1` cancer, `y = 0` not cancer. Unknown labels raise an error; nothing is dropped silently.

| Dataset | MEL | BCC | SCC | Actinic keratosis | Excluded |
|---|---|---|---|---|---|
| ISIC 2019, MILK10k (`diagnosis_3`) | `Melanoma, NOS`, `Melanoma in situ`, `Melanoma Invasive` | `Basal cell carcinoma` | `Squamous cell carcinoma…` (all forms), `Keratoacanthoma` | `Solar or actinic keratosis` | Collision lesions, melanoma metastasis, atypical melanocytic neoplasm **[my call]** |
| PAD-UFES-20 | MEL | BCC | SCC (already includes Bowen's) | ACK | none |
| Fitzpatrick17k | melanoma, malignant melanoma, lentigo maligna, superficial spreading melanoma ssm | basal cell carcinoma, …morpheiform, solid cystic… | squamous cell carcinoma | actinic keratosis | mycosis fungoides, kaposi sarcoma |
| DDI, MIDAS | Map by name on arrival; send every new name to review | | | | Other cancers |

Actinic keratosis is a training negative only. It is left out of calibration and testing, then added back as cancer in a sensitivity check (Task 20).

**Biopsy rule [my call]:** training may use any label. Calibration and testing use biopsy-confirmed cancers only. Fitzpatrick17k labels are not biopsy-confirmed, so its results are labelled descriptive.

## 3.4 The guarantee

- Refer if `score ≥ λ`. A **miss** is a cancer with `score < λ`.
- β = 0.05, δ = 0.10. With `n` calibration cancers, let `r` be the largest number with `P(Binomial(n, β) ≤ r) ≤ δ`. Then λ is the `(r+1)`-th smallest cancer score.
- Below **45** cancers no such `r` exists, so everyone is referred. With 441 cancers, `r` = 15.
- The promise covers people like the calibration data. Every output must name that population.

## 3.5 Splitting the excess (H2)

```
MR(target) − 5%  =  mix  +  appearance  +  source slack
mix          = Σ (target share − source share) × average of the two miss rates
appearance   = Σ average of the two shares × (target miss rate − source miss rate)
source slack = MR(source) − 5%      (usually negative)
```

**The repair:** replace the source mix with the target mix and find the highest λ whose *worst-case* miss rate, using a Clopper–Pearson upper bound per type at δ/3, stays within 5%. With the true mix it carries a guarantee. With an estimated mix it does not, and is always labelled "plug-in, no guarantee".

---

# 4. Deep learning you need to understand

Each idea is here because a task uses it. If you can answer the question, move on.

| Idea | In plain words | Used in | Check yourself |
|---|---|---|---|
| **Hand-made features** | Measure colour, border and texture with ordinary code, then fit a simple classifier | Task 12 | Why might this fail on a new camera? |
| **CNN** (EfficientNet-B3) | Small filters slide over the image; early layers find edges, later ones find patterns | Tasks 10, 13 | Why does a filter work anywhere in the image? |
| **Vision transformer** (DINOv2, PanDerm) | Cuts the image into patches and lets each patch look at all the others | Task 10 | How many 14-pixel patches are in a 224-pixel image? (256) |
| **Self-supervised training** | Learning from images without labels, so training can use millions of them | Task 10 | Why does what it saw matter for H3? |
| **Frozen features + linear head** | Keep the big model fixed and train only a small classifier on its output | Task 12 | Why is this safer with few cancers? |
| **Fine-tuning** | Also update the big model, gently | Task 13 | Why a smaller learning rate for the old layers? |
| **Overfitting** | Memorising training photos | Tasks 12, 13 | Which curve shows it first? |
| **Class imbalance** | Far more harmless lesions than cancers | Tasks 12, 13 | Why is 90% accuracy useless here? |
| **AUROC** | Chance that a random cancer scores above a random harmless lesion | Task 12 | Why can AUROC be high while 8% of cancers are missed? |
| **Calibration set** | Data kept aside only to set the threshold | Tasks 4, 9 | Why not reuse training data? |
| **Shift** | New data differs from old: camera, people or cancer mix | Tasks 16, 17 | Which kind does each hypothesis test? |
| **Saliency maps** | Pictures of where a model looked | Task 14 | Why is a map not proof of reasoning? |

**The ladder.** Build in this order and stop if a rung is broken:

1. Hand-made features + logistic regression. If this scores about the same as the deep models, suspect a data problem.
2. EfficientNet-B3, frozen.
3. DINOv2, frozen (the main model).
4. PanDerm, frozen.
5. EfficientNet-B3, fine-tuned.

Only rungs 2–5 are in the brief. Rung 1 is a cheap sanity check **[my call]** and takes no part in H3.

---

# 5. System design

## 5.1 Stack

| Job | Tool | Why |
|---|---|---|
| Models | PyTorch, timm, DINOv2 hub, PanDerm repository | Official sources |
| Heads, baselines | scikit-learn | Simple and deterministic |
| Statistics | SciPy, NumPy | Exact binomial and beta functions |
| Tables | pandas + Parquet | One file per dataset and model, not one per image |
| Checked settings and records | Pydantic + YAML | Bad values fail before a job starts |
| Paper figures | matplotlib, one shared style file | Same look everywhere |
| App | FastAPI + Gradio, CPU | Required by the brief |
| Tests | pytest | Runs on the Mac and in CI |
| Jobs | Slurm | Required by the cluster |

Deliberately absent: a database, MLflow, Docker, Hydra, an LLM in the decision path. Add one only when a task cannot be finished without it.

## 5.2 Where data lives

| What | Where | Kept? |
|---|---|---|
| Image archives, one tar per dataset | cluster `/scratch/$USER/triage/` | Re-downloadable; checksums are in the repository |
| Features and scores (Parquet) | cluster `/home`, copied to the Mac | Yes |
| Splits, label tables, checksums, results | repository `registry/` | Yes, in git. **Never DDI- or MIDAS-derived rows** |
| DDI, MIDAS and anything derived | cluster only, folder mode 700 | Never in git |

## 5.3 Records passed between stages

```python
class Lesion(BaseModel):          # one row per image, after Task 8
    image_id: str; lesion_id: str; patient_id: str | None
    dataset: str; device: Literal["dermoscopy", "clinical"]
    y: int | None; subtype: Literal["MEL", "BCC", "SCC", "AK", "NONE"]
    confirmed: bool               # biopsy-confirmed
    usable_for: Literal["all", "train_only", "excluded"]; exclude_reason: str | None
    tone_scale: Literal["fitzpatrick", "milk"] | None; tone_value: int | None
    tone_group: str | None        # e.g. "F:V-VI" or "M:0-1"; scales never mix

class CalibrationArtifact(BaseModel):
    model_id: str; pipeline_hash: str      # checkpoint + crop + transform + head
    population: str; group: str | None
    beta: float; delta: float; n_pos: int; tolerated: int
    threshold: float | None                # None means refer everyone
    rule: Literal["order_statistic", "reweighted", "plug_in", "refer_all"]
    split_hash: str; created: str

class Decision(BaseModel):
    state: Literal["REFER", "REFER_ALL", "MONITOR", "RETAKE", "OUT_OF_SCOPE", "ABSTAIN"]
    score: float | None; reasons: list[str]; artifact: CalibrationArtifact | None
```

## 5.4 Decision order

1. Can't read the file, too small, blurred or badly exposed → `RETAKE`
2. Not a skin lesion → `OUT_OF_SCOPE`
3. Score is not a finite number in 0–1, or `pipeline_hash` doesn't match → `ABSTAIN`
4. Group has fewer than 45 calibration cancers → `REFER_ALL`
5. Group unknown → use the **lowest** group threshold; if any group is refer-everyone, `REFER_ALL`
6. `score ≥ λ` → `REFER`, otherwise `MONITOR`

`MONITOR` is reachable only through step 6. Any error on the way stops earlier.

## 5.5 Repository

Create it at `~/skin-triage` **[my call]**, because the current folder's name ends in a space and that breaks many tools.

```
~/skin-triage/
├── plan.md  CLAUDE.md  README.md  pyproject.toml  Makefile
├── .claude/agents/      stats-reviewer.md  leakage-auditor.md  safety-reviewer.md
├── .claude/skills/      next-task/SKILL.md
├── configs/             study.yaml  datasets.yaml  models.yaml  gate.yaml
├── env/                 setup_mac.sh  setup_cluster.sh
├── registry/            prereg.md  decisions/  data_cards/  checksums/  splits/  results/
├── src/triage/
│   ├── records.py  config.py
│   ├── guarantee/       threshold.py  reweight.py  mix.py  decide.py
│   ├── stats/           intervals.py  decompose.py  inference.py
│   ├── data/            download.py  labels.py  dedupe.py  splits.py
│   ├── scoring/         gate.py  crop.py  features.py  heads.py  classic.py  finetune.py
│   ├── figures/         style.py  plots.py  explain.py
│   ├── study/           lock.py  h1.py  h2.py  h3.py  costs.py  fairness.py  sensitivity.py
│   └── app/             api.py  ui.py  audit.py
├── slurm/               smoke.sh  features.sh  finetune.sh
├── tests/               mirrors src/triage
└── reports/             figures/  tables/  model_card.md  paper/
```

## 5.6 Commands

| Command | Does |
|---|---|
| `make test` | All fast tests. Must pass before every commit |
| `make test-slow` | Simulations |
| `make test-real` | Checks on real data files (cluster) |
| `make figures` | Redraws every figure from `registry/results/` |
| `make study` | Reruns H1–H3 from saved scores. Refuses without the registration tag |
| `make app` | Starts the web app on the CPU |

---

# 6. Rules for every task

## 6.1 Global constraints

- β = 0.05, δ = 0.10, `n_min` = 45. Refer if score ≥ λ.
- Unknown skin-tone group → lowest group threshold.
- One image per lesion in calibration and testing: the image whose `sha256(image_id)` is smallest. Miss rates are per lesion.
- ISIC 2019: 70% train, 15% calibration, 15% test, by lesion. Target splits repeat over 200 draws. Five seeds per head.
- Every changed model, crop, transform or head needs a new calibration artifact.
- Model and setting choices use ISIC `train` only. Never `calib`, `test` or any target dataset.
- **DDI is test only**: no training, calibration, tuning, agents, or derived files in git.
- MILK10k tone (0 = very dark, 5 = very light) and Fitzpatrick (I = lightest, VI = darkest) run in opposite directions. Never merge them.
- Every miss rate is printed with its referral rate, number of cancers and interval.
- No raw images in git. No personal paths in code. No numbers typed into the paper by hand.

## 6.2 The work cycle

- [ ] Write the listed tests → [ ] run them and see them fail → [ ] write the code → [ ] run them and see them pass → [ ] `make test` → [ ] commit as `task N: …` → [ ] get the review in the task's **Review** line.

A task is finished only when its tests pass **and** its review is recorded in `registry/decisions/review-NN.md`. Whoever wrote the code cannot approve it.

## 6.3 Review focus

Six ways this project could quietly go wrong. Each has a test.

1. **The scope check rejects phone photos.** Trained only on dermoscopy, it would treat every clinical photo as "not a lesion" and empty H1's test set (T11.5).
2. **The same lesion in ISIC and MILK10k** (T9.2).
3. **Seeds that do nothing.** Logistic regression gives the same answer for every seed, so five seeds would show false certainty (T12.3).
4. **A threshold used with the wrong model** (T4.9).
5. **Blaming the camera for a cancer-mix effect** (T16.4).
6. **A group with too few cancers shown as safe** (T4.4, T19.2).

---

# 7. Figures

## 7.1 House style

- One measure per axis. Miss rate and referral rate go in two panels, never on two y-axes.
- Model colours are fixed everywhere: DINOv2 `#257de0`, PanDerm `#f47230`, EfficientNet-B3 `#00b894`. Anything else is grey.
- Dermoscopy and clinical are two shades of one blue: `#84b9f3` and `#1757ac`. Cancer types are separated by panel or row, not colour.
- Positive and negative parts use red `#ec4647` and blue `#257de0`, with the sign printed.
- The 5% promise is always the same dashed grey line, labelled "promised 5%".
- Every point has an interval, and every group shows its number of cancers. Text is dark grey, never the series colour.
- Saved as PDF for the paper and PNG at 300 dpi. The title states the finding, and the caption names the data.

## 7.2 The list

| ID | Figure | Form | Question it answers | Task |
|---|---|---|---|---|
| F1 | Who is in the study | Flow of counts, with every exclusion | What was left out, and why? | 9 |
| F2 | Cancer mix by dataset | Bars per type, one panel per dataset | How different are the populations? | 9 |
| F3 | The trade-off | Miss rate and referral rate against threshold, two stacked panels | What does a safer threshold cost? | 14 |
| F4 | Is the promise kept at home? | Histogram of miss rate over repeated calibrations, 5% line | Does the method work before any shift? | 14 |
| F5 | **H1** | Dumbbell: dermoscopy to clinical, one row per model and cancer type | Does changing the camera break it? | 16 |
| F6 | **H2** | Waterfall: 5% → slack → mix → appearance → observed | What caused the change? | 17 |
| F7 | The repair | Before and after, miss and referral panels | What does the fix cost? | 17 |
| F8 | **H3** | Differences with intervals against a zero line | Which model holds up best? | 18 |
| F9 | Label budget | Lines against number of local cancers, two panels | How many labels does a new clinic need? | 19 |
| F10 | Skin tone | Dots with intervals per group; "refer everyone" rows shown | For whom can we promise anything? | 19 |
| F11 | Score reliability | Predicted against observed, one panel per dataset | Can the score be read as a probability? | 14 |
| F12 | Missed cancers | Contact sheet with heat maps, grouped by type | What do the misses look like? | 14 |
| F13 | Feature map | UMAP coloured by camera | Does the model see camera first? Descriptive only | 14 |

F12 uses ISIC and MILK10k images only, with attribution. DDI and MIDAS images never leave the cluster.

## 7.3 The app screen

```
┌─────────────────────────────────────────────────────────────────┐
│ RESEARCH PROTOTYPE. Not for medical use.                        │
├──────────────────────────┬──────────────────────────────────────┤
│  [ photo ]               │  ▲ REFER to a dermatologist          │
│                          │  Score 0.41, threshold 0.07          │
│  Camera     [clinical ▾] │                                      │
│  Skin tone  [unknown  ▾] │  The promise behind this             │
│                          │  Misses at most 5% of cancers, with  │
│  [ Check photo ]         │  90% confidence, for: ISIC 2019      │
│                          │  dermoscopy (441 cancers)            │
│                          │  ⚠ Your photo is clinical. This      │
│                          │    promise was not made for it.      │
│                          │  Measured on clinical photos:        │
│                          │  missed __% (__ to __), from H1      │
└──────────────────────────┴──────────────────────────────────────┘
```

`MONITOR` reads: "Below the referral threshold. This does not rule out cancer. If you are worried, see a doctor." States use an icon and words, never colour alone.

---

# 8. Agents and skills

## 8.1 Two different kinds of agent

| | Build agents | Research agents (Phase 7, optional) |
|---|---|---|
| Job | Write and review code | Look for patterns in missed cancers |
| Run by | Claude Code, from this plan | A Python script using the Claude API |
| Can see | The repository and toy data | Summary numbers from half of one table |
| Can't touch | DDI, MIDAS, locked results | Images, the other half, thresholds |

## 8.2 Skills to use, by moment

| Moment | Skill |
|---|---|
| Building tasks in order | `superpowers:subagent-driven-development` |
| Writing any code | `superpowers:test-driven-development` |
| A test fails and the cause isn't obvious | `superpowers:systematic-debugging` |
| Before saying "done" | `superpowers:verification-before-completion` |
| End of a phase | `/code-review`, then `superpowers:requesting-code-review` |
| Any figure | `dataviz` |
| Phase 7 code | `claude-api` |
| The paper | `anthropic-skills:docx` or LaTeX by hand |

## 8.3 Reviewer agents

Task 2 creates these in `.claude/agents/`. All three are read-only (`tools: Read, Grep, Glob, Bash`).

```markdown
---
name: stats-reviewer
description: Reviews thresholds, bounds, bootstraps and hypothesis tests against plan.md Parts 3 and 6.
tools: Read, Grep, Glob, Bash
---
Recompute every formula yourself with a short independent script; do not reuse the project's functions.
Check: score >= threshold refers; off-by-one in the order statistic; lesions, not images, as the unit;
calibration resampled inside the bootstrap; the wording never turns "not shown" into "safe".
Report each problem with file:line and a failing example. If you find none, list what you recomputed.
```

```markdown
---
name: leakage-auditor
description: Reviews data, split, feature and head code for leaks between training, calibration and test.
tools: Read, Grep, Glob, Bash
---
Try to prove a leak. Check lesion, patient, duplicate and cross-dataset links; anything fitted on
calib, test or target rows (scalers, cut-offs, settings count); any DDI or MIDAS row outside its folder;
any file committed to git that derives from them. Report the path the leaked row takes.
```

```markdown
---
name: safety-reviewer
description: Reviews decision, gate and app code for any route that wrongly returns MONITOR.
tools: Read, Grep, Glob, Bash
---
Try to reach MONITOR with a corrupt image, NaN score, missing or mismatched artifact, unknown group,
group under 45 cancers, or an exception at each step. Check on-screen wording for false reassurance.
Report the exact input for each route you find.
```

## 8.4 CLAUDE.md for the repository

```markdown
Read plan.md before doing anything. The project brief outranks plan.md; plan.md outranks chat.
- Work on one task at a time, in order, using plan.md section 6.2.
- Build only your task. New ideas go in registry/decisions/ideas.md.
- Never change a label, split, threshold, hypothesis or registered test without a dated file in
  registry/decisions/ naming the person who approved it.
- Never open target results before the `prereg-v1` tag exists. DDI is test only.
- If plan.md is wrong or unclear, stop and say so. Do not guess.
- Report test output as it is. A failing test is never "mostly passing".
```

## 8.5 The `next-task` skill

```markdown
---
name: next-task
description: Find and start the next unfinished task in plan.md.
---
1. Read plan.md section 0.3 and list registry/decisions/review-*.md.
2. The next task is the lowest number without a review file whose "Needs" are met.
3. If it needs a person (access, approval, supervisor), say exactly what and stop.
4. Otherwise read Part 6 and that task only, then follow section 6.2.
5. Finish by calling the reviewer named in its Review line.
```

---

# 9. Build phases and tasks

## Phase 0. Set-up

### Task 1: Access, people and the draft protocol

Work only a person can do. Start it first, because others control the timing.

- [ ] Register for MIDAS and for DDI. Save the date, contact and signed terms.
- [ ] Get the corrected Fitzpatrick17k ("Fitzpatrick17k-C", 11,394 images) from `derm.cs.sfu.ca/critique`. Many original image links are broken, so also request the images from the authors.
- [ ] Download PanDerm-Base from the link in its GitHub page and read its licence.
- [ ] Name two reviewers: one for statistics, one for data and code. One may be the supervisor.
- [ ] Take Part 12 to the supervisor.
- [ ] Write `registry/prereg.md` marked **DRAFT**, with H1–H3 word for word.

**Done when:** each dataset has a status of `have`, `requested` or `refused`, and two reviewers are named.
**Review (R1):** supervisor. Do the hypotheses match the brief exactly?

### Task 2: Repository

**Files:** `pyproject.toml`, `Makefile`, `CLAUDE.md`, `.claude/`, `configs/study.yaml`, `src/triage/{config,records}.py`, `.github/workflows/ci.yml`, `tests/test_config.py`, `tests/test_records.py`

**Produces:** `load_study() -> Study` with `beta, delta, n_min, seeds, n_draws, split`; the records in 5.3.

- [ ] Copy this file to `~/skin-triage/plan.md`. From then on, that copy is the master.

**Tests:**
- **T2.1** `beta == 0.05`, `delta == 0.10`, `n_min == 45`, `len(seeds) == 5`, `n_draws == 200`, `split == (0.70, 0.15, 0.15)`
- **T2.2** a config with `beta = 1.2` or an unknown key raises `ValidationError`
- **T2.3** every `Decision` state survives JSON and back
- **T2.4** CI fails if a tracked file is an image, is larger than 5 MB, or has `ddi` or `midas` in its path under `registry/` (data cards and checksums excepted)

**Done when:** a fresh clone passes `make test` in CI.
**Review (R2):** `/code-review`. Can an image or a DDI file reach git?

### Task 3: Cluster environment

**Files:** `env/setup_cluster.sh`, `slurm/smoke.sh`, `registry/decisions/cluster.md`

```bash
module load python
python3 -m venv --system-site-packages ~/envs/triage
source ~/envs/triage/bin/activate
pip install scipy scikit-learn pandas pyarrow pillow opencv-python-headless matplotlib pydantic pyyaml pytest
pip install --no-deps timm torchvision huggingface_hub safetensors
```

`--no-deps` stops timm and torchvision from replacing the cluster's PyTorch. Pin torchvision to the version its own compatibility table lists for PyTorch 2.13, and add any small missing package by name.

**Tests** (inside a one-minute GPU job):
- **T3.1** `torch.cuda.is_available()` is `True`
- **T3.2** `torch.__file__` starts with `/opt/ohpc/`, so the cluster's PyTorch survived
- **T3.3** a timm EfficientNet-B3 runs forward and backward on random input
- **T3.4** the environment uses fewer than 30,000 files; otherwise move it to `/scratch` and keep the script

**Done when:** the job log is saved, with the node, GPU and time limit.
**Review (R3):** data and code reviewer. Does the script rebuild the environment from nothing?

---

## Phase 1. Guarantee core

Uses invented numbers only, so it can start the same day as Task 2.

### Task 4: Threshold and decision

**Files:** `src/triage/guarantee/{threshold,decide}.py`, `tests/guarantee/test_threshold.py`, `tests/guarantee/test_decide.py`

**Produces:**
- `tolerated_misses(n: int, beta=0.05, delta=0.10) -> int`, where −1 means refer everyone
- `fit_threshold(pos_scores: ndarray, beta=0.05, delta=0.10) -> float`, where `-inf` means refer everyone. NaN raises `ValueError`
- `cp_upper(misses: int, n: int, alpha: float) -> float`
- `group_threshold(group: str | None, thresholds: dict[str, float]) -> float`
- `decide(gate: str, score: float | None, group: str | None, artifacts: dict[str, CalibrationArtifact], pipeline_hash: str) -> Decision`, in the order of 5.4

```python
# tests/guarantee/test_threshold.py
import math
import numpy as np
import pytest
from triage.guarantee.threshold import tolerated_misses, fit_threshold, cp_upper, group_threshold

def test_T4_1_tolerated_misses():
    assert [tolerated_misses(n) for n in (0, 44, 45, 76, 77, 143, 441)] == [-1, -1, 0, 0, 1, 3, 15]

def test_T4_2_right_order_statistic():
    assert fit_threshold(np.arange(1, 46) / 100) == 0.01
    assert fit_threshold(np.arange(1, 101) / 1000) == 0.002

def test_T4_3_other_targets_need_other_counts():
    assert tolerated_misses(113, beta=0.02) == -1 and tolerated_misses(114, beta=0.02) == 0
    assert tolerated_misses(21, beta=0.10) == -1 and tolerated_misses(22, beta=0.10) == 0

def test_T4_4_too_few_cancers_refers_everyone():
    assert fit_threshold(np.array([])) == -math.inf
    assert fit_threshold(np.arange(44) / 100) == -math.inf

def test_T4_5_bad_scores_are_refused():
    with pytest.raises(ValueError):
        fit_threshold(np.array([0.1, np.nan] * 50))

def test_T4_6_upper_bound():
    assert cp_upper(0, 45, 0.10) == pytest.approx(0.04988, abs=1e-5)
    assert cp_upper(1, 100, 0.10) == pytest.approx(0.03834, abs=1e-5)
    assert cp_upper(3, 3, 0.10) == 1.0 and cp_upper(0, 0, 0.10) == 1.0

def test_T4_7_unknown_group_uses_lowest():
    assert group_threshold(None, {"F:I-II": 0.30, "F:V-VI": 0.20}) == 0.20
    assert group_threshold(None, {"F:I-II": 0.30, "F:V-VI": -math.inf}) == -math.inf
```

In `test_decide.py`:
- **T4.8** a score equal to the threshold gives `REFER`
- **T4.9** a different `pipeline_hash` gives `ABSTAIN`, as does a score of NaN, −0.1 or 1.1
- **T4.10** raising the score never turns `REFER` into `MONITOR` (1,000 random pairs)
- **T4.11** for every combination of gate result, score, group and artifact in a generated grid, `MONITOR` appears only when the gate passed, the hash matched, `n_pos ≥ 45` and `score < threshold`
- **T4.12** (slow) over 20,000 simulated calibration sets with no shift, the share with a true miss rate above 5% is at most 10% plus 1.96 standard errors

**Done when:** all pass, including T4.12.
**Review (R4):** `stats-reviewer` and the statistics reviewer. Derive the threshold on paper for n = 77. This is the most important review in the project.

### Task 5: Mix repair and mix estimate

**Files:** `src/triage/guarantee/{reweight,mix}.py`, `tests/guarantee/test_reweight.py`

**Produces:**
- `fit_reweighted(pos_by_type: dict[str, ndarray], target_mix: dict[str, float], beta=0.05, delta=0.10) -> float`
- `estimate_mix_em(source_probs, target_probs, source_mix, max_iter=1000, tol=1e-6) -> ndarray`

**Algorithm for `fit_reweighted`:** walk a fixed grid from low to high, `sigmoid(linspace(-12, 12, 2401))`. At each λ compute `Σ target_mix[s] × cp_upper(misses_s, n_s, delta / number_of_types)`. Keep the last λ whose total is at most β, and stop at the first failure. The grid is even in log-odds because many cancer scores sit close to 0 or 1.

`estimate_mix_em` works over all eight classes from unlabelled images, then rescales the three cancers to sum to 1.

```python
# tests/guarantee/test_reweight.py
import math
import numpy as np
from triage.guarantee.reweight import fit_reweighted

MIX = {"MEL": 0.05, "BCC": 0.77, "SCC": 0.18}

def _scores(mel, bcc, scc):
    return {"MEL": np.full(mel, 0.5), "BCC": np.full(bcc, 0.5), "SCC": np.full(scc, 0.5)}

def test_T5_1_real_sized_calibration_set_works():
    assert fit_reweighted(_scores(251, 153, 37), MIX) == 0.5

def test_T5_2_too_few_of_one_type_refers_everyone():
    assert fit_reweighted(_scores(251, 153, 10), MIX) == -math.inf
    assert fit_reweighted(_scores(251, 153, 0), MIX) == -math.inf
```

- **T5.3** `estimate_mix_em` recovers a known shifted mix within 0.03 per class on synthetic calibrated probabilities
- **T5.4** a mix that doesn't sum to 1, or a type missing from the scores, raises `ValueError`
- **T5.5** (slow) with no appearance change, the repaired threshold's true miss rate on the target mix exceeds 5% in at most 10% of 2,000 runs
- **T5.6** an artifact built from an estimated mix has `rule == "plug_in"`

**Done when:** all pass.
**Review (R5):** `stats-reviewer`. Is the grid chosen without looking at the data?

### Task 6: Statistics

**Files:** `src/triage/stats/{intervals,decompose,inference}.py`, `tests/stats/`

**Produces:**
- `wilson(misses, n) -> (low, high)`
- `binom_p(misses, n, beta=0.05) -> float` (one-sided exact)
- `decompose(mix_s, mix_t, mr_s, mr_t, beta=0.05) -> dict` with `mix, appearance, source_slack, excess`
- `standardise(mr_by_type, mix) -> float`
- `bootstrap(calib, target, stat, cluster="lesion_id", n_boot=2000, seed=0) -> ndarray`. Each round resamples calibration lesions, refits the threshold, resamples target lesions, then calls `stat`
- `two_sided_p(samples) -> float`, `holm(p: dict) -> dict`
- `one_sided_p(samples) -> float`, the p-value for "greater than zero": `(1 + count(samples <= 0)) / (n + 1)`
- `noninf_p(samples, margin=0.01) -> float`, the p-value for "below the margin": `(1 + count(samples >= margin)) / (n + 1)`
- `h2_p(p_mix, p_repair) -> float`: the larger of the two, because H2 claims both
- `h2_verdict(p_holm, mix_low, mix_high) -> "supported" | "mix_made_safer" | "repair_not_shown" | "not_shown"`. Supported if `p_holm < 0.05`; otherwise `mix_made_safer` if the whole mix interval is below zero, `repair_not_shown` if it is all above zero, else `not_shown`
- `h1_verdict(p_holm, paired_low) -> "breaks_camera" | "breaks_cause_unclear" | "not_shown"`

```python
# tests/stats/test_stats.py
import numpy as np
import pytest
from triage.stats.intervals import wilson, binom_p
from triage.stats.decompose import decompose, standardise
from triage.stats.inference import holm, one_sided_p, noninf_p, h2_p, h2_verdict, h1_verdict

def test_T6_1_wilson():
    assert wilson(5, 48) == pytest.approx((0.045, 0.222), abs=1e-3)

def test_T6_2_binomial():
    assert binom_p(100, 1000) < 1e-9
    assert binom_p(50, 1000) == pytest.approx(0.520, abs=1e-3)
    assert binom_p(193, 3292) <= 0.05 / 3 < binom_p(192, 3292)

def test_T6_3_parts_add_up():
    d = decompose(dict(MEL=.5, BCC=.4, SCC=.1), dict(MEL=.1, BCC=.7, SCC=.2),
                  dict(MEL=.02, BCC=.04, SCC=.10), dict(MEL=.06, BCC=.10, SCC=.20))
    assert d["mix"] == pytest.approx(0.020)
    assert d["appearance"] == pytest.approx(0.060)
    assert d["source_slack"] == pytest.approx(-0.014)
    assert d["excess"] == pytest.approx(0.066)

def test_T6_4_mix_can_be_negative():
    mr = dict(MEL=.10, BCC=.02, SCC=.05)
    d = decompose(dict(MEL=.5, BCC=.4, SCC=.1), dict(MEL=.05, BCC=.78, SCC=.17), mr, mr)
    assert d["mix"] == pytest.approx(-0.0339) and d["appearance"] == pytest.approx(0)

def test_T6_5_holm():
    assert holm({"H1": .01, "H2": .04, "H3": .03}) == pytest.approx({"H1": .03, "H2": .06, "H3": .06})

def test_T6_6_repair_check_is_one_sided():
    assert noninf_p(np.linspace(-0.03, 0.005, 1001)) == pytest.approx(1 / 1002)
    assert noninf_p(np.linspace(-0.01, 0.02, 1001)) > 0.05
    assert one_sided_p(np.linspace(0.01, 0.03, 1001)) == pytest.approx(1 / 1002)

def test_T6_7_camera_blamed_only_with_both():
    assert h1_verdict(0.001, 0.01) == "breaks_camera"
    assert h1_verdict(0.001, -0.01) == "breaks_cause_unclear"
    assert h1_verdict(0.20, 0.01) == "not_shown"

def test_T6_8_standardise():
    assert standardise(dict(MEL=.1, BCC=.2, SCC=.3), dict(MEL=.5, BCC=.3, SCC=.2)) == pytest.approx(0.17)

def test_T6_9_h2_needs_both_parts():
    assert h2_p(0.001, 0.30) == 0.30 and h2_p(0.30, 0.001) == 0.30

def test_T6_10_negative_mix_never_supports_h2():
    p = h2_p(one_sided_p(np.linspace(-0.04, -0.01, 1001)), 0.001)
    assert p > 0.99 and h2_verdict(p, -0.04, -0.01) == "mix_made_safer"

def test_T6_11_h2_must_survive_holm():
    p = holm({"H1": 0.20, "H2": h2_p(0.001, 0.03), "H3": 0.40})["H2"]
    assert p == pytest.approx(0.09) and h2_verdict(p, 0.01, 0.04) == "repair_not_shown"
```

- **T6.12** duplicating every row of the target table leaves the bootstrap interval width unchanged within 5%, which proves it resamples lesions and not rows
- **T6.13** a type missing from one side of `decompose` raises `ValueError`; it is never treated as zero

**Done when:** all pass.
**Review (R6):** `stats-reviewer`. Does every bootstrap refit the threshold?

---

## Phase 2. Data

### Task 7: Download and data cards

**Files:** `src/triage/data/download.py`, `configs/datasets.yaml`, `registry/{checksums,data_cards}/`

**Produces:** `fetch(name, dest) -> Path`, one tar per dataset; `verify(name, path) -> None`, which raises `ChecksumError`.

Start with ISIC 2019, then MILK10k, PAD-UFES-20 and Fitzpatrick17k-C. Add MIDAS and DDI when access arrives. Take diagnosis fields for ISIC 2019 and MILK10k from the ISIC Archive API (collections 65 and 425), because the challenge files merge actinic keratosis with early SCC.

**Tests:** **T7.1** one changed byte raises `ChecksumError`. **T7.2** a second call with a valid file doesn't download again. **T7.3** a stopped download never leaves a file that passes `verify`.

**Done when:** each dataset has a card: version, licence, who may use it, whether it may go to an outside service, counts, known problems.
**Review (R7):** data reviewer. Does each card match the licence text?

### Task 8: Labels

**Files:** `src/triage/data/labels.py`, `tests/data/test_labels.py`

**Produces:** `harmonise(name: str, raw: DataFrame) -> DataFrame[Lesion]`, following 3.3.

**Tests:**
- **T8.1** Bowen's disease, SCC in situ and keratoacanthoma give `SCC`, `y = 1`
- **T8.2** actinic keratosis gives `AK`, `y = 0`, `usable_for = "train_only"`
- **T8.3** Fitzpatrick17k mycosis fungoides and kaposi sarcoma, collision lesions and melanoma metastasis give `excluded` with a reason
- **T8.4** an unseen label raises `UnknownLabel` and names it
- **T8.5** MILK10k tone 0 and Fitzpatrick I never share a `tone_group`
- **T8.6** (real) ISIC 2019 images: MEL 4,522, BCC 3,323, SCC 628, AK 867, NONE 15,988, excluded 3
- **T8.7** (real) MILK10k lesions: MEL 436, BCC 2,522, SCC 653, AK 123, NONE 1,476, excluded 30

**Done when:** a table of cancers by dataset, type, confirmation and skin tone is in `registry/decisions/counts.md`. DDI and MIDAS appear there as totals only.
**Review (R8):** a dermatologist or trained reader checks the label map, if one is available; otherwise the supervisor.

### Task 9: Duplicates, splits and leak checks

**Files:** `src/triage/data/{dedupe,splits}.py`, `tests/data/test_splits.py`, `registry/splits/`

**Produces:**
- `find_duplicates(df) -> DataFrame[image_id, cluster_id]`: perceptual hash within and across datasets, plus archive lesion IDs
- `make_source_split(df, seed) -> Series` (`train | calib | test`), stratified by type and confirmation
- `make_target_split(df, draw) -> Series` (`pool | test`)
- `assert_no_leakage(splits) -> None`, which raises `LeakageError`

Group by lesion for ISIC, MILK10k and MIDAS; by patient for PAD-UFES-20; by duplicate cluster for Fitzpatrick17k.

**Tests:**
- **T9.1** a lesion with three photos stays in one split
- **T9.2** (real) all 859 MILK10k lesions that share a lesion ID with ISIC 2019 leave the H1 test, leaving 3,292 confirmed cancers (216 MEL, 2,427 BCC, 649 SCC) before perceptual-hash matches are removed
- **T9.3** the same photo resaved as a smaller JPEG is found
- **T9.4** a planted leak of each kind (lesion, patient, duplicate, cross-dataset) raises `LeakageError`
- **T9.5** asking for DDI as anything but `test` raises `LeakageError`
- **T9.6** the same seed gives the same file hash on the Mac and the cluster

**Figures:** F1, F2.

**Done when (data gate):** T9.4 runs in CI on the real split files, and the calibration set's MEL, BCC and SCC counts are recorded. If SCC is below 30, raise D6 before continuing.
**Review (R9):** `leakage-auditor` and the data reviewer. After this, a split change needs a new version and a decision record.

---

## Phase 3. Scores

### Task 10: Features

**Files:** `src/triage/scoring/{crop,features}.py`, `configs/models.yaml`, `slurm/features.sh`

**Produces:** `centre_crop(image, frac=0.8)` **[my call]**; `extract(model, image_tar, out) -> Path`, Parquet with `image_id, pipeline_hash, f0…fN`.

| Model ID | Source | Feature |
|---|---|---|
| `dinov2_vitb14` | `torch.hub`, `facebookresearch/dinov2` | Class token joined to the mean patch token, 1,536 numbers **[my call]** |
| `panderm_base` | Official repository and checkpoint | The feature its own linear-probe script uses |
| `effnet_b3` | timm, ImageNet weights | Pooled final layer, 1,536 numbers |

Use each model's own published input size and normalisation. Run one Slurm job per dataset and model.

**Tests:** **T10.1** the same image gives the same features twice (tolerance 1e-5). **T10.2** batch order doesn't matter (1e-4). **T10.3** one row per input image, or a logged failure. **T10.4** a killed job resumes without duplicate rows. **T10.5** changing the crop changes `pipeline_hash`.

**Done when:** features exist for every available dataset and all three models.
**Review (R10):** data and code reviewer. Does PanDerm's loader report zero missing weights?

### Task 11: Quality gate

**Files:** `src/triage/scoring/gate.py`, `configs/gate.yaml`, `tests/scoring/test_gate.py`

**Produces:** `check(image_bytes) -> GateResult(status, reasons)` with `PASS | RETAKE | OUT_OF_SCOPE`.

- **Blur:** variance of the Laplacian after resizing the short side to 512.
- **Exposure:** share of pure black and pure white pixels.
- **Scope:** Mahalanobis distance on DINOv2 features to the **nearer** of two reference groups: ISIC `train` (dermoscopy) and the Fitzpatrick17k pool (clinical). With ISIC alone it would reject phone photos for being phone photos.
- Set all cut-offs so that 1% of each reference group fails **[my call]**. Use the same gate in calibration and testing.

**Tests:**
- **T11.1** a corrupt file, an empty file and a 20×20 image give `RETAKE` without raising
- **T11.2** a heavily blurred lesion gives `RETAKE`
- **T11.3** at least 95 of 100 everyday non-skin photos give `OUT_OF_SCOPE`
- **T11.4** an image claiming 100,000 × 100,000 pixels is refused before it is decoded
- **T11.5** (real) on ISIC `train`-linked MILK10k lesions, which are not in any test, at least 90% of clinical photos pass

**Done when:** the share rejected is reported by dataset, camera, skin tone and cancer type. If any group loses more than 10%, stop and fix the gate before scoring.
**Review (R11):** `safety-reviewer`.

### Task 12: Heads and the simple baseline

**Files:** `src/triage/scoring/{heads,classic}.py`, `tests/scoring/test_heads.py`

**Produces:** `fit_heads(features, labels, seeds) -> Heads`; `Heads.score(features) -> ndarray`; `Heads.class_probs(features) -> ndarray`; `out_of_fold(features, labels, folds=5) -> DataFrame`; `classic_features(image) -> ndarray`.

- Standardise using `train` only. Logistic regression with balanced class weights; choose `C` from `10^-4 … 10^1` by five-fold cross-validation grouped by lesion.
- **Seeds:** each of the five draws a fresh bootstrap sample of training lesions **[my call]**. Plain logistic regression would give five identical answers. The score is the mean of the five.
- **Simple baseline:** colour averages and spreads in two colour spaces, edge strength, lesion asymmetry, and local binary pattern texture. Same head.

**Tests:**
- **T12.1** scores lie in 0–1 and a rerun gives identical values
- **T12.2** fitting on any `calib`, `test` or target row raises `LeakageError`
- **T12.3** the five seeds give different scores for the same photo
- **T12.4** with shuffled labels, AUROC is between 0.45 and 0.55
- **T12.5** `out_of_fold` never scores a lesion with a head that saw it

**Done when:** ISIC `test` AUROC and AUPRC with 95% intervals are reported for every rung of the ladder. Scores for target datasets are saved but **not summarised** before Task 15.
**Review (R12):** `leakage-auditor`. If AUROC is above 0.98, look for a leak before celebrating.

### Task 13: Fine-tuned EfficientNet-B3

**Files:** `src/triage/scoring/finetune.py`, `slurm/finetune.sh`

| Setting | Value **[my call]** |
|---|---|
| Input | The size in the weights' own timm config |
| Optimiser | AdamW, weight decay 0.05 |
| Learning rate | 1e-3 head, 1e-4 backbone; 2 warm-up epochs, then cosine decay |
| Loss | Binary cross-entropy with class weights |
| Length | Up to 30 epochs; stop after 5 without a better validation AUROC |
| Validation | 10% of `train`, by lesion |
| Augmentation | Flips, rotation, small crop and scale, mild brightness and contrast. No hue change: colour is a diagnostic sign |
| Seeds | 5 |

**Tests:** **T13.1** the model can memorise 32 images (training loss below 0.05), which proves the training loop works. **T13.2** a resumed run matches an unbroken one within 1e-4. **T13.3** the checkpoint loads into the same `score()` interface as the frozen models.

**Done when:** training and validation curves are saved, and results are reported beside the frozen version.
**Review (R13):** code reviewer. Do the curves show overfitting, and was the right epoch kept?

### Task 14: Figure toolkit and looking inside the model

**Files:** `src/triage/figures/{style,plots,explain}.py`, `tests/figures/`

**Produces:** one function per figure in 7.2, each `(result: dict | DataFrame, out: Path) -> Path`; `grad_cam(model, image)` for EfficientNet; `attention_map(model, image)` for DINOv2. Build F3, F4, F11, F12 and F13 on ISIC now. Build F5–F10 against invented data, so they are ready before the results exist.

**Tests:**
- **T14.1** every figure function writes a non-empty PDF and PNG from its example input
- **T14.2** F6's bars sum to the observed miss rate within 1e-9
- **T14.3** a group with fewer than 45 cancers is drawn as "refer everyone", with no point
- **T14.4** missing intervals raise an error; a bare point is never drawn
- **T14.5** figures drawn from invented data carry the word "EXAMPLE"
- **T14.6** F12 refuses DDI and MIDAS images

**Done when:** a person has looked at every figure at printed size.
**Review (R14):** use the `dataviz` skill. Would each title still be true if the result went the other way?

---

## Gate: register the study

### Task 15: Direction, power and registration

**Files:** `registry/prereg.md`, `src/triage/study/lock.py`, `tests/study/test_lock.py`

Uses ISIC only, plus target *counts*. No target miss rate may be seen before the tag.

- [ ] **H2 direction.** Take out-of-fold miss rates per type on ISIC `train`, and combine them with the PAD-UFES-20 mix. Record whether the mix term is expected to be positive, negative or unclear.
- [ ] **H1 power.** Recompute 2.3 with the final counts and source miss rate.
- [ ] **H3 dataset.** The brief doesn't name one. Proposal: MILK10k clinical photos.
- [ ] **Decisions D1–D3** signed by the supervisor, with dates.
- [ ] Complete `registry/prereg.md`: data versions, exclusions, split hashes, label map, tests, margins, Holm family, sensitivity analyses, and what counts as a deviation.
- [ ] Remove DRAFT, tag `prereg-v1`, and upload it to a public registry such as OSF so the date can be checked.

**Tests:** **T15.1** `make study` refuses to run without the tag. **T15.2** it refuses if a split, label map or checkpoint hash differs from the registered one.

**Done when:** the tag exists. After it, every change is logged in `registry/decisions/deviations.md`.
**Review (R15):** supervisor and statistics reviewer. Could someone else run the tests from the registration alone?

---

## Phase 4. The study

Every script writes one JSON file to `registry/results/` with `estimate, low, high, p, n_pos, n_misses, referral_rate, notes`, and one figure. One row per lesion.

### Task 16: H1, the camera

**Files:** `src/triage/study/h1.py`, `tests/study/test_h1.py` · **Figure:** F5
**Uses:** `fit_threshold`, `binom_p`, `bootstrap`, `standardise`, `h1_verdict` · **Produces:** `run_h1(calib, target) -> H1Result`

| Part | What |
|---|---|
| **Main test** | DINOv2, ISIC threshold, MILK10k clinical photos: one-sided exact test of miss rate above 5% |
| **Paired control** | Same lesions, same threshold: clinical minus dermoscopy miss rate, bootstrap interval |
| **Mix check** | Clinical miss rate recomputed with ISIC's cancer mix |
| **Home check** | Miss rate on ISIC `test` |
| **Also** | Melanoma alone with its interval (co-primary safety endpoint), other models, referral rates |
| **Replication** | MIDAS, with the 15 cm and 30 cm photos reported separately, if it has at least 100 confirmed cancers **[my call]**; otherwise "too few to replicate" |
| **All targets** | One table of excess miss rate for every dataset and model: ISIC `test`, MILK10k both cameras, PAD-UFES-20, Fitzpatrick17k, MIDAS. DDI is added in Task 19 |

**Tests:** **T16.1** 1,000 cancers with 100 missed gives p < 0.001. **T16.2** 1,000 with 50 missed gives p > 0.05. **T16.3** two rows for one lesion and camera raise `ValueError`. **T16.4** data built with a mix change but no camera effect never returns `breaks_camera` in more than 5% of 500 runs. **T16.5** with cancer scores drawn from a normal distribution of spread 1, and clinical scores 0.5 lower, it returns `breaks_camera` in at least 90% of 500 runs.

**Done when:** the verdict uses a sentence from 1.4.
**Review (R16):** `stats-reviewer`. Are both photos of each lesion scored by the same pipeline?

### Task 17: H2, why it breaks

**Files:** `src/triage/study/h2.py`, `tests/study/test_h2.py` · **Figures:** F6, F7
**Uses:** `decompose`, `bootstrap`, `fit_reweighted`, `estimate_mix_em`, `one_sided_p`, `noninf_p`, `h2_p` · **Produces:** `run_h2(calib, source_test, target) -> H2Result`

| Part | What |
|---|---|
| **Part A, mix** | Is the mix term above zero? `one_sided_p` on the mix samples (D1) |
| **Part B, repair** | At the repaired threshold, is `MR(target) − 5% − appearance` less than 1 point above zero? `noninf_p` (D2). If the repair refers everyone, this p is 1 |
| **H2's p-value** | `h2_p(A, B)`, saved for the Holm step. The verdict comes from `h2_verdict` after Holm |
| **Also** | The mix term's two-sided p and 95% interval, the brief's two-sided TOST at ±1 point, all three parts, the plug-in repair, and referral rate before and after |

**Tests:** **T17.1** with the same miss rates and a different mix, `appearance` is within 0.01 of zero. **T17.2** with the same mix and higher miss rates, `mix` is within 0.01 of zero. **T17.3** a mix that lowers misses gives a negative number, not zero or an error. **T17.4** a repair that refers everyone is reported as `refer_all`, and H2's p-value is 1.

**Done when:** F6 adds up and F7 shows both misses and referrals.
**Review (R17):** `stats-reviewer` and the statistics reviewer.

### Task 18: H3, the models

**Files:** `src/triage/study/h3.py`, `tests/study/test_h3.py` · **Figure:** F8
**Produces:** `run_h3(calib_by_model, target_by_model) -> H3Result`

PanDerm against DINOv2, and PanDerm against EfficientNet-B3 (linear probe). Each model uses its own threshold and the same lesions. The bootstrap is paired. PanDerm must beat **both**, so H3's p-value is the larger of the two. Report the fine-tuned EfficientNet-B3 separately.

Two warnings go in `notes`: a model can miss less simply by referring more, so show referral rates; and PanDerm may have trained on images like the targets, so state any overlap that can't be ruled out.

**Tests:** **T18.1** PanDerm better than one model and equal to the other gives p > 0.05. **T18.2** models scored on different lesions raise `ValueError`. **T18.3** sharing one threshold between models raises `ValueError`.

- [ ] Then run `holm` on the saved p-values: H1 from Task 16, H2 from `h2_p` in Task 17, H3 from this task. Save it, then set the H1 and H2 verdicts.

**Done when:** F8, both comparisons and the Holm table are saved.
**Review (R18):** `stats-reviewer`.

### Task 19: Cost, skin tone and the dark-skin test

**Files:** `src/triage/study/{costs,fairness}.py`, `tests/study/test_costs.py` · **Figures:** F9, F10

**Produces:**
- `label_budget(pool, test, k_grid=(45, 60, 77, 100, 150, 200, 300, 400), draws=200) -> DataFrame[k, referral_rate, miss_rate, low, high]`
- `by_tone(df) -> DataFrame[group, n_pos, threshold, miss_rate, low, high, referral_rate]`

Fitzpatrick17k groups are I–II, III–IV and V–VI **[my call]**. V–VI has at most 143 cancers before cleaning, and half go to testing, so it may fall below 45. That is a finding, not a failure. DDI is scored once with thresholds fixed beforehand.

**Tests:** **T19.1** any `k < 45` gives 100% referral. **T19.2** a group with no cancers still appears, as "refer everyone". **T19.3** DDI as `pool` raises `LeakageError`. **T19.4** `k` above the pool size is skipped and logged.

**Done when:** we can finish the sentence "a new clinic needs about __ confirmed cancers to bring referrals down to __%".
**Review (R19):** `leakage-auditor`. Then a person reads every sentence about skin tone.

### Task 20: Sensitivity checks and freeze

**Files:** `src/triage/study/sensitivity.py`

Repeat H1–H3 with: actinic keratosis counted as cancer; β = 2% and 10%; cancers rejected by the gate counted as misses; unconfirmed cancers included; and the 859 overlapping lesions included, to show what the leak would have done.

**Tests:** **T20.1** β = 2% refers everyone below 114 cancers. **T20.2** no sensitivity run can overwrite a main result.

**Done when (study gate):** `make study && make figures` rebuilds every number and figure from saved scores, deviations are logged, and the tag `study-v1` exists.
**Review (R20):** the statistics reviewer reruns `make study` on their own machine and gets the same numbers.

---

## Phase 5. Delivery

### Task 21: API

**Files:** `src/triage/app/{api,audit}.py`, `tests/app/test_api.py`

**Produces:** `POST /triage` (image, optional `camera`, `tone_group`) returning `Decision` plus `measured {population, miss_rate, low, high}`. It calls the same `check`, `score` and `decide` functions as the study. DINOv2 on the CPU.

**Tests:** **T21.1** 50 saved photos get the same score from the API and the study (1e-4). **T21.2** a corrupt, empty or oversized upload gives `RETAKE`. **T21.3** a changed artifact gives `ABSTAIN`. **T21.4** an unknown tone uses the lowest threshold. **T21.5** each request writes one audit row (time, image hash, state, score, artifact, rule) and no image. **T21.6** an exception inside any step never returns `MONITOR`.

**Done when:** all six tests pass on a machine with no GPU.
**Review (R21):** `safety-reviewer`.

### Task 22: Web page

**Files:** `src/triage/app/ui.py`, `tests/app/test_ui.py`. Follow 7.3.

**Tests:** **T22.1** "Not for medical use" is visible in every state. **T22.2** all six states have their own words and icon. **T22.3** a clinical photo with a dermoscopy-based promise shows the warning. **T22.4** no screen contains "safe", "benign" or "no cancer". **T22.5** it works at phone width and by keyboard alone.

**Done when:** it is deployed on a CPU host the supervisor can open. Choose the host with them, because uploads may be real photos.
**Review (R22):** `safety-reviewer`, then someone outside the project uses it and says in their own words what `MONITOR` means.

### Task 23: Paper and model card

**Files:** `reports/paper/`, `reports/model_card.md`, `tests/test_paper_numbers.py`

- [ ] 8 pages for MICCAI UNSURE 2027: question, method, H1–H3, cost and skin tone, limits.
- [ ] Every number comes from `registry/results/` through a script. **T23.1** CI fails if a number in a results table has no source file.
- [ ] Related work includes Mehrtens et al. 2025 (these guarantees under shift) and Lu et al. 2021 (skin tone), and says exactly what is new here.
- [ ] Model card: intended use, data, limits, results by skin tone including groups that are too small, and licences.

**Done when:** the supervisor approves the draft and it fits the page limit.
**Review (R23):** supervisor. Does any sentence claim more than its interval?

### Task 24: Release

- [ ] Scan the full git history for images, DDI or MIDAS rows, keys and personal paths.
- [ ] Confirm that PanDerm weights are not included and that all attributions are present.
- [ ] Someone else clones the repository and runs `make test study figures` successfully.
- [ ] Make it public and tag `v1.0`. **Ask before this step; it can't be undone.**

**Done when:** the outside clone works and the supervisor has agreed to publish.
**Review (R24):** data reviewer.

---

## Phase 6. Diffusion (optional, needs D4)

### Task 25: One diffusion model as a fourth scorer

**Files:** `src/triage/scoring/diffusion.py`, `configs/diffusion.yaml`, `tests/scoring/test_diffusion.py`

Not new in itself: FEDD (2023) already used frozen diffusion features on skin lesions. The new part is whether the *promise* holds better.

- Model: OpenAI's 256×256 unconditional ImageNet diffusion model (2.2 GB), the kind FEDD used. Write your own code, because FEDD's has no licence.
- At most 12 settings: 4 layers × 3 noise levels **[my call]**, chosen on ISIC `train` by cross-validation. Publish all 12.
- Then a new head, a new threshold, and the same H1 and H3 tables, labelled exploratory. Compare first with EfficientNet-B3, since both learned from ImageNet.

**Tests:** **T25.1** a fixed noise seed gives identical features. **T25.2** changing the layer or noise level changes `pipeline_hash`. **T25.3** choosing settings with any non-`train` row raises `LeakageError`.
**Done when:** the result is written up, including if it loses.
**Review (R25):** `stats-reviewer`.

---

## Phase 7. Research agents (optional, needs D5)

Inspired by Claude Conjectures: one agent suggests, others attack, a person decides, and locked data has the last word.

### Task 26: Evidence table

**Files:** `src/triage/explore/evidence.py`, `tests/explore/test_evidence.py`

One row per lesion from ISIC `test`, MILK10k and PAD-UFES-20: random ID, dataset, camera, type, skin-tone group, age band, body site, gate measurements, model scores, and `missed` (DINOv2 at the ISIC threshold). Split in half by patient or lesion. Leave out DDI, MIDAS, and any dataset whose card forbids outside services.

**Tests:** **T26.1** no ISIC `train` or `calib` rows, and no DDI or MIDAS rows. **T26.2** no original IDs. **T26.3** the confirm half is stored where the agent process can't read it.
**Done when:** both halves are saved with their hashes.
**Review (R26):** `leakage-auditor`.

### Task 27: Simple scan first, then agents

**Files:** `src/triage/explore/{scan,agents}.py`, `tests/explore/test_agents.py`

- [ ] Run the plain version first: test every pair of columns and list the ten strongest patterns.
- [ ] Then the agents: explorer, critic, literature checker, reproducer. Claude API, Python SDK, `claude-opus-5-5`. The order is fixed in code and a `max_usd` limit stops the run.
- [ ] Their only tool is `query_misses(group, within)`, which returns counts and intervals from the discovery half and logs every call.

**Tests:** **T27.1** a planted pattern (25% against 8%, 80 cancers) is found. **T27.2** groups under 20 cancers return `too_small`. **T27.3** the run stops at `max_usd`. **T27.4** text inside a table cell is treated as data. **T27.5** the reproducer never sees the explorer's query.
**Done when:** both lists exist. **If the agents add nothing to the simple scan, say so and stop.**
**Review (R27):** a person reads every transcript of the first 10 runs.

### Task 28: Confirm once

**Files:** `src/triage/explore/confirm.py`, `tests/explore/test_confirm.py`

A person approves at most 10 patterns before the second half is opened. Each gets one Fisher exact test, Holm-corrected. Publish them all as `held up`, `did not hold up` or `too few cancers`.

**Tests:** **T28.1** a second opening raises `AlreadyOpened`. **T28.2** an 11th pattern is refused.
**Done when:** every approved pattern is published with its result.
**Review (R28):** a dermatologist, if available; otherwise the findings are labelled "not clinically reviewed".

---

## Phase 8. Pilot readiness (after Phase 5, needs D11)

The end point of the plan: the app from Phase 5, rebuilt so that it could enter a supervised clinical pilot. Decision 2026-12-21-13. Nothing here changes the study or the paper. Agents build the software and draft the documents; people sign, test with clinicians and submit (see the decision record). Every task works on a copy of the released `v1.0`; the study results stay frozen.

### Task 29: Locked releases and change control (IEC 62304)

**Files:** `src/triage/release/{bundle,verify}.py`, `docs/device/{requirements,architecture,traceability}.md`, `tests/release/test_bundle.py`

- One release bundle: code commit, model weights hash, head, threshold artifact, gate cut-offs, `pipeline_hash`, runtime versions. Signed with a key the person holds, not the agent.
- The app refuses to start, or answers `ABSTAIN`, when any part of the bundle differs from its manifest.
- Requirements with IDs; each maps to the tests that verify it. Any change makes a new version and reruns the full verification.
- Software safety class proposed as C (a wrong `MONITOR` can lead to a missed cancer); a person confirms.

**Tests:** **T29.1** a changed byte in any bundle file gives `ABSTAIN`. **T29.2** every requirement ID has at least one passing test, and every test names a requirement. **T29.3** a bundle cannot be built from a dirty tree.
**Review (R29):** `code-reviewer`, then a person signs the requirements.

### Task 30: Risk file (ISO 14971)

**Files:** `docs/device/risk/{hazards,controls}.md`, `tests/release/test_risk_trace.py`

- Hazards, at least: a missed cancer from a confident `MONITOR`; a camera or population the promise was not set on; a poor photo; a skin-tone group below n_min; a software fault; a changed artifact; a user misreading `MONITOR` as "no cancer".
- Each hazard: cause, severity, control, the test or study result that shows the control works, and the risk left over.

**Tests:** **T30.1** every control names an existing test or `registry/results` file.
**Review (R30):** `safety-reviewer`, then a clinician and the supervisor sign.

### Task 31: Usability (IEC 62366)

**Files:** `docs/device/usability/{use_spec,ui_risks,formative_plan}.md`

- Who uses it, where, on what phone; every screen state and how it could be misread.
- A formative test plan for 5–8 clinicians. **People run the sessions**; agents only write the plan and summarise notes the person provides.

**Done when:** the plan is approved and the first sessions are written up.
**Review (R31):** supervisor and a clinician.

### Task 32: Fail-safe by fault injection

**Files:** `tests/release/test_fault_injection.py`

- Inject a fault at every step (upload, decode, gate, model, head, threshold lookup, audit write, disk full, timeout). Each must end in `RETAKE`, `REFER` or `ABSTAIN`, never `MONITOR`. Extends T21.6 to the whole chain.

**Tests:** **T32.1** no injected fault returns `MONITOR`. **T32.2** each fault writes an audit row.
**Review (R32):** `safety-reviewer`.

### Task 33: Drift monitor and stop rule

**Files:** `src/triage/monitor/{drift,stop}.py`, `tests/monitor/test_drift.py`

- Track the referral rate, the gate failure rate, and confirmed misses as biopsy results arrive. Compare confirmed misses with the promise using the same Clopper–Pearson bound.
- Stop rule: when the upper bound on the miss rate passes β with the registered confidence, the app switches to `REFER` for everyone and alerts a named person.
- Tested on replayed streams built from the study's own data: ISIC test (no drift) and ISIC then MILK10k clinical photos (drift).

**Tests:** **T33.1** the drift stream triggers the stop; the no-drift stream does not, at the planned rate. **T33.2** after a stop, every answer is `REFER` until a person resets it with a new bundle.
**Review (R33):** `stats-reviewer` and `safety-reviewer`.

### Task 34: Data protection (India's DPDP Act)

**Files:** `src/triage/app/{consent,storage}.py`, `docs/device/privacy.md`, `tests/app/test_privacy.py`

- Consent recorded before any upload is kept. No image stored by default (as T21.5). If storing is switched on: encryption at rest and in transit, an access log, a retention period and deletion on request.
- Breach procedure and data-flow map in `privacy.md`. **A lawyer reviews it**; agents do not give legal sign-off.

**Tests:** **T34.1** no consent, no stored image. **T34.2** a stored image is unreadable without the key. **T34.3** every read writes an access-log row.
**Review (R34):** `safety-reviewer`, then legal review by a person.

### Task 35: Quality system starter (ISO 13485)

**Files:** `docs/device/qms/{document_control,capa,suppliers,training}.md`

- Document control, a corrective-action log, a supplier list (cluster, weights, datasets with their licences), and training records. Habits first; certification is a later human step.
- The supplier list must show the licence problem in D11: ISIC and MILK10k are non-commercial, PanDerm is barred from the app.

**Done when:** the supervisor agrees the starter set is enough for a pilot application.
**Review (R35):** supervisor.

---

# 10. Everything in the brief, mapped

| Brief | Task | Key tests | Review | Output |
|---|---|---|---|---|
| 1-in-10 chance, 5% promise (β, δ) | 4 | T4.1–T4.12 | R4 | `threshold.py` |
| H1, MILK10k, MIDAS, excess miss rate on all targets | 16 | T16.1–T16.5 | R16 | F5 |
| H2, decomposition, reweighting | 5, 6, 17 | T5.1–T5.6, T6.3, T6.9–T6.11, T17.1–T17.4 | R5, R17 | F6, F7 |
| H3, three models | 10, 12, 18 | T18.1–T18.3 | R18 | F8 |
| Holm, Wilson, Clopper–Pearson, TOST | 4, 6, 17 | T4.6, T6.1, T6.2, T6.5, T6.6 | R6 | Results tables |
| Lesion-level calibration, clustered bootstrap | 6, 9 | T6.12, T9.1 | R6, R9 | Split files |
| Labels needed and referral cost | 19 | T19.1, T19.4 | R19 | F9 |
| Minimum sample per skin-tone group | 19 | T4.4, T19.2 | R19 | F10 |
| Melanoma miss rate | 16 | T16.3 | R16 | F5 |
| Dark-skin test on DDI | 19 | T9.5, T19.3 | R19 | F10 |
| Sensitivity analyses | 20 | T20.1, T20.2 | R20 | Table |
| S1 quality and scope gate | 11 | T11.1–T11.5 | R11 | Rejection table |
| S2 centre crop | 10 | T10.5 | R10 | – |
| S3 backbones, heads, 5 seeds, fine-tuned CNN | 10, 12, 13 | T12.1–T12.5, T13.1–T13.3 | R12, R13 | Scores |
| S4 group thresholds, refer-all | 4, 19 | T4.4, T4.7 | R4 | Artifacts |
| S5 unknown group, audit log | 4, 21 | T4.7, T21.4, T21.5 | R21 | Audit rows |
| Label map, splits, de-duplication | 8, 9 | T8.1–T8.7, T9.1–T9.6 | R8, R9 | F1, F2 |
| Pre-registration, data hashes, decision records | 7, 9, 15 | T7.1, T9.6, T15.1, T15.2 | R15 | `prereg-v1` |
| Web app, FastAPI + Gradio, CPU | 21, 22 | T21.1–T21.6, T22.1–T22.5 | R21, R22 | Live app |
| Model card, 8-page paper, public repository | 23, 24 | T23.1 | R23, R24 | `v1.0` |
| Grad-CAM (stretch) | 14 | T14.1 | R14 | F12 |
| DINOv3, MedSigLIP, DermLIP, ConvNeXt, LoRA, SAM 3, AttnLRP, AIM (stretch) | Not planned | – | – | After `study-v1`, each with its own threshold |
| Repair as a method with a proof (possible upgrade) | Not planned | – | – | D7 |
| Biopsy-proven Indian set (discussion point) | Not planned | – | – | D9 |

---

# 11. Schedule and risks

## 11.1 Dates

The UNSURE 2027 deadline isn't announced. The 2026 one was in early July, so these dates assume **1 July 2027 [my call]**. Check monthly.

| Finish by | What |
|---|---|
| 23 December 2026 | MIDAS and DDI requests sent |
| 10 January 2027 | Phases 0 and 1 |
| 31 January | Phase 2, data frozen |
| 21 February | Phase 3, scores ready |
| 28 February | Registered |
| 15 April | Study frozen |
| 15 May | App live, full paper draft |
| 15 June | Paper final; two weeks spare |

Optional phases fit only between 15 April and 15 May. Other dates: MICCAI main paper 25 February 2027 (not the target); MICCAI 27 September – 1 October, Auckland; MIDL short-paper deadline still to be announced, conference 14–16 July, Porto.

## 11.2 If time runs short

Cut in this order: Phase 7, Phase 6, Task 13's extra seeds, F13, the MIDAS replication. **Never cut** the leak checks, Task 4's review, registration, referral rates or the skin-tone table.

## 11.3 Risks

| Risk | Sign | Response |
|---|---|---|
| MIDAS or DDI refused | No reply by 31 January | Report without it and say so; don't swap in another dataset silently |
| Too few SCC in calibration | Below 30 at Task 9 | D6: move to a 60/20/20 split before registering |
| Gate rejects clinical photos | T11.5 fails | Fix the gate before scoring |
| H2 mix term negative | Task 15 | Verdict is `mix_made_safer`: H2 is not supported, but the finding is reported (D1) |
| Repair refers nearly everyone | F7 | Report it as the price; it is a real result |
| V–VI group below 45 cancers | Task 19 | "Refer everyone" is the finding |
| PanDerm trained on similar images | Its paper's data list | State it, and soften H3's wording |
| No dermatologist | Task 1 | Supervisor reviews labels; say so in the limits |

---

# 12. Decisions needed

| # | Question | Who | By | Suggestion |
|---|---|---|---|---|
| D1 | The mix effect could lower misses. How is H2 tested? | Supervisor | Task 15 | H2 is supported only if the mix raises misses **and** the repair works. The opposite direction is reported as its own finding |
| D2 | May the repair check be one-sided? The brief says TOST, which failed every time in simulation | Supervisor | Task 15 | Yes; report the TOST as well |
| D3 | Which dataset is H3 tested on? | Supervisor | Task 15 | MILK10k clinical photos |
| D4 | Does diffusion belong in this paper? It isn't in the brief | Supervisor | `study-v1` | Only as a short exploratory section |
| D5 | Do the research agents belong in this paper? | Supervisor | `study-v1` | No, unless they beat the simple scan |
| D6 | Is 15% enough for calibration, with about 37 SCC? | You and supervisor | Task 9 | Yes if at least 30; otherwise 60/20/20 |
| D7 | Develop the repair into a method with a proof? | Supervisor | `study-v1` | The best route to a stronger paper |
| D8 | Who are the two reviewers, and is there a dermatologist? | You | Task 1 | – |
| D9 | Is there a route to a small biopsy-proven Indian set? The brief raises it for discussion | Supervisor | `study-v1` | Ask a hospital partner early; ethics approval is slow. Not needed for this paper |
| D10 | Is the scope right for the semester, and is UNSURE the right target? The brief asks both | Supervisor | Task 1 | Yes to both, if Phases 6 and 7 stay optional |
| D11 | Phase 8 (pilot readiness) after the paper; and how to handle the non-commercial licences of ISIC, MILK10k and PanDerm for a pilot | Supervisor | Phase 5 | Yes, after the paper; non-commercial hospital pilot only, unless licence holders agree otherwise |
| D12 | Add a sensor-noise measure to the Task 11 gate and a graded-noise stress test (ideas.md, 2026-12-21)? Must be decided before registration | Supervisor | Task 15 | Yes: it is plain maths, uses no generated images, and answers "where does the model fail" |

---

# 13. Start building

1. Do Task 1 today. It needs you, not an agent.
2. Open Claude Code and paste:

```
Read "/Users/parthrait/medical systems /plan.md". Use superpowers:subagent-driven-development.
Build Task 2, then Task 4. Stop after each one and show me its test output and its review.
Do not start any task that needs data, the cluster or the supervisor.
```

3. From then on, say `/next-task` in the repository.

Tasks 2, 4, 5 and 6 need no data, no GPU and no approval. Everything else waits for them.
