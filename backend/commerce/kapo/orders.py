"""Single-item purchase requests: quote, submission, seller decision and shipping.

Invariants
- Terms are recomputed on the server from the current listing and price list; a
  submission whose terms differ is refused with the new summary for reconfirmation.
- A buyer key replays the same order; one open request exists per buyer and listing.
- Only the listing owner decides. The single unit is held in Marketplace before the
  acceptance commits; a second acceptance for the same item finds it held and fails.
- The decision commits before any carrier call. A carrier call that times out leaves
  the shipment "unknown"; the next attempt looks for the parcel before creating one.
- Messages are queued in the same transaction as the change they describe and are
  delivered with stable keys, so a redelivery updates or repeats nothing.
"""

import re
import secrets
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from kapo_support.http import ApiProblem

from . import clients, payments, points, rates
from .carriers import CarrierRejected, CarrierUnavailable, ParcelRequest, adapter
from .models import (
    Dispute,
    Handover,
    Notice,
    Order,
    OrderCommand,
    OrderStatus,
    Registration,
    Shipment,
    ShipmentAttempt,
)

SUBMIT_LEASE = timedelta(seconds=60)


# ---------------------------------------------------------------- checkout


def _seller_name(snapshot: dict) -> str:
    return clients.display_names(UUID(snapshot["seller_id"])).get(snapshot["seller_id"], "")


def _availability_problem(snapshot: dict, actor: UUID) -> str | None:
    if snapshot["seller_id"] == str(actor):
        return "OWN_LISTING"
    if not snapshot["purchase_eligible"]:
        return {
            "reserved": "RESERVED",
            "sold": "SOLD",
            "review_pending": "REVIEW_PENDING",
        }.get(snapshot["availability"], "UNAVAILABLE")
    if "shipping" not in snapshot["fulfillment_options"]:
        return "NO_SHIPPING"
    return None


def checkout_options(actor: UUID, listing_id: UUID) -> dict:
    snapshot = clients.listing_snapshot(listing_id)
    card = rates.rate_card()
    services = rates.offered_services(snapshot)
    reason = _availability_problem(snapshot, actor)
    if reason is None and not services:
        reason = "NO_DELIVERY_SERVICE"
    open_order = Order.objects.filter(
        buyer_id=actor, listing_id=listing_id, status=OrderStatus.AWAITING_SELLER
    ).first()
    return {
        "listing": {
            "id": snapshot["listing_id"],
            "revision_id": snapshot["revision_id"],
            "title": snapshot["title"],
            "image_url": snapshot["image_url"],
            "location": snapshot["location"],
            "price_cents": snapshot["price_cents"],
            "availability": snapshot["availability"],
        },
        "seller_name": _seller_name(snapshot),
        "purchase_possible": reason is None,
        "unavailable_reason": reason,
        "services": services if reason is None else [],
        "fee_cents": rates.BUYER_FEE_CENTS,
        "fee_policy_version": rates.FEE_POLICY_VERSION,
        "rate_card": {"version": card.version, "label": card.label, "test": card.test}
        if card
        else None,
        "max_parcel": {"weight_g": card.max_weight_g, "dims_cm": list(card.max_dims_cm)}
        if card
        else None,
        "simulated_carriers": settings.COMMERCE_CARRIER_SIMULATION,
        "open_order": {"id": str(open_order.pk), "number": open_order.number}
        if open_order
        else None,
    }


def _offer(snapshot: dict, carrier: str, service: str) -> dict:
    for offer in rates.offered_services(snapshot):
        if offer["carrier"] == carrier and offer["service"] == service:
            return offer
    raise ApiProblem(
        409,
        "DELIVERY_UNAVAILABLE",
        "This delivery method is not available for this item.",
        field_errors={"delivery": ["unavailable"]},
    )


def quote(actor: UUID, listing_id: UUID, carrier: str, service: str) -> dict:
    snapshot = clients.listing_snapshot(listing_id)
    reason = _availability_problem(snapshot, actor)
    if reason:
        raise ApiProblem(
            409, "LISTING_UNAVAILABLE", "This item is not available.", action={"reason": reason}
        )
    values = rates.terms(snapshot, _offer(snapshot, carrier, service))
    return {**values, "quote_hash": rates.quote_hash(values)}


def delivery_details(offer: dict, delivery: dict, raw_recipient) -> tuple[dict | None, dict, dict]:
    """Resolve the chosen point and clean the recipient; return per-field error codes."""
    carrier, service = offer["carrier"], offer["service"]
    errors = {}
    point = None
    if offer["needs_point"]:
        point_id = str(delivery.get("point_id", ""))
        try:
            point = points.resolve(carrier, service, point_id) if point_id else None
        except points.PointsUnavailable:
            raise ApiProblem(
                503, "POINTS_UNAVAILABLE", "Pickup locations are unavailable.", retryable=True
            ) from None
        if point is None:
            errors["point_id"] = ["required" if not point_id else "unknown_point"]
    recipient, field_errors = rates.clean_recipient(carrier, service, raw_recipient)
    errors.update({name: [code] for name, code in field_errors.items()})
    return point, recipient, errors


