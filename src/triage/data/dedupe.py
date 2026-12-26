"""Perceptual hashing, verified duplicates and duplicate clusters (plan Task 9; decision 2026-12-20-09).

pHash: grey 32x32 resample, 2-D DCT-II, keep the 8x8 low-frequency block, threshold at its median.
Two images are a duplicate if they share an archive lesion ID, or if their pHash distance is at most
HAMMING_THRESHOLD AND their full-image SSIM (on a 64x64 grey grid, `ssim_full`) is at least
SSIM_THRESHOLD. Clusters are connected components of those links.

SSIM needs pixels, so it is computed once on the cluster (`verify` command), for EVERY pHash match,
and written to a CSV with its sha256. `find_duplicates` takes that evidence as a required argument and
raises if a hash match has no evidence, if evidence names a pair that is not a hash match, or if a
stored distance disagrees with the hash table. Nothing is accepted or ignored silently.

Verified links alone may join at most MAX_LESIONS_PER_CLUSTER archive lesions (ruling 2).

Stream-hashing (`hash_tars`) reads images from the tars and their zips on the cluster. It never
extracts individual files, except that nested PAD-UFES-20 zips are copied once to scratch or node-local
storage (`materialise`).
"""

from __future__ import annotations

import csv
import hashlib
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
from scipy.ndimage import uniform_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# Chosen on evidence (see registry/decisions/2026-12-20-09). Change only with a dated decision.
HAMMING_THRESHOLD = 4
SSIM_THRESHOLD = 0.96  # decision 09 ruling 1: the resave minimum (0.9619), rounded down
MAX_LESIONS_PER_CLUSTER = 5  # decision 09 ruling 2

HASH_GRID = 32
HASH_KEEP = 8
SSIM_GRID = 64  # the grid of the Task 9 measurement (measure.sh `feats`)
SSIM_WINDOW = 7
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")
REQUIRED_COLUMNS = ("dataset", "image_id", "lesion_id", "phash")
EVIDENCE_COLUMNS = ("dataset_a", "image_id_a", "dataset_b", "image_id_b", "hamming", "ssim", "pixel_identical")
HIST_BINS = 65  # Hamming distances 0..64
_C1 = (0.01 * 255) ** 2
_C2 = (0.03 * 255) ** 2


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


# ---- SSIM (verified duplicates) ------------------------------------------------------------

def grey_grid(data: bytes) -> np.ndarray:
    """The 64x64 float grey grid used for SSIM. Full decode (no draft), RGB, then L, then bilinear.

    This is the definition used by the Task 9 measurement (jobs 23256 to 23262), kept so the numbers
    are comparable. Do not change it without a decision.
    """
    rgb = Image.open(io.BytesIO(data)).convert("RGB")
    grey = rgb.convert("L")
    return np.asarray(grey.resize((SSIM_GRID, SSIM_GRID), Image.Resampling.BILINEAR), dtype=np.float64)


def decoded_sha(data: bytes) -> str:
    """sha256 of the decoded RGB pixels. Equal digests mean pixel-identical copies."""
    rgb = Image.open(io.BytesIO(data)).convert("RGB")
    return hashlib.sha256(np.ascontiguousarray(np.asarray(rgb)).tobytes()).hexdigest()


def _ssim_mean(x: np.ndarray, y: np.ndarray, mask: np.ndarray) -> float:
    """Mean SSIM over the valid window centres of a masked 7x7 uniform window (measure.sh `ssim`)."""
    def f(z: np.ndarray) -> np.ndarray:
        return uniform_filter(z, size=SSIM_WINDOW, mode="constant")

    mf = mask.astype(float)
    n = f(mf)
    valid = n > 0.999
    if not valid.any():
        return 0.0
    nn = np.maximum(n, 1e-9)
    mx = f(x * mf) / nn
    my = f(y * mf) / nn
    sxx = f(x * x * mf) / nn - mx * mx
    syy = f(y * y * mf) / nn - my * my
    sxy = f(x * y * mf) / nn - mx * my
    s = ((2 * mx * my + _C1) * (2 * sxy + _C2)) / ((mx * mx + my * my + _C1) * (sxx + syy + _C2))
    return float(s[valid].mean())


