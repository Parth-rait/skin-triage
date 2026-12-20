from __future__ import annotations

import pytest
from pydantic import ValidationError

from triage.records import DECISION_STATES, CalibrationArtifact, Decision, Lesion

EXPECTED_STATES = ("REFER", "REFER_ALL", "MONITOR", "RETAKE", "OUT_OF_SCOPE", "ABSTAIN")


def _artifact(threshold: float | None = 0.42) -> CalibrationArtifact:
    return CalibrationArtifact(
        model_id="m1",
        pipeline_hash="abc",
        population="isic2019",
        group=None,
        beta=0.05,
        delta=0.10,
        n_pos=120,
        tolerated=3,
        threshold=threshold,
        rule="order_statistic",
        split_hash="def",
        created="2026-12-20",
    )


def _lesion_kwargs() -> dict:
    return dict(
        image_id="img1",
        lesion_id="les1",
        patient_id=None,
        dataset="isic2019",
        device="dermoscopy",
        y=1,
        subtype="MEL",
        confirmed=True,
        usable_for="all",
        exclude_reason=None,
        tone_scale=None,
        tone_value=None,
        tone_group=None,
    )


def test_decision_states_are_in_plan_order():
    assert DECISION_STATES == ("REFER", "REFER_ALL", "MONITOR", "RETAKE", "OUT_OF_SCOPE", "ABSTAIN")


@pytest.mark.parametrize("state", DECISION_STATES)
def test_t23_every_decision_state_survives_json_round_trip(state):
    original = Decision(state=state, score=0.3, reasons=["because"], artifact=_artifact())
    restored = Decision.model_validate_json(original.model_dump_json())
    assert restored == original


@pytest.mark.parametrize("field", ["score", "reasons", "artifact"])
def test_decision_requires_every_field(field):
    kwargs = dict(state="RETAKE", score=None, reasons=[], artifact=None)
    del kwargs[field]
    with pytest.raises(ValidationError):
        Decision(**kwargs)


def test_unknown_decision_state_is_rejected():
    with pytest.raises(ValidationError):
        Decision(state="MAYBE", score=None, reasons=[], artifact=None)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_score_is_rejected(score):
    with pytest.raises(ValidationError):
        Decision(state="ABSTAIN", score=score, reasons=[], artifact=None)


@pytest.mark.parametrize("state", ["REFER", "MONITOR"])
def test_refer_or_monitor_without_score_is_rejected(state):
    with pytest.raises(ValidationError):
        Decision(state=state, score=None, reasons=[], artifact=_artifact())


@pytest.mark.parametrize("state", ["REFER", "MONITOR"])
@pytest.mark.parametrize("threshold", [float("nan"), float("-inf"), float("inf")])
def test_refer_or_monitor_needs_a_finite_threshold(state, threshold):
    with pytest.raises(ValidationError):
        Decision(state=state, score=0.2, reasons=["x"], artifact=_artifact(threshold=threshold))


def test_refer_with_finite_threshold_is_accepted():
    d = Decision(state="REFER", score=0.2, reasons=["x"], artifact=_artifact(threshold=0.1))
    assert d.state == "REFER"


@pytest.mark.parametrize("state", ["REFER", "MONITOR"])
def test_refer_or_monitor_without_artifact_is_rejected(state):
    with pytest.raises(ValidationError):
        Decision(state=state, score=0.3, reasons=[], artifact=None)


@pytest.mark.parametrize("state", ["REFER", "MONITOR"])
def test_refer_or_monitor_without_threshold_is_rejected(state):
    with pytest.raises(ValidationError):
        Decision(state=state, score=0.3, reasons=[], artifact=_artifact(threshold=None))


@pytest.mark.parametrize("state", ["REFER_ALL", "RETAKE", "OUT_OF_SCOPE", "ABSTAIN"])
def test_other_states_need_no_score_or_artifact(state):
    decision = Decision(state=state, score=None, reasons=["r"], artifact=None)
    assert decision.state == state


def test_threshold_none_is_allowed_on_artifact():
    assert _artifact(threshold=None).threshold is None


def test_lesion_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Lesion(**_lesion_kwargs(), bogus=1)


def test_lesion_accepts_valid_record():
    assert Lesion(**_lesion_kwargs()).subtype == "MEL"
