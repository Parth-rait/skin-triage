"""Task 14B stage 1b tests: compute for F3, F4, F11, F12 (ISIC) and F13 (MILK10k features), on SYNTHETIC scores only.

Rules under test:
- score files are read only through heads.read_scores, with the expected pipeline hash passed in;
- target score files (milk10k*, padufes20*, or rows whose dataset is a target) are refused until the tag prereg-v1
  exists (tested by name, by the rows' dataset, and with the tag present);
- negatives follow provisional decision 2026-12-21-16 (biopsy rule) wherever a referral rate is computed;
- F4 follows provisional decision 2026-12-23-17 (200 repeats, halves, exact expectation);
- F12 selects missed ISIC test CANCERS only, at the ISIC calibration threshold.
No real score is read here.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from triage.figures import compute
from triage.guarantee.threshold import tolerated_misses

HASH = "a" * 64
OTHER = "b" * 64


def _scores(n_pos: int, n_neg: int, seed: int, dataset: str = "isic2019", split: str = "test") -> pd.DataFrame:
    """Invented rows: cancers (y=1) with lower scores than negatives on average, one image per group."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_pos + n_neg):
        y = 1 if i < n_pos else 0
        rows.append({
            "image_id": f"img{seed}_{i}", "group": f"g{seed}_{i}", "split": split, "dataset": dataset,
            "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE",
            "confirmed": bool(y == 0 or i % 4 != 0),
            "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)),
            "pipeline_hash": HASH,
        })
    return pd.DataFrame(rows)


def _write(df: pd.DataFrame, path: Path) -> Path:
    df.to_parquet(path, index=False)
    return path


