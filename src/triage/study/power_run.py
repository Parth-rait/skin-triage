"""Inputs for the H1 power table (plan 2.3 redone, Task 15 part B). Aggregate counts and rates only.

- MILK10k counts: confirmed cancers of the draw-0 TEST half, one image per duplicate cluster (decision 09, ruling 4),
  by type. Only labels and split membership are read. No MILK10k score file is opened.
- ISIC source miss rate per model: confirmed ISIC cancers of `test`, one image per group, scored below the threshold
  that the same rule gives on `calib` (triage.guarantee.threshold.fit_threshold, beta 0.05, delta 0.10). Both are the
  registered scores-v3 ISIC files. The threshold and rate are source quantities, not target results.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from triage.guarantee.threshold import fit_threshold
from triage.scoring.heads import one_per_group
from triage.stats.intervals import wilson

TYPES = ("MEL", "BCC", "SCC")


def _cancers(df: pd.DataFrame) -> pd.DataFrame:
    usable = df[df["usable_for"] == "all"]
    return usable[(usable["y"].astype(int) == 1) & usable["confirmed"].astype(bool)]


def milk_test_counts(labelled: pd.DataFrame, split: pd.DataFrame) -> dict:
    """Confirmed MILK10k cancers of the draw-0 test half, one per duplicate cluster, by type."""
    milk = labelled[labelled["dataset"] == "milk10k"]
    test = split[split["split"] == "test"][["image_id", "cluster_id", "lesion_id"]]
    rows = milk.merge(test, on="image_id", how="inner", suffixes=("", "_split"), validate="one_to_one")
    if (rows["lesion_id"] != rows["lesion_id_split"]).any():
        raise ValueError("MILK10k split lesion_id disagrees with the labelled lesion_id")
    rows = rows.drop(columns=["lesion_id_split"])
    rows["group"] = rows["cluster_id"]
    cancers = _cancers(rows)
    per_cluster = one_per_group(cancers)
    counts = {t: int((per_cluster["subtype"] == t).sum()) for t in TYPES}
    counts["total"] = int(sum(counts[t] for t in TYPES))
    counts["lesions_before_cluster_rule"] = int(cancers["lesion_id"].nunique())
    return counts


def isic_source_rate(calib: pd.DataFrame, test: pd.DataFrame) -> dict:
    """Threshold from `calib` and the miss rate on `test` (one image per group, confirmed cancers only)."""
    cal = one_per_group(_cancers(calib))
    lam = float(fit_threshold(cal["score"].to_numpy(dtype=float)))
    if not np.isfinite(lam):
        raise ValueError("fewer than 45 calibration cancers: no threshold")
    tst = one_per_group(_cancers(test))
    misses = int((tst["score"].to_numpy(dtype=float) < lam).sum())
    n = int(len(tst))
    low, high = wilson(misses, n)
    per_type = {}
    for t in TYPES:
        part = tst[tst["subtype"] == t]
        per_type[t] = {"n": int(len(part)), "misses": int((part["score"] < lam).sum())}
    return {"lam": lam, "calib_cancers": int(len(cal)), "test_cancers": n, "test_misses": misses,
            "miss_rate": misses / n, "wilson_low": low, "wilson_high": high, "per_type": per_type}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw-root", required=True)
    p.add_argument("--milk-split", required=True)
    p.add_argument("--isic-split", required=True)
    p.add_argument("--scores-root", required=True, help="scores-v3 folder (ISIC calib and test files only)")
    p.add_argument("--models", default="classic,dinov2_vitb14,effnet_b3,panderm_base")
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    from triage.data.splits import load_labelled
    from triage.study.lock import read_isic2019_only

    labelled = load_labelled(Path(args.raw_root))
    milk_split = pd.read_csv(args.milk_split, dtype=str, keep_default_na=False)
    result = {"milk10k_test_counts": milk_test_counts(labelled, milk_split),
              "milk10k_eligible_counts": eligible_milk_counts(labelled, milk_split), "isic_source": {}}
    elig_ids = set(milk_split[milk_split["split"].isin(["pool", "test"])]["image_id"])
    elig_rows = labelled[labelled["image_id"].isin(elig_ids)]
    result["o7_device_pairs_eligible_lesions"] = device_pair_counts(elig_rows, lesion_col="lesion_id")
    isic_split = pd.read_csv(args.isic_split, dtype=str, keep_default_na=False)
    for model in args.models.split(","):
        base = Path(args.scores_root) / model
        calib = read_isic2019_only(base / "isic2019_calib.parquet")
        test = read_isic2019_only(base / "isic2019_test.parquet")
        groups = isic_split[["image_id", "group"]]
        calib = calib.drop(columns=[c for c in ("group",) if c in calib.columns]).merge(groups, on="image_id")
        test = test.drop(columns=[c for c in ("group",) if c in test.columns]).merge(groups, on="image_id")
        result["isic_source"][model] = isic_source_rate(calib, test)
    Path(args.out_json).write_text(json.dumps(result, indent=2, sort_keys=True, default=float), encoding="utf-8")
    print(json.dumps(result["milk10k_test_counts"], sort_keys=True))
    for model, r in result["isic_source"].items():
        print(f"{model} lam={r['lam']:.6f} calib={r['calib_cancers']} test={r['test_cancers']} "
              f"misses={r['test_misses']} rate={r['miss_rate']:.4f}")
    return 0



def eligible_milk_counts(labelled: pd.DataFrame, split: pd.DataFrame) -> dict:
    """Every eligible MILK10k cancer (ruling 1): the draw-0 pool AND test rows, usable and confirmed, one image per
    duplicate cluster, by type. The pool/test split only defines the label-budget sensitivity, not H1 or H3."""
    milk = labelled[labelled["dataset"] == "milk10k"]
    elig = split[split["split"].isin(["pool", "test"])][["image_id", "lesion_id", "cluster_id"]]
    rows = milk.merge(elig, on="image_id", how="inner", suffixes=("", "_split"), validate="one_to_one")
    if (rows["lesion_id"] != rows["lesion_id_split"]).any():
        raise ValueError("MILK10k split lesion_id disagrees with the labelled lesion_id")
    rows = rows.drop(columns=["lesion_id_split"])
    rows["group"] = rows["cluster_id"]
    cancers = _cancers(rows)
    per_cluster = one_per_group(cancers)
    counts = {t: int((per_cluster["subtype"] == t).sum()) for t in TYPES}
    counts["total"] = int(sum(counts[t] for t in TYPES))
    return counts


def device_pair_counts(labelled: pd.DataFrame, lesion_col: str) -> dict:
    """O-7 from labels only: lesions with exactly one dermoscopic and one clinical image, and the exceptions.

    A lesion with two images of one camera (or two of one and none of the other) is an exception. The first rule that
    matches is counted: 'two_dermoscopic_or_two_clinical' before 'missing_one_camera'."""
    devices = labelled["device"].astype(str)
    unknown = sorted(set(devices) - {"dermoscopy", "clinical"})
    if unknown:
        raise ValueError(f"unknown camera labels {unknown}; nothing is dropped silently")
    grouped = labelled.assign(device=devices).groupby(lesion_col)["device"].value_counts().unstack(fill_value=0)
    grouped = grouped.reindex(columns=["dermoscopy", "clinical"], fill_value=0)
    derm = grouped["dermoscopy"]
    clin = grouped["clinical"]
    exactly = int(((derm == 1) & (clin == 1)).sum())
    two = (derm > 1) | (clin > 1)
    missing = ~two & ((derm == 0) | (clin == 0))
    return {"lesions": int(len(grouped)), "exactly_one_each": exactly,
            "exceptions": {"two_dermoscopic_or_two_clinical": int(two.sum()),
                           "missing_one_camera": int(missing.sum())}}


if __name__ == "__main__":
    raise SystemExit(main())
