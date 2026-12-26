"""Tests for the quality gate (plan.md Task 11: T11.1 to T11.5, and the R11 cycle 0 findings H1 to L12).

All tests here use synthetic images only (no project image is read) and a stub feature extractor. T11.3 and T11.5
need real photos and are explicit skips with the reason; they are reported as pending, never as passed.
"""

from __future__ import annotations

import copy
import dataclasses
import functools
import hashlib
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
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
from triage.scoring.features import ImageDecodeError, decode_image, embed, make_stub_extractor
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
    validate_references,
)

PENDING_T11_3 = ("pending: the 100 photos are staged (configs/gate.yaml t11_3_photo_set), but the scope measure has no "
                 "fitted ISIC reference and decision 15 is open")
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


def huge_png_header(width: int, height: int, depth: int = 8, colour_type: int = 2) -> bytes:
    """A PNG whose IHDR claims width x height at the given bit depth. There is no pixel data after it."""
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, depth, colour_type, 0, 0, 0)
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

    gate = fitted_gate(n_reference=5)  # built first: building the gate itself resizes reference images
    monkeypatch.setattr(gate_mod, "to_work", no_resize)
    monkeypatch.setattr(Image.Image, "resize", no_resize)
    tracemalloc.start()
    try:
        for data in (huge_png_header(w, h), png_bytes(np.full((h, w, 3), 120, dtype=np.uint8))):
            assert check(data, gate) == GateResult(RETAKE, ("extreme_aspect",))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 64 * 2**20


# H2: every cut-off and reference statistic is finite -------------------------------------------------------------

@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("name", REQUIRED)
def test_H2_every_cutoff_must_be_finite_at_construction(name, bad):
    base = fitted_gate(n_reference=5)
    with pytest.raises(GateError, match="non-finite"):
        Gate(measures=base.measures, cutoffs={**base.cutoffs, name: bad}, max_pixels=base.max_pixels)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_H2_non_finite_cutoff_in_the_config_raises_at_load(tmp_path, bad):
    cfg = yaml.safe_load(GATE_PATH.read_text())
    cfg["references"]["isic2019_train"]["cutoffs"]["blur"]["value"] = bad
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
    # Threat model fix 1: the stored arrays are read-only, so a NaN written into one is refused by numpy and the
    # reference stays finite. (This test used to write into the array and expect a GateError at scoring.)
    with pytest.raises(ValueError):
        refs[1].mean[0] = np.nan
    assert np.all(np.isfinite(refs[1].mean))
    scope_measure(extractor, refs)


def test_M5_non_finite_group_after_construction_gives_retake_not_out_of_scope():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    measure = scope_measure(extractor, refs)
    # Threat model fix 1: a NaN cannot be written into the stored reference any more (read-only), so the measure
    # stays finite. The NaN and overflow routes that reach the scope rule are tested by
    # test_non_finite_extractor_feature_gives_retake_scope and test_distance_overflow_in_one_group_gives_retake_scope.
    with pytest.raises(ValueError):
        refs[1].mean[0] = np.nan
    img = Image.fromarray(textured(9))
    assert math.isfinite(measure.compute(img, to_work(img)))


@pytest.mark.parametrize("order", ["forward", "reversed"])
def test_M5_nan_group_changed_after_construction_gives_retake_in_either_order(order):
    # R11 cycle 1 finding 2: a NaN group changed after construction must give RETAKE whatever the group order.
    # On ac91424 (unguarded min) the forward order gave PASS and the reversed order gave RETAKE.
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    ordered = refs if order == "forward" else list(reversed(refs))
    measure = scope_measure(extractor, ordered)
    fitzpatrick = next(r for r in refs if r.name == "fitzpatrick17k_pool")
    # Threat model fix 1: the stored reference is read-only, so the NaN write is refused and the result is the same
    # in both orders (PASS, as the untouched reference says). The one-group NaN route is in
    # test_distance_overflow_in_one_group_gives_retake_scope.
    with pytest.raises(ValueError):
        fitzpatrick.mean[0] = np.nan
    permissive = {"short_side": 0.0, "blur": -1.0, "exposure_black": 1.0, "exposure_white": 1.0, "scope": 1e9}
    gate = Gate(measures=quality_measures() + (measure,), cutoffs=permissive, max_pixels=50_000_000)
    assert check(png_bytes(textured(9)), gate).status == PASS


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


