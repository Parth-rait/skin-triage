"""H3 power and size on an INVENTED grid (plan Task 18 rule: PanDerm must beat BOTH comparators).

Each run draws a calibration set and a target set of cancers for three models, with a shared lesion factor of
correlation rho. Each model's threshold is refit in every bootstrap round (paired: one calibration index and one
target index per round, shared by all three models). p-values use stats.inference.one_sided_p.
"""
from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import norm

from triage.guarantee.threshold import fit_threshold
from triage.study import power_h3 as h3


def test_bootstrap_refits_every_model_in_every_round_with_shared_indices():
    rng = np.random.default_rng(1)
    cal = rng.normal(size=(3, 440))
    tgt = rng.normal(size=(3, 3287)) - 0.5
    lam, miss = h3.paired_bootstrap(cal, tgt, rounds=300, seed=2)
    assert lam.shape == (300, 3) and miss.shape == (300, 3)
    assert all(np.unique(np.round(lam[:, m], 12)).size > 10 for m in range(3))  # at most 440 distinct values each
    # each round's lambda equals fit_threshold on a resample that is shared by the three models
    rng2 = np.random.default_rng(2)
    cal_idx = rng2.integers(0, 440, size=(300, 440))
    assert lam[0, 1] == pytest.approx(fit_threshold(cal[1][cal_idx[0]]), abs=0.0)


def test_models_scored_on_different_lesions_are_refused():
    cal = np.zeros((3, 440))
    tgt = np.zeros((3, 3287))
    tgt_bad = [tgt[0], tgt[1], tgt[2][:3000]]
    with pytest.raises(ValueError):
        h3.paired_bootstrap(cal, tgt_bad, rounds=5, seed=0)


def test_differences_are_paired_within_each_round():
    rng = np.random.default_rng(3)
    cal = rng.normal(size=(3, 440))
    tgt = rng.normal(size=(3, 3287)) - 0.6
    _, miss = h3.paired_bootstrap(cal, tgt, rounds=200, seed=4)
    diffs = h3.h3_differences(miss)
    assert diffs.shape == (200, 2)
    assert np.allclose(diffs[:, 0], miss[:, 1] - miss[:, 0])
    assert np.allclose(diffs[:, 1], miss[:, 2] - miss[:, 0])


def test_clear_advantage_over_both_gives_a_small_p_and_a_rejection():
    # PanDerm (model 0) is 0.8 SD better than both others on the target
    mu_target = np.array([-0.5, -1.3, -1.3])
    p_d, p_e, p_h3 = h3.one_run_p(mu_target=mu_target, rho=0.5, runs_seed=5, rounds=600, run_index=0)
    assert p_h3 < 0.05


def test_partial_null_one_equal_model_is_not_shown_at_the_stated_size():
    # PanDerm equal to DINOv2, much better than EfficientNet: PanDerm does not beat BOTH
    rejections = 0
    for k in range(200):
        mu_target = np.array([-0.5, -0.5, -1.3])
        _, _, p_h3 = h3.one_run_p(mu_target=mu_target, rho=0.5, runs_seed=6, rounds=200, run_index=k)
        rejections += p_h3 <= 0.05
    assert rejections / 200 <= 0.10


def test_true_miss_rate_is_the_normal_cdf_of_lambda_minus_the_target_mean():
    assert h3.true_miss_rate(-1.5, -0.5) == pytest.approx(norm.cdf(-1.0), abs=1e-12)


def test_smallest_difference_with_80_percent_power_is_interpolated():
    grid = [{"d": 0.0, "power": 0.05, "truth_diff": 0.0},
            {"d": 0.2, "power": 0.60, "truth_diff": 0.010},
            {"d": 0.4, "power": 1.00, "truth_diff": 0.030}]
    d_star, diff_star = h3.smallest_difference_80(grid)
    assert d_star == pytest.approx(0.2 + 0.2 * (0.80 - 0.60) / (1.00 - 0.60), abs=1e-12)
    assert diff_star == pytest.approx(0.010 + (0.020) * (0.80 - 0.60) / (1.00 - 0.60), abs=1e-12)


def test_no_point_reaches_80_percent_is_reported_as_none():
    grid = [{"d": 0.0, "power": 0.05, "truth_diff": 0.0}, {"d": 0.2, "power": 0.4, "truth_diff": 0.01}]
    assert h3.smallest_difference_80(grid) == (None, None)


def test_grid_reproducible_and_columns():
    kwargs = dict(runs=10, seed=7, rounds=50, scenarios=(("null", 0.0, 0.0),), rhos=(0.5,), s0s=(0.2,))
    a = h3.h3_grid(**kwargs)
    b = h3.h3_grid(**kwargs)
    assert a.equals(b)
    assert {"scenario", "rho", "s0", "d_dino", "d_effnet", "alpha", "power", "se", "truth_diff_dino",
            "truth_diff_effnet", "runs", "rounds", "seed", "invented"} <= set(a.columns)
    assert a["invented"].all()


def test_identical_models_give_identical_draws_so_one_index_is_shared():
    # if the three models had their own index draws, identical data would give different columns
    rng = np.random.default_rng(8)
    one_cal = rng.normal(size=440)
    one_tgt = rng.normal(size=3287) - 0.4
    cal = np.vstack([one_cal, one_cal, one_cal])
    tgt = np.vstack([one_tgt, one_tgt, one_tgt])
    lam, miss = h3.paired_bootstrap(cal, tgt, rounds=150, seed=9)
    assert np.array_equal(lam[:, 0], lam[:, 1]) and np.array_equal(lam[:, 1], lam[:, 2])
    assert np.array_equal(miss[:, 0], miss[:, 1]) and np.array_equal(miss[:, 1], miss[:, 2])
