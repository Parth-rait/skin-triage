from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from check_tracked import check  # noqa: E402

MB = 1024 * 1024
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 12
ZIP_BYTES = b"PK\x03\x04" + b"\x00" * 12
DICOM_BYTES = b"\x00" * 128 + b"DICM" + b"\x00" * 8
BMP_BYTES = b"BM" + b"\x00" * 52
HDF5_BYTES = b"\x89HDF\r\n\x1a\n" + b"\x00" * 16
NIFTI_BYTES = b"\x5c\x01\x00\x00" + b"\x00" * 344
TAR_BYTES = b"a.txt" + b"\x00" * 252 + b"ustar\x0000" + b"\x00" * 100
ZSTD_BYTES = b"\x28\xb5\x2f\xfd" + b"\x00" * 12


def _write(root: Path, rel: str, data: bytes) -> str:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return rel


# Allowed: plain text types, the named brief PDFs, paper figures, the named data-card and checksum files.
@pytest.mark.parametrize(
    "path",
    [
        "src/triage/config.py",
        "configs/study.yaml",
        "configs/study.yml",
        "pyproject.toml",
        "Makefile",
        "LICENSE",
        ".gitignore",
        ".gitkeep",
        "reports/figures/f5.png",
        "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf",
        "docs/spec/Project_Brief_Skin_Cancer_Triage_v1_superseded.pdf",
        "registry/checksums/ddi.sha256",
        "registry/data_cards/midas.md",
        ".claude/agents/task-implementer.md",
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
        "docs/scan.txt ",
        "docs/scan.txt\t",
        "docs\\scan.txt",
        "docs/raw.bin",
        "docs/part1.bin",
        "registry/checksums/ddi_rows.txt",
        "registry/checksums/ddi_rows.yaml",
    ],
)
def test_bypass_paths_fail(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize("path", ["a/b.JPG", "a/b.TIFF", "img.dcm", "a/b.jpe", "a/b.nrrd"])
def test_image_extensions_fail(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize("path", ["data/x.zip", "a.tgz", "a.pt", "a.pickle", "a.joblib", "a.parquet"])
def test_banned_formats_fail(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize(
    "data",
    [BMP_BYTES, HDF5_BYTES, NIFTI_BYTES, TAR_BYTES, ZSTD_BYTES],
    ids=["bmp", "hdf5", "nifti", "tar", "zstd"],
)
def test_binary_renamed_to_txt_fails(tmp_path, data):
    rel = _write(tmp_path, "docs/scan.txt", data)
    assert check([rel], tmp_path) != []


def test_text_with_nul_byte_fails(tmp_path):
    rel = _write(tmp_path, "notes.csv", b"a,b\n1,\x002\n")
    assert check([rel], tmp_path) != []


def test_invalid_utf8_text_fails(tmp_path):
    rel = _write(tmp_path, "notes.md", b"caf\xff\xfe")
    assert check([rel], tmp_path) != []


def test_valid_utf8_text_passes(tmp_path):
    rel = _write(tmp_path, "notes.csv", "name,value\nalpha,1\n".encode("utf-8"))
    assert check([rel], tmp_path) == []


def test_symlink_fails(tmp_path):
    _write(tmp_path, "target.txt", b"hello\n")
    os.symlink(tmp_path / "target.txt", tmp_path / "link.txt")
    assert check(["link.txt"], tmp_path) != []


def test_ddi_archive_over_5mb_fails(tmp_path):
    rel = _write(tmp_path, "docs/spec/ddi_archive.tar.gz", b"0" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_large_text_file_fails(tmp_path):
    rel = _write(tmp_path, "big.txt", b"0" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_text_file_under_5mb_passes(tmp_path):
    rel = _write(tmp_path, "small.txt", b"0\n" * (2 * MB))
    assert check([rel], tmp_path) == []


def test_named_brief_pdf_over_5mb_passes(tmp_path):
    rel = _write(tmp_path, "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf", b"%PDF-1.7" + b"\x00" * (6 * MB))
    assert check([rel], tmp_path) == []


def test_other_spec_pdf_over_5mb_fails(tmp_path):
    rel = _write(tmp_path, "docs/spec/other_brief.pdf", b"%PDF-1.7" + b"\x00" * (6 * MB))
    assert check([rel], tmp_path) != []


def test_pdf_without_pdf_header_fails(tmp_path):
    rel = _write(tmp_path, "docs/spec/fake.pdf", b"hello")
    assert check([rel], tmp_path) != []


def test_pdf_with_header_passes(tmp_path):
    rel = _write(tmp_path, "docs/spec/note.pdf", b"%PDF-1.7 hello")
    assert check([rel], tmp_path) == []


def test_png_saved_as_txt_fails(tmp_path):
    rel = _write(tmp_path, "notes.txt", PNG_BYTES)
    assert check([rel], tmp_path) != []


def test_jpeg_content_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "reports/figures/scan.png", JPEG_BYTES)
    assert check([rel], tmp_path) != []


def test_dicom_preamble_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "reports/figures/slice.png", DICOM_BYTES)
    assert check([rel], tmp_path) != []


def test_zip_content_fails_by_magic_bytes(tmp_path):
    rel = _write(tmp_path, "notes.md", ZIP_BYTES)
    assert check([rel], tmp_path) != []


def test_png_in_reports_figures_passes(tmp_path):
    rel = _write(tmp_path, "reports/figures/f5.png", PNG_BYTES)
    assert check([rel], tmp_path) == []


def test_png_outside_reports_figures_fails(tmp_path):
    rel = _write(tmp_path, "docs/diagram.png", PNG_BYTES)
    assert check([rel], tmp_path) != []


@pytest.mark.parametrize(
    "path",
    [
        "registry/\uff44\uff44\uff49_rows.csv",
        "registry/M\u0130DAS_ids.csv",
        "registry/dd\u200bi_rows.csv",
    ],
)
def test_non_ascii_paths_fail(path):
    assert check([path], REPO_ROOT) != []


def _png_bytes(side: int = 64) -> bytes:
    """A real PNG of random RGB pixels, at least 2 KB."""
    import struct
    import zlib

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + os.urandom(side * 3) for _ in range(side))
    ihdr = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    return (
        PNG_BYTES[:8]
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def test_base64_of_png_in_txt_fails(tmp_path):
    import base64

    png = _png_bytes()
    assert len(png) >= 2048
    rel = _write(tmp_path, "notes.txt", base64.b64encode(png))
    assert check([rel], tmp_path) != []


def test_png_data_uri_in_md_fails(tmp_path):
    import base64

    png = _png_bytes()
    text = "![x](data:image/png;base64," + base64.b64encode(png).decode("ascii") + ")\n"
    rel = _write(tmp_path, "notes.md", text.encode("utf-8"))
    assert check([rel], tmp_path) != []


def test_large_numeric_csv_passes(tmp_path):
    row = ",".join(["0.123456"] * 8) + "\n"
    body = (row * (int(4.9 * MB) // len(row) + 1)).encode("ascii")
    assert len(body) >= int(4.8 * MB) and len(body) <= 5 * MB
    rel = _write(tmp_path, "features.csv", body)
    assert check([rel], tmp_path) == []


@pytest.mark.parametrize("path", ["docs/ddi_figures.pdf", "docs/notes.pdf", "registry/notes.pdf"])
def test_pdf_outside_allowed_places_fails(path):
    assert check([path], REPO_ROOT) != []


@pytest.mark.parametrize(
    "path",
    ["reports/figures/f5.pdf", "reports/paper/main.pdf", "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf"],
)
def test_pdf_in_allowed_places_passes(path):
    assert check([path], REPO_ROOT) == []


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