# M8 and M9: regression tests (R11 cycle 1 finding 2). The guard code was already right at cycle 0; these keep it so.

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


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_fit_cutoffs_refuse_non_finite_reference_values(bad):
    measures = (Measure("lo", QUALITY, "low", lambda o, w: 0.0),)
    values = np.arange(100, dtype=float)
    values[5] = bad
    with pytest.raises(FitError, match="finite"):
        fit_cutoffs({"lo": values}, measures)


def test_fit_cutoffs_refuse_empty_reference_values():
    measures = (Measure("lo", QUALITY, "low", lambda o, w: 0.0),)
    with pytest.raises(FitError, match="finite"):
        fit_cutoffs({"lo": np.array([], dtype=float)}, measures)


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


# L12: regression test (R11 cycle 1 finding 2). The leakage guard was already right at cycle 0; this keeps it so.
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


# R11 cycle 1 finding 1: the cut-offs are frozen at construction ---------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _base_gate() -> Gate:
    return fitted_gate()


def _sharp_png() -> bytes:
    return png_bytes(textured(4321))


def _blurred_png() -> bytes:
    return png_bytes(np.asarray(Image.fromarray(textured(4321)).filter(ImageFilter.GaussianBlur(radius=6))))


# The caller's dict is copied at construction (R11 cycle 1 finding 1). A value written into it that would tighten the
# gate (a huge blur cut-off, a negative exposure or scope cut-off, ...) has no effect: the sharp photo still passes.
# On f791d8a the same write changes the gate, so these cases fail there. A NaN blur cut-off is the same kind of case.

def _tightening_value(name: str) -> float:
    return 1e9 if name in ("short_side", "blur") else -1.0


@pytest.mark.parametrize("name", REQUIRED)
def test_R11_C1_tightening_value_written_to_the_callers_dict_has_no_effect(name):
    base = _base_gate()
    cut = dict(base.cutoffs)
    gate = Gate(measures=base.measures, cutoffs=cut, max_pixels=base.max_pixels)
    assert check(_sharp_png(), gate).status == PASS  # baseline, so the test cannot pass vacuously
    cut[name] = _tightening_value(name)
    assert check(_sharp_png(), gate).status == PASS


def test_R11_C1_nan_blur_cutoff_written_to_the_callers_dict_has_no_effect():
    base = _base_gate()
    cut = dict(base.cutoffs)
    gate = Gate(measures=base.measures, cutoffs=cut, max_pixels=base.max_pixels)
    cut["blur"] = float("nan")
    assert check(_blurred_png(), gate) == GateResult(RETAKE, ("blur",))
    assert check(_sharp_png(), gate).status == PASS


@pytest.mark.parametrize("name", REQUIRED)
def test_R11_C1_gate_cutoffs_cannot_be_assigned_through_the_gate(name):
    base = _base_gate()
    gate = Gate(measures=base.measures, cutoffs=dict(base.cutoffs), max_pixels=base.max_pixels)
    with pytest.raises(TypeError):
        gate.cutoffs[name] = float("nan")



@pytest.mark.parametrize("bad", ["nan", "permissive"])
@pytest.mark.parametrize("name", REQUIRED)
def test_R11_C1_nonfinite_cutoff_put_in_place_with_object_setattr_gives_retake(name, bad):
    base = _base_gate()
    gate = Gate(measures=base.measures, cutoffs=dict(base.cutoffs), max_pixels=base.max_pixels)
    value = float("nan") if bad == "nan" else (-math.inf if name in ("short_side", "blur") else math.inf)
    object.__setattr__(gate, "cutoffs", {**dict(gate.cutoffs), name: value})
    assert check(_sharp_png(), gate) == GateResult(RETAKE, (name,))


def test_R11_C1_zero_dim_array_cutoff_cannot_be_changed_in_place():
    base = _base_gate()
    arrays = {k: np.array(v) for k, v in base.cutoffs.items()}
    gate = Gate(measures=base.measures, cutoffs=arrays, max_pixels=base.max_pixels)
    arrays["blur"][...] = np.nan
    assert check(_blurred_png(), gate) == GateResult(RETAKE, ("blur",))


# R11 cycle 1 finding 3: MPO (phone JPEGs with an embedded second frame) is accepted; frame 0 decides ----------------

def _jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def _mpo(frames: list[Image.Image]) -> bytes:
    buf = io.BytesIO()
    frames[0].save(buf, format="MPO", save_all=True, append_images=frames[1:])
    return buf.getvalue()


