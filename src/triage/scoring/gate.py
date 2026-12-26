"""Quality gate (plan.md Task 11): RETAKE for unusable photos, OUT_OF_SCOPE for photos that are not skin lesions.

`check(image_bytes, gate)` runs the gate's measures in order. Quality measures (stage "quality") give RETAKE with
the names of every failing measure. The scope measure (stage "scope") runs only when the quality measures pass,
and gives OUT_OF_SCOPE. A gate must hold every required measure (REQUIRED_MEASURES), with a finite cut-off each.
A measure that raises, or gives a non-finite value, is a failed measure (RETAKE). An outer guard makes any other
internal exception a RETAKE too, so `check` never raises on image data.

Cut-offs are fitted, never typed: `fit_cutoffs` sets each one at the 1% tail of a reference group. The fit is
recorded in configs/gate.yaml with the commit it ran from and the hashes of its outputs. `load_gate` refuses to run
while any reference group is unfitted, and the scope measure refuses to run on the dermoscopy reference alone.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import warnings
import zipfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Iterator, Literal

import numpy as np
import pandas as pd
import yaml
from PIL import Image

from triage.config import REPO_ROOT
from triage.data.download import image_id_from_member
from triage.data.splits import LeakageError
from triage.scoring.features import Extractor, decode_image, embed

GATE_PATH = REPO_ROOT / "configs" / "gate.yaml"
WORK_SIDE = 512
TARGET_SHARE = 0.01
PASS, RETAKE, OUT_OF_SCOPE = "PASS", "RETAKE", "OUT_OF_SCOPE"
QUALITY, SCOPE = "quality", "scope"
REFERENCE_GROUPS = ("isic2019_train", "fitzpatrick17k_pool")  # closed allowlist (R11 M6)
REQUIRED_MEASURES: Mapping[str, str] = {
    "short_side": QUALITY, "blur": QUALITY, "exposure_black": QUALITY, "exposure_white": QUALITY, "scope": SCOPE,
}
# The side on which each required measure fails (R11 cycle 3 route 4). Pinned: a gate with any other side is refused.
REQUIRED_SIDES: Mapping[str, str] = {
    "short_side": "low", "blur": "low", "exposure_black": "high", "exposure_white": "high", "scope": "high",
}
SIDES = ("low", "high")  # the only sides a measure may fail on; any other side is a failed measure, never a pass
ISIC_DATASET = "isic2019"
ISIC_FIT_SPLIT = "train"
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")
ALLOWED_FORMATS = ("JPEG", "PNG", "MPO")  # R11 L10: the only formats decoded. MPO (phone JPEGs with a second frame) is R11 cycle 1
# finding 3: only frame 0 is decoded, and every header check is made on frame 0.
# 8-bit modes; any other mode (16-bit, I, F, ...) is a wide mode with a quarter of the pixel cap (R11 finding 4).
EIGHT_BIT_MODES = frozenset({"1", "L", "P", "LA", "PA", "RGB", "RGBA", "RGBX", "CMYK", "YCbCr", "LAB", "HSV"})
WIDE_MODE_DIVISOR = 4
# Engineering limits, not fitted. A photo whose long side is more than MAX_ASPECT times its short side is refused
# before any resize. With WORK_SIDE 512 the working copy is then at most 512 x 4096 px = 2,097,152 px (2.1 MP), so
# this aspect limit alone bounds the working copy. A separate working-copy pixel budget could never trigger, and was
# removed (R11 cycle 1 finding 5).
# The header limits here mirror features.decode_image, which is hashed into pipeline_hash and so is not edited here.
# tests/scoring/test_gate.py checks that both refuse the same headers at every boundary.
# Residual risks (R11 findings 6 and 7, review-10 F2): an 8:1 strip passes the quality measures by design, so only the
# scope measure can refuse it. A corrupt JPEG that still decodes is not integrity-checked; no route to detect it was
# found. A JPEG cut in the middle and closed with a valid end marker is padded by the library and is not detected
# (open hazard, DECODE_RULE). PNG data must inflate to exactly the length its header implies, so that case is refused.
# Transparency is refused by decode_image (its transparency rule), so a transparent photo arrives here as "unreadable".
MAX_ASPECT = 8.0
COPY_CHUNK = 1 << 24
RIDGE = 1e-6  # relative ridge on the covariance before inversion (scope)
COMMIT_RE = re.compile(r"[0-9a-f]{40}")


class GateError(Exception):
    """Base error for the quality gate."""


class GateNotReady(GateError):
    """A reference group is unfitted, so the gate must not run."""


class FitError(GateError):
    """The reference fit cannot be made from its inputs."""


@dataclass(frozen=True)
class GateResult:
    status: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Measure:
    name: str
    stage: Literal["quality", "scope"]
    fails: Literal["low", "high"]
    compute: Callable[[Image.Image, Image.Image], float]  # (decoded RGB original, working RGB image)

    def __post_init__(self) -> None:
        if self.stage not in (QUALITY, SCOPE) or self.fails not in ("low", "high"):
            raise GateError(f"measure {self.name!r}: bad stage {self.stage!r} or side {self.fails!r}")


def _is_finite(value: object) -> bool:
    try:
        return math.isfinite(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def _cutoff_value(c: object) -> float | None:
    """The cut-off as an exact finite float, or None (R11 cycle 2 F1).

    float() returns an exact float even for a float subclass, so the subclass's own comparison methods are never used.
    """
    try:
        v = float(c)  # type: ignore[arg-type]
    except Exception:
        return None
    return v if type(v) is float and math.isfinite(v) else None


def _validate(measures: Sequence[Measure], cutoffs: Mapping[str, float], max_pixels: int) -> None:
    """Raises GateError unless the measures, cut-offs and pixel cap form a valid gate.

    Run at construction and again on every check (R11 cycle 2 F2): Python cannot stop object.__setattr__ on a frozen
    dataclass, so the gate's fields are re-validated before use.
    """
    names = [m.name for m in measures]
    if len(set(names)) != len(names):
        raise GateError(f"duplicate measure names: {names}")
    missing = [n for n in REQUIRED_MEASURES if n not in names]
    if missing:
        raise GateError(f"gate is missing required measures {missing}")
    for m in measures:
        if m.name in REQUIRED_MEASURES and m.stage != REQUIRED_MEASURES[m.name]:
            raise GateError(f"measure {m.name!r} must have stage {REQUIRED_MEASURES[m.name]!r}")
        if type(m.fails) is not str or m.fails not in SIDES:
            raise GateError(f"measure {m.name!r}: side {m.fails!r} is not one of {SIDES}")
        if m.name in REQUIRED_SIDES and m.fails != REQUIRED_SIDES[m.name]:
            raise GateError(f"measure {m.name!r} must fail on the {REQUIRED_SIDES[m.name]!r} side")
    missing_cut = [n for n in names if n not in cutoffs]
    if missing_cut:
        raise GateError(f"no cut-off for measures {missing_cut}")
    if type(max_pixels) is not int or max_pixels <= 0:
        raise GateError("max_pixels must be positive")


@dataclass(frozen=True)
class Gate:
    measures: tuple[Measure, ...]
    cutoffs: Mapping[str, float]
    max_pixels: int

    def __post_init__(self) -> None:
        # R11 cycle 1 finding 1: the cut-offs are copied (as floats) and exposed read-only, so the caller's dict
        # cannot change them after construction. A non-finite value is refused here and again at check time.
        for k, v in self.cutoffs.items():
            if not _is_finite(v):
                raise GateError(f"non-finite cut-off(s) [{k!r}]")
        object.__setattr__(self, "cutoffs", MappingProxyType({k: float(v) for k, v in self.cutoffs.items()}))
        _validate(self.measures, self.cutoffs, self.max_pixels)


# Engineering limits, not fitted (R11 cycle 3 follow-up 2). An inverse is only nearly symmetric, so symmetry is judged
# relative to the largest entry. The precision must be strictly positive definite (coordinator correction 2026-12-23):
# the largest eigenvalue is above 0 and the smallest is above PD_FLOOR times the largest. A zero or singular precision
# gives distance 0 for every photo, so it would pass everything; it is refused. fit_scope_reference symmetrises its
# inverse before it is stored.
SYM_TOL = 1e-9
PD_FLOOR = 1e-12


def _check_matrices(name: str, mean: np.ndarray, precision: np.ndarray) -> None:
    """Refuses a reference whose mean or precision is not finite, not shaped (d,) and (d,d), not symmetric, or not strictly
    positive definite.

    Symmetry is checked before eigvalsh, which reads only one triangle. Raises GateError only, never LinAlgError.
    """
    try:
        mean = np.asarray(mean, dtype=np.float64)
        precision = np.asarray(precision, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise GateError(f"reference {name!r} has a non-numeric mean or precision") from exc
    if not (np.all(np.isfinite(mean)) and np.all(np.isfinite(precision))):
        raise GateError(f"reference {name!r} has a non-finite mean or precision")
    if mean.ndim != 1 or mean.shape[0] < 1 or precision.shape != (mean.shape[0], mean.shape[0]):
        raise GateError(f"reference {name!r}: precision must be square with the mean's length, "
                        f"got mean {mean.shape} and precision {precision.shape}")
    scale = float(np.abs(precision).max())
    if float(np.abs(precision - precision.T).max()) > SYM_TOL * scale:
        raise GateError(f"reference {name!r}: precision is not symmetric")
    # Threat model fix 3: an overflow or a failed eigenvalue iteration is a GateError, never a raw numpy exception.
    try:
        with np.errstate(over="raise", invalid="raise"):
            eig = np.linalg.eigvalsh((precision + precision.T) / 2)
    except (np.linalg.LinAlgError, FloatingPointError, ValueError, OverflowError) as exc:
        raise GateError(f"reference {name!r}: eigenvalue step failed ({type(exc).__name__})") from exc
    top = float(eig.max())
    if not top > 0 or not float(eig.min()) > PD_FLOOR * top:
        raise GateError(f"reference {name!r}: precision is not strictly positive definite")


def _float_copy(name: str, value: object) -> np.ndarray:
    """A read-only float64 copy of one reference array (threat model 2026-12-23-19, fixes 1 and 2).

    Only real float and integer arrays are accepted; complex, boolean, object and text arrays are refused.
    """
    try:
        raw = np.asarray(value)
    except (TypeError, ValueError) as exc:
        raise GateError(f"reference {name!r} has an array that cannot be read") from exc
    if raw.dtype.kind not in "fiu":
        raise GateError(f"reference {name!r}: array dtype {raw.dtype} is refused (float or integer only)")
    arr = np.array(raw, dtype=np.float64, copy=True)
    arr.setflags(write=False)
    return arr


@dataclass(frozen=True)
class ScopeReference:
    name: str
    mean: np.ndarray
    precision: np.ndarray
    pipeline_hash: str

    def __post_init__(self) -> None:
        if self.name not in REFERENCE_GROUPS:
            raise GateError(f"{self.name!r} is not an allowed reference group {REFERENCE_GROUPS}")
        # The reference keeps its own read-only copies: later changes to the caller's arrays have no effect.
        mean = _float_copy(self.name, self.mean)
        precision = _float_copy(self.name, self.precision)
        _check_matrices(self.name, mean, precision)
        object.__setattr__(self, "mean", mean)
        object.__setattr__(self, "precision", precision)


def work_size(width: int, height: int) -> tuple[int, int]:
    """The size of the working copy: short side WORK_SIDE, aspect ratio kept."""
    scale = WORK_SIDE / min(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def to_work(img: Image.Image) -> Image.Image:
    """The short side resized to WORK_SIDE (bilinear), aspect ratio kept."""
    return img.resize(work_size(*img.size), Image.BILINEAR)


def _short_side(orig: Image.Image, work: Image.Image) -> float:
    return float(min(orig.size))


def _laplacian_variance(orig: Image.Image, work: Image.Image) -> float:
    g = np.asarray(work.convert("L"), dtype=np.float64)
    lap = 4.0 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def _pure_share(value: int) -> Callable[[Image.Image, Image.Image], float]:
    def share(orig: Image.Image, work: Image.Image) -> float:
        pixels = np.asarray(orig)
        return float(np.all(pixels == value, axis=-1).mean())

    return share


def quality_measures() -> tuple[Measure, ...]:
    """The four quality measures (no scope). Order is the order of the reasons reported."""
    return (
        Measure("short_side", QUALITY, "low", _short_side),
        Measure("blur", QUALITY, "low", _laplacian_variance),
        Measure("exposure_black", QUALITY, "high", _pure_share(0)),
        Measure("exposure_white", QUALITY, "high", _pure_share(255)),
    )


def _fails(measure: Measure, value: float, cutoff: float) -> bool:
    if not math.isfinite(cutoff) or not math.isfinite(value):
        return True  # fail safe: a value or cut-off that cannot be compared is a RETAKE, never a pass
    side = measure.fails
    if type(side) is not str or side not in SIDES:
        return True  # R11 cycle 3 route 4: an unknown side fails the measure; it is never compared as "high"
    return value < cutoff if side == "low" else value > cutoff


def _value(measure: Measure, orig: Image.Image, work: Image.Image) -> float | None:
    """The measure's value, or None when the measure raises (a failed measure, R11 M4)."""
    try:
        return float(measure.compute(orig, work))
    except Exception:
        return None


