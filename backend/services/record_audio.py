from pathlib import Path

import numpy as np
import sounddevice as sd
import webrtcvad
from scipy.io.wavfile import write as wav_write

from config import SAMPLE_RATE

SNR_THRESHOLD_DB = 10.0
VAD_MODE = 2
VAD_FRAME_MS = 30
MIN_VOICED_FRAMES = 3

BT_KEYWORDS = [
    "bluetooth", "handsfree", "hands-free", "headset",
    "wireless", "a2dp", "bthhfenum", "btha2dp",
    "harmonics", "airpods", "jabra", "sony", "bose",
    "sennheiser", "jbl", "plantronics", "poly",
]


def list_input_devices() -> None:
    """Print all available input devices with their index numbers."""
    devices = sd.query_devices()
    default_input = sd.default.device[0]

    print("\nAvailable audio input devices:")
    print("=" * 50)
    for i, device in enumerate(devices):
        if device["max_input_channels"] > 0:
            marker = " <-- DEFAULT" if (default_input is not None and i == default_input) else ""
            print(f"  [{i}] {device['name']}{marker}")
    print("=" * 50)


def _find_bluetooth_input() -> int | None:
    """Return the index of the first connected Bluetooth input device, or None."""
    for i, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] == 0:
            continue
        name_lower = device["name"].lower()
        if any(kw in name_lower for kw in BT_KEYWORDS):
            return i
    return None


def _build_device_candidates() -> list[tuple[int | None, str]]:
    """
    Build an ordered list of (device_index, label) to try when recording.

    Order:
      1. Bluetooth device (if found)
      2. System default microphone
      3. First available input device (last-resort fallback)
    """
    candidates: list[tuple[int | None, str]] = []

    # 1. Bluetooth
    bt_index = _find_bluetooth_input()
    if bt_index is not None:
        name = sd.query_devices(bt_index)["name"]
        candidates.append((bt_index, f"Bluetooth: {name}"))

    # 2. System default
    default_idx = sd.default.device[0]
    if default_idx is not None and default_idx >= 0:
        try:
            name = sd.query_devices(default_idx)["name"]
            candidates.append((default_idx, f"Default: {name}"))
        except Exception:
            pass

    # 3. First available input (guarantees at least one option)
    for i, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] > 0:
            already_listed = any(idx == i for idx, _ in candidates)
            if not already_listed:
                candidates.append((i, f"Fallback: {device['name']}"))
            break

    return candidates


def _try_record(
    frames: int,
    sample_rate: int,
    device: int | None,
) -> np.ndarray:
    """
    Attempt a blocking recording on the given device.
    Raises sd.PortAudioError on failure.
    """
    recording = sd.rec(
        frames=frames,
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
        device=device,
    )
    sd.wait()
    return recording


def _frame_to_pcm16_bytes(frame: np.ndarray) -> bytes:
    """Convert float32 mono frame (-1..1) to PCM16 bytes required by WebRTC VAD."""
    pcm16 = (np.clip(frame, -1.0, 1.0) * 32767).astype(np.int16)
    return pcm16.tobytes()


def _extract_voiced_audio(
    recording: np.ndarray,
    sample_rate: int,
    vad_mode: int = VAD_MODE,
) -> np.ndarray:
    """Keep only frames detected as speech by WebRTC VAD."""
    if sample_rate not in (8000, 16000, 32000, 48000):
        return recording

    mono = np.asarray(recording, dtype=np.float32).reshape(-1)
    frame_samples = int(sample_rate * VAD_FRAME_MS / 1000)
    if frame_samples <= 0 or mono.size < frame_samples:
        return recording

    vad = webrtcvad.Vad(vad_mode)
    voiced_chunks: list[np.ndarray] = []

    idx = 0
    while idx + frame_samples <= mono.size:
        frame = mono[idx:idx + frame_samples]
        if vad.is_speech(_frame_to_pcm16_bytes(frame), sample_rate):
            voiced_chunks.append(frame)
        idx += frame_samples

    # Preserve small trailing remainder if speech was captured.
    if voiced_chunks and idx < mono.size:
        voiced_chunks.append(mono[idx:])

    if len(voiced_chunks) < MIN_VOICED_FRAMES:
        raise RuntimeError(
            "No clear speech detected in recording. Please speak clearly and retry."
        )

    voiced = np.concatenate(voiced_chunks).astype(np.float32, copy=False)
    return voiced.reshape(-1, 1)


