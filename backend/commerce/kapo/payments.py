"""Payment adapter. Only the labeled fake provider exists; no real money moves.

Every call carries a stable operation key, so a retried charge or refund repeats nothing.
Test faults armed as SimulatedFault rows make the next charge decline, or succeed while
its answer is lost, which the checkout must then reconcile with lookup().
"""

import secrets

from django.db import transaction
from django.db.models import F

from .models import FakePayment, FakeTransfer, SimulatedFault

PROVIDER = "fake"


class PaymentDeclined(Exception):
    pass


class PaymentUnknown(Exception):
    """The provider may have taken the money; look it up before doing anything else."""


def _take_fault(kind: str) -> bool:
    with transaction.atomic():
        fault = (
            SimulatedFault.objects.select_for_update().filter(kind=kind, remaining__gt=0).first()
        )
        if fault is None:
            return False
        SimulatedFault.objects.filter(pk=fault.pk).update(remaining=F("remaining") - 1)
        return True


def charge(operation_key: str, amount_cents: int) -> str:
    existing = lookup(operation_key)
    if existing:
        return existing
    if _take_fault("payment_declined"):
        raise PaymentDeclined("card_declined")
    payment, _ = FakePayment.objects.get_or_create(
        operation_key=operation_key,
        defaults={"reference": "fake_" + secrets.token_hex(8), "amount_cents": amount_cents},
    )
    if _take_fault("payment_unknown"):
        raise PaymentUnknown("timeout")
    return payment.reference


def lookup(operation_key: str) -> str | None:
    payment = FakePayment.objects.filter(operation_key=operation_key).first()
    return payment.reference if payment else None


def refund(reference: str, refund_key: str, amount_cents: int) -> None:
    with transaction.atomic():
        payment = FakePayment.objects.select_for_update().get(reference=reference)
        if refund_key in payment.refund_keys:
            return
        if payment.refunded_cents + amount_cents > payment.amount_cents:
            raise PaymentDeclined("refund_exceeds_payment")
        payment.refunded_cents += amount_cents
        payment.refund_keys = [*payment.refund_keys, refund_key]
        payment.save(update_fields=["refunded_cents", "refund_keys"])


def transfer(operation_key: str, amount_cents: int) -> str:
    """Pay the seller's share once per key; a bank payout from the provider is separate."""
    row, _ = FakeTransfer.objects.get_or_create(
        operation_key=operation_key,
        defaults={"reference": "fake_tr_" + secrets.token_hex(8), "amount_cents": amount_cents},
    )
    return row.reference
