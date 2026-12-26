"""H1 paired camera control with the registered bootstrap (threshold refit in every round, unit = lesion).

Invented normal scores only. The paired bound is the 2.5th percentile of the bootstrap draws of
mean(clinical miss - dermoscopy miss) at the lambda refit in that round (triage.stats.inference.bootstrap semantics).
"""
from __future__ import annotations

import numpy as np
import pytest

from triage.guarantee.threshold import fit_threshold
from triage.study import power_camera as pc


def test_vectorised_refit_equals_fit_threshold_row_by_row():
    rng = np.random.default_rng(1)
    calib = rng.normal(size=440)
    idx = rng.integers(0, 440, size=(25, 440))
    lam = pc.refit_rows(calib, idx)
    for row in range(25):
        assert lam[row] == pytest.approx(fit_threshold(calib[idx[row]]), abs=0.0)


def test_miss_categories_match_brute_force_counts():
    rng = np.random.default_rng(2)
    d = rng.normal(size=300)
    c = d + rng.normal(scale=0.5, size=300)
    lam = float(np.quantile(d, 0.1))
    brute = (
        int(np.sum((c >= lam) & (d >= lam))),  # neither misses
        int(np.sum((c < lam) & (d >= lam))),   # clinical only
        int(np.sum((c >= lam) & (d < lam))),   # dermoscopy only
        int(np.sum((c < lam) & (d < lam))),    # both miss
    )
    assert pc.miss_categories(c, d, lam) == brute
    assert sum(brute) == 300


def test_paired_bound_on_a_known_case_is_exactly_one():
    # every clinical lesion misses and no dermoscopy lesion misses at lambda = 0.5, so each round's mean difference is 1
    calib = np.full(440, 0.5)
    d = np.full(3287, 1.0)
    c = np.full(3287, 0.0)
    diffs, lam = pc.paired_bootstrap(d, c, calib, rounds=200, seed=3)
    assert np.all(lam == 0.5)
    assert pc.lower_bound(diffs) == pytest.approx(1.0, abs=0.0)


def test_bound_is_the_two_and_a_half_percentile_of_the_draws():
    draws = np.arange(1, 1001, dtype=float)
    assert pc.lower_bound(draws) == pytest.approx(np.percentile(draws, 2.5), abs=0.0)
    assert pc.lower_bound(draws) == pytest.approx(25.975, abs=1e-9)


def test_every_round_refits_the_threshold():
    rng = np.random.default_rng(4)
    calib = rng.normal(size=440)
    d = rng.normal(size=3287)
    c = d - 0.3
    _, lam = pc.paired_bootstrap(d, c, calib, rounds=500, seed=5)
    assert np.unique(np.round(lam, 12)).size > 10  # an order statistic of 440 values takes at most 440 values


def test_fast_multinomial_draws_have_the_same_distribution_as_brute_force_resampling():
    # small n so brute force is cheap; compares mean and spread of the paired difference over rounds
    rng = np.random.default_rng(6)
    n = 200
    calib = rng.normal(size=120)
    d = rng.normal(size=n)
    c = d + rng.normal(scale=0.4, size=n) - 0.25
    fast_diffs, fast_lam = pc.paired_bootstrap(d, c, calib, rounds=4000, seed=7)
    brute = np.empty(4000)
    brng = np.random.default_rng(8)
    for k in range(4000):
        cal_rows = calib[brng.integers(0, calib.size, size=calib.size)]
        lam_b = fit_threshold(cal_rows)
        rows = brng.integers(0, n, size=n)
        brute[k] = np.mean((c[rows] < lam_b).astype(float) - (d[rows] < lam_b).astype(float))
    se = np.sqrt(np.var(brute, ddof=1) / 4000 + np.var(fast_diffs, ddof=1) / 4000)
    assert abs(np.mean(fast_diffs) - np.mean(brute)) <= 4 * se
    assert 0.9 <= np.std(fast_diffs, ddof=1) / np.std(brute, ddof=1) <= 1.1
    assert fast_lam.shape == (4000,)


def test_no_camera_shift_is_rarely_called_a_break():
    out = pc.camera_grid(runs=300, seed=9, rounds=400, deltas=(0.0,), rhos=(0.7,))
    assert float(out["power"].iloc[0]) <= 0.02


def test_large_camera_shift_is_detected_most_of_the_time():
    out = pc.camera_grid(runs=200, seed=10, rounds=400, deltas=(0.6,), rhos=(0.5,))
    assert float(out["power"].iloc[0]) >= 0.9


def test_grid_columns_and_reproducibility():
    kwargs = dict(runs=20, seed=11, rounds=100, deltas=(0.0, 0.4), rhos=(0.5,))
    a = pc.camera_grid(**kwargs)
    b = pc.camera_grid(**kwargs)
    assert a.equals(b)
    assert {"camera_shift_sd", "rho", "power", "se", "runs", "rounds", "seed", "main_alpha",
            "pct"} <= set(a.columns)
    assert a["pct"].eq(2.5).all() and a["rounds"].eq(100).all()


def test_rule_needs_both_the_main_test_and_the_bound():
    assert pc.camera_passes(main_p=0.001, lower=0.01, alpha=pc.HOLM_FIRST) is True
    assert pc.camera_passes(main_p=0.001, lower=-0.01, alpha=pc.HOLM_FIRST) is False
    assert pc.camera_passes(main_p=0.5, lower=0.01, alpha=pc.HOLM_FIRST) is False


def test_the_alpha_argument_reaches_the_pass_rule():
    # with alpha = 1 the main test always passes, so the rule reduces to the paired bound alone
    out = pc.camera_grid(runs=60, seed=12, rounds=60, deltas=(0.0,), rhos=(0.5,), alpha=1.0)
    assert float(out["power"].iloc[0]) == pytest.approx(float(out["bound_positive_share"].iloc[0]), abs=1e-12)