def _corrupt_second_frame(data: bytes) -> bytes:
    """Rewrites the second JPEG's SOF0 height and width to 60000 x 60000. Its pixel data is then unreadable."""
    second_soi = data.index(b"\xff\xd8", 2)
    sof = data.index(b"\xff\xc0", second_soi)
    out = bytearray(data)
    struct.pack_into(">HH", out, sof + 5, 60000, 60000)
    return bytes(out)


def test_R11_C1_mpo_is_decided_on_frame_zero_only_in_both_directions():
    gate = _base_gate()
    sharp, blank = Image.fromarray(textured(61)), Image.new("RGB", (400, 300), (255, 255, 255))
    for first, second in ((sharp, blank), (blank, sharp)):
        assert check(_mpo([first, second]), gate) == check(_jpeg(first), gate)
        assert check(_jpeg(first), gate) != check(_jpeg(second), gate)  # the two frames really differ


def test_R11_C1_mpo_with_a_huge_or_corrupt_second_frame_gives_the_frame_zero_result():
    gate = _base_gate()
    first = Image.fromarray(textured(62))
    good = _mpo([first, Image.fromarray(textured(63))])
    bad = _corrupt_second_frame(good)
    with pytest.raises((OSError, Image.DecompressionBombError)):  # the second frame really is unreadable
        with Image.open(io.BytesIO(bad)) as im:
            im.seek(1)
            im.load()
    assert check(good, gate) == check(_jpeg(first), gate)
    assert check(bad, gate) == check(_jpeg(first), gate)


# R11 cycle 1 finding 4: the pixel cap before decode depends on bit depth (50 MP for 8-bit, 12.5 MP for wide) ---------

def test_R11_C1_16bit_header_over_12_5_mp_is_refused_before_decode(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("decode must not run for an oversized 16-bit image")

    monkeypatch.setattr(gate_mod, "decode_image", boom)
    monkeypatch.setattr(ImageFile.ImageFile, "load", boom)
    gate = _base_gate()
    # 4000 x 4000 = 16 MP: over 12.5 MP for 16-bit, under 50 MP for 8-bit
    assert check(huge_png_header(4000, 4000, depth=16, colour_type=0), gate) == GateResult(RETAKE, ("oversized",))


def test_R11_C1_8bit_header_of_the_same_size_is_not_refused_as_oversized():
    assert check(huge_png_header(4000, 4000), _base_gate()) == GateResult(RETAKE, ("unreadable",))


MEMORY_BOUND_MB = 1024  # peak above the pre-check RSS, for a 16-bit input just under the 12.5 MP cap
_MEMORY_CHILD = """
import json, sys
from triage.scoring.gate import Gate, Measure, SCOPE, check, quality_measures
def vm(field):
    for line in open("/proc/self/status"):
        if line.startswith(field + ":"):
            return int(line.split()[1])
path = sys.argv[1]
cut = {"short_side": 0.0, "blur": -1.0, "exposure_black": 1.0, "exposure_white": 1.0, "scope": 1.0}
gate = Gate(measures=tuple(quality_measures()) + (Measure("scope", SCOPE, "high", lambda o, w: 0.0),),
            cutoffs=cut, max_pixels=50_000_000)
data = open(path, "rb").read()
before = vm("VmRSS")
with open("/proc/self/clear_refs", "w") as fh:
    fh.write("5")  # reset the peak RSS counter (VmHWM) to the current RSS
res = check(data, gate)
peak = vm("VmHWM")
print(json.dumps({"status": res.status, "reasons": list(res.reasons), "peak_over_before_mb": (peak - before) / 1024}))
"""


@pytest.mark.parametrize("side,noise,bound_mb", [(3500, True, MEMORY_BOUND_MB), (7000, False, 64)])
def test_R11_C1_16bit_peak_memory_is_bounded_by_the_wide_cap(tmp_path, side, noise, bound_mb):
    path = tmp_path / f"i16_{side}.png"
    if noise:  # 12.25 MP, just under the 12.5 MP cap: decoded, so the peak is measured
        arr = np.random.default_rng(5).integers(0, 65535, (side, side), dtype=np.uint16)
        Image.fromarray(arr).save(path, format="PNG")
    else:  # 49 MP: refused from the header, so the peak must stay at the process baseline
        Image.new("I;16", (side, side), 0).save(path, format="PNG")
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    out = subprocess.run([sys.executable, "-c", _MEMORY_CHILD, str(path)], capture_output=True, text=True,
                         env=env, timeout=900)
    assert out.returncode == 0, out.stderr[-2000:]
    report = json.loads(out.stdout.strip().splitlines()[-1])
    assert "internal_error" not in report["reasons"], report
    if noise:
        assert "oversized" not in report["reasons"], report
    else:
        assert report["reasons"] == ["oversized"], report
    assert report["peak_over_before_mb"] < bound_mb, report


# R11 cycle 2 fixes (safety-reviewer findings F1 to F3 on 9a0a437) ---------------------------------------------------

class _LyingFloat(float):
    """A float whose comparisons always say 'neither less nor greater'."""

    def __lt__(self, o):
        return False

    def __gt__(self, o):
        return False

    def __le__(self, o):
        return False

    def __ge__(self, o):
        return False


def _fresh_gate(base: Gate) -> Gate:
    # Copies the measures so that tests which change a Measure cannot touch the cached _base_gate().
    return Gate(
        measures=tuple(dataclasses.replace(m) for m in base.measures),
        cutoffs=dict(base.cutoffs),
        max_pixels=base.max_pixels,
    )


def test_R11_C2_F1_float_subclass_with_lying_comparisons_gives_retake():
    base = _base_gate()
    assert check(_sharp_png(), _fresh_gate(base)).status == PASS  # baseline
    gate = _fresh_gate(base)
    object.__setattr__(gate, "cutoffs", {**dict(gate.cutoffs), "short_side": _LyingFloat(1e6)})
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("short_side",))


