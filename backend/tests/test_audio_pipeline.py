import wave
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("sounddevice")
pytest.importorskip("webrtcvad")
pytest.importorskip("librosa")
pytest.importorskip("soundfile")

from services import noise_processor
from services import record_audio as ra


class _FakeVad:
    def __init__(self, mode: int) -> None:
        self.mode = mode

    def is_speech(self, frame_bytes: bytes, sample_rate: int) -> bool:
        frame = np.frombuffer(frame_bytes, dtype=np.int16)
        return np.max(np.abs(frame)) > 200


def _write_test_wav(path: Path, sample_rate: int = 16000, seconds: float = 0.5) -> None:
    samples = int(sample_rate * seconds)
    tone = 0.2 * np.sin(2 * np.pi * 220 * np.arange(samples) / sample_rate)
    pcm16 = (tone * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())


def test_record_audio_returns_path_and_snr(monkeypatch, tmp_path: Path):
    sample_rate = 16000
    frame_count = sample_rate

    voice = np.ones((frame_count // 2, 1), dtype=np.float32) * 0.25
    silence = np.zeros((frame_count // 4, 1), dtype=np.float32)
    fake_recording = np.vstack([silence, voice, silence])

    monkeypatch.setattr(ra, "webrtcvad", type("_V", (), {"Vad": _FakeVad}))
    monkeypatch.setattr(ra, "_build_device_candidates", lambda: [(None, "Mock")])
    monkeypatch.setattr(ra, "_try_record", lambda *args, **kwargs: fake_recording)
    monkeypatch.setattr(ra, "_calculate_snr_db", lambda *args, **kwargs: 18.0)

    output = tmp_path / "voice.wav"
    result = ra.record_audio(duration_seconds=1, output_path=output, sample_rate=sample_rate)

    assert output.exists()
    assert result["audio_path"] == str(output)
    assert pytest.approx(result["snr_db"], rel=1e-6) == 18.0


def test_record_audio_rejects_when_no_speech(monkeypatch, tmp_path: Path):
    sample_rate = 16000
    silent = np.zeros((sample_rate, 1), dtype=np.float32)

    class _AlwaysSilentVad:
        def __init__(self, mode: int) -> None:
            self.mode = mode

        def is_speech(self, frame_bytes: bytes, sample_rate: int) -> bool:
            return False

    monkeypatch.setattr(ra, "webrtcvad", type("_V", (), {"Vad": _AlwaysSilentVad}))
    monkeypatch.setattr(ra, "_build_device_candidates", lambda: [(None, "Mock")])
    monkeypatch.setattr(ra, "_try_record", lambda *args, **kwargs: silent)

    output = tmp_path / "no_speech.wav"
    with pytest.raises(RuntimeError, match="No clear speech detected"):
        ra.record_audio(duration_seconds=1, output_path=output, sample_rate=sample_rate)

    assert not output.exists()


def test_record_audio_rejects_low_snr_and_deletes_file(monkeypatch, tmp_path: Path):
    sample_rate = 16000
    speech = np.ones((sample_rate, 1), dtype=np.float32) * 0.2

    monkeypatch.setattr(ra, "webrtcvad", type("_V", (), {"Vad": _FakeVad}))
    monkeypatch.setattr(ra, "_build_device_candidates", lambda: [(None, "Mock")])
    monkeypatch.setattr(ra, "_try_record", lambda *args, **kwargs: speech)
    monkeypatch.setattr(ra, "_calculate_snr_db", lambda *args, **kwargs: 4.0)

    output = tmp_path / "low_snr.wav"
    with pytest.raises(RuntimeError, match="low SNR"):
        ra.record_audio(duration_seconds=1, output_path=output, sample_rate=sample_rate)

    assert not output.exists()


def test_clean_audio_writes_output(monkeypatch, tmp_path: Path):
    source = tmp_path / "raw.wav"
    _write_test_wav(source)

    monkeypatch.setattr(noise_processor, "_run_rnnoise", lambda audio: audio)

    cleaned_path = Path(noise_processor.clean_audio(source))
    assert cleaned_path.exists()
    assert cleaned_path != source
    assert cleaned_path.name.endswith("_clean.wav")


def test_clean_audio_uses_spectral_fallback_when_rnnoise_missing(monkeypatch, tmp_path: Path):
    source = tmp_path / "raw_missing_rnnoise.wav"
    _write_test_wav(source)

    monkeypatch.setattr(noise_processor, "_run_rnnoise", lambda _audio: (_ for _ in ()).throw(ModuleNotFoundError("rnnoise")))
    monkeypatch.setattr(noise_processor, "_run_spectral_gate", lambda audio, _sr: audio)

    cleaned_path = Path(noise_processor.clean_audio(source))
    assert cleaned_path.exists()
    assert cleaned_path != source
    assert cleaned_path.name.endswith("_clean.wav")
