"""Records passed between pipeline stages (plan.md 5.3)."""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

DecisionState = Literal["REFER", "REFER_ALL", "MONITOR", "RETAKE", "OUT_OF_SCOPE", "ABSTAIN"]
DECISION_STATES: tuple[str, ...] = get_args(DecisionState)


class Lesion(BaseModel):
    """One row per image, after Task 8."""

    model_config = ConfigDict(extra="forbid")

    image_id: str
    lesion_id: str
    patient_id: str | None
    dataset: str
    device: Literal["dermoscopy", "clinical"]
    y: int | None
    subtype: Literal["MEL", "BCC", "SCC", "AK", "NONE"]
    confirmed: bool
    usable_for: Literal["all", "train_only", "excluded"]
    exclude_reason: str | None
    tone_scale: Literal["fitzpatrick", "milk"] | None
    tone_value: int | None
    tone_group: str | None


class CalibrationArtifact(BaseModel):
    """Calibrated threshold for one model, crop, transform and head."""

    model_config = ConfigDict(extra="forbid")

    model_id: str
    pipeline_hash: str
    population: str
    group: str | None
    beta: float
    delta: float
    n_pos: int
    tolerated: int
    threshold: float | None  # None means refer everyone
    rule: Literal["order_statistic", "reweighted", "plug_in", "refer_all"]
    split_hash: str
    created: str


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: DecisionState
    score: float | None = None
    reasons: list[str] = Field(default_factory=list)
    artifact: CalibrationArtifact | None = None