def _measure_fails(measure: Measure, orig: Image.Image, work: Image.Image, cutoff: float) -> bool:
    value = _value(measure, orig, work)
    return value is None or _fails(measure, value, cutoff)


def _refuse_before_decode(data: bytes, max_pixels: int) -> str | None:
    """Reads the header only. Returns a RETAKE reason, or None when the image may be decoded."""
    if not data:
        return "unreadable"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as head:  # for MPO this is frame 0 (R11 cycle 1 finding 3)
                fmt, (width, height), mode = head.format, head.size, head.mode
    except Image.DecompressionBombError:
        return "oversized"
    except Exception:  # any header problem is an unreadable photo (T11.1), never an exception
        return "unreadable"
    if fmt not in ALLOWED_FORMATS:
        return "unsupported_format"
    if width < 1 or height < 1:
        return "unreadable"
    limit = max_pixels if mode in EIGHT_BIT_MODES else max_pixels // WIDE_MODE_DIVISOR  # finding 4
    if width * height > limit:
        return "oversized"
    if max(width, height) > MAX_ASPECT * min(width, height):
        return "extreme_aspect"
    return None


def check(image_bytes: bytes, gate: Gate) -> GateResult:
    """PASS, RETAKE or OUT_OF_SCOPE for one image. Never raises: an internal error is a RETAKE."""
    try:
        return _check(image_bytes, gate)
    except Exception:  # outer guard (R11 M4); the per-measure handling above is the primary defence
        return GateResult(RETAKE, ("internal_error",))


