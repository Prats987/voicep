from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path
import wave

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")


def _write_wav(path: Path, amplitude: float = 0.1, sample_rate: int = 16000) -> None:
    frames = int(sample_rate * 0.5)
    waveform = (amplitude * np.sin(2 * np.pi * 220 * np.arange(frames) / sample_rate)).astype(np.float32)
    pcm16 = (waveform * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm16.tobytes())


class _FakeSpeakerModel:
    def encode_batch(self, batch: torch.Tensor):
        return torch.ones((1, 1, 256), dtype=torch.float32)

    def verify_files(self, path_x: str, path_y: str):
        # SpeechBrain returns a score where similarity = 1.0 - score (see verify_speaker.py)
        if path_x == path_y:
            return 0.0, 0
        return 0.85, 1


def _install_fake_speechbrain(monkeypatch):
    speechbrain_module = types.ModuleType("speechbrain")
    inference_module = types.ModuleType("speechbrain.inference")
    speaker_module = types.ModuleType("speechbrain.inference.speaker")

    class _FakeSpeakerRecognition:
        @staticmethod
        def from_hparams(*args, **kwargs):
            return _FakeSpeakerModel()

    speaker_module.SpeakerRecognition = _FakeSpeakerRecognition
    inference_module.speaker = speaker_module
    speechbrain_module.inference = inference_module

    monkeypatch.setitem(sys.modules, "speechbrain", speechbrain_module)
    monkeypatch.setitem(sys.modules, "speechbrain.inference", inference_module)
    monkeypatch.setitem(sys.modules, "speechbrain.inference.speaker", speaker_module)


@pytest.fixture()
def verify_module(monkeypatch):
    monkeypatch.delenv("VOICEPAY_DISABLE_ECAPA", raising=False)
    _install_fake_speechbrain(monkeypatch)

    sys.modules.pop("services.verify_speaker", None)
    module = importlib.import_module("services.verify_speaker")
    return module


def test_ecapa_backend_loads_once(verify_module):
    model = verify_module._get_ecapa_model()
    assert model.__class__.__name__ == "_FakeSpeakerModel"


def test_extract_embedding_uses_ecapa_backend(verify_module, tmp_path: Path):
    audio_path = tmp_path / "user.wav"
    _write_wav(audio_path)

    embedding = verify_module.extract_embedding(audio_path)

    assert embedding.shape == (256,)
    assert np.allclose(embedding, 1.0)


def test_verify_speaker_tuple_flow_with_ecapa(verify_module, tmp_path: Path):
    enrolled_path = tmp_path / "enrolled.wav"
    spoof_path = tmp_path / "spoof.wav"
    _write_wav(enrolled_path, amplitude=0.2)
    _write_wav(spoof_path, amplitude=0.05)

    similarity, passed = verify_module.verify_speaker(enrolled_path, enrolled_path, threshold=0.5)
    assert passed is True
    assert pytest.approx(similarity, rel=1e-6) == 1.0

    similarity2, passed2 = verify_module.verify_speaker(enrolled_path, spoof_path, threshold=0.5)
    assert passed2 is False
    assert similarity2 < 0.5


def test_ecapa_threshold_is_configurable(monkeypatch):
    monkeypatch.delenv("VOICEPAY_DISABLE_ECAPA", raising=False)
    monkeypatch.setenv("VOICEPAY_ECAPA_THRESHOLD", "0.75")
    _install_fake_speechbrain(monkeypatch)

    sys.modules.pop("services.verify_speaker", None)
    module = importlib.import_module("services.verify_speaker")

    assert module.ECAPA_SIMILARITY_THRESHOLD == 0.75