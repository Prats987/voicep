"""
services/dialect_detector.py — Language Detection
===================================================
Detects whether the user is speaking Hindi or English.

Strategy (fastest-first):
  1. Script analysis on Whisper's transcription — Devanagari presence → Hindi
  2. Keyword matching on common Hindi/English words in the transcription
  3. Whisper's own language_probs if available in the transcription result

This module is called AFTER Whisper has already transcribed the audio, so
we analyse text rather than raw audio (faster, no extra model needed).

Also exposes detect_language(wav_path) for backward compat with the payment
router's original import pattern.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("voicepay.dialect")


# ── Keyword signals ────────────────────────────────────────────────────────────

_HINDI_KEYWORDS = {
    "ko", "ka", "ki", "ke", "hai", "hain", "karo", "bhejo", "bhej",
    "do", "de", "rupaye", "paisa", "paise", "hazaar", "sau", "lakh",
    "transfer", "paanch", "teen", "char", "ek",
    # Devanagari will be caught by script analysis anyway
}

_ENGLISH_KEYWORDS = {
    "send", "transfer", "pay", "give", "to", "rupees", "thousand",
    "hundred", "please", "confirm", "payment", "balance", "check",
}


def detect_from_text(text: str) -> str:
    """
    Detect language from already-transcribed text.
    Returns 'hi' or 'en'.
    """
    if not text:
        return "en"

    # Script analysis — Devanagari characters in U+0900–U+097F
    devanagari_chars = sum(1 for ch in text if "\u0900" <= ch <= "\u097F")
    if devanagari_chars > 2:
        logger.debug(f"detect_from_text → hi (Devanagari chars: {devanagari_chars})")
        return "hi"

    # Keyword scoring
    tokens = set(text.lower().split())
    hindi_score   = len(tokens & _HINDI_KEYWORDS)
    english_score = len(tokens & _ENGLISH_KEYWORDS)

    if hindi_score > english_score:
        logger.debug(f"detect_from_text → hi (keywords: {hindi_score} hi vs {english_score} en)")
        return "hi"

    logger.debug(f"detect_from_text → en (keywords: {english_score} en vs {hindi_score} hi)")
    return "en"


def detect_language(wav_path: str | Path) -> str:
    """
    Detect language from a WAV file.
    Transcribes with Whisper (language=None for auto-detect) then analyses
    the transcription and Whisper's own language_probs.
    Returns 'hi' or 'en'.
    """
    wav_path = Path(wav_path)
    if not wav_path.is_file():
        logger.warning(f"detect_language: file not found {wav_path} — defaulting to 'en'")
        return "en"

    try:
        import whisper

        # Load the shared Whisper model if already loaded, otherwise load tiny
        try:
            from services.speech_command import _model as _shared_model
            model = _shared_model
        except (ImportError, AttributeError):
            model = whisper.load_model("tiny")

        result = model.transcribe(
            str(wav_path),
            language=None,   # auto-detect
            task="transcribe",
            fp16=False,
        )

        text = (result.get("text") or "").strip()

        # Use Whisper's own language probability if confident
        lang_probs = result.get("language_probs") or {}
        hi_prob = lang_probs.get("hi", 0.0)
        en_prob = lang_probs.get("en", 0.0)

        if hi_prob > 0.55:
            logger.info(f"detect_language → hi (Whisper prob={hi_prob:.2f})")
            return "hi"
        if en_prob > 0.55:
            logger.info(f"detect_language → en (Whisper prob={en_prob:.2f})")
            return "en"

        # Fall back to text analysis
        lang = detect_from_text(text)
        logger.info(f"detect_language → {lang} (text analysis, whisper probs inconclusive)")
        return lang

    except Exception as exc:
        logger.warning(f"detect_language failed ({exc}) — defaulting to 'en'")
        return "en"


__all__ = ["detect_language", "detect_from_text"]
