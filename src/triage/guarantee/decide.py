"""Decision order of plan.md 5.4. MONITOR is reachable only at step 6.

Inputs are checked for exact types before use. Subclasses, forged dunder methods and
lying containers are refused with ABSTAIN rather than trusted."""

from __future__ import annotations

import math

import numpy as np

from triage.guarantee.threshold import group_threshold, tolerated_misses
from triage.records import CalibrationArtifact, Decision

N_MIN = 45  # plan.md 6.1: fewer calibration cancers than this refers everyone


def _real_score(score: object) -> float | None:
    """The score as a float when it is an exact int or float, or a numpy integer or floating
    scalar, and finite. Anything else (bool, str, float subclasses, objects) gives None.
    float() is only called after the type check."""
    if type(score) is int or type(score) is float:
        accepted = True
    elif isinstance(score, (np.floating, np.integer)) and type(score).__module__ == "numpy":
        accepted = True
    else:
        accepted = False
    if not accepted:
        return None
    try:
        value = float(score)  # type: ignore[arg-type]
    except (OverflowError, ValueError, TypeError):
        return None
    return value if math.isfinite(value) else None


def _threshold_in_range(threshold: object) -> bool:
    """None and -inf (refer everyone) are allowed; any other threshold must lie in [0, 1]."""
    if threshold is None or threshold == -math.inf:
        return True
    return 0.0 <= threshold <= 1.0  # NaN and +inf fail this comparison


def _compare(score: float, threshold: float) -> bool:
    """Step 6: True means REFER (score >= threshold)."""
    return score >= threshold


def _refer_all_reason(artifact: CalibrationArtifact) -> str | None:
    if artifact.n_pos < N_MIN:
        return f"fewer than {N_MIN} calibration cancers (n_pos={artifact.n_pos}): refer everyone"
    if artifact.threshold is None or artifact.threshold == -math.inf:
        return "no finite threshold calibrated (None or -inf): refer everyone"
    if artifact.rule == "refer_all":
        return "calibration rule refer_all: refer everyone"
    return None


def _artifact_problem(
    key: str | None, artifact: CalibrationArtifact, pipeline_hash: str, beta: float, delta: float
) -> str | None:
    """Step 3 consistency checks for one artifact. Returns the ABSTAIN reason, or None."""
    mismatch = f"artifact inconsistent: key {key!r} does not match group {artifact.group!r}"
    if key is None:
        if artifact.group is not None:
            return mismatch
    elif type(artifact.group) is not str or key != artifact.group:
        return mismatch
    if type(artifact.pipeline_hash) is not str or artifact.pipeline_hash == "":
        return "artifact pipeline_hash must be a non-empty str"
    if artifact.pipeline_hash != pipeline_hash:
        return "pipeline_hash does not match the calibration artifact"
    if artifact.beta != beta or artifact.delta != delta:
        return "artifact inconsistent: beta or delta differs from the decide arguments"
    if artifact.rule == "order_statistic" and artifact.tolerated != tolerated_misses(artifact.n_pos, beta, delta):
        return f"artifact inconsistent: tolerated {artifact.tolerated} does not match n_pos {artifact.n_pos}"
    if not _threshold_in_range(artifact.threshold):
        return f"artifact inconsistent: threshold {artifact.threshold!r} is outside [0, 1]"
    return None


def _abstain(reason: str, score: float | None, artifact: CalibrationArtifact | None = None) -> Decision:
    return Decision(state="ABSTAIN", score=score, reasons=[reason], artifact=artifact)


