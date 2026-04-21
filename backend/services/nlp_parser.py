"""
nlp_parser.py — Hinglish NLP Command Parser

Extracts structured payment intent from natural Hinglish speech like:
  "Aman ko 500 rupees bhejo"
  "send 200 to Priya"
  "Rahul ko paanch sau transfer karo"
  "1000 rupaye Neha ko do"

Returns a ParsedCommand dataclass with:
  intent    : "transfer" | "balance" | "unknown"
  amount    : int | None
  recipient : str | None
  currency  : "INR" (always for demo)
  raw_text  : original transcribed string
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field


# ── Hindi number words → integer ─────────────────────────────────────────────
HINDI_UNITS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5,
    "chhe": 6, "chh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20,
    "pachees": 25, "tees": 30, "chalees": 40, "pachaas": 50,
    "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
    "ek": 1, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5,
}

HINDI_MULTIPLIERS = {
    "sau":    100, "सौ":   100,
    "hazaar": 1000, "hazar": 1000, "हज़ार": 1000, "हजार": 1000,
    "lakh":   100_000, "lac": 100_000, "लाख": 100_000,
    "crore":  10_000_000, "करोड़": 10_000_000,
}

# ── Intent keywords ──────────────────────────────────────────────────────────
TRANSFER_KEYWORDS = [
    # English
    "send", "transfer", "pay", "give", "payment",
    # Hindi / Hinglish
    "bhejo", "bhej", "karo", "kar", "do", "de", "dedo",
    "transfer", "payment", "paisa", "paise", "rupaye", "rupees",
    "भेजो", "भेज", "करो", "दो", "दे", "पैसे", "रुपये",
]

BALANCE_KEYWORDS = [
    "balance", "kitna", "baaki", "remaining", "check",
    "बैलेंस", "कितना", "बाकी",
]

# ── Recipient markers (words before/after which comes a name) ────────────────
# Pattern: "<name> ko" OR "to <name>"
RECIPIENT_BEFORE = ["to", "for"]                         # "send to Aman"
RECIPIENT_AFTER  = ["ko", "को", "ke liye", "के लिए"]    # "Aman ko bhejo"


@dataclass
class ParsedCommand:
    intent:    str        = "unknown"   # "transfer" | "balance" | "unknown"
    amount:    int | None = None
    recipient: str | None = None
    currency:  str        = "INR"
    raw_text:  str        = ""
    confidence: float     = 0.0        # 0.0–1.0, rough estimate

    def is_complete(self) -> bool:
        """True if we have enough info to attempt a payment."""
        return self.intent == "transfer" and self.amount is not None and self.recipient is not None

    def missing_fields(self) -> list[str]:
        missing = []
        if self.intent == "unknown":
            missing.append("intent")
        if self.amount is None:
            missing.append("amount")
        if self.recipient is None:
            missing.append("recipient")
        return missing

    def summary(self) -> str:
        if self.intent == "transfer":
            amt = f"₹{self.amount}" if self.amount else "unknown amount"
            rec = self.recipient or "unknown recipient"
            return f"Transfer {amt} to {rec}"
        if self.intent == "balance":
            return "Check balance"
        return f"Unknown command: '{self.raw_text}'"


# ── Internal helpers ─────────────────────────────────────────────────────────

def _parse_amount(text: str) -> int | None:
    """
    Extract a numeric amount from text.
    Handles:
      - Plain digits: "500", "1000"
      - Hindi words: "paanch sau" → 500, "ek hazaar" → 1000
      - Mixed: "5 sau" → 500, "2 hazaar" → 2000
      - Digit + multiplier: "5k" not supported (out of scope)
    """
    tokens = text.lower().split()

    # 1. Try plain digit first (most reliable)
    for token in tokens:
        clean = re.sub(r"[^\d]", "", token)
        if clean:
            val = int(clean)
            # Check if followed by a multiplier
            idx = tokens.index(token)
            if idx + 1 < len(tokens):
                mult = HINDI_MULTIPLIERS.get(tokens[idx + 1])
                if mult:
                    return val * mult
            return val

    # 2. Try Hindi word numbers
    total = 0
    current = 0
    found = False
    for token in tokens:
        if token in HINDI_UNITS:
            current += HINDI_UNITS[token]
            found = True
        elif token in HINDI_MULTIPLIERS:
            mult = HINDI_MULTIPLIERS[token]
            if current == 0:
                current = 1
            current *= mult
            total += current
            current = 0
            found = True

    if found:
        return total + current if (total + current) > 0 else None

    return None


def _parse_recipient(text: str) -> str | None:
    """
    Extract recipient name using marker words.
    Strategies (tried in order):
      1. "to <Name>"  — "send to Aman"
      2. "<Name> ko"  — "Aman ko bhejo"
      3. Capitalized word that is not a keyword — fallback
    """
    tokens = text.split()  # preserve case for name extraction

    # Strategy 1: word after "to" / "for"
    for marker in RECIPIENT_BEFORE:
        for i, tok in enumerate(tokens):
            if tok.lower() == marker and i + 1 < len(tokens):
                candidate = tokens[i + 1].strip(".,!?")
                if _is_name_candidate(candidate):
                    return candidate.title()

    # Strategy 2: word before "ko" / "को"
    for marker in RECIPIENT_AFTER:
        marker_tokens = marker.split()
        for i, tok in enumerate(tokens):
            if tok.lower() == marker_tokens[0]:
                # go back to find the name (skip amount words)
                for j in range(i - 1, -1, -1):
                    candidate = tokens[j].strip(".,!?")
                    if _is_name_candidate(candidate):
                        return candidate.title()

    # Strategy 3: Capitalized word fallback
    skip_words = set(TRANSFER_KEYWORDS + BALANCE_KEYWORDS + ["rupees", "rupaye", "paisa"])
    for tok in tokens:
        clean = tok.strip(".,!?")
        if clean and clean[0].isupper() and clean.lower() not in skip_words and len(clean) > 1:
            return clean.title()

    return None


def _is_name_candidate(word: str) -> bool:
    """
    Heuristic: a valid name is 2+ chars, not a known keyword.
    Accepts both Latin (Aman) and Devanagari (अमन) script names.
    """
    skip = set(TRANSFER_KEYWORDS + BALANCE_KEYWORDS + list(HINDI_MULTIPLIERS.keys()))
    if len(word) < 2:
        return False
    if word.lower() in skip:
        return False
    # Accept if all chars are alphabetic OR Devanagari Unicode range
    cleaned = word.replace("'", "")
    return all(
        ch.isalpha() or "ऀ" <= ch <= "ॿ"
        for ch in cleaned
    )


def _detect_intent(text: str) -> str:
    lower = text.lower()
    if any(kw in lower for kw in BALANCE_KEYWORDS):
        return "balance"
    if any(kw in lower for kw in TRANSFER_KEYWORDS):
        return "transfer"
    return "unknown"


def _confidence(cmd: ParsedCommand) -> float:
    score = 0.0
    if cmd.intent != "unknown":
        score += 0.4
    if cmd.amount is not None:
        score += 0.3
    if cmd.recipient is not None:
        score += 0.3
    return score


# ── Public API ────────────────────────────────────────────────────────────────

def parse_command(text: str) -> ParsedCommand:
    """
    Parse a Hinglish voice command string into a structured ParsedCommand.

    Args:
        text: Raw transcribed string from Whisper (lowercase or mixed).

    Returns:
        ParsedCommand with extracted fields.

    Example:
        >>> parse_command("Aman ko paanch sau rupaye bhejo")
        ParsedCommand(intent='transfer', amount=500, recipient='Aman', ...)
    """
    cmd = ParsedCommand(raw_text=text)

    if not text or not text.strip():
        return cmd

    cmd.intent    = _detect_intent(text)
    cmd.amount    = _parse_amount(text)
    cmd.recipient = _parse_recipient(text)
    cmd.confidence = _confidence(cmd)

    return cmd


# ── Quick self-test ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    test_cases = [
        "Aman ko paanch sau rupaye bhejo",
        "send 200 rupees to Priya",
        "Rahul ko ek hazaar transfer karo",
        "1500 Neha ko do",
        "send 500 to Rohan",
        "balance check karo",
        "kitna paisa baaki hai",
        "Simran ko teen sau bhej",
        "pay 750 to Vikram",
    ]

    print("NLP Parser — Hinglish Test\n" + "="*40)
    for t in test_cases:
        result = parse_command(t)
        status = "✅" if result.is_complete() else "⚠️ " + str(result.missing_fields())
        print(f"\nInput   : {t}")
        print(f"Summary : {result.summary()}")
        print(f"Status  : {status}  (confidence: {result.confidence:.1f})")