from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from services import anti_spoofing


class _DummyLiveness:
    def __init__(self, passed: bool, score: float = 0.8, reason: str = "ok") -> None:
        self.passed = passed
        self.score = score
        self.reason = reason


def test_anti_spoofing_stops_on_liveness_prefilter(monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "sample.wav"
    audio_path.write_bytes(b"RIFF0000WAVEfmt ")

    monkeypatch.setattr(anti_spoofing, "check_liveness", lambda path: _DummyLiveness(False, 0.2, "prefilter failed"))
    monkeypatch.setattr(anti_spoofing, "detect_spoof", lambda path: (_ for _ in ()).throw(AssertionError("AASIST should not run")))

    result = anti_spoofing.check_anti_spoofing(audio_path)

    assert result.passed is False
    assert result.stage == "liveness"
    assert pytest.approx(result.score, rel=1e-6) == 0.2
    assert "prefilter failed" in result.reason


def test_anti_spoofing_blocks_spoof_after_prefilter(monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "sample.wav"
    audio_path.write_bytes(b"RIFF0000WAVEfmt ")

    monkeypatch.setattr(anti_spoofing, "check_liveness", lambda path: _DummyLiveness(True, 0.9, "prefilter passed"))
    monkeypatch.setattr(anti_spoofing, "detect_spoof", lambda path: (False, 0.12))

    result = anti_spoofing.check_anti_spoofing(audio_path)

    assert result.passed is False
    assert result.stage == "aasist"
    assert pytest.approx(result.score, rel=1e-6) == 0.12
    assert "spoof" in result.reason.lower()


def test_anti_spoofing_passes_when_both_checks_pass(monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "sample.wav"
    audio_path.write_bytes(b"RIFF0000WAVEfmt ")

    monkeypatch.setattr(anti_spoofing, "check_liveness", lambda path: _DummyLiveness(True, 0.95, "prefilter passed"))
    monkeypatch.setattr(anti_spoofing, "detect_spoof", lambda path: (True, 0.87))

    result = anti_spoofing.check_anti_spoofing(audio_path)

    assert result.passed is True
    assert result.stage == "aasist"
    assert pytest.approx(result.score, rel=1e-6) == 0.87


def test_anti_spoofing_logs_session_id_and_result(monkeypatch, tmp_path: Path):
    audio_path = tmp_path / "sample.wav"
    audio_path.write_bytes(b"RIFF0000WAVEfmt ")

    monkeypatch.setattr(anti_spoofing, "check_liveness", lambda path: _DummyLiveness(True, 0.95, "prefilter passed"))
    monkeypatch.setattr(anti_spoofing, "detect_spoof", lambda path: (False, 0.12))

    captured = {}

    def fake_log(session_id, spoof_score, is_real, stage, metadata=None):
        captured.update(
            {
                "session_id": session_id,
                "spoof_score": spoof_score,
                "is_real": is_real,
                "stage": stage,
                "metadata": metadata,
            }
        )

    monkeypatch.setattr(anti_spoofing, "log_anti_spoof_attempt", fake_log)

    result = anti_spoofing.check_anti_spoofing(audio_path, session_id="session-abc")

    assert result.passed is False
    assert captured["session_id"] == "session-abc"
    assert captured["spoof_score"] == 0.12
    assert captured["is_real"] is False
    assert captured["stage"] == "aasist"
    assert captured["metadata"] == {"prefilter": "liveness"}
