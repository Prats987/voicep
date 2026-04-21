"""RNNoise-backed audio cleaning utilities.

This module provides a single public function:
    clean_audio(input_path) -> output_path

The cleaner writes a new WAV next to the input file with `_clean` suffix.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

logger = logging.getLogger("voicepay.noise")

RNNOISE_SAMPLE_RATE = 48_000
RNNOISE_FRAME_SIZE = 480
MIN_RMS_FOR_DENOISE = 0.003
SNR_SKIP_THRESHOLD_DB = 20.0
MIN_CLEANED_RMS_RATIO = 0.30


def _estimate_snr_db(audio: np.ndarray) -> float:
    """Estimate SNR in dB using frame energy percentiles.

    Uses higher-energy frames as speech and lower-energy frames as noise floor.
    """
    if audio.size == 0:
        return 99.0

    frame_size = 1024
    hop = 256
    if audio.size < frame_size:
        rms = float(np.sqrt(np.mean(np.square(audio))) + 1e-12)
        return 99.0 if rms < 1e-4 else 25.0

    energies = []
    for start in range(0, audio.size - frame_size + 1, hop):
        frame = audio[start:start + frame_size]
        energies.append(float(np.sqrt(np.mean(np.square(frame)) + 1e-12)))

    if not energies:
        return 99.0

    arr = np.asarray(energies, dtype=np.float32)
    speech = float(np.percentile(arr, 90))
    noise = float(np.percentile(arr, 20)) + 1e-9
    return float(20.0 * np.log10(max(speech, 1e-9) / noise))


def _run_spectral_gate(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Lightweight spectral gating fallback when rnnoise is unavailable."""
    if audio.size == 0:
        return audio

    n_fft = 1024
    hop_length = 256
    stft = librosa.stft(audio, n_fft=n_fft, hop_length=hop_length)
    magnitude = np.abs(stft)
    phase = np.angle(stft)

    # Estimate noise from the first 300 ms (or at least 5 frames).
    noise_samples = max(int(sample_rate * 0.3), hop_length * 5)
    noise_clip = audio[: min(audio.size, noise_samples)]
    noise_stft = librosa.stft(noise_clip, n_fft=n_fft, hop_length=hop_length)
    noise_profile = np.mean(np.abs(noise_stft), axis=1, keepdims=True)

    # Soft mask: attenuate bins close to the noise floor, preserve speech bins.
    floor = noise_profile * 1.25
    mask = np.clip((magnitude - floor) / (magnitude + 1e-8), 0.05, 1.0)
    cleaned_stft = (magnitude * mask) * np.exp(1j * phase)

    cleaned = librosa.istft(cleaned_stft, hop_length=hop_length, length=audio.size)
    cleaned = np.asarray(cleaned, dtype=np.float32)

    # Gentle pre-emphasis to recover speech brightness after suppression.
    pre = np.append(cleaned[0], cleaned[1:] - 0.97 * cleaned[:-1])
    mixed = 0.85 * cleaned + 0.15 * pre
    return np.clip(mixed.astype(np.float32), -1.0, 1.0)


def _extract_processed_frame(processed: object, original_frame: np.ndarray) -> np.ndarray:
    """Normalize rnnoise-python return shapes to a float32 frame array."""
    if isinstance(processed, np.ndarray):
        frame = processed
    elif isinstance(processed, (tuple, list)):
        frame = None
        for item in processed:
            if isinstance(item, np.ndarray):
                frame = item
                break
        if frame is None:
            return original_frame
    else:
        return original_frame

    frame = np.asarray(frame, dtype=np.float32).reshape(-1)
    if frame.size != original_frame.size:
        return original_frame
    return frame


