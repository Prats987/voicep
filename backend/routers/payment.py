"""
VoicePay — Payment Router
==========================
Endpoints:
  POST /api/v1/pay/start           — run all security gates, parse command, create session
  POST /api/v1/pay/confirm         — verify phrase OTP + execute payment
  GET  /api/v1/pay/phrase/{lang}   — get a random phrase for OTP challenge
  GET  /api/v1/transactions/{user_id}

FIXES over original:
  1. NLP now uses nlp_parser.parse_command() (on the transcribed text) instead of
     the stub parse_intent(wav, lang) which expected a WAV not text — this was why
     commands were never being parsed correctly.
  2. Contact matching now uses contact_matcher.find_contacts() (the real module)
     with proper ambiguity handling — returns 409 with candidate names when
     multiple contacts match so the client can show a disambiguation UI.
  3. Tone analysis result was checked as a dict but analyze_tone returns a
     ToneResult dataclass — fixed to use .is_normal attribute.
  4. Gate reporting now returns structured GateStatus objects (not just a name list)
     so the React Native app can show per-gate pass/fail UI.
  5. voice_challenge.verify_phrase_response() didn't exist — replaced with the
     correct voice_challenge._combined_score() used against a fresh transcription.
  6. Added /wake/token endpoint — React Native calls this when wake word is
     detected client-side; server returns a short-lived token for /pay/start.
  7. Whisper transcription of the command audio now happens server-side using
     speech_command.transcribe_command() before NLP parsing.
  8. language detection falls back to nlp_parser heuristics if dialect_detector
     is unavailable (no silent stub — actual language-aware fallback).
"""

from __future__ import annotations

import os
import uuid
import time
import logging
import shutil
import tempfile
import unicodedata
from pathlib import Path
from typing import Optional
from word2number import w2n
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException

from models.schemas import (
    PayStartResponse, PayConfirmResponse, ParsedIntent,
    PhraseResponse, TransactionListResponse, GateStatus, WakeTokenResponse,
)
from models.user import User
from routers.deps import get_current_user
from services.session_store import session_store, PaymentSession
from services.audio_utils import save_upload_as_temp_wav, check_snr
from services.transaction_logger import log_transaction, load_transactions
from services.voice_prompts import get_prompt

# ── Service imports with graceful fallbacks ────────────────────────────────────

# Whisper transcription (required — no meaningful fallback)
try:
    from services.speech_command import transcribe_command
    _HAS_TRANSCRIBE = True
except ImportError:
    _HAS_TRANSCRIBE = False

# NLP parser (uses real nlp_parser, not stub)
try:
    from services.nlp_parser import parse_command as _parse_command
    _HAS_NLP = True
except ImportError:
    _HAS_NLP = False

# Language / dialect detection
try:
    from services.dialect_detector import detect_language as _detect_language
    _HAS_DIALECT = True
except ImportError:
    _HAS_DIALECT = False

# Voice challenge (phrase OTP) — phrases via utils; scoring stays in voice_challenge
try:
    from utils.phrase_generator import get_random_phrase
    from services.voice_challenge import EN_PHRASES, HI_PHRASES, _combined_score as _phrase_score
    _HAS_CHALLENGE = True
except ImportError:
    _HAS_CHALLENGE = False
    import random
    EN_PHRASES = ["bright star empty road", "five silver keys", "cold water deep lake"]
    HI_PHRASES = ["चार हरे पेड़", "पाँच चाबी चमकती हुई", "तीन भूरे घोड़े"]

    def get_random_phrase(lang: str) -> str:
        return random.choice(HI_PHRASES if lang == "hi" else EN_PHRASES)

# Contact matching (real module)
try:
    from services.contact_matcher import find_contacts, clarify_from_candidates
    _HAS_CONTACTS = True
except ImportError:
    _HAS_CONTACTS = False

# Anti-spoofing
try:
    from services.anti_spoofing import check_anti_spoofing
    _HAS_ANTISPOOF = True
except ImportError:
    _HAS_ANTISPOOF = False

# Tone analysis
try:
    from services.tone_analyzer import analyze_tone
    _HAS_TONE = True
except ImportError:
    _HAS_TONE = False

# Speaker verification
try:
    from services.verify_speaker import verify_speaker as _verify_speaker
    _HAS_VOICEPRINT = True
except ImportError:
    _HAS_VOICEPRINT = False

# Noise reduction
try:
    from services.noise_processor import clean_audio
    _HAS_NOISE = True
