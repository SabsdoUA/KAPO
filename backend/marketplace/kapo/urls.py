from datetime import datetime
from uuid import UUID, uuid5

from django.conf import settings
from django.core import signing
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from kapo_support.service import readiness

from . import reservations, supply_catalog
from .api import listings as seller
from .api import seller_dashboard
from .api.vision import listing_photo
from .category_cache import category_page
from .favorites import favorites
from .models import DemoListing
from .reputation import profile_reputation
from .search_inventory import search_inventory


def page(request, rows, render, scope, *, cache_first_page=False):
    try:
        limit = int(request.GET.get("limit", 24))
        offset = 0
        if "cursor" in request.GET:
            decoded = signing.loads(request.GET["cursor"], salt="alpha.catalog")
            if decoded[0] != scope:
                raise ValueError
            offset = int(decoded[1])
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError
    except (ValueError, signing.BadSignature, IndexError, TypeError):
        return supply_catalog.catalog_error("INVALID_PAGE", 400)

    def load():
        batch = list(rows[offset : offset + limit + 1])
        items = [render(row) for row in batch[:limit]]
        return items, len(batch) > limit

    items, has_next = (
        category_page(scope, load)
        if cache_first_page and request.method == "GET" and not request.GET
        else load()
    )
    cursor = signing.dumps([scope, offset + limit], salt="alpha.catalog") if has_next else None
    return JsonResponse({"items": items, "next_cursor": cursor})


def seek_page(request, scope, rows_after, render):
    """A catalog page that continues after the previous page's last sort key."""
    salt = "kapo.catalog.seek.v1"
    try:
        limit = int(request.GET.get("limit", 24))
        after, offset = None, 0
        if "cursor" in request.GET:
            try:
                decoded = signing.loads(request.GET["cursor"], salt=salt)
            except signing.BadSignature:
                # An offset cursor issued before seek pagination continues once, then
                # the reply carries a seek cursor.
                decoded = signing.loads(request.GET["cursor"], salt="alpha.catalog")
                if decoded[0] != scope or len(decoded) != 2:
                    raise ValueError from None
                offset = int(decoded[1])
            else:
                if decoded[0] != scope:
                    raise ValueError
                after = (int(decoded[1]), datetime.fromisoformat(decoded[2]), UUID(decoded[3]))
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError
    except (ValueError, signing.BadSignature, IndexError, TypeError, AttributeError):
        return supply_catalog.catalog_error("INVALID_PAGE", 400)
    batch = list(rows_after(after)[offset : offset + limit + 1])
    cursor = None
    if len(batch) > limit:
        rank, created_at, pk = supply_catalog.sort_key(batch[limit - 1])
        cursor = signing.dumps([scope, rank, created_at.isoformat(), str(pk)], salt=salt)
    return JsonResponse({"items": render(batch[:limit]), "next_cursor": cursor})


@require_safe
def categories(request):
    include_approved = getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False)
    return page(
        request,
        supply_catalog.public_categories(include_approved=include_approved),
        supply_catalog.category_data if include_approved else supply_catalog.demo_category_data,
        "supply.categories" if include_approved else "categories",
        cache_first_page=True,
    )


@require_safe
def listings(request):
    query = request.GET.get("q", "").strip()
    if len(query) > 200:
        return supply_catalog.catalog_error("INVALID_QUERY", 400)
    sort = request.GET.get("sort", "relevance")
    if sort not in supply_catalog.CATALOG_SORTS:
        return supply_catalog.catalog_error("INVALID_SORT", 400)
    category = request.GET.get("category", "")
    category_id = None
    if category:
        try:
            category_id = UUID(category)
        except ValueError:
            return supply_catalog.catalog_error("INVALID_CATEGORY", 400)
    include_approved = getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False)
    prefix = "supply.listings" if include_approved else "listings"
    return seek_page(
        request,
        f"{prefix}:{category}:{sort}" + (f":q:{query}" if query else ""),
        lambda after: supply_catalog.public_items(
            category_id, sort, query, include_approved=include_approved, after=after
        ),
        lambda batch: supply_catalog.render_items(batch, include_approved=include_approved),
    )


