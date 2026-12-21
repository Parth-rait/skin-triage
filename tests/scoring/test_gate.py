"""Tests for the quality gate (plan.md Task 11: T11.1 to T11.5).

All tests here use synthetic images only (no project image is read) and a stub feature extractor. T11.3 and T11.5
need real photos and are explicit skips with the reason; they are reported as pending, never as passed.
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import tarfile
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from PIL import Image, ImageFilter, ImageFile

import triage.scoring.gate as gate_mod
from triage.data.splits import LeakageError
from triage.scoring.features import embed, make_stub_extractor
from triage.scoring.gate import (
    GATE_PATH,
    OUT_OF_SCOPE,
    PASS,
    QUALITY,
    RETAKE,
    SCOPE,
    FitError,
    Gate,
    GateNotReady,
    Measure,
    ScopeReference,
    check,
    fit_cutoffs,
    fit_isic_reference,
    fit_scope_reference,
    load_gate,
    load_scope_reference,
    mahalanobis,
    quality_measures,
    reject_share,
    rows_for_fit,
    save_scope_reference,
    scope_measure,
    to_work,
)

PENDING_T11_3 = "pending: photo source not approved (T11.3 needs 100 everyday non-skin photos; see the Task 11 report)"
PENDING_T11_5 = "pending: clinical reference group has no images (Fitzpatrick17k pool; see configs/gate.yaml)"


def png_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def textured(seed: int, h: int = 300, w: int = 400, sigma: float = 40.0) -> np.ndarray:
    """Fine random texture, sharp everywhere. Values stay away from pure black and white."""
    rng = np.random.default_rng(seed)
    return np.clip(128 + rng.normal(0.0, sigma, (h, w, 3)), 1, 254).astype(np.uint8)


def fitted_quality_gate(n_reference: int = 200, max_pixels: int = 50_000_000) -> Gate:
    """Cut-offs fitted by the gate's own fit function on a synthetic reference set (no hand-typed numbers)."""
    measures = quality_measures()
    refs = [Image.fromarray(textured(1000 + i)) for i in range(n_reference)]
    values: dict[str, list[float]] = {m.name: [] for m in measures}
    for img in refs:
        for m in measures:
            values[m.name].append(m.compute(img, to_work(img)))
    arrays = {k: np.asarray(v) for k, v in values.items()}
    return Gate(measures=measures, cutoffs=fit_cutoffs(arrays, measures), max_pixels=max_pixels)


def huge_png_header(width: int, height: int) -> bytes:
    """A PNG whose IHDR claims width x height. There is no pixel data after it."""
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    iend = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND"))
    return sig + chunk + iend


# T11.1 -----------------------------------------------------------------------------------------------------------

