"""
OTP-based registration/login and JWT issuance.
"""

from __future__ import annotations

import logging
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from models.user import User
from schemas.user_schema import (
    LoginChallengeRequest,
    LoginChallengeResponse,
    LoginRequest,
    OTPVerifyRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserProfileResponse,
)
from services.auth_store import auth_store, normalize_mobile
from services.jwt_tokens import create_access_token
from services.speech_command import transcribe_command
from utils.phrase_generator import get_random_phrase
from routers.deps import get_current_user

try:
    from services.anti_spoofing import check_anti_spoofing
    _HAS_ANTISPOOF = True
except Exception:
    _HAS_ANTISPOOF = False
    check_anti_spoofing = None

try:
    from services.verify_speaker import verify_speaker
    _HAS_VOICEPRINT = True
except Exception:
    _HAS_VOICEPRINT = False
    verify_speaker = None

logger = logging.getLogger("voicepay.auth")
router = APIRouter()


def _normalize_phrase(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).strip().lower()
    normalized = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in normalized)
    return " ".join(normalized.split())


def _is_exact_phrase_match(expected: str, heard: str) -> bool:
    return _normalize_phrase(expected) == _normalize_phrase(heard)


def _otp_rate_limit_error() -> HTTPException:
    return HTTPException(
        status_code=429,
        detail={"error": "otp_rate_limited", "message": "Too many OTP requests. Please wait and try again."},
    )


@router.post("/auth/register", response_model=RegisterResponse)
async def register(body: RegisterRequest):
    try:
        mobile = normalize_mobile(body.mobile)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_mobile", "message": "Use E.164 style, e.g. +919876543210"},
        ) from None

    if auth_store.get_by_mobile(mobile):
        raise HTTPException(
            status_code=409,
            detail={"error": "already_registered", "message": "This number is already registered. Use login."},
        )

    try:
        _, ttl = auth_store.set_otp(mobile, "register")
    except RuntimeError as exc:
        if str(exc) == "otp_rate_limited":
            raise _otp_rate_limit_error() from None
        raise
    logger.info("OTP issued for register mobile=%s", mobile[:4] + "…")
    return RegisterResponse(
        mobile=mobile,
        message="OTP sent (dev: use 123456 when VOICEPAY_TESTING=1).",
        expires_in_seconds=ttl,
    )


@router.post("/auth/login", response_model=RegisterResponse)
async def login_request_otp(body: LoginRequest):
    try:
        mobile = normalize_mobile(body.mobile)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_mobile", "message": "Use E.164 style, e.g. +919876543210"},
        ) from None

    if not auth_store.get_by_mobile(mobile):
        raise HTTPException(
            status_code=404,
            detail={"error": "not_registered", "message": "No account for this mobile. Register first."},
        )

    try:
        _, ttl = auth_store.set_otp(mobile, "login")
    except RuntimeError as exc:
        if str(exc) == "otp_rate_limited":
            raise _otp_rate_limit_error() from None
        raise
    logger.info("OTP issued for login mobile=%s", mobile[:4] + "…")
    return RegisterResponse(
        mobile=mobile,
        message="OTP sent (dev: use 123456 when VOICEPAY_TESTING=1).",
        expires_in_seconds=ttl,
    )


@router.post("/auth/verify-otp", response_model=TokenResponse)
async def verify_otp(body: OTPVerifyRequest):
    try:
        mobile = normalize_mobile(body.mobile)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_mobile"},
        ) from None

    purpose = auth_store.verify_otp(mobile, body.otp)
    if purpose is None:
        raise HTTPException(
            status_code=400,
            detail={"error": "invalid_otp", "message": "Wrong or expired OTP."},
        )

    if purpose != "register":
        raise HTTPException(
            status_code=400,
            detail={"error": "login_requires_voice_challenge", "message": "Use /auth/login/challenge for login."},
        )

    user: User | None = auth_store.get_by_mobile(mobile)

    if user is not None:
        raise HTTPException(
            status_code=409,
            detail={"error": "already_registered", "message": "Account already exists."},
        )
    try:
        user = auth_store.create_user(mobile)
    except KeyError:
        raise HTTPException(status_code=409, detail={"error": "already_registered"}) from None

    token = create_access_token(user_id=user.user_id, mobile=user.mobile)
    return TokenResponse(access_token=token, user_id=user.user_id, mobile=user.mobile)


