"""Buyer reviews of completed orders and the seller reputation built from them.

Invariants
- A completed order was accepted, received by the buyer and never refunded; a paid one
  also finished its inspection without an open or refunded dispute. Declined,
  unavailable, cancelled and refunded (returned) orders never count. Each order is
  counted once, whenever it was placed.
- Only the buyer of a completed order may review it, once; the order is unique on the
  review, so retried or concurrent submissions cannot create a second one.
- Public and personal views read the same rows through `page`.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone
from kapo_support.http import ApiProblem

from . import clients
from .models import DisputeStatus, Order, OrderStatus, Review
from .orders import _participant

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)


def completed_orders():
    return (
        Order.objects.filter(
            status=OrderStatus.ACCEPTED,
            delivered_at__isnull=False,
            refund_pending=False,
            refunded_at__isnull=True,
        )
        .filter(
            Q(checkout_attempt__isnull=True)
            | Q(buyer_accepted_at__isnull=False)
            | Q(inspection_ends_at__lte=timezone.now())
        )
        .exclude(dispute__status__in=[DisputeStatus.OPEN, DisputeStatus.REFUNDED])
    )


def is_completed(order: Order) -> bool:
    return completed_orders().filter(pk=order.pk).exists()


def reputation(user_id: UUID) -> dict:
    ratings = Review.objects.filter(seller_id=user_id).aggregate(
        review_count=Count("pk"), average_rating=Avg("rating")
    )
    average = ratings["average_rating"]
    return {
        "review_count": ratings["review_count"],
        "average_rating": None if average is None else round(float(average), 2),
        "completed_sales": completed_orders().filter(seller_id=user_id).count(),
    }


def serialize(review: Review, names: dict[str, str] | None = None) -> dict:
    order = review.order
    return {
        "id": str(review.pk),
        "transaction_item_id": str(order.pk),
        "author_id": str(order.buyer_id),
        "recipient_id": str(review.seller_id),
        "author_name": (names or {}).get(str(order.buyer_id)) or order.buyer_name,
        "rating": review.rating,
        "text": review.text,
        "created_at": review.created_at,
    }


def create_review(actor: UUID, order_id: UUID, body: dict) -> tuple[Review, bool]:
    order = _participant(order_id, actor)
    if order.buyer_id != actor:
        raise ApiProblem(403, "NOT_BUYER", "Only the buyer can review this order.")
    rating, text = body.get("rating"), body.get("text")
    text = text.strip() if isinstance(text, str) else ""
    errors = {}
    if type(rating) is not int or not 1 <= rating <= 5:
        errors["rating"] = ["range"]
    if not 1 <= len(text) <= 2000:
        errors["text"] = ["length"]
    if errors:
        raise ApiProblem(
            422, "INVALID_FIELDS", "Rate 1 to 5 and write a review.", field_errors=errors
        )
    existing = Review.objects.filter(order=order).first()
    if existing is None:
        if not is_completed(order):
            raise ApiProblem(409, "ORDER_NOT_COMPLETED", "Only a completed order can be reviewed.")
        try:
            with transaction.atomic():
                return (
                    Review.objects.create(
                        order=order, seller_id=order.seller_id, rating=rating, text=text
                    ),
                    True,
                )
        except IntegrityError:
            existing = Review.objects.get(order=order)
    # The same submission again returns the stored review; a different one is refused.
    if (existing.rating, existing.text) != (rating, text):
        raise ApiProblem(409, "ALREADY_REVIEWED", "This order already has a review.")
    return existing, False


def _cursor(review: Review) -> str:
    return f"{(review.created_at - EPOCH) // MICROSECOND}_{review.pk}"


def page(user_id: UUID, cursor: str = "", limit: int = 10) -> dict:
    """Reviews a seller received, newest first, with the seller's reputation."""
    rows = Review.objects.filter(seller_id=user_id).select_related("order")
    if cursor:
        try:
            micros, _, last = cursor.partition("_")
            stamp, last_id = EPOCH + int(micros) * MICROSECOND, UUID(last)
        except (ValueError, OverflowError):
            raise ApiProblem(422, "INVALID_CURSOR", "Start the list again.") from None
        rows = rows.filter(Q(created_at__lt=stamp) | Q(created_at=stamp, pk__lt=last_id))
    items = list(rows.order_by("-created_at", "-pk")[: limit + 1])
    more, items = len(items) > limit, items[:limit]
    names = clients.display_names(user_id, *{row.order.buyer_id for row in items})
    profile_name = names.get(str(user_id)) or (
        Order.objects.filter(seller_id=user_id)
        .exclude(seller_name="")
        .order_by("-created_at")
        .values_list("seller_name", flat=True)
        .first()
        or ""
    )
    return {
        "items": [serialize(row, names) for row in items],
        "next_cursor": _cursor(items[-1]) if more else None,
        "profile_name": profile_name,
        "reputation": reputation(user_id),
    }
