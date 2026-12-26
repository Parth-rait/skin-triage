"""Feature extraction for Task 10 (plan.md 9, Task 10).

Each model turns an image into a fixed-width vector. `extract` streams one dataset tar and writes a Parquet
file with image_id, pipeline_hash and f0..fN, one row per input image. An image that cannot be read or decoded
is written to a failures sidecar (JSON lines) instead, and the two sets are checked to cover every input.

Resume: the tar is split into chunks of `chunk_images` inputs, in a fixed order. Each finished chunk is a
pair of part files (failures first, then the Parquet part, which is the completion marker). A restarted run
skips finished chunks and refuses to continue if the tar, pipeline_hash, id rule or chunk size changed.

Decode rule (DECODE_RULE): the format, pixel count and aspect ratio are checked from the header of frame 0 before any
pixel is decoded; fully opaque alpha, and a palette whose transparent entries no pixel uses, are accepted; any other
transparency is refused. EXIF orientation is applied with ImageOps.exif_transpose, then the image is converted to RGB.

Model weights are loaded from a checked file under TRIAGE_WEIGHTS_ROOT. Code from the pinned DINOv2 and PanDerm
checkouts is imported from TRIAGE_SOURCE_ROOT; it is never copied into this repository (PanDerm is CC-BY-NC-ND).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import io
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import warnings
import time
import uuid
import zipfile
import zlib
from importlib import metadata
from contextlib import ExitStack, contextmanager
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Literal, Sequence

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import torch
import yaml
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator
from torch import nn
from torchvision import transforms
from torchvision.transforms import InterpolationMode

from triage.config import REPO_ROOT
from triage.data.download import CHECKSUM_DIR, KNOWN_SIDECAR_NAMES, image_id_from_member, recorded_sha256
from triage.scoring.crop import CROP_RULE, centre_crop

MODELS_PATH = REPO_ROOT / "configs" / "models.yaml"
WEIGHTS_ENV = "TRIAGE_WEIGHTS_ROOT"
SOURCE_ENV = "TRIAGE_SOURCE_ROOT"
LOCAL_TMP_ENV = "TRIAGE_LOCAL_TMP"
# Bump by hand whenever the feature code changes. The hash covers the configs, these constants, DECODE_RULE and
# the source text of decode_image and ImageDecodeError (read at hash time, as classic does). The rest of the
# model code is covered only by this manual version, not by its source.
PIPELINE_VERSION = "task10-v3"
# Changing this string changes pipeline_hash (mutant G in review-10 checks it).
DECODE_RULE = (
    "PIL open; the header is checked before any pixel is decoded: format JPEG, PNG or MPO; width*height at most "
    "50,000,000 for eight-bit modes and 12,500,000 for other modes; longer side at most 8 x shorter side. "
    "MPO decodes frame 0 explicitly. Transparency: a fully opaque alpha channel, or a palette whose transparent "
    "entries no pixel uses, is accepted; any other transparency (including colour-key transparency) is refused. "
    "PNG: the IHDR bit depth and colour type are checked (16-bit colour, grey-alpha and RGBA are refused), and the "
    "IDAT data must inflate to exactly the length the header implies, Adam7 included, or the file is refused. "
    "JPEG: a file cut off without its end marker is refused by the library; a JPEG cut in the middle and closed with "
    "a valid end marker is padded by the library and is NOT detected (open hazard, review-10 F2), and this includes "
    "a JPEG whose header claims more rows than its data holds. "
    "Full load; ImageOps.exif_transpose; eight-bit modes convert to RGB; 16-bit greyscale (I;16, I;16B, and I with "
    "values 0..65535) scales to 8 bits as rint(value*255/65535) through a 65536-entry table, then to RGB; other "
    "high-bit-depth or float modes raise ImageDecodeError. Every refusal is an ImageDecodeError (an OSError), and any "
    "other exception from a damaged file is converted to ImageDecodeError with its cause kept: a logged failure"
)
PARTS_ENV = "TRIAGE_PARTS_ROOT"  # scratch directory for part files; only final outputs go to the output path
LOCK_NAME = "run.lock"
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")
TEXT_SIDECAR_SUFFIXES = (".csv", ".json", ".txt")
HASHED_FIELDS = (
    "entrypoint", "revision", "checkpoint_sha256", "input_size", "resize", "crop",
    "interpolation", "mean", "std", "feature", "feature_dim",
)
# PanDerm: the official linear-probe path replaces `head` with Identity, so its head weights are the only
# keys that may be absent. Nothing may be unexpected.
PANDERM_ALLOWED_MISSING = ("head.weight", "head.bias")
PANDERM_ALLOWED_UNEXPECTED: tuple[str, ...] = ()
SEED = 0
COPY_CHUNK = 1 << 24
INTERP = {"bilinear": InterpolationMode.BILINEAR, "bicubic": InterpolationMode.BICUBIC}


class FeatureError(Exception):
    """Base error for feature extraction."""


class ResumeMismatch(FeatureError):
    """A work directory was started with a different tar, pipeline_hash, id rule or chunk size."""


class ModelHashError(FeatureError):
    """A checkpoint file does not match its recorded sha256."""


class WeightMismatch(FeatureError):
    """A checkpoint has missing or unexpected keys that are not on the explicit allowlist."""


class ModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["ready", "needs_human"]
    entrypoint: str = Field(min_length=1)
    licence: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    checkpoint: str | None
    checkpoint_url: str = Field(min_length=1)
    checkpoint_bytes: int | None = Field(default=None, ge=0)
    checkpoint_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    input_size: int = Field(gt=0)
    resize: int = Field(gt=0)
    crop: int = Field(gt=0)
    interpolation: Literal["bilinear", "bicubic"]
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    feature: str = Field(min_length=1)
    feature_dim: int = Field(gt=0)
    source_refs: str | None = None

    @model_validator(mode="after")
    def _ready_needs_checked_weights(self) -> "ModelSpec":
        if self.status == "ready" and (self.checkpoint is None or self.checkpoint_sha256 is None):
            raise ValueError("a ready model needs a checkpoint path and its sha256")
        if self.crop > self.resize:
            raise ValueError("crop must not be larger than resize")
        return self


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    models: dict[str, ModelSpec]


@dataclass
class Extractor:
    spec: ModelSpec
    crop_frac: float
    preprocess: Callable[..., torch.Tensor]
    net: nn.Module
    device: torch.device

    @property
    def pipeline_hash(self) -> str:
        return pipeline_hash(self.spec, self.crop_frac)


class _Projection(nn.Module):
    def __init__(self, weight: torch.Tensor) -> None:
        super().__init__()
        self.register_buffer("weight", weight)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x.flatten(1) @ self.weight


class _Dinov2Feature(nn.Module):
    """Class token joined to the mean patch token (dinov2/eval/linear.py create_linear_input)."""

    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = self.model.forward_features(x)
        return torch.cat([out["x_norm_clstoken"], out["x_norm_patchtokens"].mean(dim=1)], dim=-1)


class _TimmPooled(nn.Module):
    """Pooled final layer (timm pre-logits)."""

    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model.forward_head(self.model.forward_features(x), pre_logits=True)


class _PanDermFeature(nn.Module):
    """CLS token after the final LayerNorm, as in PanDerm's linear probe (forward_features, is_train=False)."""

    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model.forward_features(x, is_train=False)


