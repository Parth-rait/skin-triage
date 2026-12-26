"""Heads on frozen features (plan Task 12).

Two outputs from one fit (plan 3.2): `score`, the cancer probability (binary logistic regression, y = 1 for
MEL, BCC and SCC), and `class_probs`, a multinomial over the five harmonised subtypes (MEL, BCC, SCC, AK,
NONE). The eight-class probabilities of plan 3.2 need nevus, benign keratosis, dermatofibroma and vascular
labels, which the Task 8 map keeps inside NONE; they are not built here.

Decisions taken here (listed in the Task 12 report): log-loss with balanced class weights selects C, on
grouped stratified 5-fold CV over the training rows; C is then reused for all seeds; each seed draws a
bootstrap of training lesions (group) with replacement and fits both heads on it; `score` is the mean of
the five seed scores. Standardisation uses training rows only.

Leakage. `fit_heads` and `out_of_fold` accept only ISIC 2019 rows with split `train`. Any other row raises
`LeakageError`. Excluded rows raise `ValueError`; they are never filtered quietly.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import StratifiedGroupKFold

from triage.config import REPO_ROOT, load_study
from triage.data.splits import LeakageError

SUBTYPES = ("MEL", "BCC", "SCC", "AK", "NONE")
CANCER_SUBTYPES = ("MEL", "BCC", "SCC")
SEEDS = tuple(load_study().seeds)
C_GRID = tuple(float(c) for c in np.logspace(-4, 1, 6))  # one value per decade, 1e-4 .. 1e1 [my call]
TRAIN_DATASET = "isic2019"
TRAIN_SPLIT = "train"
ALLOWED_USABLE = ("all", "train_only")
CV_FOLDS = 5
CV_SEED = 0
MAX_ITER = 5000
FEATURE_META = ("image_id", "pipeline_hash", "archive")


@dataclass
class Heads:
    C: float
    seeds: tuple[int, ...]
    mean: np.ndarray
    scale: np.ndarray
    binary: list[LogisticRegression]
    subtype: list[LogisticRegression]

    def _standardise(self, features) -> np.ndarray:
        return (_as_matrix(features) - self.mean) / self.scale

    def per_seed(self, features) -> np.ndarray:
        """Cancer probability of each seed's head, shape (len(seeds), n)."""
        x = self._standardise(features)
        return np.stack([m.predict_proba(x)[:, 1] for m in self.binary])

    def score(self, features) -> np.ndarray:
        """Cancer score in 0-1: the mean of the seed heads."""
        return self.per_seed(features).mean(axis=0)

    def class_probs(self, features) -> np.ndarray:
        """Subtype probabilities, columns in SUBTYPES order, mean over seeds; each row sums to 1."""
        x = self._standardise(features)
        out = np.zeros((x.shape[0], len(SUBTYPES)))
        for model in self.subtype:
            out[:, model.classes_] += model.predict_proba(x)
        return out / len(self.subtype)

    def fingerprint(self) -> str:
        """sha256 over the scaler, every coefficient and intercept, C and the seeds."""
        digest = hashlib.sha256()
        for arr in [self.mean, self.scale]:
            digest.update(np.ascontiguousarray(arr, dtype=np.float64).tobytes())
        for model in [*self.binary, *self.subtype]:
            digest.update(np.ascontiguousarray(model.coef_, dtype=np.float64).tobytes())
            digest.update(np.ascontiguousarray(model.intercept_, dtype=np.float64).tobytes())
        digest.update(repr((self.C, self.seeds)).encode("utf-8"))
        return digest.hexdigest()


def _as_matrix(features) -> np.ndarray:
    x = np.asarray(features, dtype=np.float64)
    if x.ndim != 2:
        raise ValueError(f"features must be a 2-D array, got shape {x.shape}")
    return x


