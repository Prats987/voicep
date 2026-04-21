from __future__ import annotations

from services import audit_logger


def test_log_anti_spoof_attempt_shape(monkeypatch):
    captured = {}

    def fake_append(payload):
        captured.update(payload)

    monkeypatch.setattr(audit_logger, "_append_json_line", fake_append)
    monkeypatch.setattr(audit_logger, "_utc_now_iso", lambda: "2026-04-02T00:00:00Z")

    entry = audit_logger.log_anti_spoof_attempt(
        session_id="session-123",
        spoof_score=0.1234567,
        is_real=False,
        stage="aasist",
        metadata={"prefilter": "liveness"},
    )

    assert captured == entry
    assert entry["operation"] == "anti_spoof"
    assert entry["session_id"] == "session-123"
    assert entry["timestamp"] == "2026-04-02T00:00:00Z"
    assert entry["spoof_score"] == 0.123457
    assert entry["result"] == "spoof"
    assert entry["stage"] == "aasist"
    assert entry["metadata"] == {"prefilter": "liveness"}