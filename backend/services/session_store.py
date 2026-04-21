"""
VoicePay — Session Store
=========================
In-memory session management for the 2-step payment flow.

  Step 1 (/pay/start)   → creates session, returns session_id
  Step 2 (/pay/confirm) → consumes session, executes payment

Sessions expire after SESSION_TTL_SECONDS (default: 120s).
For production, replace with Redis using the same interface.
"""

import time
import threading
import logging
from typing import Optional

logger = logging.getLogger("voicepay.sessions")

SESSION_TTL_SECONDS = 120  # 2 minutes to complete the payment flow


class PaymentSession:
    """Holds all state needed between /pay/start and /pay/confirm."""

    def __init__(
        self,
        user_id:     str,
        intent:      dict,
        contact:     dict,
        similarity:  float,
        lang:        str,
        phrase:      str,
        session_id:  str,
    ):
        self.user_id    = user_id
        self.intent     = intent      # {action, amount, recipient, lang, confidence}
        self.contact    = contact     # matched contact from contacts.json
        self.similarity = similarity  # voiceprint similarity score
        self.lang       = lang        # detected language code
        self.phrase     = phrase      # the phrase this user must repeat
        self.session_id = session_id
        self.created_at = time.time()
        self.expires_at = self.created_at + SESSION_TTL_SECONDS

    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def seconds_remaining(self) -> int:
        return max(0, int(self.expires_at - time.time()))

    def to_dict(self) -> dict:
        return {
            "session_id":  self.session_id,
            "user_id":     self.user_id,
            "intent":      self.intent,
            "contact":     self.contact,
            "similarity":  self.similarity,
            "lang":        self.lang,
            "phrase":      self.phrase,
            "expires_at":  self.expires_at,
        }


class SessionStore:
    """
    Thread-safe in-memory store.
    Interface is identical to what a Redis implementation would expose,
    so swapping backends requires only changing this class.
    """

    def __init__(self):
        self._store: dict[str, PaymentSession] = {}
        self._lock  = threading.Lock()

    # ── Write ──────────────────────────────────────────────────────────────────

    def create(self, session: PaymentSession) -> None:
        with self._lock:
            self._store[session.session_id] = session
        logger.info(f"Session created: {session.session_id[:8]}…  "
                    f"user={session.user_id}  lang={session.lang}  "
                    f"amount=₹{session.intent.get('amount')}  "
                    f"ttl={SESSION_TTL_SECONDS}s")

    # ── Read + consume (atomic pop) ────────────────────────────────────────────

    def get(self, session_id: str) -> Optional[PaymentSession]:
        """
        Retrieve a session without consuming it.
        Returns None if not found or expired.
        """
        with self._lock:
            session = self._store.get(session_id)

        if session is None:
            return None

        if session.is_expired():
            with self._lock:
                self._store.pop(session_id, None)
            logger.warning(f"Session expired on get: {session_id[:8]}…")
            return None

        return session

    def save(self, session: PaymentSession) -> None:
        """Upsert an existing session after mutating dialog state."""
        with self._lock:
            self._store[session.session_id] = session

    def pop(self, session_id: str) -> Optional[PaymentSession]:
        """
        Atomically retrieve and delete a session.
        Returns None if not found or already expired.
        Sessions are single-use — consumed on retrieval.
        """
        with self._lock:
            session = self._store.pop(session_id, None)

        if session is None:
            logger.warning(f"Session not found: {session_id[:8]}…")
            return None

        if session.is_expired():
            logger.warning(f"Session expired: {session_id[:8]}…  "
                           f"(expired {int(time.time() - session.expires_at)}s ago)")
            return None

        logger.info(f"Session consumed: {session_id[:8]}…  "
                    f"user={session.user_id}")
        return session

    # ── Utilities ──────────────────────────────────────────────────────────────

    def count(self) -> int:
        """Returns number of active (non-expired) sessions."""
        with self._lock:
            return sum(1 for s in self._store.values() if not s.is_expired())

    def clear_all(self) -> None:
        with self._lock:
            count = len(self._store)
            self._store.clear()
        logger.info(f"Cleared {count} sessions")

    def purge_expired(self) -> int:
        """Remove expired sessions. Call periodically in production."""
        with self._lock:
            expired = [sid for sid, s in self._store.items() if s.is_expired()]
            for sid in expired:
                del self._store[sid]
        if expired:
            logger.info(f"Purged {len(expired)} expired session(s)")
        return len(expired)


# Singleton — imported by routers
session_store = SessionStore()
