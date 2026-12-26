"""Runner for the H2 direction check (Task 15 part A), split in two stages so each Slurm job stays under 30 minutes.

stage `oof-fold`: out-of-fold scores for ONE fold of the ISIC `train` rows, from the approved head recipe (the same
             folds and fits as heads.out_of_fold). One job per fold. Stage `merge` joins the five fold files back and
             checks that every train row is scored exactly once. Written to a scratch folder; train rows only.
stage `direction`: reads the merged scores, keeps one image per duplicate group (decision 09, ruling 4) and the confirmed
             cancers, and runs direction.direction_for_model with PAD-UFES-20 cancer COUNTS. Writes one aggregate
             JSON (counts, thresholds, intervals). No per-image values are written to the JSON.

Operating points: `full` uses every ISIC train cancer; `calib_size` uses a seeded random subset of that many
confirmed cancers, the size of the registered calibration set (about 440), so the threshold rule is applied at the
calibration sample size as well.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from triage.scoring import heads
from triage.scoring.heads import join_features, one_per_group
from triage.study import direction
from triage.study.lock import read_isic2019_only

TRAIN_KEYS = ("image_id", "lesion_id", "subtype", "y", "usable_for", "confirmed")
CALIB_CANCERS = 440  # registered calibration cancers: 251 MEL + 152 BCC + 37 SCC (counts.md, Task 9)


def train_labels(split_csv, raw_root) -> pd.DataFrame:
    """ISIC train rows with harmonised labels, built as heads.run builds them (same join, same checks)."""
    from triage.data.labels import harmonise
    from triage.data.splits import _load_isic_api

    split = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
    harm = harmonise("isic2019", _load_isic_api(Path(raw_root), "65"))
    labels = split.merge(harm[list(TRAIN_KEYS)], on="image_id", how="left", suffixes=("", "_api"),
                         validate="one_to_one", indicator=True)
    if (labels["_merge"] != "both").any():
        raise ValueError(f"{int((labels['_merge'] != 'both').sum())} split rows have no harmonised label")
    if (labels["lesion_id"] != labels["lesion_id_api"]).any():
        raise ValueError("split lesion_id disagrees with the API lesion_id")
    labels = labels.drop(columns=["_merge", "lesion_id_api"])
    labels["y"] = labels["y"].astype(int)
    labels["confirmed"] = labels["confirmed"].astype(bool)
    return labels[labels["split"] == "train"].reset_index(drop=True)


def _joined(features_path, labels: pd.DataFrame):
    """Train rows joined one-to-one to their features, in label order, with the feature column names."""
    feats = read_isic2019_only(features_path)
    names = [c for c in feats.columns if c not in ("image_id", "pipeline_hash", "archive")]
    joined, report = join_features(feats, labels)
    if report["labels_without_features"]:
        raise ValueError(f"{report['labels_without_features']} train rows have no features")
    return joined.reset_index(drop=True), names, report


def fold_split(joined: pd.DataFrame, names: list[str]):
    """The same grouped folds heads.out_of_fold uses (StratifiedGroupKFold, CV_SEED), as a list of (train, test)."""
    from sklearn.model_selection import StratifiedGroupKFold

    x = joined[names].to_numpy(dtype=np.float64)
    y = joined["y"].to_numpy(dtype=int)
    codes = pd.factorize(joined["group"])[0]
    cv = StratifiedGroupKFold(n_splits=heads.CV_FOLDS, shuffle=True, random_state=heads.CV_SEED)
    return list(cv.split(x, y, codes))


def stage_oof_fold(features_path, labels: pd.DataFrame, fold: int, out_path) -> pd.DataFrame:
    """Scores for ONE fold: the approved head recipe (heads.fit_heads, all seeds) is fitted on the other four folds
    and applies to this fold's rows. The five fold files merge to the same table heads.out_of_fold returns."""
    joined, names, report = _joined(features_path, labels)
    splits = fold_split(joined, names)
    if not 0 <= fold < len(splits):
        raise ValueError(f"fold must be in 0..{len(splits) - 1}, got {fold}")
    x = joined[names].to_numpy(dtype=np.float64)
    tr, te = splits[fold]
    head = heads.fit_heads(x[tr], joined.iloc[tr].reset_index(drop=True), seeds=heads.SEEDS)
    part = joined.iloc[te][["image_id"]].copy()
    part["score"] = head.score(x[te])
    part["fold"] = fold
    part["pipeline_hash"] = report["pipeline_hashes"][0]
    part["dataset"] = "isic2019"
    part.to_parquet(out_path, index=False)
    return part


