"""Tests for the quality gate (plan.md Task 11: T11.1 to T11.5, and the R11 cycle 0 findings H1 to L12).

All tests here use synthetic images only (no project image is read) and a stub feature extractor. T11.3 and T11.5
need real photos and are explicit skips with the reason; they are reported as pending, never as passed.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import re
import struct
import subprocess
import tarfile
import tracemalloc
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from PIL import Image, ImageFile, ImageFilter

import triage.scoring.gate as gate_mod
from triage.config import REPO_ROOT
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
    GateError,
    GateNotReady,
    GateResult,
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
REQUIRED = ("short_side", "blur", "exposure_black", "exposure_white", "scope")


def png_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def textured(seed: int, h: int = 300, w: int = 400, sigma: float = 40.0) -> np.ndarray:
    """Fine random texture, sharp everywhere. Values stay away from pure black and white."""
    rng = np.random.default_rng(seed)
    return np.clip(128 + rng.normal(0.0, sigma, (h, w, 3)), 1, 254).astype(np.uint8)


def _scope_refs(extractor):
    rng = np.random.default_rng(3)
    ref_a = [Image.fromarray(textured(50 + i)) for i in range(40)]
    ref_b = [Image.fromarray(np.clip(rng.normal(60, 5, (300, 400, 3)), 0, 255).astype(np.uint8)) for _ in range(40)]
    refs = []
    for name, imgs in (("isic2019_train", ref_a), ("fitzpatrick17k_pool", ref_b)):
        feats = embed(extractor, imgs).astype(np.float64)
        refs.append(fit_scope_reference(name, feats, extractor.pipeline_hash))
    return refs


def fitted_gate(n_reference: int = 200, max_pixels: int = 50_000_000) -> Gate:
    """All five required measures; cut-offs fitted by the gate's own fit function on a synthetic reference set."""
    extractor = make_stub_extractor()
    measures = quality_measures() + (scope_measure(extractor, _scope_refs(extractor)),)
    imgs = [Image.fromarray(textured(1000 + i)) for i in range(n_reference)]
    values: dict[str, list[float]] = {m.name: [] for m in measures}
    for img in imgs:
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


def head_commit() -> str:
    out = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return out.stdout.strip()


# T11.1 -----------------------------------------------------------------------------------------------------------

def test_T11_1_unreadable_or_tiny_inputs_give_retake_without_raising():
    gate = fitted_gate()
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
    gate = fitted_gate()
    result = check(png_bytes(textured(8, h=20, w=20)), gate)
    assert result.status == RETAKE
    assert "short_side" in result.reasons


# T11.2 -----------------------------------------------------------------------------------------------------------

def test_T11_2_heavily_blurred_lesion_is_retake_and_sharp_one_passes():
    gate = fitted_gate()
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
    gate = fitted_gate(n_reference=5)
    for w, h in ((100_000, 100_000), (10_000, 10_000)):
        result = check(huge_png_header(w, h), gate)
        assert result == GateResult(RETAKE, ("oversized",)), (w, h)


def test_T11_4_pixel_cap_is_applied_to_the_header_size():
    gate = fitted_gate(n_reference=5, max_pixels=1_000_000)
    result = check(huge_png_header(2000, 2000), gate)  # 4 MP header, cap 1 MP
    assert result == GateResult(RETAKE, ("oversized",))


# T11.5 (pending) -------------------------------------------------------------------------------------------------

@pytest.mark.skip(reason=PENDING_T11_5)
def test_T11_5_clinical_photos_pass_real():  # pragma: no cover - needs the clinical reference
    raise AssertionError("pending")


# H1: extreme shapes are refused before any resize ----------------------------------------------------------------

