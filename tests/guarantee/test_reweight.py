import math

import numpy as np
import pytest
from scipy.special import expit
from scipy.stats import beta as beta_dist

import triage.guarantee.reweight as rw
from triage.guarantee.reweight import GRID, fit_reweighted, make_reweighted_artifact
from triage.guarantee.threshold import cp_upper
from triage.records import CalibrationArtifact

MIX = {"MEL": 0.05, "BCC": 0.77, "SCC": 0.18}


def _scores(mel, bcc, scc):
    return {"MEL": np.full(mel, 0.5), "BCC": np.full(bcc, 0.5), "SCC": np.full(scc, 0.5)}


# ---- grid (fixed before any data; plan.md Task 5 and R5 question) ----

def test_grid_is_fixed_even_in_log_odds():
    assert GRID.shape == (2401,)
    assert np.array_equal(GRID, expit(np.linspace(-12.0, 12.0, 2401)))
    assert np.all(np.diff(GRID) > 0)


def test_grid_contains_exact_half_at_index_1200():
    # The T5.1 expectation of exactly 0.5 needs GRID[1200] == 0.5 exactly.
    assert GRID[1200] == 0.5


# ---- T5.1 and T5.2 verbatim from plan.md ----

def test_T5_1_real_sized_calibration_set_works():
    assert fit_reweighted(_scores(251, 153, 37), MIX) == 0.5

def test_T5_2_too_few_of_one_type_refers_everyone():
    assert fit_reweighted(_scores(251, 153, 10), MIX) == -math.inf
    assert fit_reweighted(_scores(251, 153, 0), MIX) == -math.inf


# ---- T5.4 validation ----

def test_T5_4_mix_must_sum_to_one():
    pos = _scores(251, 153, 37)
    with pytest.raises(ValueError):
        fit_reweighted(pos, {"MEL": 0.05, "BCC": 0.77, "SCC": 0.10})
    with pytest.raises(ValueError):
        fit_reweighted(pos, {"MEL": 0.05, "BCC": 0.77, "SCC": 0.18 + 1e-6})

def test_T5_4_mix_keys_must_match_scores():
    with pytest.raises(ValueError):
        fit_reweighted(_scores(251, 153, 37), {"MEL": 0.05, "BCC": 0.77, "AK": 0.18})
    with pytest.raises(ValueError):
        fit_reweighted(_scores(251, 153, 37), {"MEL": 0.05, "BCC": 0.77})
    with pytest.raises(ValueError):
        fit_reweighted({"MEL": np.full(251, 0.5)}, MIX)

def test_T5_4_mix_values_must_be_non_negative():
    with pytest.raises(ValueError):
        fit_reweighted(_scores(251, 153, 37), {"MEL": -0.05, "BCC": 0.87, "SCC": 0.18})

def test_T5_4_nan_scores_are_refused():
    pos = _scores(251, 153, 37)
    pos["SCC"] = np.array([0.1, np.nan] * 18 + [0.2])
    with pytest.raises(ValueError):
        fit_reweighted(pos, MIX)


# ---- the walk: exact agreement with a plain sequential reference ----

def _reference_walk(pos_by_type, target_mix, beta=0.05, delta=0.10):
    """Literal plan.md Task 5 walk: sequential loop, stop at first failure."""
    K = len(target_mix)
    best = -math.inf
    for lam in GRID:
        total = 0.0
        for s in sorted(target_mix):
            scores = pos_by_type[s]
            misses = int(np.sum(scores < lam))
            total += target_mix[s] * cp_upper(misses, scores.size, delta / K)
        if total <= beta:
            best = float(lam)
        else:
            break
    return best


def test_walk_matches_sequential_reference_on_random_sets():
    rng = np.random.default_rng(5)
    for trial in range(12):
        n = {"MEL": int(rng.integers(40, 300)), "BCC": int(rng.integers(40, 300)),
             "SCC": int(rng.integers(20, 120))}
        pos = {s: rng.beta(2.0 + trial % 3, 1.5, size=k) for s, k in n.items()}
        assert fit_reweighted(pos, MIX) == _reference_walk(pos, MIX)


def test_walk_stops_at_first_failure_defensive():
    """DEFENSIVE ONLY. With the real cp_upper the total never falls as lambda rises
    (misses only grow and cp_upper is increasing in misses), so a later passing lambda
    cannot follow a failure and this case cannot arise on real inputs. To exercise the
    stop rule itself, cp_upper is replaced by a deliberately non-monotone fake here."""
    pos = {"MEL": np.array([0.2, 0.6]), "BCC": np.array([]), "SCC": np.array([])}
    mix = {"MEL": 1.0, "BCC": 0.0, "SCC": 0.0}

    def fake_cp(misses, n, alpha):
        return 1.0 if misses == 1 else 0.0  # fails at exactly one miss, passes at two

    original = rw.cp_upper
    rw.cp_upper = fake_cp
    try:
        result = fit_reweighted(pos, mix)
    finally:
        rw.cp_upper = original
    # Passing region: misses == 0 for lambda <= 0.2; fails for 0.2 < lambda <= 0.6;
    # the later passing region (misses == 2) must NOT be used.
    expected = float(GRID[np.searchsorted(GRID, 0.2, side="right") - 1])
    assert result == expected
    assert result < 0.2 + 1e-12


# ---- artifact (T5.6) ----

