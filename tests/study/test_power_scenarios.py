"""The H1 scenario runner (ruling 4): the nothing-changed and mix-only scenarios on the ELIGIBLE MILK10k counts."""
from __future__ import annotations

import numpy as np
import pytest

from triage.study import power_scenarios as ps


def _pool():
    rng = np.random.default_rng(3)
    return {"MEL": rng.uniform(0, 1, 4000), "BCC": rng.uniform(0, 1, 4000), "SCC": rng.uniform(0, 1, 4000)}


def test_model_scenarios_returns_the_three_scenarios_with_rates_in_range():
    out = ps.model_scenarios(_pool(), {"MEL": 251, "BCC": 152, "SCC": 37},
                             {"MEL": 216, "BCC": 2422, "SCC": 649}, runs=300, seed=4)
    assert set(out) == {"calib_draw_all", "calib_draw_melanoma", "mix_only_eligible"}
    for key, value in out.items():
        assert 0.0 <= value["rate"] <= 1.0 and value["se"] >= 0.0, key


def test_model_scenarios_is_reproducible_with_a_fixed_seed():
    args = (_pool(), {"MEL": 251, "BCC": 152, "SCC": 37}, {"MEL": 216, "BCC": 2422, "SCC": 649})
    assert ps.model_scenarios(*args, runs=200, seed=8) == ps.model_scenarios(*args, runs=200, seed=8)


def test_model_scenarios_refuses_missing_counts():
    with pytest.raises(ValueError):
        ps.model_scenarios(_pool(), {"MEL": 251, "BCC": 152}, {"MEL": 216, "BCC": 2422, "SCC": 649},
                           runs=10, seed=0)


def test_model_scenarios_mix_only_depends_on_which_type_the_target_weights():
    rng = np.random.default_rng(5)
    pool = {"MEL": rng.uniform(0, 1, 4000) ** 0.5, "BCC": rng.uniform(0, 1, 4000) ** 3,
            "SCC": rng.uniform(0, 1, 4000)}  # BCC scores are lowest here: BCC is the harder type
    cal = {"MEL": 251, "BCC": 152, "SCC": 37}
    bcc_heavy = ps.model_scenarios(pool, cal, {"MEL": 10, "BCC": 900, "SCC": 90}, runs=400, seed=3)
    mel_heavy = ps.model_scenarios(pool, cal, {"MEL": 900, "BCC": 10, "SCC": 90}, runs=400, seed=3)
    assert bcc_heavy["mix_only_eligible"]["rate"] > mel_heavy["mix_only_eligible"]["rate"]