@pytest.mark.parametrize("w,h", [(1, 50_000), (50_000, 1)])
def test_H1_extreme_aspect_is_refused_before_any_resize(monkeypatch, w, h):
    def no_resize(*args, **kwargs):
        raise AssertionError("a resize ran for an extreme aspect ratio")

    monkeypatch.setattr(gate_mod, "to_work", no_resize)
    monkeypatch.setattr(Image.Image, "resize", no_resize)
    gate = fitted_gate(n_reference=5)
    tracemalloc.start()
    try:
        for data in (huge_png_header(w, h), png_bytes(np.full((h, w, 3), 120, dtype=np.uint8))):
            assert check(data, gate) == GateResult(RETAKE, ("extreme_aspect",))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 64 * 2**20


def test_H1_work_size_budget_refuses_before_any_resize(monkeypatch):
    def no_resize(*args, **kwargs):
        raise AssertionError("a resize ran for an image over the work budget")

    monkeypatch.setattr(gate_mod, "WORK_MAX_PIXELS", 1000)
    monkeypatch.setattr(gate_mod, "to_work", no_resize)
    gate = fitted_gate(n_reference=5)
    assert check(png_bytes(textured(41, h=300, w=400)), gate) == GateResult(RETAKE, ("oversized",))


# H2: every cut-off and reference statistic is finite -------------------------------------------------------------

@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("name", REQUIRED)
def test_H2_every_cutoff_must_be_finite_at_construction(name, bad):
    base = fitted_gate(n_reference=5)
    with pytest.raises(GateError, match="non-finite"):
        Gate(measures=base.measures, cutoffs={**base.cutoffs, name: bad}, max_pixels=base.max_pixels)


@pytest.mark.parametrize("bad", [".nan", ".inf", "-.inf"])
def test_H2_non_finite_cutoff_in_the_config_raises_at_load(tmp_path, bad):
    cfg = yaml.safe_load(GATE_PATH.read_text())
    cfg["references"]["isic2019_train"]["cutoffs"]["blur"]["value"] = float(bad)
    path = tmp_path / "gate.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(GateError, match="non-finite"):
        load_gate(path)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_H2_non_finite_scope_statistics_raise_at_construction(bad):
    extractor = make_stub_extractor()
    ref = _scope_refs(extractor)[0]
    with pytest.raises(GateError, match="non-finite"):
        ScopeReference(ref.name, np.full_like(ref.mean, bad), ref.precision, ref.pipeline_hash)
    with pytest.raises(GateError, match="non-finite"):
        ScopeReference(ref.name, ref.mean, np.full_like(ref.precision, bad), ref.pipeline_hash)


def test_H2_non_finite_scope_statistics_raise_when_loaded(tmp_path):
    extractor = make_stub_extractor()
    ref = _scope_refs(extractor)[0]
    path = tmp_path / "bad.npz"
    np.savez(path, mean=np.full_like(ref.mean, np.nan), precision=ref.precision,
             name=np.array(ref.name), pipeline_hash=np.array(ref.pipeline_hash))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(GateError, match="non-finite"):
        load_scope_reference(path, sha, extractor.pipeline_hash)


# M3: a gate has every required measure, scope included -------------------------------------------------------------

@pytest.mark.parametrize("drop", REQUIRED)
def test_M3_a_gate_missing_any_required_measure_raises(drop):
    base = fitted_gate(n_reference=5)
    measures = tuple(m for m in base.measures if m.name != drop)
    with pytest.raises(GateError, match="missing required measures"):
        Gate(measures=measures, cutoffs=base.cutoffs, max_pixels=base.max_pixels)


def test_M3_a_gate_without_measures_raises_and_a_required_name_needs_its_stage():
    with pytest.raises(GateError):
        Gate(measures=(), cutoffs={}, max_pixels=10)
    base = fitted_gate(n_reference=5)
    wrong_stage = tuple(
        dataclasses.replace(m, stage=QUALITY) if m.name == "scope" else m for m in base.measures
    )
    with pytest.raises(GateError):
        Gate(measures=wrong_stage, cutoffs=base.cutoffs, max_pixels=base.max_pixels)


