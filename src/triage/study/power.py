"""H1 power (plan 2.3, redone for Task 15). Counts and a true miss rate only; no score is read here.

The test is the one in plan Task 16: a one-sided exact binomial test, p = P(Binomial(n, beta) >= misses), rejecting
when p <= alpha. The exact power is P(Binomial(n, true rate) >= k) with k the smallest rejecting count. The simulation
draws the same binomial and must agree with the exact value within its standard error.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import binom

from triage.stats.intervals import binom_p

N_RUNS = 10000  # standard error at most 0.5 point at any true rate (N_RUNS >= 2500 is the floor for 1 point)
SEED = 20261223


def _check_n(n: int) -> int:
    n = int(n)
    if n <= 0:
        raise ValueError(f"n must be positive, got {n}")
    return n


def _check_rate(name: str, value: float) -> float:
    value = float(value)
    if not 0.0 < value < 1.0:
        raise ValueError(f"{name} must lie strictly between 0 and 1, got {value}")
    return value


def rejection_threshold(n: int, beta: float = 0.05, alpha: float = 0.05) -> int:
    """Smallest count of misses k with binom_p(k, n, beta) <= alpha. Raises when no k up to n rejects."""
    n = _check_n(n)
    _check_rate("beta", beta)
    _check_rate("alpha", alpha)
    for k in range(0, n + 1):
        if binom_p(k, n, beta) <= alpha:
            return k
    raise ValueError(f"no count up to n={n} rejects at alpha={alpha}")


def exact_power(n: int, p_true: float, beta: float = 0.05, alpha: float = 0.05) -> float:
    """P(misses >= k) under the true miss rate p_true, for the exact test above."""
    n = _check_n(n)
    p_true = _check_rate("p_true", p_true)
    k = rejection_threshold(n, beta=beta, alpha=alpha)
    return float(binom.sf(k - 1, n, p_true))


def simulated_power(n: int, p_true: float, runs: int, seed: int, beta: float = 0.05,
                    alpha: float = 0.05) -> tuple[float, float]:
    """Monte Carlo power with a fixed seed. Returns (power, standard error)."""
    n = _check_n(n)
    p_true = _check_rate("p_true", p_true)
    if int(runs) < 1:
        raise ValueError("runs must be at least 1")
    k = rejection_threshold(n, beta=beta, alpha=alpha)
    rng = np.random.default_rng(seed)
    misses = rng.binomial(n, p_true, size=int(runs))
    power = float(np.mean(misses >= k))
    se = float(np.sqrt(max(power * (1.0 - power), 0.0) / int(runs)))
    return power, se


def power_table(n_by_label: dict, true_rates, alphas, beta: float = 0.05) -> pd.DataFrame:
    """One row per (label, n, true rate, alpha): exact power, Monte Carlo power and its standard error."""
    rows = []
    for label, n in n_by_label.items():
        for rate in true_rates:
            for alpha in alphas:
                exact = exact_power(n, rate, beta=beta, alpha=alpha)
                sim, se = simulated_power(n, rate, runs=N_RUNS, seed=SEED, beta=beta, alpha=alpha)
                rows.append({"label": label, "n": int(n), "true_rate": float(rate), "alpha": float(alpha),
                             "k_reject": rejection_threshold(n, beta=beta, alpha=alpha),
                             "power_exact": exact, "power_sim": sim, "sim_se": se, "runs": N_RUNS})
    return pd.DataFrame(rows)


def calibration_draw_false_alarm(n_cal: int, n_target: int, beta: float = 0.05, delta: float = 0.10,
                                 alpha: float = 0.05, runs: int = N_RUNS, seed: int = SEED) -> tuple[float, float]:
    """Rejection rate under 'nothing changed' when the threshold's own true miss rate is random.

    The threshold is the (r+1)-th smallest of n_cal iid cancer scores, so its true miss rate F(lambda) is
    Beta(r+1, n_cal - r) with r = tolerated_misses(n_cal). Each run draws that rate, then the target's misses are
    Binomial(n_target, rate), and the run rejects when the misses reach the exact test's count. Returns (rate, se).
    """
    from triage.guarantee.threshold import tolerated_misses

    n_cal = _check_n(n_cal)
    n_target = _check_n(n_target)
    for name, value in (("beta", beta), ("delta", delta), ("alpha", alpha)):
        _check_rate(name, value)
    r = tolerated_misses(n_cal, beta=beta, delta=delta)
    if r < 0:
        raise ValueError("calibration too small: the threshold refers everyone and has no miss rate")
    k = rejection_threshold(n_target, beta=beta, alpha=alpha)
    rng = np.random.default_rng(seed)
    rates = rng.beta(r + 1, n_cal - r, size=int(runs))
    rejects = rng.binomial(n_target, rates) >= k
    rate = float(np.mean(rejects))
    return rate, float(np.sqrt(max(rate * (1.0 - rate), 0.0) / int(runs)))


def mix_only_false_alarm(pool_scores: dict, cal_counts: dict, target_mix: dict, n_target: int, beta: float = 0.05,
                         delta: float = 0.10, alpha: float = 0.05, runs: int = N_RUNS,
                         seed: int = SEED) -> tuple[float, float]:
    """Rejection rate when only the cancer mix changed (no appearance change).

    pool_scores: cancer scores of each type in the source population (out-of-fold ISIC train), so the per-type
    distribution is the same in source and target. cal_counts: calibration cancers per type; each run draws that many
    per type with replacement and fits the registered threshold on the pooled draw. The target's per-type miss rate is
    the population share below that threshold, and the target mix (target_mix) weights the types. Returns
    (rejection rate, standard error over runs).
    """
    from triage.guarantee.threshold import fit_threshold, tolerated_misses

    types = ("MEL", "BCC", "SCC")
    for name, mapping in (("pool_scores", pool_scores), ("cal_counts", cal_counts), ("target_mix", target_mix)):
        if set(mapping) != set(types):
            raise ValueError(f"{name} must name exactly {types}, got {sorted(mapping)}")
    mix = np.array([float(target_mix[t]) for t in types])
    if np.any(mix < 0) or abs(mix.sum() - 1.0) > 1e-9:
        raise ValueError("target_mix must be non-negative and sum to 1")
    counts = {t: int(cal_counts[t]) for t in types}
    if min(counts.values()) < 1:
        raise ValueError("every type needs at least one calibration cancer")
    pools = {}
    for t in types:
        arr = np.sort(np.asarray(pool_scores[t], dtype=float).ravel())
        if arr.size == 0 or not np.all(np.isfinite(arr)):
            raise ValueError(f"pool_scores[{t}] must be non-empty and finite")
        pools[t] = arr
    n_cal = sum(counts.values())
    if tolerated_misses(n_cal, beta=beta, delta=delta) < 0:
        raise ValueError("calibration too small: the threshold refers everyone")
    k = rejection_threshold(n_target, beta=beta, alpha=alpha)
    rng = np.random.default_rng(seed)
    probs = np.empty(int(runs))
    for i in range(int(runs)):
        draw = np.concatenate([rng.choice(pools[t], size=counts[t], replace=True) for t in types])
        lam = fit_threshold(draw, beta=beta, delta=delta)
        shares = np.array([np.searchsorted(pools[t], lam, side="left") / pools[t].size for t in types])
        rate = float(np.dot(mix, shares))
        probs[i] = float(binom.sf(k - 1, n_target, rate)) if 0.0 < rate < 1.0 else float(rate >= 1.0)
    power = float(np.mean(probs))
    return power, float(np.std(probs, ddof=1) / np.sqrt(len(probs))) if len(probs) > 1 else 0.0


def threshold_sampling_exact(n_cal: int, n_target: int, beta: float = 0.05, delta: float = 0.10,
                             alpha: float = 0.05) -> float:
    """Exact 'nothing changed' false alarm with the threshold's own sampling (review-15 F9).

    The registered threshold is the (r+1)-th smallest of n_cal iid cancer scores, so its true miss rate F is
    Beta(r + 1, n_cal - r) with r = tolerated_misses(n_cal). The target's misses are Binomial(n_target, F), so they
    follow a beta-binomial law and the false alarm is P(X >= k) = betabinom.sf(k - 1, n_target, r + 1, n_cal - r),
    with k the exact test's rejection count. No simulation is used.
    """
    from scipy.stats import betabinom

    from triage.guarantee.threshold import tolerated_misses

    n_cal = _check_n(n_cal)
    n_target = _check_n(n_target)
    for name, value in (("beta", beta), ("delta", delta), ("alpha", alpha)):
        _check_rate(name, value)
    r = tolerated_misses(n_cal, beta=beta, delta=delta)
    if r < 0:
        raise ValueError("calibration too small: the threshold refers everyone and has no miss rate")
    k = rejection_threshold(n_target, beta=beta, alpha=alpha)
    return float(betabinom.sf(k - 1, n_target, r + 1, n_cal - r))
