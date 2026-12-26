"""F12 with images (Task 14B, round 2). Runs on the cluster only: the images are read at draw time.

- Every ISIC test cancer missed at the pooled ISIC calibration threshold is drawn, and counted for its type (the
  count table comes from compute.f12_counts). Negatives are never read.
- The dataset guard runs before any image is read: DDI and MIDAS are refused, and MILK10k until prereg-v1 exists.
- The output is refused inside the repository (plots.f12): a real F12 never enters git.
- read_image(image_id) -> uint8 (H, W, 3) crop, and heat_for(image_id, image) -> (H, W) floats in [0, 1] are
  supplied by the caller. On the cluster they read the archive and the model; tests pass synthetic arrays.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from triage.figures import guard, plots


def build_f12_input(missed: pd.DataFrame, counts: pd.DataFrame, threshold: float, dataset: str,
                    read_image, heat_for) -> dict:
    """The plots.f12 input. Images are read here, once per missed cancer, and only for misses."""
    plots.f12_guard(dataset)  # refuse before any image is read
    # The shared guard: every missed image is a registered ISIC test image (review-14 final review, ruling 9).
    guard.require_registered(missed["image_id"], ["test"] * len(missed), where="F12 image route")
    unknown = sorted(set(missed["subtype"].astype(str)) - set(counts["subtype"].astype(str)))
    if unknown:
        raise ValueError(f"misses of {unknown} have no count row; they would be hidden, so the run stops")
    groups = {}
    for _, c in counts.iterrows():
        sub = str(c["subtype"])
        rows = missed[missed["subtype"].astype(str) == sub].sort_values("score", kind="stable")
        tiles = []
        for _, m in rows.iterrows():
            image = read_image(str(m["image_id"]))
            heat = heat_for(str(m["image_id"]), image)
            tiles.append({"dataset": dataset, "subtype": sub, "score": float(m["score"]),
                          "image": image, "heat": heat})
        groups[sub] = {"n_cancers": int(c["n_cancers"]), "n_missed": int(c["n_missed"]), "tiles": tiles}
    return {"example": False, "dataset": dataset, "threshold": float(threshold), "groups": groups}


def draw_f12(missed: pd.DataFrame, counts: pd.DataFrame, threshold: float, dataset: str, read_image, heat_for,
             out: Path, *, title: str, population: str) -> Path:
    """Draw the real F12 to `out` (PDF and PNG). Refused inside the repository."""
    inp = build_f12_input(missed, counts, threshold, dataset, read_image, heat_for)
    inp["title"] = title
    inp["population"] = population
    return plots.f12(inp, out)
