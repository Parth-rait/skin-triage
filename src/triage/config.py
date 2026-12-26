"""Checked study settings, loaded from configs/study.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STUDY_PATH = REPO_ROOT / "configs" / "study.yaml"


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    beta: float = Field(gt=0, lt=1)
    delta: float = Field(gt=0, lt=1)
    n_min: int = Field(gt=0)
    seeds: tuple[int, ...]
    n_draws: int = Field(gt=0)
    split: tuple[float, float, float]

    @model_validator(mode="after")
    def _split_sums_to_one(self) -> "Study":
        if abs(sum(self.split) - 1.0) > 1e-9:
            raise ValueError(f"split must sum to 1, got {sum(self.split)}")
        return self


def load_study(path: str | Path | None = None) -> Study:
    """Read and check the study settings. Invalid values raise pydantic.ValidationError."""
    target = Path(path) if path is not None else DEFAULT_STUDY_PATH
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    if data is None:
        data = {}
    return Study.model_validate(data)
