"""Central runtime configuration for VoicePay.

Values can be overridden via environment variables (optionally loaded from
`.env` when python-dotenv is installed).
"""

import os

try:
	from dotenv import load_dotenv

	load_dotenv()
except ImportError:
	# Keep config importable even when python-dotenv is not installed.
	pass
except Exception:
	# Skip unreadable .env (wrong encoding, binary file, etc.)
	pass


def _float_env(name: str, default: float) -> float:
	raw = os.getenv(name)
	if raw is None:
		return default
	try:
		return float(raw)
	except ValueError:
		return default


def _int_env(name: str, default: int) -> int:
	raw = os.getenv(name)
	if raw is None:
		return default
	try:
		return int(raw)
	except ValueError:
		return default


SIMILARITY_THRESHOLD = _float_env("SIMILARITY_THRESHOLD", 0.45)
RECORD_SECONDS = _int_env("RECORD_SECONDS", 6)
SAMPLE_RATE = _int_env("SAMPLE_RATE", 16000)

# Application language: "en" (English) or "hi" (Hindi)
LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "en")

# Whisper model size:
# - base: fast, English only
# - medium: slower load, better multilingual support on CPU
# - large-v3: best quality, recommended with GPU
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "medium")