# M4: an exception inside a measure is a RETAKE, and the outer guard catches anything else -----------------------

def _raising(o, w):
    raise ValueError("boom")


def test_M4_exception_inside_a_quality_measure_gives_retake():
    base = fitted_gate(n_reference=5)
    measures = tuple(dataclasses.replace(m, compute=_raising) if m.name == "blur" else m for m in base.measures)
    gate = Gate(measures=measures, cutoffs=base.cutoffs, max_pixels=base.max_pixels)
    assert check(png_bytes(textured(3)), gate) == GateResult(RETAKE, ("blur",))


def test_M4_exception_inside_the_scope_measure_gives_retake():
    base = fitted_gate(n_reference=5)
    measures = tuple(dataclasses.replace(m, compute=_raising) if m.name == "scope" else m for m in base.measures)
    gate = Gate(measures=measures, cutoffs=base.cutoffs, max_pixels=base.max_pixels)
    img = png_bytes(textured(1000))  # sharp, so the quality measures pass and the scope measure runs
    assert check(img, gate) == GateResult(RETAKE, ("scope",))


def test_M4_outer_guard_turns_any_internal_exception_into_retake(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("internal")

    monkeypatch.setattr(gate_mod, "to_work", broken)
    assert check(png_bytes(textured(3)), fitted_gate(n_reference=5)) == GateResult(RETAKE, ("internal_error",))


def test_non_finite_measure_value_is_a_failure():
    base = fitted_gate(n_reference=5)
    measures = tuple(
        dataclasses.replace(m, compute=lambda o, w: float("nan")) if m.name == "blur" else m for m in base.measures
    )
    gate = Gate(measures=measures, cutoffs=base.cutoffs, max_pixels=base.max_pixels)
    assert check(png_bytes(textured(3)), gate) == GateResult(RETAKE, ("blur",))


def test_a_new_measure_is_one_more_entry():
    always = Measure("always_fail", QUALITY, "high", lambda o, w: 1.0)
    base = fitted_gate(n_reference=5)
    gate = Gate(measures=base.measures + (always,), cutoffs={**base.cutoffs, "always_fail": 0.5},
                max_pixels=base.max_pixels)
    result = check(png_bytes(textured(5)), gate)
    assert result.status == RETAKE
    assert result.reasons == ("always_fail",)


def test_gate_rejects_a_measure_without_a_cutoff():
    with pytest.raises(GateError):
        Gate(measures=quality_measures(), cutoffs={"blur": 1.0}, max_pixels=10)


# M5 and M6: the reference set is validated as a whole, from a closed allowlist -----------------------------------

def test_M5_nan_reference_group_raises_and_is_caught_even_after_construction():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    with pytest.raises(GateError, match="non-finite"):
        ScopeReference("fitzpatrick17k_pool", np.full(8, np.nan), refs[1].precision, extractor.pipeline_hash)
    refs[1].mean[0] = np.nan  # the arrays are mutable after construction; scoring must still refuse
    with pytest.raises(GateError, match="non-finite"):
        scope_measure(extractor, refs)


def test_M5_result_does_not_depend_on_the_order_of_the_groups():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    forward = scope_measure(extractor, refs)
    backward = scope_measure(extractor, list(reversed(refs)))
    img = Image.fromarray(textured(78))
    assert forward.compute(img, to_work(img)) == backward.compute(img, to_work(img))


@pytest.mark.parametrize("name", ["milk10k", "ddi", "isic2019_test", "fitzpatrick17k", ""])
def test_M6_unknown_or_target_group_names_raise(name):
    with pytest.raises(GateError, match="not an allowed reference group"):
        ScopeReference(name, np.zeros(8), np.eye(8), "a" * 64)


def test_M6_duplicate_group_names_raise():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    copy = ScopeReference(refs[0].name, refs[0].mean, refs[0].precision, extractor.pipeline_hash)
    with pytest.raises(GateError, match="duplicate reference groups"):
        scope_measure(extractor, [refs[0], copy, refs[1]])


def test_M6_unknown_group_in_the_config_raises_at_load(tmp_path):
    cfg = yaml.safe_load(GATE_PATH.read_text())
    cfg["references"]["milk10k"] = {"status": "fitted", "cutoffs": None}
    path = tmp_path / "gate.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(GateError, match="not an allowed reference group"):
        load_gate(path)


# L7: NaN features are refused by the scope fit ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_L7_scope_fit_refuses_non_finite_features(bad):
    feats = np.random.default_rng(0).normal(size=(50, 8))
    feats[7, 3] = bad
    with pytest.raises(FitError, match="non-finite"):
        fit_scope_reference("isic2019_train", feats, "a" * 64)


# M8 and M9: the mutants that survived review -----------------------------------------------------------------------

def test_M9_blur_is_measured_on_the_512_working_copy_not_the_original():
    blur = {m.name: m for m in quality_measures()}["blur"]
    sharp = Image.fromarray(textured(21, h=300, w=400))
    flat_working_copy = Image.fromarray(np.full((512, 512, 3), 100, dtype=np.uint8))
    assert blur.compute(sharp, flat_working_copy) == pytest.approx(0.0, abs=1e-9)


# L10: image-format allowlist ---------------------------------------------------------------------------------------

def test_L10_only_jpeg_and_png_pass_the_format_check():
    arr = textured(31, h=64, w=80)
    bmp, gif, jpg = io.BytesIO(), io.BytesIO(), io.BytesIO()
    Image.fromarray(arr).save(bmp, format="BMP")
    Image.fromarray(arr).save(gif, format="GIF")
    Image.fromarray(arr).save(jpg, format="JPEG")
    gate = fitted_gate(n_reference=5)
    for data in (bmp.getvalue(), gif.getvalue()):
        assert check(data, gate) == GateResult(RETAKE, ("unsupported_format",))
    assert "unsupported_format" not in check(jpg.getvalue(), gate).reasons


# T11.4 header tests for the new refusal reasons ---------------------------------------------------------------------

def test_L10_format_and_aspect_refusals_happen_before_decode(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("decode must not run for a refused image")

    monkeypatch.setattr(gate_mod, "decode_image", boom)
    gate = fitted_gate(n_reference=5)
    assert check(huge_png_header(1, 50_000), gate) == GateResult(RETAKE, ("extreme_aspect",))


# Scope -----------------------------------------------------------------------------------------------------------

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
    assert result == GateResult(OUT_OF_SCOPE, ("scope",))


def test_scope_reference_pipeline_hash_must_match_the_extractor():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    wrong = [ScopeReference(r.name, r.mean, r.precision, "0" * 64) for r in refs]
    with pytest.raises(GateError):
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
    with pytest.raises(GateError):
        load_scope_reference(path, sha, "1" * 64)


# Measures and cut-offs --------------------------------------------------------------------------------------------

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


def test_fit_cutoffs_reject_one_percent_each_way():
    values = np.arange(10_000, dtype=float)
    measures = (Measure("lo", QUALITY, "low", lambda o, w: 0.0), Measure("hi", QUALITY, "high", lambda o, w: 0.0))
    cuts = fit_cutoffs({"lo": values, "hi": values}, measures)
    assert reject_share(values, measures[0], cuts["lo"]) == pytest.approx(0.01, abs=2e-4)
    assert reject_share(values, measures[1], cuts["hi"]) == pytest.approx(0.01, abs=2e-4)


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
    """A tar shaped like the ISIC release: a zip of images plus csv sidecars. Train ids: A, B, C, F (garbage bytes),
    G (a _downsampled copy), H (a PNG cut short: header readable, pixels not). Calib D and test E must never be read."""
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
        cut = png_bytes(textured(17, h=64, w=80))
        zf.writestr("ISIC_2019_Training_Input/ISIC_H.jpg", cut[: len(cut) // 2])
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
            ("ISIC_G", "train"), ("ISIC_H", "train"), ("ISIC_D", "calib"), ("ISIC_E", "test")]
    _split_frame([(i, "isic2019", s) for i, s in rows]).to_csv(split, index=False)
    return tar_path, split, checksum


@pytest.fixture
def commit_env(monkeypatch):
    monkeypatch.setenv("TRIAGE_GIT_COMMIT", head_commit())


def test_fit_isic_reference_uses_train_rows_only_and_counts_everything(tmp_path, commit_env):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    out = fit_isic_reference(tar_path, split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))
    assert out["n_train_ids"] == 6
    assert out["n_measured"] == 4          # A, B, C, G
    assert out["n_failed"] == 2            # F (header unreadable), H (decode fails)
    assert out["failed"] == {"ISIC_F": "unreadable", "ISIC_H": "unreadable"}
    assert out["skipped_not_train"] == 2   # D and E are never decoded
    assert set(out["cutoffs"]) == {"short_side", "blur", "exposure_black", "exposure_white"}
    assert out["tar_sha256"] == hashlib.sha256(tar_path.read_bytes()).hexdigest()
    assert out["commit"] == head_commit()
    values = pd.read_csv(tmp_path / "values.csv")
    assert set(values["image_id"]) == {"ISIC_A", "ISIC_B", "ISIC_C", "ISIC_F", "ISIC_G", "ISIC_H"}
    assert json.loads(json.dumps(out))  # JSON-serialisable


def test_fit_isic_reference_refuses_a_tar_with_the_wrong_checksum(tmp_path, commit_env):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    checksum.write_text("0" * 64 + "  isic.tar\n")
    with pytest.raises(FitError):
        fit_isic_reference(tar_path, split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))


def test_L12_fit_path_leakage_guard_refuses_a_non_train_row_marked_train(tmp_path, commit_env):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    leaky = pd.concat([pd.read_csv(split, dtype=str, keep_default_na=False),
                       _split_frame([("MIL_1", "milk10k", "train")])])
    leaky_split = tmp_path / "split_leak.csv"
    leaky.to_csv(leaky_split, index=False)
    with pytest.raises(LeakageError):
        fit_isic_reference(tar_path, leaky_split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))


