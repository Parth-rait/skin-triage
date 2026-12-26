"""Compute for the real figures F3, F4, F11, F12 (ISIC 2019) and F13 (MILK10k features). Task 14B, stage 1b.

Rules:
- Score files are read only through heads.read_scores, with the expected pipeline hash passed in by the caller.
- A target score file (name starts with milk10k or padufes20, or any row's dataset is a target) is refused until the
  tag prereg-v1 exists in the repository. The name is checked before the file is read.
- Negatives follow provisional decision 2026-12-21-16 (the biopsy rule): confirmed cancers plus all non-cancers.
  Every referral rate uses these rows; captions name the rule. Sensitivity rules are not drawn here.
- Thresholds come only from triage.guarantee (fit_threshold, tolerated_misses); intervals only from triage.stats
  (wilson). Nothing here re-implements them.
- F4 follows provisional decision 2026-12-23-17: 200 repeats over one pool, halves by group, the threshold from the
  calibration half, and the exact expected share of repeats above beta (negative hypergeometric; no approximation).
- F12 selects ISIC test CANCERS missed at the ISIC calibration threshold. Selection only: no image is read here.
- No dataset is hard-coded to a score version. Paths and hashes are arguments.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from triage.config import load_study
from triage.figures import guard
from triage.figures.plots import REPO_ROOT, _prereg_tag_exists
from triage.guarantee.threshold import fit_threshold, tolerated_misses
from triage.scoring.heads import one_per_group, read_scores
from triage.stats.intervals import wilson

ISIC = "isic2019"
TARGET_DATASETS = ("milk10k", "padufes20")
TARGET_PREFIXES = ("milk10k", "padufes20")
SEED_ROOT = 20261220  # decision 2026-12-23-17 and the calibration seed family
F4_STREAM = 4
UMAP_SEED = 20261220
N_REPEATS = 200
SCORE_REQUIRED = ("image_id", "group", "split", "dataset", "usable_for", "y", "subtype", "confirmed", "score")
FEATURE_COLUMNS = re.compile(r"^(image_id|pipeline_hash|archive|f\d+)$")  # ruling F-3: an allowlist, nothing else
RULE = "biopsy rule (decision 2026-12-21-16): confirmed cancers plus all non-cancers"


# Every refusal is the shared guard's error (review-14 final review: one guard for every route).
ComputeError = guard.GuardError


def _require_tag(repo_root, reason: str) -> None:
    if not _prereg_tag_exists(Path(repo_root)):
        raise ComputeError(f"{reason} is a target dataset: refused until the tag prereg-v1 exists (registration)")


def _dataset_names_in_file(path) -> set[str]:
    """The dataset column alone, read before any score is parsed (review-14 final review, ruling 8)."""
    import pyarrow.parquet as pq

    try:
        column = pq.read_table(path, columns=["dataset"]).column("dataset")
    except (KeyError, ValueError) as err:
        raise ComputeError(f"{Path(path).name} has no readable dataset column; nothing is read") from err
    return {str(v).strip().lower() for v in column.to_pylist()}


def load_isic_scores(path, expected_hash: str, repo_root=REPO_ROOT) -> pd.DataFrame:
    """Read an ISIC score table through the shared guard: the name, then the dataset column, then the scores.

    Every ISIC row must be in the registered split file with the same split (ruling 9). Target rows are read only when
    the tag exists (the guard decides); DDI and MIDAS never are."""
    name = Path(path).name
    guard.refuse_ddi_name(name, "ISIC loader (file name)")
    if any(prefix in name.lower() for prefix in TARGET_PREFIXES):  # ruling F-7: anywhere in the name
        _require_tag(repo_root, f"file {name}")
    guard.dataset_refusals(_dataset_names_in_file(path), "ISIC loader",
                           allow_targets=guard.tag_present(repo_root))  # refused before any score is read
    table = read_scores(path, expected_hash)
    if "dataset" not in table.columns:
        raise ComputeError(f"{name} has no dataset column; the ISIC loader cannot tell its rows")
    missing = [c for c in SCORE_REQUIRED if c not in table.columns]
    if missing:
        raise ComputeError(f"score table lacks columns {missing}")
    guard.refuse_ddi_ids(table["image_id"], "ISIC loader")
    repeated = table["image_id"][table["image_id"].duplicated()].astype(str).tolist()
    if repeated:  # re-review of cd87abd, ruling 4: one row per image; a repeated id is never picked silently
        raise ComputeError(f"{name} has duplicate image_id rows ({len(repeated)}, e.g. {repeated[:3]}); "
                           "one row per image")
    isic = table[table["dataset"].astype(str).str.strip().str.lower() == ISIC]
    if not isic.empty:
        guard.require_registered(isic["image_id"], isic["split"], repo_root, where="ISIC loader")
    return table


def load_features(path, expected_hash: str, repo_root=REPO_ROOT) -> pd.DataFrame:
    """Read a feature table. Only the allowlisted columns (image_id, pipeline_hash, archive, f0..fN) may appear, so no
    score, label or other column can reach the UMAP (ruling F-3). The target-file rule applies to score files."""
    guard.refuse_ddi_name(Path(path).name, "feature loader (file name)")
    table = read_scores(path, expected_hash)
    if "image_id" in table.columns:
        guard.refuse_ddi_ids(table["image_id"], "feature loader")
    bad = sorted(str(c) for c in table.columns if not FEATURE_COLUMNS.match(str(c)))
    if bad:
        raise ComputeError(f"feature table has columns outside the allowlist {bad}: features only, no scores or labels")
    return table


def _usable_one_per_group(df: pd.DataFrame) -> pd.DataFrame:
    usable = df[df["usable_for"] == "all"]
    if not all(isinstance(v, (bool, np.bool_)) for v in usable["confirmed"]):
        raise ComputeError("confirmed must hold real booleans")
    return one_per_group(usable)


def _refuse_other_datasets(df: pd.DataFrame) -> None:
    """Ruling F-2 and review-14 final review ruling 3: the shared guard refuses other datasets first, never dropping them."""
    guard.require_isic_rows(df, "ISIC computation")


def biopsy_rows(df: pd.DataFrame, split: str) -> pd.DataFrame:
    """ISIC rows of one split under the biopsy rule (one image per group)."""
    _refuse_other_datasets(df)
    rows = _usable_one_per_group(df[df["split"] == split])
    return rows[(rows["y"].astype(int) == 0) | rows["confirmed"].astype(bool)].reset_index(drop=True)


def calibration_threshold(calib: pd.DataFrame) -> float:
    """Threshold from confirmed calibration cancers only. Under n_min cancers: -inf (refer everyone)."""
    cfg = load_study()
    guard.require_isic_rows(calib, "calibration_threshold")  # S7, S8: other datasets refused before any threshold
    rows = _usable_one_per_group(calib)
    cancers = rows[(rows["y"].astype(int) == 1) & rows["confirmed"].astype(bool)]
    if len(cancers) < cfg.n_min:
        return -math.inf
    return fit_threshold(cancers["score"].to_numpy(dtype=float), beta=cfg.beta, delta=cfg.delta)


def f3_table(test: pd.DataFrame, grid=None) -> pd.DataFrame:
    """Miss rate and referral rate against threshold, ISIC test, biopsy rule. Wilson 95% intervals."""
    rows = biopsy_rows(test, "test")
    cancers = rows[rows["y"].astype(int) == 1]
    if grid is None:
        grid = np.round(np.linspace(0.0, 1.0, 101), 2)
    out = []
    n_c, n_r = len(cancers), len(rows)
    for t in grid:
        misses = int((cancers["score"] < t).sum())
        refs = int((rows["score"] >= t).sum())
        ml, mh = wilson(misses, n_c)
        rl, rh = wilson(refs, n_r)
        out.append({
            "threshold": float(t), "n_cancers": n_c, "misses": misses, "miss_rate": misses / n_c,
            "miss_low": ml, "miss_high": mh, "n_rows": n_r, "n_negatives": n_r - n_c,
            "referrals": refs, "referral_rate": refs / n_r, "referral_low": rl, "referral_high": rh,
        })
    return pd.DataFrame(out)


def exact_miss_probability(k: int, n_cal: int, n_eval: int, r: int) -> float:
    """P(K = k): evaluation cancers scoring below the calibration threshold, for exchangeable scores.

    The threshold is the (r+1)-th smallest of n_cal calibration cancers. Ranking all N = n_cal + n_eval cancers,
    the position j of that threshold has P(j) = C(j-1, r) C(N-j, n_cal-r-1) / C(N, n_cal), and K = j - 1 - r.
    """
    if r < 0:  # refer everyone: nothing is missed
        return 1.0 if k == 0 else 0.0
    if not (0 <= k <= n_eval and n_cal - r - 1 >= 0):
        return 0.0
    big_n = n_cal + n_eval
    return math.comb(k + r, r) * math.comb(big_n - k - r - 1, n_cal - r - 1) / math.comb(big_n, n_cal)


def _pool(calib: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    _refuse_other_datasets(calib)
    _refuse_other_datasets(test)
    rows = _usable_one_per_group(pd.concat([calib, test], ignore_index=True))
    return rows[(rows["y"].astype(int) == 0) | rows["confirmed"].astype(bool)].reset_index(drop=True)


def _binom_cdf(r: int, n: int, p: float) -> float:
    """P(Binomial(n, p) <= r). Zero when r < 0."""
    if r < 0:
        return 0.0
    return sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(min(r, n) + 1))


def f4_repeats(calib: pd.DataFrame, test: pd.DataFrame, repeats: int = N_REPEATS):
    """Decision 2026-12-23-17 (revision 1). Returns (per-repeat table, summary).

    Three numbers: the observed share of repeats whose measured miss rate is above beta; the share expected by
    chance for those measured rates (exact); and the design figure, P(Binomial(n, beta) <= r), the chance that the
    TRUE miss rate exceeds beta, at most delta by construction. Tied cancer scores are counted in the summary.
    """
    cfg = load_study()
    beta = cfg.beta
    rows = _pool(calib, test)
    pool_cancers = rows[(rows["y"].astype(int) == 1) & rows["confirmed"].astype(bool)]
    tied = int(pool_cancers["score"].duplicated(keep=False).sum())  # cancers whose score another cancer shares
    groups = np.array(sorted(rows["group"].unique()))
    table = []
    for r in range(repeats):
        rng = np.random.default_rng(np.random.SeedSequence([SEED_ROOT, F4_STREAM, r]))
        perm = rng.permutation(len(groups))
        half = len(groups) // 2
        cal_groups = set(groups[perm[:half]])
        in_cal = rows["group"].isin(cal_groups)
        cal, ev = rows[in_cal], rows[~in_cal]
        if cal.empty or ev.empty or set(cal["group"]) & set(ev["group"]):
            raise ComputeError("F4 halves must be non-empty and disjoint")
        thr = calibration_threshold(cal)
        n_c = int(((cal["y"].astype(int) == 1) & cal["confirmed"].astype(bool)).sum())
        ev_c = ev[(ev["y"].astype(int) == 1) & ev["confirmed"].astype(bool)]
        n_e = len(ev_c)
        if n_e == 0:
            raise ComputeError("F4 evaluation half has no confirmed cancers")
        misses = int((ev_c["score"] < thr).sum()) if math.isfinite(thr) else 0
        r_tol = tolerated_misses(n_c, beta=beta, delta=cfg.delta) if n_c > 0 else -1
        expected = sum(exact_miss_probability(k, n_c, n_e, r_tol) for k in range(n_e + 1) if k / n_e > beta)
        table.append({
            "repeat": r, "n_cal_cancers": n_c, "n_eval_cancers": n_e, "n_eval": n_e, "misses": misses,
            "miss_rate": misses / n_e, "referral_rate": float((ev["score"] >= thr).mean()),
            "expected_above_beta": expected,
            "design_above_beta": _binom_cdf(r_tol, n_c, beta),  # P(Binomial(n, beta) <= r): at most delta
        })
    frame = pd.DataFrame(table)
    summary = {
        "n_repeats": repeats, "beta": beta, "rule": RULE, "pool_cancers": int((rows["y"].astype(int) == 1).sum()),
        "pool_rows": len(rows), "tied_cancer_scores": tied,
        "observed_share_above_beta": float((frame["miss_rate"] > beta).mean()),
        "expected_share_above_beta": float(frame["expected_above_beta"].mean()),
        "design_share_above_beta": float(frame["design_above_beta"].mean()),
    }
    return frame, summary


def f11_table(test: pd.DataFrame, bins: int = 10) -> pd.DataFrame:
    """Predicted against observed cancer rate by score quantile, ISIC test, biopsy rule. Wilson intervals."""
    rows = biopsy_rows(test, "test")
    binned = pd.qcut(rows["score"], q=bins, duplicates="drop")
    if len(binned.cat.categories) < 2:  # ruling F-4: one bin is not a reliability curve
        raise ComputeError(f"F11 needs at least two score bins; the scores give {len(binned.cat.categories)}")
    out = []
    for _, g in rows.groupby(binned, observed=True):
        n = len(g)
        events = int(g["y"].astype(int).sum())
        low, high = wilson(events, n)
        out.append({"dataset": ISIC, "predicted": float(g["score"].mean()), "observed": events / n,
                    "low": low, "high": high, "n": n})
    table = pd.DataFrame(out)
    if int(table["n"].sum()) != len(rows):
        raise ComputeError("F11 bin counts do not add up to every biopsy-rule row")
    # Ruling 2 (round 6): the row count is written by compute into every row, so make.py reads it and never sums bins.
    table["rows_in_dataset"] = len(rows)
    table.attrs["n_rows"] = {ISIC: len(rows)}
    return table


def f12_missed(test: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Per-image list of ISIC test CANCERS below the calibration threshold. Cluster only; never committed."""
    rows = biopsy_rows(test, "test")
    cancers = rows[rows["y"].astype(int) == 1]
    missed = cancers[cancers["score"] < threshold]
    return missed[["image_id", "group", "subtype", "score"]].reset_index(drop=True)


