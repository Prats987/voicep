"""Shared anti-spoofing gate for authentication flows.

Runs a fast heuristic liveness pre-filter when available, then the
pretrained AASIST spoof detector. The final decision is based on AASIST.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    from .audit_logger import log_anti_spoof_attempt
except ImportError:
    from audit_logger import log_anti_spoof_attempt

try:
    from .liveness_check import check_liveness
except ImportError:
    try:
        from liveness_check import check_liveness
    except ImportError:
        check_liveness = None

try:
    from .spoof_detector import detect_spoof
except Exception:
    try:
        from spoof_detector import detect_spoof
    except Exception:
        detect_spoof = None


@dataclass(frozen=True)
class AntiSpoofResult:
    passed: bool
    score: float
    reason: str
    stage: str


def _log_result(
    session_id: str,
    result: AntiSpoofResult,
    metadata: dict[str, str] | None = None,
) -> None:
    log_anti_spoof_attempt(
        session_id=session_id,
        spoof_score=result.score,
        is_real=result.passed,
        stage=result.stage,
        metadata=metadata,
    )


def check_anti_spoofing(
    audio_path: str | Path,
    use_prefilter: bool = True,
    session_id: str = "unknown",
) -> AntiSpoofResult:
    """Run anti-spoofing checks and return the final verdict."""
    path = Path(audio_path)

    if use_prefilter and check_liveness is not None:
        liveness = check_liveness(path)
        if not liveness.passed:
            result = AntiSpoofResult(
                passed=False,
                score=float(liveness.score),
                reason=liveness.reason,
                stage="liveness",
            )
            _log_result(session_id, result, metadata={"prefilter": "liveness"})
            return result

    if detect_spoof is None:
        result = AntiSpoofResult(
            passed=False,
            score=0.0,
            reason="AASIST unavailable — anti-spoofing rejected the request",
            stage="aasist_unavailable",
        )
        _log_result(session_id, result, metadata={"prefilter": "liveness" if use_prefilter else "none", "aasist": "unavailable"})
        return result

    try:
        is_real, score = detect_spoof(path)
    except Exception as exc:
        result = AntiSpoofResult(
            passed=False,
            score=0.0,
            reason=f"AASIST unavailable — anti-spoofing rejected the request ({exc})",
            stage="aasist_unavailable",
        )
        _log_result(
            session_id,
            result,
            metadata={"prefilter": "liveness" if use_prefilter else "none", "aasist": "fallback"},
        )
        return result

    if not is_real:
        result = AntiSpoofResult(
            passed=False,
            score=float(score),
            reason=f"AASIST classified the clip as spoof (score={score:.2f}).",
            stage="aasist",
        )
        _log_result(session_id, result, metadata={"prefilter": "liveness" if use_prefilter else "none"})
        return result

    result = AntiSpoofResult(
        passed=True,
        score=float(score),
        reason="AASIST classified the clip as real speech.",
        stage="aasist",
    )
    _log_result(session_id, result, metadata={"prefilter": "liveness" if use_prefilter else "none"})
    return result


__all__ = ["AntiSpoofResult", "check_anti_spoofing"]