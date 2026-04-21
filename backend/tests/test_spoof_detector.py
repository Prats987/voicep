from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path
import wave

import pytest

np = pytest.importorskip("numpy")


def _install_fake_speechbrain(monkeypatch, fake_model):
    speechbrain_module = types.ModuleType("speechbrain")
    inference_module = types.ModuleType("speechbrain.inference")
    interfaces_module = types.ModuleType("speechbrain.inference.interfaces")

    def foreign_class(**kwargs):
        return fake_model

    interfaces_module.foreign_class = foreign_class
    inference_module.interfaces = interfaces_module
    speechbrain_module.inference = inference_module

    monkeypatch.setitem(sys.modules, "speechbrain", speechbrain_module)
    monkeypatch.setitem(sys.modules, "speechbrain.inference", inference_module)
    monkeypatch.setitem(sys.modules, "speechbrain.inference.interfaces", interfaces_module)


@pytest.fixture()
def spoof_module(monkeypatch):
    monkeypatch.delenv("VOICEPAY_DISABLE_AASIST", raising=False)

    class _FakeModel:
        def __init__(self):
            self.output = {"score": 0.91}

        def classify_file(self, audio_path: str):
            return self.output

    fake_model = _FakeModel()
    _install_fake_speechbrain(monkeypatch, fake_model)

    sys.modules.pop("services.spoof_detector", None)
    module = importlib.import_module("services.spoof_detector")
    return module


def _write_wav(path: Path, sample_rate: int = 16000) -> None:
    frames = int(sample_rate * 0.5)
    tone = (0.1 * np.sin(2 * np.pi * 220 * np.arange(frames) / sample_rate)).astype(np.float32)
    pcm16 = (tone * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())


def test_detect_spoof_returns_tuple(spoof_module, monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "sample.wav"
    _write_wav(audio_path)

    monkeypatch.setattr(spoof_module._MODEL, "classify_file", lambda path: {"score": 0.82})

    is_real, score = spoof_module.detect_spoof(audio_path, threshold=0.5)

    assert is_real is True
    assert pytest.approx(score, rel=1e-6) == 0.82


def test_detect_spoof_applies_threshold(spoof_module, monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "spoof.wav"
    _write_wav(audio_path)

    monkeypatch.setattr(spoof_module._MODEL, "classify_file", lambda path: ("spoof", 0.12))

    is_real, score = spoof_module.detect_spoof(audio_path, threshold=0.5)

    assert is_real is False
    assert pytest.approx(score, rel=1e-6) == 0.12


def test_detect_spoof_supports_legacy_wrapper(spoof_module, monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "real.wav"
    _write_wav(audio_path)

    monkeypatch.setattr(spoof_module._MODEL, "classify_file", lambda path: {"real_score": 0.99})

    result = spoof_module.is_genuine_ensemble(audio_path, threshold=0.5)

    assert result["genuine"] is True
    assert pytest.approx(result["score"], rel=1e-6) == 0.99
