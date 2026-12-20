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
    assert DECISION_STATES == EXPECTED_STATES


@pytest.mark.parametrize("state", DECISION_STATES)
def test_t23_every_decision_state_survives_json_round_trip(state):
    original = Decision(state=state, score=0.3, reasons=["because"], artifact=_artifact())
    restored = Decision.model_validate_json(original.model_dump_json())
    assert restored == original


def test_unknown_decision_state_is_rejected():
    with pytest.raises(ValidationError):
        Decision(state="MAYBE", score=None, reasons=[], artifact=None)


def test_decision_defaults():
    decision = Decision(state="MONITOR", score=None)
    assert decision.reasons == []
    assert decision.score is None
    assert decision.artifact is None


def test_decision_reasons_are_not_shared_between_instances():
    first = Decision(state="MONITOR", score=None)
    second = Decision(state="REFER", score=None)
    first.reasons.append("x")
    assert second.reasons == []


def test_threshold_none_means_refer_everyone():
    assert _artifact(threshold=None).threshold is None


def test_lesion_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Lesion(**_lesion_kwargs(), bogus=1)


def test_lesion_accepts_valid_record():
    assert Lesion(**_lesion_kwargs()).subtype == "MEL"