def _check(image_bytes: bytes, gate: Gate) -> GateResult:
    # R11 cycle 2 F1 and F2: the gate is read once into locals and validated on every call. Every comparison below uses
    # the sanitised copies in `cut`, never the gate's own attributes.
    measures = tuple(gate.measures)
    cutoffs = gate.cutoffs
    max_pixels = gate.max_pixels
    try:
        _validate(measures, cutoffs, max_pixels)
    except GateError:
        return GateResult(RETAKE, ("internal_error",))
    # R11 cycle 1 finding 1: a cut-off that is not a finite float gives RETAKE for its measure, never PASS.
    cut: dict[str, float] = {}
    bad_cutoffs = []
    for m in measures:
        value = _cutoff_value(cutoffs[m.name])
        if value is None:
            bad_cutoffs.append(m.name)
        else:
            cut[m.name] = value
    if bad_cutoffs:
        return GateResult(RETAKE, tuple(bad_cutoffs))
    refusal = _refuse_before_decode(image_bytes, max_pixels)
    if refusal is not None:
        return GateResult(RETAKE, (refusal,))
    try:
        orig = decode_image(image_bytes)
    except Exception:  # corrupt or truncated data of any kind is a RETAKE (T11.1)
        return GateResult(RETAKE, ("unreadable",))
    work = to_work(orig)
    failed = tuple(
        m.name for m in measures
        if m.stage == QUALITY and _measure_fails(m, orig, work, cut[m.name])
    )
    if failed:
        return GateResult(RETAKE, failed)
    for m in measures:
        if m.stage != SCOPE:
            continue
        value = _value(m, orig, work)
        if value is None or not math.isfinite(value):  # a scope value that cannot be computed is a RETAKE
            return GateResult(RETAKE, (m.name,))
        if _fails(m, value, cut[m.name]):
            return GateResult(OUT_OF_SCOPE, (m.name,))
    return GateResult(PASS, ())


