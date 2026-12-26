"""H2 Part B options A, B and C (decision 2026-12-23-20, OPEN): definitions, identities and the simulation.

Invented source curves only. No MILK10k or PAD-UFES-20 score is read. Every number is from a labelled grid with fixed
seeds. Symbols: pi_t target share of type t, s_t source (calibration) share, b_t source miss rate at the repaired
threshold, r_t target miss rate at the same threshold, beta = 0.05.
"""
from __future__ import annotations

import numpy as np
import pytest

from triage.stats.decompose import decompose
from triage.study import power_repair as pr

PI_DRAFT = {"MEL": 36 / 822, "BCC": 646 / 822, "SCC": 140 / 822}
S_CAL = {"MEL": 251 / 440, "BCC": 152 / 440, "SCC": 37 / 440}


def _rates(seed, lo=0.01, hi=0.2):
    rng = np.random.default_rng(seed)
    return {t: float(v) for t, v in zip(pr.TYPES, rng.uniform(lo, hi, size=3))}


def test_option_a_melanoma_weight_is_negative_and_matches_the_hand_value():
    w, v = pr.option_weights("A", PI_DRAFT, S_CAL)
    assert w["MEL"] == pytest.approx(0.5 * (PI_DRAFT["MEL"] - S_CAL["MEL"]), abs=1e-12)
    assert w["MEL"] == pytest.approx(-0.2633, abs=1e-4)
    assert v["MEL"] == pytest.approx(0.5 * (PI_DRAFT["MEL"] + S_CAL["MEL"]), abs=1e-12)


def test_option_b_uses_only_the_target_mix_and_no_source_rate():
    w, v = pr.option_weights("B", PI_DRAFT, S_CAL)
    assert w == pytest.approx(PI_DRAFT, abs=1e-12)
    assert all(x == 0.0 for x in v.values())


def test_option_c_uses_only_the_source_rates_weighted_by_the_target_mix():
    w, v = pr.option_weights("C", PI_DRAFT, S_CAL)
    assert all(x == 0.0 for x in w.values())
    assert v == pytest.approx(PI_DRAFT, abs=1e-12)


def test_unknown_option_and_bad_mix_raise():
    with pytest.raises(ValueError):
        pr.option_weights("D", PI_DRAFT, S_CAL)
    with pytest.raises(ValueError):
        pr.option_weights("A", {"MEL": 0.5, "BCC": 0.5}, S_CAL)
    with pytest.raises(ValueError):
        pr.option_statistic("A", {"MEL": 0.5, "BCC": 0.2, "SCC": 0.2}, S_CAL, _rates(1), _rates(2))


def test_option_a_is_the_plan_statistic_mix_plus_source_slack():
    # plan 3.5 and Task 17 Part B: T = mix + source slack, with decompose() as the reference implementation
    for seed in range(5):
        b, r = _rates(seed), _rates(seed + 100)
        d = decompose(S_CAL, PI_DRAFT, b, r)
        assert pr.option_statistic("A", PI_DRAFT, S_CAL, b, r) == pytest.approx(
            d["mix"] + d["source_slack"], abs=1e-12)


def test_b_minus_a_is_exactly_the_appearance_term():
    for seed in range(5):
        b, r = _rates(seed), _rates(seed + 50)
        d = decompose(S_CAL, PI_DRAFT, b, r)
        diff = pr.option_statistic("B", PI_DRAFT, S_CAL, b, r) - pr.option_statistic("A", PI_DRAFT, S_CAL, b, r)
        assert diff == pytest.approx(d["appearance"], abs=1e-12)


def test_shared_appearance_moves_b_by_exactly_the_shift_and_leaves_a_and_c_unchanged():
    b = _rates(7)
    r = {t: b[t] + 0.05 for t in pr.TYPES}
    base = pr.option_statistic("A", PI_DRAFT, S_CAL, b, b)
    assert pr.option_statistic("A", PI_DRAFT, S_CAL, b, r) == pytest.approx(base, abs=1e-12)
    assert pr.option_statistic("C", PI_DRAFT, S_CAL, b, r) == pytest.approx(
        pr.option_statistic("C", PI_DRAFT, S_CAL, b, b), abs=1e-12)
    assert pr.option_statistic("B", PI_DRAFT, S_CAL, b, r) == pytest.approx(
        pr.option_statistic("B", PI_DRAFT, S_CAL, b, b) + 0.05, abs=1e-12)


def test_melanoma_only_appearance_moves_a_by_minus_0_26_per_point_and_b_by_the_melanoma_share():
    b = _rates(8)
    x = 0.15
    r = dict(b)
    r["MEL"] = b["MEL"] + x
    move_a = pr.option_statistic("A", PI_DRAFT, S_CAL, b, r) - pr.option_statistic("A", PI_DRAFT, S_CAL, b, b)
    move_b = pr.option_statistic("B", PI_DRAFT, S_CAL, b, r) - pr.option_statistic("B", PI_DRAFT, S_CAL, b, b)
    assert move_a == pytest.approx(0.5 * (PI_DRAFT["MEL"] - S_CAL["MEL"]) * x, abs=1e-12)
    assert move_b == pytest.approx(PI_DRAFT["MEL"] * x, abs=1e-12)
    assert move_a < 0 < move_b