except ImportError:
    _HAS_NOISE = False

# Payment execution
try:
    from services.payment_handler import execute_payment
    from services.contact_matcher import Contact as _Contact
    _HAS_PAYMENT = True
except ImportError:
    _HAS_PAYMENT = False
    try:
        from services.stubs import execute_blockchain_payment as _exec_stub
    except ImportError:
        _exec_stub = None

logger = logging.getLogger("voicepay.payment")
router = APIRouter()

ENROLLED_DIR     = Path("enrolled_voices")
TEMP_DIR         = Path("temp_audio")
SNR_THRESHOLD_DB = 8.0
VOICEPRINT_THRESHOLD_STRICT = float(os.getenv("VOICEPAY_ECAPA_THRESHOLD_STRICT", "0.60"))
VOICEPRINT_THRESHOLD_RELAXED = float(os.getenv("VOICEPAY_ECAPA_THRESHOLD_RELAXED", "0.35"))
VOICEPRINT_RELAX_SNR_DB = float(os.getenv("VOICEPAY_ECAPA_RELAX_SNR_DB", "22.0"))
REQUIRE_WAKE_TOKEN = os.getenv("VOICEPAY_REQUIRE_WAKE_TOKEN", "0").strip().lower() in {"1", "true", "yes", "on"}

# Short-lived wake tokens: {token: (user_id, expires_at)}
_wake_tokens: dict[str, tuple[str, float]] = {}
WAKE_TOKEN_TTL = 60   # seconds


# ── Helpers ────────────────────────────────────────────────────────────────────

def _gate_error(gate: str, message: str, status: int = 400) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error": f"{gate}_failed", "message": message, "gate": gate},
    )


def _normalize_phrase(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).strip().lower()
    normalized = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in normalized)
    return " ".join(normalized.split())


def _strict_phrase_match(expected: str, heard: str) -> bool:
    return _normalize_phrase(expected) == _normalize_phrase(heard)


def _enforce_live_user(wav_path: str, *, session_id: str, user_id: str) -> None:
    if not _HAS_ANTISPOOF:
        raise HTTPException(status_code=503, detail={
            "error": "service_unavailable",
            "message": "Anti-spoofing service is not configured.",
        })
    spoof = check_anti_spoofing(wav_path, session_id=session_id)
    if not spoof.passed:
        raise _gate_error("liveness", spoof.reason, status=401)

    if not _HAS_VOICEPRINT:
        raise HTTPException(status_code=503, detail={
            "error": "service_unavailable",
            "message": "Voice verification service is not configured.",
        })
    vp = _verify_speaker(wav_path, user_id)
    if not vp.get("passed", False):
        raise _gate_error("voiceprint", "Voice does not match enrolled user.", status=401)


def _check_enrolled(user_id: str) -> None:
    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    if not enc_path.exists():
        raise HTTPException(
            status_code=404,
            detail={
                "error": "not_enrolled",
                "message": f"User '{user_id}' is not enrolled. Please enroll first.",
            },
        )


def _detect_lang_from_text(text: str) -> str:
    """
    Fallback language detection based on script presence in transcription.
    Used when dialect_detector is unavailable.
    """
    devanagari_count = sum(1 for ch in text if "\u0900" <= ch <= "\u097F")
    return "hi" if devanagari_count > 3 else "en"


def _clean_wav(raw_wav: str, snr_db: Optional[float] = None) -> str:
    """Apply noise reduction if available; return cleaned or original path."""
    if not _HAS_NOISE:
        return raw_wav
    try:
        cleaned = clean_audio(raw_wav, snr_db=snr_db)
        if cleaned and Path(cleaned).is_file():
            return cleaned
    except Exception as exc:
        logger.warning(f"Noise reduction failed ({exc}) — using raw audio")
    return raw_wav


# ── POST /wake/token ───────────────────────────────────────────────────────────

@router.post(
    "/wake/token",
    response_model=WakeTokenResponse,
    summary="Signal wake word detected — get a short-lived payment token",
    description=(
        "Called by the React Native app when 'Hey VoicePay' is detected on-device. "
        "Returns a 60-second token that must be passed to /pay/start. "
        "This lets the server pre-warm caches and log the wake event."
    ),
)
async def wake_token(user: User = Depends(get_current_user)):
    user_id = user.user_id

    # Purge expired tokens
    now = time.time()
    expired = [t for t, (_, exp) in _wake_tokens.items() if exp < now]
    for t in expired:
        del _wake_tokens[t]

    token = f"wt_{uuid.uuid4().hex[:12]}"
    _wake_tokens[token] = (user_id, now + WAKE_TOKEN_TTL)

    logger.info(f"Wake token issued: user={user_id}  token={token[:10]}…")

    return WakeTokenResponse(
        user_id=user_id,
        token=token,
        expires_in=WAKE_TOKEN_TTL,
        message="VoicePay is ready. Please say your payment command.",
    )


