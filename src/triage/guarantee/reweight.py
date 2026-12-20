"""Mix-reweighted threshold (plan.md 3.5, Task 5).

fit_reweighted walks a fixed grid of thresholds and keeps the highest one whose
mix-weighted Clopper-Pearson upper bound on the miss rate stays within beta.
make_reweighted_artifact wraps that into a CalibrationArtifact.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.special import expit

from triage.guarantee.threshold import cp_upper
from triage.records import CalibrationArtifact

# Fixed before any data is seen: even in log-odds (plan.md Task 5).
GRID = expit(np.linspace(-12.0, 12.0, 2401))


def _validate(pos_by_type: dict[str, np.ndarray], target_mix: dict[str, float]) -> dict[str, np.ndarray]:
    if set(target_mix) != set(pos_by_type):
        raise ValueError(
            f"target_mix keys {sorted(target_mix)} must equal score keys {sorted(pos_by_type)}"
        )
    values = np.array([float(target_mix[s]) for s in sorted(target_mix)], dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("target_mix values must be finite")
    if np.any(values < 0.0):
        raise ValueError("target_mix values must be non-negative")
    if abs(float(values.sum()) - 1.0) > 1e-9:
        raise ValueError(f"target_mix must sum to 1 within 1e-9, got {float(values.sum())!r}")
    scores: dict[str, np.ndarray] = {}
    for s in sorted(pos_by_type):
        arr = np.asarray(pos_by_type[s], dtype=float)
        if arr.ndim != 1:
            raise ValueError(f"scores for {s!r} must be one-dimensional")
        if np.any(np.isnan(arr)):
            raise ValueError(f"scores for {s!r} contain NaN")
        scores[s] = arr
    return scores


def _cp_table(n: int, alpha: float) -> np.ndarray:
    """cp_upper(k, n, alpha) for every k = 0..n. Built by calling cp_upper itself."""
    return np.array([cp_upper(k, n, alpha) for k in range(n + 1)], dtype=float)


def fit_reweighted(
    pos_by_type: dict[str, np.ndarray],
    target_mix: dict[str, float],
    beta: float = 0.05,
    delta: float = 0.10,
) -> float:
    """Highest grid threshold whose mix-weighted per-type upper bound is at most beta.

    The walk goes from low to high and stops at the first failing grid point, so the
    result is the last passing point before that failure. Returns -inf when the very
    first grid point already fails (refer everyone). Misses for a type are the scores
    strictly below the threshold, as in plan.md 3.4.

    Guarantee (registry/decisions/2026-12-20-05-reweighted-guarantee-proof.md, a
    fixed-sequence argument after Bates et al. 2021, "Learn then Test"; awaiting D8
    confirmation by the human statistics reviewer). Assume (a) target_mix is the TRUE target cancer mix, (b) each
    type's score distribution is the same in source and target (no appearance change),
    (c) GRID is fixed before any data, and (d) the scan runs low to high and stops at
    the first failure. Let R(lambda) = sum_s m_s F_s(lambda), which is non-decreasing,
    and let lambda* be the first grid point with R > beta (not random). The returned
    value is >= lambda* only if the bound sum_s m_s CP_upper(k_s, n_s, delta/K) at
    lambda* is <= beta. If every CP_upper is a valid upper bound, the bound is at least
    R(lambda*) > beta, so this happens with probability at most delta, since each of
    the K types fails with probability at most delta/K. Hence P(R(lambda_hat) > beta)
    <= delta. The guarantee does not need the bounds to hold uniformly over lambda.

    Only rule "reweighted" (true mix) carries this guarantee. An estimated mix gives
    rule "plug_in", which has NO guarantee (plan.md 3.5).
    """
    scores = _validate(pos_by_type, target_mix)
    types = sorted(target_mix)
    alpha = delta / len(types)
    total = np.zeros(GRID.size, dtype=float)
    for s in types:  # same summation order as a sequential walk
        sorted_scores = np.sort(scores[s])
        misses = np.searchsorted(sorted_scores, GRID, side="left")  # count of scores < lambda
        table = _cp_table(sorted_scores.size, alpha)
        total = total + float(target_mix[s]) * table[misses]
    failed = np.nonzero(~(total <= beta))[0]
    first_fail = int(failed[0]) if failed.size else GRID.size
    if first_fail == 0:
        return -math.inf
    return float(GRID[first_fail - 1])


def make_reweighted_artifact(
    pos_by_type: dict[str, np.ndarray],
    target_mix: dict[str, float],
    *,
    mix_is_estimated: bool,
    model_id: str,
    pipeline_hash: str,
    population: str,
    group: str | None,
    split_hash: str,
    created: str,
    beta: float = 0.05,
    delta: float = 0.10,
) -> CalibrationArtifact:
    """Artifact for a reweighted threshold.

    rule is "plug_in" when the target mix was estimated (no guarantee) and "reweighted"
    when it is the true target mix. threshold is None when the fit refers everyone.
    tolerated is -1 because the count of tolerated misses is not meaningful for these
    rules; the threshold carries the calibration.
    """
    threshold = fit_reweighted(pos_by_type, target_mix, beta=beta, delta=delta)
    refer_all = math.isinf(threshold) and threshold < 0
    n_pos = int(sum(np.asarray(v).size for v in pos_by_type.values()))
    return CalibrationArtifact(
        model_id=model_id,
        pipeline_hash=pipeline_hash,
        population=population,
        group=group,
        beta=beta,
        delta=delta,
        n_pos=n_pos,
        tolerated=-1,
        threshold=None if refer_all else threshold,
        rule="plug_in" if mix_is_estimated else "reweighted",
        split_hash=split_hash,
        created=created,
    )
