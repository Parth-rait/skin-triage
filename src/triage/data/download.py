"""Task 7 stub: signatures only. Implemented in the next commit."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, Sequence


class DownloadError(Exception):
    """Base error for raw staging and tar building."""


class ChecksumError(DownloadError):
    """A file or tar does not match its recorded sha256 (or no record exists)."""


class RawMissingError(DownloadError):
    """Raw archives are not staged and no downloader was given."""


class LicenceError(DownloadError):
    """A per-image licence or attribution is missing or not in the allowed set."""


class AccessPendingError(DownloadError):
    """The dataset needs a person to obtain access. No tar can be built."""


class DatasetsConfig:
    @classmethod
    def model_validate(cls, data):
        raise NotImplementedError("Task 7: DatasetsConfig not implemented yet")


def load_datasets(path: str | Path | None = None) -> DatasetsConfig:
    raise NotImplementedError("Task 7: load_datasets not implemented yet")


def sha256_file(path: str | Path) -> str:
    raise NotImplementedError("Task 7: sha256_file not implemented yet")


def check_raw(spec, root: Path) -> None:
    raise NotImplementedError("Task 7: check_raw not implemented yet")


def build_tar(spec, root: Path, out: Path) -> str:
    raise NotImplementedError("Task 7: build_tar not implemented yet")


def api_metadata_rows(records: Iterable[dict], collection_id: int, allowed: Sequence[str]) -> list[dict]:
    raise NotImplementedError("Task 7: api_metadata_rows not implemented yet")


def fetch(
    name: str,
    dest: str | Path,
    *,
    raw_root: str | Path | None = None,
    downloader: Callable | None = None,
    config=None,
    checksum_dir: str | Path | None = None,
    record: bool = False,
) -> Path:
    raise NotImplementedError("Task 7: fetch not implemented yet")


def verify(name: str, path: str | Path, *, checksum_dir: str | Path | None = None) -> None:
    raise NotImplementedError("Task 7: verify not implemented yet")


def recorded_sha256(name: str, checksum_dir: str | Path | None = None) -> str | None:
    raise NotImplementedError("Task 7: recorded_sha256 not implemented yet")


def record_sha256(name: str, sha256: str, checksum_dir: str | Path | None = None) -> None:
    raise NotImplementedError("Task 7: record_sha256 not implemented yet")


def default_raw_root() -> Path:
    raise NotImplementedError("Task 7: default_raw_root not implemented yet")
