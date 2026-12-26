"""H1 power: the exact one-sided binomial test at beta = 0.05, computed and checked by simulation.

Power uses only counts and a true miss rate. No MILK10k or PAD-UFES-20 score is read.
"""
from __future__ import annotations

import pytest
from scipy.stats import binom

from triage.stats.intervals import binom_p
from triage.study import power as pw


def test_t_pow_1_rejection_threshold_matches_binom_p():
    for n in (216, 1000, 3292):
        k = pw.rejection_threshold(n, beta=0.05, alpha=0.05)
        assert binom_p(k, n, 0.05) <= 0.05
        assert binom_p(k - 1, n, 0.05) > 0.05


def test_t_pow_2_power_at_the_null_is_at_most_alpha():
    for n in (216, 3292):
        assert pw.exact_power(n, 0.05) <= 0.05 + 1e-12


def test_t_pow_3_power_rises_with_true_miss_rate_and_with_n():
    assert pw.exact_power(3292, 0.06) < pw.exact_power(3292, 0.07) < pw.exact_power(3292, 0.08)
    assert pw.exact_power(216, 0.10) < pw.exact_power(3292, 0.10)


def test_t_pow_4_exact_power_equals_direct_tail_sum():
    n, p = 500, 0.09
    k = pw.rejection_threshold(n, 0.05, 0.05)
    assert pw.exact_power(n, p) == pytest.approx(binom.sf(k - 1, n, p), rel=1e-12)


def test_t_pow_5_simulation_agrees_with_exact_within_three_standard_errors():
    n, p = 216, 0.10
    sim, se = pw.simulated_power(n, p, runs=20000, seed=11)
    assert abs(sim - pw.exact_power(n, p)) <= 3 * se


def test_t_pow_6_standard_error_below_one_point_with_the_stated_runs():
    # Worst case for a proportion is power 0.5: SE = sqrt(0.25 / runs). The stated runs must keep it below 1 point.
    worst_se = (0.25 / pw.N_RUNS) ** 0.5
    assert worst_se < 0.01
    _, se = pw.simulated_power(3292, 0.07, runs=pw.N_RUNS, seed=0)
    assert se <= worst_se + 1e-12


def test_t_pow_7_simulation_is_reproducible_with_fixed_seed():
    a = pw.simulated_power(3292, 0.06, runs=2000, seed=5)
    b = pw.simulated_power(3292, 0.06, runs=2000, seed=5)
    assert a == b


def test_t_pow_8_refuses_bad_inputs():
    with pytest.raises(ValueError):
        pw.exact_power(0, 0.1)
    with pytest.raises(ValueError):
        pw.exact_power(100, 1.5)
    with pytest.raises(ValueError):
        pw.simulated_power(100, 0.1, runs=0, seed=0)


def test_t_pow_9_reference_table_has_every_requested_row():
    table = pw.power_table(n_by_label={"MILK10k test, all types": 1200, "melanoma alone": 216},
                           true_rates=(0.06, 0.08), alphas=(0.05, 0.05 / 3))
    assert len(table) == 2 * 2 * 2
    assert set(table["alpha"]) == {0.05, 0.05 / 3}
    assert {"label", "n", "true_rate", "alpha", "power_exact"} <= set(table.columns)


def test_t_pow_10_a_binomial_tie_at_alpha_rejects():
    # With beta = 0.5 and n = 4, P(X >= 3) = 5/16 exactly: a test at alpha = 5/16 rejects at 3 misses (<= alpha).
    assert pw.rejection_threshold(4, beta=0.5, alpha=5 / 16) == 3


def test_t_pow_11_calibration_draw_false_alarm_is_reproducible_and_a_rate():
    a = pw.calibration_draw_false_alarm(n_cal=440, n_target=1655, beta=0.05, delta=0.10, alpha=0.05,
                                        runs=4000, seed=3)
    b = pw.calibration_draw_false_alarm(n_cal=440, n_target=1655, beta=0.05, delta=0.10, alpha=0.05,
                                        runs=4000, seed=3)
    assert a == b
    rate, se = a
    assert 0.0 <= rate <= 1.0 and se >= 0.0


def test_t_pow_12_large_calibration_recovers_the_exact_null_size():
    # With a huge calibration set the threshold's true miss rate is almost exactly beta: the false alarm must
    # approach the exact test's power at beta, within three standard errors.
    rate, se = pw.calibration_draw_false_alarm(n_cal=2_000_000, n_target=1655, beta=0.05, delta=0.10,
                                               alpha=0.05, runs=20000, seed=5)
    assert abs(rate - pw.exact_power(1655, 0.05)) <= 3 * max(se, 1e-3)


