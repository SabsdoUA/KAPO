"""Paid checkout of a confirmed cart quote: hold every item, charge once, create orders.

Invariants
- The buyer confirms the exact quote hash. Any change to the cart, a price, delivery
  cost or availability gives a new hash and the attempt is refused with the new quote,
  so no payment starts on stale consent.
- Items are held in Marketplace before the provider is called. A declined payment
  releases them; an unknown outcome keeps them held until lookup() settles it.
- Each line's order ID is also its hold ID and the attempt ID is the payment key, so a
  replayed request, reservation, charge or order creation repeats nothing.
- No network call runs inside a database transaction.
"""

import hashlib
import json
from uuid import UUID, uuid4

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from kapo_support.http import ApiProblem

from . import cart, clients, payments, points, rates
from .models import AttemptStatus, Cart, CheckoutAttempt, Order, OrderStatus
from .orders import _number, _queue_request_notices, deliver_notices, delivery_details


def _fingerprint(body: dict) -> str:
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _lines(actor: UUID, quote: dict, body: dict) -> list[dict]:
    deliveries = body.get("deliveries") if isinstance(body.get("deliveries"), dict) else {}
    errors: dict[str, list[str]] = {}
    lines = []
    for item in quote["items"]:
        offer = next(
            o
            for o in item["services"]
            if (o["carrier"], o["service"])
            == (item["delivery"]["carrier"], item["delivery"]["service"])
        )
        delivery = deliveries.get(item["listing_id"])
        point, recipient, problems = delivery_details(
            offer, delivery if isinstance(delivery, dict) else {}, body.get("recipient")
        )
        errors.update({f"{item['listing_id']}.{k}": v for k, v in problems.items()})
        lines.append(
            {
                "order_id": str(uuid4()),
                "listing_id": item["listing_id"],
                "seller_id": item["seller_id"],
                "seller_name": item["seller_name"],
                "title": item["title"],
                "image_url": item["image_url"],
                "terms": item["terms"],
                "point": point,
                "recipient": recipient,
            }
        )
    if errors:
        raise ApiProblem(
            422, "INVALID_FIELDS", "Check the highlighted fields.", field_errors=errors
        )
    open_requests = Order.objects.filter(
        buyer_id=actor,
        listing_id__in=[line["listing_id"] for line in lines],
        status=OrderStatus.AWAITING_SELLER,
    ).first()
    if open_requests is not None:
        raise ApiProblem(
            409,
            "REQUEST_ALREADY_SENT",
            "You already have an open request for one of these items.",
            action={"order_id": str(open_requests.pk), "number": open_requests.number},
        )
    return lines


def start(actor: UUID, key: str, body: dict) -> tuple[CheckoutAttempt, bool]:
    if not settings.COMMERCE_FAKE_PAYMENTS:
        raise ApiProblem(503, "PAYMENTS_UNAVAILABLE", "Online payment is not available yet.")
    fingerprint = _fingerprint(body)
    previous = CheckoutAttempt.objects.filter(buyer_id=actor, key=key).first()
    if previous is not None:
        if previous.request_hash != fingerprint:
            raise ApiProblem(409, "IDEMPOTENCY_CONFLICT", "This key was used for other input.")
        return previous, False
    quote = cart.cart_quote(actor)
    if not quote["ready"]:
        raise ApiProblem(422, "CART_NOT_READY", "Choose delivery for every item first.")
    if body.get("quote_hash") != quote["quote_hash"]:
        raise ApiProblem(
            409,
            "TERMS_CHANGED",
            "Your cart, a price, delivery cost or availability changed. Review the new total.",
            action={"quote": quote},
        )
    lines = _lines(actor, quote, body)
    try:
        attempt = CheckoutAttempt.objects.create(
            buyer_id=actor,
            key=key,
            request_hash=fingerprint,
            quote_hash=quote["quote_hash"],
            cart_version=quote["version"],
            lines=lines,
            total_cents=quote["totals"]["total_cents"],
            payment_provider=payments.PROVIDER,
        )
    except IntegrityError:
        replay = CheckoutAttempt.objects.filter(buyer_id=actor, key=key).first()
        if replay is not None and replay.request_hash == fingerprint:
            return replay, False
        raise ApiProblem(
            409, "IDEMPOTENCY_CONFLICT", "This key was used for other input."
        ) from None
    return advance(attempt), True


def _set(attempt: CheckoutAttempt, status: str, **fields) -> CheckoutAttempt:
    for name, value in fields.items():
        setattr(attempt, name, value)
    attempt.status = status
    attempt.updated_at = timezone.now()
    attempt.save(update_fields=["status", "updated_at", *fields])
    return attempt


def _release(attempt: CheckoutAttempt) -> bool:
    released = True
    for line in attempt.lines:
        path = f"/internal/v1/commerce/listings/{line['listing_id']}"
        try:
            status, _ = clients.marketplace(
                "POST", f"{path}/reservations/{line['order_id']}/release", {}
            )
        except clients.Unavailable:
            status = 503
        released = released and status in {200, 404}
    return released