def _number() -> str:
    return "KP-" + secrets.token_hex(4).upper()


def create_order(actor: UUID, key: str, body: dict) -> tuple[Order, bool]:
    """Create one purchase request or replay the one this key already created."""
    import hashlib
    import json

    fingerprint = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    previous = OrderCommand.objects.filter(buyer_id=actor, key=key).select_related("order").first()
    if previous is not None:
        if previous.request_hash != fingerprint:
            raise ApiProblem(409, "IDEMPOTENCY_CONFLICT", "This key was used for other input.")
        return previous.order, False
    try:
        listing_id = UUID(str(body.get("listing_id")))
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Choose an item.") from None
    delivery = body.get("delivery") if isinstance(body.get("delivery"), dict) else {}
    carrier, service = delivery.get("carrier"), delivery.get("service")
    if (carrier, service) not in rates.REQUIRED_FIELDS:
        raise ApiProblem(
            422,
            "INVALID_FIELDS",
            "Choose a delivery method.",
            field_errors={"delivery": ["required"]},
        )
    snapshot = clients.listing_snapshot(listing_id)
    reason = _availability_problem(snapshot, actor)
    if reason:
        raise ApiProblem(
            409,
            "LISTING_UNAVAILABLE",
            "This item is no longer available.",
            action={"reason": reason, "availability": snapshot["availability"]},
        )
    offer = _offer(snapshot, carrier, service)
    values = rates.terms(snapshot, offer)
    current_hash = rates.quote_hash(values)
    if body.get("quote_hash") != current_hash:
        raise ApiProblem(
            409,
            "TERMS_CHANGED",
            "The price, delivery cost or availability changed. Review the new summary.",
            action={"quote": {**values, "quote_hash": current_hash}},
        )
    point, recipient, errors = delivery_details(offer, delivery, body.get("recipient"))
    if errors:
        raise ApiProblem(
            422, "INVALID_FIELDS", "Check the highlighted fields.", field_errors=errors
        )
    names = clients.display_names(actor, UUID(snapshot["seller_id"]))
    order = Order(
        number=_number(),
        buyer_id=actor,
        seller_id=UUID(snapshot["seller_id"]),
        listing_id=listing_id,
        revision_id=UUID(snapshot["revision_id"]),
        title=snapshot["title"],
        image_url=snapshot["image_url"],
        item_cents=values["item_cents"],
        shipping_cents=values["shipping_cents"],
        fee_cents=values["fee_cents"],
        total_cents=values["total_cents"],
        commission_bps=rates.COMMISSION_BPS,
        fee_policy_version=values["fee_policy_version"],
        rate_card_version=values["rate_card_version"],
        quote_hash=current_hash,
        carrier=carrier,
        service=service,
        simulated=settings.COMMERCE_CARRIER_SIMULATION,
        point_id=point["id"] if point else "",
        point_name=point["name"] if point else "",
        point_address=points.address(point) if point else "",
        recipient=recipient | ({"point": point} if point else {}),
        buyer_name=names.get(str(actor), ""),
        seller_name=names.get(snapshot["seller_id"], ""),
    )
    try:
        with transaction.atomic():
            order.save(force_insert=True)
            OrderCommand.objects.create(
                buyer_id=actor, key=key, request_hash=fingerprint, order=order
            )
            _queue_request_notices(order)
    except IntegrityError:
        replay = (
            OrderCommand.objects.filter(buyer_id=actor, key=key).select_related("order").first()
        )
        if replay is not None and replay.request_hash == fingerprint:
            return replay.order, False
        existing = Order.objects.filter(
            buyer_id=actor, listing_id=listing_id, status=OrderStatus.AWAITING_SELLER
        ).first()
        if existing is not None:
            raise ApiProblem(
                409,
                "REQUEST_ALREADY_SENT",
                "You already sent a purchase request for this item.",
                action={"order_id": str(existing.pk), "number": existing.number},
            ) from None
        raise
    deliver_notices(order)
    return order, True


# ---------------------------------------------------------------- notices