def ssim_full(x: np.ndarray, y: np.ndarray) -> float:
    """SSIM of two grids from `grey_grid`, over the whole image (the `ssim_full` signal of measure.sh)."""
    if x.shape != (SSIM_GRID, SSIM_GRID) or y.shape != (SSIM_GRID, SSIM_GRID):
        raise ValueError(f"ssim_full expects {SSIM_GRID}x{SSIM_GRID} grids, got {x.shape} and {y.shape}")
    return _ssim_mean(x, y, np.ones((SSIM_GRID, SSIM_GRID), dtype=bool))


def verify_pair(data_a: bytes, data_b: bytes) -> dict[str, Any]:
    """Evidence for one pair of encoded images: pHash distance, full-image SSIM, pixel identity."""
    return {
        "hamming": hamming(phash_bytes(data_a), phash_bytes(data_b)),
        "ssim": ssim_full(grey_grid(data_a), grey_grid(data_b)),
        "pixel_identical": decoded_sha(data_a) == decoded_sha(data_b),
    }


# ---- hash-level helpers ---------------------------------------------------------------------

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


# ---- evidence ---------------------------------------------------------------------------------

def _canonical_pairs(table: pd.DataFrame) -> pd.DataFrame:
    """Return the pair columns with (dataset_a, image_id_a) <= (dataset_b, image_id_b) in every row."""
    da, ia = table["dataset_a"].to_numpy(), table["image_id_a"].to_numpy()
    db, ib = table["dataset_b"].to_numpy(), table["image_id_b"].to_numpy()
    swap = [(x, y) > (u, v) for x, y, u, v in zip(da, ia, db, ib, strict=True)]
    out = table.copy()
    out.loc[swap, ["dataset_a", "image_id_a", "dataset_b", "image_id_b"]] = (
        table.loc[swap, ["dataset_b", "image_id_b", "dataset_a", "image_id_a"]].to_numpy())
    return out


def write_evidence(table: pd.DataFrame, path: str | Path) -> str:
    """Write the SSIM evidence CSV (canonical pair order, full float precision, LF). Returns the sha256."""
    missing = [c for c in EVIDENCE_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"write_evidence: missing columns {missing}")
    out = _canonical_pairs(table[list(EVIDENCE_COLUMNS)])
    out = out.sort_values(["dataset_a", "image_id_a", "dataset_b", "image_id_b"], kind="stable")
    buf = io.StringIO()
    out.to_csv(buf, index=False, lineterminator="\n", float_format="%.17g")
    data = buf.getvalue().encode("utf-8")
    tmp = f"{path}.part"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return hashlib.sha256(data).hexdigest()


def read_evidence(path: str | Path) -> pd.DataFrame:
    """Read the evidence CSV. Ids are strings; hamming is an int; ssim a float; pixel_identical a bool."""
    table = pd.read_csv(path, dtype={"dataset_a": str, "image_id_a": str, "dataset_b": str, "image_id_b": str},
                        keep_default_na=False)
    missing = [c for c in EVIDENCE_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"read_evidence: missing columns {missing}")
    table["hamming"] = table["hamming"].astype(int)
    table["ssim"] = table["ssim"].astype(float)
    table["pixel_identical"] = table["pixel_identical"].map(lambda v: str(v).lower() == "true")
    return table[list(EVIDENCE_COLUMNS)]


def _lesion_keys(work: pd.DataFrame) -> list[Any]:
    """A lesion key per row: the archive lesion ID, or the row itself when it has none."""
    keys = []
    for i, (lesion, dataset, image) in enumerate(zip(work["lesion_id"], work["dataset"], work["image_id"],
                                                     strict=True)):
        keys.append(("row", dataset, image) if _is_missing(lesion) else ("lesion", lesion))
    return keys