def _git_repo(path: Path, tag: bool) -> Path:
    path.mkdir(parents=True)
    run = lambda *a: subprocess.run(["git", "-C", str(path), *a], check=True, capture_output=True)  # noqa: E731
    run("init", "-q")
    run("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    if tag:
        _register(path)
    return path


# Loader: hash, name route, dataset route, tag route ---------------------------------------------

def _registered(tmp_path: Path, df: pd.DataFrame) -> Path:
    """Round 7: a scratch repository whose registered ISIC split lists these rows, with its recorded sha256."""
    import hashlib

    reg = tmp_path / "registry" / "splits"
    reg.mkdir(parents=True, exist_ok=True)
    csv = reg / "isic2019_source_seed0.csv"
    df[["image_id", "split"]].to_csv(csv, index=False)
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    (reg / "SHA256SUMS.txt").write_text(f"{digest}  isic2019_source_seed0.csv\n", encoding="utf-8")
    return tmp_path


def test_loader_reads_through_read_scores_with_the_expected_hash(tmp_path):
    df = _scores(5, 20, 1)
    path = _write(df, tmp_path / "isic_scores.parquet")
    table = compute.load_isic_scores(path, HASH, repo_root=_registered(tmp_path / "repo", df))
    assert len(table) == 25


def test_loader_refuses_a_wrong_expected_hash(tmp_path):
    path = _write(_scores(5, 20, 1), tmp_path / "isic_scores.parquet")
    with pytest.raises(ValueError, match="expected"):
        compute.load_isic_scores(path, OTHER, repo_root=tmp_path)


def test_loader_refuses_a_target_file_by_name_before_reading(tmp_path):
    missing = tmp_path / "milk10k_draw0_scores.parquet"  # never written: the name alone must refuse
    with pytest.raises(compute.ComputeError, match="prereg-v1"):
        compute.load_isic_scores(missing, HASH, repo_root=tmp_path)


def test_loader_refuses_padufes_by_name(tmp_path):
    path = _write(_scores(5, 20, 1), tmp_path / "padufes20_draw0_scores.parquet")
    with pytest.raises(compute.ComputeError, match="prereg-v1"):
        compute.load_isic_scores(path, HASH, repo_root=tmp_path)


def test_loader_refuses_target_rows_by_dataset_even_under_an_isic_name(tmp_path):
    df = pd.concat([_scores(5, 20, 1), _scores(5, 20, 2, dataset="milk10k")], ignore_index=True)
    path = _write(df, tmp_path / "isic_scores.parquet")
    with pytest.raises(compute.ComputeError, match="prereg-v1"):
        compute.load_isic_scores(path, HASH, repo_root=tmp_path)


def test_target_rows_are_allowed_only_with_the_prereg_tag(tmp_path):
    repo = _git_repo(tmp_path / "tagged", tag=True)
    df = _scores(5, 20, 3, dataset="milk10k")
    path = _write(df, tmp_path / "milk10k_draw0_scores.parquet")
    table = compute.load_isic_scores(path, HASH, repo_root=repo)
    assert len(table) == 25


def test_target_rows_refused_when_the_repo_has_no_tag(tmp_path):
    repo = _git_repo(tmp_path / "untagged", tag=False)
    path = _write(_scores(5, 20, 3, dataset="milk10k"), tmp_path / "milk10k_draw0_scores.parquet")
    with pytest.raises(compute.ComputeError, match="prereg-v1"):
        compute.load_isic_scores(path, HASH, repo_root=repo)


# Biopsy rule (decision 2026-12-21-16) and the threshold --------------------------------------------

def test_biopsy_rule_keeps_confirmed_cancers_and_all_negatives():
    df = _scores(10, 30, 4)
    rows = compute.biopsy_rows(df, "test")
    cancers = rows[rows.y == 1]
    assert cancers.confirmed.all()
    assert (rows.y == 0).sum() == 30


def test_calibration_threshold_uses_confirmed_cancers_only():
    calib = _scores(200, 0, 5, split="calib")
    unconfirmed = calib.copy()
    unconfirmed["confirmed"] = False
    assert compute.calibration_threshold(unconfirmed) == -math.inf  # refer everyone: no confirmed cancers
    assert math.isfinite(compute.calibration_threshold(calib))


def test_calibration_threshold_refers_everyone_under_n_min():
    calib = _scores(20, 0, 6, split="calib")  # 20 < n_min (45)
    assert compute.calibration_threshold(calib) == -math.inf


# F3 ----------------------------------------------------------------------------------------------

def test_f3_table_rates_and_intervals_are_consistent():
    test = _scores(120, 300, 7)
    table = compute.f3_table(test)
    assert {"threshold", "miss_rate", "miss_low", "miss_high", "referral_rate", "referral_low",
            "referral_high", "n_cancers", "n_negatives"} <= set(table.columns)
    assert (table.miss_low <= table.miss_rate).all() and (table.miss_rate <= table.miss_high).all()
    assert (table.referral_low <= table.referral_rate).all() and (table.referral_rate <= table.referral_high).all()
    # a higher threshold refers fewer and misses more
    assert (table.sort_values("threshold").miss_rate.diff().dropna() >= -1e-12).all()
    assert (table.sort_values("threshold").referral_rate.diff().dropna() <= 1e-12).all()


def test_f3_referral_is_taken_over_the_biopsy_rule_rows():
    test = _scores(50, 100, 8)
    t = 0.5
    table = compute.f3_table(test, grid=[t])
    rows = compute.biopsy_rows(test, "test")
    assert int(table.n_negatives.iloc[0]) == int((rows.y == 0).sum())
    assert float(table.referral_rate.iloc[0]) == pytest.approx(float((rows.score >= t).mean()))


# F4: decision 2026-12-23-17 -----------------------------------------------------------------------

def test_f4_halves_are_disjoint_and_have_200_repeats():
    calib = _scores(120, 300, 9, split="calib")
    test = _scores(120, 300, 10, split="test")
    table, summary = compute.f4_repeats(calib, test, repeats=200)
    assert len(table) == 200 and summary["n_repeats"] == 200
    assert {"repeat", "n_cal_cancers", "n_eval_cancers", "miss_rate", "referral_rate", "n_eval"} <= set(table.columns)


def test_f4_calibration_never_uses_the_evaluation_half(monkeypatch):
    calib = _scores(120, 300, 11, split="calib")
    test = _scores(120, 300, 12, split="test")
    seen = []
    real = compute.calibration_threshold

    def spy(cal):
        seen.append(set(cal.group))
        return real(cal)

    monkeypatch.setattr(compute, "calibration_threshold", spy)
    compute.f4_repeats(calib, test, repeats=5)
    # the biopsy-rule pool is the population of groups the halves divide (unconfirmed cancers are not in it)
    pool = set(compute._pool(calib, test)["group"])
    assert len(seen) == 5
    for groups in seen:
        assert groups <= pool
        assert abs(len(groups) - len(pool) / 2) <= 1  # a half of the pool, never the whole pool


def test_f4_expected_share_is_an_exact_distribution():
    # P(K = k) over k = 0..n_eval sums to 1 for every (n_cal, n_eval)
    for n_cal, n_eval in [(40, 30), (120, 115), (300, 210)]:
        r = tolerated_misses(n_cal)
        total = sum(compute.exact_miss_probability(k, n_cal, n_eval, r) for k in range(n_eval + 1))
        assert total == pytest.approx(1.0, abs=1e-9)


def test_f4_expected_share_matches_hand_case():
    # n_cal = 1, r = 0: the calibration threshold is its only cancer; each eval cancer is below it with prob 1/2
    assert compute.exact_miss_probability(0, 1, 1, 0) == pytest.approx(0.5)
    assert compute.exact_miss_probability(1, 1, 1, 0) == pytest.approx(0.5)


@pytest.mark.slow
def test_f4_exact_expectation_matches_exchangeable_simulation():
    # Scores drawn i.i.d. for every cancer: the halves are exchangeable by construction. One repeat per pool gives
    # independent Bernoulli trials; the empirical share above beta must match the exact expectation.
    n_cal, n_eval = 120, 110
    r = tolerated_misses(n_cal)
    beta = 0.05
    exact = sum(compute.exact_miss_probability(k, n_cal, n_eval, r)
                for k in range(n_eval + 1) if k / n_eval > beta)
    rng = np.random.default_rng(20261220)
    trials = 4000
    hits = 0
    for _ in range(trials):
        scores = rng.random(n_cal + n_eval)
        thr = np.sort(scores[:n_cal])[r]
        misses = int((scores[n_cal:] < thr).sum())
        hits += misses / n_eval > beta
    observed = hits / trials
    assert abs(observed - exact) < 0.03, (observed, exact)


# F11 ----------------------------------------------------------------------------------------------

def test_f11_bins_carry_intervals_and_counts():
    test = _scores(100, 400, 13)
    table = compute.f11_table(test, bins=5)
    assert {"dataset", "predicted", "observed", "low", "high", "n"} <= set(table.columns)
    assert (table.dataset == "isic2019").all()
    assert (table.low <= table.observed).all() and (table.observed <= table.high).all()
    assert int(table.n.sum()) == len(compute.biopsy_rows(test, "test"))


# F12 ----------------------------------------------------------------------------------------------

def test_f12_selects_cancers_only():
    test = _scores(60, 200, 14)
    thr = 0.5
    missed = compute.f12_missed(test, thr)
    assert (missed.subtype != "NONE").all()
    assert len(missed) == int(((compute.biopsy_rows(test, "test").y == 1)
                               & (compute.biopsy_rows(test, "test").score < thr)).sum())


def test_f12_negatives_are_never_taken_even_when_below_threshold():
    test = _scores(10, 200, 15)
    missed = compute.f12_missed(test, 1.1)  # every row is below the threshold
    assert set(missed.subtype) <= {"MEL"}


def test_f12_never_hides_a_miss_under_n_min():
    # ruling (review-14, round 2): a type with fewer than 45 cancers still shows and counts its misses
    test = _scores(20, 200, 16)
    test.loc[test.y == 1, "confirmed"] = True  # all 20 cancers are confirmed, so all 20 are in the rule
    cancers = test.index[test.y == 1]
    test.loc[cancers, "score"] = 0.9
    test.loc[cancers[:3], "score"] = 0.1  # exactly three misses at threshold 0.5
    counts = compute.f12_counts(test, 0.5)
    row = counts[counts.subtype == "MEL"].iloc[0]
    assert int(row.n_cancers) == 20
    assert int(row.n_missed) == 3
    assert bool(row.refer_all) is True  # the note is added; the misses are not removed
    assert len(compute.f12_missed(test, 0.5)) == 3


def test_f12_per_image_list_has_no_scores_of_negatives_and_no_extra_columns():
    test = _scores(60, 200, 17)
    missed = compute.f12_missed(test, 0.5)
    assert set(missed.columns) == {"image_id", "group", "subtype", "score"}


# F13 ----------------------------------------------------------------------------------------------

def test_f13_refuses_feature_tables_that_carry_scores(tmp_path):
    feats = pd.DataFrame({"image_id": ["a", "b"], "pipeline_hash": [HASH, HASH], "score": [0.1, 0.9],
                          "f0": [0.1, 0.2]})
    path = _write(feats, tmp_path / "milk10k_features.parquet")
    with pytest.raises(compute.ComputeError, match="score"):
        compute.load_features(path, HASH, repo_root=tmp_path)


def test_f13_umap_is_seeded_and_descriptive():
    pytest.importorskip("umap")
    rng = np.random.default_rng(0)
    feats = pd.DataFrame(rng.normal(size=(80, 6)), columns=[f"f{i}" for i in range(6)])
    feats.insert(0, "image_id", [f"i{i}" for i in range(80)])
    a = compute.umap_coordinates(feats, seed=compute.UMAP_SEED)
    b = compute.umap_coordinates(feats, seed=compute.UMAP_SEED)
    assert list(a.columns) == ["image_id", "umap1", "umap2"]
    assert np.allclose(a[["umap1", "umap2"]].to_numpy(), b[["umap1", "umap2"]].to_numpy())


def test_camera_counts_are_aggregate():
    cams = pd.Series(["dermoscopy"] * 7 + ["clinical"] * 3)
    counts = compute.camera_counts(cams)
    assert dict(zip(counts.camera, counts.n)) == {"dermoscopy": 7, "clinical": 3}
    assert set(counts.columns) == {"camera", "n"}


def test_no_personal_paths_in_compute():
    text = (Path(compute.__file__)).read_text()
    assert "/Users/" not in text and "/home/" not in text and "/scratch/" not in text


def _all_confirmed(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["confirmed"] = True
    return df


# Round 4 (review-14, statistics review rulings F-1 to F-7, F-9): red tests and golden tests -------------
#
# Golden values are worked out by hand, by exact Fraction arithmetic, or by brute-force enumeration in this
# file. None is copied from compute.py output. The reference code below is written from the spec (plan 3.4,
# decision 2026-12-23-17), not from compute.py.

import hashlib
import itertools
from fractions import Fraction
from math import comb


def _mixed(n_pos: int, n_neg: int, seed: int, split: str = "test", unconf_pos_every: int = 4,
           unconf_neg_every: int = 3) -> pd.DataFrame:
    """Invented ISIC rows, one image per group. Some cancers and some negatives are NOT biopsy-confirmed."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_pos + n_neg):
        y = 1 if i < n_pos else 0
        confirmed = (i % unconf_pos_every != 0) if y else (i % unconf_neg_every != 0)
        rows.append({
            "image_id": f"{split}{seed}_img{i}", "group": f"{split}{seed}_g{i}", "split": split,
            "dataset": "isic2019", "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE",
            "confirmed": bool(confirmed),
            "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)),
            "pipeline_hash": HASH,
        })
    return pd.DataFrame(rows)


def _ref_r(n: int, beta: Fraction = Fraction(1, 20), delta: Fraction = Fraction(1, 10)) -> int:
    """Largest r with P(Binomial(n, beta) <= r) <= delta, in exact arithmetic. -1 if no r exists."""
    best = -1
    for r in range(n + 1):
        p = sum(Fraction(comb(n, k)) * beta**k * (1 - beta) ** (n - k) for k in range(r + 1))
        if p > delta:
            break
        best = r
    return best


def _brute_distribution(n_cal: int, n_eval: int, r: int) -> dict:
    """Distribution of K (evaluation cancers below the calibration threshold), by enumerating every calibration
    subset of N = n_cal + n_eval cancers. Scores are their ranks 0..N-1, so there are no ties."""
    big_n = n_cal + n_eval
    counts: dict[int, int] = {}
    subsets = list(itertools.combinations(range(big_n), n_cal))
    for cal in subsets:
        thr = sorted(cal)[r]  # the (r+1)-th smallest calibration score
        k = sum(1 for i in range(big_n) if i not in cal and i < thr)
        counts[k] = counts.get(k, 0) + 1
    return {k: Fraction(v, len(subsets)) for k, v in counts.items()}


def _ref_expected_above(n_cal: int, n_eval: int, r: int, beta: Fraction = Fraction(1, 20)) -> Fraction:
    """P(K / n_eval > beta) from the negative hypergeometric law. Zero when no r exists (refer everyone)."""
    if r < 0:
        return Fraction(0)
    big_n = n_cal + n_eval
    total = Fraction(0)
    for k in range(n_eval + 1):
        if Fraction(k, n_eval) > beta:
            total += Fraction(comb(k + r, r) * comb(big_n - k - r - 1, n_cal - r - 1), comb(big_n, n_cal))
    return total


# F-5 golden: the exact distribution and the threshold ---------------------------------------------

@pytest.mark.parametrize("n_cal, n_eval", [(1, 1), (2, 3), (3, 4), (4, 2), (5, 5), (6, 3)])
def test_golden_exact_distribution_matches_brute_force_enumeration(n_cal, n_eval):
    for r in range(0, n_cal):
        brute = _brute_distribution(n_cal, n_eval, r)
        for k in range(n_eval + 1):
            got = compute.exact_miss_probability(k, n_cal, n_eval, r)
            assert got == pytest.approx(float(brute.get(k, Fraction(0))), abs=1e-12), (k, n_cal, n_eval, r)


def test_golden_tolerated_r_at_the_44_45_boundary():
    # 0.95^44 = 0.1047 > 0.10, so no r exists; 0.95^45 = 0.0994 <= 0.10, so r = 0 (hand-checked)
    assert _ref_r(44) == -1 and _ref_r(45) == 0
    assert compute.calibration_threshold(_scores(44, 0, 60, split="calib")) == -math.inf
    cal45 = _all_confirmed(_scores(45, 0, 61, split="calib"))
    assert math.isfinite(compute.calibration_threshold(cal45))
    assert compute.calibration_threshold(cal45) == pytest.approx(
        float(np.sort(cal45.loc[cal45.y == 1, "score"].to_numpy())[0]))  # r = 0: the smallest cancer score


def test_golden_threshold_takes_the_r_plus_first_smallest_on_100_distinct_scores():
    # 100 confirmed cancers with scores 0.001 .. 0.100. n = 100 gives r = 1 (hand-checked: P(<=0) = 0.0059,
    # P(<=1) = 0.0371 <= 0.10, P(<=2) = 0.1182 > 0.10), so the threshold is the 2nd smallest: 0.002.
    assert _ref_r(100) == 1
    calib = _all_confirmed(_scores(100, 0, 62, split="calib"))
    calib["score"] = np.arange(1, 101) / 1000.0
    assert compute.calibration_threshold(calib) == pytest.approx(0.002)


def test_golden_threshold_uses_the_registered_beta_and_delta():
    # 50 confirmed cancers with scores 0.1, 0.2, ..., 5.0: r = 0 at (0.05, 0.10) so the threshold is 0.1.
    # beta = 0.10 would give r = 1 (threshold 0.2); delta = 0.30 would give r = 1 too. The mutants must fail here.
    assert _ref_r(50) == 0
    assert _ref_r(50, beta=Fraction(1, 10)) == 1
    assert _ref_r(50, delta=Fraction(3, 10)) == 1
    calib = _all_confirmed(_scores(50, 0, 63, split="calib"))
    calib["score"] = np.arange(1, 51) / 10.0
    assert compute.calibration_threshold(calib) == pytest.approx(0.1)


def test_golden_one_image_per_group_in_calibration_uses_the_smallest_sha256(tmp_path):
    # 45 groups, two images each. The image with the smaller sha256 scores 0.8, the other 0.2.
    # One image per group gives 45 cancers all at 0.8, so the threshold is 0.8 (r = 0).
    rows = []
    for g in range(45):
        ids = [f"g{g}_a", f"g{g}_b"]
        smaller = min(ids, key=lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest())
        for img in ids:
            rows.append({"image_id": img, "group": f"g{g}", "split": "calib", "dataset": "isic2019",
                         "usable_for": "all", "y": 1, "subtype": "MEL", "confirmed": True,
                         "score": 0.8 if img == smaller else 0.2, "pipeline_hash": HASH})
    calib = pd.DataFrame(rows)
    assert compute.calibration_threshold(calib) == pytest.approx(0.8)


# F-5 golden: F3 with ties, unconfirmed negatives ----------------------------------------------------

def test_golden_f3_at_a_threshold_equal_to_scores_hand_counted():
    # Cancers: 0.1, 0.5, 0.5, 0.9 (all confirmed). Negatives: 0.5, 0.2 (unconfirmed), 0.6. Seven rows.
    # At t = 0.5: misses are cancers strictly below 0.5 = 1 (score 0.1); referrals are scores >= 0.5 =
    # 0.5, 0.5, 0.9 (cancers) and 0.5, 0.6 (negatives) = 5 of 7, including the unconfirmed negative's rule
    # (all negatives count). Negatives in the denominator: 3.
    rows = []
    cancers = [0.1, 0.5, 0.5, 0.9]
    negatives = [(0.5, True), (0.2, False), (0.6, True)]
    for i, s in enumerate(cancers):
        rows.append({"image_id": f"c{i}", "group": f"c{i}", "split": "test", "dataset": "isic2019",
                     "usable_for": "all", "y": 1, "subtype": "MEL", "confirmed": True, "score": s,
                     "pipeline_hash": HASH})
    for i, (s, conf) in enumerate(negatives):
        rows.append({"image_id": f"n{i}", "group": f"n{i}", "split": "test", "dataset": "isic2019",
                     "usable_for": "all", "y": 0, "subtype": "NONE", "confirmed": conf, "score": s,
                     "pipeline_hash": HASH})
    table = compute.f3_table(pd.DataFrame(rows), grid=[0.5])
    row = table.iloc[0]
    assert int(row.n_cancers) == 4 and int(row.misses) == 1 and row.miss_rate == pytest.approx(0.25)
    assert int(row.n_negatives) == 3
    assert int(row.referrals) == 5 and row.referral_rate == pytest.approx(5 / 7)


# F-5 golden: F4 by hand -------------------------------------------------------------------------------

def test_golden_f4_all_confirmed_cancers_split_60_60_and_hand_values():
    # 120 confirmed cancers, no negatives: every repeat splits 60/60 and calibration has r = 0 (0.95^60 = 0.046).
    # The expected share of repeats above 5% is P(K >= 4) = (60*59*58*57)/(120*119*118*117), exactly.
    calib = _all_confirmed(_scores(60, 0, 64, split="calib"))
    test = _all_confirmed(_scores(60, 0, 65, split="test"))
    table, summary = compute.f4_repeats(calib, test, repeats=5)
    hand = Fraction(60 * 59 * 58 * 57, 120 * 119 * 118 * 117)
    assert (table.n_cal_cancers == 60).all() and (table.n_eval_cancers == 60).all()
    assert table.expected_above_beta.to_numpy() == pytest.approx(float(hand), abs=1e-12)
    assert table.design_above_beta.to_numpy() == pytest.approx(0.95**60, abs=1e-12)
    assert summary["expected_share_above_beta"] == pytest.approx(float(hand), abs=1e-12)


def test_golden_f4_tied_cancer_scores_are_counted_and_never_missed():
    # Every cancer scores 0.5, so the threshold is 0.5 and a cancer AT the threshold is referred, not missed.
    calib = _all_confirmed(_scores(60, 0, 66, split="calib"))
    test = _all_confirmed(_scores(60, 0, 67, split="test"))
    calib["score"] = 0.5
    test["score"] = 0.5
    table, summary = compute.f4_repeats(calib, test, repeats=3)
    assert (table.misses == 0).all() and (table.miss_rate == 0).all()
    assert summary["tied_cancer_scores"] == 120  # all 120 pool cancers share one score value


def test_f1_tied_cancer_count_is_zero_without_ties():
    calib = _all_confirmed(_scores(60, 0, 68, split="calib"))
    test = _all_confirmed(_scores(60, 0, 69, split="test"))
    calib["score"] = (np.arange(len(calib)) + 0.5) / len(calib)
    test["score"] = (np.arange(len(test)) + 0.25) / len(test)
    _, summary = compute.f4_repeats(calib, test, repeats=1)
    assert summary["tied_cancer_scores"] == 0


def test_f4_design_share_is_the_exact_binomial_chance_at_most_ten_percent():
    calib = _mixed(120, 60, 70, split="calib")
    test = _mixed(120, 60, 71, split="test")
    table, summary = compute.f4_repeats(calib, test, repeats=20)
    assert {"design_above_beta", "expected_above_beta"} <= set(table.columns)
    assert ((table.design_above_beta >= 0) & (table.design_above_beta <= 0.10 + 1e-12)).all()
    assert "design_share_above_beta" in summary
    assert summary["design_share_above_beta"] == pytest.approx(table.design_above_beta.mean())


@pytest.mark.parametrize("repeat_count", [6])
def test_golden_f4_repeats_match_an_independent_reference(repeat_count):
    # Reference: groups sorted, shuffled with SeedSequence([20261220, 4, r]), first half calibration (spec, decision
    # 2026-12-23-17). Thresholds, misses and expectations are recomputed here in exact arithmetic.
    calib = _mixed(120, 60, 72, split="calib")
    test = _mixed(120, 60, 73, split="test")
    table, _ = compute.f4_repeats(calib, test, repeats=repeat_count)
    pool = pd.concat([calib, test], ignore_index=True)
    pool = pool[(pool.y == 0) | pool.confirmed].reset_index(drop=True)
    groups = sorted(pool.group.unique())
    for r in range(repeat_count):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, 4, r]))
        perm = rng.permutation(len(groups))
        cal_groups = {groups[i] for i in perm[: len(groups) // 2]}
        cal = pool[pool.group.isin(cal_groups)]
        ev = pool[~pool.group.isin(cal_groups)]
        cal_c = cal[(cal.y == 1) & cal.confirmed]
        ev_c = ev[(ev.y == 1) & ev.confirmed]
        n_c, n_e = len(cal_c), len(ev_c)
        rr = _ref_r(n_c)
        thr = float(np.sort(cal_c.score.to_numpy())[rr]) if rr >= 0 else -math.inf
        misses = int((ev_c.score < thr).sum()) if rr >= 0 else 0
        row = table.iloc[r]
        assert int(row.n_cal_cancers) == n_c and int(row.n_eval_cancers) == n_e, r
        assert int(row.misses) == misses, r
        assert row.miss_rate == pytest.approx(misses / n_e, abs=1e-12), r
        assert row.referral_rate == pytest.approx(float((ev.score >= thr).mean()), abs=1e-12), r
        assert row.expected_above_beta == pytest.approx(float(_ref_expected_above(n_c, n_e, rr)), abs=1e-9), r


@pytest.mark.parametrize("pool_seed", [74, 75])
def test_golden_f4_halves_follow_the_seeded_group_shuffle(pool_seed):
    # Killing: the stream number, the root seed, shuffling images instead of groups, and reversed group order.
    calib = _mixed(60, 30, pool_seed, split="calib")
    test = _mixed(60, 30, pool_seed + 100, split="test")
    seen = []
    real = compute.calibration_threshold

    def spy(cal):
        seen.append(frozenset(cal.group))
        return real(cal)

    import pytest as _pt
    mp = _pt.MonkeyPatch()
    mp.setattr(compute, "calibration_threshold", spy)
    try:
        compute.f4_repeats(calib, test, repeats=4)
    finally:
        mp.undo()
    pool = pd.concat([calib, test], ignore_index=True)
    pool = pool[(pool.y == 0) | pool.confirmed]
    groups = sorted(pool.group.unique())
    for r, got in enumerate(seen):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, 4, r]))
        perm = rng.permutation(len(groups))
        want = frozenset(groups[i] for i in perm[: len(groups) // 2])
        assert got == want, r


def test_golden_f4_splits_group_by_group_when_image_and_group_orders_differ():
    # Image ids sort in the reverse order of their groups, so shuffling images would pick other rows.
    calib = _mixed(60, 30, 76, split="calib")
    test = _mixed(60, 30, 77, split="test")
    calib["image_id"] = ["z" + str(i) for i in range(len(calib))]
    test["image_id"] = ["y" + str(i) for i in range(len(test))]
    seen = []
    real = compute.calibration_threshold
    mp = pytest.MonkeyPatch()
    mp.setattr(compute, "calibration_threshold", lambda cal: (seen.append(frozenset(cal.group)), real(cal))[1])
    try:
        compute.f4_repeats(calib, test, repeats=2)
    finally:
        mp.undo()
    pool = pd.concat([calib, test], ignore_index=True)
    pool = pool[(pool.y == 0) | pool.confirmed]
    groups = sorted(pool.group.unique())
    for r, got in enumerate(seen):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, 4, r]))
        perm = rng.permutation(len(groups))
        assert got == frozenset(groups[i] for i in perm[: len(groups) // 2]), r


def test_golden_f4_pool_holds_calibration_and_test_cancers_and_no_unconfirmed_cancer():
    calib = _mixed(30, 20, 78, split="calib")
    test = _mixed(25, 15, 79, split="test")
    pool = compute._pool(calib, test)
    assert int((pool.y == 1).sum()) == int(((calib.y == 1) & calib.confirmed).sum()
                                          + ((test.y == 1) & test.confirmed).sum())
    assert int((pool.y == 0).sum()) == int((calib.y == 0).sum() + (test.y == 0).sum())


def test_golden_f3_keeps_unconfirmed_negatives_in_the_referral_rate():
    test = _mixed(40, 30, 80, split="test")
    rows = compute.biopsy_rows(test, "test")
    assert int((rows.y == 0).sum()) == 30
    assert int((rows.y == 1).sum()) == int(((test.y == 1) & test.confirmed).sum())


# F11 golden ---------------------------------------------------------------------------------------------

def test_golden_f11_predicted_is_the_bin_mean_not_the_minimum():
    # Eight negatives with scores 0.1 .. 0.4 and 0.6 .. 0.9: two quantile bins of four rows each.
    scores = [0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9]
    rows = [{"image_id": f"i{i}", "group": f"g{i}", "split": "test", "dataset": "isic2019", "usable_for": "all",
             "y": 0, "subtype": "NONE", "confirmed": True, "score": s, "pipeline_hash": HASH}
            for i, s in enumerate(scores)]
    table = compute.f11_table(pd.DataFrame(rows), bins=2)
    assert list(table.n) == [4, 4]
    assert table.predicted.to_numpy() == pytest.approx([0.25, 0.75])


def test_f11_refuses_fewer_than_two_bins():
    test = _scores(20, 0, 81)
    test["score"] = 0.5  # every score equal: quantile bins collapse to one
    with pytest.raises(compute.ComputeError, match="bin"):
        compute.f11_table(test, bins=5)


# F12 golden (never hides a miss under n_min is already tested) ------------------------------------------

# F-2: refuse rows from other datasets (never dropped silently) ------------------------------------------

def test_biopsy_rows_refuses_rows_from_another_dataset():
    df = pd.concat([_scores(5, 20, 90), _scores(5, 20, 91, dataset="milk10k")], ignore_index=True)
    with pytest.raises(compute.ComputeError, match="milk10k"):
        compute.biopsy_rows(df, "test")


def test_f4_refuses_target_rows_in_its_pool():
    calib = _scores(120, 300, 92, split="calib")
    test = _scores(10, 10, 93, dataset="milk10k", split="test")
    with pytest.raises(compute.ComputeError, match="milk10k"):
        compute.f4_repeats(calib, test, repeats=1)


# F-3: the feature allowlist -----------------------------------------------------------------------------

def test_f13_refuses_any_column_outside_the_allowlist(tmp_path):
    feats = pd.DataFrame({"image_id": ["a", "b"], "pipeline_hash": [HASH, HASH], "archive": ["x", "x"],
                          "f0": [0.1, 0.2], "age_band": ["old", "young"]})
    path = _write(feats, tmp_path / "milk10k_features.parquet")
    with pytest.raises(compute.ComputeError, match="age_band"):
        compute.load_features(path, HASH, repo_root=tmp_path)


def test_f13_allowlist_accepts_image_hash_archive_and_feature_columns(tmp_path):
    feats = pd.DataFrame({"image_id": ["a", "b"], "pipeline_hash": [HASH, HASH], "archive": ["x", "x"],
                          "f0": [0.1, 0.2], "f1": [0.3, 0.4]})
    path = _write(feats, tmp_path / "isic_features.parquet")
    assert len(compute.load_features(path, HASH, repo_root=tmp_path)) == 2


# F-7: the target name check looks anywhere in the file name -------------------------------------------

def test_target_name_is_refused_wherever_it_appears_in_the_file_name(tmp_path):
    missing = tmp_path / "isic_copy_of_milk10k_draw0_scores.parquet"  # never written: the name alone refuses
    with pytest.raises(compute.ComputeError, match="prereg-v1"):
        compute.load_isic_scores(missing, HASH, repo_root=tmp_path)


# F-6: beta and delta come from load_study(), not from defaults ----------------------------------------

def test_threshold_reads_beta_and_delta_from_the_study_config(monkeypatch):
    cfg = compute.load_study().model_copy(update={"beta": 0.10})
    monkeypatch.setattr(compute, "load_study", lambda *a, **k: cfg)
    calib = _all_confirmed(_scores(50, 0, 94, split="calib"))
    calib["score"] = np.arange(1, 51) / 10.0
    # beta = 0.10 gives r = 1 (hand-checked: P(Bin(50, 0.10) <= 1) = 0.0338, P(<= 2) = 0.1117 > 0.10), so the 2nd value
    assert compute.calibration_threshold(calib) == pytest.approx(0.2)


def test_f4_reads_delta_from_the_study_config(monkeypatch):
    cfg = compute.load_study().model_copy(update={"delta": 0.30})
    monkeypatch.setattr(compute, "load_study", lambda *a, **k: cfg)
    calib = _all_confirmed(_scores(60, 0, 95, split="calib"))
    test = _all_confirmed(_scores(60, 0, 96, split="test"))
    table, _ = compute.f4_repeats(calib, test, repeats=1)
    # delta = 0.30 gives r = 1 for 60 calibration cancers (P(<=1) = 0.1 + ... <= 0.30), so the design share changes
    assert table.design_above_beta.iloc[0] == pytest.approx(
        sum(comb(60, k) * 0.05**k * 0.95 ** (60 - k) for k in range(2)), abs=1e-12)


def _register(path: Path) -> None:
    """A full registration record (review-15 ruling 9): annotated tag, anchor with its fields, prereg without DRAFT."""
    def g(*a):
        subprocess.run(["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True,
                       capture_output=True)
    (path / "registry" / "decisions").mkdir(parents=True, exist_ok=True)
    (path / "registry" / "prereg.md").write_text("# Pre-registration\n", encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "prereg")
    head = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    g("tag", "-a", "prereg-v1", "-m", "registration", head)
    (path / "registry" / "decisions" / "prereg-anchor.txt").write_text(
        f"{head}\nregistration-id: test\nregistration-date: 2026-12-23\n", encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "anchor")
