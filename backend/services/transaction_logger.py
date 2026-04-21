"""
VoicePay — Transaction Logger
==============================
Writes a local JSON log alongside the on-chain record.
Kept as a secondary audit trail even after blockchain is integrated.
"""

import os
import json
import time
import logging
import uuid
from pathlib import Path

logger = logging.getLogger("voicepay.txlog")

LOG_FILE = "logs/transactions.json"
LOG_PATH = Path(LOG_FILE)


def _ensure_log_path() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not LOG_PATH.exists():
        LOG_PATH.write_text(json.dumps({"transactions": []}, indent=2), encoding="utf-8")


def _save(data: dict) -> None:
    _ensure_log_path()
    temp_path = LOG_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp_path.replace(LOG_PATH)


def log_transaction(
    user_id:    str,
    tx_ref:     str,
    amount:     int,
    recipient:  str,
    language:   str,
    transaction_id: str | None = None,
    voice_hash: str | None = None,
    block:      int | None = None,
) -> int | None:
    """
    Persist to JSON audit log and append the same payload to the in-process blockchain.

    Returns the block index when the chain accepts the record, else None.
    """
    _ensure_log_path()
    transaction_id = transaction_id or f"tx_{uuid.uuid4().hex}"
    entry = {
        "transaction_id": transaction_id,
        "tx_ref":     tx_ref,
        "user_id":    user_id,
        "amount":     amount,
        "recipient":  recipient,
        "language":   language,
        "voice_hash": voice_hash,
        "block":      None,
        "timestamp":  int(time.time()),
        "settled":    True,
    }
    block_idx: int | None = None
    try:
        from blockchain.blockchain import get_blockchain

        block_idx = get_blockchain().add_transaction(dict(entry))
        entry["block"] = block_idx
    except Exception as exc:
        logger.warning("Blockchain append failed (JSON log still saved): %s", exc)
        entry["block"] = None

    data = _load()
    data.setdefault("transactions", []).append(entry)
    _save(data)
    logger.info("Transaction logged: %s  id=%s  ₹%s → %s  block=%s", tx_ref, transaction_id, amount, recipient, block_idx)
    return block_idx


def load_transactions(user_id: str) -> list[dict]:
    data = _load()
    return [
        t for t in data.get("transactions", [])
        if t.get("user_id") == user_id
    ]


def print_transaction_history(limit: int = 10) -> None:
    data = _load()
    transactions = data.get("transactions", [])[-limit:]
    for txn in transactions:
        print(
            f"{txn.get('transaction_id', txn.get('tx_ref'))} | {txn.get('user_id')} | "
            f"₹{txn.get('amount')} → {txn.get('recipient')} | block={txn.get('block')}"
        )


def _load() -> dict:
    if LOG_PATH.exists():
        with open(LOG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"transactions": []}