def _check_labels(x: np.ndarray, labels: pd.DataFrame) -> None:
    """Refuse anything that is not an ISIC 2019 training row, and anything unlabelled or excluded."""
    for column in ("dataset", "split"):
        if column not in labels.columns:
            raise LeakageError(f"labels have no {column!r} column; the split cannot be checked")
    missing = [c for c in ("group", "cluster_id", "subtype", "y", "usable_for") if c not in labels.columns]
    if missing:
        raise ValueError(f"labels lack columns {missing}")
    if len(labels) != x.shape[0]:
        raise ValueError(f"{len(labels)} label rows for {x.shape[0]} feature rows")
    not_train = (labels["dataset"] != TRAIN_DATASET) | (labels["split"] != TRAIN_SPLIT)
    if not_train.any():
        counts = labels.loc[not_train].groupby(["dataset", "split"], dropna=False).size().to_dict()
        raise LeakageError(f"{int(not_train.sum())} rows are not ISIC 2019 train rows: {counts}")
    if (labels["usable_for"] == "excluded").any():
        raise ValueError("excluded rows reached the heads; filter them upstream, never here")
    if (~labels["usable_for"].isin(ALLOWED_USABLE)).any():
        raise ValueError(f"usable_for values outside {ALLOWED_USABLE}")
    unknown = sorted(set(labels["subtype"]) - set(SUBTYPES))
    if unknown:
        raise ValueError(f"unknown subtypes {unknown}")
    y = labels["y"]
    if y.isna().any() or not set(y.unique()) <= {0, 1}:
        raise ValueError("y must be 0 or 1 on every row")
    expected = labels["subtype"].isin(CANCER_SUBTYPES).astype(int)
    if (expected.to_numpy() != y.to_numpy(dtype=int)).any():
        raise ValueError("y disagrees with subtype on some rows")
    if not np.isfinite(x).all():
        raise ValueError("features contain non-finite values")


def _fit_scale(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale = np.where(scale < 1e-12, 1.0, scale)
    return mean, scale


def _balanced_weights(y: np.ndarray, w: np.ndarray, classes) -> np.ndarray:
    """Per-row weight w * (total / (K * weight of its class)), so each class counts equally after resampling."""
    total = w.sum()
    weight_of = {c: w[y == c].sum() for c in classes}
    present = [c for c in classes if weight_of[c] > 0]
    factor = {c: total / (len(present) * weight_of[c]) if weight_of[c] > 0 else 0.0 for c in classes}
    return w * np.array([factor[v] for v in y])


def _fit_pair(x: np.ndarray, y_bin: np.ndarray, y_sub: np.ndarray, weights: np.ndarray, C: float):
    keep = weights > 0
    xk, wk = x[keep], weights[keep]
    yb, ys = y_bin[keep], y_sub[keep]
    if len(np.unique(yb)) < 2:
        raise ValueError("a bootstrap sample holds one class only")
    binary = LogisticRegression(alpha=1.0 / C, max_iter=MAX_ITER)  # alpha = 1/C (sklearn 1.10 drops C)
    binary.fit(xk, yb, sample_weight=_balanced_weights(yb, wk, (0, 1)))
    subtype = LogisticRegression(alpha=1.0 / C, max_iter=MAX_ITER)
    subtype.fit(xk, ys, sample_weight=_balanced_weights(ys, wk, tuple(range(len(SUBTYPES)))))
    return binary, subtype


def _select_c(x: np.ndarray, y: np.ndarray, codes: np.ndarray) -> float:
    """Grouped stratified CV on the training rows. Scaler is fitted inside each fold (no held-out leakage)."""
    cv = StratifiedGroupKFold(n_splits=CV_FOLDS, shuffle=True, random_state=CV_SEED)
    best_c, best_loss = None, np.inf
    for c in C_GRID:
        losses = []
        for tr, te in cv.split(x, y, codes):
            mean, scale = _fit_scale(x[tr])
            model = LogisticRegression(alpha=1.0 / c, max_iter=MAX_ITER)
            model.fit((x[tr] - mean) / scale, y[tr], sample_weight=_balanced_weights(y[tr], np.ones(len(tr)), (0, 1)))
            p = model.predict_proba((x[te] - mean) / scale)[:, 1]
            w = _balanced_weights(y[te], np.ones(len(te)), (0, 1))
            losses.append(log_loss(y[te], p, sample_weight=w, labels=[0, 1]))
        loss = float(np.mean(losses))
        if loss < best_loss:
            best_c, best_loss = c, loss
    return best_c


def fit_heads(features, labels: pd.DataFrame, seeds=SEEDS) -> Heads:
    """Fit the cancer and subtype heads on ISIC 2019 training rows only. `features` and `labels` are aligned."""
    x = _as_matrix(features)
    _check_labels(x, labels)
    y = labels["y"].to_numpy(dtype=int)
    y_sub = np.array([SUBTYPES.index(s) for s in labels["subtype"]], dtype=int)
    codes = pd.factorize(labels["group"])[0]
    n_groups = int(codes.max()) + 1
    C = _select_c(x, y, codes)
    mean, scale = _fit_scale(x)
    xs = (x - mean) / scale
    binary, subtype = [], []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        multiplicity = np.bincount(rng.integers(0, n_groups, n_groups), minlength=n_groups)
        b, s = _fit_pair(xs, y, y_sub, multiplicity[codes].astype(float), C)
        binary.append(b)
        subtype.append(s)
    return Heads(C=C, seeds=tuple(seeds), mean=mean, scale=scale, binary=binary, subtype=subtype)


def out_of_fold(features, labels: pd.DataFrame, folds: int = CV_FOLDS, seeds=SEEDS) -> pd.DataFrame:
    """Every training row scored by a head fitted without its lesion (grouped folds). Columns: score, fold, group."""
    x = _as_matrix(features)
    _check_labels(x, labels)
    y = labels["y"].to_numpy(dtype=int)
    codes = pd.factorize(labels["group"])[0]
    cv = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=CV_SEED)
    score = np.full(len(x), np.nan)
    fold = np.full(len(x), -1, dtype=int)
    for k, (tr, te) in enumerate(cv.split(x, y, codes)):
        head = fit_heads(x[tr], labels.iloc[tr].reset_index(drop=True), seeds=seeds)
        score[te] = head.score(x[te])
        fold[te] = k
    return pd.DataFrame({"score": score, "fold": fold, "group": labels["group"].to_numpy()})


