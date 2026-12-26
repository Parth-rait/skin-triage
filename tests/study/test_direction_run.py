"""The H2 direction runner: operating points and the aggregate output. Synthetic rows only."""
from __future__ import annotations

import numpy as np
import pandas as pd

from triage.study import direction_run as dr


def _table(n_cancers: int, n_neg: int, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    types = np.array(["MEL", "BCC", "SCC"])
    for i in range(n_cancers):
        rows.append({"image_id": f"C{i}", "group": f"G{i}", "subtype": types[i % 3], "y": 1,
                     "usable_for": "all", "confirmed": True, "score": float(rng.uniform())})
    for i in range(n_neg):
        rows.append({"image_id": f"N{i}", "group": f"NG{i}", "subtype": "NONE", "y": 0,
                     "usable_for": "all", "confirmed": False, "score": float(rng.uniform())})
    return pd.DataFrame(rows)


def test_calibration_size_keeps_every_non_cancer_and_exactly_440_cancers():
    table = _table(n_cancers=900, n_neg=300)
    rows = dr._direction_rows(table, dr.CALIB_CANCERS, seed=1)
    cancers = rows[(rows["y"] == 1) & rows["confirmed"]]
    assert len(cancers) == dr.CALIB_CANCERS
    assert int((rows["y"] == 0).sum()) == 300


def test_calibration_size_larger_than_pool_keeps_all_cancers():
    table = _table(n_cancers=120, n_neg=30)
    rows = dr._direction_rows(table, dr.CALIB_CANCERS, seed=1)
    assert int(((rows["y"] == 1) & rows["confirmed"]).sum()) == 120


def test_stage_direction_reports_both_operating_points_with_the_same_key_set():
    table = _table(n_cancers=300, n_neg=60, seed=4)
    out = dr.stage_direction(table, {"MEL": 36, "BCC": 646, "SCC": 140}, n_boot=50, seed=2)
    assert set(out) == {"full_train", "calib_size_440"}
    for key in out:
        assert {"lam", "mix_point", "mix_low", "mix_high", "sign", "n_cancers", "n_valid"} <= set(out[key])
    assert out["calib_size_440"]["n_cancers"] == 300 or out["calib_size_440"]["n_cancers"] == dr.CALIB_CANCERS


def _train_labels_and_features(tmp_path, n_per_type: int = 40, n_neg: int = 80, dims: int = 8, seed: int = 3):
    rng = np.random.default_rng(seed)
    subs = ["MEL"] * n_per_type + ["BCC"] * n_per_type + ["SCC"] * n_per_type + ["NONE"] * n_neg
    n = len(subs)
    labels = pd.DataFrame({
        "dataset": "isic2019", "split": "train", "image_id": [f"I{i}" for i in range(n)],
        "lesion_id": [f"L{i}" for i in range(n)], "group": [f"G{i}" for i in range(n)],
        "cluster_id": [f"C{i}" for i in range(n)], "subtype": subs,
        "y": [0 if s == "NONE" else 1 for s in subs], "usable_for": "all",
        "confirmed": [s != "NONE" for s in subs],
    })
    feats = pd.DataFrame(rng.normal(size=(n, dims)), columns=[f"f{j}" for j in range(dims)])
    feats.insert(0, "image_id", labels["image_id"].to_numpy())
    feats["pipeline_hash"] = "h" * 8
    path = tmp_path / "features-v3" / "classic" / "isic2019.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    feats.to_parquet(path, index=False)
    return labels, path


def _register_features(monkeypatch, path):
    """The features are registered for this test (ruling 4): their bytes match a registered ISIC feature entry."""
    import hashlib

    from triage.study import lock

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(lock, "_registered_isic_feature_entries",
                        lambda: [{"path": "features-v3/classic/isic2019.parquet", "sha256": sha}])


def test_five_fold_files_merge_to_exactly_heads_out_of_fold(tmp_path, monkeypatch):
    from triage.scoring import heads
    labels, feat_path = _train_labels_and_features(tmp_path)
    _register_features(monkeypatch, feat_path)
    joined, names, _report = dr._joined(feat_path, labels)
    expected = heads.out_of_fold(joined[names].to_numpy(dtype=np.float64), joined)
    paths = []
    for k in range(heads.CV_FOLDS):
        out = tmp_path / f"isic2019_fold{k}.parquet"
        dr.stage_oof_fold(feat_path, labels, k, out)
        paths.append(out)
    table = dr.merge_folds(paths, joined)
    assert len(table) == len(labels)
    assert (table["fold"].to_numpy() == expected["fold"].to_numpy()).all()
    np.testing.assert_allclose(table["score"].to_numpy(), expected["score"].to_numpy(), rtol=0, atol=1e-12)


def test_merge_refuses_a_row_scored_twice(tmp_path, monkeypatch):
    labels, feat_path = _train_labels_and_features(tmp_path, n_per_type=10, n_neg=20)
    _register_features(monkeypatch, feat_path)
    joined, names, _report = dr._joined(feat_path, labels)
    for k in range(2):
        dr.stage_oof_fold(feat_path, labels, k, tmp_path / f"isic2019_d{k}.parquet")
    dup = pd.read_parquet(tmp_path / "isic2019_d0.parquet")
    dup.to_parquet(tmp_path / "isic2019_dup.parquet", index=False)
    import pytest
    with pytest.raises(ValueError):
        dr.merge_folds([tmp_path / "isic2019_d0.parquet", tmp_path / "isic2019_dup.parquet"], joined)
