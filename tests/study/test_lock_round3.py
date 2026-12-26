"""Review-15 re-review of 786779e, rulings 2 to 6 (registry/decisions/review-15.md) and the survivors L15, H02, H03, H05.

Throwaway repositories only (tests/study/test_lock.py helpers). Never a tag in this repository.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from test_lock import _git, _retag_with, _write, anchor_text, make_study_repo
from triage.study import hash_registry as hr
from triage.study import lock
from triage.study.lock import LockError


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _anchored(tmp_path, anchor_of):
    """A tagged repository whose anchor is replaced by anchor_of(commit)."""
    repo, data, commit = make_study_repo(tmp_path, anchor=False)
    _write(repo / lock.ANCHOR_FILE, anchor_of(commit))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "anchor")
    return repo, data, commit


# ---------- ruling 2: anchor fields ----------

def test_an_empty_registration_id_does_not_take_the_next_line(tmp_path):
    repo, data, commit = _anchored(tmp_path, lambda c: f"{c}\nregistration-id:\nregistration-date: 2026-12-24\n")
    with pytest.raises(LockError, match="registration-id"):
        lock.check_lock(repo, data)


@pytest.mark.parametrize("date",["31-12-2026", "2026-02-30", "2026-12-24 extra", "tomorrow", "20261224", "2026-W52-1"])
def test_the_registration_date_must_be_a_real_iso_date(tmp_path, date):
    repo, data, commit = _anchored(tmp_path, lambda c: f"{c}\nregistration-id: REG-1\nregistration-date: {date}\n")
    with pytest.raises(LockError, match="registration-date"):
        lock.check_lock(repo, data)


def test_a_repeated_registration_id_is_refused(tmp_path):
    repo, data, commit = _anchored(
        tmp_path, lambda c: f"{c}\nregistration-id: REG-1\nregistration-id: REG-2\nregistration-date: 2026-12-24\n")
    with pytest.raises(LockError, match="repeated"):
        lock.check_lock(repo, data)


def test_a_well_formed_anchor_in_any_field_order_passes(tmp_path):
    repo, data, commit = _anchored(tmp_path, lambda c: f"{c}\nregistration-date: 2026-12-24\nregistration-id: REG-1\n")
    assert lock.check_lock(repo, data).registration_id == "REG-1"


# ---------- ruling 3: the cached lock is tied to the tag and HEAD ----------

def test_the_cached_lock_is_refused_when_the_tag_moves(tmp_path):
    repo, data, commit = make_study_repo(tmp_path)
    assert lock.load_registered("heads", "classic", repo_root=repo, data_root=data) == {"head": "classic"}
    _git(repo, "tag", "-d", lock.LOCK_TAG)
    _git(repo, "tag", "-a", lock.LOCK_TAG, "-m", "moved", "HEAD")
    with pytest.raises(LockError, match="anchor"):
        lock.load_registered("heads", "classic", repo_root=repo, data_root=data)


# ---------- ruling 4: the ISIC-only reader accepts a feature file only when its bytes are registered ----------

def _features_file(root: Path, rel: str, extra=None) -> Path:
    import pandas as pd

    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame({"image_id": ["ISIC_1", "ISIC_2"], "pipeline_hash": ["h", "h"], "f_0": [0.1, 0.2]})
    for key, value in (extra or {}).items():
        frame[key] = value
    frame.to_parquet(path, index=False)
    return path


def test_a_feature_file_whose_bytes_are_not_registered_is_refused(tmp_path):
    path = _features_file(tmp_path, "features-v3/classic/isic2019.parquet")
    with pytest.raises(LockError, match="not registered"):
        lock.read_isic2019_only(path, registered_features=[])


def test_a_feature_file_matching_a_registered_entry_is_read(tmp_path):
    path = _features_file(tmp_path, "features-v3/classic/isic2019.parquet")
    entry = {"path": "features-v3/classic/isic2019.parquet", "sha256": _sha(path)}
    assert list(lock.read_isic2019_only(path, registered_features=[entry])["f_0"]) == [0.1, 0.2]


def test_a_registered_name_with_other_bytes_is_refused(tmp_path):
    path = _features_file(tmp_path, "features-v3/classic/isic2019.parquet")
    entry = {"path": "features-v3/classic/isic2019.parquet", "sha256": "0" * 64}
    with pytest.raises(LockError, match="not registered"):
        lock.read_isic2019_only(path, registered_features=[entry])


def test_a_renamed_marker_feature_file_is_refused(tmp_path):
    """R04: the name passes, the folder passes, the bytes are not a registered ISIC feature."""
    path = _features_file(tmp_path, "features-v3/classic/isic2019_m.parquet")
    with pytest.raises(LockError, match="not registered"):
        lock.read_isic2019_only(path, registered_features=[])


def test_a_features_file_with_a_probability_column_is_refused(tmp_path):
    """R10: score-like columns are refused, including prob, through ruling 4."""
    path = _features_file(tmp_path, "features-v3/classic/isic2019.parquet", extra={"prob": [0.3, 0.9]})
    entry = {"path": "features-v3/classic/isic2019.parquet", "sha256": _sha(path)}
    with pytest.raises(LockError, match="score"):
        lock.read_isic2019_only(path, registered_features=[entry])


def test_a_hyphenated_pad_ufes_name_is_refused(tmp_path):
    """R05: pad-ufes20 is normalised to padufes20 before the restricted-name check."""
    path = _features_file(tmp_path, "features-v3/isic2019/pad-ufes20.parquet")
    with pytest.raises(LockError, match="ISIC 2019"):
        lock.read_isic2019_only(path, registered_features=[])


def test_the_restricted_name_check_ignores_case_and_punctuation():
    from pathlib import Path as P

    for name in ("PAD_UFES-20.parquet", "Milk-10k.parquet"):
        with pytest.raises(LockError, match="ISIC 2019"):
            lock._refuse_non_isic(P("features-v3") / "isic2019" / name)


# ---------- ruling 6: a freeze file without numpy or torch raises ----------

def test_a_freeze_file_without_numpy_raises(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _write(repo / "env" / "freeze.txt", "scipy==1.18.1\ntorch==2.13.0\n")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == "env/freeze.txt":
            e["sha256"] = _sha(repo / "env" / "freeze.txt")
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="numpy"):
        lock.check_lock(repo, data, installed=lambda n: "1.0")


# ---------- ruling 5: relative and dynamic imports ----------

def _tree(tmp_path) -> Path:
    src = tmp_path / "src"
    (src / "triage" / "scoring").mkdir(parents=True)
    (src / "triage" / "__init__.py").write_text("", encoding="utf-8")
    (src / "triage" / "scoring" / "__init__.py").write_text("", encoding="utf-8")
    (src / "triage" / "scoring" / "helpery.py").write_text("Y = 1\n", encoding="utf-8")
    (src / "triage" / "scoring" / "helperz.py").write_text("Z = 1\n", encoding="utf-8")
    return src


def test_a_relative_import_is_followed(tmp_path):
    src = _tree(tmp_path)
    (src / "triage" / "scoring" / "relative.py").write_text("from . import helpery\n", encoding="utf-8")
    closure = lock.import_closure(src, [src / "triage" / "scoring" / "relative.py"])
    assert src / "triage" / "scoring" / "helpery.py" in closure


def test_a_literal_dynamic_import_is_followed_into_the_closure(tmp_path):
    src = _tree(tmp_path)
    (src / "triage" / "scoring" / "dynamic.py").write_text(
        "import importlib\nM = importlib.import_module('triage.scoring.helperz')\n", encoding="utf-8")
    closure = lock.import_closure(src, [src / "triage" / "scoring" / "dynamic.py"])
    assert src / "triage" / "scoring" / "helperz.py" in closure


def test_dynamic_import_sites_are_listed_per_function(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("import importlib\n\ndef a():\n    return importlib.import_module('x')\n\ndef b():\n"
                 "    return __import__('y')\n", encoding="utf-8")
    assert sorted(lock.dynamic_import_sites(f)) == [("a", "importlib.import_module"), ("b", "__import__")]


def test_the_only_dynamic_import_in_the_lock_is_run_studies():
    sites = lock.dynamic_import_sites(Path(lock.__file__))
    assert {func for func, _ in sites} == {"run_studies"}


def test_registered_code_with_a_dynamic_import_is_refused(tmp_path):
    repo, data, commit = make_study_repo(tmp_path, anchor=False, tag=False)
    heads = repo / "src" / "triage" / "scoring" / "heads.py"
    _write(heads, "import importlib\nX = importlib.import_module('triage.config')\n")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == "src/triage/scoring/heads.py":
            e["sha256"] = _sha(heads)
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="dynamic import"):
        lock.check_lock(repo, data)


# ---------- the closed-file message (decision 2026-12-24-21) ----------

def test_a_closed_registered_file_says_what_to_do(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    target = data / "heads" / "classic.json"
    os.chmod(target, 0)
    try:
        with pytest.raises(LockError, match="closed") as info:
            lock.check_lock(repo, data)
        message = str(info.value)
        assert "2026-12-24-21" in message and "do not reopen" in message
    finally:
        os.chmod(target, 0o644)


# ---------- survivors: L15, H02, H03, H05 ----------

def test_a_malformed_registered_sha256_is_refused(tmp_path):
    doc = {"tag": "prereg-v1", "entries": [{"category": "code", "model": "x", "base": "repo", "path": "x",
                                            "sha256": "ABC"}]}
    with pytest.raises(LockError, match="malformed sha256"):
        lock._entries_from_json(json.dumps(doc))


def test_a_target_checksum_of_63_characters_is_refused(tmp_path):
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text("a" * 63 + "  ./ensemble/milk10k.parquet\n", encoding="utf-8")
    # _read_sums refuses a 63-character checksum first (unreadable line), so the target branch never sees it:
    # the H02 mutant of the target branch check is equivalent (reported as such).
    with pytest.raises(hr.HashRegistryError, match="unreadable"):
        hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                             data_root=tmp_path, repo_root=tmp_path)


def test_an_unreadable_sums_line_is_refused(tmp_path):
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text("deadbeef\n", encoding="utf-8")
    with pytest.raises(hr.HashRegistryError, match="unreadable"):
        hr.entries_from_sums(sums, category="scores", base="data", prefix="scores-v3",
                             data_root=tmp_path, repo_root=tmp_path)


def test_results_json_under_scores_v3_is_a_target_summary():
    assert hr.is_target_score_path("scores-v3/results.json") is True


def test_a_file_closed_after_the_lock_passed_is_refused_by_the_loader(tmp_path):
    """The loader's own open: the lock passed, then the file was closed, so the open itself must say what to do."""
    repo, data, _ = make_study_repo(tmp_path)
    assert lock.load_registered("heads", "classic", repo_root=repo, data_root=data) == {"head": "classic"}
    target = data / "heads" / "classic.json"
    os.chmod(target, 0)
    try:
        with pytest.raises(LockError, match="closed") as info:
            lock.load_registered("heads", "classic", repo_root=repo, data_root=data)
        assert "do not reopen" in str(info.value)
    finally:
        os.chmod(target, 0o644)


def test_a_registered_source_file_that_does_not_parse_is_refused_as_a_lock_error(tmp_path):
    """The attack fixtures write text that is not Python into registered files: the lock must say LockError, not
    leak a SyntaxError."""
    repo, data, commit = make_study_repo(tmp_path, anchor=False, tag=False)
    heads = repo / "src" / "triage" / "scoring" / "heads.py"
    _write(heads, "code src/triage/scoring/heads.py\n")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["path"] == "src/triage/scoring/heads.py":
            e["sha256"] = _sha(heads)
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="does not parse"):
        lock.check_lock(repo, data)
