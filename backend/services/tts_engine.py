import os
import tempfile
import subprocess
from typing import Optional

import config

_ENGINE = None
_FFPLAY_PROC: Optional[subprocess.Popen] = None


def cancel_speech() -> None:
    """Stop any in-flight TTS playback immediately."""
    global _FFPLAY_PROC

    try:
        if _ENGINE is not None:
            _ENGINE.stop()
    except Exception:
        pass

    try:
        if _FFPLAY_PROC is not None and _FFPLAY_PROC.poll() is None:
            _FFPLAY_PROC.kill()
    except Exception:
        pass
    finally:
        _FFPLAY_PROC = None


def speak(text: str) -> None:
    """
    Speak the given text using the appropriate TTS engine:
      - Hindi  → gTTS (Google TTS) which properly pronounces Hindi/Devanagari
      - English → pyttsx3 (offline, fast)
    """
    cancel_speech()
    language = getattr(config, "LANGUAGE", "en")

    try:
        if language == "hi":
            _speak_gtts(text, lang="hi")
        else:
            _speak_pyttsx3(text)
    except Exception as exc:
        print(f"[TTS speak error] {exc}")
        print(f"[TTS] {text}")


def _speak_gtts(text: str, lang: str) -> None:
    """Use Google TTS (requires internet). Saves to a temp MP3 and plays with ffplay."""
    tmp_path = None
    try:
        from gtts import gTTS

        tts = gTTS(text=text, lang=lang, slow=False)

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            tmp_path = f.name

        tts.save(tmp_path)
        _play_with_ffplay(tmp_path)

    except Exception as e:
        print(f"[gTTS error] {e} — falling back to pyttsx3")
        _speak_pyttsx3(text)
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def _play_with_ffplay(path: str) -> None:
    """
    Play any audio file using ffplay (bundled with ffmpeg).
    - No window opens (-nodisp)
    - Exits automatically when done (-autoexit)
    - No console output (-loglevel quiet)
    Works on Windows, macOS, and Linux.
    """
    global _FFPLAY_PROC
    cancel_speech()
    _FFPLAY_PROC = subprocess.Popen(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _FFPLAY_PROC.wait()
    _FFPLAY_PROC = None


def _speak_pyttsx3(text: str) -> None:
    """Use pyttsx3 for offline English TTS."""
    global _ENGINE
    try:
        import pyttsx3
        if _ENGINE is None:
            _ENGINE = pyttsx3.init()

        engine = _ENGINE

        voices = engine.getProperty("voices") or []
        for voice in voices:
            desc = f"{getattr(voice, 'id', '')} {getattr(voice, 'name', '')}".lower()
            if "en" in desc or "english" in desc:
                engine.setProperty("voice", voice.id)
                break

        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print(f"[pyttsx3 error] {e}")
        print(f"[TTS] {text}")


__all__ = ["speak", "cancel_speech"]