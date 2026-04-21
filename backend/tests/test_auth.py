"""OTP registration, verify, login, and JWT /auth/me."""

from __future__ import annotations

import os
import io
import time
import wave

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from main import app
from services.auth_store import auth_store

client = TestClient(app)

MOBILE = "+919988776655"


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 32000)
    return buf.getvalue()


WAV_BYTES = _wav_bytes()


def test_register_sends_otp_placeholder():
    r = client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    assert r.status_code == 200
    data = r.json()
    assert data["mobile"] == MOBILE
    assert "expires_in_seconds" in data


def test_verify_otp_creates_user_and_jwt():
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    r = client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": MOBILE, "otp": "123456"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert len(body["access_token"]) > 20
    assert body["mobile"] == MOBILE
    assert "user_id" in body


def test_auth_me_with_valid_token():
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    tok = client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": MOBILE, "otp": "123456"},
    ).json()["access_token"]
    r = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 200
    assert r.json()["mobile"] == MOBILE


def test_auth_me_rejects_missing_token():
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 403


def test_login_flow_existing_user():
    register = client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    token = client.post("/api/v1/auth/verify-otp", json={"mobile": MOBILE, "otp": "123456"}).json()["access_token"]

    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )

    client.post("/api/v1/auth/login", json={"mobile": MOBILE})
    challenge = client.post(
        "/api/v1/auth/login/challenge",
        json={"mobile": MOBILE, "otp": "123456", "lang": "en"},
    )
    assert challenge.status_code == 200
    challenge_id = challenge.json()["challenge_id"]

    verify = client.post(
        "/api/v1/auth/login/verify",
        data={"challenge_id": challenge_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert verify.status_code == 200
    assert verify.json()["mobile"] == MOBILE


def test_register_duplicate_mobile():
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    client.post("/api/v1/auth/verify-otp", json={"mobile": MOBILE, "otp": "123456"})
    r = client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    assert r.status_code == 409


def test_login_unknown_mobile():
    r = client.post("/api/v1/auth/login", json={"mobile": "+919900000001"})
    assert r.status_code == 404


def test_login_phrase_mismatch_rejected(monkeypatch):
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    token = client.post("/api/v1/auth/verify-otp", json={"mobile": MOBILE, "otp": "123456"}).json()["access_token"]
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    client.post("/api/v1/auth/login", json={"mobile": MOBILE})
    challenge = client.post(
        "/api/v1/auth/login/challenge",
        json={"mobile": MOBILE, "otp": "123456", "lang": "en"},
    )
    challenge_id = challenge.json()["challenge_id"]

    monkeypatch.setattr("routers.auth.transcribe_command", lambda *_args, **_kwargs: "completely different phrase")
    r = client.post(
        "/api/v1/auth/login/verify",
        data={"challenge_id": challenge_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 401
    assert r.json()["detail"]["error"] == "phrase_mismatch"


def test_login_voice_mismatch_rejected(monkeypatch):
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    token = client.post("/api/v1/auth/verify-otp", json={"mobile": MOBILE, "otp": "123456"}).json()["access_token"]
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    client.post("/api/v1/auth/login", json={"mobile": MOBILE})
    challenge = client.post(
        "/api/v1/auth/login/challenge",
        json={"mobile": MOBILE, "otp": "123456", "lang": "en"},
    )
    challenge_id = challenge.json()["challenge_id"]

    monkeypatch.setattr("routers.auth.verify_speaker", lambda *_args, **_kwargs: {"similarity": 0.10, "passed": False})
    r = client.post(
        "/api/v1/auth/login/verify",
        data={"challenge_id": challenge_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 401
    assert r.json()["detail"]["error"] == "voice_mismatch"


def test_otp_expiry_rejected():
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    otp = "123456"
    auth_store._otp[MOBILE] = (otp, time.time() - 1, "register")
    r = client.post("/api/v1/auth/verify-otp", json={"mobile": MOBILE, "otp": otp})
    assert r.status_code == 400