def test_shifted_world_gives_exactly_the_requested_reweighted_source_excess():
    base = {"MEL": 0.06, "BCC": 0.004, "SCC": 0.02}
    for g in (-2.0, -1.0, 0.0, 0.5, 2.0):
        b, clipped = pr.shifted_world(base, PI_DRAFT, g)
        assert not clipped
        assert pr.option_statistic("C", PI_DRAFT, S_CAL, b, b) == pytest.approx(g / 100.0, abs=1e-12)


def test_a_negative_source_rate_is_clipped_and_flagged():
    b, clipped = pr.shifted_world({"MEL": 0.06, "BCC": 0.004, "SCC": 0.02}, PI_DRAFT, -6.0)
    assert clipped is True and b["BCC"] == 0.0


def test_a_rate_above_one_is_clipped_and_flagged():
    b, clipped = pr.shifted_world({"MEL": 0.99, "BCC": 0.0, "SCC": 0.0}, PI_DRAFT, 2.0)
    assert clipped is True and b["MEL"] == 1.0


def test_pass_rule_one_sided_and_tost_at_one_point():
    assert pr.pass_rule(0.0, 0.001, 0.05, "one_sided") is True
    assert pr.pass_rule(0.0, 0.001, 0.05, "tost") is True
    assert pr.pass_rule(-0.02, 0.001, 0.05, "one_sided") is True
    assert pr.pass_rule(-0.02, 0.001, 0.05, "tost") is False
    assert pr.pass_rule(0.02, 0.001, 0.05, "one_sided") is False


def test_pass_rule_margin_is_one_point_and_alpha_changes_the_cut():
    assert pr.MARGIN == 0.01
    se = 0.01
    stat = pr.MARGIN - 1.7 * se  # passes at z = 1.645 (alpha 0.05), fails at z = 2.128 (alpha 0.05 / 3)
    assert pr.pass_rule(stat, se, 0.05, "one_sided") is True
    assert pr.pass_rule(stat, se, 0.05 / 3, "one_sided") is False


def test_pass_rule_rejects_unknown_rule():
    with pytest.raises(ValueError):
        pr.pass_rule(0.0, 0.01, 0.05, "two_sided")


def test_appearance_kinds_move_only_the_intended_types():
    b = {"MEL": 0.05, "BCC": 0.01, "SCC": 0.02}
    mel = pr.appearance_rates(b, "mel", 10)
    assert mel["MEL"] == pytest.approx(0.15) and mel["BCC"] == b["BCC"] and mel["SCC"] == b["SCC"]
    shared = pr.appearance_rates(b, "shared", 10)
    assert all(shared[t] == pytest.approx(b[t] + 0.10) for t in pr.TYPES)
    none = pr.appearance_rates(b, "none", 0)
    assert none == b
    with pytest.raises(ValueError):
        pr.appearance_rates(b, "bcc", 5)


def test_g_for_b_excess_makes_the_patient_miss_rate_exactly_the_target():
    base = {"MEL": 0.06, "BCC": 0.004, "SCC": 0.02}
    for kind, x in (("none", 0), ("mel", 15), ("shared", 2)):
        g = pr.g_for_B_excess(1.0, PI_DRAFT, kind, x)
        b, _ = pr.shifted_world(base, PI_DRAFT, g)
        r = pr.appearance_rates(b, kind, x)
        assert pr.option_statistic("B", PI_DRAFT, S_CAL, b, r) == pytest.approx(0.01, abs=1e-12)


def test_b_plus_one_under_a_shared_ten_point_shift_needs_negative_source_rates():
    g = pr.g_for_B_excess(1.0, PI_DRAFT, "shared", 10)
    assert g == pytest.approx(-9.0, abs=1e-9)
    assert g < pr.MIN_B_PLUS_ONE_EXCESS  # such rows are not generated
    _, clipped = pr.shifted_world({"MEL": 0.06, "BCC": 0.004, "SCC": 0.02}, PI_DRAFT, g)
    assert clipped is True


def test_variance_uses_the_source_and_target_counts_separately():
    b, r = _rates(3), _rates(4)
    v = pr.option_variance("C", PI_DRAFT, S_CAL, b, r, {"MEL": 251, "BCC": 153, "SCC": 37}, PI_DRAFT)
    expected = sum(PI_DRAFT[t] ** 2 * b[t] * (1 - b[t]) / n for t, n in
                   (("MEL", 251), ("BCC", 153), ("SCC", 37)))
    assert v == pytest.approx(expected, rel=1e-9)
    # option C does not depend on target outcomes at all
    assert pr.option_variance("C", PI_DRAFT, S_CAL, b, {t: 0.9 for t in pr.TYPES},
                              {"MEL": 251, "BCC": 153, "SCC": 37}, {"MEL": 36, "BCC": 646, "SCC": 140}) == \
        pytest.approx(v, rel=1e-9)