def _card(order: Order) -> dict:
    point = order.recipient.get("point") or {}
    return {
        "order_id": str(order.pk),
        "number": order.number,
        "status": order.status,
        "status_reason": order.status_reason,
        "listing_id": str(order.listing_id),
        "title": order.title,
        "image_url": order.image_url,
        "buyer_name": order.buyer_name,
        "seller_name": order.seller_name,
        "item_cents": order.item_cents,
        "shipping_cents": order.shipping_cents,
        "fee_cents": order.fee_cents,
        "total_cents": order.total_cents,
        "currency": order.currency,
        "carrier": order.carrier,
        "service": order.service,
        "point_name": order.point_name,
        "point_city": point.get("city", "") if point else "",
        "simulated": order.simulated,
        "decided_at": order.decided_at.isoformat() if order.decided_at else None,
        "created_at": order.created_at.isoformat(),
    }


def _notice(order: Order, slot: str, kind: str, audience: str, revision: int) -> None:
    payload = {
        "dedup_key": f"order:{order.pk}:{slot}",
        "listing_id": str(order.listing_id),
        "listing_title": order.title,
        "buyer_id": str(order.buyer_id),
        "seller_id": str(order.seller_id),
        "buyer_name": order.buyer_name,
        "seller_name": order.seller_name,
        "kind": kind,
        "audience": audience,
        "card": _card(order),
        "card_revision": revision,
    }
    Notice.objects.get_or_create(
        key=f"order:{order.pk}:{slot}:{revision}", defaults={"order": order, "payload": payload}
    )


def _queue_request_notices(order: Order) -> None:
    _notice(order, "request", "order_request", "seller", order.version)
    _notice(order, "sent", "order_sent", "buyer", order.version)


def _queue_decision_notices(order: Order) -> None:
    _notice(order, "request", "order_request", "seller", order.version)
    _notice(order, "sent", "order_sent", "buyer", order.version)
    _notice(order, "outcome", "order_outcome", "buyer", order.version)


def deliver_notices(order: Order | None = None, *, limit: int = 50) -> int:
    rows = Notice.objects.filter(delivered_at__isnull=True, available_at__lte=timezone.now())
    if order is not None:
        rows = rows.filter(order=order)
    sent = 0
    for notice in rows.order_by("available_at", "key")[:limit]:
        if clients.post_system_message(notice.payload):
            Notice.objects.filter(pk=notice.pk).update(delivered_at=timezone.now())
            sent += 1
        else:
            delay = min(2 ** min(notice.attempts, 8), 300)
            Notice.objects.filter(pk=notice.pk).update(
                attempts=notice.attempts + 1,
                available_at=timezone.now() + timedelta(seconds=delay),
            )
    return sent


# ---------------------------------------------------------------- decision


def _participant(order_id: UUID, actor: UUID) -> Order:
    order = Order.objects.filter(pk=order_id).first()
    if order is None or actor not in {order.buyer_id, order.seller_id}:
        raise ApiProblem(404, "ORDER_NOT_FOUND", "This order is unavailable.")
    return order


def _seller_order(order_id: UUID, actor: UUID) -> Order:
    order = _participant(order_id, actor)
    if order.seller_id != actor:
        raise ApiProblem(403, "NOT_SELLER", "Only the seller of this item can do this.")
    return order


def _mark_unavailable(order_id: UUID, reason: str) -> Order:
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status == OrderStatus.AWAITING_SELLER:
            order.status = OrderStatus.UNAVAILABLE
            order.status_reason = reason
            order.decided_at = timezone.now()
            order.version += 1
            order.save(update_fields=["status", "status_reason", "decided_at", "version"])
            _queue_decision_notices(order)
    deliver_notices(order)
    return order


def _release_hold(order: Order) -> bool:
    try:
        status, _ = clients.marketplace(
            "POST",
            f"/internal/v1/commerce/listings/{order.listing_id}/reservations/{order.pk}/release",
            {},
        )
    except clients.Unavailable:
        return False  # The hold stays until a retry; it never makes the item sell twice.
    return status in {200, 404}


