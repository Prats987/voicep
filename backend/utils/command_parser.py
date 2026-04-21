"""
Structured payment command parsing from transcribed text.

Wraps `services.nlp_parser.parse_command` for a stable dict-shaped API.
"""

from __future__ import annotations

from typing import Any

from services.nlp_parser import parse_command


def parse_payment_command(text: str) -> dict[str, Any]:
    cmd = parse_command(text)
    return {
        "intent": cmd.intent,
        "amount": cmd.amount,
        "recipient": cmd.recipient,
        "currency": cmd.currency,
        "raw_text": cmd.raw_text,
        "confidence": cmd.confidence,
        "is_complete": cmd.is_complete(),
    }
