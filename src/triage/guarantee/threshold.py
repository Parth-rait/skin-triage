"""Order-statistic threshold and one-sided Clopper-Pearson bound (plan.md 3.4)."""

from __future__ import annotations

import math
import operator

import numpy as np
from scipy.stats import beta as beta_dist
from scipy.stats import binom


def _check_rate(name: str, value: float) -> None:
    if not (0.0 < value < 1.0):
        raise ValueError(f"{name} must lie strictly between 0 and 1, got {value!r}")


def tolerated_misses(n: int, beta: float = 0.05, delta: float = 0.10) -> int:
    """Largest r with P(Binomial(n, beta) <= r) <= delta; -1 when no such r exists."""
    n = operator.index(n)
    if n < 0:
        raise ValueError(f"n must be non-negative, got {n}")
    _check_rate("beta", beta)
    _check_rate("delta", delta)
    ks = np.arange(0, n + 1)
    cdf = binom.cdf(ks, n, beta)
    ok = np.nonzero(cdf <= delta)[0]
    return int(ok[-1]) if ok.size else -1


def fit_threshold(pos_scores, beta: float = 0.05, delta: float = 0.10) -> float:
    """The (r+1)-th smallest cancer score, i.e. sorted[r] (0-indexed).

    Returns -inf (refer everyone) when r = -1. NaN or inf in the scores raises ValueError.
    """
    arr = np.asarray(pos_scores, dtype=float).ravel()
    if not np.all(np.isfinite(arr)):
        raise ValueError("pos_scores must be finite: NaN and inf are refused")
    r = tolerated_misses(arr.size, beta=beta, delta=delta)
    if r < 0:
        return -math.inf
    return float(np.sort(arr)[r])


def cp_upper(misses: int, n: int, alpha: float) -> float:
    """One-sided Clopper-Pearson upper bound at level 1 - alpha; 1.0 when misses == n."""
    misses = operator.index(misses)
    n = operator.index(n)
    if n < 0 or not (0 <= misses <= n):
        raise ValueError(f"need 0 <= misses <= n, got misses={misses}, n={n}")
    _check_rate("alpha", alpha)
    if misses == n:
        return 1.0
    return float(beta_dist.ppf(1.0 - alpha, misses + 1, n - misses))


def group_threshold(group: str | None, thresholds: dict[str, float]) -> float:
    """A known group gets its own threshold. None or unknown gets the lowest one."""
    if not thresholds:
        raise ValueError("thresholds is empty")
    if group is not None and group in thresholds:
        return thresholds[group]
    return min(thresholds.values())
