# Skin-cancer triage: does a safety promise survive a new setting?

**Research prototype only. Not for medical use.** Nothing here is a diagnostic tool or a clinical decision aid.

A triage tool sorts skin lesions into **refer** or **monitor**. It can be set up with a promise: *it misses at most 5% of cancers, with 90% confidence.* That promise only holds for patients like the ones it was set on. This project builds the tool, the promise and a locked study to measure what happens on clinic photos, on patients in Brazil and with different AI models.

**Where it stands (26 December 2026):** the system is built up to the study lock. The three study questions have **not** been run. They wait for supervisor decisions, human reviewers and a public registration.

## How it works

```mermaid
flowchart LR
    A[Photo] --> B[Quality check]
    B -->|not usable| C[Retake or out of scope]
    B --> D[Prepare image]
    D --> E[Model gives a score from 0 to 1]
    E --> F[Threshold that carries the 5% promise]
    F --> G[Refer]
    F --> H[Monitor]
```

The quality check is built but switched off until its reference images arrive. If there are fewer than 45 confirmed cancers to set the threshold on, no promise is possible and everyone is referred.

## Results so far

These are on ISIC 2019, the familiar data. They are not answers to the study questions.

| Model | AUROC (95% interval) | Cancers missed at the calibrated threshold |
|---|---|---|
| Colour and texture | 0.811 (0.790–0.830) | 16 of 441 |
| EfficientNet-B3 | 0.878 (0.861–0.894) | 14 of 441 |
| DINOv2 | 0.895 (0.879–0.910) | 11 of 441 |
| PanDerm | 0.910 (0.895–0.924) | 13 of 441 |
| EfficientNet-B3, fine-tuned (5 models) | 0.933 (0.920–0.945) | Not calculated |

Keeping the promise means referring about 55–59% of lesions on average. Full tables, limits and sources are in [`docs/RESULTS.md`](docs/RESULTS.md).

## Find your way around

| To see | Go to |
|---|---|
| Results, with the source file for each | [`docs/RESULTS.md`](docs/RESULTS.md) |
| Decisions and signatures still needed | [`docs/SIGNOFF.md`](docs/SIGNOFF.md) |
| The study question and design | [`docs/spec/`](docs/spec), [`plan.md`](plan.md) |
| The draft registration | [`registry/prereg.md`](registry/prereg.md) |
| Every ruling and review | [`registry/decisions/`](registry/decisions) |
| State of each task | [`registry/tasks.yaml`](registry/tasks.yaml) |
| Where the data comes from, and its licences | [`registry/data_cards/`](registry/data_cards) |

| Code | What it does |
|---|---|
| [`src/triage/guarantee/`](src/triage/guarantee) | Sets the threshold, reweights it, decides refer or monitor |
| [`src/triage/stats/`](src/triage/stats) | Intervals, tests and bootstrap |
| [`src/triage/data/`](src/triage/data) | Download, labels, duplicates and splits |
| [`src/triage/scoring/`](src/triage/scoring) | Image preparation, models and the photo quality check |
| [`src/triage/figures/`](src/triage/figures) | Figures and model explanations |
| [`src/triage/study/`](src/triage/study) | The study lock and power calculations |

## Commands

| Command | Does |
|---|---|
| `make test` | Fast tests, then the tracked-file hygiene check |
| `make test-slow` | Simulation tests |
| `make test-real` | Checks on real data files (cluster only) |
| `make figures` | Redraws the study-flow and cancer-mix figures from checked files |
| `make study` | Refuses to run until the study is registered |

Computation runs on the Plaksha cluster. Images, DDI- and MIDAS-derived files never enter git.

The code was written and reviewed by Claude agents under the direction of Parth Rait. Human review is still pending.
