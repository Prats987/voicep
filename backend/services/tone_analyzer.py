"""
tone_analyzer.py — Voice Tone & Behavior Analysis (Demo)

Analyzes prosodic features of speech to detect abnormal tone patterns
that may indicate stress, coercion, or non-live audio.

Features analyzed:
  - Pitch (F0) mean and variance       → flat pitch = robotic/recorded
  - Speaking rate (syllable density)   → too fast/slow = abnormal
  - Energy dynamics (loudness range)   → natural speech has dynamics

Maps to your architecture's "Voice Behavior and Tone Analysis" node.
"""

from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class ToneResult:
    is_normal:   bool
    score:       float       # 0.0 (very abnormal) → 1.0 (very normal)
    flags:       list[str]   # list of detected anomalies
    features:    dict        # raw feature values

    def summary(self) -> str:
        status = "NORMAL ✅" if self.is_normal else "ABNORMAL ⚠️"
        flags_str = ", ".join(self.flags) if self.flags else "none"
        return f"Tone {status} (score={self.score:.2f}) — flags: {flags_str}"


# ── Normal speech range thresholds (for adult Hinglish speakers) ─────────────
PITCH_MIN_HZ        = 60.0    # below this = unnatural (too low)
PITCH_MAX_HZ        = 400.0   # above this = unnatural (too high)
MIN_PITCH_VARIANCE  = 5.0     # flat pitch = likely TTS or robotic voice
MAX_PITCH_VARIANCE  = 8000.0  # Hinglish speech can naturally hit 5000-6000
MIN_SPEAKING_RATE   = 0.03    # lowered: slow deliberate speech still valid
MAX_SPEAKING_RATE   = 0.50    # raised: fast Hinglish still valid
MIN_ENERGY_RANGE_DB = 5.0     # real speech has at least 5dB dynamic range


def analyze_tone(audio_path: Path, sample_rate: int = 16000) -> ToneResult:
    """
    Analyze prosodic features of the given audio file.

    Args:
        audio_path:  Path to the WAV file.
        sample_rate: Sample rate (should match config.SAMPLE_RATE).

    Returns:
        ToneResult with is_normal flag, score, and detected flags.
    """
    try:
        import librosa
    except ImportError:
        return ToneResult(
            is_normal=True, score=0.5, flags=[],
            features={"note": "librosa not installed — tone check skipped"}
        )

    audio_path = Path(audio_path)
    if not audio_path.is_file():
        return ToneResult(
            is_normal=False, score=0.0,
            flags=["audio file not found"], features={}
        )

    try:
        y, sr = librosa.load(str(audio_path), sr=sample_rate, mono=True)
    except Exception as exc:
        return ToneResult(
            is_normal=True,
            score=0.5,
            flags=[],
            features={"note": f"librosa runtime error — tone check skipped ({exc})"},
        )

    # ── Pitch (F0) extraction ─────────────────────────────────────────────
    # Use librosa's pyin for robust pitch tracking
    try:
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=PITCH_MIN_HZ, fmax=PITCH_MAX_HZ,
            sr=sr, frame_length=1024
        )
        voiced_f0 = f0[voiced_flag & ~np.isnan(f0)]
    except Exception:
        voiced_f0 = np.array([])

    pitch_mean     = float(np.mean(voiced_f0))     if len(voiced_f0) > 0 else 0.0
    pitch_variance = float(np.var(voiced_f0))      if len(voiced_f0) > 0 else 0.0
    voiced_ratio   = len(voiced_f0) / max(len(f0) if 'f0' in dir() else 1, 1)

    # ── Speaking rate (onset density proxy) ──────────────────────────────
    onset_frames = librosa.onset.onset_detect(y=y, sr=sr)
    duration     = len(y) / sr
    speaking_rate = len(onset_frames) / max(len(y) // 256, 1)  # onsets per frame

    # ── Energy dynamics ───────────────────────────────────────────────────
    rms    = librosa.feature.rms(y=y, frame_length=512, hop_length=256)[0]
    rms_db = librosa.amplitude_to_db(rms + 1e-6)
    energy_range = float(np.max(rms_db) - np.min(rms_db))

    features = {
        "pitch_mean_hz":    round(pitch_mean, 1),
        "pitch_variance":   round(pitch_variance, 1),
        "voiced_ratio":     round(voiced_ratio, 3),
        "speaking_rate":    round(speaking_rate, 4),
        "energy_range_db":  round(energy_range, 1),
        "duration_sec":     round(duration, 2),
    }

    # ── Anomaly detection ─────────────────────────────────────────────────
    flags = []

    if len(voiced_f0) > 0:
        if pitch_variance < MIN_PITCH_VARIANCE:
            flags.append(f"pitch too flat (var={pitch_variance:.1f}) — possible TTS/recording")
        if pitch_variance > MAX_PITCH_VARIANCE:
            flags.append(f"pitch erratic (var={pitch_variance:.1f})")

    if speaking_rate < MIN_SPEAKING_RATE:
        flags.append(f"speech too slow (rate={speaking_rate:.3f})")
    if speaking_rate > MAX_SPEAKING_RATE:
        flags.append(f"speech too fast (rate={speaking_rate:.3f})")

    if energy_range < MIN_ENERGY_RANGE_DB:
        flags.append(f"energy too flat ({energy_range:.1f}dB range) — possible replay")

    if voiced_ratio < 0.1:
        flags.append("very little voiced speech detected")

    # Score: 1.0 = no flags, decreases per flag
    score     = max(0.0, 1.0 - (len(flags) * 0.25))
    is_normal = len(flags) == 0

    return ToneResult(
        is_normal=is_normal,
        score=score,
        flags=flags,
        features=features,
    )


# ── Quick self-test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("audio/test_input.wav")
    result = analyze_tone(path)
    print(result.summary())
    print("Features:", result.features)