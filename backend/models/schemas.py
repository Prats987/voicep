"""
VoicePay — Pydantic Schemas
============================
All request/response models for the API.

FIXES:
  - Removed broken ex() helper (referenced undefined `example` variable)
  - Standardised all Field() calls to use json_schema_extra for examples
  - Added WakeTokenResponse for the new /wake/token endpoint
  - Added EnrollMultiSampleResponse for multi-sample enrollment
  - Added GateStatus for per-gate detail in PayStartResponse
  - All Optional fields now use `Optional[X] = None` pattern (Pydantic v2 safe)
"""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


# ── Enrollment ─────────────────────────────────────────────────────────────────

class EnrollResponse(BaseModel):
    user_id: str = Field(..., json_schema_extra={"example": "user_001"})
    status: str  = Field(..., json_schema_extra={"example": "enrolled",
                                                  "description": "'enrolled' or 'updated'"})
    message: str = Field(..., json_schema_extra={"example": "Voice enrolled successfully."})
    samples_used: Optional[int] = Field(None, json_schema_extra={"example": 3,
                                         "description": "Number of samples averaged into voiceprint"})
    self_test_similarity: Optional[float] = Field(None, json_schema_extra={"example": 0.82,
                                                   "description": "Self-test cosine similarity after enrollment"})


# ── Wake word ──────────────────────────────────────────────────────────────────

class WakeTokenResponse(BaseModel):
    """Returned by POST /wake/token — signals server to prepare a session."""
    user_id: str  = Field(..., json_schema_extra={"example": "user_001"})
    token: str    = Field(..., json_schema_extra={"example": "wt_a3f8c1d2",
                                                   "description": "Short-lived token (60s) passed to /pay/start"})
    expires_in: int = Field(..., json_schema_extra={"example": 60,
                                                     "description": "Token TTL in seconds"})
    message: str  = Field(..., json_schema_extra={"example": "Ready. Say your payment command."})


# ── Payment: Step 1 — start ────────────────────────────────────────────────────

class GateStatus(BaseModel):
    name: str    = Field(..., json_schema_extra={"example": "liveness"})
    passed: bool = Field(..., json_schema_extra={"example": True})
    score: Optional[float] = Field(None, json_schema_extra={"example": 0.91})
    detail: Optional[str]  = Field(None, json_schema_extra={"example": "AASIST score=0.91"})


class ParsedIntent(BaseModel):
    """The payment command extracted from voice."""
    action:     str   = Field(..., json_schema_extra={"example": "send"})
    amount:     int   = Field(..., json_schema_extra={"example": 500,
                                                       "description": "Amount in rupees (integer)"})
    recipient:  str   = Field(..., json_schema_extra={"example": "Aman Kumar"})
    lang:       str   = Field(..., json_schema_extra={"example": "hi",
                                                       "description": "Detected language code"})
    confidence: float = Field(..., json_schema_extra={"example": 0.97,
                                                       "description": "NLP confidence 0–1"})


class PayStartResponse(BaseModel):
    session_id:    str              = Field(..., json_schema_extra={"example": "a3f8c1d2-..."})
    detected_lang: str              = Field(..., json_schema_extra={"example": "hi"})
    intent:        ParsedIntent
    gates:         list[GateStatus] = Field(default_factory=list,
                                            json_schema_extra={"description": "Per-gate pass/fail detail"})
    gates_passed:  list[str]        = Field(default_factory=list,
                                            json_schema_extra={"example": ["liveness", "tone", "voiceprint"]})
    phrase:        str              = Field(..., json_schema_extra={"example": "चार हरे पेड़",
                                                                    "description": "Phrase the user must now repeat"})
    message:       str              = Field(..., json_schema_extra={"example": "अमन को ₹500 भेजें? वाक्यांश दोहराएं।",
                                                                    "description": "TTS text for the mobile app to read"})


# ── Payment: Step 2 — confirm ─────────────────────────────────────────────────

class PayConfirmResponse(BaseModel):
    transaction_id: Optional[str] = Field(None, json_schema_extra={"example": "tx_01J...", "description": "Unique transaction id"})
    success:    bool          = Field(..., json_schema_extra={"example": True})
    tx_ref:     str           = Field(..., json_schema_extra={"example": "VP1A2B3C4D5E",
                                                              "description": "Transaction reference"})
    amount:     int           = Field(..., json_schema_extra={"example": 500})
    recipient:  str           = Field(..., json_schema_extra={"example": "Aman Kumar"})
    message:    str           = Field(..., json_schema_extra={"example": "₹500 sent to Aman Kumar."})
    voice_hash: Optional[str] = Field(None, json_schema_extra={"example": "e3b0c44298fc...",
                                                                "description": "SHA-256 voice proof"})
    block:      Optional[int] = Field(None, json_schema_extra={"example": 42,
                                                                "description": "Blockchain block number"})


# ── Transactions ───────────────────────────────────────────────────────────────

class TransactionItem(BaseModel):
    transaction_id: Optional[str] = Field(None, json_schema_extra={"example": "tx_01J..."})
    tx_ref:    str  = Field(..., json_schema_extra={"example": "VP1A2B3C4D5E"})
    amount:    int  = Field(..., json_schema_extra={"example": 500})
    recipient: str  = Field(..., json_schema_extra={"example": "Aman Kumar"})
    language:  str  = Field(..., json_schema_extra={"example": "hi"})
    timestamp: int  = Field(..., json_schema_extra={"example": 1710000000,
                                                     "description": "Unix timestamp"})
    settled:   bool = Field(True)


class TransactionListResponse(BaseModel):
    user_id:      str                   = Field(..., json_schema_extra={"example": "user_001"})
    transactions: list[TransactionItem] = Field(default_factory=list)
    count:        int                   = Field(..., json_schema_extra={"example": 3})


# ── Phrase OTP ─────────────────────────────────────────────────────────────────

class PhraseResponse(BaseModel):
    phrase: str = Field(..., json_schema_extra={"example": "चार हरे पेड़"})
    lang:   str = Field(..., json_schema_extra={"example": "hi"})


# ── Error ──────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error:   str           = Field(..., json_schema_extra={"example": "liveness_failed"})
    message: str           = Field(..., json_schema_extra={"example": "Replay attack detected."})
    gate:    Optional[str] = Field(None, json_schema_extra={"example": "liveness"})
    detail:  Optional[str] = Field(None, json_schema_extra={"example": "Energy variance too low."})
