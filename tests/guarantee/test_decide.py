import math
import itertools
import numpy as np
import pytest
from scipy.stats import binom
from triage.records import CalibrationArtifact, DECISION_STATES
from triage.guarantee import decide as decide_mod
from triage.guarantee.decide import decide
from triage.guarantee.threshold import fit_threshold, tolerated_misses

HASH = "hash-ok"
BETA, DELTA = 0.05, 0.10
BOUND_SLACK = 1.96 * math.sqrt(0.1 * 0.9 / 20000)


def art(group="A", n_pos=441, threshold=0.3, pipeline_hash=HASH, rule="order_statistic",
        beta=BETA, delta=DELTA, tolerated=None):
    if tolerated is None:
        tolerated = tolerated_misses(n_pos, beta, delta)
    return CalibrationArtifact(
        model_id="m", pipeline_hash=pipeline_hash, population="test", group=group,
        beta=beta, delta=delta, n_pos=n_pos, tolerated=tolerated, threshold=threshold,
        rule=rule, split_hash="s", created="2026-01-01",
    )


def ok_set(tA=0.3, tB=0.5):
    return {"A": art("A", threshold=tA), "B": art("B", threshold=tB)}


# ---- T4.8 to T4.11 (plan.md Task 4) ----

def test_T4_8_score_equal_to_threshold_refers():
    r = decide("PASS", 0.3, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "REFER"
    assert r.artifact is not None and r.artifact.threshold == 0.3
    assert r.reasons


def test_T4_9_bad_hash_or_bad_score_abstains():
    arts = ok_set()
    assert decide("PASS", 0.2, "A", arts, "other-hash").state == "ABSTAIN"
    for bad in (float("nan"), -0.1, 1.1):
        assert decide("PASS", bad, "A", arts, HASH).state == "ABSTAIN"


def test_T4_10_raising_score_never_turns_refer_into_monitor():
    rng = np.random.default_rng(0)
    for _ in range(1000):
        t = float(rng.uniform(0, 1))
        s1, s2 = sorted(float(x) for x in rng.uniform(0, 1, size=2))
        arts = {"A": art("A", threshold=t)}
        if decide("PASS", s1, "A", arts, HASH).state == "REFER":
            assert decide("PASS", s2, "A", arts, HASH).state == "REFER"


GATES = ["PASS", "RETAKE", "OUT_OF_SCOPE", "garbage"]
GROUPS = ["A", None, "unseen"]
THR_A = 0.3
SCORES = [
    None, float("nan"), float("inf"), -0.1, 0.0, THR_A - 1e-9, THR_A, 0.5, 1.0, 1.1,
    "0.5", True, np.bool_(True), np.float64(0.1),
]


def _grid_sets():
    # Each corruption is applied to group A (the known group) and to group B where it makes sense.
    return {
        "ok": ok_set(),
        "all key": {"all": art(None, threshold=0.3)},
        "hash mismatch A": {"A": art("A", pipeline_hash="other"), "B": art("B", threshold=0.5)},
        "hash mismatch B": {"A": art("A", threshold=0.3), "B": art("B", threshold=0.5, pipeline_hash="other")},
        "n_pos 44 A": {"A": art("A", n_pos=44), "B": art("B", threshold=0.5)},
        "n_pos 44 B": {"A": art("A", threshold=0.3), "B": art("B", n_pos=44, threshold=0.5)},
        "threshold None A": {"A": art("A", threshold=None), "B": art("B", threshold=0.5)},
        "threshold None B": {"A": art("A", threshold=0.3), "B": art("B", threshold=None)},
        "threshold -inf A": {"A": art("A", threshold=-math.inf), "B": art("B", threshold=0.5)},
        "threshold -inf B": {"A": art("A", threshold=0.3), "B": art("B", threshold=-math.inf)},
        "rule refer_all A": {"A": art("A", rule="refer_all"), "B": art("B", threshold=0.5)},
        "beta mismatch A": {"A": art("A", beta=0.02), "B": art("B", threshold=0.5)},
        "delta mismatch B": {"A": art("A", threshold=0.3), "B": art("B", delta=0.20, threshold=0.5)},
        "tolerated inconsistent A": {"A": art("A", tolerated=99), "B": art("B", threshold=0.5)},
        "threshold 1.5 A": {"A": art("A", threshold=1.5), "B": art("B", threshold=0.5)},
        "key mismatch": {"A": art("B", threshold=0.3), "B": art("B", threshold=0.5)},
        "empty": {},
    }


def _numeric_finite(score):
    """float(score) when score is an int or float (numpy included), not bool, finite; else None."""
    if isinstance(score, (bool, np.bool_)) or not isinstance(score, (int, float, np.integer, np.floating)):
        return None
    value = float(score)
    return value if math.isfinite(value) else None


def _oracle(gate, score, group, arts, h, beta=BETA, delta=DELTA):
    """Expected (state, threshold used) for one grid cell, written from plan 5.4 and the
    artifact-consistency rules without calling decide."""
    if gate == "RETAKE":
        return "RETAKE", None
    if gate == "OUT_OF_SCOPE":
        return "OUT_OF_SCOPE", None
    if gate != "PASS":
        return "ABSTAIN", None
    if not arts:
        return "ABSTAIN", None
    for key, a in arts.items():
        if key != ("all" if a.group is None else a.group):
            return "ABSTAIN", None
        if a.pipeline_hash != h:
            return "ABSTAIN", None
        if a.beta != beta or a.delta != delta:
            return "ABSTAIN", None
        if a.rule == "order_statistic" and a.tolerated != tolerated_misses(a.n_pos, beta, delta):
            return "ABSTAIN", None
        if a.threshold is not None and a.threshold != -math.inf and not (0 <= a.threshold <= 1):
            return "ABSTAIN", None
    s = _numeric_finite(score)
    if s is None or not (0 <= s <= 1):
        return "ABSTAIN", None
    pool = [arts[group]] if group in arts else list(arts.values())
    if any(a.n_pos < 45 or a.threshold is None or a.threshold == -math.inf or a.rule == "refer_all" for a in pool):
        return "REFER_ALL", None
    thr = arts[group].threshold if group in arts else min(a.threshold for a in arts.values())
    return ("MONITOR" if s < thr else "REFER"), thr


def test_T4_11_monitor_only_when_all_conditions_hold():
    monitors = 0
    total = 0
    for gate, score, group, (set_name, arts) in itertools.product(
        GATES, SCORES, GROUPS, _grid_sets().items()
    ):
        result = decide(gate, score, group, arts, HASH)
        total += 1
        case = (gate, score, group, set_name)
        assert result.state in DECISION_STATES, case
        expected_state, thr = _oracle(gate, score, group, arts, HASH)
        assert (result.state == "MONITOR") == (expected_state == "MONITOR"), (case, result)
        assert result.state == expected_state, (case, result)
        assert result.reasons, case
        if thr is not None:
            assert result.artifact is not None and result.artifact.threshold == thr, case
        if result.state in ("REFER", "MONITOR") and group not in arts:
            assert "group unknown: lowest threshold used" in result.reasons, case
        if _numeric_finite(score) is None:
            assert result.score is None, case
        monitors += result.state == "MONITOR"
    assert total == 4 * len(SCORES) * len(GROUPS) * len(_grid_sets())
    assert monitors > 0


@pytest.mark.parametrize("helper", ["group_threshold", "_compare"])
def test_T4_11_internal_failure_gives_abstain_not_monitor(monkeypatch, helper):
    # score 0.0 < threshold 0.3 would be MONITOR if nothing failed
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(decide_mod, helper, boom)
    r = decide("PASS", 0.0, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "ABSTAIN"
    assert r.reasons == ["internal error: RuntimeError"]
    assert r.score == 0.0
    assert r.artifact is None


# ---- additional tests for the repair cycle (R4 rulings) ----

@pytest.mark.parametrize("bad", [True, np.bool_(True), "0.5", b"0.5"])
def test_bool_and_str_scores_abstain(bad):
    r = decide("PASS", bad, "A", {"A": art("A")}, HASH)
    assert r.state == "ABSTAIN"
    assert r.score is None


@pytest.mark.parametrize("good", [np.float32(0.1), np.float64(0.1), np.int64(0)])
def test_numpy_numeric_scores_accepted(good):
    r = decide("PASS", good, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "MONITOR"


@pytest.mark.parametrize("bad_threshold", [-0.2, 1.5, float("nan"), float("inf")])
def test_threshold_outside_range_abstains(bad_threshold):
    r = decide("PASS", 0.2, "A", {"A": art("A", threshold=bad_threshold)}, HASH)
    assert r.state == "ABSTAIN"


@pytest.mark.parametrize("refer_all_threshold", [None, -math.inf])
def test_none_or_minus_inf_threshold_refers_everyone(refer_all_threshold):
    r = decide("PASS", 0.2, "A", {"A": art("A", threshold=refer_all_threshold)}, HASH)
    assert r.state == "REFER_ALL"


def test_T4_13_known_group_uses_own_threshold_despite_refer_all_elsewhere():
    for other in (
        art("B", n_pos=44, threshold=None),
        art("B", threshold=-math.inf),
        art("B", n_pos=44, threshold=0.5),
    ):
        arts = {"A": art("A", threshold=0.3), "B": other}
        r = decide("PASS", 0.2, "A", arts, HASH)
        assert r.state == "MONITOR"
        assert r.artifact.group == "A" and r.artifact.threshold == 0.3
        r = decide("PASS", 0.4, "A", arts, HASH)
        assert r.state == "REFER"
        assert r.artifact.group == "A" and r.artifact.threshold == 0.3
        # Unknown and None groups do fall back to refer-everyone, as plan 5.4 step 5 says.
        assert decide("PASS", 0.2, "unseen", arts, HASH).state == "REFER_ALL"
        assert decide("PASS", 0.2, None, arts, HASH).state == "REFER_ALL"


def test_beta_and_delta_arguments_are_used():
    arts = {"A": art("A", n_pos=114, threshold=0.4, beta=0.02, delta=0.10)}
    r = decide("PASS", 0.5, "A", arts, HASH, beta=0.02, delta=0.10)
    assert r.state == "REFER"
    assert decide("PASS", 0.5, "A", arts, HASH).state == "ABSTAIN"


def test_group_none_artifact_must_be_keyed_all():
    assert decide("PASS", 0.2, None, {"all": art(None, threshold=0.3)}, HASH).state == "MONITOR"
    assert decide("PASS", 0.2, None, {"A": art(None, threshold=0.3)}, HASH).state == "ABSTAIN"


# ---- T4.12 (slow) ----

def _coverage_share(n, sims=20000, seed=0):
    rng = np.random.default_rng(seed)
    above = 0
    for _ in range(sims):
        scores = rng.uniform(0.0, 1.0, size=n)  # continuous, CDF(x) = x
        lam = fit_threshold(scores)
        true_miss_rate = lam  # CDF(lambda) for Uniform(0, 1)
        above += true_miss_rate > 0.05
    return above / sims


@pytest.mark.slow
def test_T4_12_no_shift_coverage_share():
    n = 441
    assert tolerated_misses(n) == 15
    print(f"T4.12 n=441 expected={binom.cdf(15, n, 0.05):.5f}")
    share = _coverage_share(n)
    print(f"T4.12 n=441 observed share={share:.5f} bound={0.10 + BOUND_SLACK:.5f}")
    assert share <= 0.10 + BOUND_SLACK


@pytest.mark.slow
def test_T4_12_no_shift_coverage_share_n77():
    n = 77
    assert tolerated_misses(n) == 1
    print(f"T4.12 n=77 expected={binom.cdf(1, n, 0.05):.5f}")
    share = _coverage_share(n)
    print(f"T4.12 n=77 observed share={share:.5f} bound={0.10 + BOUND_SLACK:.5f}")
    assert share <= 0.10 + BOUND_SLACK
