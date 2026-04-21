"""In-memory user entity for OTP + JWT authentication."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    """Registered VoicePay user (identified by internal user_id and mobile)."""

    user_id: str
    mobile: str
    created_at: float
