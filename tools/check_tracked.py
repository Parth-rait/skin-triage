#!/usr/bin/env python3
"""Fail if git tracks anything that must never be in the repository (plan 6.1, 5.2).

Rules, applied to each path from `git ls-files` (paths are stripped and compared in lower case):
- image and medical-image extensions fail, except files under reports/figures/ whose path
  contains neither "ddi" nor "midas"
- banned data and archive extensions fail everywhere
- existing files are sniffed by magic bytes: JPEG, PNG, GIF, TIFF, WEBP, DICOM fail
  (same figure exemption); ZIP and GZIP content fails everywhere; PDFs are allowed
- existing files larger than 5 MB fail, except the two named brief PDFs in docs/spec/
- under registry/, a path containing "ddi" or "midas" fails, except files under
  registry/data_cards/ or registry/checksums/ with extension .md, .sha256, .txt or .yaml
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

IMAGE_EXTENSIONS = (
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp",
    ".heic", ".heif", ".jp2", ".j2k", ".dcm", ".dicom", ".svs", ".ndpi", ".nii", ".nii.gz",
    ".mha", ".nrrd",
)
BANNED_EXTENSIONS = (
    ".zip", ".tar", ".tar.gz", ".tgz", ".gz", ".7z", ".rar", ".parquet", ".feather", ".h5",
    ".hdf5", ".npy", ".npz", ".pt", ".pth", ".ckpt", ".safetensors", ".pkl", ".pickle", ".joblib",
)
FIGURE_PREFIX = "reports/figures/"
BANNED_WORDS = ("ddi", "midas")
SIZE_LIMIT_BYTES = 5 * 1024 * 1024
SIZE_EXEMPT_PATHS = frozenset({
    "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf",
    "docs/spec/Project_Brief_Skin_Cancer_Triage_v1_superseded.pdf",
})
REGISTRY_PREFIX = "registry/"
REGISTRY_EXEMPT_PREFIXES = ("registry/data_cards/", "registry/checksums/")
REGISTRY_EXEMPT_EXTENSIONS = (".md", ".sha256", ".txt", ".yaml")
HEAD_BYTES = 132  # DICOM marker sits at offset 128


def _figure_exempt(norm: str) -> bool:
    return norm.startswith(FIGURE_PREFIX) and not any(word in norm for word in BANNED_WORDS)


def _sniff(path: Path) -> str | None:
    """Return the name of a known image, archive or DICOM format, judged by its first bytes."""
    with path.open("rb") as handle:
        head = handle.read(HEAD_BYTES)
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if head.startswith(b"\x89PNG"):
        return "PNG"
    if head.startswith(b"GIF8"):
        return "GIF"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    if head[0:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    if head.startswith(b"PK\x03\x04"):
        return "ZIP"
    if head.startswith(b"\x1f\x8b"):
        return "GZIP"
    if head[128:132] == b"DICM":
        return "DICOM"
    return None


def check(paths: list[str], root: Path) -> list[str]:
    """Return one message per violation. Paths are relative to root; missing files skip disk checks."""
    violations: list[str] = []
    for raw in paths:
        original = raw.strip().replace("\\", "/")
        if not original:
            continue
        norm = original.lower()
        figure_ok = _figure_exempt(norm)

        if norm.endswith(IMAGE_EXTENSIONS) and not figure_ok:
            violations.append(f"{original}: image file")
        if norm.endswith(BANNED_EXTENSIONS):
            violations.append(f"{original}: banned data or archive format")

        full = root / original
        if full.is_file():
            if original not in SIZE_EXEMPT_PATHS and full.stat().st_size > SIZE_LIMIT_BYTES:
                violations.append(f"{original}: larger than 5 MB")
            kind = _sniff(full)
            if kind in ("ZIP", "GZIP"):
                violations.append(f"{original}: {kind} content")
            elif kind is not None and not figure_ok:
                violations.append(f"{original}: {kind} image content")

        if norm.startswith(REGISTRY_PREFIX) and any(word in norm for word in BANNED_WORDS):
            exempt = norm.startswith(REGISTRY_EXEMPT_PREFIXES) and norm.endswith(
                REGISTRY_EXEMPT_EXTENSIONS
            )
            if not exempt:
                violations.append(f"{original}: DDI or MIDAS name under registry/")
    return violations


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"check_tracked: git ls-files failed: {proc.stderr.strip()}", file=sys.stderr)
        return 1
    paths = [p for p in proc.stdout.split("\0") if p]
    violations = check(paths, root)
    for line in violations:
        print(f"VIOLATION {line}", file=sys.stderr)
    if violations:
        return 1
    print(f"check_tracked: {len(paths)} tracked files, no violations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