def check_pin(repo: Path, revision: str) -> None:
    """Raise unless the checkout at `repo` is detached at exactly `revision` (the pin in configs/models.yaml)."""
    head_file = repo / ".git" / "HEAD"
    if not head_file.is_file():
        raise FeatureError(f"{repo} is not a git checkout; cannot verify the pinned revision")
    head = head_file.read_text(encoding="utf-8").strip()
    if head != revision:
        raise FeatureError(f"{repo} is at {head!r}, but configs/models.yaml pins {revision!r}")


def _set_numerics(device: torch.device) -> None:
    """Full fp32 on GPU: no TF32, no autotuned or nondeterministic convolution kernels."""
    if device.type != "cuda":
        return
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True


def _numerics() -> dict:
    return {
        "cudnn_allow_tf32": torch.backends.cudnn.allow_tf32,
        "cuda_matmul_allow_tf32": torch.backends.cuda.matmul.allow_tf32,
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
    }


def load_models(path: str | Path | None = None) -> dict[str, ModelSpec]:
    """Read and check configs/models.yaml. Bad values raise pydantic.ValidationError."""
    target = Path(path) if path is not None else MODELS_PATH
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return dict(_Config.model_validate(data).models)


def pipeline_hash(spec: ModelSpec, crop_frac: float) -> str:
    """sha256 over everything that changes the features. Dataset, tar, job and library versions are not included."""
    payload = {field: getattr(spec, field) for field in HASHED_FIELDS}
    payload["mean"] = list(spec.mean)
    payload["std"] = list(spec.std)
    payload.update(
        version=PIPELINE_VERSION,
        crop_frac=float(crop_frac),
        crop_rule=CROP_RULE,
        decode=DECODE_RULE,
        decode_source=[inspect.getsource(decode_image), inspect.getsource(ImageDecodeError)],
        dtype="float32",
    )
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ImageDecodeError(OSError):
    """Image data that cannot be decoded to RGB without losing information. A logged failure."""


def decode_image(data: bytes) -> Image.Image:
    """Decode image bytes to RGB (DECODE_RULE). Every refusal is an ImageDecodeError (an OSError).

    The format, pixel-count and aspect-ratio checks read the header of frame 0 before any pixel is decoded. The
    helpers are nested here, and the limits are literals, so inspect.getsource(decode_image), which classic.py and
    pipeline_hash both hash, covers every line the decoder runs.
    """

    def refuse(reason: str) -> None:
        raise ImageDecodeError(reason)

    def check_header(img: Image.Image) -> None:
        if img.format not in ("JPEG", "PNG", "MPO"):  # the gate.py ALLOWED_FORMATS list
            refuse(f"format {img.format!r} is not allowed")
        width, height = img.size
        if width < 1 or height < 1:
            refuse("empty image")
        eight_bit = img.mode in {"1", "L", "P", "LA", "PA", "RGB", "RGBA", "RGBX", "CMYK", "YCbCr", "LAB", "HSV"}
        limit = 50_000_000 if eight_bit else 12_500_000  # a quarter of the cap for 16-bit and other wide modes
        if width * height > limit:
            refuse(f"{width} x {height} pixels is over the limit of {limit}")
        if max(width, height) > 8.0 * min(width, height):  # checked before any resize, so a thin image cannot blow up
            refuse(f"{width} x {height} is an extreme aspect ratio (over 8:1)")

    def check_transparency(img: Image.Image) -> None:
        colour_key = img.info.get("transparency")
        if img.mode == "P":
            if colour_key is None:
                return
            if isinstance(colour_key, bytes):  # one alpha byte per entry; entries past the end are opaque
                transparent = [i for i, alpha in enumerate(colour_key) if alpha < 255]
            else:
                transparent = [int(colour_key)]
            if np.isin(np.asarray(img), transparent).any():
                refuse("transparent palette entries are used by pixels")
            return
        if colour_key is not None:
            refuse(f"colour-key transparency on mode {img.mode} is refused")
        if img.mode in ("RGBA", "LA", "PA"):
            if img.getchannel("A").getextrema()[0] < 255:
                refuse("partly transparent alpha channel is refused")

    def to_rgb(oriented: Image.Image) -> Image.Image:
        if oriented.mode in ("I;16", "I;16B", "I"):
            values = np.asarray(oriented)
            if values.size and (values.min() < 0 or values.max() > 65535):
                refuse(f"greyscale values outside 0..65535 (mode {oriented.mode})")
            table = np.rint(np.arange(65536, dtype=np.float64) * 255.0 / 65535.0).astype(np.uint8)
            eight = np.empty(values.shape, dtype=np.uint8)
            for top in range(0, values.shape[0], 64):  # row strips: the temporary index array stays small
                eight[top:top + 64] = table[values[top:top + 64]]
            return Image.fromarray(eight).convert("RGB")
        if oriented.mode in ("F", "I;32", "I;32F"):
            refuse(f"unsupported high-bit-depth mode {oriented.mode}")
        try:
            return oriented.convert("RGB")
        except ValueError as exc:
            raise ImageDecodeError(f"mode {oriented.mode} cannot be converted to RGB: {exc}") from exc

    def check_png(blob: bytes) -> None:
        """Header first: 16-bit colour, grey-alpha and RGBA are refused. Then the IDAT data is inflated in 1 MB pieces
        and must be exactly the length the header implies (Adam7 passes included), so no missing row is padded."""
        if len(blob) < 29 or blob[12:16] != b"IHDR":
            refuse("PNG header is missing or damaged")
        width, height, depth, colour, _comp, _filt, interlace = struct.unpack(">IIBBBBB", blob[16:29])
        if depth == 16 and colour in (2, 4, 6):
            refuse("16-bit colour, grey-alpha or RGBA PNG is refused (precision and alpha would be lost)")
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour)
        if channels is None:
            refuse(f"PNG colour type {colour} is not valid")

        def row_bytes(w: int) -> int:
            return 1 + (w * channels * depth + 7) // 8  # one filter byte, then the packed pixels

        if interlace == 0:
            expected = height * row_bytes(width)
        elif interlace == 1:
            passes = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
            expected = 0
            for xs, ys, dx, dy in passes:
                pw = len(range(xs, width, dx))
                ph = len(range(ys, height, dy))
                if pw and ph:
                    expected += ph * row_bytes(pw)
        else:
            refuse(f"PNG interlace method {interlace} is not valid")
        inflater = zlib.decompressobj()
        total = 0

        def pump(pending: bytes) -> None:
            nonlocal total
            while True:
                out = inflater.decompress(pending, 1 << 20)
                total += len(out)
                if total > expected:
                    refuse(f"decompressed PNG data is longer than the header implies ({expected} bytes)")
                pending = inflater.unconsumed_tail
                if not out and not pending:
                    return

        pos = 8
        while pos + 8 <= len(blob):
            (length,) = struct.unpack(">I", blob[pos:pos + 4])
            kind = blob[pos + 4:pos + 8]
            if kind == b"IDAT":
                pump(blob[pos + 8:pos + 8 + length])
            pos += 12 + length
            if kind == b"IEND":
                break
        if not inflater.eof or total != expected:
            refuse(f"decompressed PNG data is {total} bytes, the header implies {expected}")

    try:
        with Image.open(io.BytesIO(data)) as raw:
            check_header(raw)
            if raw.format == "PNG":
                check_png(data)
            if raw.format == "MPO":
                raw.seek(0)  # frame 0 explicitly, the frame whose header was checked
            raw.load()
            check_transparency(raw)
            return to_rgb(ImageOps.exif_transpose(raw))
    except Image.DecompressionBombError as exc:
        raise ImageDecodeError(f"decompression bomb: {exc}") from exc
    except Image.UnidentifiedImageError as exc:
        raise ImageDecodeError(f"not an image: {exc}") from exc
    except OSError:
        raise  # already a logged failure (ImageDecodeError, or a truncated or broken file)
    except Exception as exc:  # any other exception from a damaged file, MemoryError included: a logged failure
        raise ImageDecodeError(f"{type(exc).__name__}: {exc}") from exc