def merge_folds(paths, joined: pd.DataFrame) -> pd.DataFrame:
    """Join the fold files back to the train rows. Every train row must appear exactly once, with a finite score."""
    parts = [read_isic2019_only(p) for p in paths]
    scores = pd.concat(parts, ignore_index=True)
    if scores["image_id"].duplicated().any():
        raise ValueError("a train row was scored by more than one fold")
    table = joined[["image_id", "group", "subtype", "y", "usable_for", "confirmed"]].merge(
        scores[["image_id", "score", "fold"]], on="image_id", how="left", validate="one_to_one")
    if table["score"].isna().any():
        raise ValueError(f"{int(table['score'].isna().sum())} train rows have no out-of-fold score")
    if not np.isfinite(table["score"].to_numpy(dtype=float)).all():
        raise ValueError("out-of-fold scores contain non-finite values")
    table["dataset"] = "isic2019"
    return table


def _direction_rows(table: pd.DataFrame, calib_size: int | None, seed: int) -> pd.DataFrame:
    usable = table[table["usable_for"] == "all"]
    rows = one_per_group(usable)
    if calib_size is None:
        return rows
    cancers = rows[(rows["y"] == 1) & rows["confirmed"]]
    rng = np.random.default_rng(seed)
    keep = rng.choice(cancers.index.to_numpy(), size=min(calib_size, len(cancers)), replace=False)
    others = rows[~((rows["y"] == 1) & rows["confirmed"])]
    return pd.concat([rows.loc[keep], others]).sort_index().reset_index(drop=True)


def stage_direction(table: pd.DataFrame, pad_counts: dict, n_boot: int, seed: int) -> dict:
    full = direction.direction_for_model(_direction_rows(table, None, seed), pad_counts, n_boot=n_boot, seed=seed)
    small = direction.direction_for_model(_direction_rows(table, CALIB_CANCERS, seed), pad_counts,
                                          n_boot=n_boot, seed=seed)
    return {"full_train": full, "calib_size_440": small}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--stage", choices=("oof-fold", "merge", "direction"), required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--fold", type=int, help="fold index 0..4 for stage oof-fold")
    p.add_argument("--features", help="features-v3 isic2019 parquet for the model")
    p.add_argument("--split", required=True, help="registry/splits/isic2019_source_seed0.csv")
    p.add_argument("--raw-root", help="raw data root holding the ISIC API archive")
    p.add_argument("--scratch", required=True, help="folder for out-of-fold scores (not in git)")
    p.add_argument("--out-json", help="aggregate result, for the direction stage")
    p.add_argument("--pad-counts", default="36,646,140", help="PAD-UFES-20 confirmed cancer clusters MEL,BCC,SCC")
    p.add_argument("--n-boot", type=int, default=direction.N_BOOT)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    fold_path = lambda k: scratch / f"isic2019_oof_{args.model}_fold{k}.parquet"  # noqa: E731
    oof_path = scratch / f"isic2019_oof_{args.model}.parquet"
    if args.stage == "oof-fold":
        if not args.features or not args.raw_root or args.fold is None:
            raise SystemExit("stage oof-fold needs --features, --raw-root and --fold")
        labels = train_labels(args.split, args.raw_root)
        part = stage_oof_fold(args.features, labels, args.fold, fold_path(args.fold))
        print(f"oof-fold {args.model} fold {args.fold}: rows={len(part)}")
        return 0
    if args.stage == "merge":
        if not args.features or not args.raw_root:
            raise SystemExit("stage merge needs --features and --raw-root to rebuild the train rows")
        labels = train_labels(args.split, args.raw_root)
        joined, _names, _report = _joined(args.features, labels)
        table = merge_folds([fold_path(k) for k in range(heads.CV_FOLDS)], joined)
        table.to_parquet(oof_path, index=False)
        print(f"merge {args.model}: rows={len(table)} cancers_confirmed={int(((table.y == 1) & table.confirmed).sum())}")
        return 0
    counts = dict(zip(("MEL", "BCC", "SCC"), (int(v) for v in args.pad_counts.split(","))))
    table = read_isic2019_only(oof_path)
    if not np.isfinite(table["score"].to_numpy(dtype=float)).all():
        raise SystemExit("out-of-fold scores contain NaN: refusing")
    result = stage_direction(table, counts, args.n_boot, args.seed)
    result.update({"model": args.model, "pad_counts": counts, "features": str(args.features),
                   "oof_file": str(oof_path), "isic_split": str(args.split)})
    if args.out_json:
        Path(args.out_json).write_text(json.dumps(result, indent=2, sort_keys=True, default=float), encoding="utf-8")
    print(json.dumps({k: {kk: result[k][kk] for kk in ("lam", "mix_point", "mix_low", "mix_high", "sign")}
                      for k in ("full_train", "calib_size_440")}, indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
