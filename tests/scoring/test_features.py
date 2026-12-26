"""Tests for feature extraction (plan.md Task 10: T10.1 to T10.5), with the review-10 rulings.

Which tests use what:
- STUB tests (run in `make test`): a tiny deterministic stub model (make_stub_extractor) on synthetic images.
  They cover T10.1 to T10.5, the dataset rule, the tar checksum gate, resume refusal, the hash, the config,
  the decode rules, and the numerics and guard tests.
- Test-only dataset names (synthetic_stem, synthetic_basename) are accepted only with allow_test_datasets=True.
  The production names (isic2019, milk10k, padufes20) need the registered checksum file, found under the
  checksum directory. Tests write their own checksum files into a temporary directory.
- REAL-WEIGHTS tests (`@pytest.mark.real`): the official DINOv2 ViT-B/14 and timm EfficientNet-B3 weights,
  on synthetic images, on CPU. They check output width 1,536 and determinism. They need
  TRIAGE_WEIGHTS_ROOT and TRIAGE_SOURCE_ROOT and are skipped (with the reason) when those are unset.
- PANDERM tests: the architecture and the weight-check logic, from the pinned PanDerm checkout
  (TRIAGE_SOURCE_ROOT). No PanDerm checkpoint is needed or used. The checkpoint is a human step.
No project image (ISIC, MILK10k, PAD-UFES-20, Fitzpatrick, DDI) is read by any test.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import math
import os
import struct
import subprocess
import sys
import tarfile
import time
import tomllib
import tracemalloc
import types
import warnings
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import re
import socket
import pytest
import torch
from PIL import Image, ImageFile, ImageOps
from pydantic import ValidationError

import triage
from triage.config import REPO_ROOT
from triage.data.download import recorded_sha256
from triage.scoring import features as F
from triage.scoring.crop import centre_crop
from triage.scoring.features import (
    FeatureError,
    ImageDecodeError,
    ModelSpec,
    ResumeMismatch,
    decode_image,
    embed,
    extract,
    load_models,
    make_stub_extractor,
    pipeline_hash,
)

SRC_DIR = Path(triage.__file__).resolve().parents[1]
WEIGHTS_ROOT = os.environ.get("TRIAGE_WEIGHTS_ROOT")
SOURCE_ROOT = os.environ.get("TRIAGE_SOURCE_ROOT")
TEST_DATASETS = ("synthetic_stem", "synthetic_basename")
PRODUCTION_DATASETS = ("isic2019", "milk10k", "padufes20")


def _png(seed: int, size=(40, 30)) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def _jpg(seed: int, size=(40, 30)) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def _zip(members: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members:
            zf.writestr(name, data)
    return buf.getvalue()


def _tar(path: Path, members: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w", format=tarfile.GNU_FORMAT) as tar:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def _dataset_tar(directory: Path, *, extra: list[tuple[str, bytes]] = ()) -> Path:
    """A dataset-shaped tar: one ISIC-like zip, a PAD-like outer zip with a nested zip, a corrupt image."""
    inner = _zip([("PAT_1.png", _png(10)), ("PAT_2.png", _png(11)), ("notes.txt", b"sidecar")])
    outer = _zip([("pad/inner.zip", inner)])
    images = _zip(
        [
            ("ISIC_0000001.jpg", _jpg(1)),
            ("ISIC_0000002_downsampled.jpg", _jpg(2)),
            ("ISIC_0000003.jpg", b"not a jpeg at all"),
            ("ATTRIBUTION.txt", b"attribution"),
        ]
    )
    members = [
        ("isic2019/images.zip", images),
        ("padufes20/outer.zip", outer),
        ("isic2019/metadata.csv", b"isic_id\nISIC_0000001\n"),
    ]
    members.extend(extra)
    return _tar(directory / "dataset.tar", members)


def _checksums(tar: Path, directory: Path | None = None) -> Path:
    """Write a checksum file for every dataset name used in tests, all matching this tar's sha256."""
    directory = directory or tar.parent / "checksums"
    directory.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(tar.read_bytes()).hexdigest()
    for name in TEST_DATASETS + PRODUCTION_DATASETS:
        (directory / f"{name}.tar.sha256").write_text(f"{sha}  {tar.name}\n", encoding="utf-8")
    return directory


def _extract(model, tar: Path, out: Path, *, dataset: str = "synthetic_stem", checksum_dir=None, **kwargs):
    """Run extract with the checksum gate satisfied by a test checksum directory."""
    directory = Path(checksum_dir) if checksum_dir is not None else _checksums(tar)
    return extract(
        model, tar, out, dataset=dataset, checksum_dir=directory, allow_test_datasets=True, **kwargs
    )


def _read_out(path: Path):
    table = pq.read_table(path).to_pydict()
    ids = table["image_id"]
    feats = np.array([[table[f"f{i}"][r] for i in range(8)] for r in range(len(ids))], dtype=np.float32)
    return ids, table["pipeline_hash"], feats


def _failures(out: Path) -> list[dict]:
    sidecar = out.with_name(f"{out.stem}.failures.jsonl")
    return [json.loads(line) for line in sidecar.read_text(encoding="utf-8").splitlines() if line]


class _CountingPreprocess:
    """Wraps a preprocess function and counts how many images were read and transformed."""

    def __init__(self, inner):
        self.inner = inner
        self.calls = 0

    def __call__(self, image):
        self.calls += 1
        return self.inner(image)


# ---------- T10.1: same image, same features (stub) ----------

def test_t10_1_same_image_same_features_twice():
    extractor = make_stub_extractor()
    img = decode_image(_png(3, size=(64, 48)))
    first = embed(extractor, [img])
    second = embed(extractor, [img])
    assert np.max(np.abs(first - second)) <= 1e-5
    again = embed(make_stub_extractor(), [img])
    assert np.max(np.abs(first - again)) <= 1e-5


# ---------- T10.2: batch order does not matter (stub) ----------

def test_t10_2_batch_order_does_not_matter():
    extractor = make_stub_extractor()
    imgs = [decode_image(_png(s, size=(50, 40 + s))) for s in range(4)]
    forward = embed(extractor, imgs)
    reverse = embed(extractor, imgs[::-1])[::-1]
    alone = np.vstack([embed(extractor, [im]) for im in imgs])
    assert np.max(np.abs(forward - reverse)) <= 1e-4
    assert np.max(np.abs(forward - alone)) <= 1e-4


def test_t10_2_extract_is_independent_of_member_order(tmp_path):
    members = [("ds/a.zip", _zip([(f"ISIC_{i:07d}.jpg", _jpg(i)) for i in range(7)]))]
    fwd = _tar(tmp_path / "fwd.tar", members)
    rev = _tar(tmp_path / "rev.tar", [("ds/a.zip", _zip([(f"ISIC_{i:07d}.jpg", _jpg(i)) for i in reversed(range(7))]))])
    a = _extract(make_stub_extractor(), fwd, tmp_path / "a" / "f.parquet", batch_size=3, chunk_images=2)
    b = _extract(make_stub_extractor(), rev, tmp_path / "b" / "f.parquet", batch_size=5, chunk_images=3)
    ids_a, _, fa = _read_out(a)
    ids_b, _, fb = _read_out(b)
    by_id_a = dict(zip(ids_a, fa))
    by_id_b = dict(zip(ids_b, fb))
    assert set(by_id_a) == set(by_id_b) and len(by_id_a) == 7
    for key in by_id_a:
        assert np.max(np.abs(by_id_a[key] - by_id_b[key])) <= 1e-4


# ---------- T10.3: one row per image, or a logged failure ----------

def test_t10_3_one_row_per_image_or_logged_failure(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "out" / "all.parquet", chunk_images=2)
    ids, hashes, _ = _read_out(out)
    failures = _failures(out)
    expected_inputs = {"ISIC_0000001", "ISIC_0000002", "ISIC_0000003", "PAT_1", "PAT_2"}
    assert len(ids) == len(set(ids)), "duplicate rows"
    assert set(ids) | {f["image_id"] for f in failures} == expected_inputs
    assert set(ids).isdisjoint({f["image_id"] for f in failures})
    assert [f["image_id"] for f in failures] == ["ISIC_0000003"]
    assert failures[0]["error"], "failure must carry the error type"
    assert set(hashes) == {make_stub_extractor().pipeline_hash}


def test_t10_3_duplicate_image_ids_raise(tmp_path):
    tar = _tar(
        tmp_path / "dup.tar",
        [("a/images.zip", _zip([("ISIC_0000001.jpg", _jpg(1))])), ("b/images.zip", _zip([("ISIC_0000001.jpg", _jpg(2))]))],
    )
    with pytest.raises(FeatureError, match="duplicate"):
        _extract(make_stub_extractor(), tar, tmp_path / "dup_out" / "x.parquet")


def test_t10_3_model_bug_raises_instead_of_becoming_failures(tmp_path):
    tar = _tar(tmp_path / "bug.tar", [("a/images.zip", _zip([("ISIC_0000001.jpg", _jpg(1))]))])
    extractor = make_stub_extractor()

    def broken(_image):
        raise RuntimeError("transform bug")

    extractor.preprocess = broken
    with pytest.raises(RuntimeError, match="transform bug"):
        _extract(extractor, tar, tmp_path / "bug_out" / "x.parquet")


def test_t10_3_all_inputs_failing_stops_and_leaves_the_failures_file(tmp_path):
    """Re-review 7fa4fc0 R2: the failures file is written before the stop, so every failure is still on record."""
    tar = _tar(tmp_path / "corrupt.tar", [("a/images.zip", _zip([("ISIC_0000009.jpg", b"not an image")]))])
    out = tmp_path / "corrupt_out" / "x.parquet"
    with pytest.raises(FeatureError, match="every one"):
        _extract(make_stub_extractor(), tar, out)
    assert not out.exists(), "no output table is written when the run stops"
    assert [f["image_id"] for f in _failures(out)] == ["ISIC_0000009"]


