"""AASIST-based anti-spoofing detector.

Loads a pretrained AASIST model at import time and exposes a small API:

    detect_spoof(audio_path) -> (is_real: bool, score: float)

The score is a realness confidence in the [0, 1] range where higher means
more likely to be bona fide speech.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import librosa
import numpy as np

logger = logging.getLogger("voicepay.spoof")

if os.getenv("VOICEPAY_DISABLE_AASIST") == "1":
    raise ImportError("AASIST detector disabled via VOICEPAY_DISABLE_AASIST")

try:
    from speechbrain.inference.interfaces import foreign_class
except Exception as exc:  # pragma: no cover - exercised only when dependency is absent
    raise ImportError("speechbrain is required for the AASIST spoof detector") from exc


MODEL_SOURCE = os.getenv("VOICEPAY_AASIST_SOURCE", "speechbrain/antispoofing-AASIST-LA")
MODEL_SAVEDIR = os.getenv("VOICEPAY_AASIST_SAVEDIR", "pretrained_models/aasist")
MODEL_PYMODULE = os.getenv("VOICEPAY_AASIST_PYMODULE", "custom.py")
MODEL_CLASSNAME = os.getenv("VOICEPAY_AASIST_CLASSNAME", "AASIST")
MODEL_THRESHOLD = float(os.getenv("VOICEPAY_AASIST_THRESHOLD", "0.50"))


def _load_model() -> Any:
    """Load the pretrained AASIST model once at module import."""
    logger.info("Loading pretrained AASIST model from %s", MODEL_SOURCE)
    return foreign_class(
        source=MODEL_SOURCE,
        pymodule_file=MODEL_PYMODULE,
        classname=MODEL_CLASSNAME,
        savedir=MODEL_SAVEDIR,
    )


_MODEL = _load_model()


def _load_audio(audio_path: Path, sample_rate: int = 16000) -> np.ndarray:
    audio, _ = librosa.load(str(audio_path), sr=sample_rate, mono=True)
    if audio.size == 0:
        raise ValueError(f"Audio file contains no samples: {audio_path}")
    return np.asarray(audio, dtype=np.float32)


def _extract_real_score(prediction: Any) -> float:
    """Convert model outputs to a realness score in [0, 1]."""
    if isinstance(prediction, dict):
        for key in ("real_score", "score", "prob_real", "bonafide_score"):
            value = prediction.get(key)
            if value is not None:
                return float(value)
        if "probabilities" in prediction:
            probs = prediction["probabilities"]
            if isinstance(probs, (list, tuple, np.ndarray)) and len(probs) >= 2:
                return float(probs[-1])

    if isinstance(prediction, (list, tuple)):
        if len(prediction) == 2 and all(isinstance(item, (int, float, np.floating)) for item in prediction):
            return float(prediction[1])
        if len(prediction) >= 2 and isinstance(prediction[-1], (int, float, np.floating)):
            return float(prediction[-1])

    if isinstance(prediction, np.ndarray):
        flat = prediction.astype(float).reshape(-1)
        if flat.size == 1:
            return float(flat[0])
        if flat.size >= 2:
            return float(flat[-1])

    raise ValueError(f"Unsupported AASIST output format: {type(prediction)!r}")


def _run_model(audio_path: Path) -> float:
    """Run the model and return the realness score."""
    if hasattr(_MODEL, "classify_file"):
        prediction = _MODEL.classify_file(str(audio_path))
        return _extract_real_score(prediction)

    if hasattr(_MODEL, "classify_batch"):
        audio = _load_audio(audio_path)
        batch = np.expand_dims(audio, axis=0)
        prediction = _MODEL.classify_batch(batch)
        return _extract_real_score(prediction)

    if hasattr(_MODEL, "predict_file"):
        prediction = _MODEL.predict_file(str(audio_path))
        return _extract_real_score(prediction)

    raise AttributeError("Loaded AASIST model does not expose a supported inference method")


def detect_spoof(audio_path: str | Path, threshold: float = MODEL_THRESHOLD) -> tuple[bool, float]:
    """Return (is_real, score) for an audio file."""
    path = Path(audio_path)
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    score = _run_model(path)
    is_real = score >= threshold
    return is_real, score


def is_genuine_ensemble(audio_path: str | Path, threshold: float = MODEL_THRESHOLD) -> dict[str, float | bool]:
    """Backward-compatible wrapper for callers expecting a dict payload."""
    is_real, score = detect_spoof(audio_path, threshold=threshold)
    return {"genuine": is_real, "score": score}


__all__ = ["detect_spoof", "is_genuine_ensemble", "MODEL_THRESHOLD"]