def _calculate_snr_db(
    recording: np.ndarray,
) -> float:
    """Estimate SNR (dB) from raw recorded waveform using frame-level RMS floor."""
    y = np.asarray(recording, dtype=np.float32).reshape(-1)

    if y.size == 0:
        return float("-inf")

    signal_power = float(np.mean(np.square(y)))
    if signal_power <= 0.0:
        return float("-inf")

    # Compute RMS over short frames without external DSP dependencies.
    frame_len = 512
    hop = 256
    if y.size < frame_len:
        rms = np.array([np.sqrt(np.mean(np.square(y)))], dtype=np.float32)
    else:
        rms_vals: list[float] = []
        for start in range(0, y.size - frame_len + 1, hop):
            frame = y[start:start + frame_len]
            rms_vals.append(float(np.sqrt(np.mean(np.square(frame)))))
        rms = np.asarray(rms_vals, dtype=np.float32)

    noise_rms = float(np.percentile(rms, 20))
    noise_power = max(noise_rms**2, 1e-12)

    return float(10.0 * np.log10(signal_power / noise_power))


def _validate_snr_or_raise(
    snr_db: float,
    threshold_db: float,
    audio_path: Path,
) -> None:
    """Reject low-quality recordings and remove the temporary WAV."""
    if snr_db >= threshold_db:
        return

    try:
        audio_path.unlink(missing_ok=True)
    except Exception:
        pass

    raise RuntimeError(
        f"Recording rejected: low SNR ({snr_db:.2f} dB < {threshold_db:.2f} dB). "
        "Please retry in a quieter environment."
    )


def record_audio(
    duration_seconds: int,
    output_path: str | Path,
    sample_rate: int = SAMPLE_RATE,
    snr_threshold_db: float = SNR_THRESHOLD_DB,
) -> dict[str, float | str]:
    """
    Record mono audio, validate signal quality, and save as WAV.

    Tries devices in priority order (Bluetooth → default → first available).
    Guaranteed to record as long as ANY input device is present.

    Args:
        duration_seconds: Recording duration in seconds.
        output_path:      Path to save the WAV file.
        sample_rate:      Sample rate in Hz.
        snr_threshold_db: Minimum acceptable SNR in dB.

    Raises:
        RuntimeError: If no working input device could be found.
        RuntimeError: If recorded audio SNR is below threshold.

    Returns:
        Dict with saved audio path and computed SNR:
        {"audio_path": str, "snr_db": float}
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    frames = int(duration_seconds * sample_rate)
    candidates = _build_device_candidates()

    if not candidates:
        raise RuntimeError("No audio input devices found on this system.")

    last_error: Exception | None = None

    for device_index, label in candidates:
        print(f"  [Audio] Trying device — {label}")
        try:
            recording = _try_record(frames, sample_rate, device_index)
            recording = _extract_voiced_audio(recording, sample_rate)
            print(f"  [Audio] Recording succeeded on: {label}")
            break
        except sd.PortAudioError as exc:
            print(f"  [Audio] Failed ({exc}), trying next device...")
            last_error = exc
    else:
        raise RuntimeError(
            f"All audio input devices failed. Last error: {last_error}"
        )

    # Normalise → int16 → write WAV
    audio_int16 = (np.clip(recording, -1.0, 1.0) * 32767).astype(np.int16)
    wav_write(str(output_path), sample_rate, audio_int16)

    snr_db = _calculate_snr_db(recording)
    _validate_snr_or_raise(snr_db, snr_threshold_db, output_path)

    print(f"  [Audio] SNR: {snr_db:.2f} dB")
    print(f"  [Audio] Saved {duration_seconds}s recording → {output_path}")

    return {
        "audio_path": str(output_path),
        "snr_db": snr_db,
    }


__all__ = ["record_audio", "list_input_devices"]