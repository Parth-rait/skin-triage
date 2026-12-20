from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from check_tracked import check  # noqa: E402

MB = 1024 * 1024
PNG_HEADER = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
JPEG_HEADER = b"\xff\xd8\xff\xe0" + b"\x00" * 12
ZIP_HEADER = b"PK\x03\x04" + b"\x00" * 12
DICOM_PREAMBLE = b"\x00" * 128 + b"DICM" + b"\x00" * 8


def _write(root: Path, rel: str, data: bytes) -> str:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return rel


# Allowed: paper figures and the two named brief PDFs, plus the named data-card and checksum files.
@pytest.mark.parametrize(
    "path",
    [
        "src/triage/config.py",
        "configs/study.yaml",
        "reports/figures/f5.png",
        "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf",
        "docs/spec/Project_Brief_Skin_Cancer_Triage_v1_superseded.pdf",
        "registry/checksums/ddi.sha256",
        "registry/data_cards/midas.md",
    ],
)
def test_allowed_paths_pass(path):
    assert check([path], REPO_ROOT) == []


# Every reviewer bypass must fail.
@pytest.mark.parametrize(
    "path",
    [
        "docs/ddi_lesion.png",
        "reports/figures/ddi/fig.png",
        "Registry/ddi/rows.csv",
        "REGISTRY/ddi/rows.csv",
        "registry/lesion.svs",
        "x.nii.gz",
        "x.h5",
        "x.heic",
        "x.jp2",
        "x.jfif",
        "img.png ",
        "registry/checksums/ddi_rows.csv",
    ],
)
def test_bypass_paths_fail(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize("path", ["a/b.JPG", "a/b.TIFF", "img.dcm", "a/b.jpe", "a/b.nrrd"])
def test_image_extensions_fail_in_any_case(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize("path", ["data/x.zip", "a.tgz", "a.pt", "a.pickle", "a.joblib", "a.parquet"])
def test_banned_formats_fail(path):
    assert check([path], REPO_ROOT) != []


def test_ddi_archive_over_5mb_fails(tmp_path):
    rel = _write(tmp_path, "docs/spec/ddi_archive.tar.gz", b"0" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_large_file_fails(tmp_path):
    rel = _write(tmp_path, "big.bin", b"0" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_file_under_5mb_passes(tmp_path):
    rel = _write(tmp_path, "small.bin", b"0" * (4 * MB))
    assert check([rel], tmp_path) == []


def test_named_brief_pdf_over_5mb_passes(tmp_path):
    rel = _write(tmp_path, "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf", b"%PDF-1.7" + b"0" * (6 * MB))
    assert check([rel], tmp_path) == []


def test_other_spec_pdf_over_5mb_fails(tmp_path):
    rel = _write(tmp_path, "docs/spec/other_brief.pdf", b"%PDF-1.7" + b"0" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_png_saved_as_txt_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "notes.txt", PNG_HEADER)
    assert check([rel], tmp_path) != []


def test_jpeg_with_unknown_extension_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "scan.dat", JPEG_HEADER)
    assert check([rel], tmp_path) != []


def test_dicom_preamble_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "slice.bin", DICOM_PREAMBLE)
    assert check([rel], tmp_path) != []


def test_zip_content_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "notes.txt", ZIP_HEADER)
    assert check([rel], tmp_path) != []


def test_png_in_reports_figures_is_allowed_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "reports/figures/f5.png", PNG_HEADER)
    assert check([rel], tmp_path) == []


def test_pdf_content_is_allowed(tmp_path):
    rel = _write(tmp_path, "docs/spec/note.pdf", b"%PDF-1.7 hello")
    assert check([rel], tmp_path) == []


def test_current_repository_has_zero_violations():
    listing = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    paths = [p for p in listing.split("\0") if p]
    assert paths, "git ls-files returned nothing"
    assert check(paths, REPO_ROOT) == []