def test_R11_C2_F2_emptied_measures_after_construction_give_internal_error():
    base = _base_gate()
    gate = _fresh_gate(base)
    assert check(_sharp_png(), gate).status == PASS  # baseline
    object.__setattr__(gate, "measures", ())
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("internal_error",))


def test_R11_C2_F2_blur_removed_after_construction_gives_internal_error():
    base = _base_gate()
    gate = _fresh_gate(base)
    object.__setattr__(gate, "measures", tuple(m for m in gate.measures if m.name != "blur"))
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("internal_error",))


def test_R11_C2_F2_measure_stage_changed_after_construction_gives_internal_error():
    base = _base_gate()
    gate = _fresh_gate(base)
    blur = next(m for m in gate.measures if m.name == "blur")
    object.__setattr__(blur, "stage", SCOPE)
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("internal_error",))


@pytest.mark.parametrize("bad", [-1, 0, True, 2.0])
def test_R11_C2_F2_max_pixels_is_revalidated_on_every_check(bad):
    base = _base_gate()
    gate = _fresh_gate(base)
    assert check(_sharp_png(), gate).status == PASS  # baseline
    object.__setattr__(gate, "max_pixels", bad)
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("internal_error",))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("fails", ["low", "high"])
def test_R11_C2_F3_fails_is_true_for_a_non_finite_cutoff(fails, bad):
    m = Measure("blur", QUALITY, fails, lambda o, w: 0.0)
    assert gate_mod._fails(m, 1.0, bad) is True


# R11 cycle 3 follow-ups, orchestrator ruling 2026-12-23 ----------------------------------------------------------
# Red tests (step 1, 2, 4) are written first. Regression tests (step 3, transparency, drift) pass on the current code
# and are labelled as such. Every test names the rule it holds.

_PERMISSIVE = {"short_side": 0.0, "blur": -1.0, "exposure_black": 2.0, "exposure_white": 2.0, "scope": 1e9}


def _permissive_gate() -> Gate:
    """Cut-offs that never refuse on quality or scope. The only refusals left are the header and decode rules."""
    measures = quality_measures() + (Measure("scope", SCOPE, "high", lambda o, w: 0.0),)
    return Gate(measures=measures, cutoffs=dict(_PERMISSIVE), max_pixels=50_000_000)


def _with_side(m: Measure, side: str) -> Measure:
    """A copy of the measure with its side changed after construction (only object.__setattr__ can do this)."""
    clone = copy.copy(m)
    object.__setattr__(clone, "fails", side)
    return clone


def _tampered_gate(name: str, side: str) -> Gate:
    gate = _fresh_gate(_base_gate())
    measures = tuple(_with_side(m, side) if m.name == name else m for m in gate.measures)
    object.__setattr__(gate, "measures", measures)
    return gate


# Route 4: the side of each measure is pinned and an unknown side fails --------------------------------------------

@pytest.mark.parametrize("side", ["high", "sideways", "", "HIGH"])
def test_fails_blur_side_changed_after_construction_is_retake_not_pass(side):
    # A blurred photo passes today when the blur side is tampered: the unknown side is compared as "high".
    gate = _tampered_gate("blur", side)
    assert check(_blurred_png(), gate) == GateResult(RETAKE, ("internal_error",))


