from pathlib import Path
import logging
import threading

import whisper

import config

try:
    from services.noise_processor import clean_audio
except ImportError:
    clean_audio = None


_model: whisper.Whisper | None = None
_model_lock = threading.Lock()
logger = logging.getLogger("voicepay.speech")


def _get_model() -> whisper.Whisper:
    """Load Whisper lazily so API startup is not blocked on import."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                logger.info("Loading Whisper model '%s'", config.WHISPER_MODEL)
                _model = whisper.load_model(config.WHISPER_MODEL)
                logger.info("Whisper model loaded and ready.")
    return _model


EN_COMMANDS = [
    "confirm payment",
    "approve transaction",
]

# Exact Hindi commands (used for strict matching first)
HI_COMMANDS = [
    "भुगतान की पुष्टि",
    "पेमेंट कन्फर्म",
    "भुगतान पुष्टि करें",
]

# Individual Hindi keywords — if ANY appear in the transcription it counts
# as a valid command. This handles Whisper mishearings like:
#   "भुप्तान के पुष्टि" instead of "भुगतान की पुष्टि"
# The key anchor word "पुष्टि" (confirm/verify) is almost always heard
# correctly even when surrounding words are garbled.
HI_KEYWORDS = [
    "पुष्टि",    # confirm / verify  <- most reliable anchor word
    "कन्फर्म",   # confirm (transliterated)
    "भुगतान",    # payment (correct spelling)
    "भुप्तान",   # common Whisper mishearing of bhugtan
    "पेमेंट",    # payment (transliterated)
    "स्वीकृत",   # accepted
    "अनुमोदन",   # approval
]

_HALLUCINATION_TOKENS = {
    "[music]", "[applause]", "[laughter]", "[noise]", "[silence]",
    "[blank_audio]", "[ Silence ]", "you", ".", ",", "...", "thank you.",
    "thanks for watching!", "subtitles by", "www.", "♪",
}

# Whisper hallucination tokens it emits for silence/noise
_HALLUCINATION_TOKENS = {
    "thank you.", "thank you", "thanks.", "thanks",
    "you.", "you",
    ".", ",", "...", " ", "",
    "[music]", "[applause]", "[laughter]", "[noise]", "[silence]",
    "[blank_audio]", "subtitles by", "www.",
    "bye.", "bye bye.", "goodbye.",
    "okay.", "ok.", "hmm.", "um.", "uh.",
    "subscribe.", "like and subscribe.",
    "♪", "♫",
}

import numpy as np

def _pad_audio_to_min_duration(audio_path: Path, min_seconds: float = 5.0) -> Path:
    """Pad audio with trailing silence if shorter than min_seconds."""
    try:
        import librosa
        import soundfile as sf

        audio, sr = librosa.load(str(audio_path), sr=16000, mono=True)
        min_samples = int(min_seconds * sr)
        if len(audio) >= min_samples:
            return audio_path  # already long enough

        padding = np.zeros(min_samples - len(audio), dtype=np.float32)
        padded = np.concatenate([audio, padding])

        # Write to a new temp file alongside the original
        padded_path = audio_path.with_suffix(".padded.wav")
        sf.write(str(padded_path), padded, sr)
        logger.debug("Padded audio from %.2fs to %.2fs", len(audio) / sr, min_seconds)
        return padded_path
    except Exception as e:
        logger.debug("Padding failed (%s) — using original", e)
        return audio_path


def transcribe_command(audio_path: Path, language: str | None = None) -> str:
    audio_path = Path(audio_path)
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    processed_path = audio_path
    if clean_audio is not None:
        try:
            cleaned = Path(clean_audio(audio_path))
            if cleaned.is_file():
                processed_path = cleaned
        except Exception as exc:
            logger.warning("Noise cleaning failed (%s) — using raw audio", exc)

    # Pad to minimum 5 seconds so Whisper doesn't hallucinate on short clips
    padded_path = _pad_audio_to_min_duration(processed_path, min_seconds=5.0)
    used_padding = padded_path != processed_path

    try:
        result = _get_model().transcribe(
            str(padded_path),
            language=language,
            task="transcribe",
            fp16=False,
            condition_on_previous_text=False,
            no_speech_threshold=0.3,
            logprob_threshold=-1.5,
            temperature=0.0,
            initial_prompt=(
                "Send money to Aman. Pay five hundred rupees to Sarah. "
                "Transfer to Rahul. Confirm payment. Yes. No. Cancel. "
                "Aman Sharma. Aman Gupta. Five hundred. One thousand."
            ),
        )
    finally:
        if used_padding:
            try:
                padded_path.unlink(missing_ok=True)
            except Exception:
                pass
        if processed_path != audio_path:
            try:
                processed_path.unlink(missing_ok=True)
            except Exception:
                pass

    raw_text = (result.get("text") or "").strip()
    logger.debug(
        "Whisper raw=%r language=%s segments=%d",
        raw_text,
        result.get("language"),
        len(result.get("segments", [])),
    )

    lower = raw_text.lower().strip()
    if lower in _HALLUCINATION_TOKENS or not any(ch.isalpha() for ch in raw_text):
        logger.debug("Whisper hallucination detected, returning empty: %r", raw_text)
        return ""

    return raw_text.lower()

def is_valid_command(text: str, language: str) -> bool:
    """
    Check whether the recognized text contains a valid payment command.

    For Hindi: uses keyword matching (not exact phrase) to handle the
    phonetic mishearings that Whisper commonly makes with Hindi speech.
    For English: standard substring matching against known commands.
    """
    normalized = "".join(
        ch.lower() if ch.isalnum() or ch.isspace() else " " for ch in text
    )
    normalized = " ".join(normalized.split())

    if language == "hi":
        # First try exact command match
        if any(cmd in normalized for cmd in HI_COMMANDS):
            print("  [Command match] Exact Hindi command matched.")
            return True
        # Then try keyword match — any single keyword is enough
        for keyword in HI_KEYWORDS:
            if keyword in text:  # use original text for Devanagari
                print(f"  [Command match] Hindi keyword matched: '{keyword}'")
                return True
        return False
    else:
        return any(cmd in normalized for cmd in EN_COMMANDS)


__all__ = ["transcribe_command", "is_valid_command", "EN_COMMANDS", "HI_COMMANDS", "HI_KEYWORDS"]