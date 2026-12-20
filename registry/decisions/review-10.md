# Review 10: Task 10, features (code preparation, decision 10)

- **Branch:** `task-10-features`, first commit 926d56e. **Implementer:** task-implementer (Haiku).
- **Status:** rulings sent back before the independent review. Not reviewed, not merged.
- **Implementer jobs:** red 23270 and 23273 (34 failed each) and the red stage of 23289 (43 failed); final fresh clone 23298 (make test 351 passed, 119 files clean; real-weights tests 3 passed; COMPLETED 0:0). CPU only. No project image was processed.

## Orchestrator rulings before review
1. **Image IDs (defect found by the orchestrator).** The default `stem` rule keeps the `_downsampled` suffix of 2,074 ISIC 2019 files, so their features would not join to the labels. The ID rule must follow from the dataset, never from a default: ISIC 2019 uses `download.image_id_from_member`, MILK10k uses the stem, and PAD-UFES-20 uses the basename. Unknown datasets raise. This matches Task 9's `dedupe.py`.
2. **EfficientNet-B3 input size: 288, not 320.** Plan Task 10 says "each model's own published input size". The weights' `config.json` gives `input_size` 288 and a separate `test_input_size` 320. timm's default data config and the model card's own example use 288, and plan Task 13 fine-tunes at "the size in the weights' own timm config". Using 288 in both keeps frozen and fine-tuned comparable. This is an orchestrator call, made before any score exists, and goes on the supervisor list. The implementer used 320 because the orchestrator's brief had said so.
3. **Tar identity.** For a registered dataset, the tar's sha256 must equal `registry/checksums/<dataset>.tar.sha256`, or the run stops.
4. **PanDerm facts accepted as published:** 768 numbers (class token after the final LayerNorm), bilinear, standard deviation 0.228 for the first channel. The strict loader stays.
5. **Output location:** features go to `/home` (plan 5.2) and the manifest records it. `OUT` stays a required argument.
6. **Sidecar files** (`.csv`, `.json`, `.txt`) inside archives may be skipped if listed in the manifest. Any other unknown member raises.

## Limits that stay open
- T10.1 and T10.2 are shown on CPU only. They must be repeated on the GPU after the smoke test.
- The PanDerm checkpoint is missing, so R10's question about zero missing weights cannot be answered yet.
- Two numerics tests and the guard tests were added after the red run, so nobody saw them fail first. The reviewer should run mutants on them.
