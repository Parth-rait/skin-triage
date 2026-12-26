"""The single loader (review-15 rulings 1 and 2): `lock.load_registered` is the only way study code reads a registered file.

It requires a passed lock and a clean tree, reads the bytes once, hashes those same bytes and parses them. No path is
handed out. Throwaway repositories only (tests/study/test_lock.py helpers).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_lock import _git, _write, make_study_repo
from triage.study import lock
from triage.study.lock import LockError


def _heads_json(repo_root: Path, data: Path, model: str = "classic"):
    return lock.load_registered("heads", model, repo_root=repo_root, data_root=data)


def test_loader_returns_the_parsed_registered_bytes(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    assert _heads_json(repo, data) == {"head": "classic"}


def test_loader_hands_out_no_path(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    value = _heads_json(repo, data)
    assert not isinstance(value, (str, Path, bytes))


def test_loader_refuses_an_unregistered_file(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    with pytest.raises(LockError, match="not a registered entry"):
        lock.load_registered("heads", "unknown-model", repo_root=repo, data_root=data)


def test_loader_refuses_without_a_passed_lock(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, tag=False, anchor=False)
    with pytest.raises(LockError, match="is missing"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_changed_file_before_parsing(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (data / "heads" / "classic.json").write_text('{"head": "other"}\n', encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_file_changed_after_the_lock_passed(tmp_path):
    """The loader hashes the bytes it reads itself; the lock's earlier check does not cover a later change
    (review-15 ruling 2)."""
    repo, data, _ = make_study_repo(tmp_path)
    assert _heads_json(repo, data) == {"head": "classic"}
    (data / "heads" / "classic.json").write_text('{"head": "changed"}\n', encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_dirty_tree(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    _write(repo / "src" / "triage" / "study" / "scratch.py", "X = 1\n")
    with pytest.raises(LockError, match="uncommitted"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_tracked_change_under_src(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (repo / "src" / "triage" / "scoring" / "heads.py").write_text("HEADS = 2\n", encoding="utf-8")
    with pytest.raises(LockError, match="uncommitted"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_missing_data_root(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    with pytest.raises(LockError, match="data root"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=None)


def test_loader_refuses_an_unknown_suffix(tmp_path):
    with pytest.raises(LockError, match="format"):
        lock._parser_for(".bin")




def test_loader_refuses_a_dirty_requirements_file(tmp_path):
    """env/ is guarded too: a changed requirements file is caught before any package check (Task 15 item 3)."""
    repo, data, _ = make_study_repo(tmp_path)
    (repo / "env" / "requirements-cluster.txt").write_text("# edited\n", encoding="utf-8")
    with pytest.raises(LockError, match="uncommitted"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_refuses_a_symlink_that_leaves_the_root_after_the_lock_passed(tmp_path):
    """Root check in the loader (defence in depth): the same bytes outside the root, reached through a symlink."""
    repo, data, _ = make_study_repo(tmp_path)
    assert _heads_json(repo, data) == {"head": "classic"}
    target = data / "heads" / "classic.json"
    outside = tmp_path / "outside.json"
    outside.write_bytes(target.read_bytes())
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(LockError, match="resolves outside"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


def test_loader_reads_the_registered_file_once_per_call_after_the_lock_is_remembered(tmp_path, monkeypatch):
    """The bytes are read once and hashed from that buffer. The lock is remembered, so the second call opens the file once."""
    repo, data, _ = make_study_repo(tmp_path)
    assert _heads_json(repo, data) == {"head": "classic"}
    opened = []
    real_open = Path.open

    def counting_open(self, *args, **kwargs):
        if self.name == "classic.json":
            opened.append(str(self))
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting_open)
    assert _heads_json(repo, data) == {"head": "classic"}
    assert len(opened) == 1


def test_parse_npz_refuses_pickled_arrays():
    import io

    import numpy as np

    buffer = io.BytesIO()
    np.savez(buffer, bad=np.array([{"a": 1}], dtype=object))
    with pytest.raises(ValueError):
        lock._parse_npz(buffer.getvalue())
