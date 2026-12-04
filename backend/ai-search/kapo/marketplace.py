"""Synchronize projections and verify bounded result sets with Marketplace."""

from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from kapo_support.private_api import signed_json

from .indexing import ListingSnapshot, reconcile
from .models import ListingProjection


def _request(payload):
    return signed_json(
        settings.AI_SEARCH_MARKETPLACE_HOST,
        "/internal/v1/marketplace/search-inventory",
        issuer="ai-search",
        audience="marketplace",
        key=settings.MARKETPLACE_AI_KEY,
        port=settings.AI_SEARCH_MARKETPLACE_PORT,
        response_limit=512 * 1024,
        payload=payload,
        unavailable_code="CATALOG_UNAVAILABLE",
    )


def _snapshot(row):
    return ListingSnapshot(
        **{
            **row,
            **{
                key: UUID(row[key])
                for key in ("listing_id", "approved_revision_id", "category")
                if row.get(key)
            },
            "created_at": datetime.fromisoformat(row["created_at"])
            if row.get("created_at")
            else None,
        }
    )


def source_snapshots(ids):
    return [_snapshot(row) for row in _request({"snapshot_ids": list(map(str, ids))})["items"]]


def category_rules(pk):
    category = _request({"category_id": str(pk)})["category"]
    return category["attributes"] if category is not None else None


def catalog_categories():
    return cache.get_or_set(
        "search-catalog-categories",
        lambda: _request({"categories": True})["categories"],
        timeout=30,
    )


def catalog_page(after, *, previews=False):
    page = _request({"preview_after" if previews else "after": after})
    snapshots = [_snapshot(row) for row in page["items"]]
    reconcile(snapshots)
    return page


def inventory(*, previews=False):
    versions = {}
    categories = {}
    cursor = None
    while True:
        page = catalog_page(cursor, previews=previews)
        versions.update((UUID(row["listing_id"]), row["source_version"]) for row in page["items"])
        categories.update(page["categories"])
        cursor = page["next"]
        if cursor is None:
            return versions, categories


def summaries(ids, *, previews=False):
    ids = list(dict.fromkeys(map(str, ids)))
    key = "preview_ids" if previews else "listing_ids"
    return {
        UUID(item["id"]): item
        for offset in range(0, len(ids), 24)
        for item in _request({key: ids[offset : offset + 24]})["items"]
    }


def projection_versions(ids, *, previews=False):
    return dict(
        ListingProjection.objects.filter(
            pk__in=ids, eligible=True, is_preview=previews
        ).values_list("pk", "source_version")
    )


def current_summaries(ids, *, previews=False, expected=None):
    versions = projection_versions(ids, previews=previews) if expected is None else expected
    return {
        pk: item
        for pk, item in summaries(ids, previews=previews).items()
        if versions.get(pk) == item["version"]
        and (not previews or item["purchase_eligible"] is False)
    }
