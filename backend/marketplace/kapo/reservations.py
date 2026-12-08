"""Single-item purchase snapshots and inventory holds granted to Commerce.

Commerce never writes Marketplace tables. It reads the current purchasable terms of a
listing and asks Marketplace to hold the one available unit for an accepted order. The
hold uses the order ID as its stable key, so a repeated or redelivered command returns
the same outcome instead of creating a second hold.
"""

from uuid import UUID

from django.conf import settings
from django.db import OperationalError, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, json_body

from . import supply_catalog
from .models import InventoryState, Listing
from .publication import _availability, publication_state


def _commerce(request):
    identity = caller(
        request,
        key=getattr(settings, "MARKETPLACE_COMMERCE_KEY", ""),
        issuer="commerce",
        audience="marketplace",
    )
    if identity.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Commerce service identity.")


def _snapshot(listing):
    state = publication_state(listing)
    revision = listing.published_revision
    images = supply_catalog.gallery(listing) if revision is not None else []
    if listing.active_hold_id is not None:
        availability = "reserved"
    elif listing.inventory_state == InventoryState.SOLD:
        availability = "sold"
    elif state.review_pending:
        availability = "review_pending"
    elif state.purchase_eligible:
        availability = "available"
    else:
        availability = "unavailable"
    return {
        "listing_id": str(listing.pk),
        "seller_id": str(listing.seller_id),
        "revision_id": str(revision.pk) if revision else None,
        "version": listing.version,
        "title": revision.title if revision else "",
        "price_cents": revision.price_cents if revision else 0,
        "location": revision.location if revision else "",
        "image_url": images[0]["url"] if images else "",
        "fulfillment_options": list(revision.fulfillment_options) if revision else [],
        "purchase_eligible": state.purchase_eligible,
        "availability": availability,
        "hold_id": str(listing.active_hold_id) if listing.active_hold_id else None,
    }


def _messaging(request):
    identity = caller(
        request,
        key=getattr(settings, "MARKETPLACE_MESSAGING_KEY", ""),
        issuer="messaging",
        audience="marketplace",
    )
    if identity.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Messaging service identity.")


def _respond(view, authorize=_commerce):
    @csrf_exempt
    def wrapped(request, *args, **kwargs):
        try:
            authorize(request)
            response = view(request, *args, **kwargs)
        except ApiProblem as error:
            response = error.response()
        except OperationalError:
            response = ApiProblem(
                503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
            ).response()
        response["Cache-Control"] = "no-store"
        return response

    return wrapped


def _current_snapshot(request, listing_id):
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
    listing = (
        supply_catalog.public_rows()
        .select_related("published_revision")
        .prefetch_related("published_revision__images")
        .filter(pk=listing_id)
        .first()
    )
    if listing is None:
        listing = (
            Listing.objects.select_related("published_revision")
            .filter(pk=listing_id, legacy_source_id__isnull=True)
            .first()
        )
        if listing is None:
            raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
        snapshot = _snapshot(listing)
        snapshot.update(purchase_eligible=False, availability="unavailable")
        if listing.active_hold_id is not None:
            snapshot["availability"] = "reserved"
        return JsonResponse(snapshot)
    return JsonResponse(_snapshot(listing))


purchase_snapshot = _respond(_current_snapshot)
# Messaging reads the same seller, title, cover and availability to open a conversation.
messaging_snapshot = _respond(_current_snapshot, _messaging)


def _uuid(body, name):
    try:
        return UUID(str(body[name]))
    except (KeyError, ValueError):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the required fields.") from None


@_respond
def reserve(request, listing_id):
    """Hold the single unit for one accepted order, or report who holds it."""
    if request.method != "POST":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
    body = json_body(request, required={"hold_id", "revision_id", "price_cents", "buyer_id"})
    hold_id = _uuid(body, "hold_id")
    revision_id = _uuid(body, "revision_id")
    buyer_id = _uuid(body, "buyer_id")
    if type(body["price_cents"]) is not int:
        raise ApiProblem(422, "INVALID_FIELDS", "Check the required fields.")
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update(of=("self",))
            .select_related("published_revision")
            .filter(pk=listing_id, legacy_source_id__isnull=True)
            .first()
        )
        if listing is None:
            raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
        if listing.active_hold_id == hold_id:
            return JsonResponse({"state": "reserved", "replayed": True, **_snapshot(listing)})
        if listing.seller_id == buyer_id:
            raise ApiProblem(409, "SELF_PURCHASE", "Sellers cannot buy their own listing.")
        state = publication_state(listing)
        if listing.active_hold_id is not None or not state.purchase_eligible:
            raise ApiProblem(
                409,
                "LISTING_UNAVAILABLE",
                "This item is no longer available.",
                action={"availability": _snapshot(listing)["availability"]},
            )
        revision = listing.published_revision
        if revision.pk != revision_id or revision.price_cents != body["price_cents"]:
            raise ApiProblem(
                409, "TERMS_CHANGED", "The listing changed after this request was sent."
            )
        listing.inventory_state = InventoryState.RESERVED
        listing.active_hold_id = hold_id
        listing.version += 1
        listing.save(update_fields=["inventory_state", "active_hold_id", "version"])
        _availability(listing)
        return JsonResponse({"state": "reserved", "replayed": False, **_snapshot(listing)})


@_respond
def release(request, listing_id, hold_id):
    """Return a hold to available inventory when its order did not proceed."""
    if request.method != "POST":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
    json_body(request, required=set())
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update(of=("self",))
            .select_related("published_revision")
            .filter(pk=listing_id, legacy_source_id__isnull=True)
            .first()
        )
        if listing is None:
            raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
        if listing.active_hold_id == hold_id and listing.inventory_state == InventoryState.RESERVED:
            listing.inventory_state = InventoryState.AVAILABLE
            listing.active_hold_id = None
            listing.version += 1
            listing.save(update_fields=["inventory_state", "active_hold_id", "version"])
            _availability(listing)
        return JsonResponse({"state": "released", **_snapshot(listing)})
