#!/usr/bin/env python3
"""Allowlist check for tracked files (plan 6.1, 5.2). Fails on anything not explicitly allowed.

Each path is the raw name from `git ls-files -z` (no stripping, no case folding for file access).

1. Reject any path with whitespace, a backslash or a control character. Not normalised away.
2. Allowed types (final suffix, case-insensitive): TEXT_SUFFIXES and .pdf; the basenames in
   ALLOWED_BASENAMES; and .png only under reports/figures/ with no "ddi" or "midas" in the path.
   Anything else fails with "file type not allowed".
3. Content: text types must have no NUL byte and must decode as UTF-8. PDFs must start with
   "%PDF-". PNGs must start with the PNG signature. Known image, archive and DICOM magic bytes
   are a second layer and fail unless the file is an exempt figure.
4. Existing regular files larger than 5 MB fail, except the two named brief PDFs.
5. Under registry/, a path containing "ddi" or "midas" fails unless it is under
   registry/data_cards/ or registry/checksums/ and ends in .md or .sha256.
6. Any tracked symlink fails.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unicodedata
from pathlib import Path, PurePosixPath

TEXT_SUFFIXES = (
    ".py", ".md", ".yaml", ".yml", ".toml", ".txt", ".csv", ".json", ".cfg", ".ini",
    ".sh", ".tex", ".bib", ".sha256",
)
ALLOWED_BASENAMES = frozenset({"makefile", "license", ".gitignore", ".gitkeep"})
FIGURE_PREFIX = "reports/figures/"
BANNED_WORDS = ("ddi", "midas")
SIZE_LIMIT_BYTES = 5 * 1024 * 1024
SIZE_EXEMPT_PATHS = frozenset({
    "docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf",
    "docs/spec/Project_Brief_Skin_Cancer_Triage_v1_superseded.pdf",
})
REGISTRY_PREFIX = "registry/"
REGISTRY_EXEMPT_PREFIXES = ("registry/data_cards/", "registry/checksums/")
REGISTRY_EXEMPT_SUFFIXES = (".md", ".sha256")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PDF_PREFIXES = ("docs/spec/", "reports/figures/", "reports/paper/")
BASE64_RUN = re.compile(r"[A-Za-z0-9+/=]{2000,}")
HEAD_BYTES = 132  # DICOM marker sits at offset 128


def _has_forbidden_char(raw: str) -> bool:
    return any(
        ch.isspace() or ch == "\\" or ord(ch) > 127 or unicodedata.category(ch) == "Cc"
        for ch in raw
    )


def _figure_exempt(lower: str) -> bool:
    return lower.startswith(FIGURE_PREFIX) and not any(word in lower for word in BANNED_WORDS)


def _sniff(data: bytes) -> str | None:
    """Name a known image, archive or DICOM format from its leading bytes."""
    head = data[:HEAD_BYTES]
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if head.startswith(PNG_SIGNATURE):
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


def _allowed_type(raw: str, lower: str) -> bool:
    basename = PurePosixPath(lower).name
    if basename in ALLOWED_BASENAMES:
        return True
    if basename.endswith(".png"):
        return _figure_exempt(lower)
    if basename.endswith(".pdf"):
        return lower.startswith(PDF_PREFIXES) and not any(word in lower for word in BANNED_WORDS)
    return basename.endswith(TEXT_SUFFIXES)


def _content_problems(raw: str, lower: str, data: bytes) -> list[str]:
    basename = PurePosixPath(lower).name
    if basename.endswith(".pdf"):
        return [] if data.startswith(b"%PDF-") else ["PDF without %PDF- header"]
    if basename.endswith(".png"):
        return [] if data.startswith(PNG_SIGNATURE) else ["PNG without PNG signature"]
    if b"\x00" in data:
        return ["binary content (NUL byte) in text type"]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["text type is not valid UTF-8"]
    if BASE64_RUN.search(text):
        return ["long base64 run (2000 or more characters)"]
    return []


def check(paths: list[str], root: Path) -> list[str]:
    """Return one message per violation. Paths are raw names relative to root."""
    violations: list[str] = []
    for raw in paths:
        if raw == "":
            continue
        if _has_forbidden_char(raw):
            violations.append(f"{raw!r}: whitespace, backslash or control character in path")
            continue

        lower = raw.lower()
        full = root / raw

        if full.is_symlink():
            violations.append(f"{raw}: symlink")
            continue

        if not _allowed_type(raw, lower):
            violations.append(f"{raw}: file type not allowed")

        if lower.startswith(REGISTRY_PREFIX) and any(word in lower for word in BANNED_WORDS):
            exempt = lower.startswith(REGISTRY_EXEMPT_PREFIXES) and lower.endswith(
                REGISTRY_EXEMPT_SUFFIXES
            )
            if not exempt:
                violations.append(f"{raw}: DDI or MIDAS name under registry/")

        if not full.is_file():
            continue

        if raw not in SIZE_EXEMPT_PATHS and full.stat().st_size > SIZE_LIMIT_BYTES:
            violations.append(f"{raw}: larger than 5 MB")
            continue

        data = full.read_bytes()
        for problem in _content_problems(raw, lower, data):
            violations.append(f"{raw}: {problem}")

        kind = _sniff(data)
        if kind in ("ZIP", "GZIP"):
            violations.append(f"{raw}: {kind} content")
        elif kind is not None and not _figure_exempt(lower):
            violations.append(f"{raw}: {kind} image content")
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