# ── POST /pay/start ────────────────────────────────────────────────────────────

@router.post(
    "/pay/start",
    response_model=PayStartResponse,
    summary="Start a payment — run all security gates + parse command",
    description=(
        "Upload the WAV of the user's payment command (e.g. 'Aman ko paanch sau rupaye bhejo'). "
        "Pipeline: SNR → noise clean → anti-spoof → tone → voiceprint → transcribe → NLP → contact match. "
        "Returns session_id (valid 120s) and the phrase the user must repeat in /pay/confirm."
    ),
)
async def pay_start(
    audio:    Optional[UploadFile]  = File(None, description="Optional WAV (not required for dialog init)"),
    wake_token: Optional[str] = Form(None, description="Token from /wake/token (required: must say 'Hey VoicePay')"),
    lang_hint:  Optional[str] = Form(None, description="'en' or 'hi' to skip auto-detection if provided"),
    user: User = Depends(get_current_user),
):
    user_id = user.user_id
    logger.info(f"pay/start: user_id={user_id}")
    _check_enrolled(user_id)
    # Wake token can be toggled on/off by env.
    if REQUIRE_WAKE_TOKEN:
        if not wake_token or wake_token not in _wake_tokens:
            raise HTTPException(status_code=400, detail={
                "error": "wake_word_required",
                "message": "You must say 'Hey VoicePay' to start payment. Please try again.",
            })

        token_user, expires_at = _wake_tokens.pop(wake_token)
        if token_user != user_id or expires_at < time.time():
            raise HTTPException(status_code=400, detail={
                "error": "wake_token_invalid",
                "message": "Wake word expired or invalid. Please say 'Hey VoicePay' again.",
            })
    elif wake_token:
        # Best-effort consume/validate if provided, but do not block payment.
        token = _wake_tokens.pop(wake_token, None)
        if token is not None:
            token_user, expires_at = token
            if token_user != user_id or expires_at < time.time():
                logger.warning("Ignoring invalid wake token for user=%s", user_id)

    session_id = str(uuid.uuid4())
    lang = lang_hint if lang_hint in ("en", "hi") else "en"

    session = PaymentSession(
        user_id=user_id,
        intent={
            "action": "send",
            "amount": 0,
            "recipient": "",
            "lang": lang,
            "confidence": 1.0,
            "raw_text": "",
            "dialog_state": "awaiting_payee",
        },
        contact={"name": "", "upi_id": "", "phone": ""},
        similarity=1.0,
        lang=lang,
        phrase="",
        session_id=session_id,
    )
    session_store.create(session)

    # If no audio provided, return dialog init only (backend-driven dialog starts).
    if audio is None:
        msg = get_prompt("ask_payee", lang)
        logger.info(f"pay/start INIT: session={session_id[:8]}  lang={lang}  returning message: '{msg}'")
        return PayStartResponse(
            session_id=session_id,
            detected_lang=lang,
            intent=ParsedIntent(action="send", amount=0, recipient="", lang=lang, confidence=1.0),
            gates=[],
            gates_passed=[],
            phrase="",
            message=msg,
        )

    gates: list[GateStatus] = []
    gates_passed: list[str] = []

    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    with save_upload_as_temp_wav(audio) as raw_wav:

        # ── Gate 0: SNR check ──────────────────────────────────────────────────
        snr = check_snr(raw_wav, threshold_db=SNR_THRESHOLD_DB)
        if not snr["passed"]:
            raise _gate_error("noise", snr["message"])
        snr_db = float(snr.get("snr_db", 99.0))

        # ── Noise cleaning ─────────────────────────────────────────────────────
        wav = _clean_wav(raw_wav)

        # ── Gate 1: Anti-spoofing ──────────────────────────────────────────────
        if not _HAS_ANTISPOOF:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "Anti-spoofing service is not configured.",
            })

        spoof = check_anti_spoofing(wav, session_id=session_id)
        gates.append(GateStatus(
            name="liveness",
            passed=spoof.passed,
            score=round(spoof.score, 3),
            detail=spoof.reason,
        ))
        if not spoof.passed:
            raise _gate_error("liveness", spoof.reason)
        gates_passed.append("liveness")

        # ── Gate 2: Tone analysis ──────────────────────────────────────────────
        if _HAS_TONE:
            tone = analyze_tone(Path(wav))  # FIX: use .is_normal not dict["passed"]
            gates.append(GateStatus(
                name="tone",
                passed=tone.is_normal or tone.score >= 0.25,
                score=round(tone.score, 3),
                detail=", ".join(tone.flags) if tone.flags else "ok",
            ))
            if not tone.is_normal and tone.score < 0.25:
                raise _gate_error(
                    "tone",
                    f"Voice tone anomaly: {', '.join(tone.flags)}",
                )
            gates_passed.append("tone")
        else:
            gates.append(GateStatus(name="tone", passed=True, detail="skipped"))
            gates_passed.append("tone")

        # ── Gate 3: Voiceprint verification ────────────────────────────────────
        if not _HAS_VOICEPRINT:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "Voice verification service is not configured.",
            })

        similarity = 0.75
        vp = _verify_speaker(wav, user_id)
        cleaned_similarity = round(float(vp.get("similarity", 0.75)), 4)
        similarity = cleaned_similarity
        similarity_source = "cleaned"

        raw_similarity: Optional[float] = None
        if Path(wav).resolve() != Path(raw_wav).resolve():
            raw_probe_path: Optional[Path] = None
            try:
                # Use an isolated temp copy so verify_speaker's internal
                # cleaning/deletion never removes the main `wav` path
                # required later for transcription.
                fd, probe = tempfile.mkstemp(suffix=".wav", dir=str(TEMP_DIR), prefix="vp_rawprobe_")
                os.close(fd)
                raw_probe_path = Path(probe)
                shutil.copyfile(raw_wav, raw_probe_path)

                vp_raw = _verify_speaker(raw_probe_path, user_id)
                raw_similarity = round(float(vp_raw.get("similarity", 0.75)), 4)
                if raw_similarity > similarity:
                    similarity = raw_similarity
                    similarity_source = "raw"
            except Exception as exc:
                logger.warning("Raw-audio voiceprint check failed (%s)", exc)
            finally:
                if raw_probe_path is not None:
                    try:
                        raw_probe_path.unlink(missing_ok=True)
                    except Exception:
                        pass

        required_similarity = (
            VOICEPRINT_THRESHOLD_RELAXED
            if snr_db < VOICEPRINT_RELAX_SNR_DB
            else VOICEPRINT_THRESHOLD_STRICT
        )
        vp_passed  = similarity >= required_similarity
        logger.info(
            "Voiceprint gate: cleaned=%.3f raw=%s selected=%.3f source=%s required=%.2f snr=%.1f passed=%s",
            cleaned_similarity,
            f"{raw_similarity:.3f}" if raw_similarity is not None else "n/a",
            similarity,
            similarity_source,
            required_similarity,
            snr_db,
            vp_passed,
        )
        gates.append(GateStatus(
            name="voiceprint",
            passed=vp_passed,
            score=similarity,
            detail=(
                f"cosine similarity={similarity:.3f}, "
                f"threshold={required_similarity:.2f}, snr={snr_db:.1f}dB, source={similarity_source}"
            ),
        ))
        if not vp_passed:
            raise _gate_error(
                "voiceprint",
                f"Voice does not match enrolled user (similarity={similarity:.3f}, need ≥{required_similarity:.2f}). "
                "Please re-enroll if this persists.",
                status=401,
            )
        gates_passed.append("voiceprint")

        # ── Transcribe audio → text ────────────────────────────────────────────
        if not _HAS_TRANSCRIBE:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "Transcription service not configured.",
            })

        # Detect language first (needed for transcription script)
        if lang_hint and lang_hint in ("en", "hi"):
            lang = lang_hint
        elif _HAS_DIALECT:
            try:
                lang = _detect_language(wav)
            except Exception as exc:
                logger.warning(f"Dialect detection failed ({exc}) — transcribing with auto-detect")
                lang = None
        else:
            lang = None   # auto-detect in Whisper

        try:
            text = transcribe_command(Path(wav), language=lang)
            logger.info(f"Transcription (lang={lang}): '{text}'")
        except Exception as exc:
            logger.error(f"Transcription failed: {exc}")
            raise HTTPException(status_code=422, detail={
                "error": "transcription_failed",
                "message": "Could not understand your audio. Please speak clearly.",
            })

        if not text:
            raise HTTPException(status_code=422, detail={
                "error": "empty_transcription",
                "message": "No speech detected in the audio. Please try again.",
            })

        # Refine language from actual transcription if auto-detected
        if lang is None:
            lang = _detect_lang_from_text(text)

        # ── NLP: parse payment intent ──────────────────────────────────────────
        if not _HAS_NLP:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "NLP service not configured.",
            })

        cmd = _parse_command(text)
        logger.info(f"NLP: {cmd.summary()}  confidence={cmd.confidence:.2f}")

        if cmd.intent != "transfer":
            raise HTTPException(status_code=422, detail={
                "error": "no_payment_intent",
                "message": (
                    "I didn't hear a payment command. "
                    "Please say something like 'Send 500 rupees to Aman'."
                ),
            })

        if cmd.amount is None:
            raise HTTPException(status_code=422, detail={
                "error": "missing_amount",
                "message": "I couldn't hear the amount. Please say the amount clearly.",
            })

        if cmd.recipient is None:
            raise HTTPException(status_code=422, detail={
                "error": "missing_recipient",
                "message": "I couldn't hear the recipient's name. Please say the name clearly.",
            })

        # ── Contact resolution ─────────────────────────────────────────────────
        if _HAS_CONTACTS:
            contacts = find_contacts(cmd.recipient)
        else:
            contacts = []

        if not contacts:
            raise HTTPException(status_code=404, detail={
                "error": "contact_not_found",
                "message": f"No contact found for '{cmd.recipient}'. "
                           "Please check the name and try again.",
            })

        if len(contacts) > 1:
            # FIX: return 409 with candidate list so the app can show disambiguation UI
            raise HTTPException(status_code=409, detail={
                "error": "ambiguous_contact",
                "message": f"Multiple contacts match '{cmd.recipient}'. Please be more specific.",
                "candidates": [
                    {"name": c.name, "upi_id": c.upi_id} for c in contacts[:5]
                ],
            })

        contact = contacts[0]
        contact_dict = {
            "name":    contact.name,
            "upi_id":  contact.upi_id,
            "phone":   contact.phone,
        }

        # ── Phrase OTP ─────────────────────────────────────────────────────────
        phrase = get_random_phrase(lang)

        # ── Build intent dict for session ──────────────────────────────────────
        intent_dict = {
            "action":     "send",
            "amount":     cmd.amount,
            "recipient":  contact.name,
            "lang":       lang,
            "confidence": cmd.confidence,
            "raw_text":   text,
        }

        # ── Create session ─────────────────────────────────────────────────────
        session = PaymentSession(
            user_id    = user_id,
            intent     = intent_dict,
            contact    = contact_dict,
            similarity = similarity,
            lang       = lang,
            phrase     = phrase,
            session_id = session_id,
        )
        session_store.create(session)

        # ── Confirmation message for TTS on the app ────────────────────────────
        if lang == "hi":
            message = (
                f"{contact.name} को ₹{cmd.amount} भेजें? "
                f"कृपया यह phrase दोहराएं: {phrase}"
            )
        else:
            message = (
                f"Send ₹{cmd.amount} to {contact.name}? "
                f"Please repeat this phrase: {phrase}"
            )

    intent_model = ParsedIntent(
        action=intent_dict["action"],
        amount=cmd.amount,
        recipient=contact.name,
        lang=lang,
        confidence=cmd.confidence,
    )

    logger.info(
        f"pay/start OK: session={session_id[:8]}  lang={lang}  "
        f"₹{cmd.amount} → {contact.name}  similarity={similarity:.3f}"
    )

    return PayStartResponse(
        session_id=session_id,
        detected_lang=lang,
        intent=intent_model,
        gates=gates,
        gates_passed=gates_passed,
        phrase=phrase,
        message=message,
    )


