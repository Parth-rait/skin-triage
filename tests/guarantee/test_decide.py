import math
import itertools
import numpy as np
import pytest
from scipy.stats import binom
from triage.records import CalibrationArtifact, DECISION_STATES
from triage.guarantee import decide as decide_mod
from triage.guarantee.decide import decide
from triage.guarantee.threshold import fit_threshold

HASH = "hash-ok"


def art(group="A", n_pos=441, threshold=0.3, pipeline_hash=HASH, rule="order_statistic"):
    return CalibrationArtifact(
        model_id="m", pipeline_hash=pipeline_hash, population="test", group=group,
        beta=0.05, delta=0.10, n_pos=n_pos, tolerated=15, threshold=threshold,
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


def _grid_sets():
    # Each corruption is applied to group A (the known group) and to group B.
    return {
        "ok": ok_set(),
        "hash mismatch A": {"A": art("A", pipeline_hash="other"), "B": art("B", threshold=0.5)},
        "hash mismatch B": {"A": art("A", threshold=0.3), "B": art("B", threshold=0.5, pipeline_hash="other")},
        "n_pos 44 A": {"A": art("A", n_pos=44), "B": art("B", threshold=0.5)},
        "n_pos 44 B": {"A": art("A", threshold=0.3), "B": art("B", n_pos=44, threshold=0.5)},
        "threshold None A": {"A": art("A", threshold=None), "B": art("B", threshold=0.5)},
        "threshold None B": {"A": art("A", threshold=0.3), "B": art("B", threshold=None)},
        "empty": {},
    }


def _scores():
    return [None, float("nan"), float("inf"), -0.1, 0.0, THR_A - 1e-9, THR_A, 0.5, 1.0, 1.1]


def _oracle(gate, score, group, arts, h):
    """Expected (state, threshold used) for one grid cell, written from plan 5.4 without calling decide."""
    if gate == "RETAKE":
        return "RETAKE", None
    if gate == "OUT_OF_SCOPE":
        return "OUT_OF_SCOPE", None
    if gate != "PASS":
        return "ABSTAIN", None
    if not arts or any(a.pipeline_hash != h for a in arts.values()):
        return "ABSTAIN", None
    if score is None or not math.isfinite(score) or not (0 <= score <= 1):
        return "ABSTAIN", None
    pool = [arts[group]] if group in arts else list(arts.values())
    if any(a.n_pos < 45 or a.threshold is None or a.rule == "refer_all" for a in pool):
        return "REFER_ALL", None
    thr = arts[group].threshold if group in arts else min(a.threshold for a in arts.values())
    return ("MONITOR" if score < thr else "REFER"), thr


def test_T4_11_monitor_only_when_all_conditions_hold():
    monitors = 0
    total = 0
    for gate, score, group, (set_name, arts) in itertools.product(
        GATES, _scores(), GROUPS, _grid_sets().items()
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
        if score is None or not math.isfinite(score):
            assert result.score is None, case
        monitors += result.state == "MONITOR"
    assert total == 4 * 10 * 3 * 8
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


# ---- T4.12 (slow) ----

@pytest.mark.slow
def test_T4_12_no_shift_coverage_share():
    rng = np.random.default_rng(0)
    n, sims = 441, 20000
    assert binom.cdf(15, n, 0.05) <= 0.10  # expected share of sets above 5 %
    above = 0
    for _ in range(sims):
        scores = rng.uniform(0.0, 1.0, size=n)  # continuous, CDF(x) = x
        lam = fit_threshold(scores)
        true_miss_rate = lam  # CDF(lambda) for Uniform(0, 1)
        above += true_miss_rate > 0.05
    share = above / sims
    print(f"T4.12 observed share={share:.5f} expected={binom.cdf(15, n, 0.05):.5f}")
    assert share <= 0.10 + 1.96 * math.sqrt(0.1 * 0.9 / 20000)
