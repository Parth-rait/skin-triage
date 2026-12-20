import numpy as np
import pytest
from triage.stats.intervals import wilson, binom_p
from triage.stats.decompose import decompose, standardise
from triage.stats.inference import holm, one_sided_p, noninf_p, h2_p, h2_verdict, h1_verdict
from triage.stats.inference import two_sided_p, tost_p

def test_T6_1_wilson():
    assert wilson(5, 48) == pytest.approx((0.045, 0.222), abs=1e-3)

def test_T6_2_binomial():
    assert binom_p(100, 1000) < 1e-9
    assert binom_p(50, 1000) == pytest.approx(0.520, abs=1e-3)
    assert binom_p(193, 3292) <= 0.05 / 3 < binom_p(192, 3292)

def test_T6_3_parts_add_up():
    d = decompose(dict(MEL=.5, BCC=.4, SCC=.1), dict(MEL=.1, BCC=.7, SCC=.2),
                  dict(MEL=.02, BCC=.04, SCC=.10), dict(MEL=.06, BCC=.10, SCC=.20))
    assert d["mix"] == pytest.approx(0.020)
    assert d["appearance"] == pytest.approx(0.060)
    assert d["source_slack"] == pytest.approx(-0.014)
    assert d["excess"] == pytest.approx(0.066)

def test_T6_4_mix_can_be_negative():
    mr = dict(MEL=.10, BCC=.02, SCC=.05)
    d = decompose(dict(MEL=.5, BCC=.4, SCC=.1), dict(MEL=.05, BCC=.78, SCC=.17), mr, mr)
    assert d["mix"] == pytest.approx(-0.0339) and d["appearance"] == pytest.approx(0)

def test_T6_5_holm():
    assert holm({"H1": .01, "H2": .04, "H3": .03}) == pytest.approx({"H1": .03, "H2": .06, "H3": .06})

def test_T6_6_repair_check_is_one_sided():
    assert noninf_p(np.linspace(-0.03, 0.005, 1001)) == pytest.approx(1 / 1002)
    assert noninf_p(np.linspace(-0.01, 0.02, 1001)) > 0.05
    assert one_sided_p(np.linspace(0.01, 0.03, 1001)) == pytest.approx(1 / 1002)

def test_T6_7_camera_blamed_only_with_both():
    assert h1_verdict(0.001, 0.01) == "breaks_camera"
    assert h1_verdict(0.001, -0.01) == "breaks_cause_unclear"
    assert h1_verdict(0.20, 0.01) == "not_shown"

def test_T6_8_standardise():
    assert standardise(dict(MEL=.1, BCC=.2, SCC=.3), dict(MEL=.5, BCC=.3, SCC=.2)) == pytest.approx(0.17)

def test_T6_9_h2_needs_both_parts():
    assert h2_p(0.001, 0.30) == 0.30 and h2_p(0.30, 0.001) == 0.30

def test_T6_10_negative_mix_never_supports_h2():
    p = h2_p(one_sided_p(np.linspace(-0.04, -0.01, 1001)), 0.001)
    assert p > 0.99 and h2_verdict(p, -0.04, -0.01) == "mix_made_safer"

def test_T6_11_h2_must_survive_holm():
    p = holm({"H1": 0.20, "H2": h2_p(0.001, 0.03), "H3": 0.40})["H2"]
    assert p == pytest.approx(0.09) and h2_verdict(p, 0.01, 0.04) == "repair_not_shown"

# ---- Additional tests (T6.13, tost_p, two_sided_p, and supporting checks) ----

def test_T6_13_missing_type_raises_never_zero():
    mix_s = dict(MEL=.5, BCC=.4, SCC=.1)
    mr = dict(MEL=.1, BCC=.2, SCC=.3)
    with pytest.raises(ValueError):
        decompose(mix_s, dict(MEL=.5, BCC=.5), mr, mr)
    with pytest.raises(ValueError):
        decompose(mix_s, mix_s, dict(MEL=.1, BCC=.2), mr)
    with pytest.raises(ValueError):
        standardise(dict(MEL=.1, BCC=.2), mix_s)