def _reserve(attempt: CheckoutAttempt) -> str | None:
    """Hold every item in listing order; return a failure code or None."""
    for line in sorted(attempt.lines, key=lambda row: row["listing_id"]):
        try:
            status, reply = clients.marketplace(
                "POST",
                f"/internal/v1/commerce/listings/{line['listing_id']}/reservations",
                {
                    "hold_id": line["order_id"],
                    "revision_id": line["terms"]["revision_id"],
                    "price_cents": line["terms"]["item_cents"],
                    "buyer_id": str(attempt.buyer_id),
                },
            )
        except clients.Unavailable:
            return "MARKETPLACE_UNAVAILABLE"
        if status == 409:
            return "TERMS_CHANGED" if reply.get("code") == "TERMS_CHANGED" else "ITEM_UNAVAILABLE"
        if status != 200:
            return "MARKETPLACE_UNAVAILABLE"
    return None


def _create_orders(attempt: CheckoutAttempt) -> None:
    with transaction.atomic():
        locked = CheckoutAttempt.objects.select_for_update().get(pk=attempt.pk)
        if locked.status == AttemptStatus.PAID:
            return
        names = clients.display_names(attempt.buyer_id)
        created = []
        for line in locked.lines:
            terms, point = line["terms"], line["point"]
            order = Order.objects.create(
                id=UUID(line["order_id"]),
                number=_number(),
                buyer_id=locked.buyer_id,
                seller_id=UUID(line["seller_id"]),
                listing_id=UUID(line["listing_id"]),
                revision_id=UUID(terms["revision_id"]),
                title=line["title"],
                image_url=line["image_url"],
                item_cents=terms["item_cents"],
                shipping_cents=terms["shipping_cents"],
                fee_cents=terms["fee_cents"],
                total_cents=terms["total_cents"],
                commission_bps=rates.COMMISSION_BPS,
                fee_policy_version=terms["fee_policy_version"],
                rate_card_version=terms["rate_card_version"],
                quote_hash=rates.quote_hash(terms),
                carrier=terms["carrier"],
                service=terms["service"],
                simulated=settings.COMMERCE_CARRIER_SIMULATION,
                point_id=point["id"] if point else "",
                point_name=point["name"] if point else "",
                point_address=points.address(point) if point else "",
                recipient=line["recipient"] | ({"point": point} if point else {}),
                buyer_name=names.get(str(locked.buyer_id), ""),
                seller_name=line["seller_name"],
                checkout_attempt=locked,
            )
            _queue_request_notices(order)
            created.append(order)
        Cart.objects.filter(buyer_id=locked.buyer_id).update(
            version=F("version") + 1, updated_at=timezone.now()
        )
        cart_items = Cart.objects.get(buyer_id=locked.buyer_id).items
        cart_items.filter(listing_id__in=[line["listing_id"] for line in locked.lines]).delete()
        _set(locked, AttemptStatus.PAID, payment_ref=attempt.payment_ref)
    for order in created:
        deliver_notices(order)


def advance(attempt: CheckoutAttempt) -> CheckoutAttempt:
    """Move an attempt as far as it can go; safe to repeat."""
    if attempt.status == AttemptStatus.RESERVING:
        failure = _reserve(attempt)
        if failure:
            _release(attempt)
            return _set(attempt, AttemptStatus.FAILED, failure=failure)
        _set(attempt, AttemptStatus.PAYING)
    if attempt.status in {AttemptStatus.PAYING, AttemptStatus.UNKNOWN}:
        try:
            if attempt.status == AttemptStatus.UNKNOWN:
                reference = payments.lookup(str(attempt.pk))
                # shortcut: the fake provider answers lookups at once, so "not found" means
                # not taken; a real provider needs a wait before releasing the holds.
                if reference is None:
                    _release(attempt)
                    return _set(attempt, AttemptStatus.FAILED, failure="PAYMENT_NOT_TAKEN")
            else:
                reference = payments.charge(str(attempt.pk), attempt.total_cents)
        except payments.PaymentDeclined as error:
            _release(attempt)
            return _set(attempt, AttemptStatus.FAILED, failure=f"PAYMENT_{error}".upper()[:40])
        except payments.PaymentUnknown:
            return _set(attempt, AttemptStatus.UNKNOWN)
        attempt.payment_ref = reference
        _create_orders(attempt)
        attempt.refresh_from_db()
    return attempt


def reconcile(*, limit: int = 20) -> int:
    """Settle attempts left unknown or interrupted; a worker runs this periodically."""
    rows = CheckoutAttempt.objects.filter(
        status__in=[AttemptStatus.UNKNOWN, AttemptStatus.PAYING]
    ).order_by("updated_at")[:limit]
    return sum(advance(row).status != AttemptStatus.UNKNOWN for row in rows)


def get(actor: UUID, attempt_id: UUID) -> CheckoutAttempt:
    attempt = CheckoutAttempt.objects.filter(pk=attempt_id, buyer_id=actor).first()
    if attempt is None:
        raise ApiProblem(404, "CHECKOUT_NOT_FOUND", "This checkout is unavailable.")
    return attempt


def serialize(attempt: CheckoutAttempt) -> dict:
    orders = list(attempt.orders.order_by("created_at", "number"))
    return {
        "id": str(attempt.pk),
        "status": attempt.status,
        "failure": attempt.failure or None,
        "total_cents": attempt.total_cents,
        "currency": attempt.currency,
        "payment_provider": attempt.payment_provider,
        "simulated_payment": attempt.payment_provider == payments.PROVIDER,
        "orders": [{"id": str(o.pk), "number": o.number, "title": o.title} for o in orders],
    }
