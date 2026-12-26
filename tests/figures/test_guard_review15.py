"""Review-15 ruling 9: the figure guard's tag check uses the light registration record (no file hashing).

Throwaway repositories only. Never a tag in this repository.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from triage.figures import guard


def _git(cwd: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    out = subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "-c",
                          "commit.gpgsign=false", *args], cwd=cwd, env=env, capture_output=True, text=True,
                         check=True)
    return out.stdout.strip()


def _repo(tmp_path: Path, prereg: str, annotated: bool) -> Path:
    repo = tmp_path / "repo"
    (repo / "registry").mkdir(parents=True)
    _git(repo.parent, "init", "-q", str(repo)) if False else _git(repo, "init", "-q")
    (repo / "registry" / "prereg.md").write_text(prereg, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "x")
    head = _git(repo, "rev-parse", "HEAD")
    if annotated:
        _git(repo, "tag", "-a", "prereg-v1", "-m", "x", head)
    else:
        _git(repo, "tag", "prereg-v1", head)
    return repo


def test_guard_refuses_a_lightweight_tag(tmp_path):
    repo = _repo(tmp_path, "# Pre-registration\n", annotated=False)
    assert guard.tag_present(repo) is False


def test_guard_refuses_a_draft_even_with_an_annotated_tag(tmp_path):
    repo = _repo(tmp_path, "# Pre-registration: DRAFT\n", annotated=True)
    assert guard.tag_present(repo) is False
