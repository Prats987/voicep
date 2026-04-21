"""
contact_matcher.py — Recipient Name Matching

Handles three kinds of input from Whisper:
  1. Latin script  : "Aman", "aman kumar", "priya"
  2. Devanagari    : "अमन", "प्रिया"  (when Whisper transcribes Hindi names in Hindi script)
  3. Mixed         : "अमन kumar"      (code-switching mid-name)
"""

from __future__ import annotations
import json
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path


CONTACTS_PATH = Path(__file__).resolve().parent.parent / "data" / "contacts.json"
FUZZY_THRESHOLD = 0.78   # stricter to avoid random transcript being treated as a payee


@dataclass
class Contact:
    name:    str
    upi_id:  str
    phone:   str
    aliases: list[str]

    def display(self) -> str:
        return f"{self.name} ({self.upi_id})"


# ── Devanagari → Latin transliteration map ────────────────────────────────────
# Covers common Indian names that Whisper may output in Hindi script.
# Maps full Devanagari words to their Latin equivalent.
DEVANAGARI_TO_LATIN: dict[str, str] = {
    # Names
    "अमन":    "aman",
    "प्रिया": "priya",
    "राहुल":  "rahul",
    "नेहा":   "neha",
    "विक्रम": "vikram",
    "सिमरन":  "simran",
    "रोहन":   "rohan",
    "कुमार":  "kumar",
    "शर्मा":  "sharma",
    "वर्मा":  "verma",
    "सिंह":   "singh",
    "पटेल":   "patel",
    "कौर":    "kaur",
    "मेहता":  "mehta",
    # Common payment words that might appear near a name
    "को":     "",
    "का":     "",
    "की":     "",
    "के":     "",
}


def _transliterate(text: str) -> str:
    """
    Convert Devanagari words in the text to Latin equivalents.
    Non-Devanagari words are left unchanged.
    Handles mixed strings like 'अमन kumar'.
    """
    tokens = text.strip().split()
    result = []
    for token in tokens:
        latin = DEVANAGARI_TO_LATIN.get(token)
        if latin is not None:
            if latin:   # skip empty mappings (stop words like को)
                result.append(latin)
        else:
            result.append(token)
    return " ".join(result).strip()


def _has_devanagari(text: str) -> bool:
    """Return True if the string contains any Devanagari characters."""
    return any("\u0900" <= ch <= "\u097F" for ch in text)


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower().strip()
    text = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text)
    return " ".join(text.split())


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def _best_score(query: str, contact: Contact) -> float:
    """
    Score the query against all forms of a contact:
      - Full name
      - First name
      - All aliases (includes Devanagari aliases from contacts.json)
    Also tries the transliterated version of the query.
    """
    query_latin = _transliterate(query) if _has_devanagari(query) else query

    candidates = [contact.name] + contact.aliases + [contact.name.split()[0]]

    scores = []
    for c in candidates:
        # Score original query against candidate (handles Devanagari alias matching)
        scores.append(_similarity(query, c))
        # Score transliterated query against Latin candidate
        if query_latin != query:
            scores.append(_similarity(query_latin, c))

    return max(scores)


def _load_contacts() -> list[Contact]:
    if not CONTACTS_PATH.is_file():
        raise FileNotFoundError(f"Contacts file not found: {CONTACTS_PATH}")
    raw = json.loads(CONTACTS_PATH.read_text(encoding="utf-8"))
    return [Contact(**c) for c in raw]


def find_contacts(recipient_query: str) -> list[Contact]:
    """
    Search contacts for the given recipient name string.
    Handles Latin, Devanagari, and mixed script input.

    Returns:
        []         → no match
        [contact]  → single clear match
        [c1, c2…]  → multiple similar matches (needs clarification)
    """
    if not recipient_query or not recipient_query.strip():
        return []

    # Also prepare a transliterated version for scoring
    query_latin = _transliterate(recipient_query) if _has_devanagari(recipient_query) else recipient_query

    print(f"  [Matcher] Query: '{recipient_query}'"
          + (f" → transliterated: '{query_latin}'" if query_latin != recipient_query else ""))

    contacts = _load_contacts()
    scored = [(c, _best_score(recipient_query, c)) for c in contacts]
    matches = [(c, s) for c, s in scored if s >= FUZZY_THRESHOLD]
    matches.sort(key=lambda x: x[1], reverse=True)

    if not matches:
        # Last resort: try with transliterated query only
        if _has_devanagari(recipient_query) and query_latin != recipient_query:
            print(f"  [Matcher] No match on original — retrying with '{query_latin}'")
            return find_contacts(query_latin)
        return []

    if len(matches) >= 2:
        top, second = matches[0][1], matches[1][1]
        if top - second >= 0.15:
            return [matches[0][0]]
        return [m[0] for m in matches]

    return [matches[0][0]]


def clarify_from_candidates(heard: str, candidates: list[Contact]) -> Contact | None:
    """
    Resolve ambiguity from a short candidate list.
    Handles Devanagari input for the clarification response too.
    """
    if not heard or not heard.strip():
        return None

    # Transliterate if needed
    heard_latin = _transliterate(heard) if _has_devanagari(heard) else heard
    heard_tokens = heard_latin.lower().split()

    # Strategy 1: last name match
    for candidate in candidates:
        parts = candidate.name.lower().split()
        if len(parts) > 1:
            last_name = parts[-1]
            if any(_similarity(tok, last_name) >= 0.80 for tok in heard_tokens):
                return candidate

    # Strategy 2: full name fuzzy match (try both original and transliterated)
    best_candidate = None
    best_score     = 0.0
    for candidate in candidates:
        all_forms = [candidate.name] + candidate.aliases
        score = max(
            max(_similarity(heard, f) for f in all_forms),
            max(_similarity(heard_latin, f) for f in all_forms),
        )
        if score > best_score:
            best_score     = score
            best_candidate = candidate

    if best_score >= 0.50:
        return best_candidate

    return None


def get_contact_by_upi(upi_id: str) -> Contact | None:
    for contact in _load_contacts():
        if contact.upi_id.lower() == upi_id.lower():
            return contact
    return None


# ── Quick self-test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    queries = [
        # Latin
        "Aman", "priya", "rahul", "Vicky", "simmi", "xyz",
        # Devanagari (as Whisper outputs in Hindi mode)
        "अमन", "प्रिया", "राहुल", "नेहा", "रोहन",
        # Mixed
        "अमन kumar", "अमन singh",
        # Fuzzy/mishearing
        "Amaan", "amen komar",
    ]
    print("Contact Matcher — Test\n" + "=" * 45)
    for q in queries:
        results = find_contacts(q)
        if not results:
            print(f"  '{q}' → No match")
        elif len(results) == 1:
            print(f"  '{q}' → Single: {results[0].display()}")
        else:
            print(f"  '{q}' → Multiple: {[r.display() for r in results]}")