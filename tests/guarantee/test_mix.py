import math

import numpy as np
import pytest

from triage.guarantee.mix import CLASSES, cancer_mix, estimate_mix_em

K = 8
SOURCE_MIX = np.array([0.25, 0.20, 0.10, 0.10, 0.15, 0.10, 0.05, 0.05])
TARGET_MIX = np.array([0.05, 0.10, 0.05, 0.10, 0.30, 0.20, 0.10, 0.10])
MEANS = np.random.default_rng(7).normal(0.0, 1.5, size=(K, 4))


def _posteriors(X, prior):
    """Exact Bayes posteriors for unit-covariance Gaussian classes under `prior`."""
    loglik = -0.5 * ((X[:, None, :] - MEANS[None, :, :]) ** 2).sum(axis=2)
    logjoint = loglik + np.log(prior)[None, :]
    logjoint -= logjoint.max(axis=1, keepdims=True)
    p = np.exp(logjoint)
    return p / p.sum(axis=1, keepdims=True)


def _draw(rng, n, prior):
    y = rng.choice(K, size=n, p=prior)
    return MEANS[y] + rng.normal(size=(n, MEANS.shape[1]))


# ---- class order (plan.md 3.2) ----

def test_class_order_matches_plan():
    assert CLASSES == ("MEL", "BCC", "SCC", "AK", "NEV", "BKL", "DF", "VASC")


# ---- T5.3: recovers a known shifted mix within 0.03 per class ----

def test_T5_3_em_recovers_shifted_mix():
    rng = np.random.default_rng(20261220)
    n = 20000
    X_src = _draw(rng, n, SOURCE_MIX)
    X_tgt = _draw(rng, n, TARGET_MIX)
    source_probs = _posteriors(X_src, SOURCE_MIX)   # calibrated under the source prior
    target_probs = _posteriors(X_tgt, SOURCE_MIX)   # what the frozen model reports on target
    est = estimate_mix_em(source_probs, target_probs, SOURCE_MIX)
    assert est.shape == (K,)
    assert np.all(est >= 0)
    assert est.sum() == pytest.approx(1.0, abs=1e-9)
    assert np.max(np.abs(est - TARGET_MIX)) < 0.03


def test_em_returns_a_fixed_point_and_stays_near_source_when_nothing_shifts():
    # Target == source sample. The sample mean of posteriors is not exactly the prior, so
    # the estimate is only expected near the source mix (loose 0.02 bound, about 6 SE at
    # n = 20000). The exact property is that the returned pi is a fixed point of the update.
    rng = np.random.default_rng(3)
    X = _draw(rng, 20000, SOURCE_MIX)
    probs = _posteriors(X, SOURCE_MIX)
    est = estimate_mix_em(probs, probs, SOURCE_MIX)
    assert np.max(np.abs(est - SOURCE_MIX)) < 0.02
    adjusted = probs * (est / SOURCE_MIX)[None, :]
    adjusted = adjusted / adjusted.sum(axis=1, keepdims=True)
    assert np.max(np.abs(adjusted.mean(axis=0) - est)) < 1e-5


# ---- T5.4 validation ----

def _small_probs(n=50):
    rng = np.random.default_rng(0)
    p = rng.dirichlet(np.ones(K), size=n)
    return p

def test_T5_4_source_mix_must_sum_to_one():
    p = _small_probs()
    with pytest.raises(ValueError):
        estimate_mix_em(p, p, SOURCE_MIX * 1.01)

def test_T5_4_source_mix_must_have_eight_classes():
    p = _small_probs()
    with pytest.raises(ValueError):
        estimate_mix_em(p, p, np.array([0.5, 0.5]))

def test_T5_4_source_mix_must_be_positive():
    p = _small_probs()
    bad = SOURCE_MIX.copy()
    bad[0], bad[1] = 0.0, bad[0] + bad[1]
    with pytest.raises(ValueError):
        estimate_mix_em(p, p, bad)

def test_probability_shapes_are_checked():
    p = _small_probs()
    with pytest.raises(ValueError):
        estimate_mix_em(p[:, :7], p, SOURCE_MIX)
    with pytest.raises(ValueError):
        estimate_mix_em(p, p[:, :7], SOURCE_MIX)

def test_rows_must_be_probabilities():
    p = _small_probs()
    bad = p.copy()
    bad[0] *= 2.0
    with pytest.raises(ValueError):
        estimate_mix_em(p, bad, SOURCE_MIX)
    neg = p.copy()
    neg[0, 0], neg[0, 1] = -0.1, neg[0, 1] + 0.1 + p[0, 0]
    with pytest.raises(ValueError):
        estimate_mix_em(p, neg, SOURCE_MIX)

def test_empty_target_is_refused():
    p = _small_probs()
    with pytest.raises(ValueError):
        estimate_mix_em(p, np.empty((0, K)), SOURCE_MIX)

def test_non_convergence_raises():
    rng = np.random.default_rng(11)
    X_src = _draw(rng, 500, SOURCE_MIX)
    X_tgt = _draw(rng, 500, TARGET_MIX)
    # NotImplementedError is a subclass of RuntimeError, so match= is required to keep
    # this test from passing on an unimplemented stub.
    with pytest.raises(RuntimeError, match="did not converge"):
        estimate_mix_em(_posteriors(X_src, SOURCE_MIX), _posteriors(X_tgt, SOURCE_MIX),
                        SOURCE_MIX, max_iter=1, tol=1e-12)


# ---- cancer_mix ----

def test_cancer_mix_rescales_three_cancers_to_one():
    pi8 = np.array([0.05, 0.10, 0.05, 0.10, 0.30, 0.20, 0.10, 0.10])
    out = cancer_mix(pi8)
    assert set(out) == {"MEL", "BCC", "SCC"}
    assert sum(out.values()) == pytest.approx(1.0, abs=1e-12)
    total = 0.05 + 0.10 + 0.05
    assert out["MEL"] == pytest.approx(0.05 / total)
    assert out["BCC"] == pytest.approx(0.10 / total)
    assert out["SCC"] == pytest.approx(0.05 / total)

def test_cancer_mix_without_cancer_mass_is_refused():
    pi8 = np.array([0.0, 0.0, 0.0, 0.2, 0.2, 0.2, 0.2, 0.2])
    with pytest.raises(ValueError):
        cancer_mix(pi8)
