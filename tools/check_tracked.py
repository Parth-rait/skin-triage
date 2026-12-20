#!/usr/bin/env python3
"""Fail if git tracks anything that must never be in the repository (plan 6.1, 5.2).

Checks, on the output of `git ls-files`:
- image files (except under reports/figures/ and docs/)
- files larger than 5 MB (except under docs/spec/)
- anything under registry/ whose path contains "ddi" or "midas"
  (except registry/data_cards/ and registry/checksums/)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".dcm")
IMAGE_EXEMPT_PREFIXES = ("reports/figures/", "docs/")
MAX_BYTES = 5 * 1024 * 1024
SIZE_EXEMPT_PREFIXES = ("docs/spec/",)
REGISTRY_PREFIX = "registry/"
REGISTRY_EXEMPT_PREFIXES = ("registry/data_cards/", "registry/checksums/")
BANNED_IN_REGISTRY = ("ddi", "midas")


def check(paths: list[str], root: Path) -> list[str]:
    """Return one message per violation. Paths are relative to root; missing files skip the size check."""
    violations: list[str] = []
    for raw in paths:
        path = raw.replace("\\", "/")
        lower = path.lower()

        if lower.endswith(IMAGE_EXTENSIONS) and not path.startswith(IMAGE_EXEMPT_PREFIXES):
            violations.append(f"{path}: image file tracked by git")

        if not path.startswith(SIZE_EXEMPT_PREFIXES):
            full = root / path
            if full.is_file() and full.stat().st_size > MAX_BYTES:
                violations.append(f"{path}: larger than 5 MB")

        if path.startswith(REGISTRY_PREFIX) and not path.startswith(REGISTRY_EXEMPT_PREFIXES):
            if any(word in lower for word in BANNED_IN_REGISTRY):
                violations.append(f"{path}: DDI/MIDAS-derived name under registry/")
    return violations


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True
    )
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