def mahalanobis(x: np.ndarray, ref: ScopeReference) -> float:
    d = np.asarray(x, dtype=np.float64) - ref.mean
    return float(np.sqrt(d @ ref.precision @ d))


def validate_references(references: Sequence[ScopeReference], pipeline_hash: str) -> None:
    """The whole reference set, before any scoring: no duplicates, both groups present, same pipeline, finite."""
    names = [r.name for r in references]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise GateError(f"duplicate reference groups {dup}")
    missing = [g for g in REFERENCE_GROUPS if g not in names]
    if missing:
        raise GateNotReady(f"scope needs both reference groups; missing {missing}")
    for r in references:
        if r.pipeline_hash != pipeline_hash:
            raise GateError(f"scope reference {r.name!r} was fitted with a different pipeline_hash")
        _check_matrices(r.name, r.mean, r.precision)


def scope_measure(extractor: Extractor, references: Sequence[ScopeReference]) -> Measure:
    """Distance to the nearer reference group. Needs both groups; the dermoscopy reference alone is refused."""
    validate_references(references, extractor.pipeline_hash)
    refs = tuple(references)

    def distance(orig: Image.Image, work: Image.Image) -> float:
        x = embed(extractor, [orig])[0].astype(np.float64)
        ds = [mahalanobis(x, r) for r in refs]
        # Every group is measured; one non-finite distance makes the value NaN (a RETAKE), never order-dependent.
        return min(ds) if all(math.isfinite(d) for d in ds) else float("nan")

    return Measure("scope", SCOPE, "high", distance)