@require_safe
def detail(request, listing_id):
    if getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False):
        current = (
            supply_catalog.public_rows()
            .select_related("published_revision", "category")
            .prefetch_related("published_revision__images")
            .filter(pk=listing_id)
            .first()
        )
        if current is not None:
            revision = current.published_revision
            from .reputation import reputation_for

            return JsonResponse(
                {
                    **supply_catalog.summary(current),
                    "description": revision.description,
                    "attributes": revision.attributes,
                    "gallery": supply_catalog.gallery(current),
                    "category": supply_catalog.category_data(current.category),
                    "seller_reputation": reputation_for(current.seller_id),
                    "shipping_available": "shipping" in revision.fulfillment_options,
                    "pickup_available": "pickup" in revision.fulfillment_options,
                }
            )
    try:
        item = DemoListing.objects.select_related("category", "alphapublication").get(pk=listing_id)
    except DemoListing.DoesNotExist:
        return supply_catalog.catalog_error("NOT_FOUND", 404)
    publication = getattr(item, "alphapublication", None)
    gallery = [dict(id=str(uuid5(item.pk, "image")), url=item.image, position=0)]
    return JsonResponse(
        dict(
            **supply_catalog.demo_summary(item),
            description=item.description,
            attributes=publication.attributes if publication else {},
            gallery=gallery,
            category=supply_catalog.demo_category_data(item.category),
            seller_reputation=dict(review_count=0, completed_sales=0),
            shipping_available=publication.shipping if publication else False,
            pickup_available=publication.pickup if publication else True,
        )
    )


urlpatterns = [
    path(
        "internal/v1/marketplace/drafts/<uuid:draft_id>/photos/<uuid:image_id>/versions/<int:version>",
        listing_photo,
    ),
    path("internal/v1/marketplace/search-inventory", search_inventory),
    path("internal/v1/commerce/listings/<uuid:listing_id>", reservations.purchase_snapshot),
    path("internal/v1/messaging/listings/<uuid:listing_id>", reservations.messaging_snapshot),
    path("internal/v1/commerce/listings/<uuid:listing_id>/reservations", reservations.reserve),
    path(
        "internal/v1/commerce/listings/<uuid:listing_id>/reservations/<uuid:hold_id>/release",
        reservations.release,
    ),
    path("internal/v1/moderation/decisions/apply", seller.apply_moderation_decision),
    path("internal/v1/listing-revisions/<uuid:revision_id>/review", seller.review_snapshot),
    path("api/v1/listing-drafts", seller.draft_collection),
    path("api/v1/listing-drafts/<uuid:draft_id>", seller.draft_resource),
    path("api/v1/listing-drafts/<uuid:draft_id>/images", seller.upload_grant),
    path("api/v1/listing-drafts/<uuid:draft_id>/images/<uuid:image_id>", seller.upload_remove),
    path(
        "api/v1/listing-drafts/<uuid:draft_id>/images/<uuid:image_id>/complete",
        seller.upload_complete,
    ),
    path(
        "api/v1/listing-drafts/<uuid:draft_id>/images/<uuid:image_id>/preview",
        seller.upload_preview,
    ),
    path("api/v1/listing-drafts/<uuid:draft_id>/submit", seller.draft_submit),
    path("api/v1/listing-drafts/assist", seller.draft_assist),
    path("api/v1/listing-drafts/<uuid:draft_id>/assist", seller.draft_assist),
    path("api/v1/me/listings", seller.own_listings),
    path("api/v1/me/listings/dashboard", seller_dashboard.dashboard),
    path("api/v1/me/listings/<uuid:listing_id>", seller_dashboard.listing_delete),
    path("api/v1/me/listings/<uuid:listing_id>/status", seller_dashboard.listing_status),
    path("api/v1/listings/<uuid:listing_id>/views", seller_dashboard.listing_view),
    path(
        "api/v1/ops/moderation/revisions/<uuid:revision_id>/images/<uuid:image_id>",
        seller.reviewer_photo,
    ),
    path("api/v1/listings/<uuid:listing_id>/withdraw", seller.listing_withdraw),
    path(
        "api/v1/listings/<uuid:listing_id>/withdrawals/<uuid:withdrawal_id>",
        seller.withdrawal_status,
    ),
    path("internal/v1/reputation/<uuid:user_id>", profile_reputation),
    path("api/v1/favorites", never_cache(favorites)),
    path("api/v1/favorites/<uuid:listing_id>", never_cache(favorites)),
    path("api/v1/categories", categories),
    path("api/v1/listings", listings),
    path("api/v1/listings/<uuid:listing_id>", detail),
    path("api/v1/listings/<uuid:listing_id>/images/<uuid:image_id>", seller.published_photo),
    path("health/ready", readiness),
]