@pytest.mark.parametrize("bad", [None, "", "unknown", "ABCDEF", "1" * 40])
def test_L12_fit_refuses_an_unknown_or_malformed_commit(tmp_path, monkeypatch, bad):
    tar_path, split, checksum = _synthetic_isic_tar(tmp_path)
    if bad is None:
        monkeypatch.delenv("TRIAGE_GIT_COMMIT", raising=False)
    else:
        monkeypatch.setenv("TRIAGE_GIT_COMMIT", bad)
    with pytest.raises(FitError, match="commit"):
        fit_isic_reference(tar_path, split, checksum, tmp_path / "values.csv", local_tmp=str(tmp_path))


# The config -------------------------------------------------------------------------------------------------------

def test_gate_yaml_records_the_clinical_reference_as_unfitted():
    cfg = yaml.safe_load(GATE_PATH.read_text())
    refs = cfg["references"]
    assert refs["fitzpatrick17k_pool"]["status"] == "unfitted"
    assert refs["fitzpatrick17k_pool"]["reason"]


def test_L11_gate_yaml_cites_a_real_fit_commit_and_hashed_fit_outputs():
    cfg = yaml.safe_load(GATE_PATH.read_text())
    fit = cfg["references"]["isic2019_train"]["fit_inputs"]
    assert re.fullmatch(r"[0-9a-f]{40}", fit["commit"])
    subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{fit['commit']}^{{commit}}"], check=True)
    for key in ("values_csv_sha256", "fit_json_sha256"):
        assert re.fullmatch(r"[0-9a-f]{64}", fit[key]), key


def test_load_gate_refuses_while_a_reference_is_unfitted():
    with pytest.raises(GateNotReady):
        load_gate()
