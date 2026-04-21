"""
VoicePay — Audio Utilities
===========================
Shared helpers for receiving, saving, and cleaning up audio files.
Used by both enroll.py and payment.py routers.
"""

import os
import time
import shutil
import logging
import tempfile
from contextlib import contextmanager
from typing import Generator

from fastapi import UploadFile, HTTPException

logger = logging.getLogger("voicepay.audio")

TEMP_DIR       = "temp_audio"
MIN_FILE_BYTES = 1_000       # < 1 KB is almost certainly not a real WAV
MAX_FILE_BYTES = 10_000_000  # 10 MB hard cap

@contextmanager
def save_upload_as_temp_wav(upload: UploadFile) -> Generator[str, None, None]:
    """
    Context manager: saves an uploaded file to a temp WAV path,
    yields the path, then deletes the file on exit — even if an
    exception is raised.

    Usage:
        with save_upload_as_temp_wav(audio) as wav_path:
            result = some_model(wav_path)
        # file is gone here
    """
    os.makedirs(TEMP_DIR, exist_ok=True)
    tmp_fd, tmp_path = tempfile.mkstemp(
        suffix=".wav",
        dir=TEMP_DIR,
        prefix=f"vp_{int(time.time())}_",
    )
    try:
        with os.fdopen(tmp_fd, "wb") as f:
            # Reset pointer — FastAPI's SpooledTemporaryFile may be mid-read
            # after multipart boundary parsing, causing truncated writes.
            try:
                upload.file.seek(0)
            except Exception:
                pass
            shutil.copyfileobj(upload.file, f)

        size = os.path.getsize(tmp_path)
        if size < MIN_FILE_BYTES:
            raise HTTPException(
                status_code=400,
                detail={
                    "error":   "audio_too_short",
                    "message": "Audio file is too small. Please record at least 2 seconds.",
                    "bytes":   size,
                },
            )
        if size > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=413,
                detail={
                    "error":   "audio_too_large",
                    "message": "Audio file exceeds 10 MB limit.",
                },
            )

        logger.debug(f"Saved temp audio: {tmp_path} ({size:,} bytes)")
        yield tmp_path

    finally:
        # Always delete — raw audio must never persist on disk
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
            logger.debug(f"Deleted temp audio: {tmp_path}")


def check_snr(wav_path: str, threshold_db: float = 10.0) -> dict:
    """
    Quick signal-to-noise ratio check.
    Returns {"passed": bool, "snr_db": float, "message": str}.

    Uses first 0.3s as the noise floor estimate.
    Threshold: SNR < threshold_db → reject (too noisy for reliable auth).

    Falls back to passed=True if librosa is not installed,
    so the server still runs during development.
    """
    try:
        import numpy as np
        import librosa

        audio, sr = librosa.load(wav_path, sr=16000, mono=True)
        noise_sample = audio[: int(sr * 0.3)]
        signal_power = float(np.mean(audio ** 2))
        noise_power  = float(np.mean(noise_sample ** 2)) + 1e-10
        snr_db       = 10 * np.log10(signal_power / noise_power)
        passed       = snr_db >= threshold_db

        return {
            "passed":  passed,
            "snr_db":  round(snr_db, 1),
            "message": (
                "Audio quality good."
                if passed
                else (
                    f"Background noise too high (SNR={snr_db:.1f}dB, need ≥{threshold_db}dB). "
                    "Please move to a quieter location."
                )
            ),
        }

    except ImportError:
        logger.warning("librosa not installed — SNR check skipped")
        return {"passed": True, "snr_db": 99.0, "message": "SNR check skipped (librosa missing)."}

    except Exception as e:
        logger.warning(f"SNR check failed: {e} — defaulting to passed")
        return {"passed": True, "snr_db": 0.0, "message": f"SNR check error: {e}"}