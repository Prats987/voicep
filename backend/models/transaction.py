"""Domain model for a settled voice-initiated transaction."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class TransactionRecord:
    """Logical transaction after successful confirmation (mirrors log + chain entry)."""

    tx_ref: str
    user_id: str
    amount: int
    recipient: str
    language: str
    timestamp: int
    block: int | None = None
    settled: bool = True
