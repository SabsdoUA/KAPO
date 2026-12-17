"""Marketplace public catalog, including read-only Alpha examples."""

from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.db.models import Count, F, IntegerField, Q, Value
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

CATALOG_SORTS = frozenset({"relevance", "newest", "views", "for_you"})
SUPPLY_FIXTURE_IDS = tuple(
    uuid5(NAMESPACE_URL, f"https://kapo.invalid/fixtures/supply/{label}")
    for label in ("approved", "rejected", "pending", "demo")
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


CATALOG_ORDER = ("catalog_rank", "-created_at", "id")


def _after(rows, after, *, rank_value=None):
    """Rows strictly after a (rank, created_at, id) cursor in CATALOG_ORDER.

    Seeking from the last row keeps every page bounded; an offset made each page sort and
    skip the whole catalog before it. ``rank_value`` is the rank every row shares, if any."""
    if after is None:
        return rows
    rank, created_at, pk = after
    if rank_value is not None:
        if rank_value != rank:
            return rows if rank_value > rank else rows.none()
        # The leading range bound lets the (-created_at, id) index seek to the cursor.
        return rows.filter(created_at__lte=created_at).filter(
            Q(created_at__lt=created_at) | Q(id__gt=pk)
        )
    return rows.filter(
        Q(catalog_rank__gt=rank)
        | Q(catalog_rank=rank, created_at__lt=created_at)
        | Q(catalog_rank=rank, created_at=created_at, id__gt=pk)
    )


def public_items(category, sort, query="", *, include_approved=True, after=None):
    """Apply the same example filters and ordering in all catalog profiles.

    ``after`` is the sort key of the previous page's last row."""
    legacy = DemoListing.objects.all()
    if not getattr(settings, "SEARCH_CATALOG_PREVIEWS", True):
        legacy = legacy.none()
    if category is not None:
        legacy = legacy.filter(category_id=category)
    if query:
        legacy = legacy.filter(Q(title__icontains=query) | Q(location__icontains=query))
    # Relevance and For You keep the curated position, Views the stored popularity.
    legacy_rank = {
        "newest": Value(0, output_field=IntegerField()),
        "views": -F("popularity"),
    }.get(sort, F("position"))
    legacy = _after(
        legacy.annotate(catalog_rank=legacy_rank),
        after,
        rank_value=0 if sort == "newest" else None,
    )
    if not include_approved:
        return legacy.select_related("alphapublication").order_by(*CATALOG_ORDER)

    approved = public_rows()
    if category is not None:
        approved = approved.filter(category_id=category)
    if query:
        approved = approved.filter(
            Q(published_revision__title__icontains=query)
            | Q(published_revision__location__icontains=query)
        )
    if sort == "views":
        # Counted daily views (docs/decisions/catalog-view-counting.md), most viewed first.
        approved = _after(approved.annotate(catalog_rank=-Count("views")), after)
    else:
        approved = _after(
            approved.annotate(catalog_rank=Value(0, output_field=IntegerField())),
            after,
            rank_value=0,
        )
    first = legacy.order_by().values(
        "id",
        "created_at",
        "catalog_rank",
        catalog_source=Value(0, output_field=IntegerField()),
    )
    second = approved.order_by().values(
        "id",
        "created_at",
        "catalog_rank",
        catalog_source=Value(1, output_field=IntegerField()),
    )
    return first.union(second, all=True).order_by(*CATALOG_ORDER)


def sort_key(row):
    """The cursor position of a page row from public_items()."""
    if isinstance(row, dict):
        return row["catalog_rank"], row["created_at"], row["id"]
    return row.catalog_rank, row.created_at, row.pk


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