def f12_counts(test: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Aggregate per cancer type: n cancers, misses (0 for a group under n_min), interval. Safe to commit."""
    n_min = load_study().n_min
    rows = biopsy_rows(test, "test")
    cancers = rows[rows["y"].astype(int) == 1]
    out = []
    for sub, g in cancers.groupby("subtype"):
        n = len(g)
        refer_all = n < n_min  # a note only: the misses of a small type are counted, never zeroed
        misses = int((g["score"] < threshold).sum())
        low, high = wilson(misses, n)
        out.append({"subtype": sub, "n_cancers": n, "n_missed": misses, "miss_rate": misses / n,
                    "miss_low": low, "miss_high": high, "refer_all": refer_all})
    return pd.DataFrame(out)


def umap_coordinates(features: pd.DataFrame, seed: int = UMAP_SEED) -> pd.DataFrame:
    """Two-dimensional UMAP of the feature columns with a fixed seed. Descriptive only."""
    import umap  # lazily: umap-learn is installed on the cluster, not in the project venv

    if "image_id" not in features.columns:
        raise ComputeError("features need image_id")
    x_cols = [c for c in features.columns if c not in ("image_id", "pipeline_hash", "archive")]
    x = features[x_cols].to_numpy(dtype=np.float64)
    emb = umap.UMAP(n_components=2, n_neighbors=15, min_dist=0.1, random_state=seed).fit_transform(x)
    return pd.DataFrame({"image_id": features["image_id"].to_numpy(), "umap1": emb[:, 0], "umap2": emb[:, 1]})


def camera_counts(cameras: pd.Series) -> pd.DataFrame:
    counts = cameras.astype(str).value_counts()
    return pd.DataFrame({"camera": counts.index, "n": counts.to_numpy()}).sort_values("camera").reset_index(drop=True)


def write_results(results_dir, tables: dict) -> dict:
    """Write aggregate tables as CSV and record their sha256 in `SHA256SUMS.txt` (other entries are kept).

    `make figures` checks these sums before it draws anything. Per-image tables must never be passed here.
    """
    import hashlib

    for name, table in tables.items():  # every name and column is checked before anything is written
        guard.result_name_ok(name)
        guard.result_columns_ok(table, name)
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    sums_path = results_dir / "SHA256SUMS.txt"
    recorded: dict[str, str] = {}
    if sums_path.exists():
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                digest, _, name = line.strip().partition(" ")
                recorded[name.strip()] = digest
    written = {}
    for name, table in tables.items():
        if not name.endswith(".csv"):
            raise ComputeError(f"result tables are CSV: {name}")
        path = results_dir / name
        table.to_csv(path, index=False, float_format="%.10g")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        recorded[name] = digest
        written[name] = digest
    sums_path.write_text("".join(f"{recorded[n]}  {n}\n" for n in sorted(recorded)), encoding="utf-8")
    return written