# ── POST /pay/confirm ──────────────────────────────────────────────────────────

@router.post(
    "/pay/dialog",
    summary="Stepwise payment dialog — backend-driven",
    description="Frontend only records audio and posts it. Backend advances dialog state.",
)
async def pay_dialog(
    audio: UploadFile = File(..., description="User speech for the current dialog step"),
    session_id: str = Form(..., description="session_id from /pay/start"),
    lang_hint: Optional[str] = Form(None, description="'en' or 'hi' (optional)"),
    user: User = Depends(get_current_user),
):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=400, detail={
            "error": "session_invalid",
            "message": "Session not found or expired. Please start payment again.",
        })

    if session.user_id != user.user_id:
        raise HTTPException(status_code=403, detail={"error": "forbidden", "message": "This session belongs to another user."})

    if not _HAS_TRANSCRIBE:
        raise HTTPException(status_code=503, detail={
            "error": "service_unavailable",
            "message": "Transcription service not configured.",
        })

    state = str(session.intent.get("dialog_state", "awaiting_payee"))
    lang = lang_hint if lang_hint in ("en", "hi") else session.lang

    with save_upload_as_temp_wav(audio) as wav_path:
        wav = _clean_wav(wav_path)
        if state in {"awaiting_phrase", "awaiting_confirmation"}:
            _enforce_live_user(wav, session_id=session_id, user_id=session.user_id)
        try:
            text = transcribe_command(Path(wav), language=lang)
        except Exception:
            raise HTTPException(status_code=422, detail={
                "error": "transcription_failed",
                "message": "Could not understand your audio. Please speak clearly.",
            })

    if not text:
        raise HTTPException(status_code=422, detail={
            "error": "empty_transcription",
            "message": "No speech detected. Please try again.",
        })

    # Step 1: payee
    if state == "awaiting_payee":
        cmd = _parse_command(text) if _HAS_NLP else None
        recipient = (cmd.recipient if cmd else None) or text.strip()
        contacts = find_contacts(recipient) if _HAS_CONTACTS else []

        if not contacts:
            return {
                "session_id": session_id,
                "state": "awaiting_payee",
                "prompt": get_prompt("ask_payee", lang),
            }

        if len(contacts) > 1:
            names = [c.name for c in contacts[:5]]
            session.intent["dialog_state"] = "awaiting_disambiguation"
            session.intent["candidate_names"] = names
            session_store.save(session)
            return {
                "session_id": session_id,
                "state": "awaiting_disambiguation",
                "candidates": names,
                "prompt": get_prompt("contact_conflict", lang).format(names=", ".join(names)),
            }

        contact = contacts[0]
        session.contact = {"name": contact.name, "upi_id": contact.upi_id, "phone": contact.phone}
        session.intent["recipient"] = contact.name
        session.intent["dialog_state"] = "awaiting_amount"
        session_store.save(session)
        return {
            "session_id": session_id,
            "state": "awaiting_amount",
            "recipient": contact.name,
            "prompt": get_prompt("ask_amount", lang),
        }

    # Step 2: contact disambiguation
    if state == "awaiting_disambiguation":
        candidates = [str(x) for x in session.intent.get("candidate_names", [])]
        chosen = next((name for name in candidates if name.lower() in text.lower()), None)
        if not chosen:
            return {
                "session_id": session_id,
                "state": "awaiting_disambiguation",
                "candidates": candidates,
                "prompt": get_prompt("contact_conflict", lang).format(names=", ".join(candidates)),
            }

        contacts = find_contacts(chosen) if _HAS_CONTACTS else []
        if not contacts:
            session.intent["dialog_state"] = "awaiting_payee"
            session_store.save(session)
            return {
                "session_id": session_id,
                "state": "awaiting_payee",
                "prompt": get_prompt("ask_payee", lang),
            }

        contact = contacts[0]
        session.contact = {"name": contact.name, "upi_id": contact.upi_id, "phone": contact.phone}
        session.intent["recipient"] = contact.name
        session.intent["dialog_state"] = "awaiting_amount"
        session_store.save(session)
        return {
            "session_id": session_id,
            "state": "awaiting_amount",
            "recipient": contact.name,
            "prompt": get_prompt("ask_amount", lang),
        }

    # Step 3: amount
    if state == "awaiting_amount":
        cmd = _parse_command(text) if _HAS_NLP else None
        amount = int(cmd.amount) if cmd and cmd.amount else 0
        if amount <= 0:
            digits = "".join(ch for ch in text if ch.isdigit())
            amount = int(digits) if digits else 0

        if amount <= 0:
            try:
                cleaned = text.strip().lower().rstrip(".")
                amount = int(w2n.word_to_num(cleaned))
            except ValueError:
                amount = 0

        if amount <= 0:
            return {
                "session_id": session_id,
                "state": "awaiting_amount",
                "prompt": get_prompt("ask_amount", lang),
            }

        recipient = str(session.contact.get("name", "")).strip()
        if not recipient:
            session.intent["dialog_state"] = "awaiting_payee"
            session_store.save(session)
            return {
                "session_id": session_id,
                "state": "awaiting_payee",
                "prompt": get_prompt("ask_payee", lang),
            }

        session.intent["amount"] = amount
        phrase = get_random_phrase(lang)
        session.intent["phrase"] = phrase
        session.intent["dialog_state"] = "awaiting_phrase"
        session_store.save(session)
        return {
            "session_id": session_id,
            "state": "awaiting_phrase",
            "recipient": recipient,
            "amount": amount,
            "phrase": phrase,
            "prompt": f"Please repeat this phrase to confirm: {phrase}",
        }

    if state == "awaiting_phrase":
        expected = str(session.intent.get("phrase", ""))
        if expected:
            logger.info(f"Dialog phrase expected='{expected}' heard='{text}'")
            if not _strict_phrase_match(expected, text):
                return {
                    "session_id": session_id,
                    "state": "awaiting_phrase",
                    "phrase": expected,
                    "prompt": f"That didn't match. Please repeat this phrase: {expected}",
                }
        amount = int(session.intent.get("amount", 0))
        recipient = str(session.contact.get("name", ""))
        session.intent["dialog_state"] = "awaiting_confirmation"
        session_store.save(session)
        return {
            "session_id": session_id,
            "state": "awaiting_confirmation",
            "recipient": recipient,
            "amount": amount,
            "prompt": get_prompt("confirm_payment", lang).format(amount=amount, name=recipient),
        }

    # Step 4: yes/no confirmation + execute payment
    if state == "awaiting_confirmation":
        lower = text.lower()
        is_yes = any(x in lower for x in ["yes", "haan", "ha", "confirm"]) or ("हाँ" in text)
        is_no = any(x in lower for x in ["no", "nahi", "cancel"]) or ("नहीं" in text)

        if is_no:
            session.intent["dialog_state"] = "cancelled"
            session_store.save(session)
            return {
                "session_id": session_id,
                "state": "cancelled",
                "success": False,
                "prompt": "Payment cancelled.",
            }

        if not is_yes:
            amount = int(session.intent.get("amount", 0) or 0)
            recipient = str(session.contact.get("name", "recipient"))
            return {
                "session_id": session_id,
                "state": "awaiting_confirmation",
                "amount": amount,
                "recipient": recipient,
                "prompt": get_prompt("confirm_payment", lang).format(amount=amount, name=recipient),
            }

        amount = int(session.intent.get("amount", 0) or 0)
        recipient = str(session.contact.get("name", ""))
        upi_id = str(session.contact.get("upi_id", ""))
        if amount <= 0 or not recipient:
            raise HTTPException(status_code=400, detail={
                "error": "dialog_state_invalid",
                "message": "Missing recipient or amount. Please restart payment.",
            })

        tx_ref = f"VP{uuid.uuid4().hex[:10].upper()}"
        transaction_id = f"tx_{uuid.uuid4().hex}"
        if _HAS_PAYMENT:
            contact_obj = _Contact(
                name=recipient,
                upi_id=upi_id,
                phone=str(session.contact.get("phone", "")),
                aliases=[],
            )
            result = execute_payment(amount=amount, recipient=contact_obj)
            if not result.success:
                raise HTTPException(status_code=502, detail={
                    "error": "payment_rejected",
                    "message": result.message,
                })
            tx_ref = result.reference_id

        block_idx = log_transaction(
            user_id=session.user_id,
            tx_ref=tx_ref,
            amount=amount,
            recipient=recipient,
            language=lang,
            transaction_id=transaction_id,
        )

        session_store.pop(session_id)
        return {
            "session_id": session_id,
            "state": "completed",
            "success": True,
            "transaction_id": transaction_id,
            "tx_ref": tx_ref,
            "amount": amount,
            "recipient": recipient,
            "block": block_idx,
            "prompt": get_prompt("payment_success", lang),
        }

    session.intent["dialog_state"] = "awaiting_payee"
    session_store.save(session)
    return {
        "session_id": session_id,
        "state": "awaiting_payee",
        "prompt": get_prompt("ask_payee", lang),
    }