def fit_scope_reference(name: str, features: np.ndarray, pipeline_hash: str) -> ScopeReference:
    """Mean and precision (inverse covariance, lightly ridged) of one reference group's features."""
    x = np.asarray(features, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] <= x.shape[1]:
        raise FitError(f"need a 2-D feature matrix with more rows than columns, got {x.shape}")
    if not np.all(np.isfinite(x)):
        raise FitError("scope features contain non-finite values (NaN or inf); refusing to fit")
    mean = x.mean(axis=0)
    cov = np.cov(x, rowvar=False)
    d = cov.shape[0]
    cov = cov + RIDGE * (np.trace(cov) / d) * np.eye(d)
    try:
        prec = np.linalg.inv(cov)
    except np.linalg.LinAlgError as exc:
        raise FitError(f"reference {name!r}: covariance is singular; refusing to fit") from exc
    prec = (prec + prec.T) / 2  # an inverse is only nearly symmetric; the quadratic form is unchanged
    _check_matrices(name, mean, prec)  # strict positive definiteness, at fit as at load and construction
    return ScopeReference(name, mean, prec, pipeline_hash)


def save_scope_reference(ref: ScopeReference, path: str | Path) -> str:
    """Writes the reference as .npz and returns its sha256. The arrays stay out of git."""
    path = Path(path)
    if path.suffix != ".npz":
        raise FitError("a scope reference is saved as .npz")
    np.savez(path, mean=ref.mean, precision=ref.precision, name=np.array(ref.name),
             pipeline_hash=np.array(ref.pipeline_hash))
    return _sha256_file(path)


def load_scope_reference(path: str | Path, expected_sha256: str, expected_pipeline_hash: str) -> ScopeReference:
    if _sha256_file(path) != expected_sha256:
        raise FitError(f"scope reference {path} does not match its recorded sha256")
    with np.load(path, allow_pickle=False) as data:
        ref = ScopeReference(str(data["name"]), data["mean"], data["precision"], str(data["pipeline_hash"]))
    if ref.pipeline_hash != expected_pipeline_hash:
        raise GateError("scope reference was fitted with a different pipeline_hash")
    return ref


def fit_cutoffs(values: Mapping[str, np.ndarray], measures: Sequence[Measure], share: float = TARGET_SHARE) -> dict[str, float]:
    """Each cut-off is the `share` tail of its reference values, on the failing side."""
    cutoffs: dict[str, float] = {}
    for m in measures:
        v = np.asarray(values[m.name], dtype=np.float64)
        if v.size == 0 or not np.all(np.isfinite(v)):
            raise FitError(f"measure {m.name!r}: reference values must be non-empty and finite")
        cutoffs[m.name] = float(np.quantile(v, share if m.fails == "low" else 1.0 - share))
    return cutoffs


