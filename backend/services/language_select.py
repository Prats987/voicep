from pathlib import Path
import subprocess
import tempfile
import os

import speech_recognition as sr

import config
from record_audio import record_audio
from tts_engine import speak


LANG_PREF_FILE = Path(__file__).resolve().parent / "language_pref.txt"


def _normalize(text: str) -> str:
    text = text.lower()
    text = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text)
    return " ".join(text.split())


def _is_english(text: str) -> bool:
    norm = _normalize(text)
    return any(v in norm for v in ["english", "eng", "inglish", "inglis", "angrezi"])


def _is_hindi(text: str) -> bool:
    norm = _normalize(text)
    return any(v in norm for v in [
        "hindi", "hindee", "hind", "hinde", "hundi", "indi", "indy",
        "हिंदी", "हिन्दी",
    ])


def _load_saved_language() -> str | None:
    if LANG_PREF_FILE.is_file():
        value = LANG_PREF_FILE.read_text(encoding="utf-8").strip().lower()
        if value in {"en", "hi"}:
            return value
    return None


def _save_language(lang: str) -> None:
    try:
        LANG_PREF_FILE.write_text(lang, encoding="utf-8")
    except OSError:
        pass


def _convert_to_pcm_wav(input_path: Path) -> Path:
    """
    Use ffmpeg to convert the recorded WAV to standard PCM 16-bit mono 16kHz.
    SpeechRecognition sometimes fails on WAV files recorded by sounddevice
    if the format is not strictly PCM. This ensures compatibility.
    """
    output_path = input_path.parent / f"_converted_{input_path.name}"
    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(input_path),
                "-ar", "16000",   # 16kHz sample rate
                "-ac", "1",       # mono
                "-sample_fmt", "s16",  # 16-bit PCM
                str(output_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return output_path
    except Exception as e:
        print(f"  [ffmpeg convert error] {e} — using original file")
        return input_path


def _recognize_with_google(audio_path: Path) -> str:
    """
    Use Google Speech Recognition to detect language choice.
    Converts audio first with ffmpeg to avoid format issues.
    Tries en-IN then hi-IN.
    """
    converted_path = _convert_to_pcm_wav(audio_path)
    recognizer = sr.Recognizer()
    recognizer.pause_threshold = 0.8  # don't cut off too early

    try:
        with sr.AudioFile(str(converted_path)) as source:
            audio = recognizer.record(source)  # record full file, no noise adjust
    except Exception as e:
        print(f"  [AudioFile read error] {e}")
        return ""
    finally:
        # Clean up converted file if it was a temp copy
        if converted_path != audio_path:
            try:
                os.remove(converted_path)
            except Exception:
                pass

    for lang_code in ["en-IN", "hi-IN"]:
        try:
            text = recognizer.recognize_google(audio, language=lang_code)  # type: ignore[attr-defined]
            print(f"  [Google STT {lang_code}] → '{text}'")
            return text.lower()
        except sr.UnknownValueError:
            continue
        except sr.RequestError as e:
            print(f"  [Google STT unavailable] {e}")
            return ""  # no internet, stop trying

    return ""


def _recognize_with_whisper(audio_path: Path) -> str:
    """
    Whisper fallback with language=None (auto-detect).
    Only called if Google STT has no internet.
    """
    try:
        # Import here to avoid circular import
        from speech_command import transcribe_command
        text = transcribe_command(audio_path, language=None)
        print(f"  [Whisper] → '{text}'")
        return text
    except Exception as e:
        print(f"  [Whisper error] {e}")
        return ""


def _ask_by_keyboard() -> str:
    """
    Last resort: ask the user to type their language choice.
    This guarantees the app can always proceed even if all STT fails.
    """
    print("\n" + "="*40)
    print("Voice detection unavailable.")
    print("Please type your choice:")
    print("  1 or 'en' → English")
    print("  2 or 'hi' → Hindi")
    print("="*40)
    while True:
        choice = input("Your choice: ").strip().lower()
        if choice in {"1", "en", "english"}:
            return "en"
        if choice in {"2", "hi", "hindi"}:
            return "hi"
        print("Please type 1 for English or 2 for Hindi.")


def select_language() -> str:
    """
    Ask the user to select a language by voice and update config.LANGUAGE.

    Priority order:
      1. Saved preference (skip asking entirely)
      2. Google STT (instant, free, handles Hindi/English well)
      3. Whisper (fallback if no internet)
      4. Keyboard input (guaranteed fallback)

    Returns the selected language code: "en" or "hi".
    """
    saved = _load_saved_language()
    if saved:
        config.LANGUAGE = saved
        return saved

    base_dir = Path(__file__).resolve().parent
    audio_dir = base_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    lang_audio_path = audio_dir / "language_select.wav"

    max_voice_attempts = 3
    google_available = True  # will be set False if RequestError occurs

    for attempt in range(1, max_voice_attempts + 1):
        print(f"\n--- Language Selection (attempt {attempt}/{max_voice_attempts}) ---")
        speak("Please select language. Say English or Hindi.")
        print("Listening for 5 seconds...")

        record_audio(duration_seconds=5, output_path=lang_audio_path)

        # Try Google STT first (if internet was available last check)
        text = ""
        if google_available:
            text = _recognize_with_google(lang_audio_path)
            if not text and attempt == 1:
                # If first attempt returns empty, check if it's a no-internet issue
                # vs just not hearing anything. We already printed the reason above.
                pass
        
        # If Google STT returned nothing, try Whisper
        if not text:
            print("  [Google STT got nothing — trying Whisper...]")
            text = _recognize_with_whisper(lang_audio_path)

        print(f"  Recognized: '{text}'")

        if not text:
            if attempt < max_voice_attempts:
                speak("Sorry, I did not catch that. Please try again.")
            continue

        if _is_english(text):
            config.LANGUAGE = "en"
            _save_language("en")
            speak("English selected.")
            print("Language set to English.")
            return "en"

        if _is_hindi(text):
            config.LANGUAGE = "hi"
            _save_language("hi")
            speak("Hindi selected.")
            print("Language set to Hindi.")
            return "hi"

        speak("Sorry, please say English or Hindi clearly.")

    # All voice attempts failed — fall back to keyboard
    print("\nVoice language selection failed after all attempts.")
    lang = _ask_by_keyboard()
    config.LANGUAGE = lang
    _save_language(lang)
    speak("English selected." if lang == "en" else "Hindi selected.")
    return lang


__all__ = ["select_language"]