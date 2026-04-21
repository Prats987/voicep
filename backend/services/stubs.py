"""
VoicePay — Stub Functions
==========================
TEMPORARY FILE — delete once Member 2 and Member 3 merge their modules.

These stubs return the correct types so Member 1's server runs immediately
without waiting for the other members to finish their work.

How to use in payment.py:
    try:
        from services.dialect_detector import detect_language
    except ImportError:
        from services.stubs import detect_language

When a real module is merged, the try block succeeds and the stub
is no longer called. No other code changes needed.
"""

import shutil
import uuid
import logging

logger = logging.getLogger("voicepay.stubs")


# ── Member 3 stubs ─────────────────────────────────────────────────────────────

def detect_language(wav_path: str) -> str:
    """STUB: always returns English until dialect_detector.py is merged."""
    logger.warning("STUB detect_language called — returning 'en'")
    return "en"


def parse_intent(wav_path: str, lang: str) -> dict:
    """STUB: returns a hardcoded payment intent for testing."""
    logger.warning("STUB parse_intent called — returning mock intent")
    return {
        "action":     "send",
        "amount":     500,
        "recipient":  "Aman Kumar",
        "lang":       lang,
        "confidence": 1.0,
    }


def get_random_phrase(lang: str) -> str:
    """STUB: returns a fixed English phrase."""
    logger.warning(f"STUB get_random_phrase called for lang={lang}")
    return "bright star empty road"


def speak_to_file(text: str, lang: str) -> str:
    """STUB: returns a fake path (file does not exist)."""
    logger.warning(f"STUB speak_to_file called — no audio generated")
    return "/tmp/stub_tts.mp3"


# ── Member 2 stubs ─────────────────────────────────────────────────────────────

def execute_blockchain_payment(
    sender_address:   str,
    receiver_address: str,
    amount_rupees:    int,
    similarity:       float,
    session_id:       str,
    language:         str,
) -> dict:
    """STUB: returns a fake transaction reference."""
    logger.warning("STUB execute_blockchain_payment called — mock tx returned")
    fake_ref = "VPB" + uuid.uuid4().hex[:8].upper()
    return {
        "success":    True,
        "tx_hash":    fake_ref,
        "block":      None,
        "voice_hash": None,
        "timestamp":  0,
    }


def denoise(wav_path: str, out_path: str) -> float:
    """STUB: copies file unchanged, returns a fake good SNR."""
    logger.warning("STUB denoise called — file copied unchanged")
    shutil.copy(wav_path, out_path)
    return 25.0  # fake SNR — always passes the gate


def clean_audio(input_path: str) -> str:
    """STUB: no-op cleaner that returns original input path."""
    logger.warning("STUB clean_audio called — returning raw input path")
    return input_path


def check_anti_spoofing(wav_path: str):
    """STUB: always passes anti-spoofing."""
    logger.warning("STUB check_anti_spoofing called — returning passed=True")
    return type(
        "AntiSpoofResult",
        (),
        {"passed": True, "score": 1.0, "reason": "stub pass", "stage": "stub"},
    )()


def detect_spoof(wav_path: str, threshold: float = 0.5) -> tuple[bool, float]:
    """STUB: always passes as genuine."""
    logger.warning("STUB detect_spoof called — returning is_real=True")
    return True, 1.0


def is_genuine_ensemble(wav_path: str) -> dict:
    """Backward-compatible wrapper for older callers."""
    is_real, score = detect_spoof(wav_path)
    return {
        "genuine": is_real,
        "score":   score,
        "lcnn":    score,
        "aasist":  score,
    }
