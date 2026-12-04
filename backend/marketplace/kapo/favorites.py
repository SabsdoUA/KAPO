from django.conf import settings
from django.core import signing
from django.http import HttpResponse, JsonResponse

from . import supply_catalog
from .api.listings import seller_api
from .models import DemoListing, Favorite


def entry(row, listing, render):
    return {
        "listing_id": str(row.listing_id),
        "saved_at": row.created_at.isoformat(),
        "category": listing.category.labels if listing else None,
        "listing": render(listing) if listing else None,
    }


@seller_api("GET", "PUT", "DELETE")
def favorites(request, owner, listing_id=None):
    rows = Favorite.objects.filter(user_id=owner)
    listings = DemoListing.objects.select_related("category", "alphapublication")
    approved = (
        supply_catalog.public_rows()
        .select_related("category", "published_revision")
        .prefetch_related("published_revision__images")
        if getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False)
        else None
    )
    if listing_id is None and request.method == "GET":
        salt = f"favorites:account:{owner}"
        try:
            limit = int(request.GET.get("limit", 24))
            if not 1 <= limit <= 100:
                raise ValueError
            if "cursor" in request.GET:
                rows = rows.filter(pk__lt=signing.loads(request.GET["cursor"], salt=salt))
        except (ValueError, signing.BadSignature):
            return supply_catalog.catalog_error("INVALID_PAGE", 400)
        batch = list(rows.order_by("-pk")[: limit + 1])
        ids = [row.listing_id for row in batch[:limit]]
        published = approved.in_bulk(ids) if approved is not None else {}
        visible = listings.in_bulk(
            [identifier for identifier in ids if identifier not in published]
        )
        return JsonResponse(
            {
                "items": [
                    entry(row, published[row.listing_id], supply_catalog.summary)
                    if row.listing_id in published
                    else entry(row, visible.get(row.listing_id), supply_catalog.demo_summary)
                    for row in batch[:limit]
                ],
                "next_cursor": signing.dumps(batch[limit - 1].pk, salt=salt)
                if len(batch) > limit
                else None,
            }
        )
    if listing_id is not None and request.method == "DELETE":
        rows.filter(listing_id=listing_id).delete()
        return HttpResponse(status=204)
    if listing_id is not None and request.method == "PUT":
        listing = approved.filter(pk=listing_id).first() if approved is not None else None
        render = supply_catalog.summary if listing is not None else supply_catalog.demo_summary
        if listing is None:
            listing = listings.filter(pk=listing_id).first()
        if listing is None:
            return supply_catalog.catalog_error("NOT_FOUND", 404)
        row, _ = rows.get_or_create(user_id=owner, listing_id=listing_id)
        return JsonResponse(entry(row, listing, render))
    return HttpResponse(status=405)
