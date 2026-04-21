"""
Lightweight hash-linked blockchain for VoicePay transaction records.

Each settled transaction is stored as its own block (demo-friendly, easy to test).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _hash_block(previous_hash: str, index: int, timestamp: float, transactions: list[dict[str, Any]]) -> str:
    payload = _canonical_json(
        {"index": index, "previous_hash": previous_hash, "timestamp": timestamp, "transactions": transactions}
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


BLOCKCHAIN_PATH = Path("data") / "blockchain.json"


def _load_chain_payload() -> list[dict[str, Any]] | None:
    if not BLOCKCHAIN_PATH.is_file():
        return None
    try:
        payload = json.loads(BLOCKCHAIN_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        payload = payload.get("chain")
    if not isinstance(payload, list):
        return None
    return payload


def _save_chain_payload(chain: list[Block]) -> None:
    BLOCKCHAIN_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"chain": [block.to_dict() for block in chain]}
    temp_path = BLOCKCHAIN_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp_path.replace(BLOCKCHAIN_PATH)


@dataclass(slots=True)
class Block:
    index: int
    timestamp: float
    transactions: list[dict[str, Any]]
    previous_hash: str
    hash: str

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


class Blockchain:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.chain: list[Block] = []
        if not self._load_from_disk():
            self._add_genesis()
            _save_chain_payload(self.chain)

    def _load_from_disk(self) -> bool:
        payload = _load_chain_payload()
        if not payload:
            return False

        try:
            chain: list[Block] = []
            for item in payload:
                chain.append(
                    Block(
                        index=int(item["index"]),
                        timestamp=float(item["timestamp"]),
                        transactions=list(item.get("transactions", [])),
                        previous_hash=str(item["previous_hash"]),
                        hash=str(item["hash"]),
                    )
                )
        except Exception:
            return False

        self.chain = chain
        if not self.is_chain_valid():
            self.chain = []
            return False
        return True

    def _add_genesis(self) -> None:
        ts = time.time()
        genesis_hash = _hash_block("0", 0, ts, [])
        self.chain.append(Block(index=0, timestamp=ts, transactions=[], previous_hash="0", hash=genesis_hash))

    @property
    def last_block(self) -> Block:
        return self.chain[-1]

    def add_transaction(self, transaction: dict[str, Any]) -> int:
        """
        Append a new block containing a single transaction dict (copied).
        Returns the new block's index.
        """
        tx_copy = dict(transaction)
        with self._lock:
            prev = self.last_block
            idx = len(self.chain)
            ts = time.time()
            txs = [tx_copy]
            h = _hash_block(prev.hash, idx, ts, txs)
            block = Block(index=idx, timestamp=ts, transactions=txs, previous_hash=prev.hash, hash=h)
            self.chain.append(block)
            _save_chain_payload(self.chain)
            return idx

    def is_chain_valid(self) -> bool:
        with self._lock:
            if len(self.chain) < 1:
                return False
            genesis = self.chain[0]
            if genesis.previous_hash != "0":
                return False
            if genesis.hash != _hash_block("0", 0, genesis.timestamp, genesis.transactions):
                return False
            for i in range(1, len(self.chain)):
                curr = self.chain[i]
                prev = self.chain[i - 1]
                if curr.previous_hash != prev.hash:
                    return False
                expected = _hash_block(prev.hash, curr.index, curr.timestamp, curr.transactions)
                if curr.hash != expected:
                    return False
            return True


_chain: Blockchain | None = None
_chain_lock = threading.Lock()


def get_blockchain() -> Blockchain:
    global _chain
    with _chain_lock:
        if _chain is None:
            _chain = Blockchain()
        return _chain


def reset_blockchain_for_tests() -> None:
    """Start a fresh chain (pytest only)."""
    global _chain
    with _chain_lock:
        try:
            BLOCKCHAIN_PATH.unlink(missing_ok=True)
        except Exception:
            pass
        _chain = Blockchain()
        _save_chain_payload(_chain.chain)
