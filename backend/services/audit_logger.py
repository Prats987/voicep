"""Append-only audit logging for biometric operations.

This module writes structured JSON-line audit records and is intended for
security/compliance event tracking across voice auth and spoof checks.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AUDIT_LOG_PATH = Path("data") / "biometric_audit_logs.jsonl"

_FILE_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ensure_parent() -> None:
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)


def _append_json_line(payload: dict[str, Any]) -> None:
    _ensure_parent()
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    with _FILE_LOCK:
        # Append-only mode: never truncate or rewrite existing content.
        with AUDIT_LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(line)


def log_voice_auth_attempt(
    session_id: str,
    similarity_score: float,
    passed: bool,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Log one voice authentication attempt in append-only JSON format."""
    entry: dict[str, Any] = {
        "operation": "voice_auth",
        "session_id": session_id,
        "timestamp": _utc_now_iso(),
        "similarity_score": round(float(similarity_score), 6),
        "result": "pass" if passed else "fail",
    }
    if metadata:
        entry["metadata"] = metadata

    _append_json_line(entry)
    return entry


def log_biometric_attempt(
    operation: str,
    session_id: str,
    result: str,
    similarity_score: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generic biometric logger for future modules (e.g., spoof detector)."""
    entry: dict[str, Any] = {
        "operation": operation,
        "session_id": session_id,
        "timestamp": _utc_now_iso(),
        "result": result,
    }
    if similarity_score is not None:
        entry["similarity_score"] = round(float(similarity_score), 6)
    if metadata:
        entry["metadata"] = metadata

    _append_json_line(entry)
    return entry


def log_anti_spoof_attempt(
    session_id: str,
    spoof_score: float,
    is_real: bool,
    stage: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Log an anti-spoofing verdict in the same append-only audit stream."""
    entry: dict[str, Any] = {
        "operation": "anti_spoof",
        "session_id": session_id,
        "timestamp": _utc_now_iso(),
        "spoof_score": round(float(spoof_score), 6),
        "result": "real" if is_real else "spoof",
        "stage": stage,
    }
    if metadata:
        entry["metadata"] = metadata

    _append_json_line(entry)
    return entry


__all__ = ["log_anti_spoof_attempt", "log_biometric_attempt", "log_voice_auth_attempt"]
