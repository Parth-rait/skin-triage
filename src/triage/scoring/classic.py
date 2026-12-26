"""Simple hand-made baseline features (plan Task 12, rung 1 of the ladder). numpy and PIL only; no skimage.

Every image is resized to 128 x 128 (aspect not kept [my call]). Features, in CLASSIC_NAMES order:
- colour: mean and standard deviation of R, G, B and of H, S, V over the whole image (12 numbers);
- lesion area: share of pixels in the dark part of an Otsu split of greyscale (1);
- edge strength: mean gradient magnitude over the image and over the lesion boundary (2);
- asymmetry: 1 - IoU of the lesion mask with its mirror about its centroid, horizontal and vertical (2);
- texture: uniform local binary pattern histogram, 8 neighbours, radius 1, 59 bins (59).

Extraction (`python -m triage.scoring.classic`) reads images from a dataset tar. It checks the tar against its
registered sha256 and reuses the features extractor's rules: the scan of tar and nested zips, the image-ID rule per
dataset, the MILK10k test-archive skip, the duplicate-ID check and the decode rule. It writes one Parquet of the
same shape as the deep features (image_id, pipeline_hash, archive, then the features).

The features module is imported for its scan rules and decoder (it imports torch); the pipeline hash covers the
decoder source, so a decoder change gives a new hash (R12 cycle 1 finding 1).
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import tarfile
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from triage.data.download import recorded_sha256
from triage.scoring import features as F  # the decoder's source is part of the pipeline hash (R12 cycle 1)

SIDE = 128
DATASETS = ("isic2019", "milk10k", "padufes20")
LBP_BINS = 59
CLASSIC_NAMES: tuple[str, ...] = tuple(
    [f"rgb_mean_{c}" for c in "rgb"]
    + [f"rgb_std_{c}" for c in "rgb"]
    + [f"hsv_mean_{c}" for c in "hsv"]
    + [f"hsv_std_{c}" for c in "hsv"]
    + ["lesion_area", "edge_all", "edge_boundary", "asym_h", "asym_v"]
    + [f"lbp_{i:02d}" for i in range(LBP_BINS)]
)


def _otsu_threshold(gray: np.ndarray) -> int:
    hist = np.bincount(gray.astype(np.uint8).ravel(), minlength=256).astype(float)
    levels = np.arange(256, dtype=float)
    w0 = np.cumsum(hist)
    w1 = hist.sum() - w0
    s0 = np.cumsum(hist * levels)
    total = s0[-1]
    valid = (w0 > 0) & (w1 > 0)
    m0 = np.divide(s0, w0, out=np.zeros_like(s0), where=w0 > 0)
    m1 = np.divide(total - s0, w1, out=np.zeros_like(s0), where=w1 > 0)
    between = np.where(valid, w0 * w1 * (m0 - m1) ** 2, -1.0)
    return int(np.argmax(between))


def _erode(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, constant_values=False)
    return mask & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]


def _xor_over_union(a: np.ndarray, b: np.ndarray) -> float:
    union = np.count_nonzero(a | b)
    return 0.0 if union == 0 else float(np.count_nonzero(a ^ b)) / union


def _asymmetry(mask: np.ndarray) -> tuple[float, float]:
    if not mask.any():
        return 0.0, 0.0
    ys, xs = np.nonzero(mask)
    cy, cx = ys.mean(), xs.mean()
    height, width = mask.shape
    cols = np.arange(width)
    mirror_c = np.rint(2 * cx - cols).astype(int)
    ok_c = (mirror_c >= 0) & (mirror_c < width)
    mirror_h = np.zeros_like(mask)
    mirror_h[:, cols[ok_c]] = mask[:, mirror_c[ok_c]]
    rows = np.arange(height)
    mirror_r = np.rint(2 * cy - rows).astype(int)
    ok_r = (mirror_r >= 0) & (mirror_r < height)
    mirror_v = np.zeros_like(mask)
    mirror_v[rows[ok_r], :] = mask[mirror_r[ok_r], :]
    return _xor_over_union(mask, mirror_h), _xor_over_union(mask, mirror_v)


def _uniform_table() -> np.ndarray:
    table = np.empty(256, dtype=np.int64)
    next_bin = 0
    for code in range(256):
        bits = [(code >> i) & 1 for i in range(8)]
        transitions = sum(bits[i] != bits[(i + 1) % 8] for i in range(8))
        if transitions <= 2:
            table[code] = next_bin
            next_bin += 1
        else:
            table[code] = LBP_BINS - 1
    assert next_bin == LBP_BINS - 1
    return table


_UNIFORM = _uniform_table()


def _lbp_histogram(gray: np.ndarray) -> np.ndarray:
    g = gray.astype(np.int16)
    c = g[1:-1, 1:-1]
    neighbours = [
        g[0:-2, 0:-2], g[0:-2, 1:-1], g[0:-2, 2:], g[1:-1, 2:],
        g[2:, 2:], g[2:, 1:-1], g[2:, 0:-2], g[1:-1, 0:-2],
    ]
    codes = np.zeros(c.shape, dtype=np.int64)
    for bit, nb in enumerate(neighbours):
        codes |= (nb >= c).astype(np.int64) << bit
    hist = np.bincount(_UNIFORM[codes].ravel(), minlength=LBP_BINS).astype(float)
    return hist / hist.sum()


def classic_features(image: Image.Image) -> np.ndarray:
    """The baseline feature vector (length len(CLASSIC_NAMES)) for one PIL image."""
    rgb = image.convert("RGB").resize((SIDE, SIDE), Image.Resampling.BILINEAR)
    arr = np.asarray(rgb, dtype=np.float64).reshape(-1, 3) / 255.0
    hsv = np.asarray(rgb.convert("HSV"), dtype=np.float64).reshape(-1, 3) / 255.0
    colour = np.concatenate([arr.mean(axis=0), arr.std(axis=0), hsv.mean(axis=0), hsv.std(axis=0)])
    gray = np.asarray(rgb.convert("L"), dtype=np.float64)
    mask = gray <= _otsu_threshold(gray)
    gy, gx = np.gradient(gray / 255.0)
    magnitude = np.hypot(gx, gy)
    boundary = mask & ~_erode(mask)
    edge_all = float(magnitude.mean())
    edge_boundary = float(magnitude[boundary].mean()) if boundary.any() else 0.0
    asym_h, asym_v = _asymmetry(mask)
    shape = np.array([mask.mean(), edge_all, edge_boundary, asym_h, asym_v])
    return np.concatenate([colour, shape, _lbp_histogram(gray.astype(np.uint8))])


def pipeline_hash(side: int, names, lbp_bins: int, sources) -> str:
    """sha256 over the feature geometry (side, names, LBP bins) and the source text of the feature code.
    Thresholds are bound to this hash (CLAUDE.md), so any change to the features changes it."""
    digest = hashlib.sha256()
    digest.update(repr((int(side), tuple(names), int(lbp_bins))).encode("utf-8"))
    for text in sources:
        digest.update(text.encode("utf-8"))
        digest.update(b"\x00")
    return digest.hexdigest()


def _feature_sources() -> tuple[str, ...]:
    """Source text of the feature code and of the image decoder (its scale, modes and caps), read at call time so a
    changed or monkeypatched decoder changes the hash. The decoder's module-level rule text is included too."""
    code = tuple(inspect.getsource(f) for f in (
        _otsu_threshold, _erode, _xor_over_union, _asymmetry, _uniform_table, _lbp_histogram, classic_features,
    ))
    decoder = (inspect.getsource(F.decode_image), inspect.getsource(F.ImageDecodeError), F.DECODE_RULE)
    return code + decoder