def _row_index(work: pd.DataFrame) -> dict[tuple[str, str], int]:
    return {(d, i): k for k, (d, i) in enumerate(zip(work["dataset"], work["image_id"], strict=True))}


def near_pair_table(work: pd.DataFrame, threshold: int = HAMMING_THRESHOLD) -> pd.DataFrame:
    """Every pair of rows (rows of `work`) whose pHash is within `threshold`, in canonical order."""
    h = _as_u64(work["phash"])
    pairs = near_pairs(h, threshold)
    i, j = pairs[:, 0], pairs[:, 1]
    dist = np.bitwise_count(h[i] ^ h[j]).astype(int)
    ds, ids = work["dataset"].to_numpy(), work["image_id"].to_numpy()
    table = pd.DataFrame({"dataset_a": ds[i], "image_id_a": ids[i], "dataset_b": ds[j], "image_id_b": ids[j],
                          "hamming": dist})
    return _canonical_pairs(table) if len(table) else table


def _check_evidence(work: pd.DataFrame, evidence: pd.DataFrame, threshold: int) -> pd.DataFrame:
    """Return the evidence in canonical order. Raise unless it covers exactly the hash matches."""
    missing = [c for c in EVIDENCE_COLUMNS if c not in evidence.columns]
    if missing:
        raise ValueError(f"find_duplicates: evidence missing columns {missing}")
    ev = _canonical_pairs(evidence[list(EVIDENCE_COLUMNS)].reset_index(drop=True))
    if len(ev):
        if (~np.isfinite(ev["ssim"].to_numpy(dtype=float))).any():
            raise ValueError("find_duplicates: evidence has a non-finite SSIM")
        if ev.duplicated(["dataset_a", "image_id_a", "dataset_b", "image_id_b"]).any():
            raise ValueError("find_duplicates: evidence has the same pair twice")
    near = near_pair_table(work, threshold)
    key = ["dataset_a", "image_id_a", "dataset_b", "image_id_b"]
    merged = near.merge(ev, on=key, how="outer", suffixes=("_hash", "_ev"), indicator=True)
    lacking = merged[merged["_merge"] == "left_only"]
    if len(lacking):
        row = lacking.iloc[0]
        raise ValueError(
            f"find_duplicates: {len(lacking)} hash matches have no SSIM evidence, e.g. "
            f"{row['dataset_a']}/{row['image_id_a']} and {row['dataset_b']}/{row['image_id_b']}; "
            "nothing is accepted or ignored silently"
        )
    stale = merged[merged["_merge"] == "right_only"]
    if len(stale):
        row = stale.iloc[0]
        raise ValueError(
            f"find_duplicates: {len(stale)} evidence rows are not a hash match within {threshold} "
            f"(stale file?), e.g. {row['dataset_a']}/{row['image_id_a']} and {row['dataset_b']}/{row['image_id_b']}"
        )
    both = merged[merged["_merge"] == "both"]
    bad = both[both["hamming_hash"] != both["hamming_ev"]]
    if len(bad):
        row = bad.iloc[0]
        raise ValueError(
            f"find_duplicates: {len(bad)} evidence rows disagree with the hash table on hamming, e.g. "
            f"{row['dataset_a']}/{row['image_id_a']} and {row['dataset_b']}/{row['image_id_b']}"
        )
    return ev


def verified_pairs(evidence: pd.DataFrame) -> pd.DataFrame:
    """The evidence rows that pass the duplicate rule: SSIM at least SSIM_THRESHOLD."""
    return evidence[evidence["ssim"] >= SSIM_THRESHOLD].reset_index(drop=True)


