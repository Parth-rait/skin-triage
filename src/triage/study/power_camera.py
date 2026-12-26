"""H1 camera rule with the registered paired control (plan Task 16; review-15 F4). INVENTED normal scores only.

Camera rule (both must hold):
  main test   one-sided exact binomial p of the clinical miss count at the ISIC threshold lambda (calibration only),
              p <= alpha, with alpha = 0.05 / 3 (the first Holm step);
  paired      the 2.5th percentile of the bootstrap draws of mean(clinical miss - dermoscopy miss) is above 0.
Bootstrap (registered; triage.stats.inference.bootstrap semantics, unit = lesion): each round resamples the ISIC
calibration cancers, REFITS lambda with fit_threshold, resamples the target lesions and computes the paired mean at that
lambda. Here every lesion is one row, so a lesion-cluster resample is an ordinary row resample.

Exact fast form used for the grid. Given lambda, the target resample has the same law as a multinomial over the four
joint miss categories (neither, clinical only, dermoscopy only, both), with the sample's shares at lambda. The four
counts are drawn as conditional binomials. This gives the same distribution of the paired mean as resampling lesions
one by one (checked against brute force in tests/study/test_power_camera.py).

Dermoscopy score = z; clinical score = rho * z + sqrt(1 - rho^2) * w - delta (delta in SD units; delta > 0 = a camera
that misses more). ISIC calibration: 440 cancers from the dermoscopy distribution; target: 3,287 lesions.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from triage.guarantee.threshold import fit_threshold, tolerated_misses
from triage.stats.intervals import binom_p

BETA = 0.05
DELTA = 0.10
N_CAL = 440
N_CANCER = 3287
HOLM_FIRST = 0.05 / 3
ROUNDS = 10000
PCT = 2.5
SEED = 20261223
DELTAS = (0.0, 0.2, 0.4, 0.6)
RHOS = (0.5, 0.7, 0.9)


def refit_rows(calib, idx) -> np.ndarray:
    """lambda for every bootstrap row: the (r+1)-th smallest of each resampled calibration set (fit_threshold)."""
    calib = np.asarray(calib, dtype=float).ravel()
    idx = np.asarray(idx)
    r = tolerated_misses(idx.shape[1], beta=BETA, delta=DELTA)
    if r < 0:
        raise ValueError("calibration too small: the threshold refers everyone")
    return np.sort(calib[idx], axis=1)[:, r]


def miss_categories(c, d, lam: float) -> tuple[int, int, int, int]:
    """Brute-force counts (neither, clinical only, dermoscopy only, both) of misses at lam (a miss is score < lam)."""
    c_miss = np.asarray(c, dtype=float) < lam
    d_miss = np.asarray(d, dtype=float) < lam
    return (int(np.sum(~c_miss & ~d_miss)), int(np.sum(c_miss & ~d_miss)),
            int(np.sum(~c_miss & d_miss)), int(np.sum(c_miss & d_miss)))


def _category_counts_fast(sorted_c, sorted_d, sorted_max, lam_rows, n: int):
    n_c = np.searchsorted(sorted_c, lam_rows, side="left")
    n_d = np.searchsorted(sorted_d, lam_rows, side="left")
    n11 = np.searchsorted(sorted_max, lam_rows, side="left")
    return n - n_c - n_d + n11, n_c - n11, n_d - n11, n11


def paired_bootstrap(d, c, calib, rounds: int = ROUNDS, seed: int = SEED):
    """Registered paired bootstrap. Returns (diffs, lambdas): one paired mean and one refit lambda per round."""
    d = np.asarray(d, dtype=float).ravel()
    c = np.asarray(c, dtype=float).ravel()
    calib = np.asarray(calib, dtype=float).ravel()
    if d.size != c.size or d.size < 1:
        raise ValueError("dermoscopy and clinical scores must be non-empty and of equal length")
    if not (np.all(np.isfinite(d)) and np.all(np.isfinite(c)) and np.all(np.isfinite(calib))):
        raise ValueError("scores must be finite")
    rounds = int(rounds)
    if rounds < 1:
        raise ValueError("rounds must be at least 1")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, calib.size, size=(rounds, calib.size))
    lam = refit_rows(calib, idx)
    n = int(d.size)
    sorted_c, sorted_d = np.sort(c), np.sort(d)
    sorted_max = np.sort(np.maximum(c, d))
    n00, n10, n01, n11 = _category_counts_fast(sorted_c, sorted_d, sorted_max, lam, n)
    p11 = n11 / n
    k11 = rng.binomial(n, p11)
    denom10 = np.clip(1.0 - p11, 1e-300, None)
    k10 = rng.binomial(n - k11, np.clip(n10 / n / denom10, 0.0, 1.0))
    denom01 = np.clip(1.0 - p11 - n10 / n, 1e-300, None)
    k01 = rng.binomial(n - k11 - k10, np.clip(n01 / n / denom01, 0.0, 1.0))
    diffs = (k10 - k01) / n
    return diffs.astype(float), lam.astype(float)


def lower_bound(draws) -> float:
    """The 2.5th percentile (linear), the registered paired lower bound."""
    arr = np.asarray(draws, dtype=float).ravel()
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("draws must be non-empty and finite")
    return float(np.percentile(arr, PCT))


def camera_passes(main_p: float, lower: float, alpha: float) -> bool:
    """Both parts of the camera rule (h1_verdict: breaks_camera needs the Holm step and a positive paired bound)."""
    return bool(main_p <= alpha and lower > 0.0)


def _one_run(rng: np.random.Generator, delta: float, rho: float, rounds: int, alpha: float = HOLM_FIRST):
    calib = rng.normal(size=N_CAL)
    lam_full = float(fit_threshold(calib, beta=BETA, delta=DELTA))
    z = rng.normal(size=N_CANCER)
    w = rng.normal(size=N_CANCER)
    d = z
    c = rho * z + np.sqrt(1.0 - rho * rho) * w - float(delta)
    main_p = binom_p(int(np.sum(c < lam_full)), N_CANCER, BETA)
    seed_b = int(rng.integers(0, 2**31 - 1))
    diffs, _ = paired_bootstrap(d, c, calib, rounds=rounds, seed=seed_b)
    lower = lower_bound(diffs)
    return main_p, lower, camera_passes(main_p, lower, alpha)


def camera_grid(runs: int, seed: int, rounds: int = ROUNDS, deltas=DELTAS, rhos=RHOS,
                alpha: float = HOLM_FIRST) -> pd.DataFrame:
    """Rule pass rates over the invented grid. delta = 0 is the false alarm when nothing changed."""
    runs = int(runs)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    rows = []
    for delta in deltas:
        for rho in rhos:
            rng = np.random.default_rng([seed, int(round(delta * 1000)), int(round(rho * 1000))])
            passes = 0
            main_only = 0
            bound_only = 0
            for _ in range(runs):
                main_p, lower, ok = _one_run(rng, delta, rho, rounds, alpha)
                passes += int(ok)
                main_only += int(main_p <= alpha)
                bound_only += int(lower > 0.0)
            rate = passes / runs
            rows.append({"camera_shift_sd": float(delta), "rho": float(rho), "power": rate,
                         "se": float(np.sqrt(max(rate * (1 - rate), 0.0) / runs)),
                         "main_test_share": main_only / runs, "bound_positive_share": bound_only / runs,
                         "runs": runs, "rounds": int(rounds), "seed": int(seed), "main_alpha": float(alpha),
                         "pct": PCT, "n_cal": N_CAL, "n_cancer": N_CANCER, "invented": True})
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=3000)
    p.add_argument("--rounds", type=int, default=ROUNDS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--deltas", default=",".join(str(x) for x in DELTAS))
    p.add_argument("--rhos", default=",".join(str(x) for x in RHOS))
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    deltas = tuple(float(x) for x in args.deltas.split(","))
    rhos = tuple(float(x) for x in args.rhos.split(","))
    df = camera_grid(args.runs, args.seed, rounds=args.rounds, deltas=deltas, rhos=rhos)
    payload = {"basis": "INVENTED normal scores (labelled grid); registered bootstrap with threshold refit",
               "runs": args.runs, "rounds": args.rounds, "seed": args.seed, "deltas": deltas, "rhos": rhos,
               "rows": df.to_dict(orient="records")}
    Path(args.out_json).write_text(json.dumps(payload, indent=1, sort_keys=True, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
