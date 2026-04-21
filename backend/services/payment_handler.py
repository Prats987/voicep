"""
payment_handler.py — Mock UPI Payment Executor (Demo)

Simulates the UPI payment flow from your architecture:
  Backend validates user identity and transaction details →
  Transaction Handler sends payment request to UPI Bank API →
  Secure Encryption Layer TLS/SSL →
  Payment Executed via Bank Gateway →
  UPI Bank API sends transaction response

In the demo, no real money moves. The handler:
  - Validates inputs
  - Simulates a network call (with mock success/failure)
  - Returns a transaction result with a reference ID
"""

from __future__ import annotations
import random
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

try:
    from .contact_matcher import Contact
except ImportError:
    from contact_matcher import Contact


@dataclass
class PaymentResult:
    success:       bool
    reference_id:  str
    amount:        int
    recipient:     Contact
    message:       str          # human-readable result
    timestamp:     float        # unix timestamp

    def summary(self) -> str:
        status = "SUCCESS ✅" if self.success else "FAILED ❌"
        return (
            f"Payment {status}\n"
            f"  Amount    : ₹{self.amount}\n"
            f"  To        : {self.recipient.name} ({self.recipient.upi_id})\n"
            f"  Reference : {self.reference_id}\n"
            f"  Message   : {self.message}"
        )

    def hindi_summary(self) -> str:
        """For TTS in Hindi mode."""
        if self.success:
            return (
                f"{self.recipient.name} को {self.amount} रुपये सफलतापूर्वक भेज दिए गए। "
                f"Reference number है {self.reference_id[-6:]}।"
            )
        return f"Payment सफल नहीं हुई। {self.message}"


# ── Validation ────────────────────────────────────────────────────────────────

class PaymentValidationError(Exception):
    pass


def _validate(amount: int, recipient: Contact) -> None:
    if amount <= 0:
        raise PaymentValidationError("Amount must be greater than 0.")
    if amount > 100_000:
        raise PaymentValidationError("Amount exceeds demo limit of ₹1,00,000.")
    if not recipient.upi_id:
        raise PaymentValidationError("Recipient UPI ID is missing.")


# ── Mock UPI API call ─────────────────────────────────────────────────────────

def _mock_upi_api_call(upi_id: str, amount: int) -> tuple[bool, str]:
    """
    Simulate a UPI Bank API call.
    In a real system this would be an HTTPS POST to the payment gateway.

    Returns:
        (success: bool, message: str)
    """
    # Simulate network latency (0.5–1.5 seconds)
    time.sleep(random.uniform(0.5, 1.5))

    # 95% success rate for demo
    if random.random() < 0.95:
        return True, "Transaction approved by bank."
    else:
        return False, "Bank declined the transaction. Please retry."


# ── Public API ────────────────────────────────────────────────────────────────

def execute_payment(amount: int, recipient: Contact) -> PaymentResult:
    """
    Execute a mock UPI payment.

    Args:
        amount:    Amount in INR (integer).
        recipient: Contact object with UPI ID.

    Returns:
        PaymentResult with success flag and reference ID.
    """
    reference_id = f"VP{uuid.uuid4().hex[:10].upper()}"
    timestamp    = time.time()

    # Validate inputs
    try:
        _validate(amount, recipient)
    except PaymentValidationError as e:
        return PaymentResult(
            success=False,
            reference_id=reference_id,
            amount=amount,
            recipient=recipient,
            message=str(e),
            timestamp=timestamp,
        )

    # Simulate TLS-encrypted UPI API call
    print(f"  [UPI] Sending ₹{amount} to {recipient.upi_id} via mock bank gateway...")
    success, message = _mock_upi_api_call(recipient.upi_id, amount)

    return PaymentResult(
        success=success,
        reference_id=reference_id,
        amount=amount,
        recipient=recipient,
        message=message,
        timestamp=timestamp,
    )


# ── Quick self-test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    from contact_matcher import find_contacts

    matches = find_contacts("Aman")
    if matches:
        result = execute_payment(500, matches[0])
        print(result.summary())
        print("\nHindi:", result.hindi_summary())
    else:
        print("No contact found for test.")