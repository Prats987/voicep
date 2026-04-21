"""Simple proof-linked chain for immutable transaction audit."""

from .blockchain import Blockchain, get_blockchain, reset_blockchain_for_tests

__all__ = ["Blockchain", "get_blockchain", "reset_blockchain_for_tests"]
