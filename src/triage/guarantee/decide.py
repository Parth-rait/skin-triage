"""Decision order of plan.md 5.4. MONITOR is reachable only at step 6."""

from __future__ import annotations

import math

from triage.guarantee.threshold import group_threshold
from triage.records import CalibrationArtifact, Decision

N_MIN = 45  # plan.md 6.1: fewer calibration cancers than this refers everyone


def _safe_score(score: object) -> float | None:
    """The score as a float when it is finite, else None. Never raises."""
    try:
        value = float(score)  # type: ignore[arg-type]
    except Exception:
        return None
    return value if math.isfinite(value) else None


def _compare(score: float, threshold: float) -> bool:
    """Step 6: True means REFER (score >= threshold)."""
    return score >= threshold


def _refer_all_reason(artifact: CalibrationArtifact) -> str | None:
    if artifact.n_pos < N_MIN:
        return f"fewer than {N_MIN} calibration cancers (n_pos={artifact.n_pos}): refer everyone"
    if artifact.threshold is None:
        return "no threshold calibrated: refer everyone"
    if artifact.rule == "refer_all":
        return "calibration rule refer_all: refer everyone"
    if artifact.threshold == -math.inf:
        return "threshold is -inf (refer everyone)"
    return None


def _abstain(reason: str, score: float | None, artifact: CalibrationArtifact | None = None) -> Decision:
    return Decision(state="ABSTAIN", score=score, reasons=[reason], artifact=artifact)


def _decide(
    gate: str,
    score: float | None,
    group: str | None,
    artifacts: dict[str, CalibrationArtifact],
    pipeline_hash: str,
) -> Decision:
    safe = _safe_score(score)

    # Step 1 and 2: quality gate.
    if gate == "RETAKE":
        return Decision(state="RETAKE", score=safe, reasons=["quality gate: retake the photo"], artifact=None)
    if gate == "OUT_OF_SCOPE":
        return Decision(state="OUT_OF_SCOPE", score=safe, reasons=["quality gate: not a skin lesion"], artifact=None)
    if gate != "PASS":
        return _abstain(f"unrecognised gate value {gate!r}", safe)

    # Step 3: abstain on missing artifacts, hash mismatch or a bad score.
    if not artifacts:
        return _abstain("no calibration artifacts", safe)
    for artifact in artifacts.values():
        if artifact.pipeline_hash != pipeline_hash:
            return _abstain("pipeline_hash does not match the calibration artifact", safe, artifact)
        if artifact.threshold is not None and (math.isnan(artifact.threshold) or artifact.threshold == math.inf):
            return _abstain("calibration threshold is NaN or +inf", safe, artifact)
    if safe is None or not (0.0 <= safe <= 1.0):
        return _abstain("score is not a finite number in [0, 1]", safe)

    # Step 4: the group's artifact, or every artifact for an unknown or None group.
    known = group is not None and group in artifacts
    pool = {group: artifacts[group]} if known else dict(artifacts)
    for name, artifact in pool.items():
        reason = _refer_all_reason(artifact)
        if reason is not None:
            return Decision(state="REFER_ALL", score=safe, reasons=[f"group {name}: {reason}"], artifact=artifact)

    # Step 5: unknown or None group takes the lowest threshold.
    thresholds = {name: artifact.threshold for name, artifact in artifacts.items()}
    threshold = group_threshold(group, thresholds)
    chosen = artifacts[group] if known else min(artifacts.values(), key=lambda a: a.threshold)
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
    artifacts: dict[str, CalibrationArtifact],
    pipeline_hash: str,
) -> Decision:
    """Apply plan.md 5.4. Any unexpected exception returns ABSTAIN."""
    try:
        return _decide(gate, score, group, artifacts, pipeline_hash)
    except Exception as exc:
        return Decision(
            state="ABSTAIN",
            score=_safe_score(score),
            reasons=[f"internal error: {type(exc).__name__}"],
            artifact=None,
        )
