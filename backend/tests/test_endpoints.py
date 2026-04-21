"""
VoicePay — Endpoint Tests
==========================
Run with:  pytest tests/ -v

Uses FastAPI's TestClient (built on httpx) — no real server needed.
All audio is a minimal valid WAV blob generated in the fixture.
Tests run with all stub modules, so no real ML models are required.
"""

import io
import os
import struct
import wave
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from main import app

client = TestClient(app)


# ── Fixtures ───────────────────────────────────────────────────────────────────

def make_wav_bytes(duration_seconds: float = 2.0, sample_rate: int = 16000) -> bytes:
    """Generate a minimal silent WAV file as bytes for upload tests."""
    n_samples = int(sample_rate * duration_seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)           # mono
        wf.setsampwidth(2)           # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_samples)  # silent frames
    return buf.getvalue()


WAV_BYTES = make_wav_bytes()

TEST_USER = "pytest_user_001"


def _bootstrap_user(mobile: str = "+919988770001") -> tuple[str, str]:
    client.post("/api/v1/auth/register", json={"mobile": mobile})
    body = client.post("/api/v1/auth/verify-otp", json={"mobile": mobile, "otp": "123456"}).json()
    return body["access_token"], body["user_id"]


# ── System ─────────────────────────────────────────────────────────────────────

def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "active_sessions" in data


def test_root():
    r = client.get("/")
    assert r.status_code == 200


def test_docs_available():
    r = client.get("/docs")
    assert r.status_code == 200


# ── Enrollment ─────────────────────────────────────────────────────────────────

def test_enroll_new_user():
    token, user_id = _bootstrap_user()
    r = client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["user_id"] == user_id
    assert data["status"] in ("enrolled", "updated")
    assert "message" in data


def test_enroll_blocked_without_consent():
    token, _ = _bootstrap_user("+919988770002")
    r = client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 403
    assert r.json()["detail"]["error"] == "consent_required"


def test_enroll_requires_auth():
    r = client.post(
        "/api/v1/enroll",
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code in (401, 403)


def test_enroll_status_after_enrollment():
    token, user_id = _bootstrap_user("+919988770003")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    r = client.get(f"/api/v1/enroll/{user_id}/status", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["enrolled"] is True


def test_enroll_status_unknown_user():
    token, user_id = _bootstrap_user("+919988770004")
    r = client.get("/api/v1/enroll/definitely_not_enrolled_xyz/status", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_enroll_missing_user_id():
    r = client.post(
        "/api/v1/enroll",
        headers={"Authorization": "Bearer invalid"},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code in (401, 403)


def test_enroll_missing_audio():
    token, _ = _bootstrap_user("+919988770005")
    r = client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
    )
    assert r.status_code == 422


def test_delete_enrollment():
    token, user_id = _bootstrap_user("+919988770006")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    r = client.delete(f"/api/v1/enroll/{user_id}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["status"] == "deleted"


def test_delete_nonexistent_enrollment():
    token, user_id = _bootstrap_user("+919988770007")
    r = client.delete("/api/v1/enroll/ghost_user_xyz", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


# ── Payment: phrase endpoint ───────────────────────────────────────────────────

def test_get_phrase_english():
    token, _ = _bootstrap_user("+919988770008")
    r = client.get("/api/v1/pay/phrase/en", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert "phrase" in data
    assert data["lang"] == "en"
    assert len(data["phrase"]) > 0


def test_get_phrase_hindi():
    token, _ = _bootstrap_user("+919988770009")
    r = client.get("/api/v1/pay/phrase/hi", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_get_phrase_unsupported_lang():
    token, _ = _bootstrap_user("+919988770010")
    r = client.get("/api/v1/pay/phrase/zz", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 400
    assert r.json()["detail"]["error"] == "unsupported_language"


# ── Payment: start ─────────────────────────────────────────────────────────────

def test_pay_start_not_enrolled():
    token, _ = _bootstrap_user("+919988770011")
    r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 404
    assert r.json()["detail"]["error"] == "not_enrolled"


def test_pay_start_requires_auth():
    r = client.post(
        "/api/v1/pay/start",
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code in (401, 403)


def test_pay_start_enrolled_user():
    token, _ = _bootstrap_user("+919988770012")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200
    data = r.json()
    assert "session_id" in data
    assert "intent" in data
    assert "phrase" in data
    assert "detected_lang" in data
    assert "gates_passed" in data
    assert isinstance(data["gates_passed"], list)


def test_pay_start_returns_valid_session_id():
    token, _ = _bootstrap_user("+919988770013")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    session_id = r.json()["session_id"]
    assert len(session_id) == 36  # UUID4 format


# ── Payment: confirm ───────────────────────────────────────────────────────────

def test_pay_confirm_valid_session():
    # Enroll + start
    token, _ = _bootstrap_user("+919988770014")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    start_r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    session_id = start_r.json()["session_id"]

    # Confirm
    r = client.post(
        "/api/v1/pay/confirm",
        headers={"Authorization": f"Bearer {token}"},
        data={"session_id": session_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert "tx_ref" in data
    assert data["amount"] > 0
    assert "recipient" in data
    assert "message" in data


def test_pay_confirm_invalid_session():
    token, _ = _bootstrap_user("+919988770015")
    r = client.post(
        "/api/v1/pay/confirm",
        headers={"Authorization": f"Bearer {token}"},
        data={"session_id": "00000000-0000-0000-0000-000000000000"},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 400
    assert r.json()["detail"]["error"] == "session_invalid"


def test_pay_confirm_session_single_use():
    """A session cannot be used twice."""
    token, _ = _bootstrap_user("+919988770016")
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    start_r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    session_id = start_r.json()["session_id"]

    # First confirm — should succeed
    client.post(
        "/api/v1/pay/confirm",
        headers={"Authorization": f"Bearer {token}"},
        data={"session_id": session_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )

    # Second confirm with same session — must fail
    r2 = client.post(
        "/api/v1/pay/confirm",
        headers={"Authorization": f"Bearer {token}"},
        data={"session_id": session_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r2.status_code == 400
    assert r2.json()["detail"]["error"] == "session_invalid"


# ── Transactions ───────────────────────────────────────────────────────────────

def test_get_transactions():
    token, user_id = _bootstrap_user("+919988770017")
    r = client.get("/api/v1/transactions", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["user_id"] == user_id
    assert isinstance(data["transactions"], list)
    assert "count" in data


def test_get_transactions_unknown_user():
    r = client.get("/api/v1/transactions")
    assert r.status_code == 403


# ── Full flow ─────────────────────────────────────────────────────────────────

def test_full_payment_flow():
    """
    End-to-end: enroll → pay/start → pay/confirm → check transactions.
    This is the same sequence as the curl tests.
    """
    user = "integration_test_user"
    token, user_id = _bootstrap_user("+919988770018")

    # 1. Enroll
    r = client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("voice.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200

    # 2. Start payment
    r = client.post(
        "/api/v1/pay/start",
        headers={"Authorization": f"Bearer {token}"},
        files={"audio": ("cmd.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200
    session_id = r.json()["session_id"]

    # 3. Confirm payment
    r = client.post(
        "/api/v1/pay/confirm",
        headers={"Authorization": f"Bearer {token}"},
        data={"session_id": session_id},
        files={"audio": ("phrase.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 200
    tx_ref = r.json()["tx_ref"]
    assert len(tx_ref) > 0

    # 4. Check transactions
    r = client.get("/api/v1/transactions", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    txns = r.json()["transactions"]
    assert any(t["tx_ref"] == tx_ref for t in txns), "Transaction not found in history"
