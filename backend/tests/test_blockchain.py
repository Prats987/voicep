"""Blockchain unit tests: blocks, validity, transaction payload."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("VOICEPAY_DISABLE_AASIST", "1")

from blockchain.blockchain import Blockchain, reset_blockchain_for_tests


@pytest.fixture(autouse=True)
def _fresh_chain():
    reset_blockchain_for_tests()


def test_genesis_and_add_transaction():
    bc = Blockchain()
    assert len(bc.chain) == 1
    idx = bc.add_transaction({"tx_ref": "VPTEST1", "amount": 100, "user_id": "u1"})
    assert idx == 1
    assert len(bc.chain) == 2
    assert bc.last_block.transactions[0]["tx_ref"] == "VPTEST1"


def test_chain_validity_holds():
    bc = Blockchain()
    bc.add_transaction({"tx_ref": "A", "amount": 1})
    bc.add_transaction({"tx_ref": "B", "amount": 2})
    assert bc.is_chain_valid() is True


def test_log_transaction_writes_to_blockchain():
    from services.transaction_logger import log_transaction

    reset_blockchain_for_tests()
    block = log_transaction(
        user_id="chain_user",
        tx_ref="VPCHAIN01",
        amount=50,
        recipient="Aman Kumar",
        language="en",
    )
    assert block is not None
    from blockchain.blockchain import get_blockchain

    assert get_blockchain().is_chain_valid()


def test_blockchain_persists_to_disk(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    from blockchain import blockchain as bc_mod

    bc_mod.reset_blockchain_for_tests()
    chain = bc_mod.get_blockchain()
    idx = chain.add_transaction({"tx_ref": "VPPERSIST1", "amount": 123, "user_id": "u1"})
    assert idx == 1

    blockchain_file = Path("data") / "blockchain.json"
    assert blockchain_file.exists()

    bc_mod._chain = None
    reloaded = bc_mod.get_blockchain()
    assert reloaded.is_chain_valid() is True
    assert reloaded.last_block.transactions[0]["tx_ref"] == "VPPERSIST1"
