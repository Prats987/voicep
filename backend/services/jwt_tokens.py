"""HS256 JWT creation and validation for authenticated API routes."""

from __future__ import annotations

import os
import time
from typing import Any

import jwt

JWT_SECRET = os.getenv("JWT_SECRET", "voicepay-dev-secret-change-me-min-32b!")
JWT_ALG = "HS256"
JWT_EXPIRES_SECONDS = int(os.getenv("JWT_EXPIRES_SECONDS", str(7 * 24 * 3600)))


def create_access_token(*, user_id: str, mobile: str) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": user_id,
        "mobile": mobile,
        "iat": now,
        "exp": now + JWT_EXPIRES_SECONDS,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
