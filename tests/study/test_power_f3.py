"""F3: melanoma alone under one pooled threshold, using per-type ISIC out-of-fold curves (review-15 F3), and the exact
threshold-sampling false alarm (review-15 F9). Scores here are ISIC out-of-fold scores or invented ones. No MILK10k or
PAD-UFES-20 score is read by these functions.
"""
from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import betabinom

from triage.study import power as pw
from triage.study import power_f3 as f3


def test_exact_threshold_sampling_false_alarm_matches_the_beta_binomial_tail():
    # threshold true miss rate ~ Beta(r + 1, n - r) with r = 15 for n = 440; misses ~ Binomial(3287, rate)
    exact = pw.threshold_sampling_exact(440, 3287, alpha=0.05)
    assert exact == pytest.approx(betabinom.sf(186 - 1, 3287, 16, 425), abs=1e-12)
    assert exact == pytest.approx(0.02710, abs=5e-5)


def test_exact_false_alarm_agrees_with_a_long_monte_carlo_run():
    exact = pw.threshold_sampling_exact(440, 3287, alpha=0.05)
    rng = np.random.default_rng(12)
    rates = rng.beta(16, 425, size=400_000)
    mc = np.mean(rng.binomial(3287, rates) >= 186)
    se = np.sqrt(exact * (1 - exact) / 400_000)
    assert abs(mc - exact) <= 4 * se


def test_melanoma_rejection_count_is_17_at_0_05_and_19_at_strict_holm_level():
    assert pw.rejection_threshold(216, alpha=0.05) == 17
    assert pw.rejection_threshold(216, alpha=0.05 / 3) == 19


def _pools(mel, bcc, scc):
    return {"MEL": np.asarray(mel, dtype=float), "BCC": np.asarray(bcc, dtype=float),
            "SCC": np.asarray(scc, dtype=float)}


def test_when_no_melanoma_scores_below_any_threshold_the_melanoma_false_alarm_is_zero():
    pools = _pools(mel=np.full(500, 10.0), bcc=np.linspace(-1, 1, 500), scc=np.linspace(-1, 1, 500))
    out = f3.melanoma_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37}, n_mel=216, alpha=0.05,
                                  runs=500, seed=3)
    assert out["rate"] == 0.0 and out["mean_true_rate"] == 0.0


def test_pooled_threshold_can_leave_melanoma_above_five_percent():
    # melanoma scores sit lower than the other types, so the pooled 5% rule sets a threshold above many melanomas
    rng = np.random.default_rng(4)
    pools = _pools(mel=rng.normal(-0.5, 1, 4000), bcc=rng.normal(1.0, 1, 4000), scc=rng.normal(0.5, 1, 4000))
    out = f3.melanoma_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37}, n_mel=216, alpha=0.05,
                                  runs=2000, seed=5)
    assert out["mean_true_rate"] > 0.05
    assert out["rate"] > 0.05


def test_all_types_false_alarm_uses_the_source_shares_and_the_same_rule():
    pools = _pools(mel=np.linspace(-2, 2, 1000), bcc=np.linspace(-2, 2, 1000), scc=np.linspace(-2, 2, 1000))
    out = f3.all_types_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37}, n_all=3287, alpha=0.05,
                                   runs=400, seed=6)
    assert 0.0 <= out["rate"] <= 1.0
    assert out["n_all"] == 3287 and out["n_mel"] is None


def test_f3_is_reproducible_and_states_its_curve_source():
    pools = _pools(mel=np.linspace(-2, 2, 800), bcc=np.linspace(-1, 3, 800), scc=np.linspace(-1, 3, 800))
    a = f3.melanoma_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37}, n_mel=216, alpha=0.05, runs=300,
                                seed=7)
    b = f3.melanoma_false_alarm(pools, {"MEL": 251, "BCC": 152, "SCC": 37}, n_mel=216, alpha=0.05, runs=300,
                                seed=7)
    assert a == b
    assert a["curve"] == "per-type ISIC out-of-fold scores (plug-in empirical curve)"


def test_bad_pools_raise():
    with pytest.raises(ValueError):
        f3.melanoma_false_alarm({"MEL": np.array([1.0])}, {"MEL": 1, "BCC": 1, "SCC": 1}, n_mel=10, alpha=0.05,
                                runs=5, seed=0)
    with pytest.raises(ValueError):
        f3.melanoma_false_alarm(_pools([np.nan], [1.0], [1.0]), {"MEL": 1, "BCC": 1, "SCC": 1}, n_mel=10,
                                alpha=0.05, runs=5, seed=0)