def _artifact(pos, mix, est):
    return make_reweighted_artifact(
        pos, mix, mix_is_estimated=est, model_id="m", pipeline_hash="h",
        population="population-A", group=None, split_hash="s", created="2026-12-20",
    )

def test_T5_6_estimated_mix_gives_plug_in_rule():
    art = _artifact(_scores(251, 153, 37), MIX, est=True)
    assert isinstance(art, CalibrationArtifact)
    assert art.rule == "plug_in"
    assert art.threshold == 0.5
    assert art.n_pos == 251 + 153 + 37
    assert art.tolerated == -1
    assert art.beta == 0.05 and art.delta == 0.10

def test_true_mix_gives_reweighted_rule():
    art = _artifact(_scores(251, 153, 37), MIX, est=False)
    assert art.rule == "reweighted"
    assert art.threshold == 0.5

def test_refer_all_keeps_rule_and_has_no_threshold():
    for est, rule in ((True, "plug_in"), (False, "reweighted")):
        art = _artifact(_scores(251, 153, 10), MIX, est=est)
        assert art.threshold is None
        assert art.rule == rule
        assert art.n_pos == 414


# ---- T5.5 (slow): no appearance change, true target miss rate ----
#
# SCOPE OF THESE SLOW TESTS (R5 review, 0d2fa38):
# - The 0.1131 bound (10% + 1.96 SE over 2,000 runs) is a loose sanity check on the
#   guarantee. It is NOT a proof and NOT a power test.
# - It cannot tell delta/K from delta in the per-type bound. A mutant that uses delta
#   in place of delta/K still has violation shares inside delta (measured 0.0085 and
#   0.0205), so these tests pass on it. That mutant is caught by T5_2, by the
#   reference-walk test and by the refer-all tests in this file. Those tests must
#   never be weakened or removed.
# - The near-binding case (counts x5) is a STRESS SCENARIO, not a power test and not
#   the real calibration counts. It shows the true miss rate can sit close to beta on
#   average. It catches a high-to-low scan (T5.1 also does) and the plug-in control.
# - The plug-in negative control shows this slow test does detect a broken bound
#   (share above 0.20). It does not show detection of a delta/K mistake.

# Per-type score distributions (Beta). Chosen only to be continuous and different per type;
# the claim being tested is distribution-free within a type. Truth comes from the Beta CDFs.
RUNS = 2000
SEED = 20261220
BASE_N = {"MEL": 251, "BCC": 153, "SCC": 37}          # plan T5.1 calibration counts
BASE_BETA = {"MEL": (4.0, 1.2), "BCC": (3.0, 1.5), "SCC": (2.5, 1.5)}
# Near-binding stress scenario: counts x5 (NOT the real counts) and more spread-out cancer
# scores. Pilot runs showed no distribution at the real counts reaches a mean true miss of
# 0.02; the structural margin of the per-type bounds at 37-251 cancers keeps it near 0.01.
NEAR_N = {s: 5 * n for s, n in BASE_N.items()}
NEAR_BETA = {"MEL": (3.0, 3.0), "BCC": (2.0, 5.0), "SCC": (1.2, 4.0)}


def _plugin_upper(misses, n, alpha):
    """NEGATIVE CONTROL ONLY: plug-in point estimate k/n in place of the Clopper-Pearson bound."""
    return misses / n if n > 0 else 1.0


def _simulate(counts, dists, runs=RUNS, seed=SEED):
    """True target miss rate sum_s m_s F_s(lambda_hat) for each run (-inf gives 0)."""
    rng = np.random.default_rng(seed)
    out = np.empty(runs)
    for i in range(runs):
        pos = {s: rng.beta(a, b, size=counts[s]) for s, (a, b) in dists.items()}
        lam = fit_reweighted(pos, MIX)
        if lam == -math.inf:
            out[i] = 0.0
        else:
            out[i] = sum(MIX[s] * beta_dist.cdf(lam, a, b) for s, (a, b) in dists.items())
    return out


def _summary(name, tm):
    share = float(np.mean(tm > 0.05))
    bound = 0.10 + 1.96 * math.sqrt(0.10 * 0.90 / len(tm))
    print(f"{name}: share={share:.4f} bound={bound:.4f} runs={len(tm)} "
          f"mean_true_miss={tm.mean():.4f} max_true_miss={tm.max():.4f} "
          f"mean_cancer_referral={1 - tm.mean():.4f}")
    return share, bound


@pytest.mark.slow
def test_T5_5_repaired_threshold_valid_without_appearance_shift():
    share, bound = _summary("T5.5 base (real counts)", _simulate(BASE_N, BASE_BETA))
    assert share <= bound


@pytest.mark.slow
def test_T5_5_near_binding_scenario():
    tm = _simulate(NEAR_N, NEAR_BETA)
    share, bound = _summary("T5.5 near-binding (counts x5)", tm)
    assert tm.mean() >= 0.02
    assert share <= bound


@pytest.mark.slow
def test_T5_5_negative_control_plugin_upper_fails_criterion(monkeypatch):
    """The same walk with k/n in place of the CP bound must clearly violate the criterion."""
    monkeypatch.setattr(rw, "cp_upper", _plugin_upper)
    share_base, _ = _summary("T5.5 CONTROL plug-in (real counts)",
                             _simulate(BASE_N, BASE_BETA))
    share_near, _ = _summary("T5.5 CONTROL plug-in (counts x5)",
                             _simulate(NEAR_N, NEAR_BETA))
    assert share_base > 0.20
    assert share_near > 0.20