def reject_share(values: np.ndarray, measure: Measure, cutoff: float) -> float:
    v = np.asarray(values, dtype=np.float64)
    return float(np.mean(v < cutoff) if measure.fails == "low" else np.mean(v > cutoff))


def rows_for_fit(split: pd.DataFrame, ids: Sequence[str]) -> pd.DataFrame:
    """The split rows for these ids. FitError for an unknown id; LeakageError for any row that is not ISIC train."""
    if split["image_id"].duplicated().any():
        raise FitError("split file has duplicate image_id rows")
    missing = sorted(set(ids) - set(split["image_id"]))
    if missing:
        raise FitError(f"{len(missing)} fit ids are not in the split file, e.g. {missing[0]!r}")
    rows = split[split["image_id"].isin(list(ids))]
    bad = rows[(rows["dataset"] != ISIC_DATASET) | (rows["split"] != ISIC_FIT_SPLIT)]
    if len(bad):
        raise LeakageError(
            f"{len(bad)} fit rows are not ISIC {ISIC_FIT_SPLIT}: splits {sorted(set(bad['split']))}, "
            f"datasets {sorted(set(bad['dataset']))}"
        )
    return rows


def fit_commit() -> str:
    """The commit the fit runs from. It must be a full sha that exists in this repository (R11 L12)."""
    commit = os.environ.get("TRIAGE_GIT_COMMIT", "")
    if not COMMIT_RE.fullmatch(commit):
        raise FitError("TRIAGE_GIT_COMMIT must be the full 40-character commit the fit runs from; refusing to fit")
    probe = subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],
                           capture_output=True)
    if probe.returncode != 0:
        raise FitError(f"commit {commit} is not in the repository; refusing to fit")
    return commit


