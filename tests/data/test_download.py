from __future__ import annotations

import hashlib
import os
import tarfile
import zipfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from triage.config import REPO_ROOT
from triage.data import download as dl
from triage.data.download import (
    AccessPendingError,
    ChecksumError,
    DatasetsConfig,
    DownloadError,
    LicenceError,
    RawMissingError,
    api_metadata_rows,
    build_tar,
    fetch,
    load_datasets,
    sha256_file,
    verify,
)

# Synthetic raw files. Tests never touch the network and never touch /scratch.
FILES = {
    "synthetic/a.csv": b"id,label\n1,MEL\n2,NV\n" * 50,
    "synthetic/b.csv": b"id,tone\n1,3\n",
}


def _write_files(root: Path, files: dict[str, bytes] = FILES) -> None:
    for rel, data in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _entries(files: dict[str, bytes] = FILES) -> list[dict]:
    return [
        {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for rel, data in sorted(files.items())
    ]


def _cfg(raw_files: list[dict], status: str = "available", extra: dict | None = None) -> DatasetsConfig:
    dataset = {
        "status": status,
        "version": "synthetic test",
        "licence": "synthetic licence for tests",
        "restricted": False,
        "raw_files": raw_files,
    }
    if extra:
        dataset.update(extra)
    return DatasetsConfig.model_validate({"tone_scales": {}, "datasets": {"synthetic": dataset}})


class CountingDownloader:
    """Injected fake for the network path. Writes the synthetic raw files and counts calls."""

    def __init__(self, files: dict[str, bytes] = FILES, fail_midway: bool = False):
        self.calls = 0
        self.files = files
        self.fail_midway = fail_midway

    def __call__(self, spec, root: Path) -> None:
        self.calls += 1
        if self.fail_midway:
            first = sorted(self.files)[0]
            target = root / first
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.files[first][: len(self.files[first]) // 2])
            raise RuntimeError("connection reset (test)")
        _write_files(root, self.files)


def _setup(tmp_path: Path):
    root = tmp_path / "raw"
    dest = tmp_path / "tars"
    sums = tmp_path / "sums"
    cfg = _cfg(_entries())
    return root, dest, sums, cfg


# T7.1: one changed byte raises ChecksumError.
def test_t71_one_changed_byte_raises_checksum_error(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    final = fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    verify("synthetic", final, checksum_dir=sums)  # passes on the good file

    data = bytearray(final.read_bytes())
    data[len(data) // 2] ^= 0x01
    final.write_bytes(bytes(data))
    with pytest.raises(ChecksumError):
        verify("synthetic", final, checksum_dir=sums)


# T7.2: a second call with a valid file does not download again.
def test_t72_valid_tar_is_not_downloaded_again(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    downloader = CountingDownloader()
    first = fetch("synthetic", dest, raw_root=root, downloader=downloader, config=cfg,
                  checksum_dir=sums, record=True)
    assert downloader.calls == 1
    mtime = first.stat().st_mtime_ns

    second = fetch("synthetic", dest, raw_root=root, downloader=downloader, config=cfg,
                   checksum_dir=sums)
    assert second == first
    assert downloader.calls == 1
    assert second.stat().st_mtime_ns == mtime


def test_raw_already_staged_skips_the_downloader(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    downloader = CountingDownloader()
    fetch("synthetic", dest, raw_root=root, downloader=downloader, config=cfg,
          checksum_dir=sums, record=True)
    assert downloader.calls == 0


# T7.3: a stopped download never leaves a file that passes verify.
def test_t73_interrupted_build_leaves_no_tar(tmp_path, monkeypatch):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)

    def interrupted_build(spec, raw, out):
        out.write_bytes(b"partial bytes")
        raise KeyboardInterrupt

    monkeypatch.setattr(dl, "build_tar", interrupted_build)
    with pytest.raises(KeyboardInterrupt):
        fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    assert not (dest / "synthetic.tar").exists()
    assert not (dest / "synthetic.tar.part").exists()


def test_t73_interrupted_download_leaves_no_tar(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    downloader = CountingDownloader(fail_midway=True)
    with pytest.raises(RuntimeError):
        fetch("synthetic", dest, raw_root=root, downloader=downloader, config=cfg,
              checksum_dir=sums, record=True)
    assert not (dest / "synthetic.tar").exists()


def test_t73_truncated_partial_file_never_verifies(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    final = fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    partial = dest / "synthetic.tar.part"
    partial.write_bytes(final.read_bytes()[: final.stat().st_size // 2])
    with pytest.raises(ChecksumError):
        verify("synthetic", partial, checksum_dir=sums)


def test_verify_without_a_recorded_checksum_raises(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    final = fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    other_sums = tmp_path / "empty_sums"
    other_sums.mkdir()
    with pytest.raises(ChecksumError):
        verify("synthetic", final, checksum_dir=other_sums)


def test_missing_raw_without_downloader_names_the_login_node_fetch(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    with pytest.raises(RawMissingError, match="download_raw.sh"):
        fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums)


def test_changed_raw_file_is_refused_before_building(tmp_path):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    bad = dict(FILES)
    bad["synthetic/a.csv"] = FILES["synthetic/a.csv"][:-1] + b"X"
    _write_files(root, bad)
    with pytest.raises(ChecksumError):
        fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    assert not (dest / "synthetic.tar").exists()


def test_access_pending_dataset_refuses_to_build(tmp_path):
    cfg = _cfg([], status="access_pending")
    with pytest.raises(AccessPendingError):
        fetch("synthetic", tmp_path / "tars", raw_root=tmp_path / "raw", config=cfg,
              checksum_dir=tmp_path / "sums")


def test_tar_is_deterministic_and_plain(tmp_path):
    root = tmp_path / "raw"
    _write_files(root)
    spec = _cfg(_entries()).datasets["synthetic"]
    first = build_tar(spec, root, tmp_path / "a.tar")
    for path in root.rglob("*"):
        if path.is_file():
            os.utime(path, (1_000_000_000, 1_000_000_000))
    second = build_tar(spec, root, tmp_path / "b.tar")
    assert first == second == sha256_file(tmp_path / "a.tar") == sha256_file(tmp_path / "b.tar")

    with tarfile.open(tmp_path / "a.tar") as tar:
        names = tar.getnames()
        assert names == sorted(names) == ["synthetic/a.csv", "synthetic/b.csv"]
        for member in tar.getmembers():
            assert member.mtime == 0
            assert member.uid == 0 and member.gid == 0
            assert member.uname == "" and member.gname == ""
            assert member.isfile()


# F5: the final name is written only by os.replace from the .part file (atomic rename).
def test_final_tar_is_promoted_only_by_os_replace_from_the_part_file(tmp_path, monkeypatch):
    root, dest, sums, cfg = _setup(tmp_path)
    _write_files(root)
    promotions = []
    real_replace = os.replace

    def spy(src, dst, *args, **kwargs):
        if str(dst).endswith(".tar"):
            promotions.append((Path(src).name, Path(dst).name,
                               Path(src).exists(), Path(dst).exists()))
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(dl.os, "replace", spy)
    final = fetch("synthetic", dest, raw_root=root, config=cfg, checksum_dir=sums, record=True)
    # Exactly one promotion: the .part file becomes the final tar, and the final name did not exist before.
    assert promotions == [("synthetic.tar.part", "synthetic.tar", True, False)]
    verify("synthetic", final, checksum_dir=sums)


# Config validation (Pydantic, extra="forbid").
def test_unknown_key_is_rejected(tmp_path):
    with pytest.raises(ValidationError):
        _cfg(_entries(), extra={"surprise": 1})


def test_bad_sha256_is_rejected():
    entries = _entries()
    entries[0]["sha256"] = "not-a-sha"
    with pytest.raises(ValidationError):
        _cfg(entries)


def test_test_only_requires_restricted():
    with pytest.raises(ValidationError):
        _cfg(_entries(), extra={"test_only": True, "restricted": False})


def test_unknown_tone_scale_reference_is_rejected():
    with pytest.raises(ValidationError):
        _cfg(_entries(), extra={"tone_scale": "no_such_scale"})


def test_api_dataset_needs_its_pages_entry():
    with pytest.raises(ValidationError):
        _cfg(_entries(), extra={"api_collection": 65, "api_images_zip": "synthetic/a.csv",
                                "api_expected_images": 1})


# Per-image licence handling (ISIC API records).
def _rec(isic_id: str, licence="CC-BY-NC", attribution="MILK study team", **clinical) -> dict:
    record = {"isic_id": isic_id, "copyright_license": licence, "attribution": attribution,
              "metadata": {"clinical": clinical}}
    if licence is None:
        del record["copyright_license"]
    return record


def test_missing_licence_raises_and_names_the_image():
    with pytest.raises(LicenceError, match="ISIC_0000001"):
        api_metadata_rows([_rec("ISIC_0000001", licence=None)], 425, ("CC-BY-NC",))


def test_unknown_licence_raises_and_names_it():
    with pytest.raises(LicenceError, match="CC-BY-SA"):
        api_metadata_rows([_rec("ISIC_0000002", licence="CC-BY-SA")], 425, ("CC-BY-NC",))


def test_missing_attribution_raises():
    with pytest.raises(LicenceError):
        api_metadata_rows([_rec("ISIC_0000003", attribution=None)], 425, ("CC-BY-NC",))


def test_cc0_is_allowed_only_when_listed():
    records = [_rec("ISIC_0000004", licence="CC-0")]
    assert len(api_metadata_rows(records, 65, ("CC-BY-NC", "CC-0"))) == 1
    with pytest.raises(LicenceError):
        api_metadata_rows(records, 425, ("CC-BY-NC",))


def test_diagnosis_fields_are_carried_raw_not_harmonised():
    records = [
        _rec("ISIC_0000010", diagnosis_1="Malignant", diagnosis_2="Benign epidermal proliferations",
             diagnosis_3="Solar or actinic keratosis", diagnosis_confirm_type="histopathology",
             lesion_id="IL_0000001"),
        _rec("ISIC_0000011", diagnosis_1="Malignant", diagnosis_2="Malignant epidermal proliferations",
             diagnosis_3="Squamous cell carcinoma, NOS", diagnosis_4="None"),
    ]
    rows = api_metadata_rows(records, 65, ("CC-BY-NC",))
    assert [r["isic_id"] for r in rows] == ["ISIC_0000010", "ISIC_0000011"]
    first, second = rows
    assert first["diagnosis_3"] == "Solar or actinic keratosis"
    assert first["diagnosis_2"] == "Benign epidermal proliferations"
    assert first["lesion_id"] == "IL_0000001"
    assert first["copyright_license"] == "CC-BY-NC"
    assert first["attribution"] == "MILK study team"
    assert first["collection_id"] == 65
    assert second["diagnosis_3"] == "Squamous cell carcinoma, NOS"
    assert second["diagnosis_4"] == "None"
    assert second["lesion_id"] == ""
    assert second["diagnosis_5"] == ""


def test_member_names_map_to_isic_ids_and_downsampled_copies_too():
    assert dl.image_id_from_member("ISIC_2019_Training_Input/ISIC_0000017.jpg") == "ISIC_0000017"
    assert dl.image_id_from_member("ISIC_2019_Training_Input/ISIC_0000017_downsampled.jpg") == "ISIC_0000017"
    assert dl.image_id_from_member("MILK10k_Training_Input/IL_0000652/ISIC_4671410.jpg") == "ISIC_4671410"


def test_zip_accepts_only_the_known_sidecar_names(tmp_path):
    path = tmp_path / "images.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("d/", b"")
        archive.writestr("d/ISIC_0000001.jpg", b"x")
        archive.writestr("d/ATTRIBUTION.txt", b"text")
        archive.writestr("d/LICENSE.txt", b"text")
        archive.writestr("attribution.txt", b"text")
        archive.writestr("licenses/CC-BY-NC.txt", b"text")
        archive.writestr("deeper/still/nested/ATTRIBUTION.txt", b"text")
    assert dl.zip_image_ids(path) == {"ISIC_0000001"}


def test_zip_png_member_raises_and_names_it(tmp_path):
    # Only .jpg images are image members. A .png is not in the allowlist, so it must raise, not be skipped.
    path = tmp_path / "images.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("d/ISIC_0000001.jpg", b"x")
        archive.writestr("d/ISIC_0000002.png", b"x")
    with pytest.raises(DownloadError, match="ISIC_0000002.png"):
        dl.zip_image_ids(path)


def test_zip_unknown_member_raises_and_names_it(tmp_path):
    path = tmp_path / "images.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("d/ISIC_0000001.jpg", b"x")
        archive.writestr("d/notes.txt", b"unexpected")
    with pytest.raises(DownloadError, match="notes.txt"):
        dl.zip_image_ids(path)


def test_zip_ids_count_each_image_once(tmp_path):
    path = tmp_path / "images.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("d/", b"")
        archive.writestr("d/ISIC_0000001.jpg", b"x")
        archive.writestr("d/ISIC_0000002_downsampled.jpg", b"y")
        archive.writestr("d/ATTRIBUTION.txt", b"text")
    assert dl.zip_image_ids(path) == {"ISIC_0000001", "ISIC_0000002"}


def test_original_and_downsampled_copy_of_one_image_raises(tmp_path):
    path = tmp_path / "images.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("d/ISIC_0000003.jpg", b"x")
        archive.writestr("d/ISIC_0000003_downsampled.jpg", b"y")
    with pytest.raises(DownloadError):
        dl.zip_image_ids(path)


def test_duplicate_isic_id_raises():
    with pytest.raises(DownloadError):
        api_metadata_rows([_rec("ISIC_0000020"), _rec("ISIC_0000020")], 425, ("CC-BY-NC",))


# Real configuration (configs/datasets.yaml).
def _real() -> DatasetsConfig:
    return load_datasets()


def test_real_config_has_the_four_available_datasets_and_two_pending():
    cfg = _real()
    available = {n for n, s in cfg.datasets.items() if s.status == "available"}
    pending = {n for n, s in cfg.datasets.items() if s.status == "access_pending"}
    assert available == {"isic2019", "milk10k", "padufes20", "fitzpatrick17k_c"}
    assert pending == {"ddi", "midas"}


def test_ddi_is_restricted_and_test_only_and_midas_is_restricted():
    cfg = _real()
    assert cfg.datasets["ddi"].restricted and cfg.datasets["ddi"].test_only
    assert cfg.datasets["midas"].restricted and not cfg.datasets["midas"].test_only


def test_pending_datasets_have_no_raw_files_and_no_login_urls():
    cfg = _real()
    for name in ("ddi", "midas"):
        assert cfg.datasets[name].raw_files == ()
        for url in cfg.datasets[name].source_urls:
            assert "redivis" not in url and "azurewebsites" not in url


def test_real_checksums_match_registry_raw_archives_file():
    lines = (REPO_ROOT / "registry" / "checksums" / "raw_archives.sha256").read_text().splitlines()
    recorded = {}
    for line in lines:
        if not line or line.startswith("#"):
            continue
        sha, rest = line.split("  ", 1)
        recorded[rest.split(" (")[0]] = sha
    cfg = _real()
    checked = 0
    for name in ("isic2019", "milk10k", "padufes20", "fitzpatrick17k_c"):
        for raw in cfg.datasets[name].raw_files:
            assert recorded[raw.path] == raw.sha256, raw.path
            checked += 1
    assert checked == 13


def test_milk10k_and_fitzpatrick_tone_scales_are_never_shared():
    cfg = _real()
    assert set(cfg.tone_scales) == {"milk10k_tone", "fitzpatrick_I_VI"}
    assert cfg.datasets["milk10k"].tone_scale == "milk10k_tone"
    assert cfg.datasets["padufes20"].tone_scale == "fitzpatrick_I_VI"
    assert cfg.datasets["fitzpatrick17k_c"].tone_scale == "fitzpatrick_I_VI"
    assert cfg.datasets["isic2019"].tone_scale is None


def test_api_datasets_point_at_their_collection_pages():
    cfg = _real()
    assert cfg.datasets["isic2019"].api_collection == 65
    assert cfg.datasets["milk10k"].api_collection == 425
    assert cfg.datasets["isic2019"].api_expected_images == 25331
    assert cfg.datasets["milk10k"].api_expected_images == 10480


def test_no_personal_paths_in_the_download_code_or_config():
    for rel in ("configs/datasets.yaml", "src/triage/data/download.py"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8").lower()
        assert "/users/" not in text
        assert "parth" not in text
