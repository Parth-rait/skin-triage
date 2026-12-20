"""Records passed between pipeline stages (plan.md 5.3)."""

from __future__ import annotations

import math
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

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
    """Every field is required. A REFER or MONITOR needs a finite score and a calibrated threshold."""

    model_config = ConfigDict(extra="forbid")

    state: DecisionState
    score: float | None
    reasons: list[str]
    artifact: CalibrationArtifact | None

    @field_validator("score")
    @classmethod
    def _score_is_finite(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("score must be a finite number")
        return value

    @model_validator(mode="after")
    def _refer_or_monitor_needs_calibrated_score(self) -> "Decision":
        if self.state in ("REFER", "MONITOR"):
            if self.score is None:
                raise ValueError(f"{self.state} requires a score")
            if self.artifact is None or self.artifact.threshold is None:
                raise ValueError(f"{self.state} requires a calibration artifact with a threshold")
            if not math.isfinite(self.artifact.threshold):
                raise ValueError(f"{self.state} requires a finite calibration threshold")
        return self
