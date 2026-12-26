"""H2 direction: the sign of the mix term, from out-of-fold ISIC `train` miss rates and PAD-UFES-20 cancer COUNTS.

Synthetic rows only. No MILK10k or PAD-UFES-20 score is read by these tests.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from triage.study import direction as d


def _rows(n_mel, n_bcc, n_scc, mr, seed=0, n_neg=200):
    """Confirmed cancers with per-type miss rates mr (fraction of scores below 0.5 is the miss)."""
    rng = np.random.default_rng(seed)
    rows = []
    for k, (sub, n) in enumerate((("MEL", n_mel), ("BCC", n_bcc), ("SCC", n_scc))):
        misses = int(round(mr[sub] * n))
        scores = np.concatenate([rng.uniform(0.0, 0.49, misses), rng.uniform(0.51, 1.0, n - misses)])
        for i, s in enumerate(scores):
            rows.append({"group": f"{sub}{i}", "subtype": sub, "y": 1, "confirmed": True, "score": float(s)})
    for i in range(n_neg):
        rows.append({"group": f"N{i}", "subtype": "NONE", "y": 0, "confirmed": False,
                     "score": float(rng.uniform(0.0, 0.3))})
    return pd.DataFrame(rows)


def test_t_dir_1_same_mix_gives_zero_mix_term():
    mix = {"MEL": 0.5, "BCC": 0.3, "SCC": 0.2}
    mr = {"MEL": 0.10, "BCC": 0.02, "SCC": 0.20}
    assert d.mix_term(mix, dict(mix), mr) == pytest.approx(0.0, abs=1e-12)


def test_t_dir_2_mix_term_matches_decompose_with_source_rates():
    mix_s = {"MEL": 0.57, "BCC": 0.35, "SCC": 0.08}
    mix_t = {"MEL": 0.04, "BCC": 0.79, "SCC": 0.17}
    mr = {"MEL": 0.10, "BCC": 0.02, "SCC": 0.20}
    expected = sum((mix_t[s] - mix_s[s]) * mr[s] for s in mix_s)
    assert d.mix_term(mix_s, mix_t, mr) == pytest.approx(expected)


def test_t_dir_3_shift_to_a_harder_type_gives_positive_term_and_negative_when_easier():
    mix_s = {"MEL": 0.5, "BCC": 0.3, "SCC": 0.2}
    mix_more_bcc = {"MEL": 0.4, "BCC": 0.4, "SCC": 0.2}
    harder_bcc = {"MEL": 0.10, "BCC": 0.20, "SCC": 0.10}
    easier_bcc = {"MEL": 0.10, "BCC": 0.02, "SCC": 0.10}
    assert d.mix_term(mix_s, mix_more_bcc, harder_bcc) > 0
    assert d.mix_term(mix_s, mix_more_bcc, easier_bcc) < 0


def test_t_dir_4_sign_label_three_way():
    assert d.sign_label(0.01, 0.03) == "positive"
    assert d.sign_label(-0.03, -0.01) == "negative"
    assert d.sign_label(-0.01, 0.02) == "unclear"


def test_t_dir_5_sign_label_refuses_missing_or_inverted_interval():
    with pytest.raises(ValueError):
        d.sign_label(float("nan"), 0.1)
    with pytest.raises(ValueError):
        d.sign_label(0.2, 0.1)


def test_t_dir_6_miss_rates_are_per_type_fractions_below_threshold():
    rows = _rows(10, 10, 10, {"MEL": 0.2, "BCC": 0.0, "SCC": 0.5})
    cancers = rows[rows["y"] == 1]
    mr = d.miss_rates(cancers, lam=0.5)
    assert mr["MEL"] == pytest.approx(0.2)
    assert mr["BCC"] == pytest.approx(0.0)
    assert mr["SCC"] == pytest.approx(0.5)


def test_t_dir_7_bootstrap_detects_a_real_mix_effect():
    rows = _rows(300, 300, 60, {"MEL": 0.02, "BCC": 0.20, "SCC": 0.02}, seed=1)
    pad = {"MEL": 36, "BCC": 646, "SCC": 140}
    res = d.direction_for_model(rows, pad, n_boot=300, seed=3)
    assert res["mix_low"] > 0
    assert res["sign"] == "positive"


def test_t_dir_8_negative_control_same_mix_interval_contains_zero():
    rows = _rows(300, 300, 60, {"MEL": 0.10, "BCC": 0.10, "SCC": 0.10}, seed=2)
    same = {"MEL": 300, "BCC": 300, "SCC": 60}
    res = d.direction_for_model(rows, same, n_boot=300, seed=4)
    assert res["mix_low"] <= 0 <= res["mix_high"]
    assert res["sign"] == "unclear"


def test_t_dir_9_bootstrap_is_reproducible_with_fixed_seed():
    rows = _rows(200, 200, 40, {"MEL": 0.05, "BCC": 0.1, "SCC": 0.05}, seed=5)
    pad = {"MEL": 36, "BCC": 646, "SCC": 140}
    a = d.direction_for_model(rows, pad, n_boot=100, seed=7)
    b = d.direction_for_model(rows, pad, n_boot=100, seed=7)
    assert a["mix_low"] == b["mix_low"] and a["mix_high"] == b["mix_high"]


def test_t_dir_10_refuses_rows_without_confirmed_cancers_or_types():
    rows = _rows(50, 50, 50, {"MEL": 0.1, "BCC": 0.1, "SCC": 0.1})
    rows = rows[rows["y"] == 0]
    with pytest.raises(ValueError):
        d.direction_for_model(rows, {"MEL": 36, "BCC": 646, "SCC": 140}, n_boot=10, seed=0)


def test_t_dir_11_pad_counts_must_name_the_three_cancer_types():
    rows = _rows(50, 50, 50, {"MEL": 0.1, "BCC": 0.1, "SCC": 0.1})
    with pytest.raises(ValueError):
        d.direction_for_model(rows, {"MEL": 36, "BCC": 646}, n_boot=10, seed=0)


def test_t_dir_12_a_score_exactly_at_the_threshold_is_not_a_miss():
    cancers = pd.DataFrame({"subtype": ["MEL", "BCC", "SCC", "MEL"], "score": [0.5, 0.5, 0.2, 0.5],
                            "y": 1, "confirmed": True})
    mr = d.miss_rates(cancers, lam=0.5)
    assert mr["MEL"] == pytest.approx(0.0)
    assert mr["BCC"] == pytest.approx(0.0)
    assert mr["SCC"] == pytest.approx(1.0)


def test_t_dir_13_small_pad_counts_widen_the_interval():
    rows = _rows(300, 300, 60, {"MEL": 0.05, "BCC": 0.15, "SCC": 0.05}, seed=6)
    # Same proportions (3:6:2), so the same point estimate; only the uncertainty from the counts differs.
    small = d.direction_for_model(rows, {"MEL": 3, "BCC": 6, "SCC": 2}, n_boot=400, seed=8)
    large = d.direction_for_model(rows, {"MEL": 3000, "BCC": 6000, "SCC": 2000}, n_boot=400, seed=8)
    assert abs(small["mix_point"] - large["mix_point"]) < 1e-12
    assert (small["mix_high"] - small["mix_low"]) > (large["mix_high"] - large["mix_low"])


def test_t_dir_14_fewer_than_45_confirmed_cancers_is_refused():
    rows = _rows(20, 15, 5, {"MEL": 0.1, "BCC": 0.1, "SCC": 0.1})
    with pytest.raises(ValueError, match="45"):
        d.direction_for_model(rows, {"MEL": 36, "BCC": 646, "SCC": 140}, n_boot=20, seed=0)


def test_t_dir_15_interval_is_the_2_5_and_97_5_percentiles():
    low, high = d.interval_from_draws(np.arange(1, 101, dtype=float))
    assert low == pytest.approx(3.475)
    assert high == pytest.approx(97.525)
    with pytest.raises(ValueError):
        d.interval_from_draws(np.array([np.nan]))
