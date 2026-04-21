"""
In-memory OTP records and registered users (thread-safe).

Production would use Redis + a real user database.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Literal, Optional

from models.user import User

MOBILE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")

OTP_TTL_SECONDS = 120
OTP_RATE_LIMIT_WINDOW_SECONDS = 600
OTP_RATE_LIMIT_MAX_REQUESTS = 5
LOGIN_CHALLENGE_TTL_SECONDS = 120
Purpose = Literal["register", "login"]
USERS_PATH = Path("data") / "users.json"


def normalize_mobile(raw: str) -> str:
    m = raw.strip().replace(" ", "")
    if not MOBILE_RE.match(m):
        raise ValueError("invalid_mobile")
    if not m.startswith("+"):
        m = "+" + m
    return m


def generate_otp_code() -> str:
    if os.getenv("VOICEPAY_TESTING") == "1":
        return "123456"
    return f"{secrets.randbelow(900000) + 100000:06d}"


class AuthStore:
    """OTP challenges + user directory."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users_by_mobile: dict[str, User] = {}
        self._users_by_id: dict[str, User] = {}
        # mobile -> (otp, expires_at, purpose)
        self._otp: dict[str, tuple[str, float, Purpose]] = {}
        self._otp_history: dict[str, list[float]] = {}
        self._login_challenges: dict[str, dict[str, object]] = {}
        self._load_users_from_disk()

    def _load_users_from_disk(self) -> None:
        if not USERS_PATH.is_file():
            USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
            USERS_PATH.write_text("[]", encoding="utf-8")
            return

        try:
            payload = json.loads(USERS_PATH.read_text(encoding="utf-8") or "[]")
        except json.JSONDecodeError:
            payload = []

        if not isinstance(payload, list):
            payload = []

        for row in payload:
            try:
                user = User(
                    user_id=str(row["user_id"]),
                    mobile=str(row["mobile"]),
                    created_at=float(row["created_at"]),
                )
            except Exception:
                continue
            self._users_by_mobile[user.mobile] = user
            self._users_by_id[user.user_id] = user

    def _save_users_to_disk(self) -> None:
        USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {
                "user_id": user.user_id,
                "mobile": user.mobile,
                "created_at": user.created_at,
            }
            for user in sorted(self._users_by_id.values(), key=lambda item: item.created_at)
        ]
        temp_path = USERS_PATH.with_suffix(".json.tmp")
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(USERS_PATH)

    def _purge_expired_otp_history(self, mobile: str, now: float) -> list[float]:
        history = self._otp_history.get(mobile, [])
        window_start = now - OTP_RATE_LIMIT_WINDOW_SECONDS
        recent = [timestamp for timestamp in history if timestamp >= window_start]
        self._otp_history[mobile] = recent
        return recent

    def _enforce_rate_limit(self, mobile: str) -> None:
        now = time.time()
        recent = self._purge_expired_otp_history(mobile, now)
        if len(recent) >= OTP_RATE_LIMIT_MAX_REQUESTS:
            raise RuntimeError("otp_rate_limited")
        recent.append(now)
        self._otp_history[mobile] = recent

    def set_otp(self, mobile: str, purpose: Purpose) -> tuple[str, int]:
        self._enforce_rate_limit(mobile)
        otp = generate_otp_code()
        expires = time.time() + OTP_TTL_SECONDS
        with self._lock:
            self._otp[mobile] = (otp, expires, purpose)
        return otp, OTP_TTL_SECONDS

    def verify_otp(self, mobile: str, otp: str) -> Optional[Purpose]:
        """Return purpose if OTP matches and not expired; otherwise None."""
        now = time.time()
        with self._lock:
            rec = self._otp.get(mobile)
            if not rec:
                return None
            stored, exp, purpose = rec
            if now > exp or stored != otp.strip():
                return None
            del self._otp[mobile]
            return purpose

    def get_by_mobile(self, mobile: str) -> Optional[User]:
        with self._lock:
            return self._users_by_mobile.get(mobile)

    def get_by_id(self, user_id: str) -> Optional[User]:
        with self._lock:
            return self._users_by_id.get(user_id)

    def create_user(self, mobile: str) -> User:
        uid = str(uuid.uuid4())
        user = User(user_id=uid, mobile=mobile, created_at=time.time())
        with self._lock:
            if mobile in self._users_by_mobile:
                raise KeyError("already_registered")
            self._users_by_mobile[mobile] = user
            self._users_by_id[uid] = user
            self._save_users_to_disk()
        return user

    def create_login_challenge(self, user_id: str, phrase: str, language: str) -> dict[str, object]:
        challenge_id = str(uuid.uuid4())
        payload = {
            "challenge_id": challenge_id,
            "user_id": user_id,
            "phrase": phrase,
            "language": language,
            "expires_at": time.time() + LOGIN_CHALLENGE_TTL_SECONDS,
        }
        with self._lock:
            self._login_challenges[challenge_id] = payload
        return payload

    def get_login_challenge(self, challenge_id: str) -> dict[str, object] | None:
        with self._lock:
            challenge = self._login_challenges.get(challenge_id)
        if challenge is None:
            return None
        if float(challenge.get("expires_at", 0.0)) < time.time():
            with self._lock:
                self._login_challenges.pop(challenge_id, None)
            return None
        return dict(challenge)

    def consume_login_challenge(self, challenge_id: str) -> dict[str, object] | None:
        with self._lock:
            challenge = self._login_challenges.pop(challenge_id, None)
        if challenge is None:
            return None
        if float(challenge.get("expires_at", 0.0)) < time.time():
            return None
        return dict(challenge)

    def clear_all(self) -> None:
        """Used on shutdown / tests."""
        with self._lock:
            self._users_by_mobile.clear()
            self._users_by_id.clear()
            self._otp.clear()
            self._otp_history.clear()
            self._login_challenges.clear()
        try:
            USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
            USERS_PATH.write_text("[]", encoding="utf-8")
        except OSError:
            pass


auth_store = AuthStore()
