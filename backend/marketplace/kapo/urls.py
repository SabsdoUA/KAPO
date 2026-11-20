from uuid import UUID, uuid5

from django.core import signing
from django.http import JsonResponse
from django.urls import path, reverse
from django.views.decorators.http import require_safe
from kapo_support.service import readiness

from .alpha_publication import photo, publish
from .models import DemoCategory, DemoListing


def category_view(category):
    return dict(
        id=str(category.pk),
        parent_id=None,
        labels=category.labels,
        attribute_schema_version=1,
        attributes={},
        fulfillment_options=["pickup", "shipping"],
    )


def summary(item):
    publication = getattr(item, "alphapublication", None)
    methods = (
        ["pickup"]
        if publication is None
        else [name for name in ("pickup", "shipping") if getattr(publication, name)]
    )
    return dict(
        id=str(item.pk),
        revision_id=str(item.revision_id),
        version=1,
        title=item.title,
        price={"currency": "EUR", "amount_cents": item.cents},
        condition=publication.condition if publication else "used",
        location=item.location,
        image_url=item.image,
        seller={"id": str(item.seller_id), "display_name": item.seller},
        review_pending=False,
        purchase_eligible=False,
        fulfillment_options=methods,
    )


def error(code, status):
    from uuid import uuid4

    return JsonResponse(
        dict(code=code, message=code, retryable=False, correlation_id=str(uuid4())), status=status
    )


def page(request, rows, render, scope):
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
    return JsonResponse({"items": [render(row) for row in batch[:limit]], "next_cursor": cursor})


@require_safe
def categories(request):
    return page(request, DemoCategory.objects.order_by("pk"), category_view, "categories")


@require_safe
def listings(request):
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
    category = request.GET.get("category", "")
    if category:
        try:
            rows = rows.filter(category_id=UUID(category))
        except ValueError:
            return error("INVALID_CATEGORY", 400)
    return page(request, rows, summary, "listings:" + category + ":" + sort)


@require_safe
def detail(request, listing_id):
    try:
        item = DemoListing.objects.select_related("category", "alphapublication").get(pk=listing_id)
    except DemoListing.DoesNotExist:
        return error("NOT_FOUND", 404)
    publication = getattr(item, "alphapublication", None)
    gallery = [dict(id=str(uuid5(item.pk, "image")), url=item.image, position=0)]
    if publication:
        gallery = [
            dict(id=str(photo_id), url=reverse("alpha-photo", args=[photo_id]), position=position)
            for photo_id, position in publication.photos.order_by("position").values_list(
                "id", "position"
            )
        ]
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
    path("api/alpha/listings", publish),
    path("api/alpha/photos/<uuid:photo_id>", photo, name="alpha-photo"),
    path("api/v1/categories", categories),
    path("api/v1/listings", listings),
    path("api/v1/listings/<uuid:listing_id>", detail),
    path("health/ready", readiness),
]