def decide(actor: UUID, order_id: UUID, body: dict) -> Order:
    order = _seller_order(order_id, actor)
    decision = body.get("decision")
    if decision not in {"accept", "decline"}:
        raise ApiProblem(422, "INVALID_FIELDS", "Choose accept or decline.")
    target = OrderStatus.ACCEPTED if decision == "accept" else OrderStatus.DECLINED
    if order.status == target:
        return order  # A repeated click returns the recorded decision.
    if order.status != OrderStatus.AWAITING_SELLER:
        raise ApiProblem(
            409,
            "ALREADY_DECIDED",
            "This request was already answered.",
            action={"status": order.status},
        )
    if decision == "decline":
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.status == OrderStatus.AWAITING_SELLER:
                locked.status = OrderStatus.DECLINED
                locked.decided_at = timezone.now()
                locked.version += 1
                # A paid order holds its unit from payment on; both go back.
                paid = locked.checkout_attempt_id is not None
                locked.hold_release_pending = locked.refund_pending = paid
                locked.save(
                    update_fields=[
                        "status",
                        "decided_at",
                        "version",
                        "hold_release_pending",
                        "refund_pending",
                    ]
                )
                _queue_decision_notices(locked)
            elif locked.status != OrderStatus.DECLINED:
                raise ApiProblem(409, "ALREADY_DECIDED", "This request was already answered.")
        release_cancelled_holds(locked)
        refund_ended_orders(locked)
        deliver_notices(locked)
        return locked

    # Packeta parcels are created by the seller in Packeta, which asks for the size itself.
    seller_made = order.carrier == "packeta"
    parcel, errors = ({}, {}) if seller_made else rates.parcel_errors(body.get("parcel"))
    sender = {}
    if order.carrier == "gls":
        raw = body.get("sender") if isinstance(body.get("sender"), dict) else {}
        sender_fields = {
            "first_name": raw.get("name", ""),
            "last_name": "-",
            "phone": raw.get("phone", ""),
            "street": raw.get("street", ""),
            "house_number": raw.get("house_number", ""),
            "city": raw.get("city", ""),
            "postal_code": raw.get("postal_code", ""),
        }
        cleaned, sender_errors = rates.clean_recipient("gls", "address", sender_fields)
        errors.update(
            {f"sender.{'name' if k == 'first_name' else k}": v for k, v in sender_errors.items()}
        )
        sender = {k: v for k, v in cleaned.items() if k not in {"first_name", "last_name"}}
        sender["name"] = cleaned["first_name"]
    if errors:
        raise ApiProblem(
            422,
            "INVALID_FIELDS",
            "Check the parcel details.",
            field_errors={name: [code] for name, code in errors.items()},
        )
    try:
        status, reply = clients.marketplace(
            "POST",
            f"/internal/v1/commerce/listings/{order.listing_id}/reservations",
            {
                "hold_id": str(order.pk),
                "revision_id": str(order.revision_id),
                "price_cents": order.item_cents,
                "buyer_id": str(order.buyer_id),
            },
        )
    except clients.Unavailable:
        raise ApiProblem(
            503,
            "MARKETPLACE_UNAVAILABLE",
            "The item could not be reserved. Try again.",
            retryable=True,
        ) from None
    if status == 409:
        code = reply.get("code", "LISTING_UNAVAILABLE")
        reason = "terms_changed" if code == "TERMS_CHANGED" else "item_unavailable"
        _mark_unavailable(order.pk, reason)
        raise ApiProblem(
            409,
            "ITEM_NOT_AVAILABLE",
            "The item is no longer available for this request.",
            action={"reason": reason},
        )
    if status != 200:
        raise ApiProblem(503, "MARKETPLACE_UNAVAILABLE", "Try again.", retryable=True)
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if locked.status == OrderStatus.AWAITING_SELLER:
            locked.status = OrderStatus.ACCEPTED
            locked.decided_at = timezone.now()
            locked.version += 1
            locked.save(update_fields=["status", "decided_at", "version"])
            Shipment.objects.create(
                order=locked,
                carrier=locked.carrier,
                service=locked.service,
                simulated=locked.simulated,
                operation_key=locked.number,
                sender=sender,
                **parcel,
            )
            _queue_decision_notices(locked)
            others = (
                Order.objects.select_for_update()
                .filter(listing_id=locked.listing_id, status=OrderStatus.AWAITING_SELLER)
                .exclude(pk=locked.pk)
            )
            superseded = list(others)
        elif locked.status == OrderStatus.ACCEPTED:
            superseded = []
        else:
            superseded = None
    if superseded is None:
        _release_hold(locked)
        raise ApiProblem(409, "ALREADY_DECIDED", "This request was already answered.")
    for other in superseded:
        _mark_unavailable(other.pk, "sold_to_another_buyer")
    deliver_notices(locked)
    register_shipment(locked.pk)
    return Order.objects.get(pk=locked.pk)


# ---------------------------------------------------------------- shipment


def _parcel_request(shipment: Shipment) -> ParcelRequest:
    order = shipment.order
    recipient = dict(order.recipient)
    point = recipient.get("point") or {}
    if point:
        recipient["point_address"] = {
            "street": point.get("street", ""),
            "city": point.get("city", ""),
            "zip": point.get("zip", ""),
        }
    return ParcelRequest(
        reference=shipment.operation_key,
        service=shipment.service,
        weight_g=shipment.weight_g,
        length_cm=shipment.length_cm,
        width_cm=shipment.width_cm,
        height_cm=shipment.height_cm,
        value_cents=order.item_cents,
        recipient=recipient,
        point_id=order.point_id,
        sender=shipment.sender,
        content=order.title,
    )


