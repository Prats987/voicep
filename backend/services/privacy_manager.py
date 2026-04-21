"""Consent and privacy audit utilities for voice authentication.

Stores consent events in a structured JSON log and exposes helper APIs
for checking whether a user has an active consent record for enrollment.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

CONSENT_SCOPE_VOICE_AUTH = "voice_authentication_usage"
DEFAULT_CONSENT_VERSION = "v1.0"
CONSENT_EXPIRY_DAYS = 90
CONSENT_LOG_PATH = Path("data") / "consent_logs.json"

_FILE_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_utc_timestamp(value: str) -> datetime | None:
    """Parse an ISO-8601 timestamp and normalize to UTC."""
    if not value:
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def _is_consent_expired(timestamp: str) -> bool:
    parsed = _parse_utc_timestamp(timestamp)
    if parsed is None:
        return True
    expiry_cutoff = datetime.now(timezone.utc) - timedelta(days=CONSENT_EXPIRY_DAYS)
    return parsed < expiry_cutoff


def _ensure_log_file() -> None:
    CONSENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONSENT_LOG_PATH.exists():
        CONSENT_LOG_PATH.write_text("[]", encoding="utf-8")


def _read_logs() -> list[dict[str, Any]]:
    _ensure_log_file()
    try:
        content = CONSENT_LOG_PATH.read_text(encoding="utf-8").strip()
        if not content:
            return []
        data = json.loads(content)
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        # Fail closed on malformed content by treating as empty and rewriting.
        return []
    return []


def _write_logs(logs: list[dict[str, Any]]) -> None:
    _ensure_log_file()
    temp_path = CONSENT_LOG_PATH.with_suffix(".json.tmp")
    payload = json.dumps(logs, ensure_ascii=False, indent=2)
    temp_path.write_text(payload, encoding="utf-8")
    temp_path.replace(CONSENT_LOG_PATH)


def log_consent(
    user_id: str,
    consent_given: bool,
    consent_version: str = DEFAULT_CONSENT_VERSION,
    scope: str = CONSENT_SCOPE_VOICE_AUTH,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a consent event to the structured JSON log and return it."""
    entry: dict[str, Any] = {
        "user_id": user_id,
        "timestamp": _utc_now_iso(),
        "consent_version": consent_version,
        "scope": scope,
        "consent_given": bool(consent_given),
    }
    if metadata:
        entry["metadata"] = metadata

    with _FILE_LOCK:
        logs = _read_logs()
        logs.append(entry)
        _write_logs(logs)

    return entry


def get_user_consent(
    user_id: str,
    scope: str = CONSENT_SCOPE_VOICE_AUTH,
) -> dict[str, Any] | None:
    """Return the latest unexpired consent record for a user and scope.

    Consent expires after `CONSENT_EXPIRY_DAYS` days. If the latest matching
    consent is expired (or timestamp is invalid), this returns None.
    """
    with _FILE_LOCK:
        logs = _read_logs()

    for entry in reversed(logs):
        if entry.get("user_id") == user_id and entry.get("scope") == scope:
            if _is_consent_expired(str(entry.get("timestamp", ""))):
                return None
            return entry
    return None


def _safe_delete_file(path: Path) -> tuple[bool, str | None]:
    """Delete file if present. Returns (deleted, error_message)."""
    try:
        if path.is_file():
            path.unlink()
            return True, None
        return False, None
    except OSError as exc:
        return False, str(exc)


def _delete_matching_files(directory: Path, patterns: tuple[str, ...]) -> tuple[int, int, list[str]]:
    """Delete files in a directory matching any glob pattern."""
    deleted = 0
    missing = 0
    errors: list[str] = []

    if not directory.exists():
        return deleted, missing, errors

    seen: set[Path] = set()
    for pattern in patterns:
        for path in directory.glob(pattern):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            was_deleted, err = _safe_delete_file(path)
            if was_deleted:
                deleted += 1
            elif err:
                errors.append(f"{path}: {err}")
            else:
                missing += 1
    return deleted, missing, errors


def delete_all_data(base_dir: str | Path = ".") -> dict[str, Any]:
    """Securely delete enrolled voiceprint artifacts and privacy logs.

    Deletes:
    - Encrypted voiceprints (`enrolled_voices/*.enc`)
    - Stored audio artifacts (`temp_audio/*` and `services/audio/*` audio files)
    - Consent log (`data/consent_logs.json`)
    - Biometric audit log (`data/biometric_audit_logs.jsonl`)

    The function is safe to call repeatedly and does not crash if files are absent.
    """
    root = Path(base_dir)
    enrolled_dir = root / "enrolled_voices"
    temp_audio_dir = root / "temp_audio"
    legacy_audio_dir = root / "services" / "audio"
    consent_log = root / "data" / "consent_logs.json"
    audit_log = root / "data" / "biometric_audit_logs.jsonl"

    audio_patterns = ("*.wav", "*.mp3", "*.m4a", "*.flac", "*.ogg")

    enc_deleted, enc_missing, enc_errors = _delete_matching_files(enrolled_dir, ("*.enc",))
    enrolled_audio_deleted, enrolled_audio_missing, enrolled_audio_errors = _delete_matching_files(
        enrolled_dir,
        audio_patterns,
    )
    temp_deleted, temp_missing, temp_errors = _delete_matching_files(temp_audio_dir, ("*",))
    legacy_deleted, legacy_missing, legacy_errors = _delete_matching_files(legacy_audio_dir, audio_patterns)

    logs_deleted = 0
    logs_missing = 0
    log_errors: list[str] = []
    for log_file in (consent_log, audit_log):
        was_deleted, err = _safe_delete_file(log_file)
        if was_deleted:
            logs_deleted += 1
        elif err:
            log_errors.append(f"{log_file}: {err}")
        else:
            logs_missing += 1

    errors = enc_errors + enrolled_audio_errors + temp_errors + legacy_errors + log_errors
    summary = {
        "deleted": {
            "encrypted_voiceprints": enc_deleted,
            "audio_files": enrolled_audio_deleted + temp_deleted + legacy_deleted,
            "privacy_logs": logs_deleted,
        },
        "missing": {
            "encrypted_voiceprints": enc_missing,
            "audio_files": enrolled_audio_missing + temp_missing + legacy_missing,
            "privacy_logs": logs_missing,
        },
        "errors": errors,
        "status": "ok" if not errors else "partial",
    }

    print(
        "Secure data deletion complete: "
        f"enc={summary['deleted']['encrypted_voiceprints']}, "
        f"audio={summary['deleted']['audio_files']}, "
        f"logs={summary['deleted']['privacy_logs']}, "
        f"errors={len(errors)}"
    )
    return summary


__all__ = [
    "CONSENT_SCOPE_VOICE_AUTH",
    "CONSENT_EXPIRY_DAYS",
    "DEFAULT_CONSENT_VERSION",
    "delete_all_data",
    "get_user_consent",
    "log_consent",
]