@router.post("/auth/login/challenge", response_model=LoginChallengeResponse)
async def login_challenge(body: LoginChallengeRequest):
    try:
        mobile = normalize_mobile(body.mobile)
    except ValueError:
        raise HTTPException(status_code=422, detail={"error": "invalid_mobile"}) from None

    if not auth_store.get_by_mobile(mobile):
        raise HTTPException(
            status_code=404,
            detail={"error": "not_registered", "message": "No account for this mobile. Register first."},
        )

    purpose = auth_store.verify_otp(mobile, body.otp)
    if purpose != "login":
        raise HTTPException(
            status_code=400,
            detail={"error": "invalid_otp", "message": "Wrong or expired OTP."},
        )

    user = auth_store.get_by_mobile(mobile)
    if user is None:
        raise HTTPException(status_code=404, detail={"error": "not_registered"})

    enc_path = Path("enrolled_voices") / f"{user.user_id}.enc"
    if not enc_path.exists():
        raise HTTPException(
            status_code=403,
            detail={"error": "voice_enrollment_required", "message": "Enroll voice before voice login."},
        )

    language = body.lang if body.lang in {"en", "hi"} else "en"
    phrase = get_random_phrase(language)
    challenge = auth_store.create_login_challenge(user.user_id, phrase, language)

    return LoginChallengeResponse(
        challenge_id=str(challenge["challenge_id"]),
        phrase=phrase,
        lang=language,
        expires_in_seconds=120,
        message="Speak the displayed phrase to complete login.",
    )


@router.post("/auth/login/verify", response_model=TokenResponse)
async def login_verify(
    audio: UploadFile = File(...),
    challenge_id: str = Form(...),
    lang_hint: str | None = Form(None),
):
    challenge = auth_store.consume_login_challenge(challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=400,
            detail={"error": "challenge_invalid", "message": "Login challenge not found or expired."},
        )

    user_id = str(challenge["user_id"])
    expected_phrase = str(challenge["phrase"])
    language = lang_hint if lang_hint in {"en", "hi"} else str(challenge.get("language", "en"))
    user = auth_store.get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail={"error": "user_not_found"})

    if not _HAS_ANTISPOOF or not _HAS_VOICEPRINT:
        raise HTTPException(
            status_code=503,
            detail={"error": "service_unavailable", "message": "Voice login is not configured on this server."},
        )

    from services.audio_utils import save_upload_as_temp_wav

    with save_upload_as_temp_wav(audio) as wav_path:
        spoof = check_anti_spoofing(wav_path, session_id=challenge_id)
        if not spoof.passed:
            raise HTTPException(
                status_code=401,
                detail={"error": "anti_spoof_failed", "message": spoof.reason},
            )

        heard = transcribe_command(Path(wav_path), language=language)
        if not heard or not _is_exact_phrase_match(expected_phrase, heard):
            raise HTTPException(
                status_code=401,
                detail={"error": "phrase_mismatch", "message": "Login phrase did not match."},
            )

        voice = verify_speaker(wav_path, user.user_id)
        if not voice.get("passed", False):
            raise HTTPException(
                status_code=401,
                detail={"error": "voice_mismatch", "message": "Voice verification failed."},
            )

    token = create_access_token(user_id=user.user_id, mobile=user.mobile)
    return TokenResponse(access_token=token, user_id=user.user_id, mobile=user.mobile)


@router.get("/auth/me", response_model=UserProfileResponse)
async def me(user: User = Depends(get_current_user)):
    """Validate Bearer token and return the current user."""
    return UserProfileResponse(user_id=user.user_id, mobile=user.mobile)
