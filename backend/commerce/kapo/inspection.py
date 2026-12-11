"""Receipt, the 24-hour inspection, disputes and the seller transfer of paid orders.

Invariants
- Inspection starts once, at the buyer's confirmed receipt; a repeat never restarts it.
  Carrier delivery events start nothing until their codes are validated (T077).
- The seller's share is transferred only after the window ends or the buyer accepts
  early, with no open dispute and no refund; the transfer key is the order ID.
- A dispute opened before the deadline blocks the transfer until staff resolve it.
  A refund resolution returns the full amount through the normal refund path.
- The window is KAPO's protection period; it does not limit statutory rights.
"""

from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from kapo_support.http import ApiProblem
from kapo_support.private_api import require_identity_grant

from . import payments, rates
from .models import Dispute, DisputeReason, DisputeStatus, Handover, Order, OrderStatus, Shipment
from .orders import _participant, refund_ended_orders

INSPECTION = timedelta(hours=24)
LEFT_SELLER = {Handover.SELLER_REPORTED, Handover.CARRIER_CONFIRMED}


def _buyer_order(actor: UUID, order_id: UUID) -> Order:
    order = _participant(order_id, actor)
    if order.buyer_id != actor:
        raise ApiProblem(403, "NOT_BUYER", "Only the buyer can do this.")
    return order


def _buyer_paid_order(actor: UUID, order_id: UUID) -> Order:
    order = _buyer_order(actor, order_id)
    if order.checkout_attempt_id is None or order.status != OrderStatus.ACCEPTED:
        raise ApiProblem(409, "NOT_PROTECTED", "This order has no protected payment.")
    return order


def confirm_receipt(actor: UUID, order_id: UUID) -> Order:
    """The buyer received the parcel. An unpaid purchase request completes here; a paid
    order starts its inspection."""
    order = _buyer_order(actor, order_id)
    if order.status != OrderStatus.ACCEPTED:
        raise ApiProblem(409, "NOT_ACCEPTED", "The seller has not accepted this order.")
    shipment = Shipment.objects.filter(pk=order.pk).first()
    if shipment is None or shipment.handover not in LEFT_SELLER:
        raise ApiProblem(409, "NOT_SHIPPED", "The seller has not sent the parcel yet.")
    now = timezone.now()
    ends = now + INSPECTION if order.checkout_attempt_id else None
    Order.objects.filter(pk=order.pk, delivered_at__isnull=True).update(
        delivered_at=now, inspection_ends_at=ends
    )
    return Order.objects.get(pk=order.pk)


def accept(actor: UUID, order_id: UUID) -> Order:
    order = _buyer_paid_order(actor, order_id)
    if order.delivered_at is None:
        raise ApiProblem(409, "NOT_RECEIVED", "Confirm that you received the item first.")
    if Dispute.objects.filter(order=order, status=DisputeStatus.OPEN).exists():
        raise ApiProblem(409, "DISPUTE_OPEN", "A dispute on this order is still open.")
    Order.objects.filter(pk=order.pk, buyer_accepted_at__isnull=True).update(
        buyer_accepted_at=timezone.now()
    )
    release_payouts(Order.objects.get(pk=order.pk))
    return Order.objects.get(pk=order.pk)


def open_dispute(actor: UUID, order_id: UUID, body: dict) -> Order:
    order = _buyer_paid_order(actor, order_id)
    reason, details = body.get("reason"), str(body.get("details") or "").strip()
    errors = {}
    if reason not in DisputeReason.values:
        errors["reason"] = ["required"]
    if not 10 <= len(details) <= 2000:
        errors["details"] = ["length"]
    if errors:
        raise ApiProblem(422, "INVALID_FIELDS", "Describe the problem.", field_errors=errors)
    now = timezone.now()
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if Dispute.objects.filter(order=locked).exists():
            return locked  # One dispute per order; a repeat returns it.
        closed = (
            locked.buyer_accepted_at
            or locked.paid_out_at
            or (locked.inspection_ends_at and locked.inspection_ends_at <= now)
        )
        if closed:
            raise ApiProblem(409, "INSPECTION_CLOSED", "The inspection period has ended.")
        if locked.delivered_at is None and reason != DisputeReason.NOT_RECEIVED:
            raise ApiProblem(
                409, "NOT_RECEIVED", "Before receipt you can report only a missing parcel."
            )
        Dispute.objects.create(order=locked, reason=reason, details=details, opened_at=now)
    return Order.objects.get(pk=order.pk)


