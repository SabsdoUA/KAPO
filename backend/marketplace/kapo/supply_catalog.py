"""Marketplace public catalog, including read-only Alpha examples."""

from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.db.models import F, IntegerField, Q, Value
from kapo_support.http import ApiProblem

from .models import (
    Category,
    DemoCategory,
    DemoListing,
    InventoryState,
    Listing,
    ModerationState,
    Visibility,
)

DEMO_SORT_FIELDS = {
    "relevance": "position",
    "newest": "-created_at",
    "views": "-popularity",
    "for_you": "position",
}
SUPPLY_FIXTURE_IDS = tuple(
    uuid5(NAMESPACE_URL, f"https://kapo.invalid/fixtures/supply/{label}")
    for label in ("approved", "rejected", "pending")
)


def catalog_error(code, status):
    return ApiProblem(status, code, code).response()


def public_rows():
    rows = Listing.objects.filter(
        legacy_source_id__isnull=True,
        visibility=Visibility.PUBLIC,
        published_revision__moderation_state=ModerationState.APPROVED,
    ).exclude(inventory_state=InventoryState.SOLD)
    if not getattr(settings, "KAPO_TEST_FIXTURES", False):
        rows = rows.exclude(pk__in=SUPPLY_FIXTURE_IDS)
    return rows


def public_categories(*, include_approved=True):
    model = Category if include_approved else DemoCategory
    return model.objects.order_by("pk")


def category_data(row):
    return {
        "id": str(row.pk),
        "parent_id": str(row.parent_id) if row.parent_id else None,
        "labels": row.labels,
        "attribute_schema_version": row.attribute_schema_version,
        "attributes": row.attribute_rules,
        "fulfillment_options": row.allowed_fulfillment_modes,
    }


def demo_category_data(row):
    return {
        "id": str(row.pk),
        "parent_id": None,
        "labels": row.labels,
        "attribute_schema_version": 1,
        "attributes": {},
        "fulfillment_options": ["pickup", "shipping"],
    }


def demo_summary(row):
    publication = getattr(row, "alphapublication", None)
    methods = (
        ["pickup"]
        if publication is None
        else [name for name in ("pickup", "shipping") if getattr(publication, name)]
    )
    return {
        "id": str(row.pk),
        "revision_id": str(row.revision_id),
        "version": 1,
        "title": row.title,
        "price": {"currency": "EUR", "amount_cents": row.cents},
        "condition": publication.condition if publication else "used",
        "location": row.location,
        "image_url": row.image,
        "seller": {"id": str(row.seller_id), "display_name": row.seller},
        "review_pending": False,
        "purchase_eligible": False,
        "fulfillment_options": methods,
    }


def public_items(category, sort, query="", *, include_approved=True):
    """Apply the same example filters and ordering in all catalog profiles."""
    legacy = DemoListing.objects.all()
    if not getattr(settings, "SEARCH_CATALOG_PREVIEWS", True):
        legacy = legacy.none()
    if category is not None:
        legacy = legacy.filter(category_id=category)
    if query:
        legacy = legacy.filter(Q(title__icontains=query) | Q(location__icontains=query))
    if not include_approved:
        return legacy.select_related("alphapublication").order_by(
            DEMO_SORT_FIELDS[sort], "-created_at", "id"
        )

    legacy_rank = {"newest": Value(0), "views": -F("popularity")}.get(sort, F("position"))
    approved = public_rows()
    if category is not None:
        approved = approved.filter(category_id=category)
    if query:
        approved = approved.filter(
            Q(published_revision__title__icontains=query)
            | Q(published_revision__location__icontains=query)
        )
    first = legacy.order_by().values(
        "id",
        "created_at",
        catalog_rank=legacy_rank,
        catalog_source=Value(0, output_field=IntegerField()),
    )
    second = approved.order_by().values(
        "id",
        "created_at",
        catalog_rank=Value(0),
        catalog_source=Value(1, output_field=IntegerField()),
    )
    return first.union(second, all=True).order_by("catalog_rank", "-created_at", "id")


def render_items(batch, *, include_approved=True):
    if not include_approved:
        return [demo_summary(row) for row in batch]
    legacy = DemoListing.objects.select_related("alphapublication").in_bulk(
        [item["id"] for item in batch if item["catalog_source"] == 0]
    )
    approved = (
        public_rows()
        .select_related("published_revision")
        .prefetch_related("published_revision__images")
        .in_bulk([item["id"] for item in batch if item["catalog_source"] == 1])
    )
    items = []
    for item in batch:
        source, render = (approved, summary) if item["catalog_source"] else (legacy, demo_summary)
        row = source.get(item["id"])
        if row is not None:
            items.append(render(row))
    return items


def gallery(listing):
    photos = sorted(listing.published_revision.images.all(), key=lambda item: item.position)
    return [
        {
            "id": str(photo.pk),
            "url": f"/api/v1/listings/{listing.pk}/images/{photo.pk}",
            "position": photo.position,
        }
        for photo in photos
        if photo.validation_state == "validated"
    ]


def summary(listing):
    from .publication import publication_state

    revision = listing.published_revision
    state = publication_state(listing)
    images = gallery(listing)
    return {
        "id": str(listing.pk),
        "revision_id": str(revision.pk),
        "version": listing.version,
        "title": revision.title,
        "price": {"currency": "EUR", "amount_cents": revision.price_cents},
        "condition": revision.condition,
        "location": revision.location,
        "image_url": images[0]["url"] if images else "",
        "fulfillment_options": revision.fulfillment_options,
        "seller": {"id": str(listing.seller_id), "display_name": "KAPO"},
        "review_pending": state.review_pending,
        "purchase_eligible": state.purchase_eligible,
    }