@contextmanager
def _staged_zip(tar: tarfile.TarFile, member: tarfile.TarInfo, local_tmp: str) -> Iterator[Path]:
    """Copy one zip out of the tar to node-local storage with chunked writes (cluster.md, Errno 14 on /scratch)."""
    tmpdir = Path(tempfile.mkdtemp(prefix="gate-zip-", dir=local_tmp))
    path = tmpdir / "staged.zip"
    try:
        src = tar.extractfile(member)
        if src is None:
            raise FitError(f"cannot read {member.name}")
        with open(path, "wb") as dst:
            shutil.copyfileobj(src, dst, COPY_CHUNK)
            dst.flush()
            os.fsync(dst.fileno())
        yield path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(COPY_CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def fit_isic_reference(tar_path: str | Path, split_csv: str | Path, checksum_file: str | Path,
                       values_csv: str | Path, local_tmp: str | None = None) -> dict:
    """Measures every ISIC train image in the tar (blur, exposure, short side) and fits the 1% cut-offs.

    Only ISIC train ids are decoded. Calib, test and other rows are counted and never read. Every train image is
    either measured or listed as a failure; nothing is dropped silently. Writes one CSV row per train image.
    """
    commit = fit_commit()
    tar_path, split_csv = Path(tar_path), Path(split_csv)
    tar_sha = _sha256_file(tar_path)
    registered = Path(checksum_file).read_text().split()[0]
    if tar_sha != registered:
        raise FitError("ISIC tar sha256 does not match the registered checksum; refusing to fit")
    split = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
    train_ids = split.loc[split["split"] == ISIC_FIT_SPLIT, "image_id"].tolist()
    rows_for_fit(split, train_ids)
    wanted = set(train_ids)
    measures = quality_measures()
    max_pixels = int(yaml.safe_load(GATE_PATH.read_text())["limits"]["max_pixels"])
    local = local_tmp or os.environ.get("TRIAGE_LOCAL_TMP") or tempfile.gettempdir()

    values: dict[str, list[float]] = {m.name: [] for m in measures}
    measured_ids: list[str] = []
    failed: dict[str, str] = {}
    skipped = Counter()
    seen: set[str] = set()
    with tarfile.open(tar_path) as tar:
        for member in tar:
            if member.isdir():
                continue
            if not member.name.endswith(".zip"):
                skipped["non_zip_member"] += 1
                continue
            with _staged_zip(tar, member, local) as zpath, zipfile.ZipFile(zpath) as zf:
                for info in zf.infolist():
                    name = info.filename
                    if name.endswith("/") or not name.lower().endswith(IMAGE_SUFFIXES):
                        skipped["non_image_in_zip"] += 1
                        continue
                    image_id = image_id_from_member(name)
                    if image_id not in wanted:
                        skipped["not_train"] += 1
                        continue
                    if image_id in seen:
                        raise FitError(f"image {image_id} appears twice in the ISIC archive")
                    seen.add(image_id)
                    data = zf.read(info)
                    refusal = _refuse_before_decode(data, max_pixels)
                    if refusal is not None:
                        failed[image_id] = refusal
                        continue
                    try:
                        orig = decode_image(data)
                    except Exception:
                        failed[image_id] = "unreadable"
                        continue
                    work = to_work(orig)
                    for m in measures:
                        values[m.name].append(m.compute(orig, work))
                    measured_ids.append(image_id)
    missing = sorted(wanted - seen)
    if missing:
        raise FitError(f"{len(missing)} ISIC train ids are not in the tar, e.g. {missing[0]!r}")

    arrays = {k: np.asarray(v, dtype=np.float64) for k, v in values.items()}
    cutoffs = fit_cutoffs(arrays, measures)
    rejects = {m.name: reject_share(arrays[m.name], m, cutoffs[m.name]) for m in measures}
    any_reject = np.zeros(len(measured_ids), dtype=bool)
    for m in measures:
        any_reject |= np.asarray([_fails(m, v, cutoffs[m.name]) for v in arrays[m.name]], dtype=bool)

    with open(values_csv, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["image_id", "status"] + [m.name for m in measures])
        for i, image_id in enumerate(measured_ids):
            writer.writerow([image_id, "measured"] + [repr(float(arrays[m.name][i])) for m in measures])
        for image_id, reason in sorted(failed.items()):
            writer.writerow([image_id, reason] + [""] * len(measures))

    return {
        "tar_sha256": tar_sha,
        "split_csv_sha256": _sha256_file(split_csv),
        "checksum_file": str(checksum_file),
        "commit": commit,
        "split_selection": f"split == {ISIC_FIT_SPLIT!r}",
        "n_train_ids": len(train_ids),
        "n_measured": len(measured_ids),
        "n_failed": len(failed),
        "failed": dict(sorted(failed.items())),
        "skipped_not_train": skipped["not_train"],
        "skipped_members": {k: v for k, v in skipped.items() if k != "not_train"},
        "cutoffs": cutoffs,
        "reject_share": rejects,
        "any_quality_reject_share": float(any_reject.mean()) if len(measured_ids) else float("nan"),
        "values_csv": str(values_csv),
    }


def load_gate(path: str | Path = GATE_PATH) -> Gate:
    """Refuses while any reference group is unfitted. Checks the groups and cut-offs in the file first (R11 H2, M6)."""
    cfg = yaml.safe_load(Path(path).read_text())
    for group, ref in cfg["references"].items():
        if group not in REFERENCE_GROUPS:
            raise GateError(f"{group!r} is not an allowed reference group {REFERENCE_GROUPS}")
        for name, entry in (ref.get("cutoffs") or {}).items():
            value = entry.get("value")
            if not _is_finite(value):
                raise GateError(f"{group}.{name}: non-finite cut-off {value!r}")
    open_groups = [
        f"{name}: {ref.get('reason', 'unfitted')}"
        for name, ref in cfg["references"].items() if ref.get("status") != "fitted"
    ]
    reason = "; ".join(open_groups) if open_groups else (
        "both groups fitted, but the cut-off combination rule and the scope artifact are not built"
    )
    raise GateNotReady(f"gate not ready ({cfg.get('status')}): {reason}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.scoring.gate")
    sub = parser.add_subparsers(dest="command", required=True)
    fit = sub.add_parser("fit-isic", help="fit the ISIC train reference (train rows only)")
    fit.add_argument("--tar", required=True)
    fit.add_argument("--splits", required=True)
    fit.add_argument("--checksum", required=True)
    fit.add_argument("--values-csv", required=True)
    fit.add_argument("--json-out", required=True)
    args = parser.parse_args(argv)
    if args.command == "fit-isic":
        result = fit_isic_reference(args.tar, args.splits, args.checksum, args.values_csv)
        Path(args.json_out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
