"""Raw-data staging for Task 7 (plan.md): one deterministic tar per dataset, with recorded checksums.

fetch() builds <dest>/<name>.tar from raw archives already staged under the raw root (default from
TRIAGE_RAW_ROOT or /scratch/$USER/triage/raw). It does not use the network itself. Network fetches are
the login-node scripts (registry/decisions/2026-12-20-03); a downloader can be injected for them.

The tar is written to <name>.tar.part and renamed only after its sha256 matches the record in
registry/checksums/<name>.tar.sha256. Nothing else is ever promoted.

Diagnosis fields for ISIC 2019 and MILK10k come from the ISIC Archive API pages (collections 65 and 425),
carried as they are. No label is harmonised here (that is Task 8).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Sequence

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from triage.config import REPO_ROOT

DATASETS_PATH = REPO_ROOT / "configs" / "datasets.yaml"
CHECKSUM_DIR = REPO_ROOT / "registry" / "checksums"
RAW_ROOT_ENV = "TRIAGE_RAW_ROOT"
TARS_ROOT_ENV = "TRIAGE_TARS_ROOT"
METADATA_NAME = "isic_archive_metadata.csv"
API_DIAGNOSIS_FIELDS = (
    "diagnosis_1",
    "diagnosis_2",
    "diagnosis_3",
    "diagnosis_4",
    "diagnosis_5",
    "diagnosis_confirm_type",
)
METADATA_COLUMNS = (
    "isic_id",
    "collection_id",
    "lesion_id",
    *API_DIAGNOSIS_FIELDS,
    "copyright_license",
    "attribution",
)
LOGIN_FETCH_HINT = (
    "Run the network fetch on the Plaksha LOGIN node (decision 2026-12-20-03): "
    "`bash slurm/download_raw.sh` and `bash slurm/fetch_padufes20.sh`, then re-run the build job."
)
CHUNK = 1 << 24
_SHA_RE = re.compile(r"[0-9a-f]{64}")

Downloader = Callable[["DatasetSpec", Path], None]


class DownloadError(Exception):
    """Base error for raw staging and tar building."""


class ChecksumError(DownloadError):
    """A file or tar does not match its recorded sha256, or no record exists."""


class RawMissingError(DownloadError):
    """Raw archives are not staged and no downloader was given."""


class LicenceError(DownloadError):
    """A per-image licence or attribution is missing or not in the allowed set."""


class AccessPendingError(DownloadError):
    """The dataset needs a person to obtain access. No tar can be built."""


class UnknownDataset(DownloadError):
    """The dataset name is not in configs/datasets.yaml."""


class ToneScale(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str = Field(min_length=1)
    dark_end: str = Field(min_length=1)


class RawFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    md5: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    size: int | None = Field(default=None, ge=0)
    kind: Literal["file", "api_pages"] = "file"

    @field_validator("path")
    @classmethod
    def _relative_path(cls, value: str) -> str:
        p = Path(value)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError(f"raw path must be relative to the raw root: {value!r}")
        return value


class DatasetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(pattern=r"^[a-z0-9_]+$")
    status: Literal["available", "access_pending"]
    version: str = Field(min_length=1)
    source_urls: tuple[str, ...] = ()
    licence: str = Field(
        min_length=1,
        description="Licence and non-commercial terms as stated by the source. Quoted in the data card.",
    )
    image_licences: tuple[str, ...] = ()
    restricted: bool = Field(
        description=(
            "True when a signed data-use agreement is required before access (DDI, MIDAS). "
            "Non-commercial terms are carried in `licence`, not here."
        ),
    )
    test_only: bool = False
    tone_scale: str | None = None
    api_collection: int | None = None
    api_images_zip: str | None = None
    api_expected_images: int | None = Field(default=None, ge=1)
    raw_files: tuple[RawFile, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "DatasetSpec":
        if self.test_only and not self.restricted:
            raise ValueError(f"{self.name}: test_only requires restricted")
        paths = [r.path for r in self.raw_files]
        if len(set(paths)) != len(paths):
            raise ValueError(f"{self.name}: duplicate raw path")
        if self.status == "available" and not self.raw_files:
            raise ValueError(f"{self.name}: an available dataset needs raw_files")
        if self.status == "access_pending" and self.raw_files:
            raise ValueError(f"{self.name}: an access_pending dataset must not list raw_files")
        pages = [r.path for r in self.raw_files if r.kind == "api_pages"]
        if self.api_collection is None:
            if pages or self.api_images_zip is not None or self.api_expected_images is not None:
                raise ValueError(f"{self.name}: API fields given without api_collection")
        else:
            if self.api_images_zip is None or self.api_expected_images is None:
                raise ValueError(f"{self.name}: api_collection needs api_images_zip and api_expected_images")
            if not self.image_licences:
                raise ValueError(f"{self.name}: api_collection needs image_licences")
            if pages != [f"isic_api/collection_{self.api_collection}"]:
                raise ValueError(f"{self.name}: needs exactly one api_pages entry for collection {self.api_collection}")
            file_paths = {r.path for r in self.raw_files if r.kind == "file"}
            if self.api_images_zip not in file_paths:
                raise ValueError(f"{self.name}: api_images_zip must be a file entry in raw_files")
        return self


class DatasetsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tone_scales: dict[str, ToneScale] = Field(default_factory=dict)
    datasets: dict[str, DatasetSpec]

    @model_validator(mode="before")
    @classmethod
    def _names_from_keys(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("datasets"), dict):
            filled = {}
            for key, body in data["datasets"].items():
                if isinstance(body, dict):
                    if body.get("name", key) != key:
                        raise ValueError(f"dataset key {key!r} does not match name {body['name']!r}")
                    body = {**body, "name": key}
                filled[key] = body
            data = {**data, "datasets": filled}
        return data

    @model_validator(mode="after")
    def _tone_refs(self) -> "DatasetsConfig":
        for spec in self.datasets.values():
            if spec.tone_scale is not None and spec.tone_scale not in self.tone_scales:
                raise ValueError(f"{spec.name}: unknown tone_scale {spec.tone_scale!r}")
        return self

    def dataset(self, name: str) -> DatasetSpec:
        if name not in self.datasets:
            raise UnknownDataset(f"unknown dataset {name!r}; configured: {sorted(self.datasets)}")
        return self.datasets[name]


def load_datasets(path: str | Path | None = None) -> DatasetsConfig:
    """Read and validate configs/datasets.yaml. Invalid values raise pydantic.ValidationError."""
    target = Path(path) if path is not None else DATASETS_PATH
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return DatasetsConfig.model_validate(data)


def default_raw_root() -> Path:
    env = os.environ.get(RAW_ROOT_ENV)
    if env:
        return Path(env)
    user = os.environ.get("USER")
    if not user:
        raise DownloadError(f"set {RAW_ROOT_ENV} to the raw root (USER is not set)")
    return Path("/scratch") / user / "triage" / "raw"


def default_tars_root() -> Path:
    env = os.environ.get(TARS_ROOT_ENV)
    if env:
        return Path(env)
    user = os.environ.get("USER")
    if not user:
        raise DownloadError(f"set {TARS_ROOT_ENV} to the tar root (USER is not set)")
    return Path("/scratch") / user / "triage" / "tars"


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _concat_pages_sha(directory: Path) -> str:
    digest = hashlib.sha256()
    for page in sorted(directory.glob("page_*.json")):
        with open(page, "rb") as fh:
            digest.update(fh.read())
    return digest.hexdigest()


def _raw_present(spec: DatasetSpec, root: Path) -> list[str]:
    """Return the raw paths that are missing. An empty list means everything is staged."""
    missing = []
    for rf in spec.raw_files:
        target = root / rf.path
        if rf.kind == "api_pages":
            if not target.is_dir() or not any(target.glob("page_*.json")):
                missing.append(rf.path)
        elif not target.is_file():
            missing.append(rf.path)
    return missing


def check_raw(spec: DatasetSpec, root: str | Path) -> None:
    """Check every staged raw file against its recorded sha256 (and md5 and size where given)."""
    root = Path(root)
    for rf in spec.raw_files:
        target = root / rf.path
        if rf.kind == "api_pages":
            got = _concat_pages_sha(target)
            if got != rf.sha256:
                raise ChecksumError(f"{rf.path}: concatenated pages sha256 {got} != recorded {rf.sha256}")
            continue
        if rf.size is not None and target.stat().st_size != rf.size:
            raise ChecksumError(f"{rf.path}: size {target.stat().st_size} != recorded {rf.size}")
        got = sha256_file(target)
        if got != rf.sha256:
            raise ChecksumError(f"{rf.path}: sha256 {got} != recorded {rf.sha256}")
        if rf.md5 is not None and _md5_file(target) != rf.md5:
            raise ChecksumError(f"{rf.path}: md5 does not match the recorded {rf.md5}")


def _cell(value: Any) -> str:
    return "" if value is None else str(value)


def api_metadata_rows(records: Iterable[dict], collection_id: int, allowed: Sequence[str]) -> list[dict]:
    """One row per ISIC Archive image. Diagnosis fields are carried as they are (no harmonising).

    A missing or unlisted copyright_license, or a missing attribution, raises LicenceError.
    """
    allowed = tuple(allowed)
    rows: list[dict] = []
    seen: set[str] = set()
    for record in records:
        isic_id = record.get("isic_id")
        if not isinstance(isic_id, str) or not isic_id:
            raise DownloadError("an API record has no isic_id")
        if isic_id in seen:
            raise DownloadError(f"duplicate isic_id {isic_id}")
        seen.add(isic_id)
        licence = record.get("copyright_license")
        if licence in (None, ""):
            raise LicenceError(f"{isic_id}: missing copyright_license")
        if licence not in allowed:
            raise LicenceError(f"{isic_id}: copyright_license {licence!r} is not in {list(allowed)}")
        attribution = record.get("attribution")
        if attribution in (None, ""):
            raise LicenceError(f"{isic_id}: missing attribution")
        clinical = (record.get("metadata") or {}).get("clinical") or {}
        row: dict[str, Any] = {
            "isic_id": isic_id,
            "collection_id": collection_id,
            "lesion_id": _cell(clinical.get("lesion_id")),
        }
        for field in API_DIAGNOSIS_FIELDS:
            row[field] = _cell(clinical.get(field))
        row["copyright_license"] = licence
        row["attribution"] = attribution
        rows.append(row)
    rows.sort(key=lambda r: r["isic_id"])
    return rows


def _rows_to_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=METADATA_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def load_api_records(spec: DatasetSpec, root: str | Path) -> list[dict]:
    """Read the staged ISIC API pages (JSON) for the dataset's collection, in page order."""
    root = Path(root)
    pages = sorted((root / f"isic_api/collection_{spec.api_collection}").glob("page_*.json"))
    records: list[dict] = []
    for page in pages:
        try:
            data = json.loads(page.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DownloadError(f"{page}: not valid JSON ({exc})") from exc
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise DownloadError(f"{page}: no results list")
        records.extend(results)
    if len(records) != spec.api_expected_images:
        raise DownloadError(
            f"{spec.name}: {len(records)} API records in {len(pages)} pages, expected {spec.api_expected_images}"
        )
    return records


_DOWNSAMPLED_SUFFIX = "_downsampled"


def image_id_from_member(member: str) -> str:
    """ISIC id of a zip member. A `_downsampled` copy maps to the same id as the original image.

    The ISIC 2019 training zip holds 2,074 images as `ISIC_xxxxxxx_downsampled.jpg`. Their base ids are
    the ids in the challenge ground truth and in collection 65. The copies are 1024x768 where the API
    records 1504x1129 (same aspect ratio); pixel content was not compared.
    """
    stem = Path(member).stem
    if stem.endswith(_DOWNSAMPLED_SUFFIX):
        stem = stem[: -len(_DOWNSAMPLED_SUFFIX)]
    return stem


KNOWN_SIDECAR_NAMES = frozenset({"ATTRIBUTION.txt", "attribution.txt", "LICENSE.txt", "CC-BY-NC.txt"})


def zip_image_ids(path: str | Path) -> set[str]:
    """Image ids in an image zip.

    Allowed members: .jpg images, directory entries, and the known sidecar files in KNOWN_SIDECAR_NAMES.
    A sidecar name is accepted at any depth in the archive (the check uses the base name only).
    Any other member raises DownloadError (nothing is skipped silently). Two members for one id
    (original and copy) also raise.
    """
    ids: list[str] = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith("/"):
                continue
            if name.lower().endswith((".jpg", ".jpeg")):
                ids.append(image_id_from_member(name))
            elif Path(name).name in KNOWN_SIDECAR_NAMES:
                continue
            else:
                raise DownloadError(
                    f"{path}: unexpected member {name!r}; only .jpg images and the known sidecar files are allowed"
                )
    repeated = sorted(i for i, count in Counter(ids).items() if count > 1)
    if repeated:
        raise DownloadError(f"{path}: {len(repeated)} image ids have more than one member, e.g. {repeated[:3]}")
    return set(ids)


def _tar_info(arcname: str, size: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(arcname)
    info.size = size
    info.mtime = 0
    info.mode = 0o644
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.type = tarfile.REGTYPE
    return info


def build_tar(spec: DatasetSpec, root: str | Path, out: str | Path) -> str:
    """Write the deterministic, uncompressed tar to `out` and return its sha256.

    Members are the dataset's file-kind raw files (archives stay zipped) plus, for ISIC API datasets,
    `<name>/isic_archive_metadata.csv`. Entries are sorted, mtime 0, uid/gid 0, GNU format.
    """
    root = Path(root)
    out = Path(out)
    members: list[tuple[str, Any]] = [
        (rf.path, root / rf.path) for rf in spec.raw_files if rf.kind == "file"
    ]
    if spec.api_collection is not None:
        rows = api_metadata_rows(load_api_records(spec, root), spec.api_collection, spec.image_licences)
        zip_ids = zip_image_ids(root / spec.api_images_zip)
        api_ids = {r["isic_id"] for r in rows}
        if api_ids != zip_ids:
            raise DownloadError(
                f"{spec.name}: API ids and zip images differ "
                f"({len(api_ids - zip_ids)} only in API, {len(zip_ids - api_ids)} only in zip)"
            )
        members.append((f"{spec.name}/{METADATA_NAME}", _rows_to_csv(rows)))
    members.sort(key=lambda m: m[0])
    with open(out, "wb") as fh:
        with tarfile.open(fileobj=fh, mode="w", format=tarfile.GNU_FORMAT) as tar:
            for arcname, src in members:
                if isinstance(src, bytes):
                    tar.addfile(_tar_info(arcname, len(src)), io.BytesIO(src))
                else:
                    with open(src, "rb") as data:
                        tar.addfile(_tar_info(arcname, Path(src).stat().st_size), data)
    return sha256_file(out)


def _checksum_path(name: str, checksum_dir: str | Path | None) -> Path:
    base = Path(checksum_dir) if checksum_dir is not None else CHECKSUM_DIR
    return base / f"{name}.tar.sha256"


def recorded_sha256(name: str, checksum_dir: str | Path | None = None) -> str | None:
    path = _checksum_path(name, checksum_dir)
    if not path.exists():
        return None
    tokens = path.read_text(encoding="utf-8").split()
    if not tokens or not _SHA_RE.fullmatch(tokens[0]):
        raise ChecksumError(f"{path}: malformed checksum record")
    return tokens[0]


def record_sha256(name: str, sha256: str, checksum_dir: str | Path | None = None) -> None:
    if not _SHA_RE.fullmatch(sha256):
        raise ValueError(f"not a sha256: {sha256!r}")
    path = _checksum_path(name, checksum_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(f"{sha256}  {name}.tar\n", encoding="utf-8")
    os.replace(tmp, path)


def verify(name: str, path: str | Path, *, checksum_dir: str | Path | None = None) -> None:
    """Raise ChecksumError unless the file's sha256 equals the recorded value for `name`."""
    expected = recorded_sha256(name, checksum_dir)
    if expected is None:
        raise ChecksumError(f"no recorded sha256 for {name} ({_checksum_path(name, checksum_dir)})")
    path = Path(path)
    if not path.is_file():
        raise ChecksumError(f"{path}: not a file")
    got = sha256_file(path)
    if got != expected:
        raise ChecksumError(f"{path}: sha256 {got} does not match the recorded {expected}")


def fetch(
    name: str,
    dest: str | Path,
    *,
    raw_root: str | Path | None = None,
    downloader: Downloader | None = None,
    config: DatasetsConfig | None = None,
    checksum_dir: str | Path | None = None,
    record: bool = False,
) -> Path:
    """Return <dest>/<name>.tar, building it from staged raw files if needed.

    - A tar that already verifies is returned as it is (no rebuild, no download).
    - Missing raw files: the injected downloader is called once; with no downloader, RawMissingError.
    - The build goes to <name>.tar.part. It is renamed to <name>.tar only after the sha256 matches the record.
      With record=True and no record yet, the built sha256 becomes the record (first build only).
    - On any exception the .part file is removed and no <name>.tar is left behind.
    """
    cfg = config if config is not None else load_datasets()
    spec = cfg.dataset(name)
    if spec.status != "available":
        raise AccessPendingError(f"{name}: access pending. No tar can be built until a person obtains access.")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    final = dest / f"{name}.tar"
    if final.exists():
        verify(name, final, checksum_dir=checksum_dir)
        return final

    root = Path(raw_root) if raw_root is not None else default_raw_root()
    missing = _raw_present(spec, root)
    if missing:
        if downloader is None:
            raise RawMissingError(f"{name}: raw files missing under {root}: {missing}. {LOGIN_FETCH_HINT}")
        downloader(spec, root)
        missing = _raw_present(spec, root)
        if missing:
            raise RawMissingError(f"{name}: raw files still missing after download: {missing}")
    check_raw(spec, root)

    part = dest / f"{name}.tar.part"
    try:
        sha = build_tar(spec, root, part)
        recorded = recorded_sha256(name, checksum_dir)
        if recorded is None:
            if not record:
                raise ChecksumError(f"no recorded sha256 for {name}; the first build must use record=True")
            record_sha256(name, sha, checksum_dir)
        elif sha != recorded:
            raise ChecksumError(f"{name}: built sha256 {sha} does not match the recorded {recorded}")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    os.replace(part, final)
    return final


def summarise(spec: DatasetSpec, root: str | Path, tar_path: str | Path) -> dict[str, Any]:
    """Counts for the data card: CSV rows, per-image licences, empty fields, archive image entries."""
    root = Path(root)
    out: dict[str, Any] = {}
    with tarfile.open(tar_path) as tar:
        for member in tar.getmembers():
            key = member.name
            if member.name.endswith(".csv"):
                text = tar.extractfile(member).read().decode("utf-8")
                rows = list(csv.DictReader(io.StringIO(text)))
                out[f"{key}.rows"] = len(rows)
                if member.name.endswith(METADATA_NAME):
                    out["licence_counts"] = dict(sorted(Counter(r["copyright_license"] for r in rows).items()))
                    out["empty_lesion_id"] = sum(1 for r in rows if not r["lesion_id"])
                    out["empty_diagnosis_3"] = sum(1 for r in rows if not r["diagnosis_3"])
                    out["distinct_lesion_id"] = len({r["lesion_id"] for r in rows if r["lesion_id"]})
            elif member.name.endswith(".zip"):
                zip_path = root / member.name
                with zipfile.ZipFile(zip_path) as archive:
                    names = archive.namelist()
                    has_images = any(n.lower().endswith((".jpg", ".jpeg")) for n in names)
                if has_images:
                    # Image zip: same strict rule as the build (unknown members raise).
                    ids = zip_image_ids(zip_path)
                    out[f"{key}.image_ids"] = len(ids)
                    with zipfile.ZipFile(zip_path) as archive:
                        out[f"{key}.downsampled_copies"] = sum(
                            1 for n in archive.namelist() if _DOWNSAMPLED_SUFFIX in Path(n).stem
                        )
                else:
                    # Container zip (PAD-UFES-20): nested image zips and a metadata CSV.
                    with zipfile.ZipFile(zip_path) as archive:
                        out[f"{key}.nested_zips"] = sum(1 for n in names if n.endswith(".zip"))
                        if "metadata.csv" in names:
                            text = archive.read("metadata.csv").decode("utf-8")
                            out[f"{key}:metadata.csv.rows"] = len(list(csv.DictReader(io.StringIO(text))))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.data.download")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-config", help="validate configs/datasets.yaml")
    build = sub.add_parser("build", help="build and verify one dataset tar (run in a Slurm CPU job)")
    build.add_argument("--name", required=True)
    build.add_argument("--dest", default=None)
    build.add_argument("--raw-root", default=None)
    build.add_argument("--checksum-dir", default=None)
    build.add_argument("--record", action="store_true", help="record the sha256 if none is recorded yet")
    args = parser.parse_args(argv)

    try:
        cfg = load_datasets()
        if args.cmd == "check-config":
            print(f"CONFIG_OK datasets={sorted(cfg.datasets)} tone_scales={sorted(cfg.tone_scales)}")
            return 0
        root = Path(args.raw_root) if args.raw_root else default_raw_root()
        dest = Path(args.dest) if args.dest else default_tars_root()
        path = fetch(args.name, dest, raw_root=root, config=cfg,
                     checksum_dir=args.checksum_dir, record=args.record)
        print(f"TAR {path} bytes={path.stat().st_size} sha256={sha256_file(path)}")
        for key, value in summarise(cfg.dataset(args.name), root, path).items():
            print(f"COUNT {args.name} {key}={value}")
        return 0
    except DownloadError as exc:
        print(f"ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