def _staff(actor: UUID, resource: dict) -> None:
    require_identity_grant(
        issuer="commerce",
        key=settings.COMMERCE_IDENTITY_KEY,
        actor=actor,
        action="ops.disputes.resolve",
        resource=resource,
    )


def open_disputes(staff: UUID) -> list[dict]:
    """The reviewer queue: open disputes, oldest first, without buyer contact data."""
    _staff(staff, {})
    rows = Dispute.objects.filter(status=DisputeStatus.OPEN).select_related("order")
    return [
        {
            "order_id": str(row.order_id),
            "number": row.order.number,
            "title": row.order.title,
            "total_cents": row.order.total_cents,
            "reason": row.reason,
            "details": row.details,
            "opened_at": row.opened_at,
            "delivered_at": row.order.delivered_at,
            "inspection_ends_at": row.order.inspection_ends_at,
        }
        for row in rows.order_by("opened_at")[:100]
    ]


def resolve_dispute(staff: UUID, order_id: UUID, body: dict) -> Order:
    _staff(staff, {"order_id": str(order_id)})
    outcome = body.get("outcome")
    note = str(body.get("note") or "").strip()
    if outcome not in {DisputeStatus.REFUNDED, DisputeStatus.RELEASED} or not 1 <= len(note) <= 500:
        raise ApiProblem(422, "INVALID_FIELDS", "Choose an outcome and explain it.")
    with transaction.atomic():
        dispute = Dispute.objects.select_for_update().filter(order_id=order_id).first()
        if dispute is None:
            raise ApiProblem(404, "DISPUTE_NOT_FOUND", "This dispute is unavailable.")
        if dispute.order.seller_id == staff or dispute.order.buyer_id == staff:
            raise ApiProblem(403, "NOT_AUTHORIZED", "Participants cannot resolve their own order.")
        if dispute.status == outcome:
            return dispute.order
        if dispute.status != DisputeStatus.OPEN:
            raise ApiProblem(409, "DISPUTE_RESOLVED", "This dispute was already resolved.")
        dispute.status = outcome
        dispute.resolved_at = timezone.now()
        dispute.resolved_by = staff
        dispute.resolution_note = note
        dispute.save()
        if outcome == DisputeStatus.REFUNDED:
            Order.objects.filter(pk=order_id).update(
                refund_pending=True, status_reason="dispute_refunded"
            )
    refund_ended_orders(Order.objects.get(pk=order_id))
    release_payouts(Order.objects.get(pk=order_id))
    return Order.objects.get(pk=order_id)


def release_payouts(order: Order | None = None, *, limit: int = 20) -> int:
    """Transfer the seller's share of every eligible order; safe to repeat."""
    now = timezone.now()
    rows = Order.objects.filter(
        checkout_attempt__isnull=False,
        status=OrderStatus.ACCEPTED,
        delivered_at__isnull=False,
        paid_out_at__isnull=True,
        refund_pending=False,
        refunded_at__isnull=True,
    ).exclude(dispute__status__in=[DisputeStatus.OPEN, DisputeStatus.REFUNDED])
    if order is not None:
        rows = rows.filter(pk=order.pk)
    released = 0
    for row in rows[:limit]:
        if row.buyer_accepted_at is None and row.inspection_ends_at > now:
            continue
        share = row.item_cents - rates.commission_cents(row.item_cents)
        reference = payments.transfer(f"payout:{row.pk}", share)
        updated = Order.objects.filter(pk=row.pk, paid_out_at__isnull=True).update(
            payout_ref=reference, paid_out_at=now
        )
        released += updated
    return released