# ---------- review 10, re-review of 7fa4fc0: R1 (DECODE_RULE JPEG sentence), R2 (1% stop), R3 (damaged eXIf) ----------

def test_r1_jpeg_rule_covers_a_header_that_claims_more_rows():
    assert "claims more rows" in F.DECODE_RULE


def test_r3_png_with_a_damaged_exif_chunk_is_refused():
    base = _png_chunks(_png_of(Image.new("RGB", (8, 8), (9, 9, 9))))
    damaged = base[:-1] + [[b"eXIf", b"\x00damaged orientation data"]] + base[-1:]
    with pytest.raises(ImageDecodeError):
        decode_image(_png_join(damaged))


def _many_images_tar(tmp_path, good: int, bad: int) -> Path:
    members = [(f"ISIC_{i:07d}.jpg", _jpg(i)) for i in range(good)]
    members += [(f"ISIC_{good + i:07d}.jpg", b"not an image") for i in range(bad)]
    return _tar(tmp_path / f"many_{good}_{bad}.tar", [("a/images.zip", _zip(members))])


def test_r2_one_failure_in_a_small_run_still_completes(tmp_path):
    tar = _many_images_tar(tmp_path, good=9, bad=1)  # 10% failing, but one failure is under the floor of five
    out = _extract(make_stub_extractor(), tar, tmp_path / "one" / "x.parquet")
    ids, _, _ = _read_out(out)
    assert len(ids) == 9 and [f["image_id"] for f in _failures(out)] == ["ISIC_0000009"]


def test_r2_four_failures_below_the_floor_still_complete(tmp_path):
    tar = _many_images_tar(tmp_path, good=96, bad=4)  # 4% failing, above 1%, but under the floor of five failures
    out = _extract(make_stub_extractor(), tar, tmp_path / "floor" / "x.parquet")
    ids, _, _ = _read_out(out)
    assert len(ids) == 96 and len(_failures(out)) == 4


def test_r2_more_than_one_percent_and_five_failures_stops_after_the_failures_file(tmp_path):
    tar = _many_images_tar(tmp_path, good=194, bad=6)  # 6 of 200 is 3%
    out = tmp_path / "stop" / "x.parquet"
    with pytest.raises(FeatureError, match="1%") as err:
        _extract(make_stub_extractor(), tar, out)
    assert "6 of 200" in str(err.value) and "ImageDecodeError" in str(err.value)
    assert len(_failures(out)) == 6, "the failures file is written before the stop"
    assert not out.exists(), "no output table is written when the run stops"


def test_r2_exactly_one_percent_still_completes(tmp_path):
    # 5 of 500 is exactly 1% and reaches the rate test (5 is the floor); not more than 1%, so it completes
    tar = _many_images_tar(tmp_path, good=495, bad=5)
    out = _extract(make_stub_extractor(), tar, tmp_path / "edge" / "x.parquet")
    assert len(_failures(out)) == 5


def test_r2_just_over_one_percent_stops(tmp_path):
    tar = _many_images_tar(tmp_path, good=395, bad=5)  # 5 of 400 is 1.25%
    with pytest.raises(FeatureError, match="1%"):
        _extract(make_stub_extractor(), tar, tmp_path / "over" / "x.parquet")


# M4: lock file. A stale lock (dead process, or a job no longer in the queue) is taken over; a live one blocks.


# ---------- ruling 1: the image-id rule comes from a required dataset name ----------

def test_dataset_has_no_default():
    assert inspect.signature(extract).parameters["dataset"].default is inspect.Parameter.empty


def test_production_rules_are_stem_for_isic_and_milk_and_basename_for_pad():
    assert F.DATASET_ID_RULES == {"isic2019": "stem", "milk10k": "stem", "padufes20": "basename"}


def test_unknown_dataset_raises_before_any_image_is_read(tmp_path):
    tar = _dataset_tar(tmp_path)
    counter = _CountingPreprocess(make_stub_extractor().preprocess)
    extractor = make_stub_extractor()
    extractor.preprocess = counter
    with pytest.raises(FeatureError, match="unknown dataset"):
        _extract(extractor, tar, tmp_path / "u" / "x.parquet", dataset="fitzpatrick17k")
    assert counter.calls == 0


def test_test_dataset_names_need_the_test_flag(tmp_path):
    tar = _dataset_tar(tmp_path)
    with pytest.raises(FeatureError, match="unknown dataset"):
        extract(make_stub_extractor(), tar, tmp_path / "t" / "x.parquet", dataset="synthetic_stem",
                checksum_dir=_checksums(tar))


def test_stem_rule_maps_downsampled_copy_to_its_base_id(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "s" / "x.parquet", dataset="synthetic_stem")
    ids, _, _ = _read_out(out)
    assert "ISIC_0000002" in ids and "ISIC_0000002_downsampled" not in ids


def test_basename_rule_keeps_the_suffix_for_pad_style_ids(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "b" / "x.parquet", dataset="synthetic_basename")
    ids, _, _ = _read_out(out)
    assert "PAT_1.png" in ids and "PAT_2.png" in ids


def test_dataset_is_recorded_in_the_manifest(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "m" / "x.parquet", dataset="synthetic_basename")
    manifest = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))
    assert manifest["dataset"] == "synthetic_basename"
    assert manifest["id_rule"] == "basename"


# ---------- ruling 3: the tar must match the registered checksum before any image is read ----------

def test_tar_checksum_match_passes(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "ok" / "x.parquet")
    assert out.exists()


def test_tar_checksum_mismatch_stops_before_any_image_is_read(tmp_path):
    tar = _dataset_tar(tmp_path)
    cdir = _checksums(tar)
    (cdir / "synthetic_stem.tar.sha256").write_text("0" * 64 + "  dataset.tar\n", encoding="utf-8")
    counter = _CountingPreprocess(make_stub_extractor().preprocess)
    extractor = make_stub_extractor()
    extractor.preprocess = counter
    out = tmp_path / "mm" / "x.parquet"
    with pytest.raises(FeatureError, match="checksum"):
        _extract(extractor, tar, out, checksum_dir=cdir)
    assert counter.calls == 0
    assert not out.exists()


def test_missing_checksum_file_stops_before_any_image_is_read(tmp_path):
    tar = _dataset_tar(tmp_path)
    empty = tmp_path / "empty_checksums"
    empty.mkdir()
    counter = _CountingPreprocess(make_stub_extractor().preprocess)
    extractor = make_stub_extractor()
    extractor.preprocess = counter
    out = tmp_path / "missing" / "x.parquet"
    with pytest.raises(FeatureError, match="no registered checksum"):
        _extract(extractor, tar, out, checksum_dir=empty)
    assert counter.calls == 0
    assert not out.exists()


def test_repository_has_registered_checksums_for_the_production_datasets():
    for name in PRODUCTION_DATASETS:
        assert recorded_sha256(name) is not None, name


# ---------- T10.4: a killed job resumes without duplicates ----------

_CHILD = (
    "import sys\n"
    "from triage.scoring.features import extract, make_stub_extractor\n"
    "extract(make_stub_extractor(crop_frac=float(sys.argv[3])), sys.argv[1], sys.argv[2], "
    "dataset=sys.argv[4], checksum_dir=sys.argv[5], allow_test_datasets=True, batch_size=2, chunk_images=2)\n"
)


def _kill_partway(tar: Path, out: Path, crop_frac: float = 0.8, dataset: str = "synthetic_stem") -> None:
    """Start extract in a child process and SIGKILL it once two parts are on disk."""
    env = dict(os.environ, PYTHONPATH=str(SRC_DIR))
    members = [("big/images.zip", _zip([(f"IMG_{i:05d}.png", _png(i, size=(96, 96))) for i in range(400)]))]
    big = _tar(tar, members)
    checksum_dir = _checksums(big)
    parts = F.work_dir_for(out)
    err_path = out.parent / "child.err"
    err_path.parent.mkdir(parents=True, exist_ok=True)
    with open(err_path, "w") as err:
        proc = subprocess.Popen(
            [sys.executable, "-c", _CHILD, str(big), str(out), str(crop_frac), dataset, str(checksum_dir)],
            env=env, stderr=err,
        )
    deadline = time.time() + 240
    try:
        while time.time() < deadline:
            if len(list(parts.glob("part-*.parquet"))) >= 2:
                break
            if proc.poll() is not None:
                raise AssertionError(
                    f"child exited (code {proc.returncode}) before it could be killed. "
                    f"child stderr tail: {err_path.read_text()[-1500:]}"
                )
            time.sleep(0.02)
        else:
            raise AssertionError("no parts appeared within the time limit")
        assert proc.poll() is None, "child exited before the kill"
        proc.kill()
    finally:
        proc.wait(timeout=60)
    assert proc.returncode != 0


