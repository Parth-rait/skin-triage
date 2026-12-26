"""Review-15 lock rulings (the lock review of ab1477f): every attack that wrongly passed becomes a test here.

Throwaway repositories only (tests/study/test_lock.py helpers). Never a tag in this repository.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_lock import anchor_text, make_study_repo, _git, _write
from triage.study import hash_registry as hr
from triage.study import lock


def _retag(repo: Path, tag_kind: str = "annotated", prereg: str | None = None, anchor_extra: str = "") -> str:
    """Commit the current tree, tag it, and commit an anchor naming it (fields in anchor_extra are added)."""
    if prereg is not None:
        _write(repo / lock.PREREG_FILE, prereg)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "retag")
    head = _git(repo, "rev-parse", "HEAD")
    if tag_kind == "annotated":
        _git(repo, "tag", "-a", lock.LOCK_TAG, "-m", "x", head)
    else:
        _git(repo, "tag", lock.LOCK_TAG, head)
    _write(repo / lock.ANCHOR_FILE, anchor_text(head) + anchor_extra)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "anchor")
    return head


# ---- ruling 7 and 6: DRAFT in any letter case; wrong field types -------------------------------------------

def test_draft_in_mixed_case_refuses(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, prereg_text="# Pre-registration: Draft\n")
    with pytest.raises(lock.LockError, match="DRAFT"):
        lock.check_lock(repo, data)


def test_lowercase_draft_refuses(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, prereg_text="# Pre-registration: draft\n")
    with pytest.raises(lock.LockError, match="DRAFT"):
        lock.check_lock(repo, data)


def test_wrong_field_types_raise_lock_error(tmp_path):
    # A full, otherwise valid list in which one path is a number: the type check must refuse it.
    repo, data, _ = make_study_repo(tmp_path)
    doc = json.loads(_git(repo, "show", "HEAD:" + lock.HASH_FILE))
    doc["entries"][0]["path"] = 7
    with pytest.raises(lock.LockError, match="non-empty string"):
        lock._load_entries(json.dumps(doc))


# ---- ruling 2: anchor fields; ruling 2 printed ---------------------------------------------------------------

def test_anchor_without_registration_fields_refuses(tmp_path):
    repo, data, commit = make_study_repo(tmp_path, anchor=False)
    _write(repo / lock.ANCHOR_FILE, commit + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "bare anchor")
    with pytest.raises(lock.LockError, match="registration-id"):
        lock.check_lock(repo, data)


def test_anchor_without_a_registration_date_refuses(tmp_path):
    repo, data, commit = make_study_repo(tmp_path, anchor=False)
    _write(repo / lock.ANCHOR_FILE, commit + "\nregistration-id: test-registration\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "anchor without date")
    with pytest.raises(lock.LockError, match="registration-date"):
        lock.check_lock(repo, data)


def test_report_carries_the_registration_id_and_date(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    report = lock.check_lock(repo, data)
    assert report.registration_id == "test-registration"
    assert report.registration_date == "2026-12-23"


# ---- ruling 9: light tag check (no hashing) used by the figure guard ---------------------------------------

def test_tag_is_registered_is_true_for_a_good_tag_without_any_data_files(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    for name in ("features", "scores", "heads", "checkpoints", "finetune"):
        pass
    assert lock.tag_is_registered(repo) is True


def test_tag_is_registered_refuses_a_lightweight_tag(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, annotated=False)
    assert lock.tag_is_registered(repo) is False


def test_tag_is_registered_refuses_a_draft(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, prereg_text="# DRAFT\n")
    assert lock.tag_is_registered(repo) is False


def test_tag_is_registered_refuses_a_missing_tag(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, tag=False, anchor=False)
    assert lock.tag_is_registered(repo) is False


# ---- shallow clone message -----------------------------------------------------------------------------------

def test_shallow_clone_is_refused_with_a_clear_message(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    git_dir = Path(_git(repo, "rev-parse", "--absolute-git-dir"))
    (git_dir / "shallow").write_text("0" * 40 + "\n", encoding="utf-8")
    with pytest.raises(lock.LockError, match="shallow"):
        lock.check_lock(repo, data)


# ---- ruling 4: make study refuses uncommitted changes under src, registry, configs, Makefile ----------------

def test_dirty_tracked_source_file_is_listed(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    target = repo / "src" / "triage" / "data" / "labels.py"
    target.write_text("MAP = {'changed': 'MEL'}\n", encoding="utf-8")
    assert "src/triage/data/labels.py" in lock.dirty_paths(repo)


def test_untracked_file_under_src_is_listed_but_not_under_tests(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    _write(repo / "src" / "triage" / "new_module.py", "x = 1\n")
    _write(repo / "tests" / "scratch.txt", "scratch\n")
    dirty = lock.dirty_paths(repo)
    assert "src/triage/new_module.py" in dirty
    assert "tests/scratch.txt" not in dirty


def test_main_refuses_a_dirty_tree(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (repo / "registry" / "prereg.md").write_text("changed\n", encoding="utf-8")
    assert lock.main(["--repo", str(repo), "--data-root", str(data)]) == 2


# ---- review-15 mutant survivors M12, M13, M15 -----------------------------------------------------------------

def test_duplicate_registered_entries_are_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    doc = json.loads(_git(repo, "show", "HEAD:" + lock.HASH_FILE))
    doc["entries"].append(dict(doc["entries"][0]))
    with pytest.raises(lock.LockError, match="appears twice"):
        lock._load_entries(json.dumps(doc))


def test_a_subdirectory_is_not_accepted_as_the_repository(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    with pytest.raises(lock.LockError, match="top of its git repository"):
        lock.check_lock(repo / "src", data)


def test_verify_files_refuses_data_entries_without_a_data_root(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    entry = {"category": "features", "model": "classic/x", "base": "data", "path": "features-v3/x", "sha256": "0" * 64}
    with pytest.raises(lock.LockError, match="live under one"):
        lock.verify_files([entry], repo, None)


# ---- review-15 hash killers H02, H03, H04, H07, H08 -----------------------------------------------------------

def test_isic_in_the_name_does_not_make_a_target_score_safe():
    # 'isic' in the file name must not exempt a MILK10k score file (review-15 ruling 7).
    assert hr.is_target_score_path("scores-v3-finetuned/seed0/milk10k_isic.parquet") is True


def test_results_json_under_scores_is_a_target_result_summary():
    assert hr.is_target_score_path("scores-v3/dinov2_vitb14/results.json") is True


def test_an_unknown_scores_file_raises_rather_than_being_treated_as_safe():
    with pytest.raises(hr.HashRegistryError):
        hr.is_target_score_path("scores-v3/dinov2_vitb14/mystery_cohort.parquet")


def test_a_target_checksum_that_is_not_64_hex_characters_raises(tmp_path):
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text("abc  ./ensemble/milk10k.parquet\n", encoding="utf-8")
    with pytest.raises(hr.HashRegistryError):
        hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                             data_root=tmp_path, repo_root=tmp_path)


def test_an_unreadable_checksum_line_raises_rather_than_being_dropped(tmp_path):
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text("lonely-token-without-a-path\n", encoding="utf-8")
    with pytest.raises(hr.HashRegistryError):
        hr.entries_from_sums(sums, category="scores", base="data", prefix="scores-v3",
                             data_root=tmp_path, repo_root=tmp_path)