@pytest.mark.parametrize("name,side", [("exposure_black", "low"), ("exposure_white", "low"), ("scope", "low"),
                                       ("short_side", "high")])
def test_fails_flipped_side_after_construction_is_retake_not_pass(name, side):
    gate = _tampered_gate(name, side)
    assert check(_sharp_png(), gate) == GateResult(RETAKE, ("internal_error",))


@pytest.mark.parametrize("name,side", [("blur", "high"), ("short_side", "high"), ("exposure_black", "low"),
                                       ("scope", "low")])
def test_fails_required_side_is_pinned_at_construction(name, side):
    base = _base_gate()
    measures = tuple(_with_side(m, side) if m.name == name else m for m in base.measures)
    with pytest.raises(GateError, match="side"):
        Gate(measures=measures, cutoffs=dict(base.cutoffs), max_pixels=base.max_pixels)


@pytest.mark.parametrize("value", [0.0, 1.0])
def test_fails_unknown_side_makes_the_measure_fail(value):
    m = Measure("blur", QUALITY, "low", lambda o, w: 0.0)
    object.__setattr__(m, "fails", "sideways")
    assert gate_mod._fails(m, value, 0.5) is True


def test_fails_pinned_sides_equal_the_sides_recorded_in_gate_yaml():
    cfg = yaml.safe_load(GATE_PATH.read_text())
    cut = cfg["references"]["isic2019_train"]["cutoffs"]
    # scope has no recorded cut-off until its ISIC reference is fitted; the four quality cut-offs are recorded
    assert set(cut) == {"short_side", "blur", "exposure_black", "exposure_white"}
    for name, entry in cut.items():
        assert entry["fails"] == gate_mod.REQUIRED_SIDES[name], name
    for m in quality_measures():
        assert m.fails == gate_mod.REQUIRED_SIDES[m.name], m.name


# Step 2: the scope precision matrix is symmetric and positive semi-definite ----------------------------------------

def _asymmetric_precision() -> np.ndarray:
    p = np.eye(8)
    p[0, 1] = 0.5  # p[1, 0] stays 0
    return p


def _indefinite_precision() -> np.ndarray:
    p = np.eye(8)
    p[0, 1] = p[1, 0] = 2.0  # eigenvalues 1 +- 2 include -1
    return p


@pytest.mark.parametrize("make", [_asymmetric_precision, _indefinite_precision])
def test_scope_reference_refuses_a_precision_that_is_not_symmetric_psd(make):
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), make(), "a" * 64)


def test_scope_reference_refuses_bad_shapes():
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), np.eye(7), "a" * 64)
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), np.ones((8, 9)), "a" * 64)


def test_validate_references_refuses_a_precision_changed_after_construction():
    extractor = make_stub_extractor()
    refs = _scope_refs(extractor)
    bad = copy.copy(refs[0])
    p = bad.precision.copy()
    p[0, 1] += 1e-3 * float(np.abs(p).max())  # asymmetric by 1e-3 relative, the rest unchanged
    object.__setattr__(bad, "precision", p)
    with pytest.raises(GateError):
        validate_references([bad, refs[1]], extractor.pipeline_hash)


def test_scope_reference_accepts_round_off_asymmetry():  # regression: inverses are only nearly symmetric
    p = np.eye(8)
    p[0, 1] = 0.5
    p[1, 0] = 0.5 + 1e-14
    ScopeReference("isic2019_train", np.zeros(8), p, "a" * 64)


def test_fitted_ill_conditioned_reference_is_still_accepted():  # regression: n just above d, near-collinear columns
    rng = np.random.default_rng(11)
    d = 30
    x = rng.normal(size=(d + 1, d))
    x[:, 1] = x[:, 0] + 1e-9 * rng.normal(size=d + 1)
    ref = fit_scope_reference("isic2019_train", x, "a" * 64)
    assert ref.precision.shape == (d, d)


# Step 3: the gate and the decoder agree on each boundary (regression) ----------------------------------------------

_DECODER_PHRASES = {"over the limit": "oversized", "extreme aspect": "extreme_aspect", "is not allowed": "unsupported_format"}


def _yaml_max_pixels() -> int:
    return int(yaml.safe_load(GATE_PATH.read_text())["limits"]["max_pixels"])


def _decoder_reason(data: bytes) -> str | None:
    try:
        decode_image(data)
    except ImageDecodeError as exc:
        for phrase, key in _DECODER_PHRASES.items():
            if phrase in str(exc):
                return key
    return None


def _gate_reason(data: bytes) -> str | None:
    reason = gate_mod._refuse_before_decode(data, _yaml_max_pixels())
    return reason if reason in _DECODER_PHRASES.values() else None


