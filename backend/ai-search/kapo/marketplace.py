"""Read the bounded Alpha inventory via the Marketplace owner's private API."""

from datetime import datetime
from time import monotonic
from uuid import UUID

from django.conf import settings
from kapo_support.http import ApiProblem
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


def inventory(*, repair=False, previews=False):
    snapshots = []
    categories = {}
    cursor = None
    deadline = monotonic() + 4
    for _ in range(125):
        if monotonic() >= deadline:
            break
        page = _request({"preview_after" if previews else "after": cursor})
        snapshots.extend(_snapshot(row) for row in page["items"])
        categories.update(page["categories"])
        cursor = page["next"]
        if cursor is None:
            reconcile(snapshots)
            versions = {row.listing_id: row.source_version for row in snapshots}
            if repair:
                missing = list(
                    ListingProjection.objects.filter(eligible=True)
                    .exclude(
                        pk__in=versions,
                    )
                    .filter(is_preview=previews)
                    .order_by("pk")
                    .values_list("pk", flat=True)[:96]
                )
                for offset in range(0, len(missing), 8):
                    reconcile(source_snapshots(missing[offset : offset + 8]))
            return versions, categories
    raise ApiProblem(
        503, "CATALOG_UNAVAILABLE", "The catalog could not be refreshed.", retryable=True
    )


def summaries(ids, *, previews=False):
    if not ids:
        return {}
    return {
        UUID(item["id"]): item
        for item in _request({"preview_ids" if previews else "listing_ids": list(map(str, ids))})[
            "items"
        ]
    }
