"""Saerens-Latinne-Decaestecker EM prior estimation and cancer-mix rescaling (plan.md 3.2, Task 5).

estimate_mix_em adjusts the 8-class prior of a target population from unlabelled
posteriors that were produced under a known source prior. It is only as good as the
assumption that the class-conditional score distributions are the same in source and
target (label shift). The repair in reweight.py then uses the estimate as a plug-in.
"""

from __future__ import annotations

import numpy as np

# Class order of plan.md 3.2.
CLASSES: tuple[str, ...] = ("MEL", "BCC", "SCC", "AK", "NEV", "BKL", "DF", "VASC")
N_CLASSES = len(CLASSES)
_ROW_SUM_TOL = 1e-6


def _check_probs(name: str, probs: np.ndarray, *, need_rows: bool) -> np.ndarray:
    arr = np.asarray(probs, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != N_CLASSES:
        raise ValueError(f"{name} must have shape (n, {N_CLASSES}), got {arr.shape}")
    if need_rows and arr.shape[0] == 0:
        raise ValueError(f"{name} is empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be finite")
    if np.any(arr < 0.0):
        raise ValueError(f"{name} must be non-negative")
    if arr.shape[0] and np.max(np.abs(arr.sum(axis=1) - 1.0)) > _ROW_SUM_TOL:
        raise ValueError(f"each row of {name} must sum to 1 within {_ROW_SUM_TOL}")
    return arr


def estimate_mix_em(
    source_probs: np.ndarray,
    target_probs: np.ndarray,
    source_mix: np.ndarray,
    max_iter: int = 1000,
    tol: float = 1e-6,
) -> np.ndarray:
    """EM estimate of the 8-class target prior (Saerens, Latinne and Decaestecker 2002).

    source_probs is (n_s, 8). It is checked for shape and validity only; the source
    priors are taken from source_mix. target_probs is (n_t, 8): posteriors under the
    source prior. Starting from pi = source_mix, each step reweights every posterior by
    pi / source_mix, renormalises the rows and sets pi to the mean posterior. It stops
    when the largest change in pi is below tol and returns the final pi.

    Raises RuntimeError if the change is still at least tol after max_iter steps.
    Nothing is returned silently in that case.
    """
    _check_probs("source_probs", source_probs, need_rows=False)
    tgt = _check_probs("target_probs", target_probs, need_rows=True)
    prior = np.asarray(source_mix, dtype=float)
    if prior.shape != (N_CLASSES,):
        raise ValueError(f"source_mix must have length {N_CLASSES}, got shape {prior.shape}")
    if not np.all(np.isfinite(prior)) or np.any(prior <= 0.0):
        raise ValueError("source_mix must be strictly positive (EM divides by it)")
    if abs(float(prior.sum()) - 1.0) > 1e-9:
        raise ValueError(f"source_mix must sum to 1 within 1e-9, got {float(prior.sum())!r}")

    pi = prior.copy()
    for _ in range(max_iter):
        weights = pi / prior
        adjusted = tgt * weights[None, :]
        adjusted = adjusted / adjusted.sum(axis=1, keepdims=True)
        new = adjusted.mean(axis=0)
        change = float(np.max(np.abs(new - pi)))
        pi = new
        if change < tol:
            return pi
    raise RuntimeError(f"EM did not converge within max_iter={max_iter} (tol={tol})")


def cancer_mix(pi8: np.ndarray, cancer_idx: tuple[int, int, int] = (0, 1, 2)) -> dict[str, float]:
    """Rescale the three cancer classes of an 8-class prior to sum to 1."""
    pi = np.asarray(pi8, dtype=float)
    if pi.shape != (N_CLASSES,):
        raise ValueError(f"pi8 must have length {N_CLASSES}, got shape {pi.shape}")
    idx = tuple(int(i) for i in cancer_idx)
    if len(idx) != 3 or len(set(idx)) != 3 or any(not (0 <= i < N_CLASSES) for i in idx):
        raise ValueError(f"cancer_idx must be three distinct class indices, got {cancer_idx!r}")
    mass = float(pi[list(idx)].sum())
    if not mass > 0.0:
        raise ValueError("no cancer mass in pi8")
    return {CLASSES[i]: float(pi[i]) / mass for i in idx}
