from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from check_tracked import check  # noqa: E402

MB = 1024 * 1024


@pytest.mark.parametrize(
    "path",
    ["src/triage/config.py", "configs/study.yaml", "README.md", "registry/decisions/x.md"],
)
def test_ordinary_files_pass(path):
    assert check([path], REPO_ROOT) == []


@pytest.mark.parametrize(
    "path",
    [
        "data/scan.jpg",
        "images/lesion.PNG",
        "a/b.tif",
        "a/b.TIFF",
        "img.bmp",
        "img.gif",
        "img.webp",
        "scan.dcm",
        "a/b.jpeg",
    ],
)
def test_images_are_flagged(path):
    assert len(check([path], REPO_ROOT)) == 1


@pytest.mark.parametrize("path", ["reports/figures/fig1.png", "docs/spec/diagram.png"])
def test_paper_figures_and_docs_are_allowed(path):
    assert check([path], REPO_ROOT) == []


def test_file_over_5mb_is_flagged(tmp_path):
    (tmp_path / "big.bin").write_bytes(b"0" * (6 * MB))
    assert len(check(["big.bin"], tmp_path)) == 1


def test_file_under_5mb_is_allowed(tmp_path):
    (tmp_path / "small.bin").write_bytes(b"0" * (4 * MB))
    assert check(["small.bin"], tmp_path) == []


def test_large_spec_document_is_allowed(tmp_path):
    spec = tmp_path / "docs" / "spec"
    spec.mkdir(parents=True)
    (spec / "brief.pdf").write_bytes(b"0" * (6 * MB))
    assert check(["docs/spec/brief.pdf"], tmp_path) == []


@pytest.mark.parametrize(
    "path",
    [
        "registry/ddi/rows.csv",
        "registry/midas_terms.txt",
        "registry/splits/DDI_test.csv",
        "registry/MIDAS/x.json",
    ],
)
def test_ddi_and_midas_under_registry_are_flagged(path):
    assert len(check([path], REPO_ROOT)) == 1


@pytest.mark.parametrize(
    "path",
    ["registry/data_cards/ddi.md", "registry/checksums/midas.sha256"],
)
def test_data_cards_and_checksums_are_allowed(path):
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