def test_t10_4_killed_job_resumes_without_duplicates(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "killed" / "big.parquet"
    _kill_partway(big, out)
    assert not out.exists(), "a killed run must not leave a final output"
    resumed = _extract(make_stub_extractor(), big, out, batch_size=4, chunk_images=2)
    ids, _, feats = _read_out(resumed)
    assert len(ids) == len(set(ids)) == 400
    ref = _extract(make_stub_extractor(), big, tmp_path / "ref" / "big.parquet", batch_size=4, chunk_images=2)
    ref_ids, _, ref_feats = _read_out(ref)
    assert ids == ref_ids
    assert np.max(np.abs(feats - ref_feats)) <= 1e-5


def test_t10_4_resume_refuses_changed_crop(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "crop" / "big.parquet"
    _kill_partway(big, out, crop_frac=0.8)
    with pytest.raises(ResumeMismatch):
        _extract(make_stub_extractor(crop_frac=0.5), big, out, chunk_images=2)


def test_t10_4_resume_refuses_changed_tar(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "tar" / "big.parquet"
    _kill_partway(big, out)
    _tar(big, [("big/images.zip", _zip([("IMG_00000.png", _png(999))]))])
    with pytest.raises(ResumeMismatch):
        _extract(make_stub_extractor(), big, out, chunk_images=2)


def test_resume_refuses_changed_dataset(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "ds" / "big.parquet"
    _kill_partway(big, out, dataset="synthetic_stem")
    with pytest.raises(ResumeMismatch, match="dataset"):
        _extract(make_stub_extractor(), big, out, dataset="synthetic_basename", chunk_images=2)


# ---------- T10.5: pipeline_hash changes with the crop and with every other component ----------

def test_t10_5_changing_the_crop_changes_pipeline_hash():
    spec = make_stub_extractor().spec
    assert pipeline_hash(spec, 0.8) != pipeline_hash(spec, 0.7)
    assert pipeline_hash(spec, 0.8) == pipeline_hash(spec, 0.8)


@pytest.mark.parametrize(
    "update",
    [
        {"entrypoint": "other.entry"},
        {"revision": "0" * 40},
        {"checkpoint_sha256": "1" * 64},
        {"input_size": 240},
        {"resize": 300},
        {"crop": 200},
        {"interpolation": "bicubic"},
        {"mean": (0.4, 0.5, 0.5)},
        {"std": (0.2, 0.2, 0.2)},
        {"feature": "something else"},
        {"feature_dim": 9},
    ],
)
def test_t10_5_each_component_changes_pipeline_hash(update):
    spec = make_stub_extractor().spec
    changed = spec.model_copy(update=update)
    assert pipeline_hash(changed, 0.8) != pipeline_hash(spec, 0.8)


def test_t10_5_hash_is_stable_across_key_order():
    spec = make_stub_extractor().spec
    data = spec.model_dump()
    reordered = {k: data[k] for k in reversed(list(data))}
    assert pipeline_hash(ModelSpec(**reordered), 0.8) == pipeline_hash(spec, 0.8)


def test_hash_ignores_licence_and_source_text():
    spec = make_stub_extractor().spec
    changed = spec.model_copy(update={"licence": "x", "source": "y", "source_url": "z"})
    assert pipeline_hash(changed, 0.8) == pipeline_hash(spec, 0.8)


# ---------- configuration and decode rules ----------

def test_config_lists_the_three_models_with_expected_widths():
    models = load_models()
    assert set(models) == {"dinov2_vitb14", "effnet_b3", "panderm_base"}
    assert models["dinov2_vitb14"].feature_dim == 1536
    assert models["effnet_b3"].feature_dim == 1536
    assert models["panderm_base"].feature_dim == 768
    # Decision 2026-12-21-14 (approved by Parth): the checkpoint was fetched and registered.
    assert models["panderm_base"].status == "ready"
    assert models["panderm_base"].checkpoint_sha256 == (
        "be1e0fb108b3bc58721cb5195f136c948160799438f222acf1fd142230ac1ff1")
    assert models["effnet_b3"].input_size == 288
    assert models["effnet_b3"].resize == 288 and models["effnet_b3"].crop == 288
    assert models["panderm_base"].std == (0.228, 0.224, 0.225)


def test_ready_model_without_a_checksum_is_rejected():
    data = make_stub_extractor().spec.model_dump()
    data["checkpoint_sha256"] = None
    with pytest.raises(ValidationError):
        ModelSpec(**data)


def test_decode_applies_exif_orientation_and_rgb():
    img = Image.new("RGB", (30, 10), (200, 10, 10))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees on display
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    out = decode_image(buf.getvalue())
    assert out.mode == "RGB"
    assert out.size == (10, 30)


def test_decode_raises_on_corrupt_bytes():
    with pytest.raises(OSError):
        decode_image(b"corrupt")


def test_checkpoint_hash_mismatch_raises(tmp_path):
    path = tmp_path / "w.bin"
    path.write_bytes(b"weights")
    good = hashlib.sha256(b"weights").hexdigest()
    F.verify_sha256(path, good)
    with pytest.raises(F.ModelHashError):
        F.verify_sha256(path, "0" * 64)


def test_crop_is_applied_before_model_transform():
    extractor = make_stub_extractor(crop_frac=0.8)
    img = decode_image(_png(5, size=(50, 50)))
    uncropped_transform = F.build_preprocess(extractor.spec, 1.0)
    assert torch.allclose(extractor.preprocess(img), uncropped_transform(centre_crop(img, 0.8)))
    assert not torch.allclose(extractor.preprocess(img), uncropped_transform(img))


# ---------- PanDerm weight checks (needs the pinned checkout, not the checkpoint) ----------

needs_source = pytest.mark.skipif(
    not SOURCE_ROOT, reason="TRIAGE_SOURCE_ROOT is not set (the pinned PanDerm and DINOv2 checkouts)"
)


@needs_source
def test_panderm_loader_accepts_full_state_and_reports_bad_keys():
    model = F.build_panderm_base(SOURCE_ROOT)
    state = model.state_dict()
    F.load_panderm_weights(F.build_panderm_base(SOURCE_ROOT), dict(state))
    missing = dict(state)
    del missing["blocks.0.attn.qkv.weight"]
    with pytest.raises(F.WeightMismatch, match="blocks.0.attn.qkv.weight"):
        F.load_panderm_weights(F.build_panderm_base(SOURCE_ROOT), missing)
    extra = dict(state)
    extra["encoder.stray.weight"] = torch.zeros(1)
    with pytest.raises(F.WeightMismatch, match="encoder.stray.weight"):
        F.load_panderm_weights(F.build_panderm_base(SOURCE_ROOT), extra)


@needs_source
def test_panderm_head_is_the_only_allowed_missing_key():
    state = F.build_panderm_base(SOURCE_ROOT).state_dict()
    state = {k: v for k, v in state.items() if not k.startswith("head.")}
    F.load_panderm_weights(F.build_panderm_base(SOURCE_ROOT), state)


# ---------- guards: pins, error scope, all-failed runs, numerics (stub suite) ----------

def test_checkout_pin_must_match(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    pinned = load_models()["dinov2_vitb14"].revision
    (repo / ".git" / "HEAD").write_text(pinned + "\n", encoding="utf-8")
    F.check_pin(repo, pinned)
    (repo / ".git" / "HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
    with pytest.raises(FeatureError, match="pins"):
        F.check_pin(repo, pinned)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    with pytest.raises(FeatureError, match="pins"):
        F.check_pin(repo, pinned)


def test_checkout_without_git_metadata_is_refused(tmp_path):
    with pytest.raises(FeatureError, match="not a git checkout"):
        F.check_pin(tmp_path, load_models()["dinov2_vitb14"].revision)


@pytest.fixture
def restore_torch_numerics():
    """Save and restore the global torch numerics flags so a test cannot leak them."""
    saved = F._numerics()
    yield
    torch.backends.cudnn.allow_tf32 = saved["cudnn_allow_tf32"]
    torch.backends.cuda.matmul.allow_tf32 = saved["cuda_matmul_allow_tf32"]
    torch.backends.cudnn.benchmark = saved["cudnn_benchmark"]
    torch.backends.cudnn.deterministic = saved["cudnn_deterministic"]


def test_gpu_numerics_are_full_fp32_and_deterministic(restore_torch_numerics):
    """Setting the GPU numerics needs no GPU. Warnings are errors, so a deprecated API fails here."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        F._set_numerics(torch.device("cuda"))
    assert F._numerics() == {
        "cudnn_allow_tf32": False,
        "cuda_matmul_allow_tf32": False,
        "cudnn_benchmark": False,
        "cudnn_deterministic": True,
    }


def test_cpu_numerics_are_left_alone(restore_torch_numerics):
    before = F._numerics()
    F._set_numerics(torch.device("cpu"))
    assert F._numerics() == before


# ---------- REAL weights (marked real; run explicitly on the cluster) ----------

real_env = pytest.mark.skipif(
    not (WEIGHTS_ROOT and SOURCE_ROOT),
    reason="needs TRIAGE_WEIGHTS_ROOT and TRIAGE_SOURCE_ROOT (fetched DINOv2 and timm weights)",
)


def _synthetic_batch(n: int = 2) -> list[Image.Image]:
    return [decode_image(_png(100 + i, size=(300, 260))) for i in range(n)]


@pytest.mark.real
@real_env
def test_real_dinov2_width_and_determinism():
    ext = F.build_extractor("dinov2_vitb14", weights_root=WEIGHTS_ROOT, source_root=SOURCE_ROOT, device="cpu")
    imgs = _synthetic_batch()
    a = embed(ext, imgs)
    b = embed(ext, imgs)
    assert a.shape == (2, 1536)
    assert np.max(np.abs(a - b)) <= 1e-5


@pytest.mark.real
@real_env
def test_real_effnet_b3_width_determinism_and_timm_default_size():
    """The record uses timm's default data config (no use_test_size), which is 288 for these weights."""
    import timm

    ext = F.build_extractor("effnet_b3", weights_root=WEIGHTS_ROOT, device="cpu")
    imgs = _synthetic_batch()
    a = embed(ext, imgs)
    b = embed(ext, imgs)
    assert a.shape == (2, 1536)
    assert np.max(np.abs(a - b)) <= 1e-5
    cfg = timm.data.resolve_data_config(
        {}, model=timm.create_model("efficientnet_b3.ra2_in1k", pretrained=False)
    )
    assert cfg["input_size"] == (3, 288, 288) == (3, ext.spec.input_size, ext.spec.input_size)
    assert cfg["interpolation"] == ext.spec.interpolation
    assert tuple(cfg["mean"]) == ext.spec.mean
    assert tuple(cfg["std"]) == ext.spec.std
    # The weights' own config.json sets crop_pct 1.0 (pretrained_cfg). resize == crop == 288 implements that.
    # The registry default crop_pct (0.875) for this model name is not used; the record states it.
    weights_cfg = json.loads((Path(WEIGHTS_ROOT) / "hf" / "effnet_b3" / "config.json").read_text(encoding="utf-8"))
    assert weights_cfg["pretrained_cfg"]["input_size"] == [3, 288, 288]
    assert weights_cfg["pretrained_cfg"]["crop_pct"] == 1.0
    assert ext.spec.resize == ext.spec.crop == 288


@pytest.mark.real
@real_env
def test_real_effnet_b3_extract_writes_1536_columns(tmp_path):
    """End to end with the real weights: a synthetic tar goes through extract and the Parquet has f0..f1535."""
    ext = F.build_extractor("effnet_b3", weights_root=WEIGHTS_ROOT, device="cpu")
    tar = _tar(tmp_path / "synthetic.tar", [("synthetic/images.zip", _zip([("SYN_0001.png", _png(1)), ("SYN_0002.png", _png(2))]))])
    out = _extract(ext, tar, tmp_path / "out" / "syn.parquet", batch_size=2, chunk_images=2)
    table = pq.read_table(out)
    assert table.num_rows == 2
    assert [c for c in table.column_names if c.startswith("f")] == [f"f{i}" for i in range(1536)]
    assert set(table.column("pipeline_hash").to_pylist()) == {ext.pipeline_hash}


# ---------- wiring: pins and checkpoint hashes are checked before any checkout code or weight is loaded ----------
# Fake checkouts and fake weights live in tmp_path. No network and no real weights are used.

@pytest.fixture
def isolated_imports():
    """Undo any module or sys.path change made by a test that imports a fake checkout.

    Review 10 F5: a real-weights test may already have imported the real dinov2 package in this session. The fake
    checkout must not reuse it, so those modules are set aside for the test and restored afterwards."""
    def fake(name: str) -> bool:
        return name == "dinov2" or name.startswith("dinov2.") or name.startswith("triage_panderm")

    set_aside = {name: sys.modules.pop(name) for name in list(sys.modules) if fake(name)}
    modules_before = set(sys.modules)
    path_before = list(sys.path)
    yield
    for name in set(sys.modules) - modules_before:
        if fake(name):
            del sys.modules[name]
    sys.modules.update(set_aside)
    sys.path[:] = path_before


def _fake_checkout(root: Path, name: str, head: str, relpath: str, source: str) -> Path:
    repo = root / name
    (repo / ".git").mkdir(parents=True, exist_ok=True)
    (repo / ".git" / "HEAD").write_text(head + "\n", encoding="utf-8")
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
    # Regular packages, not namespace packages: a real checkout's package on sys.path would otherwise win (review 10 F5).
    for parent in target.parents:
        if parent == repo:
            break
        (parent / "__init__.py").touch()
    return repo


def _fake_module(marker: Path, entry: str) -> str:
    """Source of a fake checkout module: it records that it was imported, then defines the entry point."""
    return (
        "from pathlib import Path\n"
        "import torch\n"
        f"Path({str(marker)!r}).write_text('imported', encoding='utf-8')\n"
        f"def {entry}(*args, **kwargs):\n"
        "    return torch.nn.Identity()\n"
    )


def test_dinov2_pin_is_checked_before_checkout_code_is_imported(tmp_path, isolated_imports):
    marker = tmp_path / "dino_imported.marker"
    src = tmp_path / "src"
    _fake_checkout(src, "dinov2", "0" * 40, "dinov2/hub/backbones.py", _fake_module(marker, "dinov2_vitb14"))
    spec = load_models()["dinov2_vitb14"]
    with pytest.raises(FeatureError, match="pins"):
        F._build_dinov2(spec, tmp_path / "weights", src)
    assert not marker.exists(), "checkout code was imported before the pin was checked"


def test_dinov2_correct_pin_imports_then_checks_the_checkpoint(tmp_path, isolated_imports):
    """With the right pin the import happens, and a wrong weights file is refused before loading."""
    marker = tmp_path / "dino_imported.marker"
    src = tmp_path / "src"
    spec = load_models()["dinov2_vitb14"]
    _fake_checkout(src, "dinov2", spec.revision, "dinov2/hub/backbones.py", _fake_module(marker, "dinov2_vitb14"))
    weights = tmp_path / "weights" / "torch" / "dinov2_vitb14"
    weights.mkdir(parents=True)
    (weights / "dinov2_vitb14_pretrain.pth").write_bytes(b"changed weights")
    with pytest.raises(F.ModelHashError):
        F._build_dinov2(spec, tmp_path / "weights", src)
    assert marker.exists()


def test_dinov2_checkpoint_sha_is_checked_before_torch_load(tmp_path, isolated_imports, monkeypatch):
    marker = tmp_path / "dino_imported.marker"
    src = tmp_path / "src"
    spec = load_models()["dinov2_vitb14"]
    _fake_checkout(src, "dinov2", spec.revision, "dinov2/hub/backbones.py", _fake_module(marker, "dinov2_vitb14"))
    weights = tmp_path / "weights" / "torch" / "dinov2_vitb14"
    weights.mkdir(parents=True)
    (weights / "dinov2_vitb14_pretrain.pth").write_bytes(b"changed weights")
    loads: list[str] = []
    monkeypatch.setattr(torch, "load", lambda *a, **k: loads.append("load") or {})
    with pytest.raises(F.ModelHashError):
        F._build_dinov2(spec, tmp_path / "weights", src)
    assert loads == [], "torch.load ran on a checkpoint whose sha256 does not match"


def test_panderm_pin_is_checked_before_checkout_code_is_imported(tmp_path, isolated_imports):
    marker = tmp_path / "pd_imported.marker"
    src = tmp_path / "src"
    _fake_checkout(src, "PanDerm", "0" * 40, "classification/models/modeling_finetune.py",
                   _fake_module(marker, "panderm_base_patch16_224"))
    with pytest.raises(FeatureError, match="pins"):
        F.build_panderm_base(src)
    assert not marker.exists(), "PanDerm code was imported before the pin was checked"


def test_panderm_correct_pin_imports_the_pinned_code(tmp_path, isolated_imports):
    marker = tmp_path / "pd_imported.marker"
    src = tmp_path / "src"
    pinned = load_models()["panderm_base"].revision
    _fake_checkout(src, "PanDerm", pinned, "classification/models/modeling_finetune.py",
                   _fake_module(marker, "panderm_base_patch16_224"))
    model = F.build_panderm_base(src)
    assert isinstance(model, torch.nn.Module)
    assert marker.exists()


def test_panderm_checkpoint_sha_is_checked_before_build_or_load(tmp_path, isolated_imports, monkeypatch):
    src = tmp_path / "src"
    pinned = load_models()["panderm_base"].revision
    _fake_checkout(src, "PanDerm", pinned, "classification/models/modeling_finetune.py",
                   _fake_module(tmp_path / "pd.marker", "panderm_base_patch16_224"))
    spec = load_models()["panderm_base"].model_copy(update={"checkpoint_sha256": "1" * 64})
    checkpoint = tmp_path / "panderm.pth"
    checkpoint.write_bytes(b"changed weights")
    builds: list[str] = []
    loads: list[str] = []
    monkeypatch.setattr(F, "build_panderm_base", lambda root: builds.append("build") or torch.nn.Identity())
    monkeypatch.setattr(torch, "load", lambda *a, **k: loads.append("load") or {})
    with pytest.raises(F.ModelHashError):
        F.load_panderm_base(checkpoint, src, spec)
    assert builds == [] and loads == []


# ---------- repair cycle 1 (review-10 cycle 0): H1, M1, M2, M2b, M3, M4, M5, L1, L3 ----------

@pytest.fixture(autouse=True)
def _parts_root(tmp_path, monkeypatch):
    """Part files go to scratch in production. Tests send them to a temporary directory."""
    monkeypatch.setenv("TRIAGE_PARTS_ROOT", str(tmp_path / "parts_root"))


def _milk_tar(directory: Path) -> Path:
    """MILK10k-shaped tar: a training archive (labelled) and a test archive (unlabelled, 958 in production)."""
    train = _zip([("ISIC_0000100.jpg", _jpg(100)), ("ISIC_0000101.jpg", _jpg(101))])
    test = _zip([("ISIC_0000200.jpg", _jpg(200)), ("ISIC_0000201.jpg", _jpg(201)), ("ISIC_0000202.jpg", _jpg(202))])
    return _tar(directory / "milk.tar", [
        ("milk10k/MILK10k_Training_Input.zip", train),
        ("milk10k/MILK10k_Test_Input.zip", test),
    ])


# H1: the archive is recorded per row, the test archive is skipped by default and counted, counts close.

def test_h1_unlabelled_milk_test_archive_is_skipped_by_default(tmp_path):
    tar = _milk_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "m" / "x.parquet", dataset="milk10k")
    ids, _, _ = _read_out(out)
    assert set(ids) == {"ISIC_0000100", "ISIC_0000101"}
    manifest = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["unlabelled_archive"] == 3
    assert manifest["counts"]["inputs"] == manifest["counts"]["rows"] + manifest["counts"]["failures"] + manifest["counts"]["unlabelled_archive"]


def test_h1_include_unlabelled_processes_the_test_archive(tmp_path):
    tar = _milk_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "m2" / "x.parquet", dataset="milk10k", include_unlabelled=True)
    ids, _, _ = _read_out(out)
    assert set(ids) == {"ISIC_0000100", "ISIC_0000101", "ISIC_0000200", "ISIC_0000201", "ISIC_0000202"}


def test_h1_each_row_records_its_archive(tmp_path):
    tar = _milk_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "m3" / "x.parquet", dataset="milk10k", include_unlabelled=True)
    table = pq.read_table(out).to_pydict()
    by_id = dict(zip(table["image_id"], table["archive"]))
    assert by_id["ISIC_0000100"] == "MILK10k_Training_Input"
    assert by_id["ISIC_0000200"] == "MILK10k_Test_Input"


def test_h1_manifest_shows_expected_count_per_archive(tmp_path):
    tar = _milk_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "m4" / "x.parquet", dataset="milk10k")
    archives = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))["archives"]
    assert archives["MILK10k_Training_Input"]["expected_inputs"] == 10480
    assert archives["MILK10k_Test_Input"]["expected_inputs"] == 958
    assert archives["MILK10k_Test_Input"]["inputs"] == 3
    assert archives["MILK10k_Test_Input"]["matches_expected"] is False  # the synthetic archive is not the real one