def join_features(features: pd.DataFrame, labels: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One-to-one join of a features table to label rows on image_id (review-10 H1).

    Returns the matched rows in label order and a report of every unmatched count. Duplicate image_ids on either
    side, or more than one pipeline_hash in the file, raise.
    """
    if "image_id" not in features.columns or "pipeline_hash" not in features.columns:
        raise ValueError("features need image_id and pipeline_hash columns")
    if features["image_id"].duplicated().any():
        raise ValueError(f"{int(features['image_id'].duplicated().sum())} duplicate image_id rows in features")
    if labels["image_id"].duplicated().any():
        raise ValueError("duplicate image_id in labels")
    hashes = sorted(features["pipeline_hash"].astype(str).unique())
    if len(hashes) != 1:
        raise ValueError(f"features carry {len(hashes)} pipeline hashes; expected one")
    merged = labels.merge(features, on="image_id", how="left", indicator=True, validate="one_to_one")
    matched = merged["_merge"] == "both"
    report = {
        "label_rows": int(len(labels)),
        "labels_without_features": int((~matched).sum()),
        "feature_rows": int(len(features)),
        "features_unmatched": int(len(features) - matched.sum()),
        "pipeline_hashes": hashes,
    }
    return merged.loc[matched].drop(columns="_merge").reset_index(drop=True), report


LEAK_LIMIT = 0.98  # plan Task 12: above this, look for a leak before celebrating
N_BOOT = 2000
BOOT_SEED = 0
TARGET_KEYS = ("dataset", "image_id", "group", "cluster_id", "split")


PRIMARY_RULE = "biopsy_rule_test"
SENSITIVITY_RULES = ("all_usable_test", "strict_confirmed_test")
DECISION = "2026-12-21-16 (PROVISIONAL: not yet confirmed by the supervisor)"


def one_per_group(df: pd.DataFrame) -> pd.DataFrame:
    """One image per duplicate cluster (`group`, decision 2026-12-21-09 ruling 4): the image whose sha256(image_id)
    is smallest (plan 6.1). Keyed on `group`, not `lesion_id`, so a group that spans two lesion IDs gives one row."""
    key = df["image_id"].map(lambda s: hashlib.sha256(str(s).encode("utf-8")).hexdigest())
    ordered = df.assign(_key=key).sort_values(["group", "_key"], kind="stable")
    chosen = ordered.drop_duplicates("group", keep="first").drop(columns="_key")
    return chosen.sort_index().reset_index(drop=True)


def binary_metrics(y, score, group, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """AUROC and AUPRC with percentile 95% bootstrap intervals. Rows are resampled one per group: a group that
    appears twice is refused, so the bootstrap unit is the duplicate cluster."""
    from sklearn.metrics import average_precision_score, roc_auc_score

    y = np.asarray(y, dtype=int)
    s = np.asarray(score, dtype=float)
    if pd.Series(np.asarray(group)).duplicated().any():
        raise ValueError("a group appears more than once; reduce to one row per group before the metrics")
    if len(np.unique(y)) < 2:
        raise ValueError("AUROC needs both classes")
    rng = np.random.default_rng(seed)
    aurocs, auprcs = [], []
    n = len(y)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        yb = y[idx]
        if yb.min() == yb.max():
            continue
        aurocs.append(roc_auc_score(yb, s[idx]))
        auprcs.append(average_precision_score(yb, s[idx]))
    a_lo, a_hi = np.percentile(aurocs, [2.5, 97.5])
    p_lo, p_hi = np.percentile(auprcs, [2.5, 97.5])
    return {
        "n": int(n),
        "positives": int(y.sum()),
        "auroc": float(roc_auc_score(y, s)),
        "auroc_ci95": [float(a_lo), float(a_hi)],
        "auprc": float(average_precision_score(y, s)),
        "auprc_ci95": [float(p_lo), float(p_hi)],
        "bootstrap_draws": len(aurocs),
    }


def check_not_leaking(auroc: float, limit: float = LEAK_LIMIT) -> None:
    if auroc > limit:
        raise RuntimeError(f"test AUROC {auroc:.4f} is above {limit}: look for a leak before reporting")


def isic_test_metrics(test: pd.DataFrame, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """ISIC test metrics under the three negative-set rules of decision 2026-12-21-16.

    Order: usable rows, then one image per group, then the rule. The primary rule is the biopsy rule (confirmed
    cancers plus all non-cancers). The other two are sensitivity analyses, reported beside it, never instead of it.
    """
    for col in ("image_id", "group", "y", "score", "usable_for", "confirmed"):
        if col not in test.columns:
            raise ValueError(f"ISIC test frame lacks {col!r}")
    if not all(isinstance(v, (bool, np.bool_)) for v in test["confirmed"]):
        raise ValueError("confirmed must hold real booleans; a string such as 'False' would read as True")
    usable = test[test["usable_for"] == "all"]
    mixed = usable[usable["y"].astype(int) == 1].groupby("group")["confirmed"].nunique()
    mixed = mixed[mixed > 1]
    if len(mixed):
        raise ValueError(f"cancer groups mix confirmed and unconfirmed images: {sorted(mixed.index)}; "
                         "one_per_group would choose by image order, not by the biopsy rule")
    one = one_per_group(usable)
    y = one["y"].to_numpy(dtype=int)
    confirmed = one["confirmed"].to_numpy(dtype=bool)
    keep_by_rule = {
        "all_usable_test": np.ones(len(one), dtype=bool),
        PRIMARY_RULE: (y == 0) | confirmed,
        "strict_confirmed_test": confirmed,
    }
    rules = {}
    for name, keep in keep_by_rule.items():
        part = one.loc[keep]
        rules[name] = binary_metrics(part["y"], part["score"], part["group"], n_boot=n_boot, seed=seed)
        check_not_leaking(rules[name]["auroc"])
    return {"primary": PRIMARY_RULE, "sensitivity": list(SENSITIVITY_RULES), "decision": DECISION, "rules": rules}


def target_scores(heads: Heads, frame: pd.DataFrame, feature_names: list[str]) -> pd.DataFrame:
    """Scores and subtype probabilities for target rows. Identifiers and scores only: no label columns."""
    x = frame[feature_names].to_numpy(dtype=np.float64)
    probs = heads.class_probs(x)
    out = frame[list(TARGET_KEYS)].reset_index(drop=True).copy()
    out["score"] = heads.score(x)
    for i, name in enumerate(SUBTYPES):
        out[f"p_{name}"] = probs[:, i]
    return out


def _versions() -> dict:
    import importlib.metadata as md
    import platform

    names = ["numpy", "pandas", "scikit-learn", "scipy", "pyarrow", "PyYAML", "Pillow"]
    return {"python": platform.python_version(), **{n: md.version(n) for n in names}}


def _sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    return digest.hexdigest()


def _splits_dir():
    return REPO_ROOT / "registry" / "splits"


def _read_sums(path) -> dict[str, str]:
    """name -> sha256 from a `<sha>  <name>` file. A repeated name is refused."""
    entries: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").split("\n"):
        parts = line.split()
        if len(parts) != 2:
            continue
        if parts[1] in entries:
            raise ValueError(f"{parts[1]} is listed twice in {path}")
        entries[parts[1]] = parts[0]
    return entries


def _registered_split_sha(path, sums_path=None) -> str:
    """Refuse a split file that is not listed in registry/splits/SHA256SUMS.txt, or whose sha256 differs (plan 6.1)."""
    from pathlib import Path

    sha = _sha256_file(path)
    sums_file = Path(sums_path) if sums_path is not None else _splits_dir() / "SHA256SUMS.txt"
    name = Path(path).name
    listed = _read_sums(sums_file)
    if name not in listed:
        raise ValueError(f"{name} is not listed in {sums_file}; a split file must be registered")
    if listed[name] != sha:
        raise ValueError(f"{path} sha256 {sha} does not match the registered {listed[name]}")
    return sha


def registered_target_sha(dataset: str, path, sums_path=None, draws_path=None) -> str:
    """A target split CSV must match its name in SHA256SUMS.txt and its `<dataset>/draw_000` line in
    target_draws.sha256. Both must exist; a missing entry raises."""
    from pathlib import Path

    sha = _registered_split_sha(path, sums_path)
    draws_file = Path(draws_path) if draws_path is not None else _splits_dir() / "target_draws.sha256"
    key = f"{dataset}/draw_000"
    draws = _read_sums(draws_file)
    if key not in draws:
        raise ValueError(f"{key} is not listed in {draws_file}")
    if draws[key] != sha:
        raise ValueError(f"{path} sha256 {sha} does not match {key} in {draws_file} ({draws[key]})")
    return sha


def write_scores(frame: pd.DataFrame, path, pipeline_hash: str) -> str:
    """Write a score table with one pipeline_hash column (R12 follow-up 2). Returns the file's sha256."""
    table = frame.copy()
    table["pipeline_hash"] = pipeline_hash
    table.to_parquet(path, index=False)
    return _sha256_file(path)


def require_same_hash(expected: str, found: list[str], dataset: str) -> None:
    """Target features must carry the ISIC features' pipeline_hash, or a label could bind to the wrong pipeline."""
    if list(found) != [expected]:
        raise ValueError(f"{dataset} features carry pipeline_hash {list(found)}; the ISIC features carry {expected}")


def read_scores(path, expected_hash: str) -> pd.DataFrame:
    """Read a score parquet, refusing it unless every row carries exactly `expected_hash` (R12 follow-up 2)."""
    table = pd.read_parquet(path)
    if "pipeline_hash" not in table.columns:
        raise ValueError(f"{path} has no pipeline_hash column")
    found = sorted(table["pipeline_hash"].astype(str).unique())
    if found != [expected_hash]:
        raise ValueError(f"{path} carries pipeline_hash {found}; expected [{expected_hash}]")
    return table


def _refuse_other_versions(out) -> None:
    """A reused output dir must have been written under the running library versions. Versions are recorded, never
    hashed (review-10 M3), so a change is refused here instead of silently reused (R12 cycle 2 LOW)."""
    import json
    from pathlib import Path

    previous = Path(out) / "manifest.json"
    if not previous.exists():
        return
    recorded = json.loads(previous.read_text(encoding="utf-8")).get("runtime")
    if recorded != _versions():
        raise ValueError(f"{out} was written under other library versions ({recorded}); refusing to reuse it")


def run(rung: str, features_path, isic_split, raw_root, out_dir, targets: list[tuple[str, str, str]]) -> dict:
    """Fit on ISIC train, score ISIC calib and test, score each target split (no target labels are read)."""
    import json
    from pathlib import Path

    from triage.data.splits import _load_isic_api
    from triage.data.labels import harmonise

    _refuse_other_versions(out_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    split_sha = _registered_split_sha(isic_split)
    split = pd.read_csv(isic_split, dtype=str, keep_default_na=False)
    harm = harmonise("isic2019", _load_isic_api(Path(raw_root), "65"))
    keep = ["image_id", "lesion_id", "subtype", "y", "usable_for", "confirmed"]
    labels = split.merge(harm[keep], on="image_id", how="left", suffixes=("", "_api"),
                         validate="one_to_one", indicator=True)
    if (labels["_merge"] != "both").any():
        raise ValueError(f"{int((labels['_merge'] != 'both').sum())} ISIC split rows have no harmonised label")
    if (labels["lesion_id"] != labels["lesion_id_api"]).any():
        raise ValueError("split lesion_id disagrees with the API lesion_id")
    labels = labels.drop(columns=["_merge", "lesion_id_api"])
    labels["y"] = labels["y"].astype(int)
    feats = pd.read_parquet(features_path)
    names = [c for c in feats.columns if c not in FEATURE_META]
    joined, report = join_features(feats, labels)
    if report["labels_without_features"]:
        raise ValueError(f"{report['labels_without_features']} ISIC split rows have no features")
    x = joined[names].to_numpy(dtype=np.float64)
    is_train = (joined["split"] == TRAIN_SPLIT).to_numpy()
    heads = fit_heads(x[is_train], joined.loc[is_train].reset_index(drop=True), seeds=SEEDS)
    scored = joined[joined["split"].isin(["calib", "test"])].reset_index(drop=True)
    isic_scores = target_scores(heads, scored, names)
    for col in ("subtype", "y", "usable_for", "lesion_id", "confirmed"):
        isic_scores[col] = scored[col].to_numpy()
    pipeline = report["pipeline_hashes"][0]
    score_files = {}
    for split_name in ("calib", "test"):
        part = isic_scores[isic_scores["split"] == split_name]
        name = f"isic2019_{split_name}.parquet"
        score_files[name] = write_scores(part, out / name, pipeline)
    test = isic_scores[isic_scores["split"] == "test"]
    metrics = isic_test_metrics(test)
    target_reports = {}
    for dataset, split_csv, features_csv in targets:
        target_sha = registered_target_sha(dataset, split_csv)
        tsplit = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
        tfeats = pd.read_parquet(features_csv)
        if [c for c in names if c not in tfeats.columns]:
            raise ValueError(f"{dataset} features lack the ISIC feature columns")
        tjoined, treport = join_features(tfeats, tsplit)
        require_same_hash(pipeline, treport["pipeline_hashes"], dataset)
        if tjoined.empty:
            raise ValueError(f"no {dataset} rows matched their features")
        scores = target_scores(heads, tjoined, names)
        name = f"{dataset}_draw0.parquet"
        score_files[name] = write_scores(scores, out / name, pipeline)
        target_reports[dataset] = {**treport, "split_sha256": target_sha,
                                   "features": str(features_csv)}
    results = {"rung": rung, "primary_metric": PRIMARY_RULE, "sensitivity_metrics": list(SENSITIVITY_RULES),
               "c": heads.C, "seeds": list(SEEDS), "isic_split_sha256": split_sha,
               "features": str(features_path), "pipeline_hash": pipeline,
               "join": report, "train_rows": int(is_train.sum()), "metrics": metrics,
               "targets": target_reports}
    manifest = {"rung": rung, "pipeline_hash": results["pipeline_hash"], "head_fingerprint": heads.fingerprint(),
                "isic_split_sha256": split_sha, "seeds": list(SEEDS), "c": heads.C,
                "c_grid": list(C_GRID), "git_commit": os.environ.get("TRIAGE_GIT_COMMIT", "unknown"),
                "runtime": _versions(), "score_files_sha256": score_files}
    (out / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return results


def main(argv: list[str] | None = None) -> int:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Task 12 heads: fit on ISIC train, score ISIC and targets.")
    parser.add_argument("--rung", required=True)
    parser.add_argument("--features", required=True, type=Path)
    parser.add_argument("--isic-split", required=True, type=Path)
    parser.add_argument("--raw-root", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--target", nargs=3, action="append", default=[],
                        metavar=("DATASET", "SPLIT_CSV", "FEATURES_PARQUET"))
    args = parser.parse_args(argv)
    res = run(args.rung, args.features, args.isic_split, args.raw_root, args.out_dir, args.target)
    block = res["metrics"]
    for key in [block["primary"], *block["sensitivity"]]:
        label = "PRIMARY" if key == block["primary"] else "SENSITIVITY"
        m = block["rules"][key]
        print(f"ISIC {res['rung']} {label} {key} n={m['n']} pos={m['positives']} "
              f"AUROC={m['auroc']:.4f} [{m['auroc_ci95'][0]:.4f}, {m['auroc_ci95'][1]:.4f}] "
              f"AUPRC={m['auprc']:.4f} [{m['auprc_ci95'][0]:.4f}, {m['auprc_ci95'][1]:.4f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
