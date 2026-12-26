"""Interval and exact binomial helpers for miss rates.

- wilson(misses, n, conf): Wilson score interval for a proportion (two-sided at `conf`).
- binom_p(misses, n, beta): exact one-sided p-value P(X >= misses), X ~ Binomial(n, beta).
"""
from __future__ import annotations

import math

from scipy.stats import binom, norm


def wilson(misses: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    if n <= 0:
        raise ValueError("wilson needs n > 0")
    if not 0 <= misses <= n:
        raise ValueError("misses must be between 0 and n")
    z = float(norm.ppf(0.5 + conf / 2))
    p = misses / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    # Floating point can leave centre - half a hair above 0 (or centre + half a hair below 1) at the ends. The endpoints
    # are exact: 0.0 with no events, 1.0 with every case an event. The point always lies inside its own interval.
    low = 0.0 if misses == 0 else min(p, max(0.0, centre - half))
    high = 1.0 if misses == n else max(p, min(1.0, centre + half))
    return (float(low), float(high))


def binom_p(misses: int, n: int, beta: float = 0.05) -> float:
    if not 0 <= misses <= n:
        raise ValueError("misses must be between 0 and n")
    return float(binom.sf(misses - 1, n, beta))