def test_T11_1_unreadable_or_tiny_inputs_give_retake_without_raising():
    gate = fitted_quality_gate()
    good = png_bytes(textured(7))
    cases = {
        "corrupt": b"this is not an image at all",
        "empty": b"",
        "truncated": good[: len(good) // 3],
        "tiny_20x20": png_bytes(textured(8, h=20, w=20)),
    }
    for name, data in cases.items():
        result = check(data, gate)  # must not raise
        assert result.status == RETAKE, name
        assert result.reasons, name


def test_T11_1_tiny_image_is_retake_for_its_size():
    gate = fitted_quality_gate()
    result = check(png_bytes(textured(8, h=20, w=20)), gate)
    assert result.status == RETAKE
    assert "short_side" in result.reasons


# T11.2 -----------------------------------------------------------------------------------------------------------

def test_T11_2_heavily_blurred_lesion_is_retake_and_sharp_one_passes():
    gate = fitted_quality_gate()
    sharp = Image.fromarray(textured(4321))
    blurred = sharp.filter(ImageFilter.GaussianBlur(radius=6))
    sharp_result = check(png_bytes(np.asarray(sharp)), gate)
    blurred_result = check(png_bytes(np.asarray(blurred)), gate)
    assert sharp_result.status == PASS, sharp_result
    assert blurred_result.status == RETAKE
    assert blurred_result.reasons == ("blur",)


# T11.3 (pending) -------------------------------------------------------------------------------------------------

@pytest.mark.skip(reason=PENDING_T11_3)
def test_T11_3_everyday_non_skin_photos_are_out_of_scope():  # pragma: no cover - needs approved photos
    raise AssertionError("pending")


# T11.4 -----------------------------------------------------------------------------------------------------------

def test_T11_4_oversized_header_is_refused_before_decode(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("decode must not run for an oversized image")

    monkeypatch.setattr(gate_mod, "decode_image", boom)
    monkeypatch.setattr(ImageFile.ImageFile, "load", boom)
    gate = fitted_quality_gate(n_reference=5)
    for w, h in ((100_000, 100_000), (10_000, 10_000)):
        result = check(huge_png_header(w, h), gate)
        assert result == gate_mod.GateResult(RETAKE, ("oversized",)), (w, h)


def test_T11_4_pixel_cap_is_applied_to_the_header_size():
    gate = fitted_quality_gate(n_reference=5, max_pixels=1_000_000)
    result = check(huge_png_header(2000, 2000), gate)  # 4 MP header, cap 1 MP
    assert result == gate_mod.GateResult(RETAKE, ("oversized",))


# T11.5 (pending) -------------------------------------------------------------------------------------------------

@pytest.mark.skip(reason=PENDING_T11_5)
def test_T11_5_clinical_photos_pass_real():  # pragma: no cover - needs the clinical reference
    raise AssertionError("pending")


# Measures --------------------------------------------------------------------------------------------------------

def test_laplacian_of_constant_image_is_zero_and_exposure_shares_are_exact():
    measures = {m.name: m for m in quality_measures()}
    flat = Image.fromarray(np.full((64, 64, 3), 100, dtype=np.uint8))
    assert measures["blur"].compute(flat, to_work(flat)) == pytest.approx(0.0, abs=1e-9)
    black = Image.fromarray(np.zeros((64, 64, 3), dtype=np.uint8))
    white = Image.fromarray(np.full((64, 64, 3), 255, dtype=np.uint8))
    assert measures["exposure_black"].compute(black, to_work(black)) == 1.0
    assert measures["exposure_white"].compute(black, to_work(black)) == 0.0
    assert measures["exposure_white"].compute(white, to_work(white)) == 1.0
    half = np.zeros((64, 64, 3), dtype=np.uint8)
    half[:, 32:] = 255
    half_img = Image.fromarray(half)
    assert measures["exposure_black"].compute(half_img, to_work(half_img)) == pytest.approx(0.5)
    assert measures["exposure_white"].compute(half_img, to_work(half_img)) == pytest.approx(0.5)


def test_short_side_is_the_original_short_side():
    measures = {m.name: m for m in quality_measures()}
    img = Image.fromarray(textured(1, h=120, w=300))
    assert measures["short_side"].compute(img, to_work(img)) == 120.0


def test_to_work_sets_short_side_to_512():
    img = Image.fromarray(textured(2, h=300, w=450))
    assert min(to_work(img).size) == 512


def test_non_finite_measure_value_is_a_failure():
    nan_measure = Measure("nan_check", QUALITY, "low", lambda o, w: float("nan"))
    gate = Gate(measures=(nan_measure,), cutoffs={"nan_check": -1.0}, max_pixels=50_000_000)
    result = check(png_bytes(textured(3)), gate)
    assert result == gate_mod.GateResult(RETAKE, ("nan_check",))


def test_a_new_measure_is_one_more_entry():
    always = Measure("always_fail", QUALITY, "high", lambda o, w: 1.0)
    base = fitted_quality_gate(n_reference=5)
    gate = Gate(measures=base.measures + (always,), cutoffs={**base.cutoffs, "always_fail": 0.5},
                max_pixels=base.max_pixels)
    result = check(png_bytes(textured(5)), gate)
    assert result.status == RETAKE
    assert result.reasons == ("always_fail",)


def test_gate_rejects_a_measure_without_a_cutoff():
    with pytest.raises(gate_mod.GateError):
        Gate(measures=quality_measures(), cutoffs={"blur": 1.0}, max_pixels=10)


# Cut-offs --------------------------------------------------------------------------------------------------------

def test_fit_cutoffs_reject_one_percent_each_way():
    values = np.arange(10_000, dtype=float)
    measures = (Measure("lo", QUALITY, "low", lambda o, w: 0.0), Measure("hi", QUALITY, "high", lambda o, w: 0.0))
    cuts = fit_cutoffs({"lo": values, "hi": values}, measures)
    assert reject_share(values, measures[0], cuts["lo"]) == pytest.approx(0.01, abs=2e-4)
    assert reject_share(values, measures[1], cuts["hi"]) == pytest.approx(0.01, abs=2e-4)


# Scope -----------------------------------------------------------------------------------------------------------

def _scope_refs(extractor):
    rng = np.random.default_rng(3)
    ref_a = [Image.fromarray(textured(50 + i)) for i in range(40)]
    ref_b = [Image.fromarray(np.clip(rng.normal(60, 5, (300, 400, 3)), 0, 255).astype(np.uint8)) for _ in range(40)]
    refs = []
    for name, imgs in (("isic2019_train", ref_a), ("fitzpatrick17k_pool", ref_b)):
        feats = embed(extractor, imgs).astype(np.float64)
        refs.append(fit_scope_reference(name, feats, extractor.pipeline_hash))
    return refs


def test_scope_refuses_to_run_on_the_dermoscopy_reference_alone():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    with pytest.raises(GateNotReady):
        scope_measure(extractor, [refs[0]])


def test_scope_distance_is_to_the_nearer_group():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    measure = scope_measure(extractor, refs)
    img = Image.fromarray(textured(77))
    x = embed(extractor, [img])[0].astype(np.float64)
    expected = min(mahalanobis(x, r) for r in refs)
    assert measure.compute(img, to_work(img)) == pytest.approx(expected)
    assert measure.stage == SCOPE


def test_scope_out_of_scope_when_distance_exceeds_cutoff():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    permissive = {"short_side": 0.0, "blur": -1.0, "exposure_black": 1.0, "exposure_white": 1.0, "scope": -1.0}
    gate = Gate(measures=quality_measures() + (scope_measure(extractor, refs),), cutoffs=permissive,
                max_pixels=50_000_000)
    result = check(png_bytes(textured(9)), gate)
    assert result == gate_mod.GateResult(OUT_OF_SCOPE, ("scope",))


def test_scope_reference_pipeline_hash_must_match_the_extractor():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    wrong = [ScopeReference(r.name, r.mean, r.precision, "0" * 64) for r in refs]
    with pytest.raises(gate_mod.GateError):
        scope_measure(extractor, wrong)


def test_scope_artifact_checks_sha256_and_pipeline_hash(tmp_path):
    extractor = make_stub_extractor()
    ref = _scope_refs(extractor)[0]
    path = tmp_path / "ref.npz"
    sha = save_scope_reference(ref, path)
    loaded = load_scope_reference(path, sha, extractor.pipeline_hash)
    assert np.allclose(loaded.mean, ref.mean) and np.allclose(loaded.precision, ref.precision)
    with pytest.raises(FitError):
        load_scope_reference(path, "0" * 64, extractor.pipeline_hash)
    with pytest.raises(gate_mod.GateError):
        load_scope_reference(path, sha, "1" * 64)


# Leakage and the fit ---------------------------------------------------------------------------------------------

def _split_frame(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"dataset": ds, "image_id": iid, "lesion_id": iid, "patient_id": "", "group": iid, "cluster_id": iid,
          "split": sp} for iid, ds, sp in rows]
    )


