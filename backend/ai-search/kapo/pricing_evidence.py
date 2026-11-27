"""Ingest authoritative Marketplace asking prices and Commerce sale snapshots."""

from uuid import UUID

from django.db import transaction

from .listing_assistant import MAX_CENTS, Comparable, SellerDraft
from .models import PriceKind, PriceObservation


class SourceConflict(ValueError):
    """The same source version was reused with different facts."""


def _observe(
    kind: PriceKind,
    source_id: UUID,
    *,
    version: int,
    listing_id: UUID,
    category_id: UUID,
    amount_cents: int,
    eligible: bool,
) -> bool:
    if (
        not all(isinstance(value, UUID) for value in (source_id, listing_id, category_id))
        or type(version) is not int
        or not 0 <= version <= MAX_CENTS
        or type(amount_cents) is not int
        or not 0 <= amount_cents <= MAX_CENTS
        or type(eligible) is not bool
    ):
        raise ValueError("Invalid listing price observation")
    snapshot = {
        "source_version": version,
        "listing_id": listing_id,
        "category_id": category_id,
        "amount_cents": amount_cents,
        "eligible": eligible,
    }
    with transaction.atomic():
        row, created = PriceObservation.objects.select_for_update().get_or_create(
            kind=kind, source_id=source_id, defaults=snapshot
        )
        if created:
            return True
        if version < row.source_version:
            return False
        if row.listing_id != listing_id or (
            version == row.source_version
            and any(getattr(row, key) != value for key, value in snapshot.items())
        ):
            raise SourceConflict("The same price source conflicts with its saved snapshot")
        if version == row.source_version:
            return False
        for field, value in snapshot.items():
            setattr(row, field, value)
        row.save(update_fields=list(snapshot))
        return True


def record_asking_price(
    listing_id: UUID,
    *,
    version: int,
    category_id: UUID,
    amount_cents: int,
    visible: bool,
) -> bool:
    """Use the Marketplace listing identity and its monotonic catalog version."""
    return _observe(
        PriceKind.ASKING,
        listing_id,
        version=version,
        listing_id=listing_id,
        category_id=category_id,
        amount_cents=amount_cents,
        eligible=visible,
    )


def record_completed_sale(
    transaction_item_id: UUID,
    *,
    version: int,
    listing_id: UUID,
    category_id: UUID,
    paid_item_cents: int,
    completed: bool,
) -> bool:
    """Use the Commerce item snapshot and settled item price excluding fees and shipping."""
    return _observe(
        PriceKind.VERIFIED_SOLD,
        transaction_item_id,
        version=version,
        listing_id=listing_id,
        category_id=category_id,
        amount_cents=paid_item_cents,
        eligible=completed,
    )


def comparables_for(draft: SellerDraft) -> list[Comparable]:
    if draft.category_id is None:
        return []
    rows = (
        PriceObservation.objects.filter(category_id=draft.category_id, eligible=True)
        .exclude(listing_id=draft.id)
        .order_by("listing_id", "-source_version", "pk")
    )
    evidence = []
    for kind in PriceKind.values:
        # Read a bounded sample and select one latest observation per listing.
        chosen = {}
        for row in rows.filter(kind=kind)[:100]:
            chosen.setdefault(row.listing_id, row.amount_cents)
            if len(chosen) == 12:
                break
        evidence.extend(Comparable(key, kind, value) for key, value in chosen.items())
    return evidence