def build_preprocess(spec: ModelSpec, crop_frac: float) -> Callable[[Image.Image], torch.Tensor]:
    """centre_crop, then the model's own resize, centre crop, ToTensor and normalisation."""
    tf = transforms.Compose(
        [
            transforms.Resize(spec.resize, interpolation=INTERP[spec.interpolation]),
            transforms.CenterCrop(spec.crop),
            transforms.ToTensor(),
            transforms.Normalize(mean=list(spec.mean), std=list(spec.std)),
        ]
    )

    def preprocess(image: Image.Image) -> torch.Tensor:
        return tf(centre_crop(image, crop_frac))

    return preprocess


def _forward(extractor: Extractor, tensors: Sequence[torch.Tensor]) -> np.ndarray:
    batch = torch.stack(list(tensors)).to(extractor.device)
    with torch.inference_mode():
        out = extractor.net(batch)
    if out.ndim != 2 or out.shape[1] != extractor.spec.feature_dim:
        raise FeatureError(f"model returned shape {tuple(out.shape)}, expected width {extractor.spec.feature_dim}")
    return out.float().cpu().numpy()


def embed(extractor: Extractor, images: Sequence[Image.Image]) -> np.ndarray:
    """Features for a list of PIL images, shape (N, feature_dim), float32."""
    if not images:
        return np.zeros((0, extractor.spec.feature_dim), dtype=np.float32)
    return _forward(extractor, [extractor.preprocess(img) for img in images])


def make_stub_extractor(crop_frac: float = 0.8, n_features: int = 8) -> Extractor:
    """A tiny deterministic linear model for the normal test suite. It is not a feature model."""
    spec = ModelSpec(
        status="ready",
        entrypoint="synthetic.linear_projection",
        licence="synthetic test model, no data",
        source="synthetic",
        source_url="synthetic",
        revision="stub-1",
        checkpoint="synthetic/none.pt",
        checkpoint_url="synthetic",
        checkpoint_bytes=None,
        checkpoint_sha256=hashlib.sha256(b"stub-1").hexdigest(),
        input_size=16,
        resize=16,
        crop=16,
        interpolation="bilinear",
        mean=(0.5, 0.5, 0.5),
        std=(0.25, 0.25, 0.25),
        feature="synthetic linear projection of the normalised 16x16 crop",
        feature_dim=n_features,
    )
    gen = torch.Generator().manual_seed(0)
    weight = torch.randn(3 * 16 * 16, n_features, generator=gen) / 27.7
    return Extractor(
        spec=spec,
        crop_frac=crop_frac,
        preprocess=build_preprocess(spec, crop_frac),
        net=_Projection(weight),
        device=torch.device("cpu"),
    )


