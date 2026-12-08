"""Seller dashboard: own listings with real view and favorite statistics."""

from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.db import OperationalError
from django.db.models import Count, Prefetch
from django.db.models.functions import TruncDate
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit
from kapo_support.private_api import caller, json_body

from ..models import (
    DraftUpload,
    DraftUploadState,
    Favorite,
    InventoryState,
    Listing,
    ListingRevision,
    ListingView,
    ModerationState,
    Visibility,
)
from .listings import seller_api

STAT_DAYS = 30


def owner_state(listing, latest):
    """One seller-facing status; review state of edits is reported separately."""
    if listing.inventory_state == InventoryState.SOLD:
        return "sold"
    if listing.visibility == Visibility.WITHDRAWN:
        return "withdrawn"
    if listing.visibility == Visibility.HIDDEN:
        return "hidden"
    if listing.visibility == Visibility.PUBLIC:
        return "active"
    if listing.published_revision_id:
        return "paused"
    if listing.pending_revision_id:
        return "in_review"
    if latest is not None and latest.moderation_state in {
        ModerationState.REJECTED,
        ModerationState.UNAVAILABLE,
    }:
        return "needs_changes"
    return "draft"


def _series(counts, days):
    return [counts.get(day, 0) for day in days]


def _item(listing, days, views, view_totals, favorites, favorite_totals):
    revisions = getattr(listing, "ordered_revisions", [])
    latest = revisions[0] if revisions else None
    draft = getattr(listing, "draft", None)
    content = draft.proposed_content if draft is not None else {}
    published = listing.published_revision
    approved = [row for row in revisions if row.moderation_state == ModerationState.APPROVED]
    first_approved = approved[-1] if approved else None
    first_publication = getattr(first_approved, "publication", None)
    latest_publication = getattr(latest, "publication", None)
    covers = getattr(draft, "cover_uploads", []) if draft is not None else []
    price = (
        published.price_cents
        if published is not None
        else (content.get("price") or {}).get("amount_cents")
    )
    state = owner_state(listing, latest)
    return {
        "id": str(listing.pk),
        "version": listing.version,
        "state": state,
        "title": published.title if published is not None else content.get("title", ""),
        "price_cents": price,
        "category_id": str(listing.category_id)
        if published is not None and listing.category_id
        else content.get("category_id"),
        "condition": published.condition if published is not None else content.get("condition"),
        "location": published.location if published is not None else content.get("location", ""),
        "image_url": (
            f"/api/v1/listing-drafts/{listing.pk}/images/{covers[0].pk}/preview" if covers else None
        ),
        "photo_count": len(covers),
        "created_at": listing.created_at.isoformat(),
        "updated_at": (draft.updated_at if draft is not None else listing.created_at).isoformat(),
        "published_at": first_publication.submitted_at.isoformat() if first_publication else None,
        "review_pending": listing.pending_revision_id is not None,
        "moderation_status": latest.moderation_state if latest is not None else None,
        "unpublished_changes": bool(
            published is not None
            and draft is not None
            and latest_publication is not None
            and listing.pending_revision_id is None
            and draft.updated_at > latest_publication.submitted_at
        ),
        "seller_marked_sold": listing.seller_marked_sold,
        "views_total": view_totals.get(listing.pk, 0),
        "views": _series(views[listing.pk], days),
        "favorites_total": favorite_totals.get(listing.pk, 0),
        "favorites": _series(favorites[listing.pk], days),
    }


