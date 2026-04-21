"""Phrase generation and simulated voice auth (transcription mocked)."""

from __future__ import annotations

import os
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from main import app
from utils.phrase_generator import get_random_phrase, phrase_match_score

client = TestClient(app)

# minimal silent wav bytes — re-use pattern from test_endpoints
import io
import wave


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 32000)
    return buf.getvalue()


WAV_BYTES = _wav_bytes()


def _bootstrap_user(mobile: str = "+919977660001") -> tuple[str, str]:
    client.post("/api/v1/auth/register", json={"mobile": mobile})
    body = client.post("/api/v1/auth/verify-otp", json={"mobile": mobile, "otp": "123456"}).json()
    return body["access_token"], body["user_id"]


def test_phrase_generator_returns_non_empty():
    p = get_random_phrase("en")
    assert isinstance(p, str)
    assert len(p) > 3
    ph = get_random_phrase("hi")
    assert len(ph) > 0


def test_phrase_match_score_identical():
    s = phrase_match_score("bright star empty road", "bright star empty road")
    assert s >= 0.99


def test_api_phrase_endpoint():
    token, _ = _bootstrap_user()
    r = client.get("/api/v1/pay/phrase/en", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["lang"] == "en"


def test_voice_authentication_simulated_with_mocks():
    """Enroll → pay/start → pay/confirm with mocked STT so phrase + command match."""
    user = "voice_sim_user"
    token, _ = _bootstrap_user("+919977660002")
    phrase = "bright star empty road"
    cmd_text = "send 500 rupees to Priya Sharma"

    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("v.wav", WAV_BYTES, "audio/wav")},
    )

    with (
        patch("routers.payment.get_random_phrase", return_value=phrase),
        patch(
            "routers.payment.transcribe_command",
            side_effect=[cmd_text, phrase],
        ),
    ):
        start = client.post(
            "/api/v1/pay/start",
            headers={"Authorization": f"Bearer {token}"},
            files={"audio": ("c.wav", WAV_BYTES, "audio/wav")},
        )
        assert start.status_code == 200
        sid = start.json()["session_id"]
        conf = client.post(
            "/api/v1/pay/confirm",
            headers={"Authorization": f"Bearer {token}"},
            data={"session_id": sid},
            files={"audio": ("p.wav", WAV_BYTES, "audio/wav")},
        )
        assert conf.status_code == 200
        assert conf.json()["success"] is True
