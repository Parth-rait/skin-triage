import numpy as np
import pandas as pd
import pytest
from triage.stats.inference import bootstrap


def fit_helper(pos):
    """Independent threshold helper for tests: the third smallest positive score (r = 2 misses allowed)."""
    pos = np.sort(np.asarray(pos, dtype=float))
    if len(pos) < 3:
        return -np.inf
    return float(pos[2])


def miss_rate(lam, t):
    pos = t[t["y"] == 1]
    return float(np.mean(pos["score"].to_numpy() < lam))


def make_frames(seed=11, n_calib=120, n_target=300):
    rng = np.random.default_rng(seed)
    calib = pd.DataFrame({
        "lesion_id": [f"c{i}" for i in range(n_calib)],
        "score": rng.uniform(0, 1, n_calib),
        "y": rng.binomial(1, 0.25, n_calib),
    })
    target = pd.DataFrame({
        "lesion_id": [f"t{i}" for i in range(n_target)],
        "score": rng.uniform(0, 1, n_target),
        "y": rng.binomial(1, 0.25, n_target),
    })
    return calib, target


def width(samples):
    lo, hi = np.percentile(samples, [2.5, 97.5])
    return hi - lo


def test_T6_12_duplicating_target_rows_leaves_width_unchanged():
    calib, target = make_frames()
    target_dup = pd.concat([target, target], ignore_index=True)
    b1 = bootstrap(calib, target, miss_rate, n_boot=1000, seed=1, fit=fit_helper)
    b2 = bootstrap(calib, target_dup, miss_rate, n_boot=1000, seed=1, fit=fit_helper)
    w1, w2 = width(b1), width(b2)
    assert w1 > 0
    assert abs(w2 - w1) <= 0.05 * w1


def row_level_draw_rows(rng, groups):
    """Test-only negative control: draws ROWS instead of clusters, with the same call shape."""
    n = sum(len(g) for g in groups)
    return rng.integers(0, n, size=n)


def test_negative_control_row_resampling_fails_T6_12(monkeypatch):
    # The real bootstrap with the internal row-draw helper swapped for a row-level sampler.
    # The T6.12 5% criterion must then FAIL, which shows the test has power.
    import triage.stats.inference as inference
    monkeypatch.setattr(inference, "_draw_rows", row_level_draw_rows)
    calib, target = make_frames()
    target_dup = pd.concat([target, target], ignore_index=True)
    b1 = bootstrap(calib, target, miss_rate, n_boot=1000, seed=1, fit=fit_helper)
    b2 = bootstrap(calib, target_dup, miss_rate, n_boot=1000, seed=1, fit=fit_helper)
    w1, w2 = width(b1), width(b2)
    assert w1 > 0
    assert not (abs(w2 - w1) <= 0.05 * w1), f"row-level sampler should break T6.12: w1={w1}, w2={w2}"


def test_fit_none_uses_fit_threshold_from_task4():
    from triage.guarantee.threshold import fit_threshold
    calib, target = make_frames(n_calib=400, n_target=300)
    default = bootstrap(calib, target, miss_rate, n_boot=100, seed=3)
    explicit = bootstrap(calib, target, miss_rate, n_boot=100, seed=3, fit=fit_threshold)
    assert np.array_equal(default, explicit)


def test_missing_cluster_column_raises():
    calib, target = make_frames()
    with pytest.raises(ValueError):
        bootstrap(calib, target.drop(columns=["lesion_id"]), miss_rate, n_boot=5, seed=0, fit=fit_helper)
    with pytest.raises(ValueError):
        bootstrap(calib.drop(columns=["lesion_id"]), target, miss_rate, n_boot=5, seed=0, fit=fit_helper)


def test_threshold_refit_every_round():
    calib, target = make_frames()
    calls = []

    def counting_fit(pos):
        calls.append(len(pos))
        return float(len(calls))  # each round's lam is unique and equals the call index

    def stat(lam, t):
        return lam

    out = bootstrap(calib, target, stat, n_boot=37, seed=5, fit=counting_fit)
    assert len(calls) == 37
    assert isinstance(out, np.ndarray) and out.shape == (37,)
    assert np.array_equal(out, np.arange(1, 38, dtype=float))


def test_fit_gets_only_resampled_positive_scores():
    calib, target = make_frames()
    # sentinel: negatives get score 42.0 and must never reach the fit
    calib.loc[calib["y"] == 0, "score"] = 42.0
    seen = []

    def recording_fit(pos):
        seen.append(np.asarray(pos, dtype=float))
        return 0.5

    bootstrap(calib, target, lambda lam, t: 0.0, n_boot=20, seed=2, fit=recording_fit)
    for arr in seen:
        assert not np.any(arr == 42.0)
        assert np.all((arr >= 0) & (arr <= 1))


def test_resampling_is_by_cluster_target_and_calib():
    calib, target = make_frames(n_calib=100, n_target=100)
    # planted 3-row clusters: target lesion "TA" and calibration lesion "CB" (cancers, sentinel score 99.0)
    target = pd.concat([target, pd.DataFrame({
        "lesion_id": ["TA", "TA", "TA"], "score": [0.1, 0.2, 0.3], "y": [1, 1, 1]})], ignore_index=True)
    calib = pd.concat([calib, pd.DataFrame({
        "lesion_id": ["CB", "CB", "CB"], "score": [99.0, 99.0, 99.0], "y": [1, 1, 1]})], ignore_index=True)
    fit_counts = []

    def fit_count(pos):
        fit_counts.append(int(np.sum(np.asarray(pos) == 99.0)))
        return 0.5

    def target_count(lam, t):
        return float(np.sum(t["lesion_id"].to_numpy() == "TA"))

    n_boot = 500
    tc = bootstrap(calib, target, target_count, n_boot=n_boot, seed=9, fit=fit_count)
    assert len(fit_counts) == n_boot
    assert np.all(tc % 3 == 0)
    assert np.any(tc > 0)
    assert np.any(tc >= 6)
    assert all(c % 3 == 0 for c in fit_counts)
    assert any(c > 0 for c in fit_counts)


def test_same_seed_same_output():
    calib, target = make_frames()
    a = bootstrap(calib, target, miss_rate, n_boot=200, seed=4, fit=fit_helper)
    b = bootstrap(calib, target, miss_rate, n_boot=200, seed=4, fit=fit_helper)
    assert np.array_equal(a, b)
    c = bootstrap(calib, target, miss_rate, n_boot=200, seed=5, fit=fit_helper)
    assert not np.array_equal(a, c)


def test_bad_inputs_raise_value_error():
    calib, target = make_frames()
    bad_nan = target.copy()
    bad_nan.loc[0, "lesion_id"] = None
    with pytest.raises(ValueError):
        bootstrap(calib, bad_nan, miss_rate, n_boot=5, seed=0, fit=fit_helper)
    bad_y = target.copy()
    bad_y.loc[0, "y"] = 2
    with pytest.raises(ValueError):
        bootstrap(calib, bad_y, miss_rate, n_boot=5, seed=0, fit=fit_helper)
    with pytest.raises(ValueError):
        bootstrap(calib.drop(columns=["score"]), target, miss_rate, n_boot=5, seed=0, fit=fit_helper)