def verified_components(work: pd.DataFrame, evidence: pd.DataFrame) -> pd.DataFrame:
    """Components of verified links alone (no lesion IDs), with the archive lesions each one joins.

    Columns: dataset, image_id, component, lesions. Used to enforce ruling 2 and to report it.
    """
    work = work.reset_index(drop=True)
    index = _row_index(work)
    ver = verified_pairs(evidence)
    links = []
    for da, ia, db, ib in zip(ver["dataset_a"], ver["image_id_a"], ver["dataset_b"], ver["image_id_b"],
                              strict=True):
        if (da, ia) not in index or (db, ib) not in index:
            raise ValueError(f"verified pair names an image not in the table: {da}/{ia} {db}/{ib}")
        links.append((index[(da, ia)], index[(db, ib)]))
    labels = components(len(work), np.asarray(links, dtype=np.int64).reshape(-1, 2))
    keys = _lesion_keys(work)
    out = work[["dataset", "image_id"]].copy()
    out["component"] = labels
    per_component: dict[int, set] = {}
    for label, key in zip(labels, keys, strict=True):
        per_component.setdefault(int(label), set()).add(key)
    out["lesions"] = [len(per_component[int(label)]) for label in labels]
    return out


def find_duplicates(df: pd.DataFrame, evidence: pd.DataFrame, threshold: int = HAMMING_THRESHOLD) -> pd.DataFrame:
    """Duplicate clusters over every dataset. Returns one row per image: dataset, image_id, cluster_id.

    Links: the same non-empty lesion_id (any dataset), and a verified pair (pHash within `threshold`
    and SSIM at least SSIM_THRESHOLD). `evidence` is required and must cover every hash match exactly.
    Raises if verified links alone join more than MAX_LESIONS_PER_CLUSTER archive lesions.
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
    ev = _check_evidence(work, evidence, threshold)

    comp = verified_components(work, ev)
    too_big = comp[comp["lesions"] > MAX_LESIONS_PER_CLUSTER]
    if len(too_big):
        row = too_big.iloc[0]
        raise ValueError(
            f"find_duplicates: verified links alone join {int(row['lesions'])} archive lesions into one "
            f"cluster, more than {MAX_LESIONS_PER_CLUSTER} allowed, e.g. {row['dataset']}/{row['image_id']}; "
            "the build stops rather than chain them silently (decision 09 ruling 2)"
        )

    index = _row_index(work)
    lesion_links: list[tuple[int, int]] = []
    first_seen: dict[str, int] = {}
    for i, lesion in enumerate(work["lesion_id"].tolist()):
        if _is_missing(lesion):
            continue
        if lesion in first_seen:
            lesion_links.append((first_seen[lesion], i))
        else:
            first_seen[lesion] = i

    ver = verified_pairs(ev)
    pair_links = [(index[(a, b)], index[(c, d)])
                  for a, b, c, d in zip(ver["dataset_a"], ver["image_id_a"], ver["dataset_b"], ver["image_id_b"],
                                        strict=True)]
    all_links = np.concatenate([np.asarray(lesion_links, dtype=np.int64).reshape(-1, 2),
                                np.asarray(pair_links, dtype=np.int64).reshape(-1, 2)])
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
    zip already on disk (nested PAD-UFES-20 parts are copied there once, by `materialise`).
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
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(tar_path, "r:") as tar:
        with zipfile.ZipFile(tar.extractfile(outer)) as archive:
            for inner in inner_names:
                target = os.path.join(dest, os.path.basename(inner))
                part = target + ".part"
                # Raw chunked writes: zipfile.extract failed with Errno 14 on /scratch (jobs 23238, 23241).
                with archive.open(inner) as src, open(part, "wb", buffering=0) as dst:
                    while True:
                        chunk = src.read(64 << 20)
                        if not chunk:
                            break
                        view = memoryview(chunk)
                        while len(view):
                            written = dst.write(view)
                            view = view[written:]
                os.replace(part, target)
                paths[inner] = target
    return paths


# Where each (dataset, archive) image lives. PAD-UFES-20 is handled by PAD_PARTS below.
ARCHIVE_SOURCES = {
    ("isic2019", "train"): ("isic2019.tar", "isic2019/ISIC_2019_Training_Input.zip"),
    ("milk10k", "train"): ("milk10k.tar", "milk10k/MILK10k_Training_Input.zip"),
    ("milk10k", "test"): ("milk10k.tar", "milk10k/MILK10k_Test_Input.zip"),
}
PAD_ARCHIVE = "padufes20/zr7vgbcyr2-1.zip"  # member of padufes20.tar
PAD_PARTS = ("images/imgs_part_1.zip", "images/imgs_part_2.zip", "images/imgs_part_3.zip")


def read_member_bytes(tars_root: Path, table: pd.DataFrame, idxs: list[int], tmp: str) -> dict[int, bytes]:
    """Bytes of the images at row positions `idxs` of the hash table (cluster only). Raises if any is missing."""
    by_source: dict[tuple[str, str], list[int]] = {}
    for i in idxs:
        by_source.setdefault((table["dataset"].iat[i], table["archive"].iat[i]), []).append(i)
    out: dict[int, bytes] = {}
    for key, members in by_source.items():
        if key in ARCHIVE_SOURCES:
            tar_name, outer = ARCHIVE_SOURCES[key]
            with tarfile.open(tars_root / tar_name, "r:") as tar:
                with zipfile.ZipFile(tar.extractfile(outer)) as archive:
                    for i in members:
                        out[i] = archive.read(table["member"].iat[i])
    pad = by_source.get(("padufes20", "all"), [])
    if pad:
        parts = materialise(tars_root / "padufes20.tar", PAD_ARCHIVE, list(PAD_PARTS), tmp)
        for part in PAD_PARTS:
            with zipfile.ZipFile(parts[part]) as archive:
                names = set(archive.namelist())
                for i in pad:
                    member = table["member"].iat[i]
                    if i not in out and member in names:
                        out[i] = archive.read(member)
    missing = [i for i in idxs if i not in out]
    if missing:
        raise ValueError(f"read_member_bytes: {len(missing)} images not found in their archive")
    return out


def write_hash_table(table: pd.DataFrame, path: str | Path) -> str:
    """Write the hash table as CSV (no index, LF line ends). Returns the sha256 of the file."""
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


# ---- cluster command line -------------------------------------------------------------------

EXPECTED_IMAGES = {
    ("isic2019", "train"): 25331,
    ("milk10k", "train"): 10480,
    ("milk10k", "test"): 958,
    ("padufes20", "all"): 2298,
}


def archive_specs(tars_root: Path, tmp: str) -> list[dict[str, Any]]:
    """The four image archives (PAD nested parts are copied to `tmp` first)."""
    isic_tar = str(tars_root / "isic2019.tar")
    milk_tar = str(tars_root / "milk10k.tar")
    pad_tar = str(tars_root / "padufes20.tar")
    parts = materialise(pad_tar, PAD_ARCHIVE, list(PAD_PARTS), tmp)
    specs: list[dict[str, Any]] = [
        {"dataset": "isic2019", "archive": "train", "id_rule": "isic",
         "source": {"tar": isic_tar, "outer": "isic2019/ISIC_2019_Training_Input.zip"}},
        {"dataset": "milk10k", "archive": "train", "id_rule": "stem",
         "source": {"tar": milk_tar, "outer": "milk10k/MILK10k_Training_Input.zip"}},
        {"dataset": "milk10k", "archive": "test", "id_rule": "stem",
         "source": {"tar": milk_tar, "outer": "milk10k/MILK10k_Test_Input.zip"}},
    ]
    for part in PAD_PARTS:
        specs.append({"dataset": "padufes20", "archive": "all", "id_rule": "basename",
                      "source": {"zip": parts[part]}})
    return specs


def cmd_hash(tars_root: str, out: str, workers: int, tmp_root: str) -> int:
    tmp = tempfile.mkdtemp(prefix="task9-pad-", dir=tmp_root)
    try:
        table = hash_tars(archive_specs(Path(tars_root), tmp), workers)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    counts = table.groupby(["dataset", "archive"]).size().to_dict()
    for key, expected in EXPECTED_IMAGES.items():
        got = int(counts.get(key, 0))
        if got != expected:
            raise SystemExit(f"hash: {key} has {got} images, expected {expected}")
    digest = write_hash_table(table, out)
    for key, value in sorted(counts.items()):
        print(f"COUNT {key[0]} {key[1]} {value}")
    print(f"HASH_TABLE {out} rows={len(table)} sha256={digest}")
    return 0


def cmd_verify(tars_root: str, hashes: str, raw_root: str, out: str, tmp_root: str) -> int:
    """Compute SSIM evidence for every pHash match (distance <= HAMMING_THRESHOLD) and write it to `out`."""
    import json

    from triage.data.splits import load_all

    table = read_hash_table(hashes)
    if table.duplicated(["dataset", "image_id"]).any():
        raise SystemExit("verify: (dataset, image_id) is not unique in the hash table")
    pairs = near_pairs(_as_u64(table["phash"]), HAMMING_THRESHOLD)
    needed = sorted(set(pairs[:, 0].tolist()) | set(pairs[:, 1].tolist()))
    tmp = tempfile.mkdtemp(prefix="task9-verify-", dir=tmp_root)
    try:
        data = read_member_bytes(Path(tars_root), table, needed, tmp)
        rows = []
        for i, j in pairs:
            verdict = verify_pair(data[int(i)], data[int(j)])
            if verdict["hamming"] != hamming(int(table["phash"].iat[i]), int(table["phash"].iat[j])):
                raise SystemExit("verify: decoded hamming disagrees with the hash table")
            rows.append({
                "dataset_a": table["dataset"].iat[i], "image_id_a": table["image_id"].iat[i],
                "dataset_b": table["dataset"].iat[j], "image_id_b": table["image_id"].iat[j],
                **verdict,
            })
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    evidence = pd.DataFrame(rows, columns=list(EVIDENCE_COLUMNS))
    digest = write_evidence(evidence, out)
    # Summary for the build report: the measured sweep, on cross-lesion pairs only.
    labelled = load_all(Path(raw_root), Path(hashes))
    lesion = {(d, i): les for d, i, les in zip(labelled["dataset"], labelled["image_id"],
                                              labelled["lesion_id"], strict=True)}

    def same_lesion(x: Any, y: Any) -> bool:  # as in the measurement: a missing ID is never the same lesion
        return isinstance(x, str) and isinstance(y, str) and x == y

    cross = [r for r in rows if not same_lesion(lesion.get((r["dataset_a"], r["image_id_a"])),
                                                lesion.get((r["dataset_b"], r["image_id_b"])))]
    cross_ssim = np.asarray([r["ssim"] for r in cross], dtype=float)
    summary = {
        "pairs": len(rows), "pairs_by_hamming": {str(k): int(v) for k, v in
                                                 pd.Series([r["hamming"] for r in rows]).value_counts().sort_index().items()},
        "cross_lesion_pairs": len(cross),
        "cross_lesion_pass": {str(t): int((cross_ssim >= t).sum()) for t in (0.90, 0.93, 0.95, SSIM_THRESHOLD, 0.9619)},
        "cross_lesion_ssim_median": float(np.median(cross_ssim)) if len(cross) else None,
        "cross_lesion_ssim_p95": float(np.quantile(cross_ssim, 0.95)) if len(cross) else None,
        "evidence_sha256": digest,
    }
    print(json.dumps(summary, sort_keys=True))
    print(f"EVIDENCE {out} rows={len(rows)} sha256={digest}")
    return 0


def cmd_evidence(tars_root: str, hashes: str, raw_root: str, out: str, sample: int, tmp_root: str) -> int:
    import json

    table = read_hash_table(hashes)
    isic = table[(table["dataset"] == "isic2019")]
    pad = table[table["dataset"] == "padufes20"]
    milk_meta = pd.read_csv(Path(raw_root) / "milk10k" / "MILK10k_Training_Metadata.csv", dtype=str)
    clinical_ids = set(milk_meta.loc[milk_meta["image_type"] == "clinical: close-up", "isic_id"])
    milk = table[(table["dataset"] == "milk10k") & (table["archive"] == "train")]
    milk_clinical = milk[milk["image_id"].isin(clinical_ids)]
    report: dict[str, Any] = {}
    isic_h = _as_u64(isic["phash"])
    report["within_isic_histogram"] = distance_histogram(isic_h).tolist()
    report["isic_vs_padufes_histogram"] = distance_histogram(isic_h, _as_u64(pad["phash"])).tolist()
    report["isic_vs_milk_clinical_histogram"] = distance_histogram(
        isic_h, _as_u64(milk_clinical["phash"])).tolist()
    all_h = _as_u64(table["phash"])
    pairs = near_pairs(all_h, HAMMING_THRESHOLD)
    labels = components(len(table), pairs)
    sizes = pd.Series(labels).value_counts()
    report["hash_only_components_at_threshold"] = {
        "threshold": HAMMING_THRESHOLD,
        "largest": int(sizes.max()),
        "size_histogram": {int(k): int(v) for k, v in sizes.value_counts().sort_index().items()},
    }
    report["recall_resaves"] = _resave_recall(Path(tars_root), table, sample, tmp_root)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report)[:4000])
    return 0


def _resave_recall(tars_root: Path, table: pd.DataFrame, sample: int, tmp_root: str) -> dict[str, Any]:
    """Resave `sample` ISIC originals as half-size JPEGs (q60) and as quarter-size JPEGs (q30); report distances."""
    rng = np.random.default_rng(0)
    isic = table[table["dataset"] == "isic2019"].reset_index(drop=True)
    picks = rng.choice(len(isic), size=min(sample, len(isic)), replace=False)
    result: dict[str, Any] = {}
    variants = {"half_q60": (0.5, 60), "quarter_q30": (0.25, 30)}
    dists: dict[str, list[int]] = {k: [] for k in variants}
    with tarfile.open(tars_root / "isic2019.tar", "r:") as tar:
        with zipfile.ZipFile(tar.extractfile("isic2019/ISIC_2019_Training_Input.zip")) as archive:
            for p in picks:
                row = isic.iloc[int(p)]
                data = archive.read(row["member"])
                original = Image.open(io.BytesIO(data)).convert("RGB")
                for name, (scale, quality) in variants.items():
                    small = original.resize(
                        (max(1, int(original.width * scale)), max(1, int(original.height * scale))),
                        Image.Resampling.LANCZOS,
                    )
                    buf = io.BytesIO()
                    small.save(buf, format="JPEG", quality=quality)
                    dists[name].append(hamming(phash_bytes(buf.getvalue()), int(row["phash"])))
    for name, values in dists.items():
        arr = np.asarray(values)
        result[name] = {"n": int(len(arr)), "max": int(arr.max()), "mean": float(arr.mean()),
                        "fraction_within_threshold": float((arr <= HAMMING_THRESHOLD).mean()),
                        "histogram": np.bincount(arr, minlength=HIST_BINS)[:HIST_BINS].tolist()}
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="triage.data.dedupe")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_hash = sub.add_parser("hash")
    p_hash.add_argument("--tars-root", required=True)
    p_hash.add_argument("--out", required=True)
    p_hash.add_argument("--workers", type=int, default=12)
    p_hash.add_argument("--tmp", required=True)
    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--tars-root", required=True)
    p_ver.add_argument("--hashes", required=True)
    p_ver.add_argument("--raw-root", required=True)
    p_ver.add_argument("--out", required=True)
    p_ver.add_argument("--tmp", required=True)
    p_ev = sub.add_parser("evidence")
    p_ev.add_argument("--tars-root", required=True)
    p_ev.add_argument("--hashes", required=True)
    p_ev.add_argument("--raw-root", required=True)
    p_ev.add_argument("--out", required=True)
    p_ev.add_argument("--sample", type=int, default=500)
    p_ev.add_argument("--tmp", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "hash":
        return cmd_hash(args.tars_root, args.out, args.workers, args.tmp)
    if args.cmd == "verify":
        return cmd_verify(args.tars_root, args.hashes, args.raw_root, args.out, args.tmp)
    return cmd_evidence(args.tars_root, args.hashes, args.raw_root, args.out, args.sample, args.tmp)


if __name__ == "__main__":
    raise SystemExit(main())