def _real_format(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(textured(9, h=60, w=60)).save(buf, format=fmt)
    return buf.getvalue()


DRIFT_CASES = {
    # name: (bytes, the reason both must give)
    "8bit_at_50MP": (huge_png_header(5000, 10000, 8, 2), None),
    "8bit_over_50MP": (huge_png_header(5000, 10001, 8, 2), "oversized"),
    "8bit_LA_over_50MP": (huge_png_header(5000, 10001, 8, 4), "oversized"),
    "8bit_LA_at_20MP": (huge_png_header(4000, 5000, 8, 4), None),  # eight-bit mode: the full cap, not the quarter
    "8bit_just_over_50MP": (huge_png_header(19, 2631579, 8, 2), "oversized"),  # 50,000,001 px, the first over the cap
    "16bit_grey_at_12.5MP": (huge_png_header(2500, 5000, 16, 0), None),
    "16bit_grey_over_12.5MP": (huge_png_header(2500, 5001, 16, 0), "oversized"),
    "8bit_aspect_8_to_1": (huge_png_header(100, 800, 8, 2), None),
    "8bit_aspect_over_8_to_1": (huge_png_header(100, 801, 8, 2), "extreme_aspect"),
    "16bit_rgb_aspect_over_8_to_1": (huge_png_header(100, 801, 16, 2), "extreme_aspect"),
    "bmp": (_real_format("BMP"), "unsupported_format"),
    "gif": (_real_format("GIF"), "unsupported_format"),
    "tiff": (_real_format("TIFF"), "unsupported_format"),
}


@pytest.mark.parametrize("case", sorted(DRIFT_CASES))
def test_gate_and_decoder_agree_on_every_header_boundary(case):
    data, expected = DRIFT_CASES[case]
    assert _gate_reason(data) == expected, case
    assert _decoder_reason(data) == expected, case


# Transparency (regression, R11 cycle 3 route 3): only fully opaque alpha or an unused transparent palette entry passes

def _rgba(alpha: np.ndarray) -> bytes:
    arr = np.dstack([textured(77, h=120, w=160), alpha.astype(np.uint8)])
    buf = io.BytesIO()
    Image.fromarray(arr, "RGBA").save(buf, format="PNG")
    return buf.getvalue()


def test_transparency_fully_transparent_rgba_is_retake():
    result = check(_rgba(np.zeros((120, 160), dtype=np.uint8)), _permissive_gate())
    assert result == GateResult(RETAKE, ("unreadable",))


def test_transparency_partly_transparent_rgba_is_retake():
    alpha = np.full((120, 160), 255, dtype=np.uint8)
    alpha[:60] = 0
    assert check(_rgba(alpha), _permissive_gate()) == GateResult(RETAKE, ("unreadable",))


def test_transparency_fully_opaque_rgba_still_passes():
    result = check(_rgba(np.full((120, 160), 255, dtype=np.uint8)), _permissive_gate())
    assert result.status == PASS, result


def test_transparency_partly_transparent_grey_alpha_is_retake():
    arr = np.dstack([textured(78, h=120, w=160)[..., 0], np.full((120, 160), 128, dtype=np.uint8)])
    buf = io.BytesIO()
    Image.fromarray(arr, "LA").save(buf, format="PNG")
    assert check(buf.getvalue(), _permissive_gate()) == GateResult(RETAKE, ("unreadable",))


def test_transparency_colour_key_on_rgb_is_retake():  # added after mutant 21 (colour-key refusal removed) survived
    buf = io.BytesIO()
    Image.fromarray(textured(79, h=120, w=160)).save(buf, format="PNG", transparency=(1, 2, 3))
    assert check(buf.getvalue(), _permissive_gate()) == GateResult(RETAKE, ("unreadable",))


def _palette_png(idx: np.ndarray) -> bytes:
    img = Image.fromarray(idx.astype(np.uint8), mode="P")
    img.putpalette([0, 0, 0, 120, 120, 120, 130, 130, 130, 140, 140, 140] + [0] * (768 - 12))
    buf = io.BytesIO()
    img.save(buf, format="PNG", transparency=0)
    return buf.getvalue()


def test_transparency_palette_entry_used_by_pixels_is_retake():
    idx = np.random.default_rng(3).integers(0, 4, (120, 160))  # index 0 (transparent) is used
    assert check(_palette_png(idx), _permissive_gate()) == GateResult(RETAKE, ("unreadable",))


def test_transparency_unused_transparent_palette_entry_still_passes():
    idx = np.random.default_rng(3).integers(1, 4, (120, 160))  # index 0 is never used
    assert check(_palette_png(idx), _permissive_gate()).status == PASS


# T11.3 record (step 4): the card and the photo-set record ----------------------------------------------------------

CARD = REPO_ROOT / "registry" / "data_cards" / "openimages_nonskin.md"
PHOTO_ROW = re.compile(r"^\| ([0-9a-f]{16}) \| ([0-9a-f]{64}) \| CC BY 2\.0 \|", re.MULTILINE)


def test_T11_3_photo_card_lists_100_cc_by_photos_with_checksums():
    text = CARD.read_text()
    rows = PHOTO_ROW.findall(text)
    assert len(rows) == 100
    assert len({r[0] for r in rows}) == 100
    assert len({r[1] for r in rows}) == 100
    assert "https://creativecommons.org/licenses/by/2.0/" in text
    assert "not patient data" in text.lower()


def test_T11_3_photo_set_is_recorded_in_gate_yaml_without_any_cutoff():
    cfg = yaml.safe_load(GATE_PATH.read_text())
    rec = cfg["t11_3_photo_set"]
    assert rec["card"] == "registry/data_cards/openimages_nonskin.md"
    assert rec["n"] == 100
    assert rec["licence"] == "CC BY 2.0"
    assert re.fullmatch(r"[0-9a-f]{64}", rec["manifest_sha256"])
    assert cfg["status"] == "not_ready"


def test_fitted_precision_is_exactly_symmetric():  # the fit symmetrises its inverse (regression for the new check)
    rng = np.random.default_rng(12)
    x = rng.normal(size=(40, 12))
    ref = fit_scope_reference("isic2019_train", x, "a" * 64)
    assert np.array_equal(ref.precision, ref.precision.T)


# Strict positive definiteness (coordinator correction 2026-12-23): an all-zero or singular precision is refused, because
# a zero precision gives distance 0 for every photo and so passes everything. Rule: largest eigenvalue > 0 and
# smallest > 1e-12 x largest.

def test_scope_reference_refuses_an_all_zero_precision():
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), np.zeros((8, 8)), "a" * 64)


