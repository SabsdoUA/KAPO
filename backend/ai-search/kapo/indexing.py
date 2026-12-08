"""Apply versioned, authoritative Marketplace snapshots to the search index."""

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from .lexical import lexical_fields
from .models import ListingEmbedding, ListingEnrichment, ListingProjection
from .providers.offline import folded

LISTING_EVENTS = {
    "listing.published",
    "listing.revision_pending",
    "listing.availability_changed",
}


@dataclass(frozen=True)
class ListingSnapshot:
    listing_id: UUID
    source_version: int
    approved_revision_id: UUID | None = None
    category: UUID | None = None
    title: str = ""
    description: str = ""
    price_cents: int | None = None
    condition: str = ""
    color: str = ""
    brand: str = ""
    shipping: bool | None = None
    pickup: bool | None = None
    geography: str = ""
    verified_attributes: dict = field(default_factory=dict)
    eligible: bool = False
    created_at: datetime | None = None
    is_preview: bool = False


class SnapshotConflict(ValueError):
    """Marketplace returned contradictory facts for the same source version."""


def normalize_filter(value: str) -> str:
    return folded(value.strip())


def search_facets(rows, names):
    facets = {"brand": {}, "geography": {}}
    for name in facets:
        pairs = (
            rows.filter(**{name + "__in": names})
            .order_by(name, "category")
            .values_list("category", name)
            .distinct()[:256]
        )
        for category, value in pairs:
            facets[name].setdefault(value, []).append(str(category))
    return facets


@transaction.atomic
def apply_snapshot(snapshot: ListingSnapshot) -> bool:
    fields = asdict(snapshot)
    fields.pop("listing_id")
    fields.update(
        lexical_fields(
            snapshot.title,
            snapshot.description,
            snapshot.verified_attributes,
            listing_tags(snapshot.listing_id, snapshot.approved_revision_id),
        )
    )
    for name in ("brand", "color", "geography"):
        fields[name] = normalize_filter(fields[name])
    row, created = ListingProjection.objects.select_for_update().get_or_create(
        listing_id=snapshot.listing_id, defaults={**fields, "indexed_at": timezone.now()}
    )
    if created:
        return True
    if snapshot.source_version < row.source_version:
        return False
    if snapshot.source_version == row.source_version:
        changed = []
        if row.created_at is None and snapshot.created_at is not None:
            row.created_at = snapshot.created_at
            changed.append("created_at")
        for name in ("brand", "color", "geography"):
            old = getattr(row, name)
            if old != fields[name] and normalize_filter(old) == fields[name]:
                setattr(row, name, fields[name])
                changed.append(name)
        for name in ("lexical_title", "lexical_description", "lexical_model"):
            if getattr(row, name) != fields[name]:
                setattr(row, name, fields[name])
                changed.append(name)
        if any(getattr(row, key) != value for key, value in fields.items()):
            raise SnapshotConflict("Listing facts changed without a newer source version.")
        if changed:
            row.save(update_fields=changed)
        return False
    if not snapshot.eligible or row.approved_revision_id != snapshot.approved_revision_id:
        ListingEmbedding.objects.filter(listing=row).delete()
    for name, value in fields.items():
        setattr(row, name, value)
    row.indexed_at = timezone.now()
    row.save(update_fields=[*fields, "indexed_at"])
    return True


def index_event(event: dict, load: Callable[[UUID], ListingSnapshot]) -> bool:
    """A publication event signals that approved facts must be read from Marketplace."""
    if event["type"] not in LISTING_EVENTS:
        return False
    if event["producer"] != "Marketplace":
        raise ValueError("Listing publication events must originate in Marketplace.")
    listing_id = UUID(event["aggregate_id"])
    version = event["aggregate_version"]
    newer = ListingProjection.objects.filter(listing_id=listing_id, source_version__gte=version)
    if newer.exists():
        return False
    snapshot = load(listing_id)
    if snapshot.listing_id != listing_id or snapshot.source_version < version:
        raise SnapshotConflict("Marketplace has not supplied the signaled listing version.")
    return apply_snapshot(snapshot)


def reconcile(snapshots: Iterable[ListingSnapshot]) -> int:
    """Replay published snapshots and explicit tombstones from the authority."""
    return sum(apply_snapshot(snapshot) for snapshot in snapshots)


@transaction.atomic
def store_embedding(
    listing_id: UUID, revision_id: UUID, model_version: str, vector: list[float]
) -> bool:
    current = ListingProjection.objects.select_for_update().filter(pk=listing_id).first()
    if not current or not current.eligible or current.approved_revision_id != revision_id:
        return False
    ListingEmbedding.objects.update_or_create(
        listing=current,
        model_version=model_version,
        defaults={"revision_id": revision_id, "dimensions": len(vector), "vector": vector},
    )
    return True


def listing_tags(listing_id: UUID, revision_id: UUID | None) -> list[str]:
    """Model-written search words for this approved revision, in every language."""
    if revision_id is None:
        return []
    tags = (
        ListingEnrichment.objects.filter(listing_id=listing_id, revision_id=revision_id)
        .values_list("tags", flat=True)
        .first()
    )
    if not isinstance(tags, dict):
        return []
    return [phrase for phrases in tags.values() for phrase in phrases]


@transaction.atomic
def store_enrichment(listing_id: UUID, revision_id: UUID, model_version: str, tags: dict) -> bool:
    """Index the search words and re-embed the listing with them."""
    current = ListingProjection.objects.select_for_update().filter(pk=listing_id).first()
    if not current or not current.eligible or current.approved_revision_id != revision_id:
        return False
    ListingEnrichment.objects.update_or_create(
        listing=current,
        defaults={"revision_id": revision_id, "model_version": model_version, "tags": tags},
    )
    fields = lexical_fields(
        current.title,
        current.description,
        current.verified_attributes,
        listing_tags(listing_id, revision_id),
    )
    for name, value in fields.items():
        setattr(current, name, value)
    current.save(update_fields=list(fields))
    ListingEmbedding.objects.filter(listing=current).delete()
    return True
