"""
voice_challenge.py — Random Phrase Voice Challenge

CRITICAL INSIGHT:
  When language='hi', Whisper outputs Devanagari script.
  When language='en', Whisper outputs Latin script.

  So the match_phrase must be in the SAME script Whisper will output.
  - Hindi mode : TTS phrase = Devanagari, match phrase = Devanagari
  - English mode: TTS phrase = Latin,     match phrase = Latin
"""

from __future__ import annotations
import random
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

# Heavy deps (mic, TTS) are imported only inside run_voice_challenge so API
# imports like phrase matching stay lightweight for tests and servers.

# ── Phrase pools ──────────────────────────────────────────────────────────────

EN_PHRASES = [
    "blue sky open door",
    "river stone morning light",
    "five silver keys",
    "green hill quiet wind",
    "seven red apples",
    "cold water deep lake",
    "bright star empty road",
    "yellow leaf falling down",
    "north wind silver moon",
    "three brown horses",
    "open window clear sky",
    "two golden rings",
]

# Both TTS and matching use the SAME Devanagari string.
# Whisper(language='hi') will output Devanagari — so we match against Devanagari.
HI_PHRASES = [
    "नीला आसमान खुला दरवाज़ा",
    "पाँच चाबी चमकती हुई",
    "सात लाल सेब",
    "ठंडा पानी गहरा तालाब",
    "तीन भूरे घोड़े",
    "दो सोने की अंगूठी",
    "तेज़ हवा शांत रात",
    "सफ़ेद बादल गहरी नदी",
    "एक दीया उजली रात",
    "चार हरे पेड़",
    "सूरज ढलता है",
    "नरम घास ठंडी हवा",
]

MATCH_THRESHOLD = 0.50   # loose — Devanagari fuzzy match needs room for STT variance
MAX_ATTEMPTS    = 2


@dataclass
class ChallengeResult:
    passed:           bool
    challenge_phrase: str
    heard_phrase:     str
    similarity:       float
    attempts_used:    int

    def summary(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        return (
            f"Challenge {status} "
            f"(similarity={self.similarity:.2f}, attempts={self.attempts_used})\n"
            f"  Expected : '{self.challenge_phrase}'\n"
            f"  Heard    : '{self.heard_phrase}'"
        )


def _normalize(text: str) -> str:
    text = text.lower().strip()
    # Keep Devanagari chars, alphanumeric, spaces — strip punctuation
    text = "".join(
        ch if (ch.isalnum() or ch.isspace() or "\u0900" <= ch <= "\u097F")
        else " "
        for ch in text
    )
    return " ".join(text.split())


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def _token_overlap(expected: str, heard: str) -> float:
    """
    Word-by-word fuzzy match.
    Each expected word is checked against all heard words.
    Returns fraction of expected words that were heard correctly.

    Handles:
      Devanagari: 'चार हरे पेड़' vs 'चार हरे पेट' → 2/3 = 0.67
      English:    'bright star empty road' vs 'bright star road' → 3/4 = 0.75
    """
    exp_tokens  = _normalize(expected).split()
    heard_tokens = _normalize(heard).split()

    if not exp_tokens:
        return 0.0

    matched = 0
    for exp_word in exp_tokens:
        for heard_word in heard_tokens:
            if _similarity(exp_word, heard_word) >= 0.60:
                matched += 1
                break

    return matched / len(exp_tokens)


def _combined_score(expected: str, heard: str) -> float:
    full_sim    = _similarity(expected, heard)
    token_score = _token_overlap(expected, heard)
    # Take max — if either method is confident, accept
    return max(full_sim, token_score)


def _speak_challenge(phrase: str, language: str) -> None:
    try:
        from .tts_engine import speak
    except ImportError:
        from tts_engine import speak

    if language == "hi":
        speak("मैं एक phrase बोलूँगी।")
        speak("आपको वही दोहराना है।")
        speak(phrase)          # Devanagari → gTTS pronounces correctly
        speak("अब आप बोलिए।")
    else:
        speak("Repeat this phrase exactly.")
        speak(phrase)
        speak("Now say it.")


def get_random_phrase(lang: str) -> str:
    """Return a phrase in the script Whisper will use for that language (hi → Devanagari)."""
    if lang == "hi":
        return random.choice(HI_PHRASES)
    return random.choice(EN_PHRASES)


def run_voice_challenge(audio_dir: Path, language: str) -> ChallengeResult:
    try:
        from .record_audio import record_audio
        from .speech_command import transcribe_command
    except ImportError:
        from record_audio import record_audio
        from speech_command import transcribe_command

    audio_dir.mkdir(parents=True, exist_ok=True)
    challenge_audio = audio_dir / "challenge_response.wav"

    # Both TTS and matching use same string — Devanagari for hi, Latin for en
    phrase = random.choice(HI_PHRASES if language == "hi" else EN_PHRASES)

    print(f"\n  [Challenge] Phrase : '{phrase}'")
    print(f"  [Challenge] Script : {'Devanagari' if language == 'hi' else 'Latin'}")
    print(f"  [Challenge] Threshold : {MATCH_THRESHOLD}")

    best_sim   = 0.0
    best_heard = ""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        _speak_challenge(phrase, language)

        print(f"  [Challenge] Recording attempt {attempt}/{MAX_ATTEMPTS}...")
        record_audio(duration_seconds=6, output_path=challenge_audio)

        # MUST use same language as session so Whisper outputs same script
        heard = transcribe_command(challenge_audio, language=language)
        sim   = _combined_score(phrase, heard)

        print(f"  [Challenge] Heard     : '{heard}'")
        print(f"  [Challenge] Expected  : '{phrase}'")
        print(f"  [Challenge] Score     : {sim:.2f} / threshold {MATCH_THRESHOLD}")

        if sim > best_sim:
            best_sim   = sim
            best_heard = heard

        if sim >= MATCH_THRESHOLD:
            speak("phrase सही है। आगे बढ़ते हैं।" if language == "hi"
                  else "Phrase verified. Proceeding.")
            return ChallengeResult(
                passed=True,
                challenge_phrase=phrase,
                heard_phrase=heard,
                similarity=sim,
                attempts_used=attempt,
            )

        if attempt < MAX_ATTEMPTS:
            speak("phrase सही नहीं था। एक बार और बोलिए।" if language == "hi"
                  else "Phrase did not match. Please try once more.")

    speak("phrase verify नहीं हो सकी। Transaction cancel किया जा रहा है।" if language == "hi"
          else "Phrase verification failed. Transaction cancelled.")

    return ChallengeResult(
        passed=False,
        challenge_phrase=phrase,
        heard_phrase=best_heard,
        similarity=best_sim,
        attempts_used=MAX_ATTEMPTS,
    )