def test_h1_extractor_does_not_read_labels_or_metadata_members(tmp_path):
    """Metadata and label-like members are skipped as sidecars, never opened for their content."""
    tar = _dataset_tar(tmp_path, extra=[("isic2019/ISIC_2019_Training_GroundTruth.csv", b"label,a\nMEL,1\n")])
    out = _extract(make_stub_extractor(), tar, tmp_path / "h1" / "x.parquet", dataset="synthetic_stem")
    manifest = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))
    assert "isic2019/ISIC_2019_Training_GroundTruth.csv" in manifest["skipped_sidecars"]


# M1: part files go to the parts root, final outputs go to the output path.

def test_m1_part_files_are_not_written_next_to_the_output(tmp_path):
    tar = _dataset_tar(tmp_path)
    out_dir = tmp_path / "home_out"
    out = _extract(make_stub_extractor(), tar, out_dir / "x.parquet", chunk_images=2)
    assert not list(out_dir.glob(".*.parts"))
    assert out.exists()


# M2 (mutants A, C, G, J, L, M) and the decode rule.

def test_m2_mutant_a_parquet_columns_follow_model_output_order(tmp_path):
    tar = _tar(tmp_path / "ord.tar", [("a/images.zip", _zip([(f"ISIC_{i:07d}.jpg", _jpg(i)) for i in range(3)]))])
    ext = make_stub_extractor()
    out = _extract(ext, tar, tmp_path / "ord" / "x.parquet")
    table = pq.read_table(out).to_pydict()
    matrix = np.array([[table[f"f{j}"][r] for j in range(8)] for r in range(len(table["image_id"]))], dtype=np.float32)
    decoded = [decode_image(_jpg(i)) for i in range(3)]
    expected = {f"ISIC_{i:07d}": embed(ext, [decoded[i]])[0] for i in range(3)}
    for row, image_id in enumerate(table["image_id"]):
        assert np.max(np.abs(matrix[row] - expected[image_id])) <= 1e-5