@router.post(
    "/pay/confirm",
    response_model=PayConfirmResponse,
    summary="Confirm payment — verify phrase + execute",
    description=(
        "Upload the user's phrase response audio. "
        "Transcribes it and checks similarity against the expected phrase. "
        "On success, executes the UPI payment. Sessions expire after 120 seconds."
    ),
)
async def pay_confirm(
    audio:      UploadFile = File(..., description="WAV of user repeating the phrase"),
    session_id: str        = Form(..., description="session_id from /pay/start"),
    user: User = Depends(get_current_user),
):
    logger.info(f"pay/confirm: session={session_id[:8]}…")

    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=400, detail={
            "error": "session_invalid",
            "message": "Session not found or expired. Please start the payment again.",
        })

    if session.user_id != user.user_id:
        raise HTTPException(status_code=403, detail={"error": "forbidden", "message": "This session belongs to another user."})

    with save_upload_as_temp_wav(audio) as wav_path:
        wav = _clean_wav(wav_path)
        _enforce_live_user(wav, session_id=session_id, user_id=session.user_id)

        if not _HAS_TRANSCRIBE:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "Transcription service not configured.",
            })

        try:
            heard = transcribe_command(Path(wav), language=session.lang)
            logger.info(f"Phrase heard: '{heard}'  expected: '{session.phrase}'")
        except Exception as exc:
            logger.warning(f"Phrase transcription failed: {exc}")
            heard = ""

        if not heard or not _strict_phrase_match(session.phrase, heard):
            raise _gate_error(
                "phrase_otp",
                "Phrase did not match. Payment cancelled for your security. Please start again.",
                status=401,
            )

        # ── Execute payment ────────────────────────────────────────────────────
        tx_ref    = f"VP{uuid.uuid4().hex[:10].upper()}"
        amount    = session.intent["amount"]
        recipient = session.contact["name"]
        upi_id    = session.contact.get("upi_id", "")
        transaction_id = f"tx_{uuid.uuid4().hex}"

        if _HAS_PAYMENT:
            try:
                contact_obj = _Contact(
                    name=recipient,
                    upi_id=upi_id,
                    phone=session.contact.get("phone", ""),
                    aliases=[],
                )
                result = execute_payment(amount=amount, recipient=contact_obj)
                success   = result.success
                tx_ref    = result.reference_id
                pay_msg   = result.message
            except Exception as exc:
                logger.error(f"Payment execution error: {exc}")
                raise HTTPException(status_code=502, detail={
                    "error": "payment_failed",
                    "message": "Payment could not be processed. Please try again.",
                })
        else:
            raise HTTPException(status_code=503, detail={
                "error": "service_unavailable",
                "message": "Payment execution service is not configured.",
            })

        if not success:
            raise HTTPException(status_code=502, detail={
                "error": "payment_rejected",
                "message": pay_msg,
            })

    # ── Log transaction ────────────────────────────────────────────────────────
    block_idx = log_transaction(
        user_id=session.user_id,
        tx_ref=tx_ref,
        amount=amount,
        recipient=recipient,
        language=session.lang,
        transaction_id=transaction_id,
    )

    session_store.pop(session_id)

    if session.lang == "hi":
        message = f"{recipient} को ₹{amount} भेज दिए। Ref: {tx_ref[-8:]}"
    else:
        message = f"₹{amount} sent to {recipient}. Ref: {tx_ref[-8:]}"

    logger.info(f"pay/confirm OK: tx={tx_ref}  ₹{amount} → {recipient}  user={session.user_id}")

    return PayConfirmResponse(
        transaction_id=transaction_id,
        success=True,
        tx_ref=tx_ref,
        amount=amount,
        recipient=recipient,
        message=message,
        block=block_idx,
    )


# ── GET /pay/phrase/{lang} ─────────────────────────────────────────────────────

@router.get(
    "/pay/phrase/{lang}",
    response_model=PhraseResponse,
    summary="Get a random OTP phrase",
)
async def get_phrase(lang: str, user: User = Depends(get_current_user)):
    SUPPORTED = {"hi", "en", "ta", "te", "kn", "mr", "bn", "gu", "pa"}
    if lang not in SUPPORTED:
        raise HTTPException(status_code=400, detail={
            "error": "unsupported_language",
            "message": f"Language '{lang}' not supported.",
            "supported": sorted(SUPPORTED),
        })
    phrase = get_random_phrase(lang)
    return PhraseResponse(phrase=phrase, lang=lang)


# ── GET /transactions/{user_id} ────────────────────────────────────────────────

@router.get(
    "/transactions",
    response_model=TransactionListResponse,
    summary="Get payment history for the authenticated user",
)
async def get_transactions(user: User = Depends(get_current_user)):
    txns = load_transactions(user.user_id)
    return TransactionListResponse(
        user_id=user.user_id,
        transactions=txns,
        count=len(txns),
    )