def _decide(
    gate: object,
    score: object,
    group: object,
    artifacts: object,
    pipeline_hash: object,
    beta: float,
    delta: float,
) -> Decision:
    safe = _real_score(score)

    # Step 1 and 2: quality gate. The gate must be an exact str before any comparison.
    if type(gate) is not str:
        return _abstain("unrecognised gate value", safe)
    if gate == "RETAKE":
        return Decision(state="RETAKE", score=safe, reasons=["quality gate: retake the photo"], artifact=None)
    if gate == "OUT_OF_SCOPE":
        return Decision(state="OUT_OF_SCOPE", score=safe, reasons=["quality gate: not a skin lesion"], artifact=None)
    if gate != "PASS":
        return _abstain(f"unrecognised gate value {gate!r}", safe)

    # Step 3: abstain on missing or inconsistent inputs, artifacts or a bad score.
    if type(pipeline_hash) is not str or pipeline_hash == "":
        return _abstain("pipeline_hash must be a non-empty str", safe)
    if group is not None and type(group) is not str:
        return _abstain("group must be None or an exact str", safe)
    if not (0.0 < beta < 1.0 and 0.0 < delta < 1.0):
        return _abstain("beta and delta must lie in (0, 1)", safe)
    if type(artifacts) is not dict:
        return _abstain("artifacts must be an exact dict", safe)

    # One snapshot of the mapping. Only this snapshot is used from here on, so a dict
    # subclass or a lying method cannot change what is validated and what is looked up.
    items = list(dict.items(artifacts))
    for key, value in items:
        if key is not None and type(key) is not str:
            return _abstain("artifact keys must be None or an exact str", safe)
        if type(value) is not CalibrationArtifact:
            return _abstain("artifact values must be CalibrationArtifact", safe)
    snap: dict[str | None, CalibrationArtifact] = dict(items)

    if not snap:
        return _abstain("no calibration artifacts", safe)
    if None in snap and len(snap) > 1:
        return _abstain("artifact set mixes ungrouped and grouped", safe)
    for key, artifact in snap.items():
        problem = _artifact_problem(key, artifact, pipeline_hash, beta, delta)
        if problem is not None:
            return _abstain(problem, safe, artifact)
    if safe is None or not (0.0 <= safe <= 1.0):
        return _abstain("score is not a finite int or float in [0, 1]", safe)

    # Step 4: the group's artifact, or every artifact for an unknown or None group.
    known = group is not None and group in snap
    pool = {group: snap[group]} if known else dict(snap)
    for name, artifact in pool.items():
        reason = _refer_all_reason(artifact)
        if reason is not None:
            return Decision(state="REFER_ALL", score=safe, reasons=[f"group {name}: {reason}"], artifact=artifact)

    # Step 5: unknown or None group takes the lowest threshold.
    thresholds = {name: artifact.threshold for name, artifact in snap.items()}
    threshold = group_threshold(group, thresholds)
    chosen = snap[group] if known else min(snap.values(), key=lambda a: a.threshold)
    reasons: list[str] = []
    if not known:
        reasons.append("group unknown: lowest threshold used")

    # Step 6: the only place MONITOR can come from.
    refer = _compare(safe, threshold)
    if refer:
        reasons.append(f"score {safe} >= threshold {threshold}: refer")
        return Decision(state="REFER", score=safe, reasons=reasons, artifact=chosen)
    reasons.append(f"score {safe} < threshold {threshold}: monitor")
    return Decision(state="MONITOR", score=safe, reasons=reasons, artifact=chosen)


def decide(
    gate: str,
    score: float | None,
    group: str | None,
    artifacts: dict[str | None, CalibrationArtifact],
    pipeline_hash: str,
    beta: float = 0.05,
    delta: float = 0.10,
) -> Decision:
    """Apply plan.md 5.4. Any unexpected exception returns ABSTAIN with score None."""
    try:
        return _decide(gate, score, group, artifacts, pipeline_hash, beta, delta)
    except Exception as exc:
        try:
            return Decision(
                state="ABSTAIN",
                score=None,
                reasons=[f"internal error: {type(exc).__name__}"],
                artifact=None,
            )
        except Exception:
            return Decision(state="ABSTAIN", score=None, reasons=["internal error"], artifact=None)