def test_mix_must_sum_to_one():
    mr = dict(MEL=.1, BCC=.2, SCC=.3)
    with pytest.raises(ValueError):
        decompose(dict(MEL=.5, BCC=.4, SCC=.2), dict(MEL=.5, BCC=.4, SCC=.1), mr, mr)

def test_decompose_returns_plain_floats():
    mr = dict(MEL=.1, BCC=.2, SCC=.3)
    mix = dict(MEL=.5, BCC=.3, SCC=.2)
    d = decompose(mix, mix, mr, mr)
    assert set(d) == {"mix", "appearance", "source_slack", "excess"}
    assert all(type(v) is float for v in d.values())

def test_decompose_identity_holds():
    rng = np.random.default_rng(3)
    types = ["MEL", "BCC", "SCC", "SK"]
    for _ in range(50):
        s = rng.dirichlet(np.ones(4)); t = rng.dirichlet(np.ones(4))
        mr_s = rng.uniform(0, 0.3, 4); mr_t = rng.uniform(0, 0.3, 4)
        d = decompose(dict(zip(types, s)), dict(zip(types, t)),
                      dict(zip(types, mr_s)), dict(zip(types, mr_t)))
        assert d["mix"] + d["appearance"] + d["source_slack"] == pytest.approx(d["excess"], abs=1e-12)

def test_standardise_key_mismatch_raises():
    with pytest.raises(ValueError):
        standardise(dict(MEL=.1, BCC=.2), dict(MEL=.5, BCC=.3, SCC=.2))

def test_wilson_rejects_zero_n_and_binom_p_zero_misses():
    with pytest.raises(ValueError):
        wilson(0, 0)
    assert binom_p(0, 100) == pytest.approx(1.0)

def test_holm_capped_at_one_and_monotone():
    assert holm({"a": 0.9, "b": 0.95}) == pytest.approx({"a": 1.0, "b": 1.0})
    raw = {"a": 0.001, "b": 0.02, "c": 0.02, "d": 0.5, "e": 0.3}
    adj = holm(raw)
    order = sorted(raw, key=raw.get)
    vals = [adj[k] for k in order]
    assert all(vals[i] <= vals[i + 1] + 1e-15 for i in range(len(vals) - 1))
    assert all(v <= 1.0 for v in adj.values()) and all(adj[k] >= raw[k] - 1e-15 for k in raw)

def test_two_sided_p_known_values():
    # all samples above zero: count(<=0)=0 -> 1/1002, count(>=0)=1001 -> 1002/1002 -> capped at 1
    assert two_sided_p(np.linspace(0.01, 0.03, 1001)) == pytest.approx(2 / 1002)
    # 300 samples at -1 and 700 at +1: count(<=0)=300, count(>=0)=700
    # min((1+300)/1001, (1+700)/1001) = 301/1001, doubled = 602/1001
    mixed = np.concatenate([-np.ones(300), np.ones(700)])
    assert two_sided_p(mixed) == pytest.approx(602 / 1001)

def test_tost_p_known_values():
    # all samples inside (-0.01, 0.01): both one-sided parts are 1/(n+1)
    assert tost_p(np.linspace(-0.005, 0.005, 1001)) == pytest.approx(1 / 1002)
    # all samples above +0.01: the "< +margin" part is 1002/1002
    assert tost_p(np.linspace(0.01, 0.03, 1001)) == pytest.approx(1.0)
    # same mixed sample: count(<=-0.01)=300 -> 301/1001; count(>=0.01)=700 -> 701/1001; the max is 701/1001
    mixed = np.concatenate([-np.ones(300), np.ones(700)])
    assert tost_p(mixed) == pytest.approx(701 / 1001)

def test_h1_verdict_rejects_missing_inputs():
    for bad in (float("nan"), None):
        with pytest.raises(ValueError):
            h1_verdict(bad, 0.01)
        with pytest.raises(ValueError):
            h1_verdict(0.001, bad)

def test_h2_verdict_rejects_missing_p():
    for bad in (float("nan"), None):
        with pytest.raises(ValueError):
            h2_verdict(bad, 0.01, 0.04)

def test_standardise_rejects_mix_not_summing_to_one():
    with pytest.raises(ValueError):
        standardise(dict(MEL=.1, BCC=.2, SCC=.3), dict(MEL=.5, BCC=.3, SCC=.3))