def _run_rnnoise(audio: np.ndarray) -> np.ndarray:
    """Run RNNoise on mono audio sampled at 48kHz.

    Supports both:
    - `rnnoise` package (frame-based API)
    - `pyrnnoise` package (chunk API, available on Windows)
    """
    total_samples = int(audio.size)
    if total_samples == 0:
        return audio

    try:
        from rnnoise import RNNoise  # type: ignore

        denoiser = RNNoise()
        pad_len = (-total_samples) % RNNOISE_FRAME_SIZE
        padded = np.pad(audio, (0, pad_len), mode="constant") if pad_len else audio

        cleaned = np.empty_like(padded, dtype=np.float32)
        for start in range(0, padded.size, RNNOISE_FRAME_SIZE):
            frame = padded[start:start + RNNOISE_FRAME_SIZE].astype(np.float32, copy=False)
            processed = denoiser.process_frame(frame)
            cleaned[start:start + RNNOISE_FRAME_SIZE] = _extract_processed_frame(processed, frame)

        if pad_len:
            cleaned = cleaned[:total_samples]

        return np.clip(cleaned, -1.0, 1.0)
    except Exception:
        # Windows path: pyrnnoise ships prebuilt wheels and reliable bindings.
        from pyrnnoise import RNNoise  # type: ignore

        denoiser = RNNoise(RNNOISE_SAMPLE_RATE)
        pcm16 = np.clip(audio, -1.0, 1.0)
        pcm16 = (pcm16 * 32767.0).astype(np.int16, copy=False)
        chunk = np.expand_dims(pcm16, axis=0)

        denoised_frames: list[np.ndarray] = []
        for _speech_prob, frame in denoiser.denoise_chunk(chunk, partial=True):
            out = np.asarray(frame)
            if out.ndim == 2:
                out = out[0]
            denoised_frames.append(out.astype(np.int16, copy=False).reshape(-1))

        if not denoised_frames:
            return audio

        out16 = np.concatenate(denoised_frames)
        out = out16.astype(np.float32, copy=False) / 32768.0
        return np.clip(out[:total_samples], -1.0, 1.0)


def clean_audio(input_path: str | Path, snr_db: float | None = None) -> str:
    """Reduce background noise and return cleaned WAV path.

    Uses rnnoise when available; falls back to spectral gating otherwise.
    """
    source = Path(input_path)
    if not source.is_file():
        raise FileNotFoundError(f"Audio file not found: {source}")

    output = source.with_name(f"{source.stem}_clean{source.suffix}")

    audio, _ = librosa.load(str(source), sr=RNNOISE_SAMPLE_RATE, mono=True)
    audio = np.asarray(audio, dtype=np.float32)

    rms = float(np.sqrt(np.mean(np.square(audio))) + 1e-12)
    if rms < MIN_RMS_FOR_DENOISE:
        logger.info("Noise cleaning skipped (low-energy input rms=%.6f): %s", rms, source)
        return str(source)

    effective_snr = float(snr_db) if snr_db is not None else _estimate_snr_db(audio)
    if effective_snr >= SNR_SKIP_THRESHOLD_DB:
        logger.info("Noise cleaning skipped (audio already clear snr=%.1fdB): %s", effective_snr, source)
        return str(source)

    try:
        cleaned = _run_rnnoise(audio)
        backend = "rnnoise"
    except Exception as exc:
        logger.warning("RNNoise unavailable (%s); using spectral-gating fallback", exc)
        cleaned = _run_spectral_gate(audio, RNNOISE_SAMPLE_RATE)
        backend = "spectral-gate"

    cleaned_rms = float(np.sqrt(np.mean(np.square(cleaned))) + 1e-12)
    if cleaned_rms < rms * MIN_CLEANED_RMS_RATIO:
        logger.warning(
            "Noise cleaning discarded (over-cleaned/silenced audio raw_rms=%.6f cleaned_rms=%.6f): %s",
            rms,
            cleaned_rms,
            source,
        )
        return str(source)

    sf.write(str(output), cleaned, RNNOISE_SAMPLE_RATE)

    logger.info("Noise cleaned (%s, snr=%.1fdB): %s -> %s", backend, effective_snr, source, output)
    return str(output)


def denoise(wav_path: str, out_path: str) -> float:
    """Backward-compatible wrapper used by older router code paths."""
    cleaned_path = Path(clean_audio(wav_path))
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if cleaned_path.resolve() != destination.resolve():
        shutil.copyfile(cleaned_path, destination)

    return 0.0


__all__ = ["clean_audio", "denoise"]