from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _voicepay_testing_reset_stores():
    """Deterministic OTP (123456) + clean auth/blockchain between tests."""
    os.environ["VOICEPAY_TESTING"] = "1"
    from services.auth_store import auth_store
    from blockchain.blockchain import reset_blockchain_for_tests

    auth_store.clear_all()
    reset_blockchain_for_tests()
    yield


@pytest.fixture(autouse=True)
def _quiet_wav_payment_gates(monkeypatch):
    """Synthetic silent WAVs fail SNR / liveness; keep API tests stable."""
    from services.anti_spoofing import AntiSpoofResult
    import numpy as np

    def _test_embedding(audio_path):
        data = Path(audio_path).read_bytes() if Path(audio_path).exists() else b""
        seed = (sum(data) % 97) + 1
        vector = np.full(256, float(seed), dtype=np.float32)
        vector /= np.linalg.norm(vector) + 1e-8
        return vector

    def _test_voice_verify(_wav, _uid):
        return {"similarity": 0.92, "passed": True}

    def _test_voice_fail(_wav, _uid):
        return {"similarity": 0.12, "passed": False}

    def _test_phrase(_lang: str) -> str:
        return "bright star empty road"

    def _auth_spoof_ok(*args, **kwargs):
        return AntiSpoofResult(passed=True, score=0.92, reason="test", stage="test")

    def _snr_ok(*args, **kwargs):
        return {"passed": True, "snr_db": 30.0, "message": "ok"}

    def _spoof_ok(*args, **kwargs):
        return AntiSpoofResult(passed=True, score=0.92, reason="test", stage="test")

    class _Tone:
        is_normal = True
        score = 0.9
        flags: list[str] = []

    def _tone_ok(_path):
        return _Tone()

    def _vp_ok(_wav, _uid):
        return {"similarity": 0.92, "passed": True}

    _phrase = "bright star empty road"

    def _fixed_phrase(_lang: str) -> str:
        return _phrase

    _tx_state = {"n": 0}

    def _transcribe_round_robin(_path, language=None):
        _tx_state["n"] += 1
        if _tx_state["n"] % 2 == 1:
            # Unambiguous vs contacts.json (several users match first name "Aman")
            return "send 500 rupees to Priya Sharma"
        return _phrase

    monkeypatch.setattr("routers.payment.check_snr", _snr_ok)
    monkeypatch.setattr("routers.payment.check_anti_spoofing", _spoof_ok)
    monkeypatch.setattr("routers.payment.analyze_tone", _tone_ok)
    monkeypatch.setattr("routers.payment._verify_speaker", _vp_ok)
    monkeypatch.setattr("routers.payment.get_random_phrase", _fixed_phrase)
    monkeypatch.setattr("routers.payment.transcribe_command", _transcribe_round_robin)
    monkeypatch.setattr("routers.payment._HAS_ANTISPOOF", True)
    monkeypatch.setattr("routers.payment._HAS_VOICEPRINT", True)
    monkeypatch.setattr("routers.payment._HAS_TRANSCRIBE", True)
    monkeypatch.setattr("routers.payment._HAS_NLP", True)
    monkeypatch.setattr("routers.payment._HAS_CONTACTS", True)
    monkeypatch.setattr("routers.payment._HAS_PAYMENT", True)
    # Avoid optional dialect model paths that expect a full Whisper backend
    monkeypatch.setattr("routers.payment._HAS_DIALECT", False)

    monkeypatch.setattr("routers.auth.check_anti_spoofing", _auth_spoof_ok)
    monkeypatch.setattr("routers.auth.verify_speaker", _test_voice_verify)
    monkeypatch.setattr("routers.auth.transcribe_command", lambda *_args, **_kwargs: "bright star empty road")
    monkeypatch.setattr("routers.auth.get_random_phrase", _test_phrase)
    monkeypatch.setattr("routers.auth._HAS_ANTISPOOF", True)
    monkeypatch.setattr("routers.auth._HAS_VOICEPRINT", True)

    monkeypatch.setattr("routers.enroll._HAS_VOICEPRINT", True)
    monkeypatch.setattr("routers.enroll.extract_embedding", _test_embedding)

    # Mock UPI layer uses ~5% random decline — keep CI deterministic
    monkeypatch.setattr(
        "services.payment_handler._mock_upi_api_call",
        lambda _upi_id, _amount: (True, "Transaction approved by bank."),
    )


@pytest.fixture(autouse=True, scope="session")
def _stub_speechbrain() -> None:
	"""Provide a lightweight SpeechBrain stub for the test suite."""
	try:
		import numpy as np
		import torch
	except Exception:
		np = None
		torch = None

	speechbrain_module = types.ModuleType("speechbrain")
	inference_module = types.ModuleType("speechbrain.inference")
	speaker_module = types.ModuleType("speechbrain.inference.speaker")

	class _FakeSpeakerModel:
		def encode_batch(self, batch):
			if torch is None:
				raise RuntimeError("torch is unavailable in test environment")
			amplitude = float(batch.abs().mean().item())
			if amplitude < 0.08:
				return torch.zeros((1, 1, 256), dtype=torch.float32)
			return torch.ones((1, 1, 256), dtype=torch.float32)

		def verify_files(self, path_x: str, path_y: str):
			if np is None:
				raise RuntimeError("numpy is unavailable in test environment")
			score = 0.0 if path_x == path_y else 0.8
			prediction = 1 if score < 0.5 else 0
			return score, prediction

	class _FakeSpeakerRecognition:
		@staticmethod
		def from_hparams(*args, **kwargs):
			return _FakeSpeakerModel()

	speaker_module.SpeakerRecognition = _FakeSpeakerRecognition
	inference_module.speaker = speaker_module
	speechbrain_module.inference = inference_module

	sys.modules["speechbrain"] = speechbrain_module
	sys.modules["speechbrain.inference"] = inference_module
	sys.modules["speechbrain.inference.speaker"] = speaker_module

	yield