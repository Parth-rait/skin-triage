"""The power report: one row per (model, scenario, n, rate, alpha); no superseded PAD-mix rows (ruling 4)."""
from __future__ import annotations

import pytest

from triage.study import power_report as prp


def _counts():
    return {"MEL": 216, "BCC": 2422, "SCC": 649, "total": 3287}


def _isic():
    return {"dinov2_vitb14": {"miss_rate": 0.025, "per_type": {"MEL": {"misses": 10, "n": 251},
                                                             "BCC": {"misses": 0, "n": 153},
                                                             "SCC": {"misses": 1, "n": 37}}}}


def test_rows_cover_every_scenario_and_alpha_and_carry_their_inputs():
    rows = prp.build_rows(_counts(), _isic(), alphas=(0.05, 0.05 / 3), runs=500, seed=1)
    assert rows
    assert {r["alpha"] for r in rows} == {0.05, 0.05 / 3}
    for r in rows:
        assert {"model", "scenario", "n", "true_rate", "alpha", "power_exact", "power_sim", "sim_se"} <= set(r)


def test_no_superseded_pad_mix_row_is_produced():
    rows = prp.build_rows(_counts(), _isic(), alphas=(0.05,), runs=200, seed=1)
    assert not any("PAD" in r["scenario"] for r in rows)


def test_false_alarm_rows_are_at_the_null_boundary_rate():
    rows = prp.build_rows(_counts(), _isic(), alphas=(0.05,), runs=200, seed=1)
    fa = [r for r in rows if r["scenario"].startswith("false alarm") and "all types" in r["scenario"]]
    assert fa and all(r["true_rate"] == pytest.approx(0.05) for r in fa)


def test_refuses_a_count_table_without_all_three_types():
    with pytest.raises(ValueError):
        prp.build_rows({"MEL": 1, "BCC": 2, "total": 3}, _isic(), alphas=(0.05,), runs=10, seed=0)
