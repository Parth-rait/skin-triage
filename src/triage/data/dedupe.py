"""Perceptual hashing and duplicate clusters (plan Task 9).

pHash: grey 32x32 resample, 2-D DCT-II, keep the 8x8 low-frequency block, threshold at its median.
The Hamming threshold is HAMMING_THRESHOLD. Clusters are connected components of two kinds of edge:
a shared archive lesion ID (any dataset) and a pHash match within the threshold (any dataset).

Real-data evidence for the threshold is in registry/decisions/ (Task 9 report): the null
distribution over different-modality pairs and the distance of resaved JPEGs to their originals.

Stream-hashing (`hash_tars`) reads images from the tars and their zips on the cluster. It never
extracts individual files, except that nested PAD-UFES-20 zips are copied once to scratch.
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import tarfile
import tempfile
import zipfile
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image
from scipy.fft import dctn
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# Chosen on evidence (see the Task 9 report and registry/decisions/counts.md). Change only with a decision.
HAMMING_THRESHOLD = 4

HASH_GRID = 32
HASH_KEEP = 8
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")
REQUIRED_COLUMNS = ("dataset", "image_id", "lesion_id", "phash")
HIST_BINS = 65  # Hamming distances 0..64


def _grey_hash(img: Image.Image) -> int:
    grey = img.convert("L").resize((HASH_GRID, HASH_GRID), Image.Resampling.BILINEAR)
    coeffs = dctn(np.asarray(grey, dtype=np.float64), type=2, norm="ortho")[:HASH_KEEP, :HASH_KEEP]
    bits = (coeffs > np.median(coeffs)).ravel()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def _open(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    if img.format == "JPEG":
        img.draft("L", (128, 128))  # DCT-domain downscale: much faster, same grid after resample
    return img


def phash_bytes(data: bytes) -> int:
    """64-bit perceptual hash of an encoded image (JPEG or PNG)."""
    return _grey_hash(_open(data))


def _phash_and_size(data: bytes) -> tuple[int, int, int]:
    img = _open(data)
    width, height = img.size
    return _grey_hash(img), width, height


def hamming(a: int, b: int) -> int:
    return int(a ^ b).bit_count()


def _as_u64(hashes: Any) -> np.ndarray:
    return np.asarray([int(h) for h in hashes], dtype=np.uint64)


def near_pairs(hashes: np.ndarray, threshold: int = HAMMING_THRESHOLD, block: int = 512) -> np.ndarray:
    """Index pairs (i, j), i < j, whose hashes are within `threshold` bits. Shape (k, 2)."""
    h = _as_u64(hashes)
    n = len(h)
    found: list[np.ndarray] = []
    cols = np.arange(n)[None, :]
    for start in range(0, n, block):
        stop = min(n, start + block)
        dist = np.bitwise_count(h[start:stop, None] ^ h[None, :])
        rows = np.arange(start, stop)[:, None]
        i, j = np.nonzero((dist <= threshold) & (cols > rows))
        if len(i):
            found.append(np.stack([i + start, j], axis=1))
    if not found:
        return np.zeros((0, 2), dtype=np.int64)
    return np.concatenate(found).astype(np.int64)


def distance_histogram(a: np.ndarray, b: np.ndarray | None = None, block: int = 512) -> np.ndarray:
    """Counts of Hamming distances 0..64. With b None: every unordered pair within a. Otherwise every a-b pair."""
    ha = _as_u64(a)
    same = b is None
    hb = ha if same else _as_u64(b)
    hist = np.zeros(HIST_BINS, dtype=np.int64)
    cols = np.arange(len(hb))[None, :]
    for start in range(0, len(ha), block):
        stop = min(len(ha), start + block)
        dist = np.bitwise_count(ha[start:stop, None] ^ hb[None, :]).astype(np.int64)
        if same:
            rows = np.arange(start, stop)[:, None]
            dist = dist[cols > rows]
        hist += np.bincount(dist.ravel(), minlength=HIST_BINS)[:HIST_BINS]
    return hist


def components(n: int, pairs: np.ndarray) -> np.ndarray:
    """Connected-component label for each of n nodes, from an (k, 2) array of linked index pairs."""
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    pairs = np.asarray(pairs, dtype=np.int64).reshape(-1, 2)
    graph = coo_matrix((np.ones(len(pairs), dtype=np.int8), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, labels = connected_components(graph, directed=False)
    return labels.astype(np.int64)


def _is_missing(value: Any) -> bool:
    return value is None or (not isinstance(value, str) and bool(pd.isna(value)))


def find_duplicates(df: pd.DataFrame, threshold: int = HAMMING_THRESHOLD) -> pd.DataFrame:
    """Duplicate clusters over every dataset. Returns one row per image: dataset, image_id, cluster_id.

    Links: the same non-empty lesion_id (any dataset), and a pHash within `threshold` bits (any dataset).
    Rows are keyed by (dataset, image_id); a repeated key raises. A missing pHash raises.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"find_duplicates: missing columns {missing}")
    if df["phash"].map(_is_missing).any():
        raise ValueError("find_duplicates: a row has no pHash; nothing is dropped silently")
    if df.duplicated(["dataset", "image_id"]).any():
        raise ValueError("find_duplicates: (dataset, image_id) appears more than once")
    work = df.sort_values(["dataset", "image_id"], kind="stable").reset_index(drop=True)
    n = len(work)

    lesion_links: list[tuple[int, int]] = []
    first_seen: dict[str, int] = {}
    for i, lesion in enumerate(work["lesion_id"].tolist()):
        if _is_missing(lesion):
            continue
        if lesion in first_seen:
            lesion_links.append((first_seen[lesion], i))
        else:
            first_seen[lesion] = i

    hash_links = near_pairs(_as_u64(work["phash"]), threshold)
    all_links = np.concatenate([np.asarray(lesion_links, dtype=np.int64).reshape(-1, 2), hash_links])
    labels = components(n, all_links)
    out = work[["dataset", "image_id"]].copy()
    out["cluster_id"] = [f"C{label:06d}" for label in labels]
    return out.reset_index(drop=True)