def _attempt(shipment: Shipment, action: str, outcome: str, detail: str = "") -> None:
    ShipmentAttempt.objects.create(
        shipment=shipment,
        number=shipment.history.count() + 1,
        action=action,
        outcome=outcome,
        detail=detail[:300],
    )


def _store(shipment_id, registered) -> None:
    Shipment.objects.filter(pk=shipment_id).update(
        registration=Registration.REGISTERED,
        carrier_shipment_id=registered.carrier_shipment_id,
        tracking_number=registered.tracking_number,
        drop_off_code=registered.drop_off_code,
        label_pdf=registered.label_pdf,
        registered_at=timezone.now(),
        last_error=registered.detail,
        handover=Handover.AWAITING,
        lease_until=None,
        updated_at=timezone.now(),
    )


def register_shipment(order_id: UUID) -> Shipment | None:
    """Register the parcel once; after an unknown outcome, look for it first."""
    now = timezone.now()
    with transaction.atomic():
        shipment = Shipment.objects.select_for_update().filter(pk=order_id).first()
        if (
            shipment is None
            or shipment.carrier == "packeta"  # Created by the seller in Packeta.
            or shipment.registration in {Registration.REGISTERED, Registration.CANCELLED}
        ):
            return shipment
        if (
            shipment.registration == Registration.SUBMITTING
            and shipment.lease_until
            and shipment.lease_until > now
        ):
            return shipment  # Another request is talking to the carrier right now.
        check_first = shipment.registration in {Registration.UNKNOWN, Registration.SUBMITTING}
        shipment.registration = Registration.SUBMITTING
        shipment.attempts += 1
        shipment.lease_until = now + SUBMIT_LEASE
        shipment.updated_at = now
        shipment.save(update_fields=["registration", "attempts", "lease_until", "updated_at"])
    carrier = adapter(shipment.carrier, simulated=shipment.simulated)
    request = _parcel_request(shipment)
    if check_first:
        try:
            found = carrier.lookup(request)
        except (CarrierUnavailable, CarrierRejected) as error:
            _attempt(shipment, "lookup", "unknown", str(error))
            Shipment.objects.filter(pk=shipment.pk).update(
                registration=Registration.UNKNOWN, lease_until=None, last_error=str(error)[:300]
            )
            return Shipment.objects.get(pk=shipment.pk)
        if found is not None:
            _attempt(shipment, "lookup", "registered", found.carrier_shipment_id)
            _store(shipment.pk, found)
            return Shipment.objects.get(pk=shipment.pk)
        _attempt(shipment, "lookup", "not_found")
    try:
        registered = carrier.create(request)
    except CarrierRejected as error:
        _attempt(shipment, "create", "failed", str(error))
        Shipment.objects.filter(pk=shipment.pk).update(
            registration=Registration.FAILED, lease_until=None, last_error=str(error)[:300]
        )
    except CarrierUnavailable as error:
        _attempt(shipment, "create", "unknown", str(error))
        Shipment.objects.filter(pk=shipment.pk).update(
            registration=Registration.UNKNOWN, lease_until=None, last_error=str(error)[:300]
        )
    else:
        _attempt(shipment, "create", "registered", registered.carrier_shipment_id)
        _store(shipment.pk, registered)
    return Shipment.objects.get(pk=shipment.pk)


PACKETA_NUMBER = re.compile(r"Z\d{8,12}")  # Packeta's tracking number: "Z" and digits.


def _confirm_packeta(order: Order, body: dict) -> None:
    """Record the parcel the seller created in Packeta; KAPO has no carrier callback."""
    number = re.sub(r"\s+", "", str(body.get("tracking_number") or "")).upper()
    if not PACKETA_NUMBER.fullmatch(number):
        raise ApiProblem(
            422,
            "INVALID_FIELDS",
            "Enter the Packeta shipment number.",
            field_errors={"tracking_number": ["invalid_tracking_number" if number else "required"]},
        )
    with transaction.atomic():
        shipment = Shipment.objects.select_for_update().get(pk=order.pk)
        if shipment.tracking_number == number:
            return  # A repeated confirmation changes nothing.
        if shipment.handover not in CANCELLABLE_HANDOVER:
            raise ApiProblem(
                409, "ALREADY_HANDED_OVER", "The parcel was already handed to the carrier."
            )
        now = timezone.now()
        shipment.registration = Registration.REGISTERED
        shipment.carrier_shipment_id = shipment.tracking_number = number
        shipment.registered_at = now
        shipment.handover = Handover.AWAITING
        shipment.last_error = ""
        shipment.updated_at = now
        shipment.save()
        _attempt(shipment, "confirm", "registered", number)