@seller_api("GET")
def dashboard(request, owner):
    limit = page_limit(request.GET.get("limit"))
    cursor = CursorCodec(settings.SECRET_KEY, f"seller-dashboard:{owner}")
    offset = int(cursor.decode(request.GET.get("cursor")) or "0")
    rows = (
        Listing.objects.filter(seller_id=owner, legacy_source_id__isnull=True)
        .select_related("draft", "published_revision")
        .prefetch_related(
            Prefetch(
                "draft__uploads",
                queryset=DraftUpload.objects.filter(state=DraftUploadState.VALIDATED).order_by(
                    "position"
                ),
                to_attr="cover_uploads",
            ),
            Prefetch(
                "revisions",
                queryset=ListingRevision.objects.select_related("publication").order_by(
                    "-revision_number"
                ),
                to_attr="ordered_revisions",
            ),
        )
        .order_by("-created_at", "pk")
    )
    batch = list(rows[offset : offset + limit + 1])
    listings = batch[:limit]
    ids = [listing.pk for listing in listings]
    today = timezone.localdate()
    days = [today - timedelta(days=offset_) for offset_ in range(STAT_DAYS - 1, -1, -1)]
    views = defaultdict(dict)
    for row in (
        ListingView.objects.filter(listing_id__in=ids, day__gte=days[0])
        .values("listing_id", "day")
        .annotate(count=Count("id"))
    ):
        views[row["listing_id"]][row["day"]] = row["count"]
    view_totals = dict(
        ListingView.objects.filter(listing_id__in=ids)
        .values("listing_id")
        .annotate(count=Count("id"))
        .values_list("listing_id", "count")
    )
    favorites = defaultdict(dict)
    saved = Favorite.objects.filter(listing_id__in=ids)
    for row in (
        saved.filter(created_at__date__gte=days[0])
        .annotate(day=TruncDate("created_at"))
        .values("listing_id", "day")
        .annotate(count=Count("id"))
    ):
        favorites[row["listing_id"]][row["day"]] = row["count"]
    favorite_totals = dict(
        saved.values("listing_id").annotate(count=Count("id")).values_list("listing_id", "count")
    )
    return JsonResponse(
        {
            "days": [day.isoformat() for day in days],
            "items": [
                _item(listing, days, views, view_totals, favorites, favorite_totals)
                for listing in listings
            ],
            "next_cursor": cursor.encode(str(offset + limit)) if len(batch) > limit else None,
        }
    )


@seller_api("POST")
def listing_status(request, owner, listing_id):
    from ..publication import change_listing_status

    body = json_body(request, required={"action"})
    if not isinstance(body["action"], str):
        raise ApiProblem(422, "INVALID_LISTING_ACTION", "Choose a supported listing action.")
    listing = change_listing_status(
        owner, listing_id, request.headers.get("If-Match"), action=body["action"]
    )
    return JsonResponse({"id": str(listing.pk), "version": listing.version})


@seller_api("DELETE")
def listing_delete(request, owner, listing_id):
    from ..publication import delete_listing

    delete_listing(owner, listing_id)
    return HttpResponse(status=204)


@csrf_exempt
def listing_view(request, listing_id):
    """Count one daily view per visitor; the seller's own views are ignored."""
    from ..supply_catalog import public_rows

    try:
        if request.method != "POST":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
        identity = caller(
            request,
            key=getattr(settings, "MARKETPLACE_GATEWAY_KEY", ""),
            issuer="gateway",
            audience="marketplace",
        )
        seller = public_rows().filter(pk=listing_id).values_list("seller_id", flat=True).first()
        source = (
            f"account:{identity.actor}"
            if identity.actor is not None
            else f"client:{identity.client_scope}"
            if identity.client_scope
            else None
        )
        if seller is not None and source is not None and identity.actor != seller:
            viewer = salted_hmac(
                "kapo.marketplace.listing-view.v1",
                f"{listing_id}:{source}",
                secret=settings.SECRET_KEY,
                algorithm="sha256",
            ).hexdigest()
            ListingView.objects.bulk_create(
                [ListingView(listing_id=listing_id, day=timezone.localdate(), viewer=viewer)],
                ignore_conflicts=True,
            )
        response = HttpResponse(status=204)
    except ApiProblem as error:
        response = error.response()
    except OperationalError:
        response = ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
        ).response()
    response["Cache-Control"] = "no-store"
    return response