def read_hash_table(path: str | Path) -> pd.DataFrame:
    """Read the CSV written by `hash`. pHash is hex in the file and an int in memory."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    table["phash"] = [int(x, 16) for x in table["phash"]]
    return table


# ---- streaming hash of the archives (cluster only) ----------------------------------------

def _image_members(names: list[str]) -> list[str]:
    return sorted(n for n in names if not n.endswith("/") and n.lower().endswith(IMAGE_SUFFIXES))


def _hash_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    """Hash one chunk of members. The task names either a tar member (`tar`, `outer`) or a zip file (`zip`)."""
    out: list[dict[str, Any]] = []
    if task.get("tar"):
        with tarfile.open(task["tar"], "r:") as tar:
            with zipfile.ZipFile(tar.extractfile(task["outer"])) as archive:
                out = _hash_members(archive, task)
    else:
        with zipfile.ZipFile(task["zip"]) as archive:
            out = _hash_members(archive, task)
    return out


def _hash_members(archive: zipfile.ZipFile, task: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for member, image_id in task["members"]:
        digest, width, height = _phash_and_size(archive.read(member))
        rows.append({
            "dataset": task["dataset"], "archive": task["archive"], "image_id": image_id,
            "member": member, "phash": f"{digest:016x}", "width": width, "height": height,
        })
    return rows


def _id_for(rule: str, member: str) -> str:
    base = os.path.basename(member)
    if rule == "isic":
        from triage.data.download import image_id_from_member  # ISIC `_downsampled` join rule

        return image_id_from_member(base)
    if rule == "stem":
        return os.path.splitext(base)[0]
    if rule == "basename":
        return base
    raise ValueError(f"unknown id rule {rule!r}")


def _tasks_for(spec: dict[str, Any], names: list[str], chunk: int) -> list[dict[str, Any]]:
    members = [(m, _id_for(spec["id_rule"], m)) for m in _image_members(names)]
    ids = [image_id for _, image_id in members]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{spec['dataset']}/{spec['archive']}: image ids are not unique")
    base = {k: spec[k] for k in ("dataset", "archive")}
    return [
        {**base, **spec["source"], "members": members[i:i + chunk]}
        for i in range(0, len(members), chunk)
    ]


def hash_tars(specs: list[dict[str, Any]], workers: int, chunk: int = 200) -> pd.DataFrame:
    """Hash every image in each spec and return one row per image.

    A spec has: dataset, archive (`train` or `test`), id_rule (`isic`, `stem` or `basename`), and a
    `source`: {"tar": path, "outer": tar member name} for a zip inside the tar, or {"zip": path} for a
    zip already on disk (nested PAD-UFES-20 parts are copied there once, by `_materialise`).
    """
    tasks: list[dict[str, Any]] = []
    for spec in specs:
        source = spec["source"]
        if "tar" in source:
            with tarfile.open(source["tar"], "r:") as tar:
                with zipfile.ZipFile(tar.extractfile(source["outer"])) as archive:
                    names = archive.namelist()
        else:
            with zipfile.ZipFile(source["zip"]) as archive:
                names = archive.namelist()
        tasks.extend(_tasks_for(spec, names, chunk))
    rows: list[dict[str, Any]] = []
    with Pool(workers) as pool:
        for result in pool.imap_unordered(_hash_task, tasks):
            rows.extend(result)
    table = pd.DataFrame(rows, columns=["dataset", "archive", "image_id", "member", "phash", "width", "height"])
    return table.sort_values(["dataset", "archive", "image_id"], kind="stable").reset_index(drop=True)


def materialise(tar_path: str | Path, outer: str, inner_names: list[str], dest: str | Path) -> dict[str, str]:
    """Copy nested zips out of an outer zip (inside the tar) to `dest`. Returns member name -> local path."""
    paths: dict[str, str] = {}
    with tarfile.open(tar_path, "r:") as tar:
        with zipfile.ZipFile(tar.extractfile(outer)) as archive:
            for inner in inner_names:
                archive.extract(inner, path=dest)
                paths[inner] = os.path.join(dest, inner)
    return paths


def write_hash_table(table: pd.DataFrame, path: str | Path) -> str:
    """Write the hash table as CSV (no index, LF line ends). Returns the sha256 of the file."""
    import hashlib

    buf = io.StringIO()
    table.to_csv(buf, index=False, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    data = buf.getvalue().encode("utf-8")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = f"{path}.part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return hashlib.sha256(data).hexdigest()


def _scratch_tmp(root: str | None) -> str:
    return tempfile.mkdtemp(prefix="task9-", dir=root)


def remove_tree(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
