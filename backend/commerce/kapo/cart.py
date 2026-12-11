"""Buyer cart across sellers and its versioned quote.

Invariants
- Every change to the cart bumps its version. The quote hash covers the version and
  every priced line, so consent given to one quote never carries over to a changed cart.
- Lines are recomputed from the current listing and price list on every read. An item
  that became unavailable is shown apart and left out of the totals; the new totals
  need a new confirmation.
- The buyer never adds an own listing or an item that cannot be bought now.
"""

from uuid import UUID

from django.db import transaction
from django.utils import timezone
from kapo_support.http import ApiProblem

from . import clients, rates
from .models import Cart, CartItem
from .orders import _availability_problem, _offer, _seller_name

MAX_ITEMS = 20


def _bump(cart: Cart) -> None:
    Cart.objects.filter(pk=cart.pk).update(version=cart.version + 1, updated_at=timezone.now())


def _locked_cart(actor: UUID) -> Cart:
    Cart.objects.get_or_create(buyer_id=actor)
    return Cart.objects.select_for_update().get(buyer_id=actor)


def add_item(actor: UUID, listing_id: UUID) -> None:
    snapshot = clients.listing_snapshot(listing_id)
    reason = _availability_problem(snapshot, actor)
    if reason:
        raise ApiProblem(
            409, "LISTING_UNAVAILABLE", "This item cannot be bought.", action={"reason": reason}
        )
    with transaction.atomic():
        cart = _locked_cart(actor)
        if cart.items.filter(listing_id=listing_id).exists():
            return
        if cart.items.count() >= MAX_ITEMS:
            raise ApiProblem(409, "CART_FULL", f"A cart holds up to {MAX_ITEMS} items.")
        CartItem.objects.create(cart=cart, listing_id=listing_id)
        _bump(cart)


def remove_item(actor: UUID, listing_id: UUID) -> None:
    with transaction.atomic():
        cart = _locked_cart(actor)
        if cart.items.filter(listing_id=listing_id).delete()[0]:
            _bump(cart)


def choose_delivery(actor: UUID, listing_id: UUID, carrier: str, service: str) -> None:
    snapshot = clients.listing_snapshot(listing_id)
    _offer(snapshot, carrier, service)
    with transaction.atomic():
        cart = _locked_cart(actor)
        changed = (
            cart.items.filter(listing_id=listing_id)
            .exclude(carrier=carrier, service=service)
            .update(carrier=carrier, service=service)
        )
        if not cart.items.filter(listing_id=listing_id).exists():
            raise ApiProblem(404, "CART_ITEM_NOT_FOUND", "This item is not in your cart.")
        if changed:
            _bump(cart)


def _line(item: CartItem, actor: UUID) -> tuple[dict | None, dict | None]:
    """Return (priced line, None) or (None, unavailable entry) for one cart item."""
    try:
        snapshot = clients.listing_snapshot(item.listing_id)
    except ApiProblem as error:
        if error.status != 404:
            raise
        return None, {"listing_id": str(item.listing_id), "reason": "REMOVED", "title": ""}
    reason = _availability_problem(snapshot, actor)
    services = rates.offered_services(snapshot) if reason is None else []
    if reason is None and not services:
        reason = "NO_DELIVERY_SERVICE"
    if reason:
        return None, {
            "listing_id": snapshot["listing_id"],
            "reason": reason,
            "title": snapshot["title"],
        }
    chosen = next(
        (o for o in services if (o["carrier"], o["service"]) == (item.carrier, item.service)),
        None,
    )
    line = {
        "listing_id": snapshot["listing_id"],
        "revision_id": snapshot["revision_id"],
        "seller_id": snapshot["seller_id"],
        "title": snapshot["title"],
        "image_url": snapshot["image_url"],
        "services": services,
        "delivery": None,
        "terms": None,
    }
    if chosen is not None:
        line["delivery"] = {"carrier": item.carrier, "service": item.service}
        line["terms"] = rates.terms(snapshot, chosen)
    return line, None


def cart_quote(actor: UUID) -> dict:
    cart, _ = Cart.objects.get_or_create(buyer_id=actor)
    lines, unavailable = [], []
    for item in cart.items.order_by("added_at", "id"):
        line, missing = _line(item, actor)
        if line:
            lines.append(line)
        else:
            unavailable.append(missing)
    # Lines stay in the order added; the page groups them by seller.
    names = {line["seller_id"]: _seller_name(line) for line in lines}
    for line in lines:
        line["seller_name"] = names[line["seller_id"]]
    ready = bool(lines) and all(line["terms"] for line in lines)
    priced = [line["terms"] for line in lines if line["terms"]]
    totals = {
        name: sum(t[name] for t in priced)
        for name in ("item_cents", "shipping_cents", "fee_cents", "total_cents")
    }
    return {
        "version": cart.version,
        "items": lines,
        "unavailable": unavailable,
        "totals": {**totals, "currency": "EUR"},
        "ready": ready,
        "quote_hash": rates.quote_hash({"version": cart.version, "lines": priced})
        if ready
        else None,
    }
