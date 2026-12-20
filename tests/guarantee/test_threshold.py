import math
import numpy as np
import pytest
from triage.guarantee.threshold import tolerated_misses, fit_threshold, cp_upper, group_threshold

def test_T4_1_tolerated_misses():
    assert [tolerated_misses(n) for n in (0, 44, 45, 76, 77, 143, 441)] == [-1, -1, 0, 0, 1, 3, 15]

def test_T4_2_right_order_statistic():
    assert fit_threshold(np.arange(1, 46) / 100) == 0.01
    assert fit_threshold(np.arange(1, 101) / 1000) == 0.002

def test_T4_3_other_targets_need_other_counts():
    assert tolerated_misses(113, beta=0.02) == -1 and tolerated_misses(114, beta=0.02) == 0
    assert tolerated_misses(21, beta=0.10) == -1 and tolerated_misses(22, beta=0.10) == 0

def test_T4_4_too_few_cancers_refers_everyone():
    assert fit_threshold(np.array([])) == -math.inf
    assert fit_threshold(np.arange(44) / 100) == -math.inf

def test_T4_5_bad_scores_are_refused():
    with pytest.raises(ValueError):
        fit_threshold(np.array([0.1, np.nan] * 50))

def test_T4_6_upper_bound():
    assert cp_upper(0, 45, 0.10) == pytest.approx(0.04988, abs=1e-5)
    assert cp_upper(1, 100, 0.10) == pytest.approx(0.03834, abs=1e-5)
    assert cp_upper(3, 3, 0.10) == 1.0 and cp_upper(0, 0, 0.10) == 1.0

def test_T4_7_unknown_group_uses_lowest():
    assert group_threshold(None, {"F:I-II": 0.30, "F:V-VI": 0.20}) == 0.20
    assert group_threshold(None, {"F:I-II": 0.30, "F:V-VI": -math.inf}) == -math.inf


# ---- additional validation tests (not in plan.md; input checks only) ----

def test_extra_tolerated_misses_negative_n_raises():
    with pytest.raises(ValueError):
        tolerated_misses(-1)

def test_extra_fit_threshold_inf_raises():
    with pytest.raises(ValueError):
        fit_threshold(np.array([0.1, np.inf] * 50))

def test_extra_fit_threshold_nan_raises_even_when_too_few():
    with pytest.raises(ValueError):
        fit_threshold(np.array([np.nan]))

def test_extra_fit_threshold_returns_exact_order_statistic():
    scores = np.random.default_rng(1).uniform(size=441)
    r = tolerated_misses(441)
    assert r == 15
    assert fit_threshold(scores) == float(np.sort(scores)[15])

def test_extra_cp_upper_rejects_bad_counts():
    with pytest.raises(ValueError):
        cp_upper(5, 3, 0.10)
    with pytest.raises(ValueError):
        cp_upper(-1, 3, 0.10)

def test_extra_group_threshold_empty_raises():
    with pytest.raises(ValueError):
        group_threshold(None, {})

def test_extra_group_threshold_known_group_uses_own_value():
    assert group_threshold("F:V-VI", {"F:I-II": 0.30, "F:V-VI": 0.20}) == 0.20