def _sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(COPY_CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def verify_sha256(path: str | Path, expected: str) -> None:
    """Raise ModelHashError unless the file's sha256 equals `expected`."""
    actual = _sha256_file(path)
    if actual != expected:
        raise ModelHashError(f"{path}: sha256 {actual} does not match the recorded {expected}")


def _weights_root(root: str | Path | None) -> Path:
    value = root or os.environ.get(WEIGHTS_ENV)
    if not value:
        raise FeatureError(f"weights root not given: pass weights_root or set {WEIGHTS_ENV}")
    return Path(value)


def _source_root(root: str | Path | None) -> Path:
    value = root or os.environ.get(SOURCE_ENV)
    if not value:
        raise FeatureError(f"source root not given: pass source_root or set {SOURCE_ENV}")
    return Path(value)


def _checkpoint(spec: ModelSpec, weights_root: Path) -> Path:
    path = weights_root / str(spec.checkpoint)
    verify_sha256(path, str(spec.checkpoint_sha256))
    return path


def _build_dinov2(spec: ModelSpec, weights_root: Path, source_root: Path) -> nn.Module:
    repo = source_root / "dinov2"
    if not repo.is_dir():
        raise FeatureError(f"DINOv2 checkout not found at {repo}")
    check_pin(repo, spec.revision)
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from dinov2.hub.backbones import dinov2_vitb14  # imported from the pinned checkout

    model = dinov2_vitb14(pretrained=False)
    state = torch.load(_checkpoint(spec, weights_root), map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    return _Dinov2Feature(model.eval())


def _build_effnet(spec: ModelSpec, weights_root: Path) -> nn.Module:
    import timm
    from safetensors.torch import load_file

    model = timm.create_model("efficientnet_b3.ra2_in1k", pretrained=False, num_classes=1000)
    model.load_state_dict(load_file(_checkpoint(spec, weights_root)), strict=True)
    return _TimmPooled(model.eval())


def build_panderm_base(source_root: str | Path) -> nn.Module:
    """The PanDerm-Base architecture from the pinned checkout (not from a copy in this repository)."""
    path = Path(source_root) / "PanDerm" / "classification" / "models" / "modeling_finetune.py"
    if not path.is_file():
        raise FeatureError(f"PanDerm source not found at {path}")
    check_pin(Path(source_root) / "PanDerm", load_models()["panderm_base"].revision)
    # Loaded by path: classification/models/__init__.py imports open_clip, which is not installed.
    spec = importlib.util.spec_from_file_location("triage_panderm_modeling_finetune", path)
    if spec is None or spec.loader is None:
        raise FeatureError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # timm's register_model looks the module up by name while it executes
    spec.loader.exec_module(module)
    return module.panderm_base_patch16_224()


def load_panderm_weights(model: nn.Module, state_dict: dict) -> None:
    """Load PanDerm weights. Any missing or unexpected key that is not on the allowlist raises WeightMismatch."""
    expected = set(model.state_dict().keys())
    given = set(state_dict.keys())
    missing = sorted(expected - given)
    unexpected = sorted(given - expected)
    bad_missing = [k for k in missing if k not in PANDERM_ALLOWED_MISSING]
    bad_unexpected = [k for k in unexpected if k not in PANDERM_ALLOWED_UNEXPECTED]
    if bad_missing or bad_unexpected:
        raise WeightMismatch(
            f"PanDerm weights: {len(bad_missing)} missing (first 20: {bad_missing[:20]}); "
            f"{len(bad_unexpected)} unexpected (first 20: {bad_unexpected[:20]})"
        )
    model.load_state_dict(state_dict, strict=False)  # only the allowlisted head keys can be absent here


def load_panderm_base(checkpoint: str | Path, source_root: str | Path, spec: ModelSpec) -> nn.Module:
    """Check the checkpoint's sha256, load it with the checks above, and drop the head (PanDerm_Base_LP)."""
    if spec.checkpoint_sha256 is None:
        raise FeatureError("panderm_base has no recorded checkpoint sha256; a person must place the file and record it")
    verify_sha256(checkpoint, spec.checkpoint_sha256)
    model = build_panderm_base(source_root)
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    load_panderm_weights(model, state)
    model.head = nn.Identity()
    return _PanDermFeature(model.eval())


def build_extractor(
    model_id: str,
    *,
    weights_root: str | Path | None = None,
    source_root: str | Path | None = None,
    panderm_checkpoint: str | Path | None = None,
    crop_frac: float = 0.8,
    device: str | None = None,
) -> Extractor:
    """Load one of the models in configs/models.yaml, with its checkpoint verified against its sha256."""
    specs = load_models()
    if model_id not in specs:
        raise FeatureError(f"unknown model {model_id!r}; known: {sorted(specs)}")
    spec = specs[model_id]
    dev = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
    _set_numerics(dev)
    if model_id == "dinov2_vitb14":
        net = _build_dinov2(spec, _weights_root(weights_root), _source_root(source_root))
    elif model_id == "effnet_b3":
        net = _build_effnet(spec, _weights_root(weights_root))
    else:
        if panderm_checkpoint is None:
            raise FeatureError("panderm_base needs panderm_checkpoint (a human-supplied file)")
        net = load_panderm_base(panderm_checkpoint, _source_root(source_root), spec)
    return Extractor(
        spec=spec,
        crop_frac=crop_frac,
        preprocess=build_preprocess(spec, crop_frac),
        net=net.to(dev),
        device=dev,
    )


# ---------- extraction from a dataset tar ----------

@dataclass(frozen=True)
class _Item:
    container: tuple[str, ...]  # () for a file directly in the tar; ("a.zip",); ("a.zip", "b.zip")
    member: str
    image_id: str
    archive: str  # the top-level archive's name without .zip ("tar" for a loose image)
    skip: bool  # an unlabelled archive skipped by default: counted, never read


@dataclass(frozen=True)
class _ScanPolicy:
    dataset: str
    id_rule: str
    include_unlabelled: bool


# Ruling 1 (review-10): the image-id rule comes from the dataset name, in one place. No default exists.
# ISIC 2019 and MILK10k ids are the stem (download.image_id_from_member maps _downsampled copies to the base id).
# PAD-UFES-20 img_id keeps its .png suffix (labels.py), so it uses the basename.
DATASET_ID_RULES: dict[str, str] = {"isic2019": "stem", "milk10k": "stem", "padufes20": "basename"}
# Test-only names. Accepted only with allow_test_datasets=True, which the CLI never sets.
TEST_DATASET_ID_RULES: dict[str, str] = {"synthetic_stem": "stem", "synthetic_basename": "basename"}
# H1 (review-10 cycle 0): archives with no labels for the dataset. Read only when include_unlabelled is set.
UNLABELLED_ARCHIVES: dict[str, tuple[str, ...]] = {"milk10k": ("MILK10k_Test_Input",)}
# Expected input counts per archive (registry/data_access.md). Shown in the manifest; not enforced here.
EXPECTED_ARCHIVE_INPUTS: dict[str, dict[str, int]] = {
    "isic2019": {"ISIC_2019_Training_Input": 25331},
    "milk10k": {"MILK10k_Training_Input": 10480, "MILK10k_Test_Input": 958},
}


def _id_rule(dataset: str, allow_test_datasets: bool = False) -> str:
    rules = dict(DATASET_ID_RULES)
    if allow_test_datasets:
        rules.update(TEST_DATASET_ID_RULES)
    if dataset not in rules:
        raise FeatureError(f"unknown dataset {dataset!r}; known: {sorted(rules)}")
    return rules[dataset]


def _checksum_file(dataset: str, checksum_dir: str | Path | None) -> Path:
    base = Path(checksum_dir) if checksum_dir is not None else CHECKSUM_DIR
    return base / f"{dataset}.tar.sha256"


def work_dir_for(out: str | Path) -> Path:
    """Scratch directory for this output's part files, lock and state. The output path fixes the name."""
    root = os.environ.get(PARTS_ENV)
    if not root:
        raise FeatureError(f"set {PARTS_ENV} to a scratch directory for part files")
    digest = hashlib.sha256(str(Path(out).resolve()).encode("utf-8")).hexdigest()[:12]
    return Path(root) / f"{Path(out).stem}-{digest}.parts"


def _image_id(member: str, id_rule: str) -> str:
    if id_rule == "stem":
        return image_id_from_member(member)
    if id_rule == "basename":
        return Path(member).name
    raise FeatureError(f"unknown id_rule {id_rule!r}")


def _local_tmp(value: str | Path | None) -> str:
    return str(value or os.environ.get(LOCAL_TMP_ENV) or tempfile.gettempdir())


@contextmanager
def _stage(zf: zipfile.ZipFile, name: str, local_tmp: str) -> Iterator[Path]:
    """Copy one zip member to node-local storage with plain chunked writes (cluster.md, Errno 14 on /scratch)."""
    tmpdir = Path(tempfile.mkdtemp(prefix="triage-zip-", dir=local_tmp))
    path = tmpdir / "staged.zip"
    try:
        with zf.open(name) as src, open(path, "wb") as dst:
            while True:
                block = src.read(COPY_CHUNK)
                if not block:
                    break
                dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
        yield path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _collect(zf: zipfile.ZipFile, container: tuple[str, ...], local_tmp: str, policy: _ScanPolicy,
             archive: str, items: list[_Item], skipped: list[str]) -> None:
    for info in zf.infolist():
        name = info.filename
        if info.is_dir() or name.endswith("/"):
            continue
        low = name.lower()
        if low.endswith(".zip"):
            if len(container) >= 2:
                raise FeatureError(f"zip nested deeper than two levels: {container + (name,)}")
            with _stage(zf, name, local_tmp) as staged, zipfile.ZipFile(staged) as inner:
                _collect(inner, container + (name,), local_tmp, policy, archive, items, skipped)
        elif low.endswith(IMAGE_SUFFIXES):
            items.append(_Item(container, name, _image_id(name, policy.id_rule), archive,
                               _archive_skipped(policy, archive)))
        elif low.endswith(TEXT_SIDECAR_SUFFIXES) or Path(name).name in KNOWN_SIDECAR_NAMES:
            skipped.append("/".join(container + (name,)))
        else:
            raise FeatureError(f"unexpected member {name!r} in {'/'.join(container) or 'tar'}")


def _archive_skipped(policy: _ScanPolicy, archive: str) -> bool:
    if policy.include_unlabelled:
        return False
    return archive in UNLABELLED_ARCHIVES.get(policy.dataset, ())


def _scan(tar: tarfile.TarFile, local_tmp: str, policy: _ScanPolicy) -> tuple[list[_Item], list[str]]:
    items: list[_Item] = []
    skipped: list[str] = []
    for info in tar:
        if not info.isfile():
            continue
        name = info.name
        low = name.lower()
        if low.endswith(".zip"):
            fh = tar.extractfile(info)
            if fh is None:
                raise FeatureError(f"cannot read {name}")
            with zipfile.ZipFile(fh) as zf:
                _collect(zf, (name,), local_tmp, policy, Path(name).stem, items, skipped)
        elif low.endswith(IMAGE_SUFFIXES):
            items.append(_Item((), name, _image_id(name, policy.id_rule), "tar", _archive_skipped(policy, "tar")))
        elif low.endswith(TEXT_SIDECAR_SUFFIXES):
            skipped.append(name)
        else:
            raise FeatureError(f"unexpected tar member {name!r}")
    return items, skipped


def _check_unique(items: list[_Item]) -> None:
    if not items:
        raise FeatureError("no image members found in the tar")
    seen: set[str] = set()
    repeated: list[str] = []
    for it in items:
        if it.image_id in seen:
            repeated.append(it.image_id)
        seen.add(it.image_id)
    if repeated:
        raise FeatureError(f"duplicate image ids: {len(repeated)}, e.g. {repeated[:3]}")


def _open_container(stack: ExitStack, tar: tarfile.TarFile, container: tuple[str, ...], local_tmp: str):
    if not container:
        return None
    info = tar.getmember(container[0])
    fh = stack.enter_context(tar.extractfile(info))
    outer = stack.enter_context(zipfile.ZipFile(fh))
    if len(container) == 1:
        return outer
    staged = stack.enter_context(_stage(outer, container[1], local_tmp))
    return stack.enter_context(zipfile.ZipFile(staged))


def _process_chunk(model: Extractor, tar: tarfile.TarFile, chunk: list[_Item], batch_size: int,
                   local_tmp: str) -> tuple[list[str], list[str], np.ndarray, list[dict]]:
    """Features for the readable images of one chunk. Skipped items are never opened."""
    ids: list[str] = []
    archives: list[str] = []
    feats: list[np.ndarray] = []
    failures: list[dict] = []
    pending_ids: list[str] = []
    pending_arch: list[str] = []
    pending: list[torch.Tensor] = []

    def flush() -> None:
        if pending:
            feats.append(_forward(model, pending))
            ids.extend(pending_ids)
            archives.extend(pending_arch)
            pending_ids.clear()
            pending_arch.clear()
            pending.clear()

    current: tuple[str, ...] | None = None
    stack: ExitStack | None = None
    zf: zipfile.ZipFile | None = None
    try:
        for item in chunk:
            if item.skip:
                continue
            if current is None or item.container != current:
                if stack is not None:
                    stack.close()
                stack = ExitStack()
                zf = _open_container(stack, tar, item.container, local_tmp)
                current = item.container
            try:
                if zf is None:
                    fh = tar.extractfile(tar.getmember(item.member))
                    if fh is None:
                        raise FeatureError(f"cannot read {item.member}")
                    data = fh.read()
                else:
                    data = zf.read(item.member)
                image = decode_image(data)
            except (OSError, zipfile.BadZipFile, zlib.error, Image.DecompressionBombError) as exc:
                # an unreadable or undecodable image is a logged failure; any other error is a bug and raises
                failures.append({
                    "image_id": item.image_id,
                    "member": item.member,
                    "container": "/".join(item.container),
                    "archive": item.archive,
                    "error": type(exc).__name__,
                    "message": str(exc)[:300],
                })
                continue
            pending_ids.append(item.image_id)
            pending_arch.append(item.archive)
            pending.append(model.preprocess(image))
            if len(pending) >= batch_size:
                flush()
        flush()
    finally:
        if stack is not None:
            stack.close()
    matrix = np.vstack(feats) if feats else np.zeros((0, model.spec.feature_dim), dtype=np.float32)
    return ids, archives, matrix, failures


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _write_table_atomic(path: Path, table: pa.Table) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        pq.write_table(table, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _table(ids: list[str], archives: list[str], pipeline: str, feats: np.ndarray) -> pa.Table:
    if not (len(ids) == len(archives) == feats.shape[0]):
        raise FeatureError(
            f"row count mismatch in a chunk result: {len(ids)} ids, {len(archives)} archives, "
            f"{feats.shape[0]} feature rows"
        )
    cols: dict[str, pa.Array] = {
        "image_id": pa.array(ids, type=pa.string()),
        "archive": pa.array(archives, type=pa.string()),
        "pipeline_hash": pa.array([pipeline] * len(ids), type=pa.string()),
    }
    for j in range(feats.shape[1]):
        cols[f"f{j}"] = pa.array(feats[:, j].astype(np.float32), type=pa.float32())
    return pa.table(cols)


def _part_paths(work: Path, k: int) -> tuple[Path, Path]:
    return work / f"part-{k:05d}.parquet", work / f"part-{k:05d}.failures.jsonl"


def _part_is_valid(work: Path, k: int, chunk: list[_Item], pipeline: str) -> bool:
    """A finished part is kept only if it reads back and matches its chunk. A damaged part is redone."""
    part, fail_part = _part_paths(work, k)
    try:
        table = pq.read_table(part)
        fails = [json.loads(line) for line in fail_part.read_text(encoding="utf-8").splitlines() if line]
        ids = table.column("image_id").to_pylist()
        hashes = set(table.column("pipeline_hash").to_pylist())
    except Exception:  # any read failure means the part is damaged
        return False
    want = {it.image_id for it in chunk if not it.skip}
    got = set(ids)
    fail_ids = {f["image_id"] for f in fails}
    finite = all(np.isfinite(table.column(c).to_numpy()).all() for c in table.column_names if c.startswith("f"))
    return (
        len(got) == len(ids) == table.num_rows
        and not (got & fail_ids)
        and got | fail_ids == want
        and table.num_rows + len(fails) == len(want)
        and hashes <= {pipeline}
        and finite
    )


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _slurm_job_running(job_id: str) -> bool:
    """True if Slurm still lists the job. If Slurm cannot be asked, the lock is treated as live."""
    try:
        out = subprocess.run(["squeue", "-h", "-j", str(job_id)], capture_output=True, text=True,
                             timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return True
    return bool(out.stdout.strip())


def _read_bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _parse_lock(raw: bytes, lock: Path) -> dict:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise FeatureError(f"{lock} is unreadable ({exc}); if no run is active, delete it and run again") from exc


def _proven_dead(held: dict) -> bool:
    """True only on proof that the holder has ended.

    Same host: the pid is gone. Another host: the lock names a real Slurm job id and squeue no longer lists it.
    A lock from another host with no job id ("none") is live: nothing can prove it has ended.
    """
    if held.get("host") == socket.gethostname():
        return not _pid_alive(int(held["pid"]))
    job = str(held.get("job_id", "none"))
    if job in ("", "none", "None"):
        return False
    return not _slurm_job_running(job)


def _take_over(lock: Path, raw: bytes) -> None:
    """Remove a lock that was proven dead, without ever deleting another run's lock (review-10 N1).

    The stale file is renamed to a unique name first. Only if its content equals the record that was proven dead
    is it deleted. Otherwise another run's lock has replaced it in the meantime: it is put back with a link
    (which never overwrites) and this run refuses.
    """
    stale = lock.with_name(f"{lock.name}.stale.{socket.gethostname()}.{os.getpid()}.{uuid.uuid4().hex}")
    try:
        os.rename(lock, stale)
    except FileNotFoundError:
        return  # released meanwhile; the caller retries the exclusive create
    if stale.read_bytes() == raw:
        stale.unlink(missing_ok=True)
        return
    try:
        os.link(stale, lock)
    except FileExistsError:
        raise FeatureError(
            f"{lock} changed during takeover and could not be restored; the moved file is {stale}. "
            "Check it before running again."
        )
    stale.unlink(missing_ok=True)
    raise FeatureError(
        f"{lock} changed during takeover: another run holds it now and its lock is restored. "
        "Run again after that run ends."
    )


def _acquire_lock(work: Path, out: Path) -> Path:
    """One writer per output. The lock is created with O_CREAT|O_EXCL. A lock is taken over only when proven dead."""
    lock = work / LOCK_NAME
    record = json.dumps({"job_id": os.environ.get("SLURM_JOB_ID", "none"), "host": socket.gethostname(),
                         "pid": os.getpid(), "output": str(out)}, sort_keys=True).encode("utf-8")
    for _ in range(3):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            raw = _read_bytes(lock)
            if raw is None:
                continue  # released between the failed create and the read
            held = _parse_lock(raw, lock)
            if not _proven_dead(held):
                raise FeatureError(
                    f"another run holds {lock} (job {held.get('job_id')} on {held.get('host')}, pid {held.get('pid')}). "
                    f"If that job has ended, delete {lock} and run again; the run resumes from the finished parts."
                )
            _take_over(lock, raw)
            continue
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(record)
                fh.flush()
                os.fsync(fh.fileno())
        except BaseException:
            lock.unlink(missing_ok=True)  # our own lock only: it was created by this call
            raise
        return lock
    raise FeatureError(f"could not create {lock}")


def runtime_info(device: torch.device) -> dict:
    """The runtime that produced the features (review-10 M3). Versions are recorded, never hashed."""
    cuda = device.type == "cuda"
    return {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "torchvision": metadata.version("torchvision"),
        "timm": metadata.version("timm"),
        "pillow": metadata.version("pillow"),
        "numpy": np.__version__,
        "pyarrow": pa.__version__,
        "cuda": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version(),
        "device": str(device),
        "gpu": torch.cuda.get_device_name(device) if cuda else None,
        "numerics": _numerics() if cuda else "cpu: not applicable",
    }


def _suspect_archives(items: list[_Item], dataset: str) -> list[str]:
    """F6: a MILK10k archive whose name says Test but is not the registered unlabelled archive. Warned, not skipped."""
    if dataset != "milk10k":
        return []
    registered = UNLABELLED_ARCHIVES.get(dataset, ())
    suspect = sorted({it.archive for it in items if "test" in it.archive.lower() and it.archive not in registered})
    for name in suspect:
        warnings.warn(f"archive {name!r} looks like a test archive but is not registered as unlabelled", stacklevel=2)
    return suspect


def _archive_report(items: list[_Item], row_archives: list[str], fail_archives: list[str], dataset: str) -> dict:
    report: dict[str, dict] = {}
    for it in items:
        entry = report.setdefault(it.archive, {"inputs": 0, "rows": 0, "failures": 0, "unlabelled_archive": 0})
        entry["inputs"] += 1
        if it.skip:
            entry["unlabelled_archive"] += 1
    for name in row_archives:
        report[name]["rows"] += 1
    for name in fail_archives:
        report[name]["failures"] += 1
    expected = EXPECTED_ARCHIVE_INPUTS.get(dataset, {})
    for name, entry in report.items():
        count = expected.get(name)
        entry["expected_inputs"] = count
        entry["matches_expected"] = None if count is None else entry["inputs"] == count
    return report


def _sidecar(out: Path, suffix: str) -> Path:
    return out.with_name(f"{out.stem}.{suffix}")


def extract(
    model: Extractor,
    image_tar: str | Path,
    out: str | Path,
    *,
    dataset: str,
    batch_size: int = 32,
    chunk_images: int = 256,
    local_tmp: str | Path | None = None,
    checksum_dir: str | Path | None = None,
    allow_test_datasets: bool = False,
    include_unlabelled: bool = False,
) -> Path:
    """Write features for every image in `image_tar` to `out` (Parquet), resuming any unfinished work.

    `dataset` is required. It selects the image-id rule, the unlabelled archives and the registered tar checksum
    (registry/checksums/<dataset>.tar.sha256, or `checksum_dir`). The tar is checked before any image is read.
    Part files go to the scratch directory named by TRIAGE_PARTS_ROOT. The output, its failures sidecar and its
    manifest go to `out`. Returns the path of `out`.
    """
    if batch_size < 1 or chunk_images < 1:
        raise FeatureError("batch_size and chunk_images must be at least 1")
    id_rule = _id_rule(dataset, allow_test_datasets)
    tar_path = Path(image_tar)
    out = Path(out)
    tar_sha = _sha256_file(tar_path)
    expected = recorded_sha256(dataset, checksum_dir)
    if expected is None:
        raise FeatureError(
            f"no registered checksum for dataset {dataset!r}: expected "
            f"{_checksum_file(dataset, checksum_dir)}; the run stops before any image is read"
        )
    if tar_sha != expected:
        raise FeatureError(
            f"tar sha256 {tar_sha} does not match the registered checksum {expected} for {dataset!r}; "
            "the run stops before any image is read"
        )
    work = work_dir_for(out)
    work.mkdir(parents=True, exist_ok=True)
    lock = _acquire_lock(work, out)
    try:
        return _run(model, tar_path, out, work, tar_sha, expected, dataset, id_rule, batch_size,
                    chunk_images, local_tmp, include_unlabelled)
    finally:
        lock.unlink(missing_ok=True)


# Review 10 re-review R2. A decoder that fails on many inputs usually means a bug, not bad files, so the run stops.
# The floor (five failures) keeps a tiny run from stopping on one bad file; the limit is 1% of the readable inputs.
FAILURE_FLOOR = 5
FAILURE_LIMIT = 0.01


def _check_failure_rate(records: list[dict], n_inputs: int) -> None:
    """Raise FeatureError when more than FAILURE_LIMIT of the readable inputs failed (and at least FAILURE_FLOOR)."""
    if len(records) < FAILURE_FLOOR or len(records) <= FAILURE_LIMIT * n_inputs:
        return
    kind, count = Counter(r["error"] for r in records).most_common(1)[0]
    raise FeatureError(
        f"{len(records)} of {n_inputs} inputs failed ({100.0 * len(records) / n_inputs:.1f}%), more than 1%; "
        f"most common error {kind} ({count} times). The failures file is written; the run stops and no table is written."
    )


def _run(model: Extractor, tar_path: Path, out: Path, work: Path, tar_sha: str, expected: str, dataset: str,
         id_rule: str, batch_size: int, chunk_images: int, local_tmp, include_unlabelled: bool) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = _local_tmp(local_tmp)
    torch.manual_seed(SEED)
    for stale in work.glob("*.tmp"):
        stale.unlink()
    header = {
        "version": PIPELINE_VERSION,
        "pipeline_hash": model.pipeline_hash,
        "tar_sha256": tar_sha,
        "dataset": dataset,
        "id_rule": id_rule,
        "include_unlabelled": include_unlabelled,
        "chunk_images": chunk_images,
        "feature_dim": model.spec.feature_dim,
    }
    state_path = work / "state.json"
    policy = _ScanPolicy(dataset=dataset, id_rule=id_rule, include_unlabelled=include_unlabelled)
    with tarfile.open(tar_path, "r:") as tar:
        if state_path.exists():
            old = json.loads(state_path.read_text(encoding="utf-8"))
            for key, value in header.items():
                if old.get(key) != value:
                    raise ResumeMismatch(
                        f"{key} changed since {work} was started ({old.get(key)!r} -> {value!r}); "
                        f"delete {work} to start again"
                    )
            items = [_Item(tuple(r["container"]), r["member"], r["image_id"], r["archive"], bool(r["skip"]))
                     for r in map(json.loads, (work / "index.jsonl").read_text(encoding="utf-8").splitlines())]
            skipped = old["skipped"]
        else:
            items, skipped = _scan(tar, tmp_dir, policy)
            _check_unique(items)
            index_lines = [
                json.dumps({"container": list(it.container), "member": it.member, "image_id": it.image_id,
                            "archive": it.archive, "skip": it.skip}, sort_keys=True)
                for it in items
            ]
            _write_bytes_atomic(work / "index.jsonl", ("\n".join(index_lines) + "\n").encode("utf-8"))
            _write_bytes_atomic(
                state_path,
                json.dumps({**header, "n_inputs": len(items), "skipped": skipped}, sort_keys=True).encode("utf-8"),
            )

        n_chunks = math.ceil(len(items) / chunk_images)
        for k in range(n_chunks):
            part, fail_part = _part_paths(work, k)
            chunk = items[k * chunk_images:(k + 1) * chunk_images]
            if part.exists() and fail_part.exists() and _part_is_valid(work, k, chunk, model.pipeline_hash):
                continue
            for stale_file in (part, fail_part):
                stale_file.unlink(missing_ok=True)
            ids, archives, feats, failures = _process_chunk(model, tar, chunk, batch_size, tmp_dir)
            _write_bytes_atomic(
                fail_part,
                "".join(json.dumps(f, sort_keys=True) + "\n" for f in failures).encode("utf-8"),
            )
            _write_table_atomic(part, _table(ids, archives, model.pipeline_hash, feats))

    # Finalise: every non-skipped input is exactly one row or one failure, and the skipped ones are counted.
    tables = []
    fail_lines: list[str] = []
    for k in range(n_chunks):
        part, fail_part = _part_paths(work, k)
        tables.append(pq.read_table(part))
        fail_lines.extend(line for line in fail_part.read_text(encoding="utf-8").splitlines() if line)
    rows = (pa.concat_tables(tables) if tables
            else _table([], [], model.pipeline_hash, np.zeros((0, model.spec.feature_dim))))
    for name in rows.column_names:
        if name.startswith("f") and not np.isfinite(rows.column(name).to_numpy()).all():
            raise FeatureError(f"non-finite feature values in column {name}; refusing to write the output")
    row_ids = rows.column("image_id").to_pylist()
    row_archives = rows.column("archive").to_pylist()
    fail_records = [json.loads(line) for line in fail_lines]
    fail_ids = [r["image_id"] for r in fail_records]
    skipped_ids = [it.image_id for it in items if it.skip]
    nonskip_ids = [it.image_id for it in items if not it.skip]
    if len(set(row_ids)) != len(row_ids):
        raise FeatureError("duplicate rows in the parts")
    if set(row_ids) & set(fail_ids):
        raise FeatureError("an image is both a row and a failure")
    if len(row_ids) + len(fail_ids) + len(skipped_ids) != len(items) or set(row_ids) | set(fail_ids) != set(nonskip_ids):
        raise FeatureError(
            f"accounting mismatch: {len(row_ids)} rows + {len(fail_ids)} failures + {len(skipped_ids)} unlabelled "
            f"!= {len(items)} inputs"
        )
    # Review 10 re-review R2: the failures file is written first, so a stop still leaves every failure on record.
    fail_out = _sidecar(out, "failures.jsonl")
    _write_bytes_atomic(fail_out, "".join(line + "\n" for line in fail_lines).encode("utf-8"))
    if nonskip_ids and not row_ids:
        raise FeatureError(f"every one of {len(nonskip_ids)} readable inputs failed; refusing to write an empty output")
    _check_failure_rate(fail_records, len(nonskip_ids))

    _write_table_atomic(out, rows)
    manifest = {
        "job_id": os.environ.get("SLURM_JOB_ID", "none"),
        "node": socket.gethostname(),
        "git_commit": os.environ.get("TRIAGE_GIT_COMMIT", "unknown"),
        "pipeline_hash": model.pipeline_hash,
        "version": PIPELINE_VERSION,
        "model": {
            "entrypoint": model.spec.entrypoint,
            "revision": model.spec.revision,
            "checkpoint_sha256": model.spec.checkpoint_sha256,
            "feature_dim": model.spec.feature_dim,
        },
        "crop_frac": model.crop_frac,
        "crop_rule": CROP_RULE,
        "decode": DECODE_RULE,
        "dataset": dataset,
        "id_rule": id_rule,
        "include_unlabelled": include_unlabelled,
        "tar_name": tar_path.name,
        "tar_sha256": tar_sha,
        "tar_checksum_file": f"{dataset}.tar.sha256",
        "tar_checksum_sha256": expected,
        "tar_checksum_matched": True,
        "seed": SEED,
        "batch_size": batch_size,
        "chunk_images": chunk_images,
        "counts": {"inputs": len(items), "rows": len(row_ids), "failures": len(fail_ids),
                   "unlabelled_archive": len(skipped_ids)},
        "archives": _archive_report(items, row_archives, [r["archive"] for r in fail_records], dataset),
        "archive_warnings": _suspect_archives(items, dataset),
        "skipped_sidecars": skipped,
        "output": out.name,
        "output_sha256": _sha256_file(out),
        "runtime": runtime_info(model.device),
        "created_unix": int(time.time()),
    }
    _write_bytes_atomic(_sidecar(out, "manifest.json"), (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    shutil.rmtree(work)
    return out


# ---------- command line ----------

def _benchmark(model: Extractor, batch_sizes: list[int], n_images: int) -> None:
    """Throughput and peak memory on synthetic random images. No project image is read."""
    rng = np.random.default_rng(SEED)
    images = [Image.fromarray(rng.integers(0, 256, size=(384, 512, 3), dtype=np.uint8)) for _ in range(n_images)]
    for bs in batch_sizes:
        if model.device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(model.device)
        start = time.time()
        for i in range(0, n_images, bs):
            embed(model, images[i:i + bs])
        elapsed = time.time() - start
        if model.device.type == "cuda":
            peak = int(torch.cuda.max_memory_allocated(model.device))
        else:
            import resource

            peak = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
        print(json.dumps({"batch_size": bs, "images": n_images, "images_per_s": round(n_images / elapsed, 2),
                          "peak_mem_bytes": peak, "device": str(model.device)}, sort_keys=True), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.scoring.features")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("extract", "benchmark"):
        p = sub.add_parser(name)
        p.add_argument("--model", required=True)
        p.add_argument("--weights-root")
        p.add_argument("--source-root")
        p.add_argument("--panderm-checkpoint")
        p.add_argument("--crop-frac", type=float, default=0.8)
        p.add_argument("--device")
    ext = sub.choices["extract"]
    ext.add_argument("--tar", required=True)
    ext.add_argument("--out", required=True)
    ext.add_argument("--batch-size", type=int, default=32)
    ext.add_argument("--chunk-images", type=int, default=256)
    ext.add_argument("--dataset", required=True, choices=sorted(DATASET_ID_RULES))
    ext.add_argument("--local-tmp")
    ext.add_argument("--include-unlabelled", action="store_true", help="also read unlabelled archives (MILK10k test)")
    bench = sub.choices["benchmark"]
    bench.add_argument("--batch-sizes", default="8,16,32")
    bench.add_argument("--images", type=int, default=64)
    args = parser.parse_args(argv)

    model = build_extractor(
        args.model,
        weights_root=args.weights_root,
        source_root=args.source_root,
        panderm_checkpoint=args.panderm_checkpoint,
        crop_frac=args.crop_frac,
        device=args.device,
    )
    if args.cmd == "benchmark":
        _benchmark(model, [int(x) for x in args.batch_sizes.split(",")], args.images)
        return 0
    result = extract(
        model, args.tar, args.out,
        batch_size=args.batch_size, chunk_images=args.chunk_images,
        dataset=args.dataset, local_tmp=args.local_tmp, include_unlabelled=args.include_unlabelled,
    )
    print(json.dumps({"output": str(result)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