def retry_shipment(actor: UUID, order_id: UUID, body: dict | None = None) -> Order:
    order = _seller_order(order_id, actor)
    shipment = Shipment.objects.filter(pk=order.pk).first()
    if order.status != OrderStatus.ACCEPTED or shipment is None:
        raise ApiProblem(409, "NO_SHIPMENT", "This order has no shipment to register.")
    if shipment.carrier == "packeta":
        _confirm_packeta(order, body or {})
        return order
    if shipment.registration == Registration.FAILED:
        # The carrier refused the same data; a new attempt starts clean.
        Shipment.objects.filter(pk=order.pk).update(registration=Registration.NOT_STARTED)
    register_shipment(order.pk)
    return order


def label(actor: UUID, order_id: UUID) -> bytes:
    order = _seller_order(order_id, actor)
    shipment = Shipment.objects.filter(pk=order.pk).first()
    if (
        shipment is None
        or shipment.registration != Registration.REGISTERED
        or shipment.carrier == "packeta"  # The Packeta app handles the label.
    ):
        raise ApiProblem(409, "LABEL_NOT_READY", "The carrier has not returned a label yet.")
    if shipment.label_pdf:
        return bytes(shipment.label_pdf)
    try:
        pdf = adapter(shipment.carrier, simulated=shipment.simulated).label(
            shipment.carrier_shipment_id
        )
    except (CarrierUnavailable, CarrierRejected):
        raise ApiProblem(
            503, "LABEL_UNAVAILABLE", "The carrier did not return the label.", retryable=True
        ) from None
    Shipment.objects.filter(pk=order.pk).update(label_pdf=pdf)
    return pdf


CANCELLABLE_HANDOVER = {Handover.NOT_READY, Handover.AWAITING}


def cancel_order(actor: UUID, order_id: UUID) -> Order:
    """Withdraw an accepted order before handover: the parcel is cancelled at the carrier,
    the item returns to sale and the buyer is told. Repeating it returns the same result."""
    order = _seller_order(order_id, actor)
    if order.status == OrderStatus.CANCELLED:
        return order
    if order.status != OrderStatus.ACCEPTED:
        raise ApiProblem(409, "NOT_CANCELLABLE", "Only an accepted order can be cancelled.")
    shipment = Shipment.objects.filter(pk=order.pk).first()
    now = timezone.now()
    if shipment is not None:
        if shipment.handover not in CANCELLABLE_HANDOVER:
            raise ApiProblem(
                409, "ALREADY_HANDED_OVER", "The parcel was already handed to the carrier."
            )
        if (
            shipment.registration == Registration.SUBMITTING
            and shipment.lease_until
            and shipment.lease_until > now
        ):
            raise ApiProblem(
                409, "CARRIER_BUSY", "The carrier is still answering. Try again.", retryable=True
            )
        carrier = adapter(shipment.carrier, simulated=shipment.simulated)
        # A Packeta parcel lives in the seller's own Packeta account; they cancel it there.
        seller_made = shipment.carrier == "packeta"
        parcel_id = "" if seller_made else shipment.carrier_shipment_id
        if (
            not seller_made
            and not parcel_id
            and shipment.registration
            in {
                Registration.UNKNOWN,
                Registration.SUBMITTING,
            }
        ):
            # A lost answer may still have created a parcel; find it so it can be withdrawn.
            try:
                found = carrier.lookup(_parcel_request(shipment))
            except (CarrierUnavailable, CarrierRejected):
                raise ApiProblem(
                    503, "CARRIER_UNAVAILABLE", "The carrier did not answer.", retryable=True
                ) from None
            parcel_id = found.carrier_shipment_id if found else ""
        if parcel_id:
            try:
                carrier.cancel(parcel_id)
            except CarrierRejected as error:
                _attempt(shipment, "cancel", "failed", str(error))
                raise ApiProblem(
                    409,
                    "CARRIER_REFUSED_CANCEL",
                    "The carrier no longer allows cancelling this parcel.",
                ) from None
            except CarrierUnavailable as error:
                _attempt(shipment, "cancel", "unknown", str(error))
                raise ApiProblem(
                    503, "CARRIER_UNAVAILABLE", "The carrier did not answer.", retryable=True
                ) from None
            _attempt(shipment, "cancel", "cancelled", parcel_id)
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if locked.status == OrderStatus.ACCEPTED:
            locked.status = OrderStatus.CANCELLED
            locked.status_reason = "seller_cancelled"
            locked.hold_release_pending = True
            locked.refund_pending = locked.checkout_attempt_id is not None
            locked.version += 1
            locked.save(
                update_fields=[
                    "status",
                    "status_reason",
                    "hold_release_pending",
                    "refund_pending",
                    "version",
                ]
            )
            Shipment.objects.filter(pk=locked.pk).update(
                registration=Registration.CANCELLED,
                lease_until=None,
                label_pdf=None,
                updated_at=timezone.now(),
            )
            # The acceptance message stays in the history; the cancellation is a new one.
            _notice(locked, "request", "order_request", "seller", locked.version)
            _notice(locked, "sent", "order_sent", "buyer", locked.version)
            _notice(locked, "cancelled", "order_outcome", "buyer", locked.version)
    release_cancelled_holds(locked)
    refund_ended_orders(locked)
    deliver_notices(locked)
    return Order.objects.get(pk=locked.pk)