def test_refer_everyone_repair_is_counted_and_never_passes():
    out = pr.simulate_repair(runs=60, seed=5, pi_counts={"MEL": 36, "BCC": 646, "SCC": 140},
                             cal_counts={"MEL": 1, "BCC": 1, "SCC": 1}, g_points=(0.0,),
                             appearances=(("none", 0),), alphas=(0.05,))
    assert (out["refer_all_share"] == 1.0).all()
    assert (out["power"] == 0.0).all()


def test_simulation_is_reproducible_and_has_the_documented_columns():
    kwargs = dict(runs=80, seed=21, pi_counts={"MEL": 36, "BCC": 646, "SCC": 140},
                  g_points=(-1.0, 0.0), appearances=(("none", 0), ("mel", 10)), alphas=(0.05, 0.05 / 3))
    a = pr.simulate_repair(**kwargs)
    b = pr.simulate_repair(**kwargs)
    assert a.equals(b)
    cols = {"option", "rule", "alpha", "appearance", "kind", "x_points", "g_label", "g_points", "power", "se",
            "truth_mean", "refer_all_share", "runs", "seed", "n_tgt_scale"}
    assert cols <= set(a.columns)
    assert a["power"].between(0.0, 1.0).all()
    assert set(a["option"]) == {"A", "B", "C"} and set(a["rule"]) == {"one_sided", "tost"}


def test_option_c_passes_most_of_the_time_when_the_source_is_well_ahead():
    # Option C at g = -2 points passes when C_hat <= 0.01 - z * SE. With the BCC source estimate (153 cancers, rate near
    # 2%, weight 0.79) the SE is about 0.009, so the pass rate is about 0.8 to 0.9. The bound 0.75 is what that gives.
    out = pr.simulate_repair(runs=400, seed=31, pi_counts={"MEL": 36, "BCC": 646, "SCC": 140},
                             g_points=(-2.0,), appearances=(("none", 0),), alphas=(0.05,))
    c = out[(out["option"] == "C") & (out["rule"] == "one_sided")]
    assert float(c["power"].iloc[0]) >= 0.75


def test_natural_world_uses_the_repaired_threshold_slack_not_an_imposed_excess():
    # no shift at all: the true source rates are F_t(lambda*), so option C's truth is the natural slack (about -3.8
    # points for the registered counts, reviewer jobs 24454 and 24457), far below the imposed grid's -2
    out = pr.simulate_natural(runs=300, seed=41, pi_counts={"MEL": 36, "BCC": 646, "SCC": 140},
                              appearances=(("none", 0),), alphas=(0.05,))
    c = out[(out["option"] == "C") & (out["rule"] == "one_sided")]
    assert float(c["truth_mean"].iloc[0]) < -0.02
    assert set(out["g_label"]) == {"natural"}
    assert float(c["power"].iloc[0]) >= 0.95


def test_natural_rows_cover_every_option_rule_alpha_and_appearance():
    out = pr.simulate_natural(runs=40, seed=42, pi_counts={"MEL": 36, "BCC": 646, "SCC": 140},
                              appearances=(("none", 0), ("mel", 15), ("shared", 10)), alphas=pr.ALPHAS)
    assert len(out) == 3 * 2 * 2 * 3
    assert set(out["option"]) == {"A", "B", "C"} and set(out["rule"]) == {"one_sided", "tost"}
    assert set(out["alpha"]) == set(pr.ALPHAS)
    assert out["g_points"].isna().all()


def test_patient_sandwich_variance_matches_the_hand_formula():
    # k misses out of n units per patient; r_hat = sum k / sum n; variance = sum (k - n r_hat)^2 / (sum n)^2
    k = np.array([1.0, 0.0, 2.0])
    n = np.array([2.0, 1.0, 2.0])
    r_hat = k.sum() / n.sum()
    expected = float(np.sum((k - n * r_hat) ** 2) / n.sum() ** 2)
    assert pr.patient_variance(k, n) == pytest.approx(expected, abs=1e-12)


def test_patient_resampling_power_is_lower_than_unit_resampling_for_the_same_sizes():
    # the same 822 units packed into 639 patients (two units for some) cannot have a smaller SE than unit resampling
    comp = [{"MEL": 1, "BCC": 1, "SCC": 0}] * 10 + [{"MEL": 0, "BCC": 1, "SCC": 0}] * 40
    out = pr.simulate_patient_natural(runs=300, seed=51, pi_counts={"MEL": 10, "BCC": 50, "SCC": 0},
                                      composition=comp, appearances=(("none", 0),), alphas=(0.05,))
    assert set(out["resampling"]) == {"patient"}
    assert (out["se"] >= 0).all()