def test_fit_rows_raise_leakage_for_calib_test_or_other_dataset():
    split = _split_frame([("ISIC_1", "isic2019", "train"), ("ISIC_2", "isic2019", "calib"),
                          ("ISIC_3", "isic2019", "test"), ("ISIC_4", "milk10k", "train")])
    assert list(rows_for_fit(split, ["ISIC_1"])["image_id"]) == ["ISIC_1"]
    with pytest.raises(LeakageError):
        rows_for_fit(split, ["ISIC_1", "ISIC_2"])
    with pytest.raises(LeakageError):
        rows_for_fit(split, ["ISIC_3"])
    with pytest.raises(LeakageError):
        rows_for_fit(split, ["ISIC_4"])


def test_fit_rows_raise_for_an_id_missing_from_the_split():
    split = _split_frame([("ISIC_1", "isic2019", "train")])
    with pytest.raises(FitError):
        rows_for_fit(split, ["ISIC_9"])


def _synthetic_isic_tar(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A tar shaped like the ISIC release: a zip of images plus csv sidecars. Ids: train A, B, C, F (corrupt),
    G (a _downsampled copy); calib D and test E must never be read."""
    members = {
        "ISIC_A": textured(11, h=64, w=80), "ISIC_B": textured(12, h=64, w=80), "ISIC_C": textured(13, h=64, w=80),
        "ISIC_D": textured(14, h=64, w=80), "ISIC_E": textured(15, h=64, w=80), "ISIC_G": textured(16, h=64, w=80),
    }
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        for iid, arr in members.items():
            name = f"{iid}_downsampled.jpg" if iid == "ISIC_G" else f"{iid}.jpg"
            zf.writestr(f"ISIC_2019_Training_Input/{name}", png_bytes(arr))
        zf.writestr("ISIC_2019_Training_Input/ISIC_F.jpg", b"garbage, not an image")
    zip_bytes = zbuf.getvalue()
    csv_bytes = b"image,MEL\nISIC_A,0\n"
    tar_path = tmp_path / "isic.tar"
    with tarfile.open(tar_path, "w") as tar:
        for name, data in (("isic2019/ISIC_2019_Training_Input.zip", zip_bytes),
                           ("isic2019/ISIC_2019_Training_GroundTruth.csv", csv_bytes)):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(tar_path.read_bytes()).hexdigest()
    checksum = tmp_path / "isic.tar.sha256"
    checksum.write_text(f"{sha}  isic.tar\n")
    split = tmp_path / "split.csv"
    rows = [("ISIC_A", "train"), ("ISIC_B", "train"), ("ISIC_C", "train"), ("ISIC_F", "train"),
            ("ISIC_G", "train"), ("ISIC_D", "calib"), ("ISIC_E", "test")]
    _split_frame([(i, "isic2019", s) for i, s in rows]).to_csv(split, index=False)
    return tar_path, split, checksum


def test_fit_isic_reference_uses_train_rows_only_and_counts_everything(tmp_path):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    out = fit_isic_reference(tar_path, split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))
    assert out["n_train_ids"] == 5
    assert out["n_measured"] == 4          # A, B, C, G
    assert out["n_failed"] == 1            # F, corrupt
    assert out["failed"] == {"ISIC_F": "unreadable"}
    assert out["skipped_not_train"] == 2   # D and E are never decoded
    assert set(out["cutoffs"]) == {"short_side", "blur", "exposure_black", "exposure_white"}
    assert out["tar_sha256"] == hashlib.sha256(tar_path.read_bytes()).hexdigest()
    values = pd.read_csv(tmp_path / "values.csv")
    assert set(values["image_id"]) == {"ISIC_A", "ISIC_B", "ISIC_C", "ISIC_F", "ISIC_G"}
    assert json.loads(json.dumps(out))  # JSON-serialisable


def test_fit_isic_reference_refuses_a_tar_with_the_wrong_checksum(tmp_path):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    checksum.write_text("0" * 64 + "  isic.tar\n")
    with pytest.raises(FitError):
        fit_isic_reference(tar_path, split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))


# The config -------------------------------------------------------------------------------------------------------

def test_gate_yaml_records_the_clinical_reference_as_unfitted():
    cfg = yaml.safe_load(GATE_PATH.read_text())
    refs = cfg["references"]
    assert refs["fitzpatrick17k_pool"]["status"] == "unfitted"
    assert refs["fitzpatrick17k_pool"]["reason"]


def test_load_gate_refuses_while_a_reference_is_unfitted():
    with pytest.raises(GateNotReady):
        load_gate()