def test_scope_reference_refuses_a_singular_precision_with_one_zero_direction():
    p = np.eye(8)
    p[7, 7] = 0.0
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), p, "a" * 64)


@pytest.mark.parametrize("smallest,accepted", [(1e-13, False), (1e-11, True)])
def test_scope_reference_eigenvalue_floor_is_relative_1e_minus_12(smallest, accepted):
    p = np.eye(8)
    p[7, 7] = smallest
    if accepted:
        ScopeReference("isic2019_train", np.zeros(8), p, "a" * 64)
    else:
        with pytest.raises(GateError):
            ScopeReference("isic2019_train", np.zeros(8), p, "a" * 64)


def test_scope_reference_accepts_a_tiny_scaled_positive_definite_precision():
    ScopeReference("isic2019_train", np.zeros(8), np.eye(8) * 1e-6, "a" * 64)


def test_load_scope_reference_refuses_a_singular_precision_on_disk(tmp_path):
    path = tmp_path / "zero_ref.npz"
    np.savez(path, mean=np.zeros(8), precision=np.zeros((8, 8)), name=np.array("isic2019_train"),
             pipeline_hash=np.array("a" * 64))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(GateError):
        load_scope_reference(path, sha, "a" * 64)


def test_fit_scope_reference_refuses_constant_features_with_a_zero_covariance():
    with pytest.raises(GateError):
        fit_scope_reference("isic2019_train", np.zeros((20, 5)), "a" * 64)


# Added after mutant 3 (removing the side-type check in _validate) survived: a required measure with a bad side is
# already refused by the pinned-side check, so only a custom measure can reach the unknown-side check.

@pytest.mark.parametrize("side", ["sideways", "", "HIGH"])
def test_custom_measure_with_unknown_side_is_refused_at_construction(side):
    extra = _with_side(Measure("extra", QUALITY, "high", lambda o, w: 0.0), side)
    base = _base_gate()
    with pytest.raises(GateError, match="side"):
        Gate(measures=tuple(base.measures) + (extra,), cutoffs={**dict(base.cutoffs), "extra": 0.0},
             max_pixels=base.max_pixels)


# Threat-model follow-ups (decision 2026-12-23-19; review of d319b65). Red tests first. In scope: honest coding mistakes
# (arrays changed after hand-over, wrong types, failures inside the eigenvalue step). Out of scope: deliberate
# rewriting of the running program.

