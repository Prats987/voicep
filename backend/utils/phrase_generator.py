"""
Random challenge phrases for voice OTP.

Delegates phrase pools and fuzzy scoring to `services.voice_challenge` so
Whisper script (Latin vs Devanagari) stays consistent everywhere.
"""

from __future__ import annotations

from services.voice_challenge import (
    EN_PHRASES,
    HI_PHRASES,
    _combined_score as phrase_match_score,
    get_random_phrase,
)

__all__ = ["EN_PHRASES", "HI_PHRASES", "get_random_phrase", "phrase_match_score"]
