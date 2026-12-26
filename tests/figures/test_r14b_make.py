"""Task 14B tests: `make figures` (triage.figures.make) draws real figures only from hash-checked files.

The rule (review-14 item 1): a real, unstamped figure is drawn only from a file whose recorded sha256 is checked
first. A missing file, a changed file, or a file with no recorded sha256 stops the run with a clear error.
The hash is taken over the bytes that are then parsed, so a file cannot change between the check and the read.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from triage.figures import make

REPO_ROOT = Path(__file__).resolve().parents[2]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def fake_repo(tmp_path):
    """A copy of the real F1 and F2 inputs, with their sums file, in a temporary repository layout."""
    root = tmp_path / "repo"
    splits = root / "registry" / "splits"
    splits.mkdir(parents=True)
    lines = []
    for name in ("f1_study_flow.csv", "f2_cancer_mix.csv"):
        shutil.copy(REPO_ROOT / "registry" / "splits" / name, splits / name)
        lines.append(f"{_sha(splits / name)}  {name}")
    (splits / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")
    return root


def test_hash_check_passes_on_unchanged_files(fake_repo, tmp_path):
    # F2 is drawn from its hash-checked file (its cross-check reads the F1 file, hash-checked too)
    made = make.run(["f2"], tmp_path / "out", repo_root=fake_repo)
    assert len(made) == 1 and made[0].exists()


def test_changed_file_stops_the_run(fake_repo, tmp_path):
    csv = fake_repo / "registry" / "splits" / "f1_study_flow.csv"
    csv.write_text(csv.read_text().replace("usable: all", "usable: ALL", 1))
    with pytest.raises(make.MakeError, match="sha256"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)
    assert not (tmp_path / "out" / "f1.pdf").exists()


def test_changed_file_is_refused_even_when_it_still_parses(fake_repo, tmp_path):
    csv = fake_repo / "registry" / "splits" / "f2_cancer_mix.csv"
    csv.write_text(csv.read_text().replace(",MEL,4520,", ",MEL,4521,", 1))  # still a valid CSV
    with pytest.raises(make.MakeError, match="sha256"):
        make.run(["f2"], tmp_path / "out", repo_root=fake_repo)


def test_missing_file_stops_the_run(fake_repo, tmp_path):
    (fake_repo / "registry" / "splits" / "f1_study_flow.csv").unlink()
    with pytest.raises(make.MakeError, match="missing"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)


def test_file_not_listed_in_the_sums_stops_the_run(fake_repo, tmp_path):
    sums = fake_repo / "registry" / "splits" / "SHA256SUMS.txt"
    kept = [ln for ln in sums.read_text().splitlines() if "f1_study_flow" not in ln]
    sums.write_text("\n".join(kept) + "\n")
    with pytest.raises(make.MakeError, match="not listed"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)


def test_sums_file_missing_stops_the_run(fake_repo, tmp_path):
    (fake_repo / "registry" / "splits" / "SHA256SUMS.txt").unlink()
    with pytest.raises(make.MakeError, match="SHA256SUMS"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)


def test_a_repeated_name_in_the_sums_file_is_refused(fake_repo, tmp_path):
    sums = fake_repo / "registry" / "splits" / "SHA256SUMS.txt"
    sums.write_text(sums.read_text() + sums.read_text().splitlines()[0] + "\n")
    with pytest.raises(make.MakeError, match="repeated"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)


def test_hash_is_checked_before_the_csv_is_parsed(fake_repo, tmp_path):
    csv = fake_repo / "registry" / "splits" / "f1_study_flow.csv"
    csv.write_text("not,a,valid\n\x00garbage")
    with pytest.raises(make.MakeError, match="sha256"):
        make.run(["f1"], tmp_path / "out", repo_root=fake_repo)


def test_pending_figures_are_named_and_stop_the_run(fake_repo, tmp_path):
    # F12 needs per-image data that stays on the cluster: the run stops and names it, it never skips silently
    with pytest.raises(make.MakeError, match="F12"):
        make.run(["f12"], tmp_path / "out", repo_root=fake_repo)


def test_f3_without_its_results_file_stops_the_run(fake_repo, tmp_path):
    with pytest.raises(make.MakeError, match="missing|not listed|SHA256SUMS"):
        make.run(["f3"], tmp_path / "out", repo_root=fake_repo)


def test_results_route_draws_f3_f4_f11_from_hash_checked_tables(tmp_path):
    from triage.figures import compute
    import numpy as np
    import pandas as pd

    repo = tmp_path / "repo"
    (repo / "registry" / "splits").mkdir(parents=True)
    rng = np.random.default_rng(3)
    rows = []
    for i in range(400):
        y = 1 if i < 120 else 0
        rows.append({"image_id": f"im{i}", "group": f"g{i}", "split": "test" if i % 2 else "calib", "dataset": "isic2019",
                     "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE", "confirmed": bool(y == 0 or i % 3),
                     "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)), "pipeline_hash": "h" * 64})
    scores = pd.DataFrame(rows)
    calib, test = scores[scores.split == "calib"], scores[scores.split == "test"]
    rep, summ = compute.f4_repeats(calib, test, repeats=20)
    summ = {**summ, "n_repeats": 20}
    tables = {
        "f3_tradeoff_dinov2_vitb14.csv": compute.f3_table(test),
        "f4_repeats_dinov2_vitb14.csv": rep,
        "f4_summary_dinov2_vitb14.csv": pd.DataFrame([summ]),
        "f11_reliability_dinov2_vitb14.csv": compute.f11_table(test, bins=5),
    }
    compute.write_results(repo / "registry" / "results", tables)
    made = make.run(["f3", "f4", "f11"], tmp_path / "out", repo_root=repo)
    assert len(made) == 3 and all(p.stat().st_size > 0 for p in made)


def test_results_file_changed_after_recording_stops_the_run(tmp_path):
    from triage.figures import compute
    import pandas as pd

    repo = tmp_path / "repo"
    compute.write_results(repo / "registry" / "results", {"f3_tradeoff_dinov2_vitb14.csv": pd.DataFrame({"threshold": [0.5], "miss_rate": [0.1], "miss_low": [0.05], "miss_high": [0.2], "referral_rate": [0.4], "referral_low": [0.3], "referral_high": [0.5]})})
    (repo / "registry" / "results" / "f3_tradeoff_dinov2_vitb14.csv").write_text("changed\n")
    with pytest.raises(make.MakeError, match="sha256"):
        make.run(["f3"], tmp_path / "out", repo_root=repo)


def test_unknown_figure_name_is_refused(fake_repo, tmp_path):
    with pytest.raises(make.MakeError, match="unknown"):
        make.run(["f99"], tmp_path / "out", repo_root=fake_repo)


def test_real_registry_f2_draws_unstamped(tmp_path):
    made = make.run(["f2"], tmp_path / "out", repo_root=REPO_ROOT)
    assert len(made) == 1 and made[0].stat().st_size > 0


def test_real_registry_f1_draws_unstamped(tmp_path):
    made = make.run(["f1"], tmp_path / "out", repo_root=REPO_ROOT)
    assert len(made) == 1 and made[0].stat().st_size > 0


def test_main_returns_nonzero_on_a_changed_file(fake_repo, tmp_path):
    csv = fake_repo / "registry" / "splits" / "f2_cancer_mix.csv"
    csv.write_text(csv.read_text() + "\n")
    code = make.main(["--repo-root", str(fake_repo), "--out", str(tmp_path / "out"), "f2"])
    assert code != 0


def test_no_personal_paths_in_the_make_module():
    text = (REPO_ROOT / "src" / "triage" / "figures" / "make.py").read_text()
    assert "/Users/" not in text and "/home/" not in text


def test_F1_title_does_not_call_the_set_aside_images_usable():
    import pandas as pd

    from triage.figures import make as mk

    df = pd.read_csv(REPO_ROOT / "registry" / "splits" / "f1_study_flow.csv")
    title = mk._f1_title(df)
    assert "8,702" in title
    assert "10,420" not in title
