"""The lock refuses when the running package versions differ from env/requirements-cluster.txt (Task 15 ruling 5).

Pins are read from the registered requirements file (its bytes are the registered bytes). numpy and torch come from
the shared base environment, so they are not pinned there; their running versions are recorded in the report only.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from test_lock import _live, _retag_with, _write, make_study_repo
from triage.study import lock
from triage.study.lock import LockError


def test_parse_pins_reads_exact_pins_and_drops_comments():
    text = "# header\n\nnumpy==2.5.1\ntorch==2.13.0+cu130  # --no-deps\n  scipy==1.18.1\n"
    assert lock.parse_pins(text) == {"numpy": "2.5.1", "torch": "2.13.0+cu130", "scipy": "1.18.1"}


@pytest.mark.parametrize("line", ["torch>=2.0", "pandas", "scikit-learn~=1.10", "bad line here==1 2"])
def test_an_unreadable_requirement_line_raises(line):
    with pytest.raises(LockError, match="unreadable"):
        lock.parse_pins(line + "\n")


def test_names_are_compared_after_normalisation():
    pins = {"pydantic_core": "2.50.5", "Pygments": "2.21.0"}
    installed = {"pydantic-core": "2.50.5", "pygments": "2.21.0"}
    assert lock.package_mismatches(pins, installed=lambda n: installed.get(lock._normalise(n))) == []


def test_a_different_version_is_a_mismatch():
    pins = {"pandas": "3.1.2"}
    assert lock.package_mismatches(pins, installed=lambda n: "3.0.0") == ["pandas: pinned 3.1.2, running 3.0.0"]


def test_a_missing_package_is_a_mismatch():
    pins = {"pytest": "9.2.0"}
    assert lock.package_mismatches(pins, installed=lambda n: None) == ["pytest: pinned 9.2.0, running missing"]


def test_check_lock_refuses_when_a_running_package_differs(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    req = repo / "env" / "requirements-cluster.txt"
    _write(req, "pandas==3.1.2\n")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == "env/requirements-cluster.txt":
            e["sha256"] = hashlib.sha256(req.read_bytes()).hexdigest()
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="pandas"):
        lock.check_lock(repo, data, installed=lambda n: "0.0.1")


def test_check_lock_passes_when_the_running_packages_match(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    req = repo / "env" / "requirements-cluster.txt"
    _write(req, "pandas==3.1.2\n")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == "env/requirements-cluster.txt":
            e["sha256"] = hashlib.sha256(req.read_bytes()).hexdigest()
    _retag_with(repo, doc)
    report = lock.check_lock(repo, data, installed=lambda n: {"numpy": _live("numpy"), "torch": _live("torch")}.get(n, "3.1.2"))
    assert report.running["pandas"] == "3.1.2"


def test_report_records_the_running_versions_of_numpy_and_torch(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    report = lock.check_lock(repo, data, installed=lambda n: {"numpy": _live("numpy"), "torch": _live("torch")}.get(n, "1.2.3"))
    assert report.running["numpy"] == _live("numpy")
    assert report.running["torch"] == _live("torch")


def test_a_package_pinned_twice_is_refused():
    with pytest.raises(LockError, match="pinned twice"):
        lock.parse_pins("pandas==3.1.2\npandas==3.1.2\n")


# ---------- env/freeze.txt: every pinned package is enforced (review-15 ruling 1) ----------

def _repin(repo, rel: str, text: str) -> None:
    """Write a registered file with new text, update its registered sha256, and re-tag with a matching anchor."""
    path = repo / rel
    _write(path, text)
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == rel:
            e["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    _retag_with(repo, doc)


def _repin_many(repo, changes: dict) -> None:
    """Several registered files changed together, one re-tag (a second tag in the same repository is refused)."""
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for rel, text in changes.items():
        _write(repo / rel, text)
        for e in doc["entries"]:
            if e["path"] == rel:
                e["sha256"] = hashlib.sha256((repo / rel).read_bytes()).hexdigest()
    _retag_with(repo, doc)


def test_a_numpy_mismatch_with_the_freeze_file_refuses(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin(repo, "env/freeze.txt", "numpy==2.5.1\ntorch==2.13.0\n")
    with pytest.raises(LockError, match="numpy"):
        lock.check_lock(repo, data, installed=lambda n: {"numpy": "2.5.0", "torch": "2.13.0"}.get(n, "1"))


def test_a_torch_mismatch_with_the_freeze_file_refuses(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin(repo, "env/freeze.txt", "numpy==2.5.1\ntorch==2.13.0\n")
    with pytest.raises(LockError, match="torch"):
        lock.check_lock(repo, data, installed=lambda n: {"numpy": "2.5.1", "torch": "2.12.1"}.get(n, "1"))


def test_the_freeze_check_covers_every_pinned_package_not_only_numpy_and_torch(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin(repo, "env/freeze.txt", "numpy==2.5.1\ntorch==2.13.0\nscipy==1.18.1\n")
    with pytest.raises(LockError, match="scipy"):
        lock.check_lock(repo, data, installed=lambda n: {"numpy": "2.5.1", "torch": "2.13.0", "scipy": "1.18.0"}.get(n, "1"))


def test_a_package_in_both_files_with_different_versions_raises(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin_many(repo, {"env/requirements-cluster.txt": "pandas==3.1.2\n", "env/freeze.txt": "numpy==2.5.1\ntorch==2.13.0\npandas==3.0.0\n"})
    with pytest.raises(LockError, match="conflict"):
        lock.check_lock(repo, data, installed=lambda n: "3.0.0")


def test_a_package_in_both_files_with_the_same_version_is_checked_once(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin_many(repo, {"env/requirements-cluster.txt": "pandas==3.1.2\n", "env/freeze.txt": "numpy==2.5.1\ntorch==2.13.0\npandas==3.1.2\n"})
    assert lock.check_lock(repo, data, installed=lambda n: {"numpy": "2.5.1", "torch": "2.13.0", "pandas": "3.1.2"}.get(n, "1")).running["pandas"] == "3.1.2"


def test_report_running_versions_come_from_the_freeze_file(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _repin(repo, "env/freeze.txt", "numpy==2.5.1\ntorch==2.13.0\n")
    report = lock.check_lock(repo, data, installed=lambda n: {"numpy": "2.5.1", "torch": "2.13.0"}.get(n))
    assert report.running["numpy"] == "2.5.1" and report.running["torch"] == "2.13.0"
