"""Command parser, JWT transaction initiate/confirm, history."""

from __future__ import annotations

import io
import os
import struct
import wave
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from main import app
from utils.command_parser import parse_payment_command

client = TestClient(app)

MOBILE = "+918877665544"


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 32000)
    return buf.getvalue()


WAV_BYTES = _wav_bytes()


def _jwt_for_new_user() -> tuple[str, str]:
    client.post("/api/v1/auth/register", json={"mobile": MOBILE})
    body = client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": MOBILE, "otp": "123456"},
    ).json()
    return body["access_token"], body["user_id"]


def test_command_parser_transfer():
    d = parse_payment_command("send 500 rupees to Aman Kumar")
    assert d["intent"] == "transfer"
    assert d["amount"] == 500
    assert d["recipient"] is not None
    assert "Aman" in d["recipient"]


def test_transaction_initiate_and_confirm_jwt():
    token, uid = _jwt_for_new_user()
    phrase = "bright star empty road"
    cmd_text = "send 500 rupees to Priya Sharma"

    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("v.wav", WAV_BYTES, "audio/wav")},
    )

    headers = {"Authorization": f"Bearer {token}"}

    with (
        patch("routers.payment.get_random_phrase", return_value=phrase),
        patch(
            "routers.payment.transcribe_command",
            side_effect=[cmd_text, phrase],
        ),
    ):
        start = client.post(
            "/api/v1/transaction/initiate",
            headers=headers,
            files={"audio": ("c.wav", WAV_BYTES, "audio/wav")},
        )
        assert start.status_code == 200
        sid = start.json()["session_id"]

        conf = client.post(
            "/api/v1/transaction/confirm",
            headers=headers,
            data={"session_id": sid},
            files={"audio": ("p.wav", WAV_BYTES, "audio/wav")},
        )
        assert conf.status_code == 200
        data = conf.json()
        assert data["success"] is True
        assert data.get("block") is not None


def test_transaction_history_requires_auth():
    r = client.get("/api/v1/transaction/history")
    assert r.status_code == 403


def test_transaction_history_after_payment():
    token, uid = _jwt_for_new_user()
    phrase = "bright star empty road"
    cmd_text = "send 200 rupees to Priya Sharma"

    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token}"},
        data={"consent_given": True},
        files={"audio": ("v.wav", WAV_BYTES, "audio/wav")},
    )
    headers = {"Authorization": f"Bearer {token}"}

    with (
        patch("routers.payment.get_random_phrase", return_value=phrase),
        patch(
            "routers.payment.transcribe_command",
            side_effect=[cmd_text, phrase],
        ),
    ):
        start = client.post(
            "/api/v1/transaction/initiate",
            headers=headers,
            files={"audio": ("c.wav", WAV_BYTES, "audio/wav")},
        )
        sid = start.json()["session_id"]
        client.post(
            "/api/v1/transaction/confirm",
            headers=headers,
            data={"session_id": sid},
            files={"audio": ("p.wav", WAV_BYTES, "audio/wav")},
        )

    hist = client.get("/api/v1/transaction/history", headers=headers)
    assert hist.status_code == 200
    h = hist.json()
    assert h["user_id"] == uid
    assert h["count"] >= 1


def test_transaction_confirm_forbidden_wrong_user():
    token_a, uid_a = _jwt_for_new_user()
    client.post(
        "/api/v1/enroll",
        headers={"Authorization": f"Bearer {token_a}"},
        data={"consent_given": True},
        files={"audio": ("v.wav", WAV_BYTES, "audio/wav")},
    )

    MOBILE_B = "+918877665543"
    client.post("/api/v1/auth/register", json={"mobile": MOBILE_B})
    token_b = client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": MOBILE_B, "otp": "123456"},
    ).json()["access_token"]

    phrase = "bright star empty road"
    cmd_text = "send 500 rupees to Priya Sharma"

    with (
        patch("routers.payment.get_random_phrase", return_value=phrase),
        patch("routers.payment.transcribe_command", return_value=cmd_text),
    ):
        start = client.post(
            "/api/v1/transaction/initiate",
            headers={"Authorization": f"Bearer {token_a}"},
            files={"audio": ("c.wav", WAV_BYTES, "audio/wav")},
        )
        sid = start.json()["session_id"]

    r = client.post(
        "/api/v1/transaction/confirm",
        headers={"Authorization": f"Bearer {token_b}"},
        data={"session_id": sid},
        files={"audio": ("p.wav", WAV_BYTES, "audio/wav")},
    )
    assert r.status_code == 403