def test_t_pow_13_mix_only_false_alarm_rises_with_weight_on_the_harder_type():
    import numpy as np
    rng = np.random.default_rng(0)
    pool = {"MEL": rng.uniform(0.0, 1.0, 2000) ** 0.5, "BCC": rng.uniform(0.0, 1.0, 2000) ** 3,
            "SCC": rng.uniform(0.0, 1.0, 2000) ** 2}
    cal = {"MEL": 251, "BCC": 152, "SCC": 37}
    even = {"MEL": 1 / 3, "BCC": 1 / 3, "SCC": 1 / 3}
    bcc_heavy = {"MEL": 0.05, "BCC": 0.9, "SCC": 0.05}  # BCC scores are lowest here, so BCC is the harder type
    low, _ = pw.mix_only_false_alarm(pool, cal, even, n_target=1655, beta=0.05, delta=0.10, alpha=0.05,
                                     runs=2000, seed=2)
    high, _ = pw.mix_only_false_alarm(pool, cal, bcc_heavy, n_target=1655, beta=0.05, delta=0.10, alpha=0.05,
                                      runs=2000, seed=2)
    assert high > low


def test_t_pow_14_mix_only_refuses_a_missing_type_or_bad_mix():
    import numpy as np
    pool = {"MEL": np.linspace(0, 1, 300), "BCC": np.linspace(0, 1, 300)}
    with pytest.raises(ValueError):
        pw.mix_only_false_alarm(pool, {"MEL": 251, "BCC": 152}, {"MEL": 0.5, "BCC": 0.5}, n_target=100,
                                beta=0.05, delta=0.10, alpha=0.05, runs=10, seed=0)
    with pytest.raises(ValueError):
        pw.mix_only_false_alarm({"MEL": np.linspace(0, 1, 300), "BCC": np.linspace(0, 1, 300),
                                 "SCC": np.linspace(0, 1, 300)},
                                {"MEL": 251, "BCC": 152, "SCC": 37}, {"MEL": 0.5, "BCC": 0.4, "SCC": 0.4},
                                n_target=100, beta=0.05, delta=0.10, alpha=0.05, runs=10, seed=0)


def test_t_pow_15_uniform_pools_match_the_calibration_draw_and_are_reproducible():
    # With uniform score pools every type has the same miss curve F(lambda) = lambda, so the mix-only rate equals the
    # threshold's own rate, Beta(r+1, n - r): the same law as calibration_draw_false_alarm. Anchored analytically.
    import numpy as np
    rng = np.random.default_rng(1)
    pools = {t: rng.uniform(0.0, 1.0, 20000) for t in ("MEL", "BCC", "SCC")}
    mix = {"MEL": 0.2, "BCC": 0.5, "SCC": 0.3}
    cal = {"MEL": 251, "BCC": 152, "SCC": 37}
    m, mse = pw.mix_only_false_alarm(pools, cal, mix, n_target=1655, runs=4000, seed=9)
    c, cse = pw.calibration_draw_false_alarm(440, 1655, runs=40000, seed=9)
    assert abs(m - c) <= 3 * np.hypot(mse, cse) + 0.005
    again, _ = pw.mix_only_false_alarm(pools, cal, mix, n_target=1655, runs=4000, seed=9)
    assert again == m


def test_t_pow_16_mix_only_depends_on_the_seed():
    import numpy as np
    rng = np.random.default_rng(2)
    pools = {t: rng.uniform(0.0, 1.0, 5000) for t in ("MEL", "BCC", "SCC")}
    cal = {"MEL": 251, "BCC": 152, "SCC": 37}
    mix = {"MEL": 0.2, "BCC": 0.5, "SCC": 0.3}
    a, _ = pw.mix_only_false_alarm(pools, cal, mix, n_target=1655, runs=500, seed=1)
    b, _ = pw.mix_only_false_alarm(pools, cal, mix, n_target=1655, runs=500, seed=2)
    assert a != b


def test_t_pow_17_calibration_draw_matches_the_exact_integral():
    # Exact reference: integrate binom.sf(k-1, n, x) against the Beta(r+1, n-r) density of the threshold's true rate.
    import numpy as np
    from scipy.integrate import trapezoid
    from scipy.stats import beta as beta_dist
    from triage.guarantee.threshold import tolerated_misses
    r = tolerated_misses(440, beta=0.05, delta=0.10)
    k = pw.rejection_threshold(1655, beta=0.05, alpha=0.05)
    grid = np.linspace(0.0, 1.0, 400001)
    integrand = beta_dist.pdf(grid[1:-1], r + 1, 440 - r) * binom.sf(k - 1, 1655, grid[1:-1])
    exact = float(trapezoid(integrand, grid[1:-1]))
    rate, se = pw.calibration_draw_false_alarm(440, 1655, runs=200000, seed=4)
    assert abs(rate - exact) <= 3 * se + 1e-4


def test_t_pow_18_a_score_equal_to_the_threshold_is_not_a_miss_in_the_mix_only_scenario():
    # Every score equals 0.5, so lambda = 0.5 and no cancer is strictly below it: the rate must be 0, not 1.
    import numpy as np
    pools = {t: np.full(500, 0.5) for t in ("MEL", "BCC", "SCC")}
    rate, _ = pw.mix_only_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37},
                                      {"MEL": 1 / 3, "BCC": 1 / 3, "SCC": 1 / 3}, n_target=1655,
                                      runs=200, seed=1)
    assert rate == 0.0
