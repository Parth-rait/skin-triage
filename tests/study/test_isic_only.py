"""The stated pre-registration exception: `lock.read_isic2019_only` reads ISIC 2019 files and nothing else.

Checks, in order, before any score value is read: the path (given and symlink-resolved) must be an ISIC 2019 parquet
name, with no MILK10k, PAD-UFES-20, DDI or MIDAS part. Then one open handle: a `dataset` column must hold only
`isic2019` with no nulls; a file without one must sit in a features folder and carry no score or `p_*` column. A
refused path is never opened, so a corrupt file under a target name raises the refusal, not a parquet error.
"""
from __future__ import annotations

import os

import pandas as pd
import pytest

from triage.study import lock
from triage.study.lock import LockError


def _parquet(path, frame):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return path


def _scores(dataset="isic2019", **extra):
    frame = pd.DataFrame({"image_id": ["ISIC_1", "ISIC_2"], "dataset": [dataset, dataset],
                          "score": [0.1, 0.9], "y": [0, 1]})
    for key, value in extra.items():
        frame[key] = value
    return frame


def _features():
    return pd.DataFrame({"image_id": ["ISIC_1", "ISIC_2"], "pipeline_hash": ["h", "h"],
                         "f_0": [0.1, 0.2], "f_1": [1.0, 2.0]})


def test_accepts_an_isic_scores_file(tmp_path):
    path = _parquet(tmp_path / "scores-v3" / "classic" / "isic2019_calib.parquet", _scores())
    out = lock.read_isic2019_only(path)
    assert list(out["dataset"]) == ["isic2019", "isic2019"]
    assert list(out["score"]) == [0.1, 0.9]


def _registered_for(path, rel):
    import hashlib

    return [{"path": rel, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]


def test_accepts_an_isic_features_file_whose_bytes_are_registered(tmp_path):
    path = _parquet(tmp_path / "features-v3" / "classic" / "isic2019.parquet", _features())
    out = lock.read_isic2019_only(path, registered_features=_registered_for(path, "features-v3/classic/isic2019.parquet"))
    assert list(out["f_0"]) == [0.1, 0.2]


@pytest.mark.parametrize("name", ["milk10k_draw0.parquet", "padufes20_draw0.parquet", "oof_classic.parquet",
                                  "isic2019_milk10k.parquet", "isic2019.csv"])
def test_refuses_a_name_that_is_not_an_isic_file_before_opening_it(tmp_path, name):
    path = tmp_path / "scores-v3" / "classic" / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a parquet file")
    with pytest.raises(LockError, match="ISIC 2019"):
        lock.read_isic2019_only(path)


@pytest.mark.parametrize("folder", ["milk10k", "padufes20", "ddi", "midas", "scores-padufes20-v3"])
def test_refuses_a_target_or_restricted_folder_before_opening_it(tmp_path, folder):
    path = tmp_path / folder / "isic2019_calib.parquet"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a parquet file")
    with pytest.raises(LockError, match="ISIC 2019"):
        lock.read_isic2019_only(path)


def test_refuses_a_symlink_that_points_at_a_target_file(tmp_path):
    target = _parquet(tmp_path / "scores-v3" / "milk10k_draw0.parquet", _scores(dataset="milk10k"))
    link = tmp_path / "isic2019_calib.parquet"
    os.symlink(target, link)
    with pytest.raises(LockError, match="ISIC 2019"):
        lock.read_isic2019_only(link)


def test_refuses_a_dataset_column_naming_another_dataset(tmp_path):
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", _scores(dataset="milk10k"))
    with pytest.raises(LockError, match="dataset"):
        lock.read_isic2019_only(path)


def test_refuses_a_mixed_dataset_column(tmp_path):
    frame = _scores()
    frame.loc[1, "dataset"] = "milk10k"
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", frame)
    with pytest.raises(LockError, match="dataset"):
        lock.read_isic2019_only(path)


def test_refuses_a_null_dataset(tmp_path):
    frame = _scores()
    frame["dataset"] = [None, "isic2019"]
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", frame)
    with pytest.raises(LockError, match="dataset"):
        lock.read_isic2019_only(path)


def test_an_isic_looking_image_id_does_not_make_a_file_isic(tmp_path):
    frame = _scores(dataset="milk10k")
    frame["image_id"] = ["ISIC_1", "ISIC_2"]
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", frame)
    with pytest.raises(LockError, match="dataset"):
        lock.read_isic2019_only(path)


def test_refuses_an_empty_file(tmp_path):
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", _scores().iloc[0:0])
    with pytest.raises(LockError, match="empty"):
        lock.read_isic2019_only(path)


def test_refuses_a_file_without_a_dataset_column_outside_a_features_folder(tmp_path):
    path = _parquet(tmp_path / "scratch" / "isic2019.parquet", _features())
    with pytest.raises(LockError, match="features"):
        lock.read_isic2019_only(path)


@pytest.mark.parametrize("extra", [{"score": [0.1, 0.2]}, {"p_MEL": [0.1, 0.2]}])
def test_refuses_a_score_column_in_a_features_file(tmp_path, extra):
    frame = _features()
    for key, value in extra.items():
        frame[key] = value
    path = _parquet(tmp_path / "features-v3" / "classic" / "isic2019.parquet", frame)
    with pytest.raises(LockError, match="score"):
        lock.read_isic2019_only(path)


def test_accepts_the_isic_features_in_the_isic2019_folder(tmp_path):
    """The deep models' features sit in features-v3/isic2019/<model>.parquet (the paths in their results.json)."""
    path = _parquet(tmp_path / "features-v3" / "isic2019" / "dinov2_vitb14.parquet", _features())
    out = lock.read_isic2019_only(path, registered_features=_registered_for(path, "features-v3/isic2019/dinov2_vitb14.parquet"))
    assert list(out["f_1"]) == [1.0, 2.0]


def test_refuses_a_target_name_inside_the_isic2019_folder(tmp_path):
    path = _parquet(tmp_path / "features-v3" / "isic2019" / "milk10k.parquet", _features())
    with pytest.raises(LockError, match="ISIC 2019"):
        lock.read_isic2019_only(path)


@pytest.mark.parametrize("value", ["isic2019 ", "ISIC2019", "isic2019\t"])
def test_a_dataset_value_that_only_looks_like_isic2019_is_refused(tmp_path, value):
    """R14 and its neighbours: the dataset value must be exactly isic2019."""
    frame = _scores()
    frame["dataset"] = [value, value]
    path = _parquet(tmp_path / "scores-v3" / "isic2019_test.parquet", frame)
    with pytest.raises(LockError, match="dataset"):
        lock.read_isic2019_only(path)
