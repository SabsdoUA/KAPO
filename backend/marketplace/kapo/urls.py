from uuid import UUID, uuid5

from django.conf import settings
from django.core import signing
from django.db.models import Q
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from kapo_support.service import readiness

from . import supply_catalog
from .api import listings as seller
from .api.vision import listing_photo
from .catalog_response import error, summary
from .favorites import favorites
from .models import DemoCategory, DemoListing
from .reputation import profile_reputation
from .search_inventory import search_inventory


def category_view(category):
    return dict(
        id=str(category.pk),
        parent_id=None,
        labels=category.labels,
        attribute_schema_version=1,
        attributes={},
        fulfillment_options=["pickup", "shipping"],
    )


def page(request, rows, render, scope, *, batch_renderer=False):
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
        return error("INVALID_PAGE", 400)
    batch = list(rows[offset : offset + limit + 1])
    cursor = (
        signing.dumps([scope, offset + limit], salt="alpha.catalog") if len(batch) > limit else None
    )
    items = render(batch[:limit]) if batch_renderer else [render(row) for row in batch[:limit]]
    return JsonResponse({"items": items, "next_cursor": cursor})


@require_safe
def categories(request):
    if getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False):
        return page(
            request,
            supply_catalog.public_categories(),
            supply_catalog.category_data,
            "supply.categories",
        )
    return page(request, DemoCategory.objects.order_by("pk"), category_view, "categories")


@require_safe
def listings(request):
    query = request.GET.get("q", "").strip()
    if len(query) > 200:
        return error("INVALID_QUERY", 400)
    sort = request.GET.get("sort", "relevance")
    order = {
        "relevance": "position",
        "newest": "-created_at",
        "views": "-popularity",
        "for_you": "position",
    }
    if sort not in order:
        return error("INVALID_SORT", 400)
    rows = DemoListing.objects.select_related("alphapublication").order_by(
        order[sort], "-created_at", "pk"
    )
    if query:
        rows = rows.filter(Q(title__icontains=query) | Q(location__icontains=query))
    category = request.GET.get("category", "")
    category_id = None
    if category:
        try:
            category_id = UUID(category)
            rows = rows.filter(category_id=category_id)
        except ValueError:
            return error("INVALID_CATEGORY", 400)
    if getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False):
        return page(
            request,
            supply_catalog.public_items(category_id, sort, query),
            supply_catalog.render_items,
            f"supply.listings:{category}:{sort}" + (f":q:{query}" if query else ""),
            batch_renderer=True,
        )
    return page(
        request,
        rows,
        summary,
        f"listings:{category}:{sort}" + (f":q:{query}" if query else ""),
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
        return error("NOT_FOUND", 404)
    publication = getattr(item, "alphapublication", None)
    gallery = [dict(id=str(uuid5(item.pk, "image")), url=item.image, position=0)]
    return JsonResponse(
        dict(
            **summary(item),
            description=item.description,
            attributes=publication.attributes if publication else {},
            gallery=gallery,
            category=category_view(item.category),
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
    path("internal/v1/moderation/decisions/apply", seller.apply_moderation_decision),
    path("internal/v1/listing-revisions/<uuid:revision_id>/review", seller.review_snapshot),
    path("api/v1/listing-drafts", seller.draft_collection),
    path("api/v1/listing-drafts/<uuid:draft_id>", seller.draft_resource),
    path("api/v1/listing-drafts/<uuid:draft_id>/images", seller.upload_grant),
    path(
        "api/v1/listing-drafts/<uuid:draft_id>/images/<uuid:image_id>/complete",
        seller.upload_complete,
    ),
    path(
        "api/v1/listing-drafts/<uuid:draft_id>/images/<uuid:image_id>/preview",
        seller.upload_preview,
    ),
    path("api/v1/listing-drafts/<uuid:draft_id>/submit", seller.draft_submit),
    path("api/v1/listing-drafts/<uuid:draft_id>/assist", seller.draft_assist),
    path("api/v1/me/listings", seller.own_listings),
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
