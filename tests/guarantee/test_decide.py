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
BETA, DELTA = 0.05, 0.10
BOUND_SLACK = 1.96 * math.sqrt(0.1 * 0.9 / 20000)


def tolerated_oracle(n, beta, delta):
    """Independent copy of plan 3.4 using scipy directly: largest r with P(Bin(n, beta) <= r) <= delta."""
    best = -1
    for r in range(n + 1):
        if binom.cdf(r, n, beta) <= delta:
            best = r
    return best


def art(group="A", n_pos=441, threshold=0.3, pipeline_hash=HASH, rule="order_statistic",
        beta=BETA, delta=DELTA, tolerated=None):
    if tolerated is None:
        tolerated = tolerated_oracle(n_pos, beta, delta)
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
GROUPS = ["A", None, "unseen", "all"]
THR_A = 0.3
SCORES = [
    None, float("nan"), float("inf"), -0.1, 0.0, THR_A - 1e-9, THR_A, 0.5, 1.0, 1.1,
    "0.5", True, np.bool_(True), np.float64(0.1),
]


def _grid_sets():
    # Ungrouped artifacts are keyed None. Corruptions hit group A and group B where they make sense.
    return {
        "ok": ok_set(),
        "ungrouped key None": {None: art(None, threshold=0.3)},
        "ungrouped keyed 'all'": {"all": art(None, threshold=0.3)},
        "mixed None and named": {None: art(None, threshold=0.3), "B": art("B", threshold=0.5)},
        "named group 'all'": {"all": art("all", threshold=0.6), "B": art("B", threshold=0.5)},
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
    """Expected (state, threshold used) for one grid cell, written from plan 5.4 and the artifact
    rules without importing any triage code except the records. Ungrouped artifacts are keyed None."""
    if gate == "RETAKE":
        return "RETAKE", None
    if gate == "OUT_OF_SCOPE":
        return "OUT_OF_SCOPE", None
    if gate != "PASS":
        return "ABSTAIN", None
    if not arts:
        return "ABSTAIN", None
    if None in arts and len(arts) > 1:
        return "ABSTAIN", None
    for key, a in arts.items():
        if key != a.group:
            return "ABSTAIN", None
        if a.pipeline_hash != h:
            return "ABSTAIN", None
        if a.beta != beta or a.delta != delta:
            return "ABSTAIN", None
        if a.rule == "order_statistic" and a.tolerated != tolerated_oracle(a.n_pos, beta, delta):
            return "ABSTAIN", None
        if a.threshold is not None and a.threshold != -math.inf and not (0 <= a.threshold <= 1):
            return "ABSTAIN", None
    s = _numeric_finite(score)
    if s is None or not (0 <= s <= 1):
        return "ABSTAIN", None
    known = group is not None and group in arts
    pool = [arts[group]] if known else list(arts.values())
    if any(a.n_pos < 45 or a.threshold is None or a.threshold == -math.inf or a.rule == "refer_all" for a in pool):
        return "REFER_ALL", None
    thr = arts[group].threshold if known else min(a.threshold for a in arts.values())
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
        known = group is not None and group in arts
        if result.state in ("REFER", "MONITOR") and not known:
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
    assert r.score is None
    assert r.artifact is None


def test_failure_while_building_decision_still_returns_minimal_abstain(monkeypatch):
    real_decision = decide_mod.Decision

    def fragile(**kwargs):
        if kwargs["reasons"] == ["internal error: RuntimeError"]:
            raise ValueError("cannot build")
        return real_decision(**kwargs)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(decide_mod, "_decide", boom)
    monkeypatch.setattr(decide_mod, "Decision", fragile)
    r = decide("PASS", 0.0, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "ABSTAIN" and r.score is None and r.reasons == ["internal error"]


# ---- hardening against adversarial inputs (safety review) ----

class LyingDict(dict):
    def __getitem__(self, key):
        return art(key, threshold=0.9)  # would turn REFER at 0.5 into MONITOR

    def values(self):
        return [art("A", threshold=0.9)]


def test_dict_subclass_with_lying_getitem_abstains():
    arts = LyingDict({"A": art("A", threshold=0.3)})
    r = decide("PASS", 0.5, "A", arts, HASH)
    assert r.state == "ABSTAIN"


def test_dict_subclass_with_lying_values_abstains():
    arts = LyingDict({"A": art("A", threshold=0.3)})
    r = decide("PASS", 0.5, None, arts, HASH)
    assert r.state == "ABSTAIN"


class FloatLie(float):
    def __float__(self):
        return 0.1  # honest value 0.5 would REFER at threshold 0.3


class FloatRaise(float):
    def __float__(self):
        raise RuntimeError("no float for you")


class ObjRaise:
    def __float__(self):
        raise RuntimeError("no float for you")


def test_float_subclass_with_lying_float_abstains():
    r = decide("PASS", FloatLie(0.5), "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "ABSTAIN"
    assert r.score is None


@pytest.mark.parametrize("score", [FloatRaise(0.5), ObjRaise()])
def test_score_whose_float_raises_abstains_without_escaping(score):
    r = decide("PASS", score, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "ABSTAIN"
    assert r.score is None


@pytest.mark.parametrize("empty", ["", None])
def test_empty_or_non_str_pipeline_hash_abstains(empty):
    arts = {"A": art("A", pipeline_hash=empty if isinstance(empty, str) else "x")}
    r = decide("PASS", 0.2, "A", arts, empty)
    assert r.state == "ABSTAIN"


def test_empty_artifact_hash_with_empty_pipeline_hash_never_monitors():
    arts = {"A": art("A", pipeline_hash="")}
    r = decide("PASS", 0.2, "A", arts, "")
    assert r.state == "ABSTAIN"
    assert r.state != "MONITOR"


class ForgedKey(str):
    def __hash__(self):
        return 0

    def __eq__(self, other):
        return True


def test_forged_key_abstains():
    arts = {ForgedKey("A"): art("A", threshold=0.3)}
    r = decide("PASS", 0.2, "A", arts, HASH)
    assert r.state == "ABSTAIN"


def test_artifact_value_must_be_exact_type():
    class Sub(CalibrationArtifact):
        pass

    base = art("A", threshold=0.3)
    sub = Sub(**base.model_dump())
    r = decide("PASS", 0.2, "A", {"A": sub}, HASH)
    assert r.state == "ABSTAIN"


# ---- R4 cycle 2: None-keyed ungrouped artifacts and the reviewer's counterexample ----

def test_R4_counterexample_all_key_with_group_none_abstains_not_monitor():
    # Reviewer case: group "all", artifacts {"all": group None thr 0.6, "B": thr 0.5}, score 0.55.
    # A string key must equal the artifact's group, so the set is inconsistent and must ABSTAIN.
    arts = {"all": art(None, threshold=0.6), "B": art("B", threshold=0.5)}
    r = decide("PASS", 0.55, "all", arts, HASH)
    assert r.state == "ABSTAIN"
    assert r.state != "MONITOR"


def test_R4_mixed_none_and_named_keys_abstain():
    arts = {None: art(None, threshold=0.6), "B": art("B", threshold=0.5)}
    for group in ("B", None, "all"):
        r = decide("PASS", 0.55, group, arts, HASH)
        assert r.state == "ABSTAIN"
        assert r.reasons == ["artifact set mixes ungrouped and grouped"]


def test_R4_ungrouped_set_uses_its_one_artifact_for_any_requested_group():
    arts = {None: art(None, threshold=0.3)}
    for group in (None, "B", "all", "unseen"):
        r = decide("PASS", 0.2, group, arts, HASH)
        assert r.state == "MONITOR"
        assert r.artifact.group is None and r.artifact.threshold == 0.3
        assert "group unknown: lowest threshold used" in r.reasons
        assert decide("PASS", 0.4, group, arts, HASH).state == "REFER"


def test_R4_named_group_all_is_an_ordinary_group():
    arts = {"all": art("all", threshold=0.6), "B": art("B", threshold=0.5)}
    r = decide("PASS", 0.55, "all", arts, HASH)
    assert r.state == "MONITOR" and r.artifact.threshold == 0.6
    assert "group unknown: lowest threshold used" not in r.reasons


def test_R4_ungrouped_artifact_keyed_by_string_abstains():
    assert decide("PASS", 0.2, None, {"all": art(None, threshold=0.3)}, HASH).state == "ABSTAIN"
    assert decide("PASS", 0.2, None, {"A": art(None, threshold=0.3)}, HASH).state == "ABSTAIN"
    assert decide("PASS", 0.2, None, {None: art(None, threshold=0.3)}, HASH).state == "MONITOR"


@pytest.mark.parametrize("bad_threshold", [-0.2, 1.5, float("nan"), float("inf")])
def test_threshold_outside_range_abstains(bad_threshold):
    r = decide("PASS", 0.2, "A", {"A": art("A", threshold=bad_threshold)}, HASH)
    assert r.state == "ABSTAIN"


@pytest.mark.parametrize("refer_all_threshold", [None, -math.inf])
def test_none_or_minus_inf_threshold_refers_everyone(refer_all_threshold):
    r = decide("PASS", 0.2, "A", {"A": art("A", threshold=refer_all_threshold)}, HASH)
    assert r.state == "REFER_ALL"


@pytest.mark.parametrize("bad", [True, np.bool_(True), "0.5", b"0.5"])
def test_bool_and_str_scores_abstain(bad):
    r = decide("PASS", bad, "A", {"A": art("A")}, HASH)
    assert r.state == "ABSTAIN"
    assert r.score is None


@pytest.mark.parametrize("good", [np.float32(0.1), np.float64(0.1), np.int64(0)])
def test_numpy_numeric_scores_accepted(good):
    r = decide("PASS", good, "A", {"A": art("A", threshold=0.3)}, HASH)
    assert r.state == "MONITOR"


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


# ---- T4.12 (slow) ----
# The simulated calibration uses the production fit_threshold, because it is the quantity under test.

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
    assert tolerated_oracle(n, BETA, DELTA) == 15
    print(f"T4.12 n=441 expected={binom.cdf(15, n, 0.05):.5f}")
    share = _coverage_share(n)
    print(f"T4.12 n=441 observed share={share:.5f} bound={0.10 + BOUND_SLACK:.5f}")
    assert share <= 0.10 + BOUND_SLACK


@pytest.mark.slow
def test_T4_12_no_shift_coverage_share_n77():
    n = 77
    assert tolerated_oracle(n, BETA, DELTA) == 1
    print(f"T4.12 n=77 expected={binom.cdf(1, n, 0.05):.5f}")
    share = _coverage_share(n)
    print(f"T4.12 n=77 observed share={share:.5f} bound={0.10 + BOUND_SLACK:.5f}")
    assert share <= 0.10 + BOUND_SLACK