def test_m2_mutant_c_centre_crop_rounds_odd_sizes(tmp_path):
    img = Image.new("RGB", (51, 37))
    img.putpixel((5, 3), (9, 8, 7))  # the top-left corner of the centred window for 0.8
    out = centre_crop(img, 0.8)
    assert out.size == (41, 30)
    assert out.getpixel((0, 0)) == (9, 8, 7)


def test_m2_mutant_g_decode_rule_is_part_of_pipeline_hash(monkeypatch):
    spec = make_stub_extractor().spec
    before = pipeline_hash(spec, 0.8)
    monkeypatch.setattr(F, "DECODE_RULE", "a different decode rule")
    assert pipeline_hash(spec, 0.8) != before


def test_m2_mutant_j_row_accounting_closes_with_failures_and_unlabelled(tmp_path):
    tar = _milk_tar(tmp_path)
    corrupt = _zip([("ISIC_0000300.jpg", b"not an image")])
    tar2 = _tar(tmp_path / "mixed.tar", [("milk10k/MILK10k_Training_Input.zip", _zip([("ISIC_0000100.jpg", _jpg(100)), ("ISIC_0000300.jpg", b"not an image")])),
                                        ("milk10k/MILK10k_Test_Input.zip", _zip([("ISIC_0000200.jpg", _jpg(200))]))])
    out = _extract(make_stub_extractor(), tar2, tmp_path / "acc" / "x.parquet", dataset="milk10k")
    manifest = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))
    c = manifest["counts"]
    assert (c["inputs"], c["rows"], c["failures"], c["unlabelled_archive"]) == (3, 1, 1, 1)
    assert c["inputs"] == c["rows"] + c["failures"] + c["unlabelled_archive"]


def test_m2_mutant_l_grey_image_becomes_three_equal_channels():
    out = decode_image(_png_of(Image.new("L", (4, 4), 77)))
    assert out.mode == "RGB"
    assert out.getpixel((2, 2)) == (77, 77, 77)