def test_scope_reference_keeps_its_own_copy_of_the_callers_arrays():  # fix 1
    mean, prec = np.zeros(8), np.eye(8)
    ref = ScopeReference("isic2019_train", mean, prec, "a" * 64)
    mean[0] = 5.0
    prec[1, 1] = 9.0
    assert ref.mean[0] == 0.0
    assert ref.precision[1, 1] == 1.0


def test_scope_reference_arrays_are_read_only():  # fix 1
    ref = ScopeReference("isic2019_train", np.zeros(8), np.eye(8), "a" * 64)
    with pytest.raises(ValueError):
        ref.mean[0] = 1.0
    with pytest.raises(ValueError):
        ref.precision[0, 0] = 2.0


@pytest.mark.parametrize("make", [
    lambda: np.zeros(8, dtype=complex),
    lambda: np.zeros(8, dtype=bool),
    lambda: np.array([0.0] * 8, dtype=object),
])
def test_scope_reference_refuses_complex_boolean_and_object_mean(make):  # fix 2
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", make(), np.eye(8), "a" * 64)


@pytest.mark.parametrize("make", [
    lambda: np.eye(8, dtype=complex),
    lambda: np.eye(8, dtype=bool),
    lambda: np.eye(8).astype(object),
])
def test_scope_reference_refuses_complex_boolean_and_object_precision(make):  # fix 2
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), make(), "a" * 64)


@pytest.mark.parametrize("exc", [np.linalg.LinAlgError("no convergence"), FloatingPointError("overflow")])
def test_eigenvalue_step_failure_raises_gate_error(monkeypatch, exc):  # fix 3
    def boom(*args, **kwargs):
        raise exc

    monkeypatch.setattr(gate_mod.np.linalg, "eigvalsh", boom)
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), np.eye(8), "a" * 64)


def test_overflowing_precision_raises_gate_error():  # fix 3
    with pytest.raises(GateError):
        ScopeReference("isic2019_train", np.zeros(8), np.full((8, 8), 1e308), "a" * 64)


@pytest.mark.parametrize("drop", list(REQUIRED))
def test_all_five_measures_with_one_cutoff_missing_is_refused_at_construction(drop):  # fix 4, regression
    base = _base_gate()
    cut = {k: v for k, v in base.cutoffs.items() if k != drop}
    with pytest.raises(GateError):
        Gate(measures=tuple(base.measures), cutoffs=cut, max_pixels=base.max_pixels)


# Scope value routes (coordinator review of 2a3657a). Honest routes only: a new extractor built with dataclasses.replace
# (same spec, so the same pipeline_hash) and a valid reference with a finite but very large mean. No object.__setattr__.

def _fill_extractor(value: float):
    import torch
    from torch import nn

    class _Fill(nn.Module):
        def forward(self, batch):
            return torch.full((batch.shape[0], 8), value, dtype=torch.float32)

    return dataclasses.replace(make_stub_extractor(), net=_Fill())


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
@pytest.mark.parametrize("cut", [1e9, 0.0])  # permissive and strict: the non-finite check runs before the cut-off
def test_non_finite_extractor_feature_gives_retake_scope(value, cut):
    refs = _scope_refs(make_stub_extractor())
    measure = scope_measure(_fill_extractor(value), refs)
    gate = Gate(measures=quality_measures() + (measure,), cutoffs={**_PERMISSIVE, "scope": cut},
                max_pixels=50_000_000)
    assert check(png_bytes(textured(9)), gate) == GateResult(RETAKE, ("scope",))


@pytest.mark.parametrize("order", ["forward", "reversed"])
@pytest.mark.parametrize("cut", [1e9, 0.0])
def test_distance_overflow_in_one_group_gives_retake_scope(order, cut):
    stub = make_stub_extractor()
    isic, _fitz = _scope_refs(stub)
    far = ScopeReference("fitzpatrick17k_pool", np.full(8, 1e200), np.eye(8), stub.pipeline_hash)
    refs = [isic, far] if order == "forward" else [far, isic]
    measure = scope_measure(stub, refs)
    img = Image.fromarray(textured(9))
    with np.errstate(over="ignore", invalid="ignore"):
        assert not math.isfinite(measure.compute(img, to_work(img)))
    gate = Gate(measures=quality_measures() + (measure,), cutoffs={**_PERMISSIVE, "scope": cut},
                max_pixels=50_000_000)
    assert check(png_bytes(textured(9)), gate) == GateResult(RETAKE, ("scope",))
