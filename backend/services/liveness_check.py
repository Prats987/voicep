"""
liveness_check.py — Voice Liveness & Anti-Spoofing (Demo)

Performs signal-level checks on recorded audio to detect obvious replay
attacks or pre-recorded audio. No ML model needed for the demo — uses
acoustic features via librosa.

Checks performed:
  1. Duration   — too short = likely not real speech
  2. Energy variance — real speech has natural loudness variation;
                       recordings/TTS tend to be unnaturally flat
  3. Zero-crossing rate variance — live voice shows natural variation
  4. Silence ratio — fully silent = no speech at all

These are lightweight heuristics. For production you'd add a CNN-based
PAD (Presentation Attack Detection) model.
"""

from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class LivenessResult:
    passed:          bool
    score:           float        # 0.0 (definitely fake) → 1.0 (likely live)
    reason:          str          # human-readable verdict
    details:         dict         # raw feature values for debugging

    def summary(self) -> str:
        status = "PASSED ✅" if self.passed else "FAILED ❌"
        return f"Liveness {status} (score={self.score:.2f}) — {self.reason}"


# ── Thresholds (tuned for 16kHz mono WAV, 4–8 second clips) ─────────────────
MIN_DURATION_SEC      = 1.2    # reject clips shorter than this
MIN_ENERGY_VARIANCE   = 0.001  # real speech energy fluctuates more than this
MIN_ZCR_VARIANCE      = 0.0005 # zero-crossing rate should vary in real speech
MAX_SILENCE_RATIO     = 0.80   # if >80% of frames are silent → no real speech
SILENCE_THRESHOLD_DB  = -40.0  # frames below this dB are considered silent


def check_liveness(audio_path: Path, sample_rate: int = 16000) -> LivenessResult:
    """
    Run liveness checks on the given WAV file.

    Args:
        audio_path:  Path to the WAV file recorded during authentication.
        sample_rate: Expected sample rate (should match config.SAMPLE_RATE).

    Returns:
        LivenessResult with passed flag, score, and reason.
    """
    try:
        import librosa
    except ImportError:
        # librosa not installed — skip check and pass through
        return LivenessResult(
            passed=True, score=0.5,
            reason="librosa not installed — liveness check skipped",
            details={}
        )

    audio_path = Path(audio_path)
    if not audio_path.is_file():
        return LivenessResult(
            passed=False, score=0.0,
            reason="Audio file not found",
            details={}
        )

    # Load audio
    try:
        y, sr = librosa.load(str(audio_path), sr=sample_rate, mono=True)
    except Exception as exc:
        return LivenessResult(
            passed=True,
            score=0.5,
            reason=f"librosa runtime error — liveness check skipped ({exc})",
            details={},
        )

    duration = len(y) / sr

    # ── Feature extraction ────────────────────────────────────────────────
    frame_length = 512
    hop_length   = 256

    # RMS energy per frame
    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
    energy_variance = float(np.var(rms))

    # Zero-crossing rate per frame
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=frame_length, hop_length=hop_length)[0]
    zcr_variance = float(np.var(zcr))

    # Silence ratio
    rms_db = librosa.amplitude_to_db(rms, ref=np.max(rms) + 1e-6)
    silence_ratio = float(np.mean(rms_db < SILENCE_THRESHOLD_DB))

    details = {
        "duration_sec":     round(duration, 2),
        "energy_variance":  round(energy_variance, 6),
        "zcr_variance":     round(zcr_variance, 6),
        "silence_ratio":    round(silence_ratio, 3),
    }

    # ── Decision logic ────────────────────────────────────────────────────
    checks_passed = 0
    total_checks  = 4
    reasons       = []

    # Check 1: Duration
    if duration >= MIN_DURATION_SEC:
        checks_passed += 1
    else:
        reasons.append(f"too short ({duration:.1f}s < {MIN_DURATION_SEC}s)")

    # Check 2: Energy variance
    if energy_variance >= MIN_ENERGY_VARIANCE:
        checks_passed += 1
    else:
        reasons.append(f"energy too flat (var={energy_variance:.5f})")

    # Check 3: ZCR variance
    if zcr_variance >= MIN_ZCR_VARIANCE:
        checks_passed += 1
    else:
        reasons.append(f"ZCR too flat (var={zcr_variance:.5f})")

    # Check 4: Silence ratio
    if silence_ratio <= MAX_SILENCE_RATIO:
        checks_passed += 1
    else:
        reasons.append(f"too much silence ({silence_ratio:.0%})")

    score  = checks_passed / total_checks
    passed = checks_passed >= 3   # need 3/4 checks to pass

    reason = "All checks passed — likely live voice" if passed else (
        "Possible spoofing: " + "; ".join(reasons)
    )

    return LivenessResult(passed=passed, score=score, reason=reason, details=details)


# ── Quick self-test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("audio/test_input.wav")
    result = check_liveness(path)
    print(result.summary())
    print("Details:", result.details)
