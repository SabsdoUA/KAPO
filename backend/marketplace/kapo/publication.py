"""Seller confirmation, exact-revision moderation and inventory-safe publication."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone
from kapo_support.events import enqueue
from kapo_support.http import ApiProblem, idempotency_conflict, require_version
from kapo_support.listing_content import listing_content_hash
from kapo_support.observability import correlation_id
from kapo_support.records import IdempotencyConflict, IdempotencyRecord

from .drafts import get_draft, publication_errors
from .media import derivative_key, original_key
from .models import (
    Draft,
    DraftUpload,
    DraftUploadState,
    ImageState,
    InventoryState,
    Listing,
    ListingImage,
    ListingRevision,
    ListingWithdrawal,
    ModerationState,
    RevisionPublication,
    Visibility,
)


@dataclass(frozen=True, slots=True)
class ListingState:
    published_revision_id: UUID | None
    review_pending: bool
    purchase_eligible: bool


def publication_state(listing: Listing, *, seller_allowed: bool = True) -> ListingState:
    visible = (
        listing.visibility == Visibility.PUBLIC
        and listing.published_revision is not None
        and listing.published_revision.moderation_state == ModerationState.APPROVED
    )
    pending = listing.pending_revision_id is not None
    return ListingState(
        listing.published_revision_id if visible else None,
        pending,
        visible
        and not pending
        and listing.inventory_state == InventoryState.AVAILABLE
        and listing.active_hold_id is None
        and seller_allowed,
    )


def listing_state(listing_id: UUID, *, seller_allowed: bool = True) -> ListingState:
    listing = Listing.objects.select_related("published_revision").filter(pk=listing_id).first()
    if listing is None:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    return publication_state(listing, seller_allowed=seller_allowed)


def _validated_photos(draft: Draft):
    return list(draft.uploads.filter(state=DraftUploadState.VALIDATED).order_by("position"))


def _snapshot(draft, photos):
    return {
        "fields": draft.proposed_content,
        "photos": [{"id": str(photo.pk), "sha256": photo.checksum} for photo in photos],
    }


def _confirmation(draft, snapshot):
    return listing_content_hash(
        {
            **snapshot,
            "draft_id": str(draft.pk),
            "draft_version": draft.draft_version,
            "confirmed_fields": sorted(draft.confirmed_fields),
        }
    )


def confirmation_hash(draft: Draft, *, uploads: list[DraftUpload] | None = None) -> str:
    photos = (
        _validated_photos(draft)
        if uploads is None
        else [photo for photo in uploads if photo.state == DraftUploadState.VALIDATED]
    )
    return _confirmation(draft, _snapshot(draft, photos))


def _listing(listing_id, *, owner=None):
    rows = Listing.objects.select_for_update().filter(pk=listing_id, legacy_source_id__isnull=True)
    if owner is not None:
        rows = rows.filter(seller_id=owner)
    listing = rows.first()
    if listing is None:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    return listing


def _receipt(owner, action, listing, key, body):
    if key is None:
        return None
    if not isinstance(key, str) or not key or len(key) > 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    try:
        receipt, _ = IdempotencyRecord.claim(
            actor=owner, route=f"listing.{action}:{listing.pk}", key=key, body=body
        )
    except IdempotencyConflict as error:
        raise idempotency_conflict() from error
    return receipt


def _complete(receipt, pk):
    if receipt is not None:
        receipt.result_ref = pk
        receipt.state = "succeeded"
        receipt.save(update_fields=["result_ref", "state"])


def _event(kind, aggregate_id, version, data, *, aggregate_type="listing"):
    enqueue(
        {
            "event_id": str(uuid4()),
            "type": kind,
            "schema_version": 1,
            "producer": "Marketplace",
            "aggregate_type": aggregate_type,
            "aggregate_id": str(aggregate_id),
            "aggregate_version": version,
            "occurred_at": timezone.now().isoformat(),
            "correlation_id": str(correlation_id()),
            "causation_id": None,
            "data": data,
        }
    )


def submit_draft(
    owner: UUID,
    draft_id: UUID,
    if_match: str | None,
    *,
    confirmed_revision_hash: str,
    explicit_confirmation: bool,
    idempotency_key: str | None = None,
) -> ListingRevision:
    if explicit_confirmation is not True:
        raise ApiProblem(422, "CONFIRMATION_REQUIRED", "Confirm the final draft before submitting.")
    with transaction.atomic():
        listing = _listing(draft_id, owner=owner)
        receipt = _receipt(
            owner,
            "submit",
            listing,
            idempotency_key,
            {
                "confirmed_revision_hash": confirmed_revision_hash,
                "explicit_confirmation": explicit_confirmation,
            },
        )
        if receipt is not None and receipt.result_ref is not None:
            return ListingRevision.objects.get(pk=receipt.result_ref, listing=listing)
        draft = get_draft(owner, draft_id, lock=True)
        require_version(if_match, draft.draft_version)
        if (
            listing.active_hold_id
            or listing.inventory_state != InventoryState.AVAILABLE
            or listing.visibility in {Visibility.HIDDEN, Visibility.WITHDRAWN}
        ):
            raise ApiProblem(409, "LISTING_UNAVAILABLE", "This listing cannot be submitted now.")
        if listing.pending_revision_id:
            raise ApiProblem(409, "REVIEW_PENDING", "A revision is already awaiting review.")
        photos = _validated_photos(draft)
        errors = publication_errors(draft)
        if not photos:
            errors["photos"] = ["Add at least one validated photo."]
        if errors:
            raise ApiProblem(422, "DRAFT_INCOMPLETE", "Complete the draft.", field_errors=errors)
        snapshot = _snapshot(draft, photos)
        digest = _confirmation(draft, snapshot)
        if digest != confirmed_revision_hash:
            raise ApiProblem(409, "CONFIRMATION_STALE", "Review and confirm the current draft.")
        fields = draft.proposed_content
        previous = (
            listing.revisions.order_by("-revision_number")
            .values_list("revision_number", flat=True)
            .first()
        )
        revision = ListingRevision.objects.create(
            listing=listing,
            revision_number=(previous or 0) + 1,
            title=fields["title"],
            description=fields["description"],
            price_cents=fields["price"]["amount_cents"],
            condition=fields["condition"],
            location=fields["location"],
            attributes=fields.get("attributes", {}),
            fulfillment_options=fields["fulfillment_options"],
        )
        ListingImage.objects.bulk_create(
            [
                ListingImage(
                    revision=revision,
                    original_ref=original_key(photo),
                    derivative_ref=derivative_key(photo),
                    mime=photo.mime,
                    bytes=photo.size,
                    checksum=photo.checksum,
                    position=photo.position,
                    validation_state=ImageState.VALIDATED,
                )
                for photo in photos
            ]
        )
        content_hash = listing_content_hash(snapshot)
        RevisionPublication.objects.create(
            revision=revision,
            category_id=fields["category_id"],
            snapshot=snapshot,
            content_hash=content_hash,
            confirmation_hash=digest,
        )
        listing.pending_revision = revision
        listing.version += 1
        listing.save(update_fields=["pending_revision", "version"])
        _event(
            "listing.submitted",
            revision.pk,
            1,
            {
                "listing_id": str(listing.pk),
                "revision_id": str(revision.pk),
                "content_hash": content_hash,
                "seller_id": str(owner),
            },
            aggregate_type="listing-revision",
        )
        if listing.published_revision_id:
            _event(
                "listing.revision_pending",
                listing.pk,
                listing.version,
                {
                    "listing_id": str(listing.pk),
                    "public_revision_id": str(listing.published_revision_id),
                    "pending_revision_id": str(revision.pk),
                },
            )
        _complete(receipt, revision.pk)
        return revision


def _availability(listing, revision_id=None):
    revision_id = revision_id or listing.published_revision_id
    if revision_id is not None:
        _event(
            "listing.availability_changed",
            listing.pk,
            listing.version,
            {
                "listing_id": str(listing.pk),
                "revision_id": str(revision_id),
                "state": "available"
                if publication_state(listing).purchase_eligible
                else "unavailable",
                "version": listing.version,
            },
        )


def apply_moderation(decision_id: UUID, revision_id: UUID, *, outcome: str, version: int) -> bool:
    if outcome not in {
        ModerationState.APPROVED,
        ModerationState.REJECTED,
        ModerationState.REVIEW_REQUIRED,
        ModerationState.UNAVAILABLE,
    }:
        raise ApiProblem(422, "INVALID_DECISION", "Choose a valid moderation outcome.")
    if type(version) is not int or not 1 <= version <= 2**63 - 1:
        raise ApiProblem(422, "INVALID_DECISION", "Supply a valid decision version.")
    with transaction.atomic():
        revision = ListingRevision.objects.filter(pk=revision_id).first()
        if revision is None:
            return False
        listing = _listing(revision.listing_id)
        if listing.pending_revision_id != revision_id:
            return False
        record = RevisionPublication.objects.get(revision_id=revision_id)
        if version <= record.decision_version:
            return False
        record.decision_version = version
        record.decision_id = decision_id
        record.save(update_fields=["decision_version", "decision_id"])
        revision.moderation_state = outcome
        revision.save(update_fields=["moderation_state"])
        if outcome == ModerationState.REVIEW_REQUIRED:
            return True
        listing.pending_revision = None
        listing.version += 1
        if (
            outcome == ModerationState.APPROVED
            and listing.visibility in {Visibility.PRIVATE, Visibility.PUBLIC}
            and listing.inventory_state == InventoryState.AVAILABLE
            and listing.active_hold_id is None
        ):
            listing.visibility = Visibility.PUBLIC
            listing.published_revision = revision
            listing.category_id = record.category_id
            _event(
                "listing.published",
                listing.pk,
                listing.version,
                {
                    "listing_id": str(listing.pk),
                    "revision_id": str(revision.pk),
                    "category_id": str(record.category_id),
                    "version": listing.version,
                },
            )
        else:
            _availability(listing)
        listing.save(
            update_fields=[
                "pending_revision",
                "version",
                "visibility",
                "published_revision",
                "category",
            ]
        )
        return True


def expire_moderation():
    """Release a stalled automated submission even when its decision never arrives."""
    from datetime import timedelta

    from django.utils import timezone

    cutoff = timezone.now() - timedelta(minutes=5)
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(
                pending_revision__moderation_state=ModerationState.PENDING,
                pending_revision__publication__submitted_at__lte=cutoff,
            )
            .order_by("pending_revision__publication__submitted_at")
            .first()
        )
        if listing is None:
            return False
        ListingRevision.objects.filter(pk=listing.pending_revision_id).update(
            moderation_state=ModerationState.UNAVAILABLE,
        )
        listing.pending_revision = None
        listing.version += 1
        listing.save(update_fields=["pending_revision", "version"])
        _availability(listing)
        return True


def withdraw_listing(
    owner: UUID,
    listing_id: UUID,
    if_match: str | None,
    *,
    reason: str,
    idempotency_key: str | None = None,
) -> ListingWithdrawal:
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ApiProblem(422, "INVALID_WITHDRAWAL", "Provide a withdrawal reason.")
    with transaction.atomic():
        listing = _listing(listing_id, owner=owner)
        receipt = _receipt(owner, "withdraw", listing, idempotency_key, {"reason": reason})
        if receipt is not None and receipt.result_ref:
            return ListingWithdrawal.objects.get(pk=receipt.result_ref, listing=listing)
        require_version(if_match, listing.version)
        if listing.inventory_state == InventoryState.SOLD:
            raise ApiProblem(409, "LISTING_SOLD", "A sold listing cannot be withdrawn.")
        prior = ListingWithdrawal.objects.filter(listing=listing).first()
        if prior is not None:
            _complete(receipt, prior.pk)
            return prior
        on_hold = listing.inventory_state == InventoryState.PAYMENT_HOLD
        if on_hold and listing.active_hold_id is None:
            raise ApiProblem(409, "HOLD_UNRESOLVED", "The payment hold must be reconciled.")
        withdrawal = ListingWithdrawal.objects.create(
            listing=listing,
            reason=reason.strip(),
            payment_hold_id=listing.active_hold_id if on_hold else None,
            completed_at=None if on_hold else timezone.now(),
        )
        listing.visibility = Visibility.WITHDRAWN
        listing.pending_revision = None
        listing.version += 1
        listing.save(update_fields=["visibility", "pending_revision", "version"])
        _availability(listing)
        _complete(receipt, withdrawal.pk)
        return withdrawal
