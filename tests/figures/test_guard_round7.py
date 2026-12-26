"""Task 14B final-review fixes (review-14 final review of 6c79b7f, rulings 2 to 14). One test per probe that was wrongly
accepted: S2, S4, S7, S8, T4, T5, F1, F3, F7, F8, F9, G4, G5, H2, H3, W1 to W3, R5, R6, K5, Z1, and the attention map
(ruling 14). Synthetic data only. Nothing here reads a real score or image, and no output is written inside the repository.
"""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import pytest

import matplotlib.pyplot as plt  # noqa: E402

from triage.figures import compute, guard, make, plots
from triage.figures import f12_images

REPO = Path(__file__).resolve().parents[2]
HASH = "a" * 64
F12_SHA_OUT = "reports/figures"
F12_OUT = F12_SHA_OUT


def _git(path: Path, *args, env=None):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env=env)


def _git_repo(path: Path, tag: bool) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q")
    _git(path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    if tag:
        _git(path, "tag", "prereg-v1")
    return path


def _isic_frame(ids, splits, dataset="isic2019", n_cancers_every=3) -> pd.DataFrame:
    """Synthetic ISIC-shaped rows: one image per group, some cancers, every cancer confirmed. Invented scores."""
    rng = np.random.default_rng(len(ids))
    rows = []
    for i, (img, split) in enumerate(zip(ids, splits)):
        y = 1 if i % n_cancers_every == 0 else 0
        rows.append({"image_id": img, "group": f"g_{img}", "split": split, "dataset": dataset,
                     "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE", "confirmed": True,
                     "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)), "pipeline_hash": HASH})
    return pd.DataFrame(rows)


def _fake_registry(root: Path, rows) -> Path:
    """A scratch repository with a registered ISIC split file (image_id, split) and its recorded sha256."""
    reg = root / "registry" / "splits"
    reg.mkdir(parents=True, exist_ok=True)
    csv = reg / "isic2019_source_seed0.csv"
    pd.DataFrame(rows, columns=["image_id", "split"]).to_csv(csv, index=False)
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    (reg / "SHA256SUMS.txt").write_text(f"{digest}  isic2019_source_seed0.csv\n", encoding="utf-8")
    return root


def _write(df: pd.DataFrame, path: Path) -> Path:
    df.to_parquet(path, index=False)
    return path


# S2, S4: the loader reads the dataset column first, and every image row must be in the registered split ----------

def test_S2_loader_refuses_target_rows_before_it_reads_the_scores(tmp_path, monkeypatch):
    df = _isic_frame([f"MILK_{i}" for i in range(40)], ["test"] * 40, dataset="milk10k")
    path = _write(df, tmp_path / "isic_scores.parquet")
    calls = []
    real = compute.read_scores
    monkeypatch.setattr(compute, "read_scores", lambda *a, **k: (calls.append(a), real(*a, **k))[1])
    with pytest.raises(compute.ComputeError, match="milk10k"):
        compute.load_isic_scores(path, HASH, repo_root=tmp_path)
    assert calls == [], "the target file was parsed before it was refused"


def test_S4_loader_refuses_isic_labelled_rows_whose_images_are_not_in_the_registered_split(tmp_path):
    root = _fake_registry(tmp_path / "repo", [(f"ISIC_{i}", "test") for i in range(40)])
    df = _isic_frame([f"MILK_{i}" for i in range(40)], ["test"] * 40, dataset="isic2019")
    path = _write(df, tmp_path / "relabel.parquet")
    with pytest.raises(compute.ComputeError, match="registered"):
        compute.load_isic_scores(path, HASH, repo_root=root)


def test_S4_loader_accepts_rows_that_are_in_the_registered_split_with_the_same_split(tmp_path):
    root = _fake_registry(tmp_path / "repo", [(f"ISIC_{i}", "test") for i in range(40)])
    df = _isic_frame([f"ISIC_{i}" for i in range(40)], ["test"] * 40, dataset="isic2019")
    path = _write(df, tmp_path / "ok.parquet")
    assert len(compute.load_isic_scores(path, HASH, repo_root=root)) == 40


def test_S4_loader_refuses_a_row_whose_split_differs_from_the_registered_split(tmp_path):
    root = _fake_registry(tmp_path / "repo", [(f"ISIC_{i}", "test") for i in range(40)])
    df = _isic_frame([f"ISIC_{i}" for i in range(40)], ["calib"] * 40, dataset="isic2019")
    path = _write(df, tmp_path / "split.parquet")
    with pytest.raises(compute.ComputeError, match="registered"):
        compute.load_isic_scores(path, HASH, repo_root=root)


# S7, S8: every compute function refuses other datasets before it computes ------------------------------------

def test_S7_calibration_threshold_refuses_milk10k_rows():
    df = _isic_frame([f"MILK_{i}" for i in range(60)], ["calib"] * 60, dataset="milk10k")
    with pytest.raises(compute.ComputeError, match="milk10k"):
        compute.calibration_threshold(df)


def test_S8_calibration_threshold_refuses_ddi_rows():
    df = _isic_frame([f"DDI_{i}" for i in range(60)], ["calib"] * 60, dataset="ddi")
    with pytest.raises(compute.ComputeError, match="ddi"):
        compute.calibration_threshold(df)


# T4, T5: the tag is read from this repository only, with git's environment cleared -------------------------------

def test_T4_a_GIT_DIR_pointing_at_a_tagged_repository_does_not_make_this_one_tagged(tmp_path, monkeypatch):
    tagged = _git_repo(tmp_path / "tagged", tag=True)
    untagged = _git_repo(tmp_path / "untagged", tag=False)
    monkeypatch.setenv("GIT_DIR", str(tagged / ".git"))
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f12_guard("milk10k", repo_root=untagged)


def test_T5_a_copy_without_git_nested_in_a_tagged_repository_is_not_tagged(tmp_path):
    tagged = _git_repo(tmp_path / "tagged", tag=True)
    copy = tagged / "sub" / "copy"
    copy.mkdir(parents=True)
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f12_guard("milk10k", repo_root=copy)


# F1: DDI and MIDAS are refused in feature tables, by name and by row -------------------------------------------

def _features(ids) -> pd.DataFrame:
    return pd.DataFrame({"image_id": ids, "pipeline_hash": [HASH] * len(ids), "archive": ["x"] * len(ids),
                         "f0": np.arange(len(ids), dtype=float), "f1": np.arange(len(ids), dtype=float) / 2})


def test_F1_a_feature_table_named_for_ddi_is_refused(tmp_path):
    path = _write(_features([f"img{i}" for i in range(5)]), tmp_path / "ddi_features.parquet")
    with pytest.raises(compute.ComputeError, match="ddi"):
        compute.load_features(path, HASH, repo_root=tmp_path)


def test_F1_a_feature_table_with_ddi_image_ids_is_refused_even_under_an_innocent_name(tmp_path):
    path = _write(_features([f"DDI_{i}" for i in range(5)]), tmp_path / "features.parquet")
    with pytest.raises(compute.ComputeError, match="DDI"):
        compute.load_features(path, HASH, repo_root=tmp_path)


# F3: a real F13 must state its origin; F7: real F13 needs the tag; F13 real waits for registration ---------------

def _f13_real(dataset=None) -> pd.DataFrame:
    frame = pd.DataFrame({"umap1": np.linspace(0, 1, 6), "umap2": np.linspace(1, 0, 6),
                          "camera": ["dermoscopy"] * 3 + ["clinical"] * 3})
    if dataset is not None:
        frame["dataset"] = dataset
    frame.attrs = {"example": False, "title": "F13 test title", "population": "test"}
    return frame


def test_F3_a_real_f13_without_a_stated_origin_is_refused():
    with pytest.raises(ValueError, match="origin|dataset"):
        plots.plan_f13(_f13_real(dataset=None))


def test_F7_a_real_f13_for_milk10k_before_the_tag_is_refused(tmp_path):
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f13(_f13_real(dataset="milk10k"), tmp_path / "f7")


def test_real_f13_waits_for_registration_even_for_isic(tmp_path):
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f13(_f13_real(dataset="isic2019"), tmp_path / "f13_isic")


# F5 to F10 real versions are refused outright until the tag exists (ruling 7) -----------------------------------

@pytest.mark.parametrize("name", ["f5", "f6", "f7", "f8", "f9", "f10"])
def test_real_f5_to_f10_are_refused_before_the_tag(name, tmp_path, real_copy):
    with pytest.raises(ValueError, match="prereg-v1"):
        getattr(plots, name)(real_copy(name), tmp_path / name)


# F8, F9: DDI and MIDAS are refused in every figure; a real F11 before the tag comes only from ISIC --------------

def _f11_frame(dataset: str, n: int = 800) -> pd.DataFrame:
    frame = plots.EXAMPLE_F11.copy()
    frame["dataset"] = dataset
    frame.attrs = {"example": False, "title": "F11 test title", "population": "test",
                   "n_rows": {dataset: n}}
    return frame


def test_F8_a_real_f11_for_ddi_is_refused(tmp_path):
    frame = _f11_frame("ddi")
    frame.attrs["n_rows"] = {"ddi": 800}
    with pytest.raises(ValueError, match="(?i)ddi"):
        plots.f11(frame, tmp_path / "f8")


def test_F9_a_real_f11_for_milk10k_before_the_tag_is_refused(tmp_path):
    frame = _f11_frame("milk10k")
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f11(frame, tmp_path / "f9")


def test_F9_mirror_both_rates_rising_with_non_overlapping_intervals_is_refused():
    """Mirror of the falling case (ruling of review-14 part B round 6): misses and referrals both rise from the
    smallest to the largest k, with intervals that do not overlap. The threshold cannot move both ways at once."""
    rows = []
    for k, m, r in [(45, 0.010, 0.30), (400, 0.020, 0.50)]:
        rows.append({"k": k, "miss_rate": m, "low": m - 0.001, "high": m + 0.001,
                     "referral_rate": r, "referral_low": r - 0.01, "referral_high": r + 0.01})
    frame = pd.DataFrame(rows)
    frame.attrs = {"example": False, "title": "F9 test title", "population": "test"}
    with pytest.raises(ValueError, match="k"):
        plots.plan_f9(frame)


# G4, G5: the F12 image route checks every row against the registered split, and every type's tiles against its count

def _f12_registered_ids(n: int) -> list[str]:
    split = pd.read_csv(REPO / "registry" / "splits" / "isic2019_source_seed0.csv")
    test_ids = split.loc[split["split"] == "test", "image_id"].astype(str).tolist()
    return test_ids[:n]


def _f12_inputs(ids: list[str], n_missed: int):
    missed = pd.DataFrame({"image_id": ids, "group": [f"g{i}" for i in range(len(ids))],
                           "subtype": ["MEL"] * len(ids), "score": [0.01 * (i + 1) for i in range(len(ids))]})
    counts = pd.DataFrame({"subtype": ["MEL"], "n_cancers": [300], "n_missed": [n_missed]})
    return missed, counts


def _read(image_id: str) -> np.ndarray:
    return np.full((24, 32, 3), 128, dtype=np.uint8)


def _heat(image_id: str, image: np.ndarray) -> np.ndarray:
    return np.linspace(0, 1, 24 * 32).reshape(24, 32)


def test_G4_draw_f12_refuses_image_ids_that_are_not_in_the_registered_split(tmp_path):
    ids = [f"MILK_{i}" for i in range(3)]
    missed, counts = _f12_inputs(ids, 3)
    with pytest.raises(ValueError, match="registered"):
        f12_images.draw_f12(missed, counts, 0.5, "isic2019", _read, _heat, tmp_path / "g4",
                            title="t", population="p")


def test_G4_draw_f12_accepts_registered_test_images(tmp_path):
    ids = _f12_registered_ids(3)
    missed, counts = _f12_inputs(ids, 3)
    out = f12_images.draw_f12(missed, counts, 0.5, "isic2019", _read, _heat, tmp_path / "g4ok",
                              title="t", population="p")
    assert out.exists()


def test_G5_draw_f12_refuses_a_missed_table_with_fewer_tiles_than_the_count(tmp_path):
    ids = _f12_registered_ids(3)
    missed, counts = _f12_inputs(ids, 3)
    with pytest.raises(ValueError, match="n_missed|tiles"):
        f12_images.draw_f12(missed.iloc[1:].reset_index(drop=True), counts, 0.5, "isic2019", _read, _heat,
                            tmp_path / "g5", title="t", population="p")


# H2, H3: a real F12 never lands in the repository; the example flag alone is not trusted ---------------------------

def _f12_real_inp() -> dict:
    tiles = [{"dataset": "isic2019", "subtype": "MEL", "score": 0.01,
              "image": np.full((24, 32, 3), 128, dtype=np.uint8),
              "heat": np.linspace(0, 1, 24 * 32).reshape(24, 32)}]
    return {"example": True, "title": "probe", "population": "probe", "dataset": "isic2019", "threshold": 0.05,
            "groups": {"MEL": {"n_cancers": 300, "n_missed": 1, "tiles": tiles}}}


def test_H2_example_flag_with_real_tiles_is_refused_inside_the_repository(tmp_path):
    out = REPO / F12_SHA_OUT / "round7_h2"
    try:
        with pytest.raises(ValueError, match="repository"):
            plots.f12(_f12_real_inp(), out)
    finally:
        for p in (out.parent / (out.name + ".pdf"), out.parent / (out.name + ".png")):
            if p.exists():
                p.unlink()


def test_H3_a_symlink_inside_the_repository_pointing_outside_is_refused(tmp_path):
    link = REPO / F12_SHA_OUT / "round7_h3_link"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(tmp_path / "outside_target", link)
        inp = _f12_real_inp()
        inp["example"] = False
        with pytest.raises(ValueError, match="repository"):
            plots.f12(inp, link)
    finally:
        if link.is_symlink():
            link.unlink()
        for p in (link.parent / "round7_h3_link.pdf", link.parent / "round7_h3_link.png"):
            if p.exists():
                p.unlink()


# W1 to W3: write_results takes fixed result names, and no per-image column --------------------------------------

def _counts_frame() -> pd.DataFrame:
    return pd.DataFrame({"subtype": ["MEL"], "n_cancers": [300], "n_missed": [2]})


def test_W1_write_results_refuses_a_per_image_table(tmp_path):
    umap = pd.DataFrame({"image_id": ["ISIC_1"], "umap1": [0.1], "umap2": [0.2]})
    with pytest.raises(compute.ComputeError):
        compute.write_results(tmp_path / "w1", {"f13_umap_coords.csv": umap})


def test_W2_write_results_refuses_a_name_outside_the_fixed_list(tmp_path):
    with pytest.raises(compute.ComputeError):
        compute.write_results(tmp_path / "w2", {"f12_missed.csv": _counts_frame()})


def test_W3_write_results_refuses_a_name_with_a_path_separator(tmp_path):
    with pytest.raises(compute.ComputeError):
        compute.write_results(tmp_path / "w3", {"../escape.csv": _counts_frame()})


# make.py: R5, R6, K5, Z1 ----------------------------------------------------------------------------------------

def _results_repo(tmp_path: Path, f11: pd.DataFrame) -> Path:
    repo = tmp_path / "repo"
    compute.write_results(repo / "registry" / "results", {"f11_reliability_dinov2_vitb14.csv": f11})
    return repo


def _f11_table(dataset: str = "isic2019", rows_in_dataset: int = 400, zero_bin: bool = False) -> pd.DataFrame:
    events = [0, 3, 5, 9, 14] if not zero_bin else [0, 4, 5, 9, 14]
    frame = pd.DataFrame({"dataset": [dataset] * 5, "predicted": [0.02, 0.1, 0.3, 0.5, 0.8],
                          "observed": [e / 80 for e in events], "n": [80] * 5,
                          "low": [0.0] * 5, "high": [0.2] * 5})
    frame["low"] = [max(0.0, o - 0.04) for o in frame["observed"]]
    frame["high"] = [o + 0.04 for o in frame["observed"]]
    frame["rows_in_dataset"] = rows_in_dataset
    return frame


def test_R5_make_refuses_an_f11_table_for_ddi(tmp_path):
    repo = _results_repo(tmp_path, _f11_table(dataset="ddi"))
    with pytest.raises(make.MakeError, match="(?i)ddi"):
        make.run(["f11"], tmp_path / "r5", repo_root=repo)


def test_R6_make_refuses_rows_in_dataset_that_differ_between_rows(tmp_path):
    frame = _f11_table()
    frame.loc[frame.index[-1], "rows_in_dataset"] = 399
    repo = _results_repo(tmp_path, frame)
    with pytest.raises(make.MakeError, match="rows_in_dataset"):
        make.run(["f11"], tmp_path / "r6", repo_root=repo)


def test_Z1_make_draws_a_real_f11_table_from_compute_with_a_bin_that_has_no_cancers(tmp_path):
    """Correct data: the lowest score bin holds only negatives, so its observed cancer rate is exactly 0 and its Wilson
    interval comes from triage.stats (which must give a lower end of exactly 0.0)."""
    rng = np.random.default_rng(7)
    neg = pd.DataFrame({"image_id": [f"ISIC_n{i}" for i in range(100)], "group": [f"gn{i}" for i in range(100)],
                        "split": ["test"] * 100, "dataset": ["isic2019"] * 100, "usable_for": ["all"] * 100,
                        "y": [0] * 100, "subtype": ["NONE"] * 100, "confirmed": [True] * 100,
                        "score": rng.uniform(0.0, 0.5, 100), "pipeline_hash": [HASH] * 100})
    pos = neg.copy()
    pos["image_id"] = [f"ISIC_p{i}" for i in range(100)]
    pos["group"] = [f"gp{i}" for i in range(100)]
    pos["y"] = 1
    pos["subtype"] = "MEL"
    pos["score"] = rng.uniform(0.5, 1.0, 100)
    table = compute.f11_table(pd.concat([neg, pos], ignore_index=True), bins=2)
    assert (table["observed"] == 0.0).any()
    repo = _results_repo(tmp_path, table)
    made = make.run(["f11"], tmp_path / "z1", repo_root=repo)
    assert made and made[0].exists()


def _split_repo(tmp_path: Path, corrupt_f2: bool) -> Path:
    repo = tmp_path / "repo_split"
    (repo / "registry" / "splits").mkdir(parents=True)
    for name in ("f1_study_flow.csv", "f2_cancer_mix.csv", "SHA256SUMS.txt"):
        (repo / "registry" / "splits" / name).write_bytes((REPO / "registry" / "splits" / name).read_bytes())
    if corrupt_f2:
        with open(repo / "registry" / "splits" / "f2_cancer_mix.csv", "ab") as h:
            h.write(b"corrupt,row\n")
    return repo


def test_K5_make_checks_every_input_before_it_draws_the_first_figure(tmp_path):
    repo = _split_repo(tmp_path, corrupt_f2=True)
    out = tmp_path / "k5"
    with pytest.raises(make.MakeError):
        make.run(["f1", "f2"], out, repo_root=repo)
    assert not (out / "f1_study_flow.pdf").exists(), "F1 was drawn before F2 was checked"


# ruling 14: the attention map is computed in eval mode, as grad_cam is ------------------------------------------

def test_attention_map_puts_the_model_in_eval_mode():
    import sys

    sys.path.insert(0, str(REPO / "tests" / "figures"))
    from test_explain import TinyViT, _blob, _spec  # noqa: E402

    from triage.figures import explain
    from triage.scoring.features import build_preprocess  # noqa: E402

    model = TinyViT((1, 1))
    model.train()
    pre = build_preprocess(_spec(56), 0.8)
    explain.attention_map(model, _blob((225, 300)), preprocess=pre)
    assert model.training is False


# The shared guard refuses DDI in count figures too (F1, F2 return early after the DDI check, so this is tested directly).
def test_guard_refuses_ddi_for_the_count_figures_too():
    from triage.figures import guard

    with pytest.raises(guard.GuardError, match="(?i)ddi"):
        guard.admit_figure("f1", False, ["ddi"])
    with pytest.raises(guard.GuardError, match="(?i)midas"):
        guard.admit_figure("f2", False, ["midas"])


def test_W4_write_results_refuses_a_per_image_column_even_under_a_fixed_name(tmp_path):
    frame = _counts_frame()
    frame["image_id"] = "ISIC_1"
    with pytest.raises(compute.ComputeError, match="per-image"):
        compute.write_results(tmp_path / "w4", {"f3_tradeoff.csv": frame})


def test_H5_a_pdf_symlink_outside_the_repository_that_points_into_it_is_refused(tmp_path):
    """Ruling 4: the final .pdf and .png paths are resolved too. The output name is outside the repository, but the
    .pdf inside it is a symlink into the repository, so the file would land in git. It must be refused."""
    target = REPO / F12_SHA_OUT / "round7_h5_target.pdf"
    out = tmp_path / "h5"
    os.symlink(target, tmp_path / "h5.pdf")
    inp = _f12_real_inp()
    inp["example"] = False
    try:
        with pytest.raises(ValueError, match="repository"):
            plots.f12(inp, out)
    finally:
        if target.exists():
            target.unlink()

# ---- Re-review of cd87abd (moved here from test_guard_round8.py so that the reviewer's focus list runs them) ----

REPO = Path(__file__).resolve().parents[2]
HASH = "a" * 64
F12_OUT = "reports/figures"


def _isic(ids, splits, dataset="isic2019") -> pd.DataFrame:
    """Invented ISIC-shaped rows: one image per group, every cancer confirmed. Scores are synthetic."""
    rng = np.random.default_rng(len(ids))
    rows = []
    for i, (img, split) in enumerate(zip(ids, splits)):
        y = 1 if i % 3 == 0 else 0
        rows.append({"image_id": img, "group": f"g_{img}", "split": split, "dataset": dataset,
                     "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE", "confirmed": True,
                     "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)), "pipeline_hash": HASH})
    return pd.DataFrame(rows)


def _registry(root: Path, rows) -> Path:
    """A scratch repository whose registered ISIC split lists these (image_id, split) rows, with its sha256."""
    reg = root / "registry" / "splits"
    reg.mkdir(parents=True, exist_ok=True)
    csv = reg / "isic2019_source_seed0.csv"
    pd.DataFrame(rows, columns=["image_id", "split"]).to_csv(csv, index=False)
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    (reg / "SHA256SUMS.txt").write_text(f"{digest}  isic2019_source_seed0.csv\n", encoding="utf-8")
    return root


# Ruling 3, c01 and g12 ---------------------------------------------------------------------------------------

def test_c01_a_ddi_named_score_file_is_refused_even_with_registered_isic_rows(tmp_path):
    ids = [f"ISIC_{i}" for i in range(20)]
    root = _registry(tmp_path / "repo", [(i, "test") for i in ids])
    path = tmp_path / "ddi_scores.parquet"
    _isic(ids, ["test"] * 20).to_parquet(path, index=False)
    with pytest.raises(compute.ComputeError, match="DDI"):
        compute.load_isic_scores(path, HASH, repo_root=root)


def test_g12_a_split_file_that_does_not_match_its_recorded_checksum_is_refused(tmp_path):
    ids = [f"ISIC_{i}" for i in range(20)]
    root = _registry(tmp_path / "repo", [(i, "test") for i in ids])
    with open(root / "registry" / "splits" / "isic2019_source_seed0.csv", "a", encoding="utf-8") as h:
        h.write("ISIC_extra,test\n")  # edited after its checksum was recorded
    path = tmp_path / "isic_scores.parquet"
    _isic(ids, ["test"] * 20).to_parquet(path, index=False)
    with pytest.raises(guard.GuardError, match="sha256"):
        compute.load_isic_scores(path, HASH, repo_root=root)


# Ruling 4, c03, g01 and duplicates -----------------------------------------------------------------------------

def test_c03_ddi_prefixed_image_ids_under_an_isic_file_are_refused_even_when_registered(tmp_path):
    ids = [f"DDI_{i}" for i in range(20)]
    root = _registry(tmp_path / "repo", [(i, "test") for i in ids])
    path = tmp_path / "isic_scores.parquet"
    _isic(ids, ["test"] * 20).to_parquet(path, index=False)
    with pytest.raises(compute.ComputeError, match="DDI"):
        compute.load_isic_scores(path, HASH, repo_root=root)


def test_g01_a_ddi_or_midas_dataset_label_is_refused_by_the_rule_that_names_them():
    with pytest.raises(guard.GuardError, match="DDI and MIDAS"):
        guard.dataset_refusals(["DDI"], "test route")
    with pytest.raises(guard.GuardError, match="DDI and MIDAS"):
        guard.dataset_refusals(["midas"], "test route")


def test_duplicate_image_ids_in_a_loaded_score_file_raise(tmp_path):
    ids = ["ISIC_0", "ISIC_0", "ISIC_1", "ISIC_2"]
    root = _registry(tmp_path / "repo", [(i, "test") for i in ("ISIC_0", "ISIC_1", "ISIC_2")])
    path = tmp_path / "isic_scores.parquet"
    _isic(ids, ["test"] * 4).to_parquet(path, index=False)
    with pytest.raises(compute.ComputeError, match="duplicate"):
        compute.load_isic_scores(path, HASH, repo_root=root)


# Ruling 2: thresholds ----------------------------------------------------------------------------------------

def _f12_input(threshold, tiles=()) -> dict:
    groups = {"MEL": {"n_cancers": 300, "n_missed": len(tiles), "tiles": list(tiles)}}
    return {"example": False, "title": "F12 test title", "population": "test", "dataset": "isic2019",
            "threshold": threshold, "groups": groups}


@pytest.mark.parametrize("threshold", [0.0, 0.5, 1.0, -math.inf])
def test_plan_f12_accepts_zero_to_one_inclusive_and_refer_everyone(threshold):
    assert plots.plan_f12(_f12_input(threshold)) is not None


@pytest.mark.parametrize("threshold", [1.5, -0.1, math.nan, math.inf])
def test_plan_f12_refuses_thresholds_outside_zero_to_one_and_refer_everyone(threshold):
    with pytest.raises(ValueError):
        plots.plan_f12(_f12_input(threshold))


# Ruling 1: the output check sits where the files are written --------------------------------------------------

def test_render_refuses_a_real_f12_plan_with_tiles_inside_the_repository():
    tile = {"dataset": "isic2019", "subtype": "MEL", "score": 0.01,
            "image": np.full((24, 32, 3), 128, dtype=np.uint8),
            "heat": np.linspace(0, 1, 24 * 32).reshape(24, 32)}
    plan = plots.plan_f12(_f12_input(0.05, tiles=[tile]))
    out = REPO / F12_OUT / "round8_render"
    try:
        with pytest.raises(ValueError, match="repository"):
            plots.render(plan, plots._draw_f12, out)
    finally:
        for suffix in (".pdf", ".png"):
            path = out.parent / (out.name + suffix)
            if path.exists():
                path.unlink()


def test_save_refuses_a_real_f12_plan_with_tiles_inside_the_repository_when_called_directly():
    """The check at the lowest point (style.save), reached without render, so it is tested on its own."""
    from triage.figures import style

    tile = {"dataset": "isic2019", "subtype": "MEL", "score": 0.01,
            "image": np.full((24, 32, 3), 128, dtype=np.uint8),
            "heat": np.linspace(0, 1, 24 * 32).reshape(24, 32)}
    plan = plots.plan_f12(_f12_input(0.05, tiles=[tile]))
    fig = plt.figure()  # save refuses the output before it touches the figure; the layout is not needed here
    out = REPO / F12_OUT / "round8_save"
    try:
        with pytest.raises(ValueError, match="repository"):
            style.save(fig, plan, out)
    finally:
        plt.close(fig)
        for suffix in (".pdf", ".png"):
            path = out.parent / (out.name + suffix)
            if path.exists():
                path.unlink()