def release_cancelled_holds(order: Order | None = None, *, limit: int = 20) -> int:
    rows = Order.objects.filter(
        status__in=[OrderStatus.CANCELLED, OrderStatus.DECLINED], hold_release_pending=True
    )
    if order is not None:
        rows = rows.filter(pk=order.pk)
    released = 0
    for row in rows[:limit]:
        if _release_hold(row):
            Order.objects.filter(pk=row.pk).update(hold_release_pending=False)
            released += 1
    return released


def refund_ended_orders(order: Order | None = None, *, limit: int = 20) -> int:
    """Return the full paid amount of orders that ended before delivery; safe to repeat."""
    rows = Order.objects.filter(refund_pending=True).select_related("checkout_attempt")
    if order is not None:
        rows = rows.filter(pk=order.pk)
    refunded = 0
    for row in rows[:limit]:
        try:
            payments.refund(row.checkout_attempt.payment_ref, f"order:{row.pk}", row.total_cents)
        except payments.PaymentDeclined:
            continue  # Stays pending and visible to operations.
        Order.objects.filter(pk=row.pk).update(refund_pending=False, refunded_at=timezone.now())
        refunded += 1
    return refunded


def report_handover(actor: UUID, order_id: UUID) -> Order:
    order = _seller_order(order_id, actor)
    with transaction.atomic():
        shipment = Shipment.objects.select_for_update().filter(pk=order.pk).first()
        if shipment is None or shipment.registration != Registration.REGISTERED:
            raise ApiProblem(409, "NOT_REGISTERED", "Register the shipment first.")
        if shipment.handover == Handover.AWAITING:
            shipment.handover = Handover.SELLER_REPORTED
            shipment.handover_reported_at = timezone.now()
            shipment.save(update_fields=["handover", "handover_reported_at"])
    return order


def refresh_tracking(actor: UUID, order_id: UUID) -> Order:
    order = _participant(order_id, actor)
    shipment = Shipment.objects.filter(pk=order.pk).first()
    if shipment is None or shipment.registration != Registration.REGISTERED:
        raise ApiProblem(409, "NOT_REGISTERED", "The shipment is not registered yet.")
    if shipment.simulated:
        if shipment.handover == Handover.SELLER_REPORTED:
            Shipment.objects.filter(pk=order.pk).update(
                handover=Handover.CARRIER_CONFIRMED,
                carrier_status="Simulated: the test carrier recorded the parcel",
                carrier_status_code="sim-1",
                carrier_confirmed_at=timezone.now(),
            )
        return order
    if shipment.carrier == "packeta":
        # Seller-made Packeta parcels are tracked on Packeta's public page only.
        raise ApiProblem(409, "TRACK_IN_PACKETA", "Track this parcel on the Packeta website.")
    if not track_shipment(shipment):
        raise ApiProblem(503, "TRACKING_UNAVAILABLE", "The carrier did not answer.", retryable=True)
    return order


def track_shipment(shipment: Shipment) -> bool:
    """Read the carrier status once; the worker calls this for parcels not yet confirmed."""
    now = timezone.now()
    Shipment.objects.filter(pk=shipment.pk).update(last_tracked_at=now)
    try:
        status = adapter(shipment.carrier, simulated=False).track(
            shipment.carrier_shipment_id, shipment.tracking_number
        )
    except (CarrierUnavailable, CarrierRejected):
        return False
    update = {"carrier_status": status.text[:200], "carrier_status_code": status.code[:20]}
    if status.handed_over and shipment.handover != Handover.CARRIER_CONFIRMED:
        update |= {"handover": Handover.CARRIER_CONFIRMED, "carrier_confirmed_at": now}
    Shipment.objects.filter(pk=shipment.pk).update(**update)
    return True


# ---------------------------------------------------------------- views


INSTRUCTIONS = {
    "packeta": "packeta_app",
    "gls": "gls_courier_pickup",
}


