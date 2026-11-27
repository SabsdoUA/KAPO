"""Public catalog projection from the currently approved revision."""

from django.db.models import F, IntegerField, Q, Value

from .catalog_response import summary as demo_summary
from .models import Category, DemoListing, Listing, ModerationState, Visibility


def public_rows():
    return Listing.objects.filter(
        legacy_source_id__isnull=True,
        visibility=Visibility.PUBLIC,
        published_revision__moderation_state=ModerationState.APPROVED,
    )


def public_categories():
    return Category.objects.order_by("pk")


def category_data(row):
    return {
        "id": str(row.pk),
        "parent_id": str(row.parent_id) if row.parent_id else None,
        "labels": row.labels,
        "attribute_schema_version": row.attribute_schema_version,
        "attributes": row.attribute_rules,
        "fulfillment_options": row.allowed_fulfillment_modes,
    }


def public_items(category, sort, query=""):
    """Merge legacy catalog and real inventory while keeping a single cursor."""
    legacy = DemoListing.objects.all()
    approved = public_rows()
    if category is not None:
        legacy = legacy.filter(category_id=category)
        approved = approved.filter(category_id=category)
    if query:
        legacy = legacy.filter(Q(title__icontains=query) | Q(location__icontains=query))
        approved = approved.filter(
            Q(published_revision__title__icontains=query)
            | Q(published_revision__location__icontains=query)
        )
    legacy_rank = {"newest": Value(0), "views": -F("popularity")}.get(sort, F("position"))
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


def render_items(batch):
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
