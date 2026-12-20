"""Inference helpers and the lesion-cluster bootstrap (plan 3.5, Task 6).

P-value conventions (all use the (1 + count) / (n + 1) form):
- one_sided_p(s):  "effect > 0".  p = (1 + #(s <= 0)) / (n + 1)
- noninf_p(s, m):  "effect < m".  p = (1 + #(s >= m)) / (n + 1)
- two_sided_p(s):  min(1, 2 * min(one-sided p for "> 0", one-sided p for "< 0")).
- tost_p(s, m):    two one-sided tests against +/- m. Returns max(p for "> -m", p for "< +m"),
                   where p for "> -m" = (1 + #(s <= -m)) / (n + 1) and p for "< +m" = noninf_p(s, m).
- h2_p:            max of the mix and repair p-values, because H2 claims both parts.
"""
from __future__ import annotations

import numpy as np


def _samples(samples) -> np.ndarray:
    s = np.asarray(samples, dtype=float)
    if s.ndim != 1 or len(s) == 0:
        raise ValueError("samples must be a non-empty 1-D array")
    if np.any(np.isnan(s)):
        raise ValueError("samples contain NaN")
    return s


def one_sided_p(samples) -> float:
    s = _samples(samples)
    return float((1 + np.count_nonzero(s <= 0)) / (len(s) + 1))


def two_sided_p(samples) -> float:
    s = _samples(samples)
    n = len(s)
    lower = (1 + np.count_nonzero(s <= 0)) / (n + 1)
    upper = (1 + np.count_nonzero(s >= 0)) / (n + 1)
    return float(min(1.0, 2 * min(lower, upper)))


def noninf_p(samples, margin: float = 0.01) -> float:
    s = _samples(samples)
    return float((1 + np.count_nonzero(s >= margin)) / (len(s) + 1))


def tost_p(samples, margin: float = 0.01) -> float:
    s = _samples(samples)
    n = len(s)
    p_above_lower = (1 + np.count_nonzero(s <= -margin)) / (n + 1)
    p_below_upper = (1 + np.count_nonzero(s >= margin)) / (n + 1)
    return float(max(p_above_lower, p_below_upper))


def holm(p: dict) -> dict:
    keys = list(p)
    m = len(keys)
    order = sorted(keys, key=lambda k: p[k])
    out: dict = {}
    running = 0.0
    for rank, k in enumerate(order):
        adjusted = min(1.0, (m - rank) * float(p[k]))
        running = max(running, adjusted)
        out[k] = running
    return {k: out[k] for k in keys}


def h2_p(p_mix: float, p_repair: float) -> float:
    return float(max(p_mix, p_repair))


def _is_missing(x) -> bool:
    return x is None or (isinstance(x, (float, np.floating)) and np.isnan(x))


def h2_verdict(p_holm: float, mix_low: float, mix_high: float) -> str:
    if _is_missing(p_holm):
        raise ValueError("p_holm is missing (NaN or None)")
    if p_holm < 0.05:
        return "supported"
    if mix_high < 0:
        return "mix_made_safer"
    if mix_low > 0:
        return "repair_not_shown"
    return "not_shown"


def h1_verdict(p_holm: float, paired_low: float) -> str:
    if _is_missing(p_holm):
        raise ValueError("p_holm is missing (NaN or None)")
    if _is_missing(paired_low):
        raise ValueError("paired_low is missing (NaN or None)")
    if p_holm < 0.05:
        return "breaks_camera" if paired_low > 0 else "breaks_cause_unclear"
    return "not_shown"


def _cluster_index_groups(df, cluster: str, name: str) -> list[np.ndarray]:
    if cluster not in df.columns:
        raise ValueError(f"{name} is missing column {cluster!r}")
    for col in ("score", "y"):
        if col not in df.columns:
            raise ValueError(f"{name} is missing column {col!r}")
    keys = df[cluster].to_numpy()
    if any(k is None or (isinstance(k, float) and np.isnan(k)) for k in keys):
        raise ValueError(f"{name} has missing cluster ids; nothing is dropped silently")
    y = df["y"].to_numpy()
    if not np.all(np.isin(y, [0, 1])):
        raise ValueError(f"{name} has labels other than 0 and 1")
    score = df["score"].to_numpy(dtype=float)
    if np.any(np.isnan(score)):
        raise ValueError(f"{name} has NaN scores")
    _, inverse = np.unique(keys, return_inverse=True)
    inverse = np.asarray(inverse).reshape(-1)
    order = np.argsort(inverse, kind="stable")
    counts = np.bincount(inverse)
    return np.split(order, np.cumsum(counts)[:-1])


def _draw_rows(rng: np.random.Generator, groups: list[np.ndarray]) -> np.ndarray:
    k = len(groups)
    picks = rng.integers(0, k, size=k)
    return np.concatenate([groups[p] for p in picks])


def bootstrap(calib, target, stat, cluster: str = "lesion_id", n_boot: int = 2000,
              seed: int = 0, fit=None) -> np.ndarray:
    """Cluster bootstrap that refits the threshold in every round.

    Each round: resample calibration clusters (all rows of each drawn cluster); refit
    lam = fit(scores of resampled calibration rows with y == 1); resample target clusters;
    append stat(lam, target_resample). Uses np.random.default_rng(seed).

    Callers MUST pass a lesion-level cluster column (lesion_id by default). Resampling rows
    instead of lesions would understate the interval.
    """
    if fit is None:
        from triage.guarantee.threshold import fit_threshold as fit  # lazy import
    if n_boot < 1:
        raise ValueError("n_boot must be at least 1")
    for name, df in (("calib", calib), ("target", target)):
        if cluster not in df.columns:
            raise ValueError(f"{name} is missing the cluster column {cluster!r}")
    c_groups = _cluster_index_groups(calib, cluster, "calib")
    t_groups = _cluster_index_groups(target, cluster, "target")
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot, dtype=float)
    for r in range(n_boot):
        cal_rows = _draw_rows(rng, c_groups)
        cal = calib.iloc[cal_rows]
        pos = cal["score"].to_numpy(dtype=float)[cal["y"].to_numpy() == 1]
        lam = float(fit(pos))
        tgt_rows = _draw_rows(rng, t_groups)
        tgt = target.iloc[tgt_rows].reset_index(drop=True)
        out[r] = float(stat(lam, tgt))
    return out