def _protection(order: Order) -> dict | None:
    if order.checkout_attempt_id is None:
        return None
    dispute = Dispute.objects.filter(order=order).first()
    return {
        "delivered_at": order.delivered_at,
        "inspection_ends_at": order.inspection_ends_at,
        "buyer_accepted_at": order.buyer_accepted_at,
        "paid_out_at": order.paid_out_at,
        "dispute": {
            "reason": dispute.reason,
            "details": dispute.details,
            "status": dispute.status,
            "opened_at": dispute.opened_at,
            "resolved_at": dispute.resolved_at,
            "resolution_note": dispute.resolution_note,
        }
        if dispute
        else None,
    }


def _review_state(order: Order) -> dict:
    from . import reviews

    review = reviews.Review.objects.filter(order=order).first()
    return {
        "completed": reviews.is_completed(order),
        "review": reviews.serialize(review) if review else None,
    }


def serialize(order: Order, actor: UUID) -> dict:
    role = "buyer" if actor == order.buyer_id else "seller"
    point = order.recipient.get("point") or {}
    data = {
        "id": str(order.pk),
        "number": order.number,
        "role": role,
        "status": order.status,
        "status_reason": order.status_reason,
        "version": order.version,
        "created_at": order.created_at,
        "decided_at": order.decided_at,
        "listing": {
            "id": str(order.listing_id),
            "title": order.title,
            "image_url": order.image_url,
        },
        "buyer_name": order.buyer_name,
        "seller_name": order.seller_name,
        "item_cents": order.item_cents,
        "shipping_cents": order.shipping_cents,
        "fee_cents": order.fee_cents,
        "total_cents": order.total_cents,
        "currency": order.currency,
        "fee_policy_version": order.fee_policy_version,
        "simulated": order.simulated,
        # Paid through checkout (fake provider only for now); refunded when it ends early.
        "payment": {
            "paid": order.checkout_attempt_id is not None,
            "refund_pending": order.refund_pending,
            "refunded_at": order.refunded_at,
        },
        "protection": _protection(order),
        "received_at": order.delivered_at,
        **_review_state(order),
        "delivery": {
            "carrier": order.carrier,
            "service": order.service,
            "point_id": order.point_id,
            "point_name": order.point_name,
            "point_address": order.point_address,
        },
    }
    recipient = {k: v for k, v in order.recipient.items() if k != "point"}
    if role == "buyer":
        data["recipient"] = recipient
    else:
        commission = rates.commission_cents(order.item_cents)
        data["seller_amounts"] = {
            "commission_cents": commission,
            "net_cents": order.item_cents - commission,
        }
        # Before acceptance the seller sees the buyer's handle only. After it, the name
        # and town to pack for; the carrier label carries the full address.
        if order.status == OrderStatus.ACCEPTED and order.carrier == "packeta":
            # No KAPO label: the seller types the recipient into the Packeta app.
            data["recipient"] = recipient
        elif order.status == OrderStatus.ACCEPTED:
            data["recipient"] = {
                "first_name": recipient.get("first_name", ""),
                "last_name": recipient.get("last_name", ""),
                "city": recipient.get("city") or point.get("city", ""),
            }
        if order.service == "address" and order.status != OrderStatus.ACCEPTED:
            data["delivery"]["point_address"] = ""
    shipment = Shipment.objects.filter(pk=order.pk).first()
    if shipment is not None:
        registered = shipment.registration == Registration.REGISTERED
        view = {
            "registration": shipment.registration,
            "handover": shipment.handover,
            "tracking_number": shipment.tracking_number if registered else "",
            "carrier_status": shipment.carrier_status,
            "carrier_confirmed_at": shipment.carrier_confirmed_at,
            "registered_at": shipment.registered_at,
            "simulated": shipment.simulated,
        }
        if role == "seller":
            view |= {
                "drop_off_code": shipment.drop_off_code if registered else "",
                "label_available": registered and shipment.carrier != "packeta",
                "instructions": INSTRUCTIONS[shipment.carrier],
                "parcel": {
                    "weight_g": shipment.weight_g,
                    "length_cm": shipment.length_cm,
                    "width_cm": shipment.width_cm,
                    "height_cm": shipment.height_cm,
                },
                "sender": shipment.sender,
                "attempts": shipment.attempts,
                "last_error": shipment.last_error,
                "handover_reported_at": shipment.handover_reported_at,
                "history": [
                    {
                        "number": row.number,
                        "action": row.action,
                        "outcome": row.outcome,
                        "at": row.at,
                    }
                    for row in shipment.history.order_by("number")
                ],
            }
        data["shipment"] = view
    return data


def list_orders(actor: UUID, role: str) -> list[Order]:
    rows = (
        Order.objects.filter(buyer_id=actor)
        if role == "buyer"
        else Order.objects.filter(seller_id=actor)
    )
    return list(rows.order_by("-created_at")[:100])
