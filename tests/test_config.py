from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from triage.config import REPO_ROOT, load_study


def _base() -> dict:
    return yaml.safe_load((REPO_ROOT / "configs" / "study.yaml").read_text())


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "study.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def test_t21_plan_values_are_loaded():
    study = load_study()
    assert study.beta == 0.05
    assert study.delta == 0.10
    assert study.n_min == 45
    assert len(study.seeds) == 5
    assert study.seeds == (0, 1, 2, 3, 4)
    assert study.n_draws == 200
    assert study.split == (0.70, 0.15, 0.15)


def test_t22_beta_out_of_range_is_rejected(tmp_path):
    data = _base()
    data["beta"] = 1.2
    with pytest.raises(ValidationError):
        load_study(_write(tmp_path, data))


@pytest.mark.parametrize("delta", [0.0, 1.0, -0.1])
def test_delta_must_be_strictly_between_zero_and_one(tmp_path, delta):
    data = _base()
    data["delta"] = delta
    with pytest.raises(ValidationError):
        load_study(_write(tmp_path, data))


def test_t22_unknown_key_is_rejected(tmp_path):
    data = _base()
    data["surprise"] = 1
    with pytest.raises(ValidationError):
        load_study(_write(tmp_path, data))


def test_split_must_sum_to_one(tmp_path):
    data = _base()
    data["split"] = [0.70, 0.20, 0.20]
    with pytest.raises(ValidationError):
        load_study(_write(tmp_path, data))


def test_study_is_frozen():
    study = load_study()
    with pytest.raises(ValidationError):
        study.beta = 0.1