def test_m2_mutant_m_resume_does_not_reprocess_finished_parts(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "skip" / "big.parquet"
    _kill_partway(big, out)
    done = len(list(F.work_dir_for(out).glob("part-*.parquet")))
    assert done >= 2
    counter = _CountingPreprocess(make_stub_extractor().preprocess)
    ext = make_stub_extractor()
    ext.preprocess = counter
    _extract(ext, big, out, batch_size=4, chunk_images=2)
    assert counter.calls == 400 - 2 * done, "finished parts were decoded again"


# M2b: decode rules. Each case gives a correct RGB image or a logged failure. 16-bit is never clipped.

def _png_of(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_m2b_cmyk_jpeg_becomes_rgb():
    buf = io.BytesIO()
    Image.new("CMYK", (16, 16), (0, 0, 0, 0)).save(buf, format="JPEG")
    out = decode_image(buf.getvalue())
    assert out.mode == "RGB" and out.size == (16, 16)
    assert min(lo for lo, _ in out.getextrema()) > 250


def test_m2b_opaque_rgba_keeps_colour():
    # Follow-up 2026-12-23: fully opaque alpha is accepted exactly as before (the old alpha-0 case is now refused).
    out = decode_image(_png_of(Image.new("RGBA", (8, 8), (10, 20, 30, 255))))
    assert out.mode == "RGB" and out.getpixel((0, 0)) == (10, 20, 30)


def test_m2b_palette_transparency_that_is_used_is_refused():
    # Follow-up 2026-12-23: the old test accepted this image. Index 0 is transparent and every pixel uses it, so refuse.
    p = Image.new("P", (8, 8), 0)
    p.putpalette([255, 0, 0] + [0, 0, 0] * 255)
    buf = io.BytesIO()
    p.save(buf, format="PNG", transparency=0)
    with pytest.raises(ImageDecodeError):
        decode_image(buf.getvalue())


def test_m2b_sixteen_bit_grey_is_scaled_not_clipped():
    arr = np.array([[0, 1000, 32768, 65535]], dtype=np.uint16)
    out = decode_image(_png_of(Image.fromarray(arr)))
    px = [out.getpixel((x, 0)) for x in range(4)]
    assert [p[0] for p in px] == [0, 4, 128, 255]
    assert all(p[0] == p[1] == p[2] for p in px)


def test_m2b_truncated_jpeg_is_a_logged_failure_not_a_partial_image():
    jpg = _jpg(1)
    with pytest.raises(OSError):
        decode_image(jpg[: len(jpg) // 2])


def test_m2b_broken_png_is_a_logged_failure():
    with pytest.raises(OSError):
        decode_image(b"\x89PNG\r\n\x1a\n" + b"garbage" * 10)


# ---------- Task 10 decode follow-up (registry/decisions/review-10.md, "Decode follow-up: opened 2026-12-23") ----------
# The limits below are written out here on purpose: they are the approved values, and a test that reads them from
# the module would pass if the module changed them too. Refusals are ImageDecodeError and must carry their reason.

ONE_PX_LIMIT_8BIT = 50_000_000  # gate.yaml max_pixels; 8-bit modes
ONE_PX_LIMIT_WIDE = 12_500_000  # a quarter of the cap for 16-bit and other wide modes
ASPECT_LIMIT = 8.0  # long side at most 8 x short side (gate.py MAX_ASPECT)


def _png_header_only(width: int, height: int, bit_depth: int = 8, colour_type: int = 0) -> bytes:
    """A PNG whose IHDR says what the image is. It has an empty IDAT, so Pillow can open it (it reads the header
    up to the first IDAT) but there is no image data: a load of it fails."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, colour_type, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", b"")


@pytest.fixture
def no_pixel_load(monkeypatch):
    """Fails the test if any refusal path decodes pixels (the guards must refuse from the header)."""
    def boom(self, *args, **kwargs):
        raise AssertionError("pixels were decoded before a refusal")

    monkeypatch.setattr(ImageFile.ImageFile, "load", boom)


@pytest.mark.parametrize("fmt", ["GIF", "BMP"])
def test_fu_formats_outside_jpeg_png_mpo_are_refused(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (1, 2, 3)).save(buf, format=fmt)
    with pytest.raises(ImageDecodeError, match="not allowed"):
        decode_image(buf.getvalue())


def _png_chunks(data: bytes) -> list[list]:
    chunks = []
    pos = 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        chunks.append([data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]])
        pos += 12 + length
    return chunks


def _png_join(chunks: list[list]) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + b"".join(chunk(kind, body) for kind, body in chunks)


def _png_edit_ihdr(data: bytes, **fields) -> bytes:
    """The same PNG with some IHDR fields changed and the CRC recomputed (the image data is untouched)."""
    chunks = _png_chunks(data)
    width, height, depth, colour, comp, filt, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
    values = dict(width=width, height=height, bit_depth=depth, colour_type=colour, interlace=interlace)
    values.update(fields)
    chunks[0][1] = struct.pack(">IIBBBBB", values["width"], values["height"], values["bit_depth"],
                               values["colour_type"], comp, filt, values["interlace"])
    return _png_join(chunks)


def _png_adam7_grey(width: int, height: int, value: int, drop_last_row: bool = False) -> bytes:
    """A valid Adam7 interlaced 8-bit grey PNG (filter type 0 on every row), built pass by pass."""
    passes = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
    raw = bytearray()
    for xs, ys, dx, dy in passes:
        pw = len(range(xs, width, dx))
        ph = len(range(ys, height, dy))
        if pw == 0 or ph == 0:
            continue  # a pass with no pixels has no rows at all
        for _ in range(ph):
            raw += b"\x00" + bytes([value]) * pw
    if drop_last_row:
        raw = raw[:-1]  # one byte short of what the header implies
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 1)
    return _png_join([[b"IHDR", ihdr], [b"IDAT", zlib.compress(bytes(raw))], [b"IEND", b""]])


def test_fu_png_claiming_more_rows_than_its_data_is_refused():
    data = _png_edit_ihdr(_png_of(Image.new("RGB", (8, 8), (9, 9, 9))), height=16)
    with pytest.raises(ImageDecodeError, match="decompressed"):
        decode_image(data)


def test_fu_png_with_more_data_than_its_header_implies_is_refused():
    data = _png_edit_ihdr(_png_of(Image.new("RGB", (8, 8), (9, 9, 9))), height=4)
    with pytest.raises(ImageDecodeError, match="decompressed"):
        decode_image(data)


def test_fu_valid_interlaced_png_is_accepted_and_correct():
    out = decode_image(_png_adam7_grey(9, 9, 77))
    assert out.size == (9, 9)
    assert set(out.getdata()) == {(77, 77, 77)}


def test_fu_truncated_interlaced_png_is_refused():
    with pytest.raises(ImageDecodeError, match="decompressed"):
        decode_image(_png_adam7_grey(9, 9, 77, drop_last_row=True))


def test_fu_png_length_check_is_bounded_in_memory():
    data = _png_of(Image.new("RGB", (3000, 3000), (5, 6, 7)))  # 27 MB of decompressed data
    tracemalloc.start()
    try:
        decode_image(data)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 8_000_000, f"peak {peak} bytes"


@pytest.mark.parametrize("colour_type", [2, 4, 6])
def test_fu_sixteen_bit_colour_or_alpha_png_is_refused(colour_type):
    base = _png_of(Image.new("RGBA", (8, 8), (9, 9, 9, 255)))
    data = _png_edit_ihdr(base, bit_depth=16, colour_type=colour_type)
    with pytest.raises(ImageDecodeError, match="16-bit"):
        decode_image(data)


def test_fu_unexpected_error_inside_decode_becomes_image_decode_error(monkeypatch):
    def boom(img):
        raise ValueError("internal fault")

    monkeypatch.setattr(ImageOps, "exif_transpose", boom)
    with pytest.raises(ImageDecodeError, match="internal fault") as err:
        decode_image(_png_of(Image.new("RGB", (8, 8))))
    assert isinstance(err.value.__cause__, ValueError)


def test_fu_memory_error_inside_decode_becomes_image_decode_error(monkeypatch):
    def boom(img):
        raise MemoryError("no room")

    monkeypatch.setattr(ImageOps, "exif_transpose", boom)
    with pytest.raises(ImageDecodeError, match="no room"):
        decode_image(_png_of(Image.new("RGB", (8, 8))))


def test_fu_damaged_png_that_makes_pillow_raise_syntax_error_is_refused(monkeypatch):
    def boom(*args, **kwargs):
        raise SyntaxError("broken chunk")

    monkeypatch.setattr(Image, "open", boom)
    with pytest.raises(ImageDecodeError, match="broken chunk"):
        decode_image(_png_of(Image.new("RGB", (8, 8))))


def test_fu_alpha_just_below_opaque_is_refused():
    img = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
    img.putpixel((2, 2), (10, 20, 30, 240))
    with pytest.raises(ImageDecodeError, match="transparen"):
        decode_image(_png_of(img))


def test_fu_partly_transparent_palette_entry_that_is_used_is_refused():
    p = Image.new("P", (8, 8), 1)
    p.putpalette([255, 0, 0, 0, 0, 255] + [0, 0, 0] * 254)
    buf = io.BytesIO()
    p.save(buf, format="PNG", transparency=bytes([255, 128]))  # index 1 is half transparent and every pixel uses it
    with pytest.raises(ImageDecodeError, match="transparen"):
        decode_image(buf.getvalue())


def test_fu_pixel_count_one_over_the_8bit_limit_is_refused_as_pixels(no_pixel_load):
    with pytest.raises(ImageDecodeError, match="pixels"):
        decode_image(_png_header_only(1, 50_000_001))


def test_fu_nine_to_one_aspect_is_refused(no_pixel_load):
    with pytest.raises(ImageDecodeError, match="aspect"):
        decode_image(_png_header_only(900, 100))


def test_fu_palette_image_gets_the_eight_bit_cap():
    # 16 MP: over the wide-mode cap but under the 8-bit cap, so a palette image must not be refused.
    p = Image.new("P", (4000, 4000), 0)
    p.putpalette([10, 20, 30] + [0, 0, 0] * 255)
    buf = io.BytesIO()
    p.save(buf, format="PNG")
    out = decode_image(buf.getvalue())
    assert out.size == (4000, 4000) and out.getpixel((0, 0)) == (10, 20, 30)


def test_fu_pipeline_version_is_task10_v3():
    assert F.PIPELINE_VERSION == "task10-v3"


def test_fu_jpeg_rule_does_not_promise_never_a_partial_image():
    assert "never a partial image" not in F.DECODE_RULE


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_fu_jpeg_and_png_are_accepted(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (1, 2, 3)).save(buf, format=fmt)
    assert decode_image(buf.getvalue()).size == (16, 16)


def test_fu_pixels_over_the_8bit_limit_refused_before_any_pixel_is_read(no_pixel_load):
    side = math.isqrt(ONE_PX_LIMIT_8BIT) + 1  # 50,013,184 pixels, square
    with pytest.raises(ImageDecodeError, match="pixels"):
        decode_image(_png_header_only(side, side))


def test_fu_pixels_at_the_8bit_limit_pass_the_guard():
    # 5000 x 10000 is exactly the limit and aspect 2. It must get past the guard, so the failure is the load, not a refusal.
    with pytest.raises(OSError) as err:
        decode_image(_png_header_only(5000, 10000))
    # the file has no image data, so the length check (or the load) refuses it; the point is that a guard did not
    assert "pixels" not in str(err.value) and "aspect" not in str(err.value), str(err.value)


def test_fu_wide_mode_pixels_over_the_quarter_limit_refused(no_pixel_load):
    side = math.isqrt(ONE_PX_LIMIT_WIDE) + 1  # 16-bit greyscale is a wide mode
    with pytest.raises(ImageDecodeError, match="pixels"):
        decode_image(_png_header_only(side, side, bit_depth=16, colour_type=0))


def test_fu_wide_mode_at_the_quarter_limit_passes_the_guard():
    with pytest.raises(OSError) as err:
        decode_image(_png_header_only(2500, 5000, bit_depth=16, colour_type=0))
    # the file has no image data, so the length check (or the load) refuses it; the point is that a guard did not
    assert "pixels" not in str(err.value) and "aspect" not in str(err.value), str(err.value)


def test_fu_thin_image_refused_from_its_header(no_pixel_load):
    # 1 x 50,000: a later resize to a 512 px short side would need about 39 GB (review-11 H1).
    with pytest.raises(ImageDecodeError, match="aspect"):
        decode_image(_png_header_only(1, 50_000))


def test_fu_thin_valid_image_is_refused_not_decoded():
    buf = io.BytesIO()
    Image.new("L", (1, 50_000), 90).save(buf, format="PNG")
    with pytest.raises(ImageDecodeError, match="aspect"):
        decode_image(buf.getvalue())


def test_fu_aspect_exactly_eight_to_one_passes_the_guard():
    with pytest.raises(OSError) as err:
        decode_image(_png_header_only(800, 100))
    # the file has no image data, so the length check (or the load) refuses it; the point is that a guard did not
    assert "pixels" not in str(err.value) and "aspect" not in str(err.value), str(err.value)


def test_fu_refusal_allocates_no_pixel_buffer():
    tracemalloc.start()
    try:
        with pytest.raises(ImageDecodeError):
            decode_image(_png_header_only(1, 50_000))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 1_000_000, f"refusal allocated {peak} bytes"


def test_fu_decompression_bomb_is_an_image_decode_error():
    # 400 MP: Pillow's own bomb error is not an OSError, so the decoder must turn it into a logged failure.
    with pytest.raises(ImageDecodeError, match="decompression bomb:"):
        decode_image(_png_header_only(20_000, 20_000))


def test_fu_mpo_decodes_frame_zero_and_ignores_the_second_frame():
    frame0 = Image.new("RGB", (40, 30), (200, 0, 0))
    frame1 = Image.new("RGB", (40, 400), (0, 0, 200))  # aspect 10: refused if its header were read
    buf = io.BytesIO()
    frame0.save(buf, format="MPO", save_all=True, append_images=[frame1])
    data = buf.getvalue()
    with Image.open(io.BytesIO(data)) as check:
        assert check.format == "MPO" and check.n_frames == 2
    out = decode_image(data)
    assert out.size == (40, 30)
    r, _, b = out.getpixel((20, 15))
    assert r > 150 and b < 60


def test_fu_sixteen_bit_output_equals_the_old_formula_for_every_value():
    values = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    expected = np.rint(values.astype(np.int64) * 255.0 / 65535.0).astype(np.uint8)
    out = np.asarray(decode_image(_png_of(Image.fromarray(values))))
    assert out.shape == (256, 256, 3)
    assert np.array_equal(out[..., 0], expected)
    assert np.array_equal(out[..., 1], expected) and np.array_equal(out[..., 2], expected)


def test_fu_sixteen_bit_conversion_is_bounded_in_memory():
    side = 2000  # 4 MP, inside the wide-mode limit
    values = np.random.default_rng(0).integers(0, 65536, size=(side, side), dtype=np.uint16)
    data = _png_of(Image.fromarray(values))
    tracemalloc.start()
    try:
        decode_image(data)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 6 * side * side, f"peak {peak} bytes for {side * side} pixels"


def test_fu_opaque_rgba_is_accepted_unchanged():
    img = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
    out = decode_image(_png_of(img))
    assert out.mode == "RGB" and out.getpixel((3, 3)) == (10, 20, 30)


def test_fu_partly_transparent_rgba_is_refused():
    img = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
    img.putpixel((2, 2), (10, 20, 30, 0))
    with pytest.raises(ImageDecodeError, match="transparen"):
        decode_image(_png_of(img))


def test_fu_partly_transparent_la_is_refused():
    img = Image.new("LA", (8, 8), (90, 255))
    img.putpixel((1, 1), (90, 128))
    with pytest.raises(ImageDecodeError, match="transparen"):
        decode_image(_png_of(img))


def test_fu_palette_transparency_that_no_pixel_uses_is_accepted():
    p = Image.new("P", (8, 8), 1)
    p.putpalette([255, 0, 0] + [0, 0, 255] + [0, 0, 0] * 254)
    buf = io.BytesIO()
    p.save(buf, format="PNG", transparency=0)  # index 0 is transparent but unused
    out = decode_image(buf.getvalue())
    assert out.mode == "RGB" and out.getpixel((0, 0)) == (0, 0, 255)


def test_fu_colour_key_on_rgb_is_refused_even_if_unused():
    img = Image.new("RGB", (8, 8), (10, 20, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG", transparency=(1, 2, 3))
    with pytest.raises(ImageDecodeError, match="transparen"):
        decode_image(buf.getvalue())


def _global_names(code: types.CodeType) -> set[str]:
    names = set(code.co_names)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            names |= _global_names(const)
    return names


def test_fu_decoder_uses_only_hashed_module_globals():
    """Every module-level name that decode_image or any helper nested in it reads must be in the classic and
    deep-rung hash. The helpers are nested inside decode_image, so inspect.getsource(decode_image) covers them."""
    used = {name for name in _global_names(F.decode_image.__code__) if name in vars(F) and not name.startswith("__")}
    assert used <= {"Image", "ImageOps", "io", "np", "ImageDecodeError", "struct", "zlib"}, used


# M4: lock file. A stale lock (dead process, or a job no longer in the queue) is taken over; a live one blocks.

def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def _lock_path(out: Path) -> Path:
    return F.work_dir_for(out) / "run.lock"


def test_m4_stale_lock_from_a_dead_process_is_taken_over(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "lock_stale" / "x.parquet"
    _lock_path(out).parent.mkdir(parents=True)
    _lock_path(out).write_text(json.dumps({"job_id": "999", "host": socket.gethostname(), "pid": _dead_pid()}))
    result = _extract(make_stub_extractor(), tar, out, chunk_images=2)
    assert result.exists()
    assert not _lock_path(out).exists(), "the lock is released when the run finishes"


def test_m4_live_lock_blocks_the_run_and_says_what_to_do(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "lock_live" / "x.parquet"
    _lock_path(out).parent.mkdir(parents=True)
    _lock_path(out).write_text(json.dumps({"job_id": "999", "host": socket.gethostname(), "pid": os.getpid()}))
    with pytest.raises(FeatureError, match="holds") as info:
        _extract(make_stub_extractor(), tar, out, chunk_images=2)
    assert "delete" in str(info.value) and str(_lock_path(out)) in str(info.value)
    assert not out.exists()


def test_m4_lock_from_another_host_follows_the_slurm_queue(tmp_path, monkeypatch):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "lock_host" / "x.parquet"
    _lock_path(out).parent.mkdir(parents=True)
    _lock_path(out).write_text(json.dumps({"job_id": "4242", "host": "elsewhere-node", "pid": 1}))
    monkeypatch.setattr(F, "_slurm_job_running", lambda job_id: True)
    with pytest.raises(FeatureError, match="holds"):
        _extract(make_stub_extractor(), tar, out, chunk_images=2)
    monkeypatch.setattr(F, "_slurm_job_running", lambda job_id: False)
    assert _extract(make_stub_extractor(), tar, out, chunk_images=2).exists()


# M4 (own mutant, damaged part): a truncated part is detected and redone, and the output still matches.

def test_damaged_part_is_redone_on_resume(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "dmg" / "big.parquet"
    _kill_partway(big, out)
    parts = sorted(F.work_dir_for(out).glob("part-*.parquet"))
    parts[0].write_bytes(parts[0].read_bytes()[:40])  # damaged: truncated parquet
    resumed = _extract(make_stub_extractor(), big, out, batch_size=4, chunk_images=2)
    ids, _, feats = _read_out(resumed)
    assert len(ids) == len(set(ids)) == 400
    ref = _extract(make_stub_extractor(), big, tmp_path / "ref2" / "big.parquet", batch_size=4, chunk_images=2)
    ref_ids, _, ref_feats = _read_out(ref)
    assert ids == ref_ids and np.max(np.abs(feats - ref_feats)) <= 1e-5


# M3 / L1: full runtime record in the manifest; library versions stay out of the hash.

def test_m3_manifest_records_the_full_runtime(tmp_path):
    tar = _dataset_tar(tmp_path)
    out = _extract(make_stub_extractor(), tar, tmp_path / "rt" / "x.parquet")
    runtime = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))["runtime"]
    for key in ("python", "torch", "torchvision", "timm", "pillow", "numpy", "pyarrow", "cuda", "cudnn", "device", "gpu", "numerics"):
        assert key in runtime, key
    assert runtime["numerics"] == "cpu: not applicable"


def test_m3_library_versions_are_not_in_pipeline_hash(monkeypatch):
    spec = make_stub_extractor().spec
    before = pipeline_hash(spec, 0.8)
    monkeypatch.setattr(torch, "__version__", "9.9.9")
    assert pipeline_hash(spec, 0.8) == before


class _OtherDecodeError(OSError):
    """Same behaviour as ImageDecodeError, different source text."""


def test_t10_6_decoder_source_is_part_of_pipeline_hash(monkeypatch):
    """R12 follow-up 1: the deep-rung hash covers decode_image and ImageDecodeError source, as classic does."""
    spec = make_stub_extractor().spec
    before = pipeline_hash(spec, 0.8)
    original = F.decode_image

    def scaled_decode(data: bytes) -> Image.Image:  # a different body (source text), so a different decoder
        return original(data)

    monkeypatch.setattr(F, "decode_image", scaled_decode)
    assert pipeline_hash(spec, 0.8) != before
    monkeypatch.undo()
    assert pipeline_hash(spec, 0.8) == before
    monkeypatch.setattr(F, "ImageDecodeError", _OtherDecodeError)
    assert pipeline_hash(spec, 0.8) != before


# M5: the optional features extra lists the packages, and never torch (the cluster provides it).

def test_m5_features_extra_lists_packages_and_leaves_torch_to_the_cluster():
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extra = data["project"]["optional-dependencies"]["features"]
    names = {re.split(r"[<>=!~\[ ;]", item)[0].lower() for item in extra}
    assert {"timm", "pillow", "pyarrow"} <= names
    assert "torch" not in names and "torchvision" not in names


# Real weights: batch order (the stub makes T10.2 trivially true).

@pytest.mark.real
@real_env
def test_real_batch_order_does_not_matter_for_both_models():
    imgs = [decode_image(_png(300 + i, size=(300, 260))) for i in range(3)]
    for model_id in ("dinov2_vitb14", "effnet_b3"):
        ext = F.build_extractor(model_id, weights_root=WEIGHTS_ROOT, source_root=SOURCE_ROOT, device="cpu")
        forward = embed(ext, imgs)
        reverse = embed(ext, imgs[::-1])[::-1]
        alone = np.vstack([embed(ext, [im]) for im in imgs])
        assert np.max(np.abs(forward - reverse)) <= 1e-4, model_id
        assert np.max(np.abs(forward - alone)) <= 1e-4, model_id


# ---------- repair cycle 2 (review-10 cycle 2): F1, mutant A, F2, F3, F4, F5 ----------

def _rewrite_part(path: Path, edit) -> None:
    """Edit one finished part in place, keeping the Parquet schema (edit receives and returns a pa.Table)."""
    table = edit(pq.read_table(path))
    pq.write_table(table, path)


def _set_column(table: pa.Table, name: str, values: list, pa_type) -> pa.Table:
    return table.set_column(table.schema.get_field_index(name), name, pa.array(values, type=pa_type))


def _resume_calls_after_kill(tar: Path, out: Path, edit_part0=None, edit_failures0=None):
    """Kill a run after two parts, optionally damage part 0, resume, and count decoded images."""
    _kill_partway(tar, out)
    work = F.work_dir_for(out)
    done = len(list(work.glob("part-*.parquet")))
    if edit_part0 is not None:
        _rewrite_part(work / "part-00000.parquet", edit_part0)
    if edit_failures0 is not None:
        fail0 = work / "part-00000.failures.jsonl"
        fail0.write_text(edit_failures0(fail0.read_text(encoding="utf-8")), encoding="utf-8")
    counter = _CountingPreprocess(make_stub_extractor().preprocess)
    ext = make_stub_extractor()
    ext.preprocess = counter
    resumed = _extract(ext, tar, out, batch_size=4, chunk_images=2)
    return resumed, counter.calls, done


# F1: an injected chunk result with consistent lengths but a wrong ID set is caught by the finalise accounting check.

def test_f1_id_mismatch_in_a_chunk_result_raises(tmp_path, monkeypatch):
    real = F._process_chunk

    def drop_last_row(*args, **kwargs):
        ids, archives, feats, failures = real(*args, **kwargs)
        if not ids:
            return ids, archives, feats, failures
        return ids[:-1], archives[:-1], feats[:-1], failures  # consistent lengths, one image missing

    monkeypatch.setattr(F, "_process_chunk", drop_last_row)
    tar = _dataset_tar(tmp_path)
    with pytest.raises(FeatureError, match="accounting"):
        _extract(make_stub_extractor(), tar, tmp_path / "f1" / "x.parquet", chunk_images=2)


def test_f1_row_count_mismatch_in_a_chunk_result_raises(tmp_path, monkeypatch):
    real = F._process_chunk

    def short_features(*args, **kwargs):
        ids, archives, feats, failures = real(*args, **kwargs)
        return ids, archives, feats[:-1], failures  # ids longer than the feature matrix

    monkeypatch.setattr(F, "_process_chunk", short_features)
    tar = _dataset_tar(tmp_path)
    with pytest.raises(FeatureError, match="row count"):
        _extract(make_stub_extractor(), tar, tmp_path / "f1b" / "x.parquet", chunk_images=2)


# Mutant A (real wrapper): DINOv2 concatenation is class token first, then the mean patch token.

class _FakeDinov2Backbone(torch.nn.Module):
    def __init__(self, cls: torch.Tensor, patches: torch.Tensor):
        super().__init__()
        self.cls = cls
        self.patches = patches

    def forward_features(self, x):
        n = x.shape[0]
        return {"x_norm_clstoken": self.cls.expand(n, -1), "x_norm_patchtokens": self.patches.expand(n, -1, -1)}


def test_mutant_a_real_dinov2_wrapper_is_class_token_then_mean_patch():
    cls = torch.tensor([[1.0, 2.0, 3.0, 4.0]])
    patches = torch.arange(3 * 4, dtype=torch.float32).reshape(1, 3, 4) * 10.0
    wrapper = F._Dinov2Feature(_FakeDinov2Backbone(cls, patches))
    out = wrapper(torch.zeros(2, 3, 224, 224))
    assert out.shape == (2, 8)
    assert torch.equal(out[:, :4], cls.expand(2, -1)), "class token must come first"
    assert torch.allclose(out[:, 4:], patches.mean(dim=1).expand(2, -1)), "mean patch token must follow"


# F2: non-finite feature values are rejected by the part check (the chunk is redone) and at finalise.

def test_f2_part_with_nan_features_is_redone_on_resume(tmp_path):
    big = tmp_path / "big.tar"
    out = tmp_path / "nan" / "big.parquet"

    def nan_first_feature(table):
        return _set_column(table, "f0", [float("nan")] * table.num_rows, pa.float32())

    resumed, calls, done = _resume_calls_after_kill(big, out, edit_part0=nan_first_feature)
    ids, _, feats = _read_out(resumed)
    assert np.isfinite(feats).all()
    assert calls == 400 - 2 * (done - 1), "the damaged chunk must be redone and only it"


def test_f2_finalise_rejects_non_finite_values(tmp_path, monkeypatch):
    big = tmp_path / "big2.tar"
    out = tmp_path / "nan2" / "big.parquet"
    _kill_partway(big, out)
    work = F.work_dir_for(out)
    _rewrite_part(work / "part-00000.parquet",
                  lambda t: _set_column(t, "f0", [float("inf")] * t.num_rows, pa.float32()))
    monkeypatch.setattr(F, "_part_is_valid", lambda *a, **k: True)  # the part check is bypassed on purpose
    with pytest.raises(FeatureError, match="non-finite"):
        _extract(make_stub_extractor(), big, out, batch_size=4, chunk_images=2)
    assert not out.exists()


# F3: a readable part whose ID set, failure count or hash is wrong is redone. Each case is a separate test.

def test_f3_wrong_id_set_is_redone(tmp_path):
    big = tmp_path / "big3.tar"
    out = tmp_path / "f3ids" / "big.parquet"

    def wrong_ids(table):
        ids = table.column("image_id").to_pylist()
        ids[0] = "IMG_99999.png"  # readable, right shape, but not this chunk's image
        return _set_column(table, "image_id", ids, pa.string())

    resumed, calls, done = _resume_calls_after_kill(big, out, edit_part0=wrong_ids)
    ids, _, _ = _read_out(resumed)
    assert "IMG_99999" not in ids and len(ids) == len(set(ids)) == 400
    assert calls == 400 - 2 * (done - 1)


def test_f3_wrong_failure_count_is_redone(tmp_path):
    big = tmp_path / "big4.tar"
    out = tmp_path / "f3fail" / "big.parquet"

    def extra_failure(text):
        return text + json.dumps({"image_id": "IMG_99998", "member": "x", "container": "big/images.zip",
                                  "archive": "images", "error": "OSError", "message": "fake"}) + "\n"

    resumed, calls, done = _resume_calls_after_kill(big, out, edit_failures0=extra_failure)
    ids, _, _ = _read_out(resumed)
    assert len(ids) == len(set(ids)) == 400
    assert calls == 400 - 2 * (done - 1)


def test_f3_wrong_hash_is_redone(tmp_path):
    big = tmp_path / "big5.tar"
    out = tmp_path / "f3hash" / "big.parquet"

    def wrong_hash(table):
        return _set_column(table, "pipeline_hash", ["0" * 64] * table.num_rows, pa.string())

    resumed, calls, done = _resume_calls_after_kill(big, out, edit_part0=wrong_hash)
    _, hashes, _ = _read_out(resumed)
    assert set(hashes) == {make_stub_extractor().pipeline_hash}
    assert calls == 400 - 2 * (done - 1)


# F4: the lock is created with O_CREAT|O_EXCL; takeover only on proof of death; another host with job "none" is live.

def test_f4_lock_is_created_exclusively(tmp_path, monkeypatch):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "excl" / "x.parquet"
    flags_seen: list[int] = []
    real_open = os.open

    def recording_open(path, flags, *args, **kwargs):
        if str(path).endswith(F.LOCK_NAME):
            flags_seen.append(flags)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", recording_open)
    _extract(make_stub_extractor(), tar, out, chunk_images=2)
    assert flags_seen and all(f & os.O_EXCL and f & os.O_CREAT for f in flags_seen)


def test_f4_other_host_with_job_none_counts_as_live(tmp_path, monkeypatch):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "none_host" / "x.parquet"
    _lock_path(out).parent.mkdir(parents=True)
    _lock_path(out).write_text(json.dumps({"job_id": "none", "host": "elsewhere-node", "pid": 1}))
    monkeypatch.setattr(F, "_slurm_job_running", lambda job_id: False)
    with pytest.raises(FeatureError, match="holds"):
        _extract(make_stub_extractor(), tar, out, chunk_images=2)


def test_f4_other_host_with_gone_real_job_is_taken_over(tmp_path, monkeypatch):
    tar = _dataset_tar(tmp_path)
    out = tmp_path / "gone" / "x.parquet"
    _lock_path(out).parent.mkdir(parents=True)
    _lock_path(out).write_text(json.dumps({"job_id": "4343", "host": "elsewhere-node", "pid": 1}))
    monkeypatch.setattr(F, "_slurm_job_running", lambda job_id: False)
    assert _extract(make_stub_extractor(), tar, out, chunk_images=2).exists()


# F5: safetensors is declared in the features extra (it is imported by the EfficientNet loader).

def test_f5_features_extra_declares_safetensors():
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = {re.split(r"[<>=!~\[ ;]", item)[0].lower() for item in data["project"]["optional-dependencies"]["features"]}
    assert "safetensors" in names


# ---------- repair cycle 3 (review-10 cycle 3): N1 takeover race, N2 cleanup on failure, N3 F6 warning ----------

def _lock_record(job: str, output: str) -> bytes:
    return json.dumps({"job_id": job, "host": socket.gethostname(), "pid": os.getpid(), "output": output},
                      sort_keys=True).encode("utf-8")


def test_n1_takeover_race_leaves_the_other_runs_lock_intact(tmp_path, monkeypatch):
    """Probe T1: run X reads a dead holder's lock; run Y takes it over and creates its lock; then X continues.

    X must be refused and Y's lock must stay where Y put it.
    """
    out = tmp_path / "t1" / "x.parquet"
    work = F.work_dir_for(out)
    work.mkdir(parents=True)
    lock = work / F.LOCK_NAME
    dead_record = json.dumps({"job_id": "999", "host": socket.gethostname(), "pid": _dead_pid()}).encode("utf-8")
    lock.write_bytes(dead_record)
    real_proven_dead = F._proven_dead
    y_record = _lock_record("y-run", str(out))

    def run_y_then_answer(held):
        # Run Y, between X's read and X's rename: it moves the dead holder's lock away and creates its own.
        if not monkeypatch_state:
            monkeypatch_state.append("Y ran")
            os.rename(lock, lock.with_name(lock.name + ".y-stale"))
            (lock.with_name(lock.name + ".y-stale")).unlink()
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            with os.fdopen(fd, "wb") as fh:
                fh.write(y_record)
        return real_proven_dead(held)

    monkeypatch_state: list[str] = []
    monkeypatch.setattr(F, "_proven_dead", run_y_then_answer)
    with pytest.raises(FeatureError, match="holds"):
        F._acquire_lock(work, out)
    assert monkeypatch_state == ["Y ran"]
    assert lock.read_bytes() == y_record, "run X deleted run Y's lock"


def test_n2_failed_lock_write_leaves_no_lock_file(tmp_path, monkeypatch):
    out = tmp_path / "n2" / "x.parquet"
    work = F.work_dir_for(out)
    work.mkdir(parents=True)

    def disk_full(fd):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", disk_full)
    with pytest.raises(OSError, match="No space"):
        F._acquire_lock(work, out)
    assert not (work / F.LOCK_NAME).exists(), "a failed create must not leave a lock behind"


def test_n3_f6_warning_for_an_unregistered_test_like_archive(tmp_path):
    train = _zip([("ISIC_0000100.jpg", _jpg(100))])
    extra = _zip([("ISIC_0000300.jpg", _jpg(300))])
    tar = _tar(tmp_path / "f6.tar", [
        ("milk10k/MILK10k_Training_Input.zip", train),
        ("milk10k/MILK10k_Test_Input_extra.zip", extra),
    ])
    with pytest.warns(UserWarning, match="looks like a test archive"):
        out = _extract(make_stub_extractor(), tar, tmp_path / "f6" / "x.parquet", dataset="milk10k")
    manifest = json.loads(out.with_name("x.manifest.json").read_text(encoding="utf-8"))
    assert manifest["archive_warnings"] == ["MILK10k_Test_Input_extra"]
