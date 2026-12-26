"""F3 (review-15): melanoma alone under ONE pooled threshold, with per-type ISIC out-of-fold curves.

Input: out-of-fold ISIC train cancer scores by type (pools). No MILK10k or PAD-UFES-20 score is read.
A 'nothing changed' run draws the registered calibration counts (251 MEL, 152 BCC, 37 SCC) from the pools, with
replacement, fits the pooled threshold lambda (fit_threshold, beta 0.05, delta 0.10), and reads each type's true miss
rate off its own empirical curve: F_t(lambda) = share of out-of-fold type-t cancers below lambda (plug-in). The
melanoma-alone test then counts misses among the eligible melanomas (Binomial(n_mel, F_MEL)) at the exact rejection
count. The all-types version uses the source shares as the population mix.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from triage.guarantee.threshold import fit_threshold
from triage.study.power import rejection_threshold

TYPES = ("MEL", "BCC", "SCC")
CAL_COUNTS = {"MEL": 251, "BCC": 152, "SCC": 37}
CURVE_NOTE = "per-type ISIC out-of-fold scores (plug-in empirical curve)"
SEED = 20261223
RUNS = 10000


def _check_pools(pools: dict) -> dict:
    if set(pools) != set(TYPES):
        raise ValueError(f"pools must name exactly {TYPES}, got {sorted(pools)}")
    out = {}
    for t in TYPES:
        arr = np.asarray(pools[t], dtype=float).ravel()
        if arr.size == 0 or not np.all(np.isfinite(arr)):
            raise ValueError(f"pools[{t}] must be non-empty and finite")
        out[t] = np.sort(arr)
    return out


def _check_counts(cal_counts: dict) -> dict:
    if set(cal_counts) != set(TYPES):
        raise ValueError(f"cal_counts must name exactly {TYPES}")
    out = {t: int(cal_counts[t]) for t in TYPES}
    if min(out.values()) < 1:
        raise ValueError("every type needs at least one calibration cancer")
    return out


def _draw_lambda(pools: dict, counts: dict, rng: np.random.Generator) -> float:
    draw = np.concatenate([rng.choice(pools[t], size=counts[t], replace=True) for t in TYPES])
    return float(fit_threshold(draw))


def _share_below(sorted_pool: np.ndarray, lam: float) -> float:
    return float(np.searchsorted(sorted_pool, lam, side="left") / sorted_pool.size)


def melanoma_false_alarm(pools: dict, cal_counts: dict, n_mel: int, alpha: float, runs: int = RUNS,
                         seed: int = SEED, beta: float = 0.05) -> dict:
    """Rate at which the melanoma-alone exact test rejects while nothing has changed (one pooled threshold)."""
    pools = _check_pools(pools)
    counts = _check_counts(cal_counts)
    n_mel = int(n_mel)
    if n_mel < 1:
        raise ValueError("n_mel must be positive")
    k = rejection_threshold(n_mel, beta=beta, alpha=alpha)
    rng = np.random.default_rng(seed)
    rejects = 0
    true_rates = np.empty(int(runs))
    for i in range(int(runs)):
        lam = _draw_lambda(pools, counts, rng)
        f_mel = _share_below(pools["MEL"], lam)
        true_rates[i] = f_mel
        misses = int(rng.binomial(n_mel, f_mel))
        rejects += int(misses >= k)
    rate = rejects / int(runs)
    return {"rate": rate, "se": float(np.sqrt(max(rate * (1 - rate), 0.0) / int(runs))),
            "mean_true_rate": float(true_rates.mean()), "k_reject": k, "n_mel": n_mel, "alpha": float(alpha),
            "runs": int(runs), "seed": int(seed), "curve": CURVE_NOTE}


def all_types_false_alarm(pools: dict, cal_counts: dict, n_all: int, alpha: float, runs: int = RUNS,
                          seed: int = SEED, beta: float = 0.05) -> dict:
    """Rate at which the all-cancers exact test rejects while nothing has changed. Population mix = calibration shares."""
    pools = _check_pools(pools)
    counts = _check_counts(cal_counts)
    n_all = int(n_all)
    total = float(sum(counts.values()))
    shares = {t: counts[t] / total for t in TYPES}
    k = rejection_threshold(n_all, beta=beta, alpha=alpha)
    rng = np.random.default_rng(seed)
    rejects = 0
    true_rates = np.empty(int(runs))
    for i in range(int(runs)):
        lam = _draw_lambda(pools, counts, rng)
        rate = sum(shares[t] * _share_below(pools[t], lam) for t in TYPES)
        true_rates[i] = rate
        misses = int(rng.binomial(n_all, rate))
        rejects += int(misses >= k)
    rate_out = rejects / int(runs)
    return {"rate": rate_out, "se": float(np.sqrt(max(rate_out * (1 - rate_out), 0.0) / int(runs))),
            "mean_true_rate": float(true_rates.mean()), "k_reject": k, "n_all": n_all, "n_mel": None,
            "alpha": float(alpha), "runs": int(runs), "seed": int(seed), "curve": CURVE_NOTE}


def main(argv=None) -> int:
    import pandas as pd

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--oof-dir", required=True, help="folder with oof_<model>.parquet (ISIC train, out of fold)")
    p.add_argument("--models", default="classic,dinov2_vitb14,effnet_b3,panderm_base")
    p.add_argument("--n-mel", type=int, default=216)
    p.add_argument("--n-all", type=int, default=3287)
    p.add_argument("--runs", type=int, default=RUNS)
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    from triage.study import power as pw
    from triage.study.lock import read_isic2019_only
    from triage.study.power_scenarios import train_pools

    result = {"curve": CURVE_NOTE, "cal_counts": CAL_COUNTS, "runs": args.runs, "seed": SEED, "models": {}}
    for model in args.models.split(","):
        table = read_isic2019_only(Path(args.oof_dir) / f"isic2019_oof_{model}.parquet")
        pools = train_pools(table)
        result["models"][model] = {
            "pool_cancers": {t: int(len(pools[t])) for t in TYPES},
            "pooled_threshold_melanoma_alone_0_05": melanoma_false_alarm(pools, CAL_COUNTS, args.n_mel, 0.05,
                                                                          args.runs),
            "pooled_threshold_melanoma_alone_0_05_over_3": melanoma_false_alarm(pools, CAL_COUNTS, args.n_mel,
                                                                                0.05 / 3, args.runs),
            "pooled_threshold_all_types_0_05": all_types_false_alarm(pools, CAL_COUNTS, args.n_all, 0.05, args.runs),
            "pooled_threshold_all_types_0_05_over_3": all_types_false_alarm(pools, CAL_COUNTS, args.n_all, 0.05 / 3,
                                                                            args.runs),
        }
    result["exact_iid_threshold_sampling"] = {
        "all_types_n3287_alpha_0_05": pw.threshold_sampling_exact(sum(CAL_COUNTS.values()), args.n_all, alpha=0.05),
        "all_types_n3287_alpha_0_05_over_3": pw.threshold_sampling_exact(sum(CAL_COUNTS.values()), args.n_all,
                                                                          alpha=0.05 / 3),
        "melanoma_alone_n216_alpha_0_05": pw.threshold_sampling_exact(sum(CAL_COUNTS.values()), args.n_mel,
                                                                        alpha=0.05),
        "melanoma_alone_n216_alpha_0_05_over_3": pw.threshold_sampling_exact(sum(CAL_COUNTS.values()), args.n_mel,
                                                                              alpha=0.05 / 3),
        "note": "iid model: one pooled threshold, true miss rate ~ Beta(r + 1, n - r); no per-type curves",
    }
    Path(args.out_json).write_text(json.dumps(result, indent=1, sort_keys=True, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