PIPELINE_HASH = pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, _feature_sources())


def _sha256_stream(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_tar(dataset: str, tar_path: Path, split_csv: Path, out_dir: Path,
                expected_sha256: str | None = None) -> dict:
    """Baseline features for every split row of one dataset. Writes <out_dir>/<dataset>.parquet and a JSON record.

    `expected_sha256` defaults to the registered checksum; it is passed only by tests with synthetic tars.
    """
    if dataset not in DATASETS:
        raise ValueError(f"unknown dataset {dataset!r}; expected one of {DATASETS}")
    expected = expected_sha256 if expected_sha256 is not None else recorded_sha256(dataset)
    if expected is None:
        raise ValueError(f"no registered checksum for {dataset}")
    actual = _sha256_stream(tar_path)
    if actual != expected:
        raise ValueError(f"tar sha256 {actual} does not match the registered {expected}")
    split = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
    wanted = set(split.loc[split["dataset"] == dataset, "image_id"])
    policy = F._ScanPolicy(dataset=dataset, id_rule=F._id_rule(dataset), include_unlabelled=False)
    local_tmp = F._local_tmp(None)
    rows, failures = [], []
    with tarfile.open(tar_path, "r:") as tar:
        items, sidecars = F._scan(tar, local_tmp, policy)
        F._check_unique(items)
        members = {m.name: m for m in tar.getmembers()}
        todo = [it for it in items if not it.skip and it.image_id in wanted]
        by_container: dict[tuple[str, ...], list] = {}
        for it in todo:
            by_container.setdefault(it.container, []).append(it)
        for container, group in by_container.items():
            with ExitStack() as stack:
                if container:
                    # One zip (or a zip inside a zip, as in PAD-UFES-20) opened once per container.
                    zf = F._open_container(stack, tar, container, local_tmp)
                    blobs = [(it, zf.read(it.member)) for it in group]
                else:
                    blobs = [(it, tar.extractfile(members[it.member]).read()) for it in group]
            for it, data in blobs:
                try:
                    feats = classic_features(F.decode_image(data))
                except Exception as exc:  # every failure is recorded; the run then stops
                    failures.append({"image_id": it.image_id, "error": type(exc).__name__})
                    continue
                rows.append([it.image_id, PIPELINE_HASH, it.archive, *feats])
    found = {r[0] for r in rows}
    missing = sorted(wanted - found)
    if missing:
        raise ValueError(f"{len(missing)} split rows of {dataset} were not in the tar; first {missing[:3]}")
    if failures:
        raise ValueError(f"{len(failures)} images failed to decode; the baseline needs every row")
    table = pd.DataFrame(rows, columns=["image_id", "pipeline_hash", "archive", *CLASSIC_NAMES])
    table = table.sort_values("image_id", kind="stable").reset_index(drop=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{dataset}.parquet"
    table.to_parquet(out, index=False)
    counts = {
        "tar_items": len(items),
        "skipped_unlabelled_archive": sum(1 for it in items if it.skip),
        "sidecars": len(sidecars),
        "not_in_split": len(items) - sum(1 for it in items if it.skip) - len(todo),
    }
    record = {
        "dataset": dataset, "tar_sha256": actual, "rows": int(len(table)), "wanted": len(wanted),
        "failures": failures, "counts": counts, "pipeline_hash": PIPELINE_HASH,
        "names": list(CLASSIC_NAMES), "id_rule": policy.id_rule, "out": str(out),
    }
    (out_dir / f"{dataset}.json").write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Task 12 classic baseline extraction.")
    parser.add_argument("--dataset", required=True, choices=DATASETS)
    parser.add_argument("--tar", required=True, type=Path)
    parser.add_argument("--split-csv", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    from triage.scoring.heads import _registered_split_sha  # the split file must be registered (plan 6.1)

    _registered_split_sha(args.split_csv)
    record = extract_tar(args.dataset, args.tar, args.split_csv, args.out_dir)
    print(f"CLASSIC {record['dataset']} rows={record['rows']} wanted={record['wanted']} "
          f"failures={len(record['failures'])} counts={record['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
